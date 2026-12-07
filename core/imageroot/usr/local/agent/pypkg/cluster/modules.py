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

import os
import json
import agent
import semver
import urllib
import os.path
import urllib
import requests, urllib3.util
import hashlib
from glob import glob
import sys
import subprocess
import datetime
import time
import cluster.userdomains
import copy
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

DEFAULT_PRIORITY_OFFICIAL = 100
DEFAULT_PRIORITY_NETHFORGE = 80
DEFAULT_PRIORITY_COMMUNITY = 50
MIN_REPOSITORY_PRIORITY = 0
MAX_REPOSITORY_PRIORITY = 1000

MODULE_REPOSITORY_KEY = "cluster/module_repository"
MODULE_VERSION_TRACK_KEY = "cluster/module_version_track"

_MAJOR_TRACK_RE = re.compile(r"^(?:0|[1-9][0-9]*)\.x$", re.ASCII)
_MINOR_TRACK_RE = re.compile(r"^(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.x$", re.ASCII)


def default_repository_priority(repo_name, repo_url=""):
    """Return the default numeric priority for a repository (higher wins).

    When repo_url is provided, official/NethForge tiers are trusted based on
    authority hostname (or the built-in 'default' repo name for custom mirrors)
    so untrusted community URLs cannot escalate priority via reserved names.
    """
    if repo_name == "__local__":
        return 0
    hostname = ""
    if repo_url:
        try:
            hostname = (urllib.parse.urlparse(repo_url).hostname or "").lower()
        except Exception:
            hostname = ""
        if hostname in ("distfeed.nethserver.org", "subscription.nethserver.com") or repo_name == "default":
            return DEFAULT_PRIORITY_OFFICIAL
        if hostname == "forge.nethserver.org":
            return DEFAULT_PRIORITY_NETHFORGE
        return DEFAULT_PRIORITY_COMMUNITY
    if repo_name in ("default", "subscription"):
        return DEFAULT_PRIORITY_OFFICIAL
    if repo_name == "nethforge":
        return DEFAULT_PRIORITY_NETHFORGE
    return DEFAULT_PRIORITY_COMMUNITY


def _resolve_effective_repo(pinned_repo, available_repo_names, primary_repo, has_sub):
    """Resolve (effective_repo_name, repository_missing) for an instance.

    Maps official repo transitions seamlessly in both 'latest' and 'managed' views:
    - default -> subscription when a subscription is active
    - subscription -> default after a subscription is terminated
    Never falls back to another repository when an explicit pin is unavailable.
    """
    if pinned_repo:
        if pinned_repo in available_repo_names:
            return pinned_repo, False
        if pinned_repo == "default" and has_sub and "subscription" in available_repo_names:
            return "subscription", False
        if pinned_repo == "subscription" and not has_sub and "default" in available_repo_names:
            return "default", False
        return None, True
    if primary_repo and primary_repo != "__local__" and primary_repo in available_repo_names:
        return primary_repo, False
    return None, False


def get_repository_priority(repo_name, repo_hash):
    """Read the effective integer priority for a repository hash from Redis."""
    raw = (repo_hash or {}).get("priority")
    if raw is not None and str(raw).strip() != "":
        try:
            prio = int(str(raw).strip())
            return max(MIN_REPOSITORY_PRIORITY, min(MAX_REPOSITORY_PRIORITY, prio))
        except (ValueError, TypeError):
            pass
    return default_repository_priority(repo_name, (repo_hash or {}).get("url", ""))


def is_valid_version_track(track):
    """Validate a per-instance version track policy string.

    Accepted values:
    - "" (empty): follow latest compatible release
    - "<major>.x": stay on the given major release line
    - "<major>.<minor>.x": stay on the given major.minor release line
    - "=<semver>": pin to an exact semantic version
    """
    if not isinstance(track, str):
        return False
    value = track.strip()
    if value == "":
        return True
    if _MAJOR_TRACK_RE.match(value) or _MINOR_TRACK_RE.match(value):
        return True
    if value.startswith("=") and len(value) > 1:
        try:
            semver.Version.parse(value[1:])
            return True
        except Exception:
            return False
    return False


def version_matches_track(version_obj, track):
    """Return True if a parsed semver.Version satisfies the configured track."""
    if not track:
        return True
    value = str(track).strip()
    if not value:
        return True
    if value.startswith("="):
        try:
            pinned = semver.Version.parse(value[1:])
        except Exception:
            return False
        return version_obj == pinned
    if _MAJOR_TRACK_RE.match(value):
        return version_obj.major == int(value[:-2])
    if _MINOR_TRACK_RE.match(value):
        major_str, minor_str = value[:-2].split(".", 1)
        return version_obj.major == int(major_str) and version_obj.minor == int(minor_str)
    print(agent.SD_WARNING + f"Ignoring unknown/corrupted version_track '{value}'", file=sys.stderr)
    return False

_repo_testing_cache = {}
def _repo_has_testing_flag(rdb, repo_name):
    """Retrieve from Redis the testing flag of repo_name one time, then read it from a cache."""
    global _repo_testing_cache
    if repo_name not in _repo_testing_cache:
        _repo_testing_cache[repo_name] = rdb.hget(f'cluster/repository/{repo_name}', 'testing') == "1"
    return _repo_testing_cache[repo_name]

_repo_view = None
def select_repo_view(view_name):
    """Change the module global configuration to send HTTP requests for a
    specific view to the metadata HTTPS service. Returned contents depend
    on the server side policy. By default, the sent value is "latest": use
    this function to change it, but do not call it more than one time in
    the same Python script and call it before any other function of this
    Python package."""
    global _repo_view
    if _repo_view is None:
        _repo_view = view_name
    else:
        raise Exception(f"View {_repo_view} is already selected. The view cannot be selected more than one time in the same script.")

def get_repo_view():
    """Return the selected the repository view. See
    selected_repo_view()."""
    global _repo_view
    if _repo_view is None:
        return 'latest'
    return _repo_view

def _urljoin(base_path, *args):
    '''replace urllib.parse.joinurl because it doesn't handle multiple parameters
    '''
    parts = [base_path]
    for arg in args:
        # also make sure to escape special chars using quote
        parts.append(urllib.parse.quote(arg))
    return "/".join(part.strip("/") for part in parts)

def _get_downloaded_logos():
    logos = {}
    # Search for log inside all caches
    for app in glob("/var/lib/nethserver/cluster/ui/apps/*"):
        src_logos = glob(f'{app}/img/*logo*png')
        if len(src_logos) > 0:
            logo = src_logos[0].removeprefix("/var/lib/nethserver/cluster/ui/")
            logos[os.path.basename(app)] = logo
    return logos

def _calc_certification_level(package, has_subscription=False):
    if package['repository_authority'] in ["distfeed.nethserver.org", "subscription.nethserver.com"]:
        certification_level = 3
    elif package['repository_authority'] == "forge.nethserver.org":
        certification_level = 2
    else:
        certification_level = 1
    # If we trust the repo metadata, elevate up to level 5
    if certification_level == 3:
        if package["source"].startswith("ghcr.io/nethserver/") or package["source"].startswith("ghcr.io/nethesis/"):
            certification_level = 5 if has_subscription else 4
    return certification_level

def _parse_repository_metadata(repository_name, repository_url, repository_updated, metadata):
    try:
        repodata = json.loads(metadata)
    except Exception as ex:
        print(agent.SD_WARNING + f"Unable to parse metadata of repository {repository_name} at {repository_url}:", ex, file=sys.stderr)
        return []
    modules = []
    for package in repodata:
        package["repository"] = repository_name
        package["repository_updated"] = repository_updated
        try:
            package['repository_authority'] = urllib.parse.urlparse(repository_url).hostname
        except Exception as ex:
            package['repository_authority'] = ""
            print(agent.SD_WARNING + f"Unable to parse repository {repository_name} URL: {repository_url}", ex, file=sys.stderr)
        # Set absolute path for logo
        if package["logo"]:
            package["logo"] = _urljoin(repository_url, package["id"], package["logo"])
        else:
            package["logo"] = "" # convert None to empty string
        # Set absolute path for screenshots
        screenshots = []
        for s in package["screenshots"]:
           screenshots.append(_urljoin(repository_url, package["id"], s))
        package["screenshots"] = screenshots
        modules.append(package)
    return modules

def _get_http_session():
    osession = requests.Session()
    osession.headers= {
        'User-Agent': 'ns8-downloader', # DO Spaces blocks Python UA
    }
    return osession

def _list_repository_modules(rdb, repository_name, repository_url):
    cache_key = f'cluster/repository_cache/{repository_name}'
    hcache = rdb.hgetall(cache_key)
    if hcache.get('error'):
        # A request already failed for this repository a short time ago
        # (see below): skip the remote query instead of paying its
        # timeout again, e.g. on the next list-modules call right after
        # this one.
        return []
    repo_view = get_repo_view()
    if not hcache or hcache.get('repo_view') != repo_view:
        url = _urljoin(repository_url, "repodata.json")
        hsubscription = rdb.hgetall("cluster/subscription") or None
        try:
            with _get_http_session() as osession:
                if hsubscription and url.startswith("https://subscription.nethserver.com/"):
                    # Send system_id for HTTP Basic authentication
                    osession.auth = (hsubscription["system_id"], hashlib.sha256(hsubscription["auth_token"].encode()).hexdigest())
                view_timeout = 4 if repo_view == 'latest' else 10
                resp = osession.get(url, params={"view": repo_view}, timeout=view_timeout)
                repodata_raw = resp.text
                updated = resp.headers.get('Last-Modified', "")
        except Exception as ex:
            print(f"Fetching {url}:", ex, file=sys.stderr)
            # If repository is not accessible or invalid, just return an
            # empty array, and replace the cache entry with a short-lived
            # error marker in the same key, so a burst of near-simultaneous
            # calls does not each pay the same timeout again.
            rdb.delete(cache_key)
            rdb.hset(cache_key, mapping={"error": "1"})
            rdb.expire(cache_key, 60)
            return []
        hcache = {"data": repodata_raw, "updated": updated, "repo_view": repo_view}
    modules = _parse_repository_metadata(repository_name, repository_url, hcache['updated'], hcache['data'])
    # Save inside the cache if data is valid
    if modules:
        # Clear any stale "error" marker left by a previous failed
        # attempt before writing the successful result: hset() merges
        # fields into the existing hash, it does not replace it.
        rdb.delete(cache_key)
        # Save also repodata file date
        rdb.hset(cache_key, mapping=hcache)
        # Set cache expiration to 3600 seconds
        rdb.expire(cache_key, 3600)
    return modules

class LatestModuleLookupError(Exception):
    pass

def _resolve_latest_module(module, rdb, repository=None):
    """Find most recent version of the given module and its repository name.

    When repository is given, restrict lookup strictly to that repository's offer.
    For 'core', require a trusted official repository (certification_level >= 3
    or repository in ('default', 'subscription')).
    """
    for m in list_available(rdb, skip_core_modules=False):
        if m["source"] != module and m["id"] != module:
            continue
        if repository:
            for offer in m.get("repositories", []):
                if offer["name"] != repository or not offer.get("versions"):
                    continue
                if module == "core" and offer.get("certification_level", 0) < 3 and offer["name"] not in ("default", "subscription"):
                    continue
                return m["source"] + ':' + offer["versions"][0]["tag"], offer["name"]
            continue
        if len(m['versions']) > 0:
            if module == "core" and m.get("certification_level", 0) < 3 and m.get("repository") not in ("default", "subscription"):
                continue
            # We assume at index 0 we find the latest tag:
            return m["source"] + ':' + m['versions'][0]['tag'], m.get("repository")

    raise LatestModuleLookupError(module)

def get_latest_module(module, rdb):
    """Find most recent version of the given module
    """
    image_url, _repo_name = _resolve_latest_module(module, rdb)
    return image_url

def _parse_version_object(v):
    try:
        vinfo = semver.Version.parse(v)
    except:
        vinfo = semver.Version(0)
    return vinfo

def _synthesize_module_version(minstance):
    """From an installed module instance, synthesize module version for
    repository metadata, or fall back to a safe default."""
    inspect_labels = {}
    image_url = minstance["source"] + ':' + minstance["version"]
    # Extract image labels
    try:
        with subprocess.Popen(['podman', 'image', 'inspect', image_url], stdout=subprocess.PIPE, stderr=sys.stderr) as proc:
            inspect = json.load(proc.stdout)
            inspect_labels = inspect[0]['Labels']
    except Exception as ex:
        print(agent.SD_WARNING + "_synthesize_module_version:", ex, file=sys.stderr)
    # Extract the prerelease flag:
    try:
        testing = bool(semver.Version.parse(minstance["version"]).prerelease)
    except:
        testing = True
    inspect_labels.setdefault("org.nethserver.images", image_url)
    return {
        "tag": minstance["version"],
        "testing": testing,
        "labels": inspect_labels,
    }

def _fetch_metadata_json(module_id, image_name):
    """Synthesize repository metadata from the local metadata.json
    file, or fall back to safe defaults."""
    path_prefix = '/var/lib/nethserver/cluster/ui/'
    repository_updated_timestamp = 'Thu Jun 13 01:00:00 AM UTC 2024'
    try:
        with open(f"{path_prefix}apps/{module_id}/metadata.json") as mfd:
            # Read modification timestamp of the .json file:
            repository_updated_timestamp = datetime.datetime.utcfromtimestamp(os.fstat(mfd.fileno()).st_mtime).ctime()
            ometadata = json.load(mfd)
    except Exception as ex:
        print(agent.SD_INFO + "_fetch_metadata_json/open:", ex, file=sys.stderr)
        ometadata = {
            "id": image_name,
            "name": image_name.capitalize(),
            "description": {"en": ""},
            "categories": [],
            "logo": "",
            "authors": [],
            "docs": {
                "documentation_url": "",
                "code_url": "",
                "bug_url": "",
            },
        }
    ometadata.setdefault("screenshots", [])
    ometadata.setdefault("repository", "__local__")
    ometadata.setdefault("repository_updated", repository_updated_timestamp)
    ometadata.setdefault("repository_authority", "__local__")
    ometadata["certification_level"] = 0
    ometadata["rootfull"] = False
    try:
        ometadata['logo'] = glob(f'{path_prefix}apps/{module_id}/img/*logo*png')[0].removeprefix(path_prefix)
    except Exception as ex:
        ometadata['logo'] = ""
        print(agent.SD_INFO + "_fetch_metadata_json/glob:", ex, file=sys.stderr)
    return ometadata

def _tag_is_stable(tag):
    """Return true if the tag string represents a Semver stable release"""
    try:
        return not bool(semver.Version.parse(tag).prerelease)
    except:
        pass
    return False

def _min_core_ok(modver, leader_core_version):
    try:
        min_core = semver.Version.parse(modver['labels']['org.nethserver.min-core'])
    except:
        min_core = semver.Version(0)
    return leader_core_version >= min_core

def _evaluate_module_package(rdb, omod, leader_core_version, hsubscription, testing_enabled=None):
    """Filter versions and compute certification/rootfull metadata for one repo package."""
    if testing_enabled is None:
        testing_enabled = _repo_has_testing_flag(rdb, omod["repository"])
    raw_versions = list(omod["versions"])
    is_core_module = any(
        'core_module' in (v.get('labels') or {}).get('org.nethserver.flags', '')
        for v in raw_versions
    )
    versions = list(raw_versions)
    if not testing_enabled:
        # Ignore testing releases for new installations:
        versions = list(filter(lambda v: _tag_is_stable(v["tag"]), versions))
    # Check the min-core label compatibility:
    omod_core_compat_versions = list(filter(lambda v: _min_core_ok(v, leader_core_version), versions))
    no_version_reason = None
    if not versions:
        # No stable versions at all
        print(f"Application {omod['source']} has no stable versions.", file=sys.stderr)
        versions = []
        no_version_reason = {
            "message": "no_app_version",
            "params": {
                "app_name": omod['name'],
                "app_repository": omod.get("repository", "unknown"),
            },
        }
    elif not omod_core_compat_versions:
        # There are no compatible versions because current core is too old
        try:
            core_min_required = str(min(list(map(lambda mv: semver.Version.parse(mv['labels']['org.nethserver.min-core']), versions))))
        except:
            core_min_required = "0.0.0"
        print(f"Application {omod['source']} has no version suitable for the installed Core {leader_core_version}. Minimum Core requirement is {core_min_required}.", file=sys.stderr)
        versions = []
        no_version_reason = {
            "message": "core_version_too_low",
            "params": {
                "core_cur": str(leader_core_version),
                "core_min": str(core_min_required),
            },
        }
    else:
        versions = omod_core_compat_versions

    cert_level = _calc_certification_level(omod, bool(hsubscription))
    try:
        package_is_rootfull = versions[0]["labels"]["org.nethserver.rootfull"] == "1"
    except:
        package_is_rootfull = False
    # Block untrusted rootfull versions (including subversions) if a subscription is active
    if hsubscription and cert_level < 3 and versions:
        non_rootfull = [
            v for v in versions
            if (v.get("labels") or {}).get("org.nethserver.rootfull") != "1"
        ]
        if not non_rootfull:
            package_is_rootfull = True
            versions = []
            no_version_reason = {
                "message": "rootfull_certification_level_too_low",
                "params": {
                    "certification_cur": str(cert_level),
                    "certification_min": "3",
                },
            }
        else:
            versions = non_rootfull
            package_is_rootfull = False
    return versions, no_version_reason, cert_level, package_is_rootfull, is_core_module

def list_available(rdb, skip_core_modules=False):
    """Iterate over enabled repositories and return available modules respecting repository priority
    while preserving per-repository offers so lower-priority repositories are never silently discarded."""
    hsubscription = rdb.hgetall("cluster/subscription") or None
    leader_core_version = _get_leader_core_version()
    available_by_source, by_repo, repo_meta = _collect_available_modules_by_repo(rdb)
    modules = []
    for source, omod in available_by_source.items():
        primary_repo_name = omod["repository"]
        primary_meta = repo_meta.get(primary_repo_name)
        versions, no_version_reason, cert_level, package_is_rootfull, is_core_module = _evaluate_module_package(
            rdb,
            omod,
            leader_core_version,
            hsubscription,
            testing_enabled=primary_meta["testing"] if primary_meta else None,
        )
        # Preserve every enabled repository offering this source (ordered by priority)
        repo_offers = []
        any_offer_is_core = is_core_module
        for rname, rpkg in by_repo.get(source, {}).items():
            rmeta = repo_meta.get(rname, {})
            rtesting = rmeta["testing"] if "testing" in rmeta else _repo_has_testing_flag(rdb, rname)
            rprio = rmeta["priority"] if "priority" in rmeta else default_repository_priority(rname, rmeta.get("url", ""))
            if rname == primary_repo_name:
                rvers, rreason, rcert, rrootfull, rcore = (
                    versions,
                    no_version_reason,
                    cert_level,
                    package_is_rootfull,
                    is_core_module,
                )
            else:
                rvers, rreason, rcert, rrootfull, rcore = _evaluate_module_package(
                    rdb,
                    rpkg,
                    leader_core_version,
                    hsubscription,
                    testing_enabled=rtesting,
                )
            if rcore:
                any_offer_is_core = True
            offer = {
                "name": rname,
                "priority": rprio,
                "testing": bool(rtesting),
                "certification_level": rcert,
                "rootfull": rrootfull,
                "versions": rvers,
            }
            if rreason is not None:
                offer["no_version_reason"] = rreason
            repo_offers.append(offer)

        if skip_core_modules and any_offer_is_core:
            continue # core modules are ignored
        omod["versions"] = versions
        if no_version_reason is not None:
            omod["no_version_reason"] = no_version_reason
        else:
            omod.pop("no_version_reason", None)
        omod["certification_level"] = cert_level
        omod["rootfull"] = package_is_rootfull
        omod["priority"] = primary_meta["priority"] if primary_meta else default_repository_priority(primary_repo_name)
        omod["repositories"] = repo_offers
        modules.append(omod)
    return modules

def _get_enabled_repositories_with_meta(rdb):
    """Return enabled repositories as list of (name, url, priority, testing) tuples,
    sorted by (priority, name) descending so higher numeric priority wins and Z->A
    acts only as a deterministic tie-breaker."""
    if get_repo_view() == 'managed' and _has_subscription(rdb):
        # Automatic updates of a subscribed cluster always come from the
        # subscription repository, regardless of the repository
        # configuration: it might not reflect the subscription status,
        # for instance after a cluster restore.
        return [("subscription", "https://subscription.nethserver.com/distfeed/", DEFAULT_PRIORITY_OFFICIAL, False)]
    entries = []
    for krepo in rdb.scan_iter('cluster/repository/*'):
        nrepo = krepo.removeprefix("cluster/repository/")
        repo = rdb.hgetall('cluster/repository/' + nrepo) or {}
        # Skip non-enabled repositories
        if repo.get("status", "0") != "1":
            continue
        prio = get_repository_priority(nrepo, repo)
        testing = repo.get("testing", "0") == "1"
        entries.append((nrepo, repo["url"], prio, testing))
    # Sort by numeric priority descending, with reverse-alphabetical name as tie-breaker:
    entries.sort(key=lambda item: (item[2], item[0]), reverse=True)
    return entries

def _get_enabled_repositories(rdb):
    """Return the list of (name, url) tuples of enabled repositories,
    sorted by priority, where the first item has higher priority."""
    return [(name, url) for name, url, _prio, _testing in _get_enabled_repositories_with_meta(rdb)]

def _collect_available_modules_by_repo(rdb, include_local=True):
    """Fetch every enabled repository concurrently and return:
    - modules: dict[source -> primary package metadata (highest priority repo)]
    - by_repo: dict[source -> OrderedDict-like dict[repo_name -> package metadata]]
    - repo_meta: dict[repo_name -> {url, priority, testing}]
    """
    modules = {}
    by_repo = {}
    enabled_repos = _get_enabled_repositories_with_meta(rdb)
    repo_meta = {
        nrepo: {"url": url, "priority": prio, "testing": testing}
        for nrepo, url, prio, testing in enabled_repos
    }

    # Fetch every enabled repository concurrently: sequentially, one
    # unreachable repository burns its own connect/read timeout on top of
    # every other request, stalling the whole lookup for tens of seconds.
    repo_modules = {}
    with ThreadPoolExecutor() as pool:
        futures = {
            pool.submit(_list_repository_modules, rdb, nrepo, url): nrepo
            for nrepo, url, _prio, _testing in enabled_repos
        }
        for future in as_completed(futures):
            repo_modules[futures[future]] = future.result()

    # Merge results in priority order while retaining every repository's own
    # package record in by_repo so no repository's versions are discarded.
    for nrepo, _url, _prio, _testing in enabled_repos:
        for rmod in repo_modules[nrepo]:
            rmod['versions'].sort(key=lambda v: _parse_version_object(v["tag"]), reverse=True)
            # Set the general release note URL if the code URL is a GitHub repository
            if rmod['docs']['code_url'].startswith("https://github.com/") and 'relnotes_url' not in rmod['docs']:
                rmod['docs']['relnotes_url'] = f"{rmod['docs']['code_url']}/releases"
            by_repo.setdefault(rmod["source"], {})[nrepo] = rmod
            if rmod["source"] not in modules:
                modules[rmod["source"]] = copy.deepcopy(rmod)

    if include_local:
        # Integrate the available set with instances that do not belong to any
        # repository. They can be found in the "installed" dict:
        for module_source, module_instances in list_installed(rdb).items():
            if module_source in modules:
                continue
            _, image_name = module_source.rsplit("/", 1)
            vmetadata = _fetch_metadata_json(module_instances[0]['id'], image_name)
            vmetadata["versions"] = list(_synthesize_module_version(oinst) for oinst in module_instances)
            vmetadata["versions"].sort(key=lambda v: _parse_version_object(v["tag"]), reverse=True)
            vmetadata["source"] = module_source
            vmetadata["id"] = image_name
            modules[module_source] = vmetadata
    return modules, by_repo, repo_meta

def _get_available_modules(rdb):
    modules, _by_repo, _repo_meta = _collect_available_modules_by_repo(rdb)
    return modules

def list_installed(rdb, skip_core_modules = False):
    installed = {}
    logos = _get_downloaded_logos()
    hmodules = rdb.hgetall("cluster/module_node") or {}
    hnode_names = {}
    for node_id in set(hmodules.values()):
        hnode_names[node_id] = rdb.get(f'node/{node_id}/ui_name') or ""
    for module_id in hmodules.keys():
        try:
            mflags = list(rdb.smembers(f'module/{module_id}/flags'))
            if skip_core_modules and 'core_module' in mflags:
                continue # ignore core modules as requested
            menv = rdb.hgetall(f'module/{module_id}/environment') or {}
            msource, mtag = menv['IMAGE_URL'].rsplit(":", 1)
            mnode_id = hmodules[module_id]
            hinstance = {
                'id': module_id,
                'source': msource,
                'version': mtag,
                'module': msource.rsplit("/", 1)[1],
                'ui_name': rdb.get(f'module/{module_id}/ui_name') or "",
                'ui_note': rdb.get(f'module/{module_id}/ui_note') or "",
                'node': mnode_id,
                'node_ui_name': hnode_names[mnode_id],
                'logo': logos.get(module_id, ""),
                'digest': menv['IMAGE_DIGEST'],
                'flags': mflags,
            }
            installed.setdefault(msource, [])
            installed[msource].append(hinstance)
        except Exception as ex:
            print(agent.SD_ERR+f"Cannot fetch {module_id} attributes:", ex, file=sys.stderr)
            continue
    for instances in installed.values():
        instances.sort(key=lambda v: _parse_version_object(v["version"]), reverse=True)
    return installed

def _get_leader_core_tag():
    """Return the Podman core image tag string of the local leader node"""
    core_env = agent.read_envfile('/etc/nethserver/core.env')
    _, tag = core_env['CORE_IMAGE'].rsplit(":", 1)
    return tag

def _get_leader_core_version():
    """Return the local leader node semantic version. If this is not
    parsable, return 999.0.0"""
    try:
        leader_core_version = semver.parse_version_info(_get_leader_core_tag())
    except:
        leader_core_version = semver.Version(999)
    return leader_core_version

def get_disabled_updates_reason(rdb):
    """
    Returns a string describing why updates are disabled.
    If updates are enabled, returns an empty string.

    Possible return values:
    - "ns7_migration": Updates are disabled due to NS7 migration.
    - "": Updates are enabled.
    """

    min_seen = 43200 # (seconds), equivalent to 12 hours
    ts_now = int(time.time())
    system_uptime = min_seen

    # Parse the system uptime
    try:
        with open('/proc/uptime', 'r') as fiup:
            system_uptime = int(float(fiup.readline().split()[0]))
    except Exception as ex:
        print(agent.SD_ERR + "Failed to parse /proc/uptime", ex, file=sys.stderr)

    # Parse node last seen information from Wireguard interface wg0
    node_last_seen = {}
    try:
        with subprocess.Popen(['/usr/bin/wg', 'show', 'wg0', 'dump'], stdout=subprocess.PIPE, text=True) as proc:
            for line in proc.stdout.readlines():
                parts = line.rstrip().split("\t")
                try:
                    node_last_seen[parts[0]] = int(parts[4])
                except:
                    node_last_seen[parts[0]] = 0
    except Exception as ex:
        print(agent.SD_ERR + "Failed to parse wg0 status", ex, file=sys.stderr)

    # Inhibit updates if a NS7 node has joined the cluster. During NS7
    # migration, an NS7 node has the "nomodules" flag, indicating no NS8
    # modules can be installed on that node. As second condition, the NS7
    # node must be seen in the last 12 hours, or the system uptime is less
    # than 12 hours.
    for kflags in rdb.scan_iter('node/*/flags'):
        if rdb.sismember(kflags, 'nomodules'):
            knodevpn = kflags.removesuffix('/flags') + '/vpn'
            ovpn = rdb.hgetall(knodevpn) or {"public_key": "XXX"}
            node_seen_recently = ts_now - node_last_seen.get(ovpn['public_key'], 0) < min_seen
            uptime_is_unstable = system_uptime < min_seen
            if uptime_is_unstable or node_seen_recently:
                return "ns7_migration"
    return ""

def _compute_instance_update_candidates(versions, current_version, current_core, version_track, repo_testing, with_testing_update):
    """Evaluate all semver-greater, min-from/min-core-compatible upgrade targets."""
    update_candidate = None
    testing_update_candidate = None
    available_versions = []
    for aver in versions:
        try:
            available_version = semver.parse_version_info(aver['tag'])
        except:
            continue # skip non-semver available tag
        if available_version <= current_version:
            continue # ignore tags that do not update the current one
        try:
            minimum_version = semver.parse_version_info(aver['labels']['org.nethserver.min-from'])
        except:
            minimum_version = (0,0,0)
        if current_version < minimum_version:
            continue # Skip versions incompatible with instance version.
        try:
            minimum_core = semver.parse_version_info(aver['labels']['org.nethserver.min-core'])
        except:
            minimum_core = (0,0,0)
        if current_core < minimum_core:
            continue # Skip versions incompatible with core.
        in_track = (not version_track) or version_matches_track(available_version, version_track)
        if with_testing_update:
            available_versions.append({
                'tag': str(available_version),
                'testing': bool(available_version.prerelease),
                'in_track': in_track,
            })
        if not in_track:
            continue # ignore tags outside the instance's configured version track
        if update_candidate is None and (repo_testing or not available_version.prerelease):
            update_candidate = available_version
        if testing_update_candidate is None and with_testing_update and available_version.prerelease:
            testing_update_candidate = available_version
    return update_candidate, testing_update_candidate, available_versions

def list_updates(rdb, skip_core_modules=False, with_testing_update=False):
    if get_disabled_updates_reason(rdb) != "":
        return [] # updates are disabled
    updates = []
    installed_modules = list_installed(rdb, skip_core_modules)
    _available_modules, by_repo, repo_meta = _collect_available_modules_by_repo(rdb, include_local=False)
    module_repositories = rdb.hgetall(MODULE_REPOSITORY_KEY) or {}
    module_tracks = rdb.hgetall(MODULE_VERSION_TRACK_KEY) or {}
    has_sub = _has_subscription(rdb)
    leader_core_version = _get_leader_core_version()

    node_core_versions = _get_node_core_tags(rdb)
    flat_instance_list = list(mi for module_instances in installed_modules.values() for mi in module_instances)
    for instance in flat_instance_list:
        try:
            current_core = semver.parse_version_info(node_core_versions.get(instance["node"]))
        except:
            current_core = leader_core_version

        pinned_repo = (module_repositories.get(instance['id']) or '').strip()
        version_track = (module_tracks.get(instance['id']) or '').strip()
        repo_offers = by_repo.get(instance['source'], {})
        if not repo_offers:
            continue # skip instance if not available from any enabled repository
        primary_repo_name = next(iter(repo_offers.keys()), None)
        effective_repo, is_missing = _resolve_effective_repo(
            pinned_repo,
            set(repo_offers.keys()),
            primary_repo_name,
            has_sub,
        )
        if is_missing or not effective_repo:
            if pinned_repo:
                print(
                    agent.SD_WARNING
                    + f"Pinned repository '{pinned_repo}' for {instance['id']} ({instance['source']}) is disabled or unavailable; skipping updates.",
                    file=sys.stderr,
                )
            continue
        available_module = repo_offers[effective_repo]

        try:
            current_version = semver.parse_version_info(instance['version'])
        except:
            continue # skip development version: instance must be updated manually
        # Assuming the versions array is sorted in decreasing order, look
        # up update candidates for both stable and testing updates:
        repository_name = available_module['repository']
        repo_testing = repo_meta[repository_name]["testing"] if repository_name in repo_meta else _repo_has_testing_flag(rdb, repository_name)
        update_candidate, testing_update_candidate, available_versions = _compute_instance_update_candidates(
            available_module['versions'],
            current_version,
            current_core,
            version_track,
            repo_testing,
            with_testing_update,
        )

        # If a stable or testing candidate has been found, add this
        # instance to the updates list.
        if update_candidate:
            instance['update'] = str(update_candidate)
        if testing_update_candidate:
            instance['testing_update'] = str(testing_update_candidate)
        if 'update' in instance or 'testing_update' in instance:
            instance['repository'] = repository_name
            instance['version_track'] = version_track
            if with_testing_update:
                instance['available_versions'] = available_versions
            updates.append(instance)

    return updates

def _get_node_core_tags(rdb):
    hversions = {}
    for node_id in set(rdb.hvals("cluster/module_node")):
        image_url = rdb.hget(f'node/{node_id}/environment', 'IMAGE_URL')
        if not image_url:
            # If IMAGE_URL is not available the node core update may have
            # failed.
            print(agent.SD_WARNING+f"Cannot fetch IMAGE_URL of node {node_id}", file=sys.stderr)
            if node_id == os.getenv("NODE_ID"):
                # Leader node: fall back to tag read from the environment
                image_url = "ghcr.io/nethserver/core:" + _get_leader_core_tag()
            else:
                # Worker node: fall back to version 0
                image_url = "ghcr.io/nethserver/core:0.0.0"
        _, vtag = image_url.rsplit(":", 1)
        hversions[node_id] = vtag
    return hversions

def get_node_core_versions(rdb):
    htags = _get_node_core_tags(rdb)
    hversions = {}
    for node_id, tag in htags.items():
        try:
            ver = semver.Version.parse(tag)
        except:
            # If the tag is not a semver value, assume it is a branch tag,
            # representing a future release:
            ver = semver.Version(999)
        hversions[node_id] = ver
    return hversions

def list_core_modules(rdb):
    """List core modules and if they can be updated."""
    if get_disabled_updates_reason(rdb) == "":
        updates = list_updates(rdb, skip_core_modules=False)
        updates_are_active = True
    else:
        updates = []
        updates_are_active = False
    def _get_module_update(module_id):
        for oupdate in updates:
            if oupdate['id'] == module_id:
                return oupdate['update']
        return ""
    core_modules = {}
    try:
        _, latest_core = get_latest_module('core', rdb).rsplit(":", 1)
    except LatestModuleLookupError:
        latest_core = '0.0.0'
    def _calc_core_update(current, latest):
        try:
            vcur = semver.parse_version_info(current)
        except:
            vcur = semver.Version(999)
        try:
            vlatest = semver.parse_version_info(latest)
        except:
            vlatest = semver.Version(0)
        if updates_are_active and vlatest > vcur:
            return latest
        else:
            return ""
    for node_id, ntag in _get_node_core_tags(rdb).items():
        try:
            core_instance = {
                'id': 'core' + node_id,
                'version': ntag,
                'update': _calc_core_update(ntag, latest_core),
                'node_id': node_id,
                'node_ui_name': rdb.get(f'node/{node_id}/ui_name') or "",
            }
        except Exception as ex:
            print(agent.SD_ERR+f"Cannot fetch node {node_id} attributes:", ex, file=sys.stderr)
            continue
        core_modules.setdefault('core', {"name": 'core', "instances": []})
        core_modules['core']['instances'].append(core_instance)
    for module_source, instances in list_installed(rdb, skip_core_modules=False).items():
        _, image_name = module_source.rsplit("/", 1)
        # Filter out module instances without core_module flag:
        instances = [xinst for xinst in instances if 'core_module' in xinst.get('flags', [])]
        if not instances:
            continue # Ignore standard apps
        core_modules.setdefault(image_name, {"name": image_name, "instances": []})
        for instance in instances:
            core_modules[image_name]['instances'].append({
                "id": instance["id"],
                "version": instance["version"],
                "update": _get_module_update(instance['id']),
                "node_id": instance["node"],
                "node_ui_name": instance["node_ui_name"],
            })
    return list(core_modules.values())

def decorate_with_install_destinations(rdb, available_modules):
    """Decorate each item of available_modules list with
    install_destinations info. The available_modules list must be already
    decorated with decorate_with_installed(). This procedure has no return
    value, it modifies its argument directly."""
    node_core_versions = get_node_core_versions(rdb)
    leader_core_version = _get_leader_core_version()
    install_destinations = []
    for node_id in set(rdb.hvals("cluster/module_node")):
        snode_id = str(node_id)
        install_destinations.append({
            "node_id": int(node_id),
            "instances": 0,
            "eligible": True,
            "reject_reason": None,
            "core_version": str(node_core_versions.get(snode_id, leader_core_version)),
        })
    install_destinations.sort(key=lambda n: n["node_id"])
    for oamodule in available_modules:
        oamodule["install_destinations"] = copy.deepcopy(install_destinations)
        # Parse labels of the array first element
        try:
            max_per_node = int(oamodule["versions"][0]["labels"]["org.nethserver.max-per-node"])
        except:
            max_per_node = 9999
        try:
            min_core = semver.Version.parse(oamodule["versions"][0]["labels"]["org.nethserver.min-core"])
        except:
            min_core = semver.Version(0,0,0)
        # Find reject reasons in this loop:
        for mdest in oamodule["install_destinations"]:
            # max-per-node label check:
            count_instances = len(list(filter(lambda m: m["node"] == str(mdest["node_id"]), oamodule["installed"])))
            mdest["instances"] = count_instances
            if count_instances >= max_per_node:
                mdest["eligible"] = False
                mdest["reject_reason"] = {
                    "message": "max_per_node_limit",
                    "parameter": str(max_per_node),
                }
                continue
            # min-core label check:
            snode_id = str(mdest["node_id"])
            if snode_id in node_core_versions and node_core_versions[snode_id] < min_core:
                mdest["eligible"] = False
                mdest["reject_reason"] = {
                    "message": "min_core_requirement",
                    "parameter": str(min_core),
                }
                continue

def decorate_without_core_module_instances(rdb, available_modules):
    """Filter out installed instances with core_module flag"""
    for oamodule in available_modules:
        oamodule['installed'] = [xinst for xinst in oamodule['installed'] if 'core_module' not in xinst.get('flags', [])]

def decorate_with_installed(rdb, available_modules):
    """Decorate each item of available_modules list with an
    "installed" attribute. Each installed instance is further decorated
    with its automatic_updates, pinned repository, repository_missing,
    effective_repository, version_track, and server-validated
    available_versions metadata. This procedure has no return value, it
    modifies its argument directly."""
    installed = cluster.modules.list_installed(rdb, skip_core_modules = False)
    module_automatic_update = rdb.hgetall('cluster/module_automatic_update') or {}
    module_repositories = rdb.hgetall(MODULE_REPOSITORY_KEY) or {}
    module_tracks = rdb.hgetall(MODULE_VERSION_TRACK_KEY) or {}
    has_sub = _has_subscription(rdb)
    leader_core_version = _get_leader_core_version()
    node_core_versions = _get_node_core_tags(rdb)
    for oamodule in available_modules:
        oamodule["installed"] = installed.get(oamodule["source"], [])
        offers_by_name = {r["name"]: r for r in oamodule.get("repositories", [])}
        available_repo_names = set(offers_by_name.keys())
        primary_repo = oamodule.get("repository")
        if primary_repo == "__local__":
            primary_repo = None
        for oinstance in oamodule["installed"]:
            oinstance["automatic_updates"] = module_automatic_update.get(oinstance["id"], "1") == "1"
            pinned_repo = (module_repositories.get(oinstance["id"]) or "").strip()
            version_track = (module_tracks.get(oinstance["id"]) or "").strip()
            effective_repo, repo_missing = _resolve_effective_repo(
                pinned_repo,
                available_repo_names,
                primary_repo,
                has_sub,
            )
            oinstance["repository"] = pinned_repo or None
            oinstance["repository_missing"] = repo_missing
            oinstance["effective_repository"] = effective_repo
            oinstance["version_track"] = version_track
            eligible_versions = []
            if effective_repo and not repo_missing and effective_repo in offers_by_name:
                offer = offers_by_name[effective_repo]
                try:
                    cur_ver = semver.parse_version_info(oinstance["version"])
                except Exception:
                    cur_ver = None
                if cur_ver is not None:
                    try:
                        cur_core = semver.parse_version_info(node_core_versions.get(oinstance["node"]))
                    except Exception:
                        cur_core = leader_core_version
                    _upd, _tupd, eligible_versions = _compute_instance_update_candidates(
                        offer.get("versions", []),
                        cur_ver,
                        cur_core,
                        version_track,
                        bool(offer.get("testing")),
                        with_testing_update=True,
                    )
            oinstance["available_versions"] = eligible_versions

def decorate_with_updates(rdb, available_modules):
    """Decorate each item of available_modules list with an
    "updates" attribute. This procedure has no return value, it modifies
    its argument directly."""
    updates = cluster.modules.list_updates(rdb, skip_core_modules=True, with_testing_update=True)
    for oamodule in available_modules:
        oamodule["updates"] = list(filter(lambda mup: mup["source"] == oamodule["source"], updates))

def _apply_updates_is_active(rdb):
    """Return True if the cluster-wide automatic updates timer is active,
    reading the cluster/apply_updates.is_active Redis key."""
    return rdb.hget('cluster/apply_updates', 'is_active') == '1'

def _has_subscription(rdb):
    """Return True if the cluster has an active Nethesis subscription.
    This is a private copy of agent.facts.has_subscription(): this module
    intentionally avoids depending on other packages, since it is a
    critical component and an import error here can permanently isolate
    the system."""
    provider = rdb.hget('cluster/subscription', 'provider')
    return provider in ["nscom", "nsent"]

def decorate_with_automatic_updates(rdb, available_modules):
    """Decorate each item of available_modules list with the cluster-wide
    automatic updates and subscription status. They are global flags
    repeated for every module because of the array output format
    limitation."""
    apply_updates_is_active = _apply_updates_is_active(rdb)
    subscription_is_active = _has_subscription(rdb)
    for oamodule in available_modules:
        oamodule['apply_updates_is_active'] = apply_updates_is_active
        oamodule['subscription_is_active'] = subscription_is_active

def filter_automatic_updates(rdb, updates):
    """Given a list of update objects as returned by list_updates(), keep
    only the instances whose automatic_updates policy is enabled,
    reading the cluster/module_automatic_update Redis HASH (values "1"/"0"),
    keyed by instance id, defaulting to enabled when unset. Excluded
    instances are logged to stderr."""
    module_automatic_update = rdb.hgetall('cluster/module_automatic_update') or {}
    filtered_updates = []
    for uo in updates:
        if module_automatic_update.get(uo['id'], "1") == "1":
            filtered_updates.append(uo)
        else:
            print(agent.SD_INFO + f"Skipping update of {uo['id']} ({uo['source']}:{uo['update']}): automatic updates disabled by policy", file=sys.stderr)
    return filtered_updates
