#!/bin/bash

set -e
cleanup_list=()
trap 'rm -rf "${cleanup_list[@]}"' EXIT
images=()
repobase="${REPOBASE:-ghcr.io/nethserver}"

# Reuse existing gobuilder-core container, to speed up builds
if ! buildah containers --format "{{.ContainerName}}" | grep -q gobuilder-core; then
    echo "Pulling Golang runtime..."
    golang_cache_path="${PWD}/.golang-cache"
    mkdir -vp "${golang_cache_path}/{mcache,bcache}"
    buildah from --name gobuilder-tmp docker.io/library/golang:1.26.10-bookworm
    buildah config --env GOCACHE=/var/lib/misc/bcache --env GOMODCACHE=/var/lib/misc/mcache gobuilder-tmp
    buildah commit --rm gobuilder-tmp gobuilder-image
    buildah from --name gobuilder-core \
        -v "${golang_cache_path}:/var/lib/misc:z" \
        -v "${PWD}:/usr/src/core:z" \
        localhost/gobuilder-image
fi

# Node.js 25+ no longer ships Corepack, install it from npm
# renovate: datasource=npm packageName=corepack
corepack_version=0.36.0

# Reuse existing nodebuilder-core container, to speed up builds
if ! buildah containers --format "{{.ContainerName}}" | grep -q nodebuilder-core; then
    echo "Pulling NodeJS runtime..."
    buildah from --name nodebuilder-core -v "${PWD}:/usr/src/core:z" docker.io/library/node:24.11.1-slim
    buildah run nodebuilder-core sh -c "npm install -g corepack@${corepack_version} && corepack enable"
fi

echo "Build statically linked Go binaries..."
echo "1/3 agent..."
buildah run --env "CGO_ENABLED=0" gobuilder-core sh -c "cd /usr/src/core/agent && go build -v ."

echo "2/3 api-server and api-server-logs..."
# Statically link libraries and disable Sqlite extensions that expect a dynamic loader (not portable across distros)
# Ref https://www.arp242.net/static-go.html
buildah run --env "CGO_ENABLED=1" gobuilder-core sh -c "cd /usr/src/core/api-server && go build -ldflags='-extldflags=-static' -tags sqlite_omit_load_extension -v api-server.go"
buildah run --env "CGO_ENABLED=0" gobuilder-core sh -c "cd /usr/src/core/api-server && go build -v api-server-logs.go"

echo "3/3 api-moduled..."
buildah run --env "CGO_ENABLED=0" gobuilder-core sh -c "cd /usr/src/core/api-moduled && go build -v ."

echo "Build static UI files with node..."
buildah run --env="NODE_OPTIONS=--openssl-legacy-provider" nodebuilder-core sh -c "cd /usr/src/core/ui && yarn install --immutable && yarn build"

echo "Install tidy..."
buildah run nodebuilder-core sh -c "apt-get update && apt-get install -y tidy"

echo "Provide core style to external modules..."
buildah run nodebuilder-core sh -c "cd /usr/src/core/ui/dist/css/ && tidy ../index.html | grep -oP 'link href=\"css/app~.+\.css\" rel=\"stylesheet\"' | grep -oP 'app~.+\.css' | paste -sd ' ' - > css_files"
buildah run nodebuilder-core sh -c 'cd /usr/src/core/ui/dist/css/ && cat $(cat /usr/src/core/ui/dist/css/css_files) > /usr/src/core/ui/dist/css/core.css'

echo "Download Logcli..."
logcli_tmp_dir=$(mktemp -d)
cleanup_list+=("${logcli_tmp_dir}")
(
    cd "${logcli_tmp_dir}"
    curl -L -O https://github.com/grafana/loki/releases/download/v3.6.19/logcli-linux-amd64.zip
    python -mzipfile -e logcli-linux-amd64.zip .
    chmod -c 755 logcli-linux-amd64
)

echo "Building the Core image..."
container=$(buildah from scratch)
reponame="core"
buildah add "${container}" imageroot /
buildah add "${container}" "${logcli_tmp_dir}/logcli-linux-amd64" /usr/local/bin/logcli.bin
buildah add "${container}" agent/agent /usr/local/bin/agent
buildah add "${container}" api-server/api-server /usr/local/bin/api-server
buildah add "${container}" api-server/api-server-logs /usr/local/bin/api-server-logs
buildah add "${container}" ui/dist /var/lib/nethserver/cluster/ui
buildah add "${container}" api-moduled/api-moduled /usr/local/bin/api-moduled
buildah add "${container}" install.sh /var/lib/nethserver/node/install.sh

# Support tunnel client (WebSocket-based support, coexists with OpenVPN-based don)
(cd support-tunnel && sha256sum -c tunnel-client-linux-amd64.sha256)
buildah add "${container}" support-tunnel/tunnel-client-linux-amd64 /var/lib/nethserver/node/support-tunnel/tunnel-client
buildah add "${container}" support-tunnel/users.d /var/lib/nethserver/node/support-tunnel/users.d
buildah add "${container}" support-tunnel/diagnostics.d /var/lib/nethserver/node/support-tunnel/diagnostics.d
core_env_file=$(mktemp)
cleanup_list+=("${core_env_file}")
printf "CORE_IMAGE=${repobase}/core:%s\n" "${IMAGETAG:-latest}" >> "${core_env_file}"
printf "REDIS_IMAGE=${repobase}/redis:%s\n" "${IMAGETAG:-latest}" >> "${core_env_file}"
printf "RSYNC_IMAGE=${repobase}/rsync:%s\n" "${IMAGETAG:-latest}" >> "${core_env_file}"
printf "RESTIC_IMAGE=${repobase}/restic:%s\n" "${IMAGETAG:-latest}" >> "${core_env_file}"
printf "RCLONE_IMAGE=${repobase}/rclone:%s\n" "${IMAGETAG:-latest}" >> "${core_env_file}"
printf "SUPPORT_IMAGE=${repobase}/support:%s\n" "${IMAGETAG:-latest}" >> "${core_env_file}"
printf "PROMTAIL_IMAGE=docker.io/grafana/alloy:v1.11.3\n" >> "${core_env_file}"
printf "NODE_EXPORTER_IMAGE=quay.io/prometheus/node-exporter:v1.10.2\n" >> "${core_env_file}"
chmod -c 644 "${core_env_file}"
source "${core_env_file}"
buildah add "${container}" ${core_env_file} /etc/nethserver/core.env
buildah config \
    --label="org.nethserver.images=${REDIS_IMAGE} ${RSYNC_IMAGE} ${RESTIC_IMAGE} ${RCLONE_IMAGE} ${PROMTAIL_IMAGE} ${SUPPORT_IMAGE} ${NODE_EXPORTER_IMAGE}" \
    --label="org.nethserver.flags=core_module" \
    --entrypoint=/ "${container}"
buildah commit "${container}" "${repobase}/${reponame}"
buildah rm "${container}"
images+=("${repobase}/${reponame}")

echo "Building the Redis image..."
container=$(buildah from docker.io/library/redis:8.8.4-alpine)
reponame="redis"
# Reset upstream volume configuration: it is necessary to modify /data contents with our .conf file.
buildah config --env=SKIP_FIX_PERMS=1 --volume=/data- "${container}"
buildah run "${container}" sh <<'EOF'
mkdir etc

cat >etc/redis.acl <<EOR
user default on nopass sanitize-payload ~* &* +@all
EOR

cat >etc/redis.conf <<EOR
#
# redis.conf -- do not edit manually!
#
port 6379
protected-mode no
save 5 1
aclfile "/data/etc/redis.acl"
dir "/data"
masteruser default
masterauth nopass
EOR

chown -c -R redis:redis /data
echo Remove additional Redis 8 modules:
rm -vf /usr/local/lib/redis/modules/*.so
EOF
buildah config --volume=/data '--cmd=[ "redis-server", "/data/etc/redis.conf" ]' "${container}"
buildah commit "${container}" "${repobase}/${reponame}"
buildah rm "${container}"
images+=("${repobase}/${reponame}")

echo "Building the restic image..."
container=$(buildah from docker.io/library/alpine:3.23.7)
reponame="restic"
buildah run ${container} sh <<'EOF'
apk add --no-cache restic
# Mount points of a read-only container (see agent.prepare_restic_command)
mkdir -p /var/cache/restic
touch /etc/state-include.conf /etc/state-exclude.conf
EOF
# /etc/resolv.conf is mounted during "buildah run" and removed afterwards:
# copy an empty file to keep its mount point in the image
restic_empty_file=$(mktemp)
cleanup_list+=("${restic_empty_file}")
buildah copy --chmod 0644 "${container}" "${restic_empty_file}" /etc/resolv.conf
buildah config \
    --cmd='[]' \
    --entrypoint='["/usr/bin/restic"]' \
    ${container}
buildah commit "${container}" "${repobase}/${reponame}"
buildah rm "${container}"
images+=("${repobase}/${reponame}")

echo "Building the rclone image..."
container=$(buildah from docker.io/library/alpine:3.23.7)
reponame="rclone"
buildah add "${container}" rclone/ /
buildah run ${container} sh <<'EOF'
addgroup -S rclone -g 101
adduser -u 100 -S -D -h /var/lib/rclone -s /sbin/nologin -G rclone rclone
apk add --no-cache rclone haproxy python3
EOF
buildah config \
    --user=rclone:rclone \
    --cmd='[]' \
    --entrypoint='["/usr/bin/rclone"]' \
    --env=RCLONE_CACHE_DIR=/var/cache/rclone \
    --env=RCLONE_CONFIG=/etc/rclone/rclone.conf \
    --env=RCLONE_UNIX_SOCKET=/var/lib/rclone/rclone.sock \
    ${container}
buildah commit "${container}" "${repobase}/${reponame}"
buildah rm "${container}"
images+=("${repobase}/${reponame}")

echo "Building the rsync image..."
container=$(buildah from docker.io/library/alpine:3.23.7)
reponame="rsync"
buildah run ${container} -- apk add --no-cache rsync
buildah add "${container}" rsync/entrypoint.sh /entrypoint.sh
buildah config \
    --entrypoint='["/entrypoint.sh"]' \
    --cmd='["rsync", "--daemon", "--no-detach"]' \
    ${container}
buildah commit "${container}" "${repobase}/${reponame}"
buildah rm "${container}"
images+=("${repobase}/${reponame}")

echo "Building the support image..."
container=$(buildah from docker.io/library/alpine:3.23.7)
reponame="support"
buildah run ${container} -- sh <<'EOF'
apk add --no-cache openvpn gettext-envsubst
mkdir -v -p -m 0700 /var/lib/openvpn
chown -c openvpn:openvpn /var/lib/openvpn
EOF
buildah add "${container}" support/ /
buildah config \
    --entrypoint='["/entrypoint.sh"]' \
    --cmd='[]' \
    ${container}
buildah commit "${container}" "${repobase}/${reponame}"
buildah rm "${container}"
images+=("${repobase}/${reponame}")

if [[ -n "${CI}" ]]; then
    # Set output value for Github Actions
    printf "images=%s\n" "${images[*],,}" >> "${GITHUB_OUTPUT}"
    printf " - %s:${IMAGETAG:-latest}\n" "${images[@],,}" >> $GITHUB_STEP_SUMMARY
else
    printf "Publish the images with:\n\n"
    for image in "${images[@]}"; do printf "  buildah push %s docker://%s:latest\n" "${image}" "${image}" ; done
    printf "\n"
fi
