/*
 * Copyright (C) 2026 Nethesis S.r.l.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const SEMVER_RE =
  /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?$/;

export function parseSemverTag(tag) {
  if (!tag || typeof tag !== "string") {
    return null;
  }
  const match = SEMVER_RE.exec(tag.trim());
  if (!match) {
    return null;
  }
  return {
    major: parseInt(match[1], 10),
    minor: parseInt(match[2], 10),
    patch: parseInt(match[3], 10),
    prerelease: match[4] || "",
  };
}

export function compareSemver(a, b) {
  const pa = typeof a === "string" ? parseSemverTag(a) : a;
  const pb = typeof b === "string" ? parseSemverTag(b) : b;
  if (!pa || !pb) {
    return 0;
  }
  if (pa.major !== pb.major) {
    return pa.major - pb.major;
  }
  if (pa.minor !== pb.minor) {
    return pa.minor - pb.minor;
  }
  if (pa.patch !== pb.patch) {
    return pa.patch - pb.patch;
  }
  if (pa.prerelease === pb.prerelease) {
    return 0;
  }
  if (!pa.prerelease) {
    return 1;
  }
  if (!pb.prerelease) {
    return -1;
  }
  return pa.prerelease > pb.prerelease ? 1 : -1;
}

export function buildTrackFromMode(mode, tag) {
  if (!mode || mode === "latest") {
    return "";
  }
  const parsed = parseSemverTag(tag);
  if (mode === "major") {
    return parsed ? `${parsed.major}.x` : "";
  }
  if (mode === "minor") {
    return parsed ? `${parsed.major}.${parsed.minor}.x` : "";
  }
  if (mode === "pin") {
    return parsed ? `=${tag.trim()}` : "";
  }
  return "";
}

export function inferModeFromTrack(track, currentTag) {
  const val = (track || "").trim();
  if (!val) {
    return "latest";
  }
  const parsed = parseSemverTag(currentTag);
  if (parsed) {
    if (val === `${parsed.major}.x`) {
      return "major";
    }
    if (val === `${parsed.major}.${parsed.minor}.x`) {
      return "minor";
    }
    if (val === `=${currentTag.trim()}`) {
      return "pin";
    }
  }
  return "custom";
}

export function trackForTargetVersion(existingTrack, targetTag) {
  const val = (existingTrack || "").trim();
  if (!val) {
    return "";
  }
  const parsed = parseSemverTag(targetTag);
  if (!parsed) {
    return "";
  }
  if (/^(?:0|[1-9]\d*)\.x$/.test(val)) {
    return `${parsed.major}.x`;
  }
  if (/^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.x$/.test(val)) {
    return `${parsed.major}.${parsed.minor}.x`;
  }
  if (val.startsWith("=")) {
    return `=${targetTag.trim()}`;
  }
  return "";
}
