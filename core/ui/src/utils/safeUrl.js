/*
 * Copyright (C) 2026 Nethesis S.r.l.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

const UNSAFE_URL_CHARS = /[\s'"()<>]/;

/**
 * Validate external http(s) URLs and reject characters that could break out of
 * unquoted CSS url(...) contexts such as ImageGallery backgrounds.
 */
export function isSafeHttpUrl(value) {
  if (typeof value !== "string" || !value || UNSAFE_URL_CHARS.test(value)) {
    return false;
  }
  try {
    const parsed = new URL(value);
    return parsed.protocol === "https:" || parsed.protocol === "http:";
  } catch {
    return false;
  }
}
