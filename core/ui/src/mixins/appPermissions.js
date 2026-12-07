/*
 * Copyright (C) 2026 Nethesis S.r.l.
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

export default {
  methods: {
    resolveAppPermissions(rootfull, authzEntries) {
      const permissions = [];

      // a rootfull app is not limited by its roles, so this goes first
      if (rootfull) {
        permissions.push({
          raw: "org.nethserver.rootfull",
          description: this.$t("software_center.app_permission_rootfull"),
          target: this.$t("software_center.app_permission_targets.node"),
        });
      }

      const entries = Array.isArray(authzEntries)
        ? authzEntries
        : String(authzEntries || "")
            .trim()
            .split(/\s+/);

      // core keeps only the last entry of a repeated selector, roles are not merged
      const rolesBySelector = new Map();
      for (const entry of entries) {
        if (typeof entry !== "string" || !entry.trim()) {
          continue;
        }
        const trimmed = entry.trim();
        const sep = trimmed.indexOf(":");
        if (sep < 1) {
          continue;
        }
        const selector = trimmed.slice(0, sep);
        const roles = trimmed
          .slice(sep + 1)
          .split(",")
          .map((r) => r.trim())
          .filter(Boolean);
        rolesBySelector.delete(selector);
        rolesBySelector.set(selector, roles);
      }

      for (const [selector, roles] of rolesBySelector) {
        const at = selector.indexOf("@");
        const module = at < 0 ? selector : selector.slice(0, at);
        const scope = at < 0 ? "" : selector.slice(at + 1);

        for (const role of new Set(roles)) {
          // core grants self:selfadm to every app, it gives nothing on other components
          if (!role || (module === "self" && role === "selfadm")) {
            continue;
          }
          permissions.push(
            this.describePermission(module, scope, role, `${selector}:${role}`)
          );
        }
      }
      return permissions;
    },
    describePermission(module, scope, role, raw) {
      // a bare number selects a node by its ID, like "1:fwadm"
      const nodeId = !scope && /^\d+$/.test(module) ? module : "";
      const agentType = nodeId ? "node" : module;
      // without a scope, only node and cluster resolve to an agent
      const resolved = scope || agentType === "node" || agentType === "cluster";
      const moduleName = module.charAt(0).toUpperCase() + module.slice(1);
      const pairKey = `software_center.app_permissions.${agentType}_${role}`;
      const coreRoleKey = `software_center.app_permission_core_roles.${role}`;
      let description;

      if (resolved && this.$te(pairKey)) {
        description = this.$t(pairKey);
      } else if (resolved && this.$te(coreRoleKey)) {
        // roles like "reader" are created by core on every module
        description = this.$t(coreRoleKey, { module: moduleName });
      } else {
        description = this.$t("software_center.app_permission_generic", {
          role,
          module: moduleName,
        });
      }

      let target = moduleName;
      if (nodeId) {
        target = this.$t("software_center.app_permission_targets.node_id", {
          id: nodeId,
        });
      } else {
        const targetKey = scope
          ? `software_center.app_permission_scopes.${scope}`
          : `software_center.app_permission_targets.${module}`;
        if (this.$te(targetKey)) {
          target = this.$t(targetKey, { module: moduleName });
        }
      }
      return { raw, description, target };
    },
  },
};
