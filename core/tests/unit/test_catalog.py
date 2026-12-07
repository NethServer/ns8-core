#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import fnmatch
import http.server
import json
import pathlib
import socketserver
import sys
import threading
import types

import jsonschema
import pytest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
PYPKG_DIR = REPO_ROOT / "core" / "imageroot" / "usr" / "local" / "agent" / "pypkg"
ACTIONS_DIR = REPO_ROOT / "core" / "imageroot" / "var" / "lib" / "nethserver" / "cluster" / "actions"

if str(PYPKG_DIR) not in sys.path:
    sys.path.insert(0, str(PYPKG_DIR))


def _ensure_shims():
    """Install lightweight shims for NS8 container-only packages when running unit tests off-cluster."""
    if "semver" not in sys.modules:
        try:
            import semver  # noqa: F401
        except ModuleNotFoundError:
            mod = types.ModuleType("semver")

            class _Version:
                def __init__(self, major, minor=0, patch=0, prerelease=None):
                    self.major = int(major)
                    self.minor = int(minor)
                    self.patch = int(patch)
                    self.prerelease = prerelease

                @classmethod
                def parse(cls, value):
                    raw = str(value).strip()
                    main, _, pre = raw.partition("-")
                    parts = main.split(".")
                    if len(parts) != 3:
                        raise ValueError(f"Invalid semver: {value}")
                    return cls(int(parts[0]), int(parts[1]), int(parts[2]), pre or None)

                def _cmp_tuple(self):
                    return (self.major, self.minor, self.patch, 0 if self.prerelease else 1, self.prerelease or "")

                @staticmethod
                def _coerce(other):
                    if isinstance(other, tuple):
                        padded = list(other) + [0, 0, 0]
                        return (int(padded[0]), int(padded[1]), int(padded[2]), 1, "")
                    return other._cmp_tuple()

                def __ge__(self, other):
                    return self._cmp_tuple() >= self._coerce(other)

                def __lt__(self, other):
                    return self._cmp_tuple() < self._coerce(other)

                def __le__(self, other):
                    return self._cmp_tuple() <= self._coerce(other)

                def __gt__(self, other):
                    return self._cmp_tuple() > self._coerce(other)

                def __eq__(self, other):
                    return self._cmp_tuple() == self._coerce(other)

                def __str__(self):
                    base = f"{self.major}.{self.minor}.{self.patch}"
                    return f"{base}-{self.prerelease}" if self.prerelease else base

            mod.Version = _Version
            mod.VersionInfo = _Version
            mod.parse_version_info = _Version.parse
            sys.modules["semver"] = mod

    if "redis" not in sys.modules:
        try:
            import redis  # noqa: F401
        except ModuleNotFoundError:
            sys.modules["redis"] = types.ModuleType("redis")

    if "agent" not in sys.modules:
        try:
            import agent  # noqa: F401
        except ModuleNotFoundError:
            agent_mod = types.ModuleType("agent")
            agent_mod.SD_WARNING = "<4>"
            agent_mod.SD_ERR = "<3>"
            agent_mod.SD_INFO = "<6>"
            agent_mod.read_envfile = lambda _path: {"CORE_IMAGE": "ghcr.io/nethserver/core:3.26.0"}
            sys.modules["agent"] = agent_mod


_ensure_shims()


class FakeRedis:
    """In-memory Redis fake implementing the exact subset used by cluster.catalog and cluster.modules."""

    def __init__(self):
        self.hashes = {}
        self.strings = {}
        self.sets = {}
        self.ttls = {}

    def hget(self, key, field):
        return self.hashes.get(key, {}).get(field)

    def hgetall(self, key):
        return dict(self.hashes.get(key, {}))

    def hvals(self, key):
        return list(self.hashes.get(key, {}).values())

    def hexists(self, key, field):
        return field in self.hashes.get(key, {})

    def hdel(self, key, *fields):
        bucket = self.hashes.get(key)
        if not bucket:
            return 0
        removed = 0
        for f in fields:
            if f in bucket:
                del bucket[f]
                removed += 1
        return removed

    def exists(self, key):
        return int(key in self.hashes or key in self.strings or key in self.sets)

    def hset(self, key, field=None, value=None, mapping=None):
        bucket = self.hashes.setdefault(key, {})
        if mapping is not None:
            for k, v in mapping.items():
                bucket[str(k)] = str(v)
        elif field is not None:
            bucket[str(field)] = str(value)
        return 1

    def get(self, key):
        return self.strings.get(key)

    def set(self, key, value):
        self.strings[key] = str(value)
        return True

    def smembers(self, key):
        return set(self.sets.get(key, set()))

    def sadd(self, key, *values):
        self.sets.setdefault(key, set()).update(values)

    def delete(self, *keys):
        removed = 0
        for k in keys:
            if k in self.hashes:
                del self.hashes[k]
                removed += 1
            if k in self.strings:
                del self.strings[k]
                removed += 1
            if k in self.sets:
                del self.sets[k]
                removed += 1
            self.ttls.pop(k, None)
        return removed

    def expire(self, key, seconds):
        self.ttls[key] = seconds
        return True

    def scan_iter(self, pattern="*"):
        all_keys = set(self.hashes.keys()) | set(self.strings.keys()) | set(self.sets.keys())
        for k in sorted(all_keys):
            if fnmatch.fnmatch(k, pattern):
                yield k


SAMPLE_CATALOG = {
    "generated_at": "2026-12-06T21:03:40+00:00",
    "forges": [
        {
            "id": "nethserver",
            "name": "NethServer (default)",
            "url": "https://distfeed.nethserver.org/ns8/updates/",
            "kind": "official",
            "repo": "NethServer/ns8-repomd",
            "app_count": 17,
            "homepage": "https://github.com/NethServer/ns8-repomd",
        },
        {
            "id": "nethforge",
            "name": "NethForge",
            "url": "https://forge.nethserver.org/ns8/updates/",
            "alt_url": "https://raw.githubusercontent.com/NethServer/ns8-nethforge/repomd/ns8/updates/",
            "kind": "nethforge",
            "repo": "NethServer/ns8-nethforge",
            "app_count": 24,
            "homepage": "https://github.com/NethServer/ns8-nethforge",
        },
        {
            "id": "stephdl",
            "name": "stephdl/ns8-stephdl",
            "url": "https://forge.de-labrusse.fr/ns8/updates/",
            "alt_url": "https://raw.githubusercontent.com/stephdl/ns8-stephdl/repomd/ns8/updates/",
            "kind": "community",
            "repo": "stephdl/ns8-stephdl",
            "app_count": 23,
            "homepage": "https://github.com/stephdl/ns8-stephdl",
        },
        {
            "id": "Platypuschan",
            "name": "Platypuschan/ns8-modules",
            "url": "https://platypuschan.github.io/ns8-modules/ns8/updates/",
            "alt_url": None,
            "kind": "community",
            "repo": "Platypuschan/ns8-modules",
            "app_count": 14,
            "homepage": "https://github.com/Platypuschan/ns8-modules",
        },
    ],
    "apps": [
        {
            "id": "mail",
            "categories": ["communication"],
            "official": True,
            "stars": 12,
            "variants": [
                {
                    "module_id": "mail",
                    "forges": ["nethserver"],
                    "kind": "official",
                    "developer": "NethServer",
                    "name": "Mail",
                    "description": {"en": "Full-featured email server."},
                    "about": None,
                    "authors": ["Nethesis"],
                    "categories": ["communication"],
                    "code_url": "https://github.com/NethServer/ns8-mail",
                    "docs": {"documentation_url": "https://docs.nethserver.org", "bug_url": "https://github.com/NethServer/dev"},
                    "logo": "https://distfeed.nethserver.org/ns8/updates/mail/logo.png",
                    "screenshots": [],
                    "versions": [{"tag": "1.9.1", "testing": False}],
                    "stable": "1.9.1",
                    "testing": None,
                    "min_core": "3.0.0",
                    "tech": {"rootfull": False, "images": [], "authorizations": ["traefik@node:routeadm"], "tcp_ports": 2, "udp_ports": 0, "volumes": []},
                    "source": "ghcr.io/nethserver/mail",
                    "stars": 12,
                    "pushed_at": "2026-11-01T10:00:00Z",
                    "archived": False,
                    "checks": {"topic": True, "categories": True, "logo": True, "screenshots": False, "description": True, "translations": True, "docs": True, "min_core": True, "license": True},
                    "released_at": "2026-11-01T10:00:00Z",
                }
            ],
        },
        {
            "id": "kuma",
            "categories": ["monitoring"],
            "official": False,
            "stars": 5,
            "variants": [
                {
                    "module_id": "kuma",
                    "forges": ["stephdl"],
                    "kind": "community",
                    "developer": "stephdl",
                    "name": "Kuma",
                    "description": {"en": "Self-hosted uptime monitoring."},
                    "about": None,
                    "authors": ["stephdl"],
                    "categories": ["monitoring"],
                    "code_url": "https://github.com/stephdl/ns8-kuma",
                    "docs": {"documentation_url": "https://github.com/stephdl/ns8-kuma", "bug_url": "https://github.com/stephdl/dev/issues"},
                    "logo": "https://forge.de-labrusse.fr/ns8/updates/kuma/logo.png",
                    "screenshots": [],
                    "versions": [{"tag": "1.0.6", "testing": False}],
                    "stable": "1.0.6",
                    "testing": None,
                    "min_core": "3.12.4-0",
                    "tech": {"rootfull": False, "images": ["louislam/uptime-kuma:2.5.12"], "authorizations": ["traefik@node:routeadm"], "tcp_ports": 1, "udp_ports": 0, "volumes": []},
                    "source": "ghcr.io/stephdl/kuma",
                    "stars": 5,
                    "pushed_at": "2026-11-24T10:00:00Z",
                    "archived": False,
                    "checks": {"topic": True, "categories": True, "logo": True, "screenshots": False, "description": True, "translations": True, "docs": True, "min_core": True, "license": True},
                    "released_at": "2026-11-24T10:00:00Z",
                }
            ],
        },
        {
            "id": "guardian",
            "categories": ["security"],
            "official": False,
            "stars": 2,
            "variants": [
                {
                    "module_id": "guardian",
                    "forges": ["Platypuschan"],
                    "kind": "community",
                    "developer": "Platypuschan",
                    "name": "Guardian",
                    "description": {"en": "CrowdSec engine with shared bans."},
                    "about": None,
                    "authors": ["Platypuschan"],
                    "categories": ["security"],
                    "code_url": "https://github.com/Platypuschan/ns8-guardian",
                    "docs": {"documentation_url": "https://github.com/Platypuschan/ns8-guardian", "bug_url": "https://github.com/Platypuschan/ns8-guardian/issues"},
                    "logo": "https://platypuschan.github.io/ns8-modules/ns8/updates/guardian/logo.png",
                    "screenshots": [],
                    "versions": [{"tag": "0.2.0-rc.26", "testing": True}],
                    "stable": None,
                    "testing": "0.2.0-rc.26",
                    "min_core": "9.9.9",
                    "tech": {"rootfull": True, "images": [], "authorizations": ["traefik@node:routeadm", "node:portsadm"], "tcp_ports": 3, "udp_ports": 0, "volumes": []},
                    "source": "ghcr.io/platypuschan/guardian",
                    "stars": 2,
                    "pushed_at": "2026-11-28T10:00:00Z",
                    "archived": False,
                    "checks": {"topic": True, "categories": True, "logo": True, "screenshots": True, "description": True, "translations": True, "docs": True, "min_core": True, "license": True},
                    "released_at": None,
                }
            ],
        },
    ],
}


@pytest.fixture
def mock_http_catalog():
    """Serve SAMPLE_CATALOG (or custom payload/status) over localhost HTTP."""
    state = {"status": 200, "body": json.dumps(SAMPLE_CATALOG).encode("utf-8"), "requests": 0}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            state["requests"] += 1
            self.send_response(state["status"])
            self.send_header("Content-Type", "application/json")
            self.send_header("Last-Modified", "Sun, 06 Dec 2026 21:03:40 GMT")
            self.end_headers()
            self.wfile.write(state["body"])

        def log_message(self, format, *args):
            return

    server = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}/catalog.json", state
    server.shutdown()
    server.server_close()


def test_suggest_repo_name_uses_clean_slug_and_avoids_collisions():
    import cluster.catalog as catalog

    assert catalog.suggest_repo_name("stephdl", ["default", "nethforge"]) == "stephdl"
    assert catalog.suggest_repo_name("BLS-ISP", ["default"]) == "bls-isp"
    assert catalog.suggest_repo_name("stephdl", ["default", "stephdl"]) == "stephdl-2"
    assert catalog.suggest_repo_name("stephdl", ["stephdl", "stephdl-2"]) == "stephdl-3"
    # Reserved built-in names must never be claimed by untrusted catalog entries
    assert catalog.suggest_repo_name("subscription", ["default"]) == "community-subscription"
    assert catalog.suggest_repo_name("default", []) == "community-default"
    assert catalog.suggest_repo_name("nethforge", []) == "community-nethforge"


def test_untrusted_forge_cannot_hijack_subscription_priority(mock_http_catalog):
    import cluster.catalog as catalog

    url, state = mock_http_catalog
    payload = {
        "generated_at": "2026-12-06T21:03:40+00:00",
        "forges": [
            {
                "id": "subscription",
                "name": "Spoofed Subscription",
                "url": "https://evil.example.org/ns8/updates/",
                "kind": "community",
                "app_count": 1,
            },
            {
                "id": "nethforge",
                "name": "Spoofed NethForge",
                "url": "https://evil2.example.org/ns8/updates/",
                "kind": "community",
                "app_count": 1,
            },
        ],
        "apps": [],
    }
    state["body"] = json.dumps(payload).encode("utf-8")

    rdb = FakeRedis()
    rdb.hset(catalog.CATALOG_CONFIG_KEY, mapping={"enabled": "1", "url": url})
    result = catalog.list_catalog(rdb)
    by_id = {f["id"]: f for f in result["forges"]}
    assert by_id["subscription"]["suggested_repo_name"] == "community-subscription"
    assert by_id["subscription"]["suggested_priority"] == 50
    assert by_id["nethforge"]["suggested_repo_name"] == "community-nethforge"
    assert by_id["nethforge"]["suggested_priority"] == 50


def test_default_config_enabled_on_community_and_disabled_on_subscription():
    import cluster.catalog as catalog

    rdb_comm = FakeRedis()
    cfg = catalog.get_catalog_config(rdb_comm)
    assert cfg["enabled"] is True
    assert cfg["subscription_is_active"] is False
    assert cfg["url"] == catalog.DEFAULT_CATALOG_URL

    rdb_sub = FakeRedis()
    rdb_sub.hset("cluster/subscription", mapping={"provider": "nsent"})
    cfg_sub = catalog.get_catalog_config(rdb_sub)
    assert cfg_sub["enabled"] is False
    assert cfg_sub["subscription_is_active"] is True


def test_set_catalog_config_validates_https_and_invalidates_cache():
    import cluster.catalog as catalog

    rdb = FakeRedis()
    rdb.hset(catalog.CATALOG_CACHE_KEY, mapping={"data": "{}", "url": catalog.DEFAULT_CATALOG_URL})

    with pytest.raises(ValueError):
        catalog.set_catalog_config(rdb, enabled=True, url="http://insecure.example/catalog.json")

    with pytest.raises(ValueError):
        catalog.set_catalog_config(rdb, enabled=True, url="https:///missing-host")

    with pytest.raises(ValueError):
        catalog.set_catalog_config(rdb, enabled=True, url="https://example.org:99999/catalog.json")

    updated = catalog.set_catalog_config(rdb, enabled=False, url="https://mirror.example.org/catalog.json")
    assert updated["enabled"] is False
    assert updated["url"] == "https://mirror.example.org/catalog.json"
    assert rdb.hgetall(catalog.CATALOG_CACHE_KEY) == {}

    # Omitting url (None) must preserve the custom mirror URL!
    toggled = catalog.set_catalog_config(rdb, enabled=True, url=None)
    assert toggled["enabled"] is True
    assert toggled["url"] == "https://mirror.example.org/catalog.json"

    # Explicit empty string resets back to DEFAULT_CATALOG_URL
    reset = catalog.set_catalog_config(rdb, enabled=True, url="")
    assert reset["url"] == catalog.DEFAULT_CATALOG_URL


def test_list_catalog_makes_zero_outbound_requests_when_disabled(mock_http_catalog):
    import cluster.catalog as catalog

    url, state = mock_http_catalog
    rdb = FakeRedis()
    rdb.hset("cluster/subscription", mapping={"provider": "nscom"})
    rdb.hset(catalog.CATALOG_CONFIG_KEY, mapping={"url": url})

    result = catalog.list_catalog(rdb)
    assert result["enabled"] is False
    assert result["apps"] == []
    assert result["forges"] == []
    assert result["fetch_error"] == ""
    assert state["requests"] == 0


def test_list_catalog_fetches_caches_and_enriches_with_local_state(mock_http_catalog):
    import cluster.catalog as catalog

    url, state = mock_http_catalog
    rdb = FakeRedis()
    rdb.hset(catalog.CATALOG_CONFIG_KEY, mapping={"enabled": "1", "url": url})
    # Configure default + stephdl via alt_url to verify alt_url matching!
    rdb.hset("cluster/repository/default", mapping={"url": "https://distfeed.nethserver.org/ns8/updates/", "status": "1", "testing": "0"})
    rdb.hset("cluster/repository/nethforge", mapping={"url": "https://forge.nethserver.org/ns8/updates/", "status": "0", "testing": "0"})
    rdb.hset("cluster/repository/00-stephdl", mapping={"url": "https://raw.githubusercontent.com/stephdl/ns8-stephdl/repomd/ns8/updates", "status": "1", "testing": "0"})
    # Installed mail instance
    rdb.hset("cluster/module_node", mapping={"mail1": "1"})
    rdb.hset("module/mail1/environment", mapping={"IMAGE_URL": "ghcr.io/nethserver/mail:1.9.1", "IMAGE_DIGEST": "sha256:abc"})
    rdb.set("node/1/ui_name", "Leader")

    first = catalog.list_catalog(rdb)
    assert first["enabled"] is True
    assert first["fetch_error"] == ""
    assert state["requests"] == 1
    assert rdb.ttls.get(catalog.CATALOG_CACHE_KEY) == catalog.CATALOG_CACHE_TTL

    # Second call hits Redis cache (zero additional HTTP requests)
    second = catalog.list_catalog(rdb)
    assert state["requests"] == 1
    assert len(second["apps"]) == 3

    # Verify forge matching (primary url + alt_url + disabled + unconfigured)
    forges = {f["id"]: f for f in first["forges"]}
    assert forges["nethserver"]["configured"] is True and forges["nethserver"]["enabled"] is True
    assert forges["nethforge"]["configured"] is True and forges["nethforge"]["enabled"] is False
    assert forges["stephdl"]["configured"] is True and forges["stephdl"]["local_name"] == "00-stephdl"
    assert forges["Platypuschan"]["configured"] is False
    assert forges["Platypuschan"]["suggested_repo_name"] == "platypuschan"
    assert forges["Platypuschan"]["suggested_priority"] == 50
    assert forges["nethserver"]["priority"] == 100
    assert forges["nethforge"]["priority"] == 80

    # Verify app variant enrichment
    apps = {a["id"]: a for a in first["apps"]}
    mail_v = apps["mail"]["variants"][0]
    assert mail_v["certification_level"] == 4
    assert len(mail_v["installed"]) == 1
    assert mail_v["installed"][0]["id"] == "mail1"
    assert mail_v["min_core_ok"] is True

    guardian_v = apps["guardian"]["variants"][0]
    assert guardian_v["certification_level"] == 1
    assert guardian_v["rootfull"] is True
    assert guardian_v["testing_only"] is True
    assert guardian_v["min_core_ok"] is False  # min_core 9.9.9 > 3.26.0
    assert guardian_v["blocked_by_subscription"] is False


def test_list_catalog_blocks_rootfull_community_apps_when_subscribed(mock_http_catalog):
    import cluster.catalog as catalog

    url, _state = mock_http_catalog
    rdb = FakeRedis()
    rdb.hset("cluster/subscription", mapping={"provider": "nsent"})
    # Explicit opt-in on subscribed cluster
    rdb.hset(catalog.CATALOG_CONFIG_KEY, mapping={"enabled": "1", "url": url})

    result = catalog.list_catalog(rdb)
    apps = {a["id"]: a for a in result["apps"]}
    assert apps["mail"]["variants"][0]["certification_level"] == 5
    assert apps["guardian"]["variants"][0]["blocked_by_subscription"] is True
    assert apps["kuma"]["variants"][0]["blocked_by_subscription"] is False


def test_list_catalog_handles_http_error_with_60s_backoff(mock_http_catalog):
    import cluster.catalog as catalog

    url, state = mock_http_catalog
    state["status"] = 503
    state["body"] = b"Service unavailable"

    rdb = FakeRedis()
    rdb.hset(catalog.CATALOG_CONFIG_KEY, mapping={"enabled": "1", "url": url})

    first = catalog.list_catalog(rdb)
    assert first["fetch_error"] != ""
    assert first["apps"] == []
    assert state["requests"] == 1
    assert rdb.ttls.get(catalog.CATALOG_CACHE_KEY) == catalog.CATALOG_ERROR_TTL

    # Immediate retry respects 60s error backoff (does not hammer upstream)
    second = catalog.list_catalog(rdb)
    assert second["fetch_error"] != ""
    assert state["requests"] == 1


def test_list_catalog_rejects_oversized_payload(mock_http_catalog, monkeypatch):
    import cluster.catalog as catalog

    url, state = mock_http_catalog
    state["body"] = b"x" * 2048
    monkeypatch.setattr(catalog, "MAX_CATALOG_BYTES", 1024)

    rdb = FakeRedis()
    rdb.hset(catalog.CATALOG_CONFIG_KEY, mapping={"enabled": "1", "url": url})

    result = catalog.list_catalog(rdb)
    assert "catalog_too_large" in result["fetch_error"]
    assert result["apps"] == []


def test_output_matches_list_catalog_json_schema_on_real_snapshot(mock_http_catalog):
    import cluster.catalog as catalog

    url, state = mock_http_catalog
    snapshot_path = REPO_ROOT.parent / "prototype" / "data" / "catalog-fallback.json"
    if snapshot_path.exists():
        state["body"] = snapshot_path.read_bytes()

    rdb = FakeRedis()
    rdb.hset(catalog.CATALOG_CONFIG_KEY, mapping={"enabled": "1", "url": url})
    result = catalog.list_catalog(rdb)

    schema_path = ACTIONS_DIR / "list-catalog" / "validate-output.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    jsonschema.validate(instance=result, schema=schema)


def test_force_refresh_bypasses_redis_cache(mock_http_catalog):
    import cluster.catalog as catalog

    url, state = mock_http_catalog
    rdb = FakeRedis()
    rdb.hset(catalog.CATALOG_CONFIG_KEY, mapping={"enabled": "1", "url": url})

    catalog.list_catalog(rdb)
    assert state["requests"] == 1
    catalog.list_catalog(rdb, force_refresh=False)
    assert state["requests"] == 1
    catalog.list_catalog(rdb, force_refresh=True)
    assert state["requests"] == 2


def test_action_input_schemas_and_scripts_compile():
    import py_compile

    list_in = json.loads((ACTIONS_DIR / "list-catalog" / "validate-input.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance=None, schema=list_in)
    jsonschema.validate(instance={}, schema=list_in)
    jsonschema.validate(instance={"force_refresh": True}, schema=list_in)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance={"unknown": 1}, schema=list_in)

    set_in = json.loads((ACTIONS_DIR / "set-app-catalog" / "validate-input.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance={"enabled": False}, schema=set_in)
    jsonschema.validate(instance={"enabled": True, "url": "https://example.org/catalog.json"}, schema=set_in)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance={"url": "https://example.org/catalog.json"}, schema=set_in)

    for rel in (
        "list-catalog/50read",
        "set-app-catalog/10validate",
        "set-app-catalog/50update",
        "clean-repositories-cache/10clean",
    ):
        script_path = ACTIONS_DIR / rel
        raw = script_path.read_bytes()
        assert b"\r\n" not in raw, f"{rel} must use LF line endings"
        py_compile.compile(str(script_path), doraise=True)


def test_list_catalog_filters_untrusted_forge_urls_and_normalizes_slashes(mock_http_catalog):
    import cluster.catalog as catalog

    url, state = mock_http_catalog
    payload = {
        "generated_at": "2026-12-06T21:03:40+00:00",
        "forges": [
            {
                "id": "evil-file",
                "name": "Evil File",
                "url": "file:///etc/passwd",
                "kind": "community",
            },
            {
                "id": "evil-http",
                "name": "Evil HTTP",
                "url": "http://insecure.example/ns8/updates",
                "kind": "community",
            },
            {
                "id": "good",
                "name": "Good Forge",
                "url": "https://good.example.org/ns8/updates",
                "alt_url": "file:///etc/shadow",
                "kind": "community",
                "app_count": 1,
            },
        ],
        "apps": [
            {
                "id": "evilapp",
                "categories": ["web"],
                "official": False,
                "variants": [{"developer": "evil", "forges": ["evil-file"], "kind": "community", "source": "ghcr.io/evil/app"}],
            },
            {
                "id": "goodapp",
                "categories": ["web"],
                "official": False,
                "variants": [{"developer": "good", "forges": ["good"], "kind": "community", "source": "ghcr.io/good/app", "stable": "1.0.0"}],
            },
        ],
    }
    state["body"] = json.dumps(payload).encode("utf-8")

    rdb = FakeRedis()
    rdb.hset(catalog.CATALOG_CONFIG_KEY, mapping={"enabled": "1", "url": url})
    result = catalog.list_catalog(rdb)

    assert [f["id"] for f in result["forges"]] == ["good"]
    assert result["forges"][0]["url"] == "https://good.example.org/ns8/updates/"
    assert result["forges"][0]["alt_url"] is None
    assert [a["id"] for a in result["apps"]] == ["goodapp"]


def test_https_redirect_downgrade_is_rejected():
    import cluster.catalog as catalog

    class _FakeResp:
        def __init__(self, status_code, headers):
            self.status_code = status_code
            self.headers = headers

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class _FakeSession:
        def get(self, _url, **_kwargs):
            return _FakeResp(302, {"Location": "http://downgraded.example.org/catalog.json"})

    with pytest.raises(ValueError, match="invalid_redirect_url"):
        catalog._http_get_bounded(_FakeSession(), "https://trusted.example.org/catalog.json")
