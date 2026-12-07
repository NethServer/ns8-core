/*
 * Copyright (C) 2026 Nethesis S.r.l.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

/**
 * Manages UUID-scoped $root cluster task listeners without leaks.
 * Automatically detaches unfired sibling events (aborted / validation-failed /
 * completed) on any terminal outcome, on task-creation failure, and in
 * beforeDestroy().
 */
export default {
  created() {
    this._activeTaskCleanups = new Set();
  },
  beforeDestroy() {
    if (!this._activeTaskCleanups) {
      return;
    }
    for (const cleanup of Array.from(this._activeTaskCleanups)) {
      cleanup();
    }
    this._activeTaskCleanups.clear();
  },
  methods: {
    registerTaskListeners(taskAction, eventId, handlers = {}) {
      if (!this._activeTaskCleanups) {
        this._activeTaskCleanups = new Set();
      }
      const pairs = [];
      let cleaned = false;

      const cleanup = () => {
        if (cleaned) {
          return;
        }
        cleaned = true;
        for (const [eventName, fn] of pairs) {
          this.$root.$off(eventName, fn);
        }
        this._activeTaskCleanups.delete(cleanup);
      };

      const bindTerminal = (suffix, cb) => {
        if (!cb) {
          return;
        }
        const eventName = `${taskAction}-${suffix}-${eventId}`;
        const wrapped = (...args) => {
          cleanup();
          cb(...args);
        };
        pairs.push([eventName, wrapped]);
        this.$root.$once(eventName, wrapped);
      };

      if (handlers.validationOk) {
        const eventName = `${taskAction}-validation-ok-${eventId}`;
        const wrapped = (...args) => {
          handlers.validationOk(...args);
        };
        pairs.push([eventName, wrapped]);
        this.$root.$once(eventName, wrapped);
      }

      bindTerminal("completed", handlers.completed);
      bindTerminal("aborted", handlers.aborted);
      bindTerminal("validation-failed", handlers.validationFailed);

      this._activeTaskCleanups.add(cleanup);
      return cleanup;
    },
  },
};
