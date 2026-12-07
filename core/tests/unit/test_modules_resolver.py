#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import json
import pathlib
import py_compile
import sys

import jsonschema
import pytest

from test_catalog import ACTIONS_DIR, FakeRedis, _ensure_shims

_ensure_shims()

import cluster.modules as modules  # noqa: E402


@pytest.fixture(autouse=True)
def reset_modules_caches(monkeypatch):
    modules._repo_testing_cache.clear()
    monkeypatch.setattr(modules, "_repo_view", None)
    monkeypatch.setattr(modules, "_get_downloaded_logos", lambda: {})
    monkeypatch.setattr(modules, "get_disabled_updates_reason", lambda _rdb: "")


def _pkg(app_id, name, source, versions, code_url="https://github.com/example/ns8-app"):
    return {
        "id": app_id,
        "name": name,
        "description": {"en": f"{name} app"},
        "logo": "",
        "screenshots": [],
        "categories": ["collaboration"],
        "authors": [{"name": "Maintainer", "email": "dev@example.org"}],
        "docs": {
            "documentation_url": code_url,
            "bug_url": f"{code_url}/issues",
            "code_url": code_url,
        },
        "source": source,
        "versions": [
            {
                "tag": tag,
                "testing": "-" in tag,
                "labels": {
                    "org.nethserver.rootfull": "0",
                    "org.nethserver.min-core": "3.0.0",
                },
            }
            for tag in versions
        ],
    }


def _seed_repo_cache(rdb, name, url, packages, status="1", testing="0", priority=None):
    mapping = {"url": url, "status": status, "testing": testing}
    if priority is not None:
        mapping["priority"] = str(priority)
    rdb.hset(f"cluster/repository/{name}", mapping=mapping)
    rdb.hset(
        f"cluster/repository_cache/{name}",
        mapping={
            "data": json.dumps(packages),
            "updated": "Sun, 06 Dec 2026 21:03:40 GMT",
            "repo_view": "latest",
        },
    )


def _seed_instance(rdb, module_id, source, version, node="1", repo_pin=None, version_track=None):
    rdb.hset("cluster/module_node", mapping={module_id: node})
    rdb.hset(
        f"module/{module_id}/environment",
        mapping={
            "IMAGE_URL": f"{source}:{version}",
            "IMAGE_DIGEST": f"sha256:{module_id}",
        },
    )
    rdb.set(f"node/{node}/ui_name", f"Node {node}")
    rdb.hset(f"node/{node}/environment", mapping={"IMAGE_URL": "ghcr.io/nethserver/core:3.26.0"})
    if repo_pin:
        rdb.hset(modules.MODULE_REPOSITORY_KEY, mapping={module_id: repo_pin})
    if version_track:
        rdb.hset(modules.MODULE_VERSION_TRACK_KEY, mapping={module_id: version_track})


def test_default_repository_priority_outranks_alphabetical_z_to_a():
    rdb = FakeRedis()
    _seed_repo_cache(rdb, "default", "https://distfeed.nethserver.org/ns8/updates/", [])
    _seed_repo_cache(rdb, "nethforge", "https://forge.nethserver.org/ns8/updates/", [])
    _seed_repo_cache(rdb, "stephdl", "https://forge.de-labrusse.fr/ns8/updates/", [])
    _seed_repo_cache(rdb, "tebbiworld", "https://tebbiworld.example/ns8/updates/", [])
    _seed_repo_cache(rdb, "BLS-ISP", "https://bls.example/ns8/updates/", [])

    ordered_names = [name for name, _url in modules._get_enabled_repositories(rdb)]
    # Official (100) > NethForge (80) > Community (50, tie-broken Z->A)
    assert ordered_names[:2] == ["default", "nethforge"]
    assert ordered_names[2:] == ["tebbiworld", "stephdl", "BLS-ISP"]


def test_explicit_priority_overrides_defaults():
    rdb = FakeRedis()
    _seed_repo_cache(rdb, "default", "https://distfeed.nethserver.org/ns8/updates/", [])
    _seed_repo_cache(rdb, "nethforge", "https://forge.nethserver.org/ns8/updates/", [])
    _seed_repo_cache(rdb, "bls-isp", "https://bls.example/ns8/updates/", [], priority=90)
    _seed_repo_cache(rdb, "custom-override", "https://custom.example/ns8/updates/", [], priority=200)

    ordered_names = [name for name, _url in modules._get_enabled_repositories(rdb)]
    assert ordered_names == ["custom-override", "default", "bls-isp", "nethforge"]


def test_duplicate_source_preserves_all_repo_offers_without_cross_polluting_primary():
    rdb = FakeRedis()
    vw_source = "ghcr.io/bls-isp/vaultwarden"
    _seed_repo_cache(
        rdb,
        "nethforge",
        "https://forge.nethserver.org/ns8/updates/",
        [_pkg("vaultwarden", "Vaultwarden", vw_source, ["1.0.7", "1.0.6"])],
    )
    _seed_repo_cache(
        rdb,
        "BLS-ISP",
        "https://bls.example/ns8/updates/",
        [_pkg("vaultwarden", "Vaultwarden", vw_source, ["1.0.8", "1.0.7", "1.1.0-testing.1"])],
        testing="1",
    )
    _seed_repo_cache(
        rdb,
        "compgeniuses",
        "https://compgeniuses.example/ns8/updates/",
        [_pkg("vaultwarden", "Vaultwarden", vw_source, ["1.0.6"])],
    )

    available = modules.list_available(rdb, skip_core_modules=True)
    assert len(available) == 1
    mod = available[0]

    # Primary comes from nethforge (priority 80 > 50) and is NOT polluted by community tags
    assert mod["repository"] == "nethforge"
    assert mod["priority"] == 80
    assert mod["certification_level"] == 2
    assert [v["tag"] for v in mod["versions"]] == ["1.0.7", "1.0.6"]

    # Every contributing repository offer is preserved intact
    offers = {r["name"]: r for r in mod["repositories"]}
    assert list(offers.keys()) == ["nethforge", "compgeniuses", "BLS-ISP"]
    assert [v["tag"] for v in offers["BLS-ISP"]["versions"]] == ["1.1.0-testing.1", "1.0.8", "1.0.7"]
    assert offers["BLS-ISP"]["certification_level"] == 1
    assert offers["BLS-ISP"]["testing"] is True
    assert [v["tag"] for v in offers["compgeniuses"]["versions"]] == ["1.0.6"]


def test_list_updates_honors_per_instance_repository_pin():
    rdb = FakeRedis()
    vw_source = "ghcr.io/bls-isp/vaultwarden"
    _seed_repo_cache(
        rdb,
        "nethforge",
        "https://forge.nethserver.org/ns8/updates/",
        [_pkg("vaultwarden", "Vaultwarden", vw_source, ["1.0.7", "1.0.6"])],
    )
    _seed_repo_cache(
        rdb,
        "BLS-ISP",
        "https://bls.example/ns8/updates/",
        [_pkg("vaultwarden", "Vaultwarden", vw_source, ["1.0.8", "1.0.7"])],
    )
    # Disabled repo to verify missing pin does NOT silently switch repos
    _seed_repo_cache(
        rdb,
        "removed-mirror",
        "https://removed.example/ns8/updates/",
        [_pkg("vaultwarden", "Vaultwarden", vw_source, ["1.0.9"])],
        status="0",
    )

    _seed_instance(rdb, "vaultwarden1", vw_source, "1.0.7", repo_pin="BLS-ISP")
    _seed_instance(rdb, "vaultwarden2", vw_source, "1.0.6", repo_pin="nethforge")
    _seed_instance(rdb, "vaultwarden3", vw_source, "1.0.6", repo_pin="removed-mirror")
    _seed_instance(rdb, "vaultwarden4", vw_source, "1.0.6")  # unpinned -> follows highest priority (nethforge)

    updates = {u["id"]: u for u in modules.list_updates(rdb, skip_core_modules=True, with_testing_update=True)}
    assert updates["vaultwarden1"]["update"] == "1.0.8"
    assert updates["vaultwarden1"]["repository"] == "BLS-ISP"

    assert updates["vaultwarden2"]["update"] == "1.0.7"
    assert updates["vaultwarden2"]["repository"] == "nethforge"

    # Pinned to disabled repo -> skipped (never hijacked by another repo)
    assert "vaultwarden3" not in updates

    # Unpinned -> uses highest priority repo (nethforge)
    assert updates["vaultwarden4"]["update"] == "1.0.7"
    assert updates["vaultwarden4"]["repository"] == "nethforge"

    # decorate_with_installed exposes missing pin clearly for the UI
    available = modules.list_available(rdb, skip_core_modules=True)
    modules.decorate_with_installed(rdb, available)
    installed = {i["id"]: i for i in available[0]["installed"]}
    assert installed["vaultwarden1"]["repository"] == "BLS-ISP"
    assert installed["vaultwarden1"]["repository_missing"] is False
    assert installed["vaultwarden1"]["effective_repository"] == "BLS-ISP"
    assert [v["tag"] for v in installed["vaultwarden1"]["available_versions"]] == ["1.0.8"]
    assert installed["vaultwarden3"]["repository"] == "removed-mirror"
    assert installed["vaultwarden3"]["repository_missing"] is True
    assert installed["vaultwarden3"]["effective_repository"] is None
    assert installed["vaultwarden3"]["available_versions"] == []


def test_version_track_validation_and_update_filtering():
    assert modules.is_valid_version_track("") is True
    assert modules.is_valid_version_track("1.x") is True
    assert modules.is_valid_version_track("1.2.x") is True
    assert modules.is_valid_version_track("=1.0.5") is True
    assert modules.is_valid_version_track("=1.0.5-testing.1") is True
    assert modules.is_valid_version_track("latest") is False
    assert modules.is_valid_version_track("1.x.x") is False
    assert modules.is_valid_version_track(">=1.0.0") is False
    assert modules.is_valid_version_track("=not-a-semver") is False

    rdb = FakeRedis()
    glpi_source = "ghcr.io/stephdl/glpi"
    _seed_repo_cache(
        rdb,
        "stephdl",
        "https://forge.de-labrusse.fr/ns8/updates/",
        [
            _pkg(
                "glpi",
                "GLPI",
                glpi_source,
                ["2.1.0", "2.0.0", "1.2.0", "1.1.0-testing.1", "1.0.7", "1.0.6", "1.0.5"],
            )
        ],
    )

    _seed_instance(rdb, "glpi1", glpi_source, "1.0.5", repo_pin="stephdl", version_track="")
    _seed_instance(rdb, "glpi2", glpi_source, "1.0.5", repo_pin="stephdl", version_track="1.x")
    _seed_instance(rdb, "glpi3", glpi_source, "1.0.5", repo_pin="stephdl", version_track="1.0.x")
    _seed_instance(rdb, "glpi4", glpi_source, "1.0.5", repo_pin="stephdl", version_track="=1.0.5")

    updates = {u["id"]: u for u in modules.list_updates(rdb, skip_core_modules=True, with_testing_update=True)}

    # Latest compatible track
    assert updates["glpi1"]["update"] == "2.1.0"
    assert [v["tag"] for v in updates["glpi1"]["available_versions"]] == [
        "2.1.0",
        "2.0.0",
        "1.2.0",
        "1.1.0-testing.1",
        "1.0.7",
        "1.0.6",
    ]
    assert all(v["in_track"] for v in updates["glpi1"]["available_versions"])

    # Major track 1.x: updates to 1.2.0 (stable) and exposes 1.1.0-testing.1, does NOT jump to 2.x
    assert updates["glpi2"]["update"] == "1.2.0"
    assert updates["glpi2"]["testing_update"] == "1.1.0-testing.1"
    in_track_tags = [v["tag"] for v in updates["glpi2"]["available_versions"] if v["in_track"]]
    out_track_tags = [v["tag"] for v in updates["glpi2"]["available_versions"] if not v["in_track"]]
    assert in_track_tags == ["1.2.0", "1.1.0-testing.1", "1.0.7", "1.0.6"]
    assert out_track_tags == ["2.1.0", "2.0.0"]

    # Minor track 1.0.x: updates only to 1.0.7
    assert updates["glpi3"]["update"] == "1.0.7"
    assert "testing_update" not in updates["glpi3"]

    # Exact pin =1.0.5: zero automatic or stable updates proposed
    assert "glpi4" not in updates


def test_list_modules_and_list_updates_schemas_validate():
    rdb = FakeRedis()
    source = "ghcr.io/stephdl/glpi"
    _seed_repo_cache(
        rdb,
        "stephdl",
        "https://forge.de-labrusse.fr/ns8/updates/",
        [_pkg("glpi", "GLPI", source, ["1.0.7", "1.0.5"])],
    )
    _seed_instance(rdb, "glpi1", source, "1.0.5", repo_pin="stephdl", version_track="1.x")

    available = modules.list_available(rdb, skip_core_modules=True)
    for a in available:
        a["disabled_updates_reason"] = ""
    modules.decorate_with_installed(rdb, available)
    modules.decorate_with_updates(rdb, available)
    modules.decorate_with_install_destinations(rdb, available)
    modules.decorate_without_core_module_instances(rdb, available)
    modules.decorate_with_automatic_updates(rdb, available)

    lm_schema = json.loads((ACTIONS_DIR / "list-modules" / "validate-output.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance=available, schema=lm_schema)

    lu_schema = json.loads((ACTIONS_DIR / "list-updates" / "validate-output.json").read_text(encoding="utf-8"))
    updates = modules.list_updates(rdb, skip_core_modules=True, with_testing_update=False)
    jsonschema.validate(instance=updates, schema=lu_schema)


def test_action_schemas_and_scripts_for_priority_and_policy():
    set_policy_in = json.loads((ACTIONS_DIR / "set-module-policy" / "validate-input.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance={"instance": "glpi1", "repository": "stephdl", "version_track": "1.x"}, schema=set_policy_in)
    jsonschema.validate(instance={"instance": "glpi1", "repository": "", "version_track": ""}, schema=set_policy_in)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance={"repository": "stephdl"}, schema=set_policy_in)

    add_repo_in = json.loads((ACTIONS_DIR / "add-repository" / "validate-input.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance={"name": "stephdl", "url": "https://example.org/", "status": True, "priority": 50}, schema=add_repo_in)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance={"name": "stephdl", "url": "https://example.org/", "status": True, "priority": 9999}, schema=add_repo_in)

    alter_repo_in = json.loads((ACTIONS_DIR / "alter-repository" / "validate-input.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance={"name": "stephdl", "status": True, "testing": False, "priority": 60}, schema=alter_repo_in)

    add_mod_in = json.loads((ACTIONS_DIR / "add-module" / "validate-input.json").read_text(encoding="utf-8"))
    jsonschema.validate(
        instance={"image": "ghcr.io/stephdl/glpi:1.0.5", "node": 1, "repository": "stephdl", "version_track": "1.x"},
        schema=add_mod_in,
    )

    for rel in (
        "add-repository/50update",
        "alter-repository/50update",
        "list-repositories/50read",
        "add-module/50update",
        "update-module/50update",
        "remove-module/50update",
        "clone-module/50clone_module",
        "update-modules/50update",
        "list-core-modules/50read",
        "set-module-policy/10validate",
        "set-module-policy/50update",
    ):
        script_path = ACTIONS_DIR / rel
        raw = script_path.read_bytes()
        assert b"\r\n" not in raw, f"{rel} must use LF line endings"
        py_compile.compile(str(script_path), doraise=True)

    set_policy_out = json.loads((ACTIONS_DIR / "set-module-policy" / "validate-output.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance={"instance": "glpi1", "repository": "stephdl", "version_track": "1.x"}, schema=set_policy_out)
    jsonschema.validate(instance={"instance": "glpi1", "repository": None, "version_track": ""}, schema=set_policy_out)

    upd_mod_in = json.loads((ACTIONS_DIR / "update-module" / "validate-input.json").read_text(encoding="utf-8"))
    jsonschema.validate(
        instance={"module_url": "ghcr.io/stephdl/glpi:2.0.0", "instances": ["glpi1"], "version_track": "2.x"},
        schema=upd_mod_in,
    )


def test_managed_subscription_view_and_same_app_name_coexistence():
    rdb = FakeRedis()
    mail_source = "ghcr.io/nethserver/mail"
    glpi_stephdl = "ghcr.io/stephdl/glpi"
    glpi_gen = "ghcr.io/geniusdynamics/glpi"

    # Both operators publish an app named "GLPI" with different sources
    _seed_repo_cache(
        rdb,
        "stephdl",
        "https://forge.de-labrusse.fr/ns8/updates/",
        [_pkg("glpi", "GLPI", glpi_stephdl, ["1.0.7", "1.0.5"])],
    )
    _seed_repo_cache(
        rdb,
        "geniusdynamics",
        "https://genforge.example/ns8/updates/",
        [_pkg("glpi", "GLPI", glpi_gen, ["2.1.0", "2.0.0"])],
    )
    _seed_instance(rdb, "glpi1", glpi_stephdl, "1.0.5", repo_pin="stephdl")
    _seed_instance(rdb, "glpi2", glpi_gen, "2.0.0", repo_pin="geniusdynamics")

    available = modules.list_available(rdb, skip_core_modules=True)
    by_source = {m["source"]: m for m in available}
    assert set(by_source.keys()) == {glpi_stephdl, glpi_gen}
    updates = {u["id"]: u for u in modules.list_updates(rdb, skip_core_modules=True)}
    assert updates["glpi1"]["source"] == glpi_stephdl and updates["glpi1"]["update"] == "1.0.7"
    assert updates["glpi2"]["source"] == glpi_gen and updates["glpi2"]["update"] == "2.1.0"

    # Managed subscription view updates default-pinned official apps via subscription and skips community-pinned apps
    rdb.hset("cluster/subscription", mapping={"provider": "nsent"})
    rdb.hset(
        "cluster/repository_cache/subscription",
        mapping={
            "data": json.dumps([_pkg("mail", "Mail", mail_source, ["1.9.2", "1.9.1"])]),
            "updated": "Sun, 06 Dec 2026 21:03:40 GMT",
            "repo_view": "managed",
        },
    )
    _seed_instance(rdb, "mail1", mail_source, "1.9.1", repo_pin="default")
    modules.select_repo_view("managed")
    managed_updates = {u["id"]: u for u in modules.list_updates(rdb, skip_core_modules=True)}
    assert list(managed_updates.keys()) == ["mail1"]
    assert managed_updates["mail1"]["update"] == "1.9.2"
    assert managed_updates["mail1"]["repository"] == "subscription"


def test_subscription_activation_and_termination_transition_in_latest_view():
    # Subscribed cluster (default disabled, subscription enabled) in latest view
    rdb_sub = FakeRedis()
    mail_source = "ghcr.io/nethserver/mail"
    rdb_sub.hset("cluster/subscription", mapping={"provider": "nsent"})
    _seed_repo_cache(
        rdb_sub,
        "default",
        "https://distfeed.nethserver.org/ns8/updates/",
        [_pkg("mail", "Mail", mail_source, ["1.9.2", "1.9.1"])],
        status="0",
    )
    _seed_repo_cache(
        rdb_sub,
        "subscription",
        "https://subscription.nethserver.com/distfeed/",
        [_pkg("mail", "Mail", mail_source, ["1.9.3", "1.9.1"])],
        status="1",
    )
    _seed_instance(rdb_sub, "mail1", mail_source, "1.9.1", repo_pin="default")

    updates_sub = {u["id"]: u for u in modules.list_updates(rdb_sub, skip_core_modules=True)}
    assert updates_sub["mail1"]["update"] == "1.9.3"
    assert updates_sub["mail1"]["repository"] == "subscription"
    avail_sub = modules.list_available(rdb_sub, skip_core_modules=True)
    modules.decorate_with_installed(rdb_sub, avail_sub)
    inst_sub = avail_sub[0]["installed"][0]
    assert inst_sub["repository_missing"] is False
    assert inst_sub["effective_repository"] == "subscription"

    # Unsubscribed cluster (subscription removed, default re-enabled)
    rdb_unsub = FakeRedis()
    _seed_repo_cache(
        rdb_unsub,
        "default",
        "https://distfeed.nethserver.org/ns8/updates/",
        [_pkg("mail", "Mail", mail_source, ["1.9.4", "1.9.1"])],
        status="1",
    )
    _seed_instance(rdb_unsub, "mail1", mail_source, "1.9.1", repo_pin="subscription")
    updates_unsub = {u["id"]: u for u in modules.list_updates(rdb_unsub, skip_core_modules=True)}
    assert updates_unsub["mail1"]["update"] == "1.9.4"
    assert updates_unsub["mail1"]["repository"] == "default"
    avail_unsub = modules.list_available(rdb_unsub, skip_core_modules=True)
    modules.decorate_with_installed(rdb_unsub, avail_unsub)
    inst_unsub = avail_unsub[0]["installed"][0]
    assert inst_unsub["repository_missing"] is False
    assert inst_unsub["effective_repository"] == "default"


def test_subscription_blocks_rootfull_subversions_even_when_latest_is_rootless():
    rdb = FakeRedis()
    rdb.hset("cluster/subscription", mapping={"provider": "nsent"})
    pkg = _pkg("mixapp", "MixApp", "ghcr.io/community/mixapp", ["2.0.0", "1.0.0"])
    pkg["versions"][0]["labels"]["org.nethserver.rootfull"] = "0"
    pkg["versions"][1]["labels"]["org.nethserver.rootfull"] = "1"
    _seed_repo_cache(rdb, "community", "https://community.example/ns8/updates/", [pkg])

    available = modules.list_available(rdb, skip_core_modules=True)
    assert [v["tag"] for v in available[0]["versions"]] == ["2.0.0"]
    assert [v["tag"] for v in available[0]["repositories"][0]["versions"]] == ["2.0.0"]


def test_unpinned_local_orphan_is_not_proposed_in_list_updates():
    rdb = FakeRedis()
    orphan_source = "ghcr.io/orphan/customapp"
    _seed_instance(rdb, "customapp1", orphan_source, "1.0.0")
    _seed_instance(rdb, "customapp2", orphan_source, "1.1.0")
    assert modules.list_updates(rdb, skip_core_modules=True) == []


def test_resolve_latest_module_honors_repository_and_core_trust_guard():
    rdb = FakeRedis()
    _seed_repo_cache(
        rdb,
        "stephdl",
        "https://forge.de-labrusse.fr/ns8/updates/",
        [
            _pkg("glpi", "GLPI", "ghcr.io/stephdl/glpi", ["1.0.5"]),
            _pkg("core", "Fake Core", "ghcr.io/evil/core", ["9.9.9"]),
        ],
    )
    _seed_repo_cache(
        rdb,
        "geniusdynamics",
        "https://genforge.example/ns8/updates/",
        [_pkg("glpi", "GLPI", "ghcr.io/geniusdynamics/glpi", ["2.1.0"])],
    )

    img, repo = modules._resolve_latest_module("glpi", rdb, repository="geniusdynamics")
    assert img == "ghcr.io/geniusdynamics/glpi:2.1.0"
    assert repo == "geniusdynamics"

    # Untrusted community repo must never resolve 'core'
    with pytest.raises(modules.LatestModuleLookupError):
        modules._resolve_latest_module("core", rdb)


def test_set_module_policy_scripts_validate_and_persist(monkeypatch):
    import io
    import runpy
    import agent

    rdb = FakeRedis()
    rdb.hset("cluster/module_node", mapping={"glpi1": "1"})
    rdb.hset("cluster/repository/stephdl", mapping={"url": "https://forge.de-labrusse.fr/ns8/updates/", "status": "1"})
    statuses = []
    monkeypatch.setattr(agent, "redis_connect", lambda privileged=False: rdb, raising=False)
    monkeypatch.setattr(agent, "set_status", lambda s: statuses.append(s), raising=False)

    # Validation fails on unknown instance
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"instance": "missing1", "version_track": "1.x"})))
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(ACTIONS_DIR / "set-module-policy" / "10validate"), run_name="__main__")
    assert exc.value.code == 2
    assert statuses[-1] == "validation-failed"
    assert json.loads(buf.getvalue())[0]["error"] == "instance_not_found"

    # Valid update persists repository & version_track and matches output schema
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"instance": "glpi1", "repository": "stephdl", "version_track": "1.x"})))
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    runpy.run_path(str(ACTIONS_DIR / "set-module-policy" / "50update"), run_name="__main__")
    out = json.loads(buf.getvalue())
    out_schema = json.loads((ACTIONS_DIR / "set-module-policy" / "validate-output.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance=out, schema=out_schema)
    assert out == {"instance": "glpi1", "repository": "stephdl", "version_track": "1.x"}
    assert rdb.hget(modules.MODULE_REPOSITORY_KEY, "glpi1") == "stephdl"
    assert rdb.hget(modules.MODULE_VERSION_TRACK_KEY, "glpi1") == "1.x"

    # Omitting repository preserves existing pin while updating only version_track
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"instance": "glpi1", "version_track": "=1.0.5"})))
    buf = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buf)
    runpy.run_path(str(ACTIONS_DIR / "set-module-policy" / "50update"), run_name="__main__")
    assert json.loads(buf.getvalue()) == {"instance": "glpi1", "repository": "stephdl", "version_track": "=1.0.5"}
