#
# Copyright (C) 2021 Nethesis S.r.l.
# http://www.nethesis.it - nethserver@nethesis.it
#
# This script is part of NethServer.
#
# NethServer is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License,
# or any later version.
#
# NethServer is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with NethServer.  If not, see COPYING.
#

import redis
import os, os.path
import subprocess
import sys
import uuid
import time
import json
import tempfile
import ipaddress
import csv
import traceback
import shlex
import functools
import warnings
import agent.tasks
import socket
import errno
import urllib.request
import urllib.error
import base64
from urllib.parse import urlparse
from .safeio import safe_open, exclusive_file_lock

# Reference https://www.man7.org/linux/man-pages/man3/sd-daemon.3.html
SD_EMERG   = "<0>"  # system is unusable
SD_ALERT   = "<1>"  # action must be taken immediately
SD_CRIT    = "<2>"  # critical conditions
SD_ERR     = "<3>"  # error conditions
SD_WARNING = "<4>"  # warning conditions
SD_NOTICE  = "<5>"  # normal but significant condition
SD_INFO    = "<6>"  # informational
SD_DEBUG   = "<7>"  # debug-level messages

def redis_connect(privileged=False, use_replica=False, **kwargs):
    """Connect to the Redis DB. If no arguments are given
    the leader Redis instance with default read-only access rights
    credentials is selected.
    - Set `privileged=True` to modify Redis DB. Replica cannot be modified.
    - Set `use_replica=True` to discover service startup configuration from
      the local Redis replica.

    Any other keyword argument is passed to redis.Redis() constructor.
    """
    if use_replica:
        redis_host = os.getenv('REDIS_REPLICA_ADDRESS', '127.0.0.1:6379').split(':', 1)[0]
        redis_port = os.getenv('REDIS_REPLICA_ADDRESS', '127.0.0.1:6379').split(':', 1)[1]
    else:
        redis_host = os.getenv('REDIS_ADDRESS', '127.0.0.1:6379').split(':', 1)[0]
        redis_port = os.getenv('REDIS_ADDRESS', '127.0.0.1:6379').split(':', 1)[1]

    if privileged:
        redis_username = os.environ['REDIS_USER'] # Fatal if missing!
        redis_password = os.environ['REDIS_PASSWORD'] # Fatal if missing!
    else:
        redis_username = 'default'
        redis_password = 'nopass'

    kwargs.setdefault('host', redis_host)
    kwargs.setdefault('port', redis_port)
    kwargs.setdefault('db', 0)
    kwargs.setdefault('username', redis_username)
    kwargs.setdefault('password', redis_password)
    # Redis keys and values are assumed to be UTF-8 by default. Callers can
    # override this default with decode_responses=False in kwargs to receive
    # raw bytes unchanged.
    kwargs.setdefault('decode_responses', True)

    return redis.Redis(**kwargs)

def read_envfile(file_path):
    """Read an environment file (e.g. agent.env) and return a dictionary of its contents
    """
    fo = open(file_path, 'r')
    lineno = 0
    env = {}
    for line in fo.readlines():
        lineno += 1
        try:
            record = line.rstrip("\n")
            if record == '' or record[0] == '#':
                continue # skip empty lines and comments
            variable, value = record.split("=", 1)
        except ValueError:
            warnings.warn(f'read_envfile: Cannot parse line {lineno} in {file_path}', stacklevel=2)
            continue

        env[variable] = value

    return env

def write_envfile(file_path, envmap):
    """Write an environment file with envmap contents
    """
    entries = [ek + "=" + str(ev) for ek, ev in envmap.items()]
    entries.sort()
    payload = "\n".join(entries) + "\n"

    with safe_open(file_path, 'w') as ofile:
        ofile.write(payload)

def set_env(var_name, var_value):
    """Change the ./environment file contents, setting the variable "var_name" to the given "var_value"
    """
    envfile_path = os.environ['AGENT_STATE_DIR'] + "/environment"
    with exclusive_file_lock(envfile_path):
        envmap = read_envfile(envfile_path)
        envmap[var_name] = var_value
        write_envfile(envfile_path, envmap)

def mset_env(env_dict):
    """Change the ./environment file contents, merging the env_dict into key/value pairs
    """
    if not env_dict:
        return
    envfile_path = os.environ['AGENT_STATE_DIR'] + "/environment"
    with exclusive_file_lock(envfile_path):
        envmap = read_envfile(envfile_path)
        envmap.update(env_dict)
        write_envfile(envfile_path, envmap)

def unset_env(var_name):
    """Change the ./environment file contents, removing the variable "var_name"
    """
    envfile_path = os.environ['AGENT_STATE_DIR'] + "/environment"
    with exclusive_file_lock(envfile_path):
        envmap = read_envfile(envfile_path)
        try:
            del envmap[var_name]
            write_envfile(envfile_path, envmap)
        except KeyError:
            pass

def munset_env(var_list):
    """Change the ./environment file contents, removing all variables in var_list
    """
    if not var_list:
        return
    envfile_path = os.environ['AGENT_STATE_DIR'] + "/environment"
    with exclusive_file_lock(envfile_path):
        envmap = read_envfile(envfile_path)
        changed = False
        for v in var_list:
            try:
                del envmap[v]
                changed = True
            except KeyError:
                pass
        if changed:
            write_envfile(envfile_path, envmap)

def get_progress_callback(range_low, range_high):
    """Return a function that maps progress range 0-100 to range_low-range_high and
    calls internally the set_progress() function.
    """
    assert_exp(range_low < range_high)
    delta = range_high - range_low
    def cbk(progress):
        if progress >= 0 and progress <= 100:
            set_progress(range_low + int(delta * progress / 100))
    return cbk

def run_helper(*args, log_command=True, **kwargs):
    """Run the command in args, writing the command line to stderr with prio INFO.
    - Set log_command=False, to suppress the command logging.
    - Set progress_callback=func(p), to capture the task progress data if the
      helper command generates it.
    The command output is redirected to stderr by default.
    Additional keyword arguments are passed to subprocess.Popen
    """
    if log_command:
        print(SD_INFO + shlex.join(args), file=sys.stderr)

    progress_callback = kwargs.pop('progress_callback', None)
    start_env = kwargs.pop('env', os.environ)
    pass_fds = kwargs.pop('pass_fds', [])
    outstream = kwargs.pop('stdout', sys.stderr)

    curr_progress = -1
    fdr, fdw = os.pipe()
    child_env = dict(start_env, AGENT_COMFD=str(fdw))
    proc = subprocess.Popen(args, stdout=outstream, pass_fds=(*pass_fds, fdw), env=child_env, **kwargs)
    os.close(fdw)
    with os.fdopen(fdr, mode="r", encoding='utf-8') as fdh:
        rows = csv.reader(fdh, delimiter=' ', quotechar='"', quoting=csv.QUOTE_MINIMAL)
        for row in rows:
            if row[0] == 'set-progress' and progress_callback and int(row[1]) > curr_progress:
                curr_progress = int(row[1])
                progress_callback(curr_progress)
    proc.wait()

    if progress_callback and curr_progress < 100:
        progress_callback(100)

    return subprocess.CompletedProcess(args, proc.returncode)

@functools.cache
def _get_podman_graph_driver():
    """Return the storage driver name of the agent's Podman instance, or
    an empty string if Podman cannot tell it. The driver is fixed when
    the storage is created and recorded in the Podman database, which
    wins over storage.conf: only Podman knows it for sure."""
    proc = subprocess.run(['podman', 'info', '--format', '{{.Store.GraphDriverName}}'],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else ''

def prepare_restic_command(rdb, repository, repo_path, podman_args, restic_args):
    """Return a full podman command line with arguments to run Restic in a
    temporary container, and a dictionary of expected environment
    variables for it. Parameters for Podman ("podman_args") and Restic
    ("restic_args") are accepted with separate argument lists. The
    "repository" parameter must be a remote backup destination ID, and
    "repo_path" corresponds to the path of Restic repository, relative to
    the destination remote filesystem.
    """
    core_env = read_envfile('/etc/nethserver/core.env') # Import URLs of core images
    orepo = rdb.hgetall(f"cluster/backup_repository/{repository}")
    assert_exp(len(orepo) > 0) # Check the repository exists

    if os.environ['REDIS_USER'] == 'cluster':
        # cluster credentials are not known to rclone-gateway, use node
        # creds instead.
        node_env = read_envfile('/var/lib/nethserver/node/state/agent.env')
        restic_rest_username = node_env['REDIS_USER']
        restic_rest_password = node_env['REDIS_PASSWORD']
    else:
        # default authentication is based on agent environment and suits
        # node and modules as-is.
        restic_rest_username = os.environ['REDIS_USER']
        restic_rest_password = os.environ['REDIS_PASSWORD']

    try:
        restic_password = rdb.hget('private/agents/backup_destination/restic_password', repository)
    except redis.exceptions.NoPermissionError:
        # Warn app devs to fix the connection privileges of rdb argument:
        warnings.warn("Fix your agent.prepare_restic_command() or agent.run_restic() invocation by passing a privileged Redis connection (e.g.: \"redis_connect(privileged=True)\").", stacklevel=3)
        rdbrw = redis_connect(privileged=True)
        restic_password = rdbrw.hget('private/agents/backup_destination/restic_password', repository)

    # Build the environment to run Restic against the given repository+repo_path
    assert_exp(restic_password) # guard against DB integrity issues
    restic_env = {
        "RESTIC_PASSWORD": restic_password,
        "RESTIC_CACHE_DIR": "/var/cache/restic",
        "RESTIC_REPOSITORY": f"rest:http://127.0.0.1:4694/{repository}/{repo_path}",
        "RESTIC_REST_USERNAME": restic_rest_username,
        "RESTIC_REST_PASSWORD": restic_rest_password,
    }

    # Build the Podman command line to run Restic
    container_name = "restic-" + os.environ.get('MODULE_ID', os.environ["AGENT_ID"].replace("/", "")) + "-" + str(os.getpid())
    podman_cmd = ['podman']
    # Rootless agents use the image store created by the node from its
    # rootfull image storage, if available, so the image is not pulled
    # from the registry. Rootfull agents find the image in the rootfull
    # storage: they must not pass --storage-opt, as it replaces the
    # storage options configured for the node. The store path must match
    # the one of node/bin/update-restic-store.
    # The store requires the overlay storage driver: rootless agents
    # with another driver (e.g. vfs, the default of Podman 4 on Debian
    # 12) pull the image from the registry, as before the store existed.
    restic_store = '/var/lib/nethserver/node/restic-store/' + ''.join(
        c if (c.isascii() and c.isalnum()) or c in '._-' else '_'
        for c in core_env["RESTIC_IMAGE"])
    if (os.geteuid() != 0
        and os.path.isfile(restic_store + '/image-id')
        and _get_podman_graph_driver() == 'overlay'):
        podman_cmd.append(f'--storage-opt=overlay.additionalimagestore={restic_store}')
    podman_cmd.extend(['run',
        '--interactive', '--rm', '--replace', f'--name={container_name}',
        '--privileged', '--network=host',
        '--env=RESTIC_*',
        '--volume=restic-cache:/var/cache/restic',
        '--log-driver=none',
        # The image store files are not owned by the user namespace of
        # rootless modules: nothing can be created in the image root
        # filesystem. Restic needs only mount points, created in /srv, and
        # temporary files, written in /tmp. Both are anonymous volumes,
        # removed by --rm.
        '--read-only', '--volume=/srv', '--volume=/tmp',
        *podman_args,
        core_env["RESTIC_IMAGE"],
        *restic_args,
    ])

    return (podman_cmd, restic_env)

def run_restic(rdb, repository, repo_path, podman_args, restic_args, progress_callback=None, **kwargs):
    podman_cmd, restic_env = prepare_restic_command(rdb, repository, repo_path, podman_args, restic_args)

    penv = os.environ.copy()
    penv.update(restic_env)
    if os.getenv('DEBUG') == "1":
        print("restic", *restic_args, file=sys.stderr)

    kwargs.setdefault('encoding', 'utf-8')
    kwargs.setdefault('env', penv)
    kwargs.setdefault('stdout', sys.stdout)
    kwargs.setdefault('stderr', sys.stderr)
    if progress_callback and '--json' in restic_args:
        check_wanted = kwargs.pop('check', False)
        kwargs['stdout'] = subprocess.PIPE
        kwargs.setdefault('errors', 'replace')
        kwargs.setdefault('text', True)
        with subprocess.Popen(podman_cmd, **kwargs) as prestic:
            while True:
                line = prestic.stdout.readline()
                if not line:
                    break
                try:
                    progress_callback(json.loads(line))
                except Exception as ex:
                    print(SD_DEBUG + "Error decoding Restic status message", ex, file=kwargs['stderr'])
        if check_wanted and prestic.returncode != 0:
            raise subprocess.CalledProcessError(prestic.returncode, podman_cmd)
    else:
        prestic = subprocess.run(podman_cmd, **kwargs)
    return prestic

def get_existing_volume_args():
    """Return a list of --volume arguments for Podman run and similar. The argument values
    are built from the list of available volumes of the module.
    """
    volume_args = {}
    module_is_rootfull = os.geteuid() == 0
    module_id = os.environ['MODULE_ID']
    volume_args['_statedir'] = f"--volume={os.environ['AGENT_STATE_DIR']}:/srv/state"
    with subprocess.Popen(['podman', 'volume', 'ls', '--format=json'], stdout=subprocess.PIPE) as vproc:
        volumes = [vobj['Name'] for vobj in json.load(vproc.stdout)]

    for vname in volumes:
        if module_is_rootfull:
            if not vname.startswith(module_id + '-'):
                continue # skip volume if the prefix is not MODULE_ID
            vdir = vname.removeprefix(module_id + '-')
        else:
            vdir = vname # 1-1 mapping for rootless modules
        volume_args[vname] = f"--volume={vname}:/srv/volumes/{vdir}"

    return list(volume_args.values())

def get_state_volume_args():
    """Return a list of --volume arguments for Podman run and similar. The argument values
    are built from the module etc/state-include.conf file, if available, otherwise return
    the list of already existing volumes.
    """
    volume_args = {}
    install_dir = os.environ['AGENT_INSTALL_DIR']
    state_dir = os.environ['AGENT_STATE_DIR']
    module_is_rootfull = os.geteuid() == 0
    module_id = os.environ['MODULE_ID']
    volume_args['_statedir'] = f"--volume={state_dir}:/srv/state"
    try:
        # Mount Podman volumes by finding their names in the include file:
        with open(install_dir + '/etc/state-include.conf', 'r') as incfile:
            for iline in incfile:
                # The last line might not end with a line terminator
                ipath = iline.rstrip('\n')
                if ipath.startswith('volumes/'):
                    # The volume name is the first path component after "volumes/"
                    svolume = ipath.removeprefix('volumes/').split('/', 1)[0]
                    if not svolume:
                        continue
                    elif module_is_rootfull:
                        dvolume = module_id + '-' + svolume
                    else:
                        dvolume = svolume

                    volume_args[dvolume] = f"--volume={dvolume}:/srv/volumes/{svolume}"
    except FileNotFoundError:
        pass

    return list(volume_args.values())


def __action(*args):
    # write to stderr if AGENT file descriptor is not available:
    # this is usefull when developing new actions
    fd = int(os.getenv('AGENT_COMFD',2))
    # The below fdopen does the following:
    # 1. it converts the file descriptor to an object for csv writer library
    # 2. it does not automatically close fd, otherwise next calls to __action will fail
    # 3. it makes sure everything is converted to utf-8 before writing
    fdobj = os.fdopen(fd, mode="w", encoding='utf-8', closefd=False)
    writer = csv.writer(fdobj, delimiter=' ', quotechar='"', quoting=csv.QUOTE_MINIMAL)
    writer.writerow(args)

def dump_env():
    print(SD_DEBUG + "dump_env() is deprecated and implemented as a no-op", file=sys.stderr)

def set_status(value):
    __action("set-status", value)

def set_progress(value):
    __action("set-progress", value)

def set_weight(step_name, weight):
    __action("set-weight", step_name, str(weight))

def slurp_file(file_name):
    with open(file_name) as f:
        return f.read().strip()

def resolve_agent_id(agent_selector, node_id=None):
    """Resolves agent_selector to an agent_id
    If node_id is None (default), the NODE_ID value from the environment is considered.
    """
    agent_id = None

    if node_id is None:
        node_id = os.environ.get('NODE_ID')

    if agent_selector == 'node': # Expand to the agent id of the current node
        if node_id:
            agent_id = f'node/{node_id}'
    elif agent_selector == 'self':
        agent_id = os.environ['AGENT_ID']
    elif agent_selector.endswith('@node'): # Default module instance on the current node
        if node_id:
            rdb = redis_connect(use_replica=True)
            default_instance = rdb.get(f'node/{node_id}/default_instance/{agent_selector[0:-len("@node")]}')
            if default_instance:
                agent_id = f'module/{default_instance}'
    elif agent_selector.endswith('@cluster'): # Default module instance for the whole cluster
        rdb = redis_connect(use_replica=True)
        default_instance = rdb.get(f'cluster/default_instance/{agent_selector[0:-len("@cluster")]}')
        if default_instance:
            agent_id = f'module/{default_instance}'
    elif agent_selector.isnumeric(): # Convert to a node ID
        agent_id = f'node/{agent_selector}'
    elif agent_selector == 'cluster' \
        or agent_selector.startswith('module/') \
        or agent_selector.startswith('node/'): # Return value as-is
        agent_id = agent_selector
    else: # Consider the selector as a module ID. Add the "module/" prefix
        agent_id = f'module/{agent_selector}'

    if agent_id is None:
        warnings.warn(f"Could not resolve {agent_selector} to an agent_id", stacklevel=2)

    return agent_id

def assert_exp(exp, message='Assertion failed'):
    """Like the Python assert statement, this function asserts "exp" evaluates to True.
    If the assertion fails, the program is aborted and a stack trace is printed to stderr.
    """
    if exp:
        return
    else:
        try:
            raise Exception(message)
        except:
            if message: print(message, file=sys.stderr)
            traceback.print_stack(sys.exc_info()[2].tb_frame.f_back, file=sys.stderr)
            sys.exit(2)

def get_image_name_from_url(image_url):
    """Return the image name from its URL. e.g.:
    ghcr.io/nethserver/samba:v1.0.0 => samba
    ghcr.io/nethserver/dokuwiki@sha256:.... => dokuwiki
    """
    # Strip the leading url prefix
    _, image_nametag = image_url.rsplit('/', 1)
    # Strip the trailing tag or hash
    image_name, _ = image_nametag.replace('@', ':', 1).split(':', 1)
    return image_name

def add_public_service(name, ports, replace_ports=False):
    node_id = os.environ['NODE_ID']
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='add-public-service',
        data={
            'service': name,
            'replace_ports': replace_ports,
            'ports': ports
        }
    )
    return response['exit_code'] == 0

def add_tun(name, ip):
    node_id = os.environ['NODE_ID']
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='add-tun',
        data={'tun': name, 'ip': ip}
    )
    return response['exit_code'] == 0

def remove_tun(name):
    node_id = os.environ['NODE_ID']
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='remove-tun',
        data={'tun': name}
    )
    return response['exit_code'] == 0

def add_custom_zone(name, interface, ports=[], rules=[]):
    node_id = os.environ['NODE_ID']
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='add-custom-zone',
        data={
            'zone': name,
            'interface': interface,
            'ports': ports,
            'rules': rules
        }
    )
    return response['exit_code'] == 0


def remove_public_service(name):
    node_id = os.environ['NODE_ID']
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='remove-public-service',
        data={'service': name}
    )
    return response['exit_code'] == 0

def remove_custom_zone(name):
    node_id = os.environ['NODE_ID']
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='remove-custom-zone',
        data={'zone': name}
    )
    return response['exit_code'] == 0

def add_rich_rules(rich_rules):
    """
    Apply an array of firewall rich rules on the node using firewall-cmd.
    Each element of `rich_rules` should be a complete rich-rule string as
    accepted by `--add-rich-rule`. Example:
      'rule family=ipv4 forward-port port=5060 protocol=udp to-port=5060 to-addr=192.168.1.100'
    """
    node_id = os.environ['NODE_ID']
    data = {'rich_rules': rich_rules}
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='add-rich-rules',
        data=data
    )
    return response['exit_code'] == 0

def remove_rich_rules(rich_rules):
    """
    Remove an array of firewall rich rules on the node using firewall-cmd.
    Each element of `rich_rules` should be a complete rich-rule string as
    accepted by `--remove-rich-rule` (the same format used for add).
    """
    node_id = os.environ['NODE_ID']
    data = {'rich_rules': rich_rules}
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='remove-rich-rules',
        data=data
    )
    return response['exit_code'] == 0

def list_rich_rules(raise_on_error=False):
    """
    List the firewall rich rules currently configured on the node.

    The rules are read from the firewalld permanent configuration, the same
    one written by add_rich_rules() and remove_rich_rules(). Note that
    firewalld normalizes the rule syntax, so the returned strings may differ
    from the ones originally passed to add_rich_rules().

    If the node task fails, an empty list is returned and the caller action
    is not interrupted, unless raise_on_error is set: this is relevant to
    callers that reconcile a desired rule set against the current one, for
    whom an empty list is indistinguishable from "no rules configured".

    :param raise_on_error: if True, raise an Exception instead of returning
        an empty list when the node task fails.
    :return: a list of rich-rule strings, empty if the node task failed.
    """
    node_id = os.environ['NODE_ID']
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='list-rich-rules',
        extra={'isNotificationHidden': True},
    )

    if response['exit_code'] != 0:
        if raise_on_error:
            raise Exception(response['error'])
        print(SD_WARNING + f"list_rich_rules failed on node/{node_id}: {response['error']}", file=sys.stderr)
        return []

    return (response['output'] or {}).get('rich_rules', [])

def get_module_seq(module_id : str) -> int:
    """Return the module sequential number from its full ID. e.g.
    traefik3 has index 3. Special value -1 is returned if module_id is
    malformed."""
    mtype = module_id.strip("0123456789")
    try:
        return int(module_id.removeprefix(mtype))
    except (TypeError, ValueError):
        return -1

def list_service_providers(rdb, service, transport='*', filters={}, sortby='node_proximity'):
    """Look up the endpoint information about a given service. Filter
    results by transport protocol or any other exact attribute value.
    Sort results with sortby, one of:
    - 'node_proximity' (default): services on the local node first,
      then on the leader node, then on other worker nodes
    - 'module_seq_asc': lower sequence number first
    - 'module_seq_desc': higher sequence number first
    """

    results = []

    def match_filter(record, clauses):
        for xcl in clauses:
            if clauses[xcl] != record.get(xcl):
                return False
        else:
            return True

    for rkey in rdb.scan_iter(f'*/srv/{transport}/{service}'):
        rvalue = rdb.hgetall(rkey)

        if rkey.startswith('module/'):
            splitted_key = rkey.split('/')
            module_id = splitted_key[1]

            rvalue['module_seq'] = get_module_seq(module_id)
            rvalue['module_uuid'] = rdb.hget('cluster/module_uuid', module_id)
            rvalue['node'] = rdb.hget('cluster/module_node', module_id)

            if splitted_key[2] != 'srv':
                rvalue['qualifier'] = splitted_key[2]

            rvalue['transport'] = splitted_key[-2]
            rvalue['module_id'] = module_id
            rvalue['ui_name'] = rdb.get(f'module/{module_id}/ui_name')

        if match_filter(rvalue, filters):
            results.append(rvalue)

    # If the results were filtered by module_uuid, reduce it to a single
    # item with the highest sequence number. This strategy works around
    # temporary UUID duplication produced by clone and restore procedures.
    if 'module_uuid' in filters and len(results) > 1:
        results.sort(key=lambda e: e['module_seq'])
        results = [results[-1]] # Return last item only

    if sortby == 'module_seq_asc':
        results.sort(key=lambda e: e.get('module_seq', -1))
    elif sortby == 'module_seq_desc':
        results.sort(key=lambda e: e.get('module_seq', -1), reverse=True)
    elif sortby == 'node_proximity':
        local_node = os.environ.get('NODE_ID')
        leader_node = rdb.hget('cluster/environment', 'NODE_ID')

        def node_priority(record):
            node = record.get('node')
            if node == local_node:
                priority = 0
            elif node == leader_node:
                priority = 1
            else:
                priority = 2
            return (priority, record.get('module_seq', -1))

        results.sort(key=node_priority)

    return results

def get_smarthost_settings(rdb):
    conf = rdb.hgetall('cluster/smarthost')

    if not conf:
        data={
            "port": 587,
            "host": "",
            "username":"",
            "password": "",
            "enabled": False,
            "encrypt_smtp": "starttls",
            "tls_verify": True
        }
    else:
        data={
            "port": int(conf['port']),
            "host": conf['host'],
            "username": conf['username'],
            "password": conf['password'],
            "enabled": conf['enabled'] == "1",
            "encrypt_smtp": conf['encrypt_smtp'],
            "tls_verify": conf['tls_verify'] == "1"
        }
    return data

def http_route_in_use(domain=None, path=''):
    """we search if the domain (foo.com) or the webpath (/foo) is used or not by a service
    return true if the route is used, false is the route is not used"""
    try:
        req = urllib.request.Request('http://127.0.0.1'+path, method="HEAD")
        if domain:
            req.add_header('Host', domain)
        # Build a OpenerDirector instance without 30x handlers, to avoid
        # chasing https:// redirects. A 30x response is enough for us to
        # infer the route exists.
        odirector = urllib.request.OpenerDirector()
        odirector.add_handler(urllib.request.HTTPHandler())
        odirector.add_handler(urllib.request.HTTPDefaultErrorHandler())
        odirector.add_handler(urllib.request.HTTPErrorProcessor())
        odirector.open(req, timeout=5)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            # Assume no path exists
            return False

    return True

def tcp_port_in_use(port):
    """ we search if the TCP port is used or not by a service
        return true if the post is used, false is the port is not used """
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(('', port))
        sock.close()
        sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        sock.bind(('', port))
        sock.close()
        # port is Free,  no errors
        return  False
    except OSError as ex:
        if ex.errno != errno.EADDRINUSE:
            raise
        # port is in use we have raise the error address in use
        return  True

def get_hostname():
    try:
        hostname = subprocess.run(['hostname', '-f'], text=True, capture_output=True, check=True).stdout.strip()
    except ValueError:
        hostname = "myserver.example.org"
    return hostname

def bind_user_domains(domain_list, check=False):
    """Associate the caller module with a new list of user domains. The
    previous list is discarded."""
    response = agent.tasks.run(
        agent_id='cluster',
        action='bind-user-domains',
        data={
            'domains': domain_list,
        },
        extra={'isNotificationHidden': True},
    )
    if check:
        assert_exp(response['exit_code'] == 0)
    else:
        return response['exit_code'] == 0

def get_bound_domain_list(rdb, module_id=None):
    """Return an array of domain names, bound to module_id.
    If the module_id argument is omitted return bound domains
    for the current module."""
    if module_id is None:
        module_id = os.getenv("MODULE_ID")

    if module_id is None:
        return []

    rval = rdb.hget("cluster/module_domains", module_id)
    if rval is not None:
        return rval.split()
    else:
        return []

def allocate_ports(ports_number: int, protocol: str, module_id: str="", keep_existing: bool=False):
    """
    Allocate a range of ports for a given module,
    if it is already allocated it is deallocated first.

    :param ports_number: Number of consecutive ports required.
    :param protocol: Protocol type ('tcp' or 'udp').
    :param module_id: Name of the module requesting the ports.
                      Parameter is optional, if not provided, default value is environment variable MODULE_ID.
    :param keep_existing: If True, keep the existing port range for the module.
    :return: A tuple (start_port, end_port) if allocation is successful, None otherwise.
    """

    if module_id == "":
        module_id = os.environ['MODULE_ID']

    node_id = os.environ['NODE_ID']
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='allocate-ports',
        data={
            'ports': ports_number,
            'module_id': module_id,
            'protocol': protocol,
            'keep_existing': keep_existing
        },
        extra={'isNotificationHidden': True},
    )
    
    if response['exit_code'] != 0:
        raise Exception(f"{response['error']}")
    
    return response['output']


def deallocate_ports(protocol: str, module_id: str=""):
    """
    Deallocate the ports for a given module.

    :param protocol: Protocol type ('tcp' or 'udp').
    :param module_id: Name of the module whose ports are to be deallocated.
                      Parameter is optional, if not provided, default value is environment variable MODULE_ID.
    :return: A tuple (start_port, end_port) if deallocation is successful, None otherwise.
    """

    if module_id == "":
        module_id = os.environ['MODULE_ID']

    node_id = os.environ['NODE_ID']
    response = agent.tasks.run(
        agent_id=f'node/{node_id}',
        action='deallocate-ports',
        data={
            'module_id': module_id,
            'protocol': protocol
        }
    )
    
    if response['exit_code'] != 0:
        raise Exception(f"{response['error']}")
    
    return response['output']

def certificate_event_matches(event, name):
    """Check if the event is relevant for name. The check considers also
    wildcard matches.

    :param event: The payload of certificate-changed event.
    :param name: The name to check for a match.
    :return: a boolean, True if event is relevant for name, False otherwise.
    """
    node_id = os.environ['NODE_ID']
    if node_id != str(event['node_id']):
        return False # ignore events from other nodes
    try:
        # calculate a wildcard for name
        wildcard = '*.' + name.split(".", 1)[1]
    except IndexError:
        wildcard = None
    if name in event['names']:
        return True
    elif wildcard and wildcard in event['names']:
        return True
    else:
        return False

def get_certificate_and_key(name):
    """Get the certificate and private key for the given name.
    :param name: Get a certificate for the name.
    :return: A tuple (scert, skey) with the file contents of certificate
        and private key, respectively.
    """
    node_id = os.environ['NODE_ID']

    response = agent.tasks.run(
        agent_id=resolve_agent_id("traefik@node"),
        action='get-certificate',
        data={ 'fqdn': name },
        extra={'isNotificationHidden': True},
    )
    if response['exit_code'] != 0:
        raise Exception(f"{response['error']}")

    scert = base64.b64decode(response['output']['certificates'][0]['cert']).decode('utf-8')
    skey = base64.b64decode(response['output']['certificates'][0]['key']).decode('utf-8')

    return (scert, skey)

def _call_traefik_action(action, data, error_passthrough=True, agent_id=None):
    """
    Call an action on the node's Traefik instance via agent.tasks.run.

    :param action: The name of the action to call (str).
    :param data: The data payload to send with the action (dict).
    :param error_passthrough: If True, aborts the caller and prints error/output on failure (bool, default True).
    :param agent_id: The agent ID to use. If None, resolves to 'traefik@node' (str or None).
    :return: The response dictionary from agent.tasks.run.
    """
    if not agent_id:
        agent_id = resolve_agent_id('traefik@node')
    # Traefik endpoint
    response = agent.tasks.run(
        agent_id=agent_id,
        action=action,
        data=data,
        extra={'isNotificationHidden': True},
    )
    if error_passthrough and response['exit_code'] != 0:
        if response['exit_code'] > 1 and response['exit_code'] < 30:
            agent.set_status('validation-failed')
        print(response['error'], end='', file=sys.stderr)
        json.dump(response['output'], fp=sys.stdout)
        sys.exit(response['exit_code'])
    return response

def set_route(data, error_passthrough=True, agent_id=None):
    """Call set-route action on the node's Traefik instance.
    If an error occurs the caller is aborted, echoing the set-route error
    and output messages."""
    if error_passthrough:
        data.setdefault('lets_encrypt_check', True)
        data.setdefault('lets_encrypt_cleanup', True)
    return _call_traefik_action('set-route', data, error_passthrough, agent_id)

def set_certificate(data, error_passthrough=True, agent_id=None):
    """Call set-certificate action on the node's Traefik instance.
    If an error occurs the caller is aborted, echoing the set-certificate
    error and output messages."""
    return _call_traefik_action('set-certificate', data, error_passthrough, agent_id)

def get_route(route_id, agent_id=None):
    """Call get-route action on the node's Traefik instance.
    The route is returned as a dictionary. If the route is not found, an
    empty dictionary is returned."""
    if not agent_id:
        agent_id = resolve_agent_id('traefik@node')
    response = agent.tasks.run(
        agent_id=agent_id,
        action='get-route',
        data={"instance": route_id},
        extra={'isNotificationHidden': True},
    )
    if response['exit_code'] != 0:
        return dict()
    return response['output'] or dict()

def get_certificate(fqdn, agent_id=None):
    """Call get-certificate action on the node's Traefik instance.
    The result is a dictionary corresponding to the action's output
    format. If an error occurs an empty dict is returned."""
    if not agent_id:
        agent_id = resolve_agent_id('traefik@node')
    response = agent.tasks.run(
        agent_id=agent_id,
        action='get-certificate',
        data={"fqdn": fqdn},
        extra={'isNotificationHidden': True},
    )
    if response['exit_code'] != 0:
        return dict()
    return response['output'] or dict()
