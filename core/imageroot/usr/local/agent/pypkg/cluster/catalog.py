#
# Copyright (C) 2026 Nethesis S.r.l.
# SPDX-License-Identifier: GPL-3.0-or-later
#

import json
import os
import re
import sys
import urllib.parse

import agent
import cluster.modules

DEFAULT_CATALOG_URL = "https://nethserver.github.io/ns8-apps/catalog.json"
CATALOG_CONFIG_KEY = "cluster/app_catalog"
CATALOG_CACHE_KEY = "cluster/catalog_cache"
CATALOG_CACHE_TTL = 3600
CATALOG_ERROR_TTL = 60
MAX_CATALOG_BYTES = 5 * 1024 * 1024
MAX_REDIRECTS = 5
HTTP_TIMEOUT = 6


def normalize_repo_url(url):
    """Normalize a repository base URL with a single trailing slash."""
    if not url or not isinstance(url, str):
        return ""
    stripped = url.strip()
    if not stripped:
        return ""
    return stripped.rstrip("/") + "/"


def is_valid_catalog_url(url):
    """Validate that a catalog or forge URL is a well-formed HTTPS URI with a valid host and port."""
    if not url or not isinstance(url, str):
        return False
    if any(ch.isspace() for ch in url):
        return False
    try:
        parsed = urllib.parse.urlparse(url)
        # Access parsed.port explicitly so malformed or out-of-range ports raise ValueError
        _ = parsed.port
    except Exception:
        return False
    return parsed.scheme == "https" and bool(parsed.netloc) and bool(parsed.hostname)


RESERVED_REPO_NAMES = {"default", "subscription", "nethforge"}


def suggest_repo_name(forge_id, existing_names=()):
    """Suggest a clean, unique repository slug for a community forge.

    Reserved built-in repository names ('default', 'subscription', 'nethforge')
    are never assigned to untrusted catalog entries. Priority ordering is
    governed by numeric repository priority (default 50 for community vs. 80
    for NethForge and 100 for official).
    """
    slug = re.sub(r"[^a-z0-9_-]+", "-", str(forge_id or "").lower()).strip("-")
    if not slug:
        slug = "community"
    if slug in RESERVED_REPO_NAMES:
        slug = f"community-{slug}"
    base = slug
    existing = {str(n).lower() for n in existing_names}
    if base not in existing:
        return base
    suffix = 2
    while f"{base}-{suffix}" in existing:
        suffix += 1
    return f"{base}-{suffix}"


def get_catalog_config(rdb):
    """Return effective community app catalog configuration from Redis.

    When cluster/app_catalog.enabled is unset, discovery defaults to disabled
    (opt-in) on subscribed clusters and enabled on community clusters.
    """
    cfg = rdb.hgetall(CATALOG_CONFIG_KEY) or {}
    subscription_is_active = cluster.modules._has_subscription(rdb)
    explicit_enabled = cfg.get("enabled")
    if explicit_enabled in ("0", "1"):
        enabled = explicit_enabled == "1"
    else:
        enabled = not subscription_is_active
    url = (cfg.get("url") or "").strip() or DEFAULT_CATALOG_URL
    return {
        "enabled": enabled,
        "url": url,
        "default_url": DEFAULT_CATALOG_URL,
        "subscription_is_active": subscription_is_active,
    }


def set_catalog_config(rdb, enabled, url=None):
    """Persist catalog configuration in Redis and invalidate cached data.

    - url is None: preserve the currently configured URL in Redis (or default if unset).
    - url == "": explicitly reset to DEFAULT_CATALOG_URL.
    - non-empty url: must pass is_valid_catalog_url().
    """
    if url is None:
        existing = (rdb.hget(CATALOG_CONFIG_KEY, "url") or "").strip()
        target_url = existing or DEFAULT_CATALOG_URL
    else:
        target_url = str(url).strip() or DEFAULT_CATALOG_URL
    if not is_valid_catalog_url(target_url):
        raise ValueError("invalid_catalog_url")
    rdb.hset(
        CATALOG_CONFIG_KEY,
        mapping={
            "enabled": "1" if enabled else "0",
            "url": target_url,
        },
    )
    rdb.delete(CATALOG_CACHE_KEY)
    return get_catalog_config(rdb)


def _validate_catalog_payload(payload):
    return (
        isinstance(payload, dict)
        and isinstance(payload.get("forges"), list)
        and isinstance(payload.get("apps"), list)
    )


def _http_get_bounded(osession, url):
    """Fetch url with bounded redirects, preventing HTTPS downgrade, and enforce MAX_CATALOG_BYTES."""
    require_https = urllib.parse.urlparse(url).scheme == "https"
    current_url = url
    for _ in range(MAX_REDIRECTS + 1):
        with osession.get(
            current_url,
            timeout=HTTP_TIMEOUT,
            stream=True,
            allow_redirects=False,
        ) as resp:
            if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
                next_url = urllib.parse.urljoin(current_url, resp.headers["Location"])
                if require_https and not is_valid_catalog_url(next_url):
                    raise ValueError("invalid_redirect_url")
                current_url = next_url
                continue
            resp.raise_for_status()
            chunks = []
            total = 0
            for chunk in resp.iter_content(chunk_size=65536):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_CATALOG_BYTES:
                    raise ValueError("catalog_too_large")
                chunks.append(chunk)
            raw_text = b"".join(chunks).decode("utf-8")
            updated = resp.headers.get("Last-Modified", "")
            return raw_text, updated
    raise ValueError("too_many_redirects")


def fetch_catalog(rdb, url, force_refresh=False):
    """Fetch and cache the remote catalog JSON.

    Uses a 3600s cache on success and a 60s error cache on failure to prevent
    repeated timeout stalls across burst calls.
    """
    if not force_refresh:
        hcache = rdb.hgetall(CATALOG_CACHE_KEY) or {}
        if hcache.get("url") == url:
            if hcache.get("error"):
                return None, hcache.get("error_message") or "catalog_unreachable"
            cached_data = hcache.get("data")
            if cached_data:
                try:
                    parsed = json.loads(cached_data)
                    if _validate_catalog_payload(parsed):
                        return parsed, ""
                except Exception as ex:
                    print(agent.SD_WARNING + "Invalid cached catalog JSON:", ex, file=sys.stderr)

    try:
        with cluster.modules._get_http_session() as osession:
            raw_text, updated = _http_get_bounded(osession, url)
        parsed = json.loads(raw_text)
        if not _validate_catalog_payload(parsed):
            raise ValueError("invalid_catalog_format")
    except Exception as ex:
        err_msg = str(ex) or "catalog_unreachable"
        print(agent.SD_WARNING + f"Fetching app catalog {url}:", ex, file=sys.stderr)
        rdb.delete(CATALOG_CACHE_KEY)
        rdb.hset(
            CATALOG_CACHE_KEY,
            mapping={
                "error": "1",
                "url": url,
                "error_message": err_msg,
            },
        )
        rdb.expire(CATALOG_CACHE_KEY, CATALOG_ERROR_TTL)
        return None, err_msg

    rdb.delete(CATALOG_CACHE_KEY)
    rdb.hset(
        CATALOG_CACHE_KEY,
        mapping={
            "data": raw_text,
            "url": url,
            "updated": updated,
        },
    )
    rdb.expire(CATALOG_CACHE_KEY, CATALOG_CACHE_TTL)
    return parsed, ""


def _variant_min_core_ok(min_core_str, leader_core_version):
    if not min_core_str:
        return True
    return cluster.modules._min_core_ok(
        {"labels": {"org.nethserver.min-core": str(min_core_str)}},
        leader_core_version,
    )


def _calc_variant_certification_level(variant, forge, has_subscription):
    forge_url = (forge or {}).get("url") or ""
    try:
        authority = urllib.parse.urlparse(forge_url).hostname or ""
    except Exception:
        authority = ""
    return cluster.modules._calc_certification_level(
        {
            "repository_authority": authority,
            "source": variant.get("source") or "",
        },
        has_subscription=has_subscription,
    )


def list_catalog(rdb, force_refresh=False):
    """Return the community app catalog enriched with local cluster state.

    When catalog discovery is disabled, returns immediately with zero outbound
    network requests.
    """
    cfg = get_catalog_config(rdb)
    leader_core_version = cluster.modules._get_leader_core_version()
    result = {
        "enabled": cfg["enabled"],
        "url": cfg["url"],
        "default_url": cfg["default_url"],
        "subscription_is_active": cfg["subscription_is_active"],
        "leader_core_version": str(leader_core_version),
        "generated_at": None,
        "fetch_error": "",
        "forges": [],
        "apps": [],
    }

    if not cfg["enabled"]:
        return result

    raw_catalog, fetch_error = fetch_catalog(rdb, cfg["url"], force_refresh=force_refresh)
    if raw_catalog is None:
        result["fetch_error"] = fetch_error or "catalog_unreachable"
        return result

    existing_names = []
    url_to_repo = {}
    for krepo in rdb.scan_iter("cluster/repository/*"):
        repo_name = os.path.basename(krepo)
        repo_hash = rdb.hgetall(krepo) or {}
        existing_names.append(repo_name)
        norm_url = normalize_repo_url(repo_hash.get("url"))
        if norm_url:
            url_to_repo[norm_url] = {
                "name": repo_name,
                "status": repo_hash.get("status", "0") == "1",
                "testing": repo_hash.get("testing", "0") == "1",
                "priority": cluster.modules.get_repository_priority(repo_name, repo_hash),
            }

    installed_by_source = cluster.modules.list_installed(rdb, skip_core_modules=True)

    assigned_names = list(existing_names)
    enriched_forges = []
    forge_by_id = {}
    for forge in raw_catalog.get("forges", []):
        if not isinstance(forge, dict) or not isinstance(forge.get("id"), str) or not forge["id"]:
            continue
        raw_url = forge.get("url")
        if not is_valid_catalog_url(raw_url):
            continue
        fcopy = dict(forge)
        fcopy["url"] = normalize_repo_url(raw_url)
        raw_alt = fcopy.get("alt_url")
        fcopy["alt_url"] = normalize_repo_url(raw_alt) if is_valid_catalog_url(raw_alt) else None
        fcopy["name"] = str(fcopy.get("name") or fcopy["id"])
        fcopy["kind"] = str(fcopy.get("kind") or "community")
        if not isinstance(fcopy.get("app_count"), int):
            fcopy["app_count"] = 0

        matched = None
        for candidate in (fcopy["url"], fcopy["alt_url"]):
            if candidate and candidate in url_to_repo:
                matched = url_to_repo[candidate]
                break

        if matched:
            fcopy["configured"] = True
            fcopy["enabled"] = matched["status"]
            fcopy["testing"] = matched["testing"]
            fcopy["local_name"] = matched["name"]
            fcopy["suggested_repo_name"] = matched["name"]
            fcopy["priority"] = matched["priority"]
            fcopy["suggested_priority"] = matched["priority"]
        else:
            suggested = suggest_repo_name(fcopy["id"], assigned_names)
            assigned_names.append(suggested)
            suggested_prio = cluster.modules.default_repository_priority("", fcopy["url"])
            fcopy["configured"] = False
            fcopy["enabled"] = False
            fcopy["testing"] = False
            fcopy["local_name"] = None
            fcopy["suggested_repo_name"] = suggested
            fcopy["priority"] = suggested_prio
            fcopy["suggested_priority"] = suggested_prio

        enriched_forges.append(fcopy)
        forge_by_id[fcopy["id"]] = fcopy

    has_sub = cfg["subscription_is_active"]
    enriched_apps = []
    for app in raw_catalog.get("apps", []):
        if not isinstance(app, dict) or not isinstance(app.get("id"), str) or not app["id"]:
            continue
        acopy = dict(app)
        acopy["categories"] = [str(c) for c in (app.get("categories") or []) if isinstance(c, str)]
        acopy["official"] = bool(app.get("official", False))
        enriched_variants = []
        for variant in app.get("variants") or []:
            if not isinstance(variant, dict):
                continue
            raw_forges = [str(f) for f in (variant.get("forges") or []) if isinstance(f, str) and f in forge_by_id]
            if not raw_forges:
                continue
            vcopy = dict(variant)
            vcopy["forges"] = raw_forges
            vcopy["developer"] = str(vcopy.get("developer") or raw_forges[0])
            vcopy["kind"] = str(vcopy.get("kind") or forge_by_id[raw_forges[0]]["kind"])
            if not isinstance(vcopy.get("description"), dict):
                vcopy["description"] = {}
            if not isinstance(vcopy.get("docs"), dict):
                vcopy["docs"] = {}
            if not isinstance(vcopy.get("checks"), dict):
                vcopy["checks"] = {}
            vcopy["archived"] = bool(vcopy.get("archived", False))

            primary_forge = forge_by_id.get(raw_forges[0])
            cert_level = _calc_variant_certification_level(vcopy, primary_forge, has_sub)
            tech = vcopy.get("tech") if isinstance(vcopy.get("tech"), dict) else {}
            is_rootfull = bool(tech.get("rootfull", False))
            min_core_ok = _variant_min_core_ok(vcopy.get("min_core"), leader_core_version)
            blocked_by_sub = bool(has_sub and is_rootfull and cert_level < 3)
            testing_only = bool(not vcopy.get("stable") and vcopy.get("testing"))
            source = str(vcopy.get("source") or "")

            vcopy["certification_level"] = cert_level
            vcopy["rootfull"] = is_rootfull
            vcopy["min_core_ok"] = min_core_ok
            vcopy["blocked_by_subscription"] = blocked_by_sub
            vcopy["testing_only"] = testing_only
            vcopy["installed"] = installed_by_source.get(source, [])
            enriched_variants.append(vcopy)

        if not enriched_variants:
            continue
        acopy["variants"] = enriched_variants
        enriched_apps.append(acopy)

    generated_at = raw_catalog.get("generated_at")
    result["generated_at"] = generated_at if isinstance(generated_at, str) else None
    result["forges"] = enriched_forges
    result["apps"] = enriched_apps
    return result
