<!--
  Copyright (C) 2026 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <NsModal
    size="default"
    :visible="isShown"
    :isLoading="loading"
    :primaryButtonDisabled="loading"
    autoHideOff
    @modal-hide-request="onHideRequest"
    @secondary-click="onHideRequest"
    @primary-click="savePolicy"
  >
    <template slot="title">{{ modalTitle }}</template>
    <template v-if="isShown && app && instance" slot="content">
      <p class="mg-bottom-md">
        {{
          $t("software_center.module_policy_description", {
            instance: instanceLabel,
            version: instance.version,
          })
        }}
      </p>
      <NsInlineNotification
        v-if="instance.repository_missing && instance.repository"
        kind="warning"
        :title="$t('software_center.pinned_repository_missing_title')"
        :description="
          $t('software_center.pinned_repository_missing_description', {
            repository: instance.repository,
          })
        "
        :showCloseButton="false"
      />
      <NsInlineNotification
        v-if="error.general"
        kind="error"
        :title="$t('action.set-module-policy')"
        :description="error.general"
        :showCloseButton="false"
      />
      <cv-form @submit.prevent="savePolicy">
        <cv-select
          :label="$t('software_center.update_repository_pin')"
          :helper-text="$t('software_center.update_repository_pin_helper')"
          v-model="selectedRepository"
          :disabled="loading"
        >
          <cv-select-option value="">{{
            $t("software_center.repository_auto_priority")
          }}</cv-select-option>
          <cv-select-option
            v-if="instance.repository_missing && instance.repository"
            :value="instance.repository"
          >
            {{
              $t("software_center.repository_missing_option", {
                name: instance.repository,
              })
            }}
          </cv-select-option>
          <cv-select-option
            v-for="repo in availableRepositories"
            :key="repo.name"
            :value="repo.name"
          >
            {{ formatRepoOption(repo) }}
          </cv-select-option>
        </cv-select>

        <cv-select
          :label="$t('software_center.version_track_label')"
          :helper-text="$t('software_center.version_track_helper')"
          v-model="selectedTrackMode"
          :disabled="loading"
          class="mg-top-md"
        >
          <cv-select-option value="latest">{{
            $t("software_center.version_track_latest")
          }}</cv-select-option>
          <cv-select-option v-if="parsedVersion" value="major">
            {{
              $t("software_center.version_track_major", {
                track: `${parsedVersion.major}.x`,
              })
            }}
          </cv-select-option>
          <cv-select-option v-if="parsedVersion" value="minor">
            {{
              $t("software_center.version_track_minor", {
                track: `${parsedVersion.major}.${parsedVersion.minor}.x`,
              })
            }}
          </cv-select-option>
          <cv-select-option v-if="parsedVersion" value="pin">
            {{
              $t("software_center.version_track_pin", {
                version: instance.version,
              })
            }}
          </cv-select-option>
          <cv-select-option v-if="initialCustomTrack" value="custom">
            {{
              $t("software_center.version_track_custom", {
                track: initialCustomTrack,
              })
            }}
          </cv-select-option>
        </cv-select>
      </cv-form>
    </template>
    <template slot="secondary-button">{{ $t("common.cancel") }}</template>
    <template slot="primary-button">{{ $t("common.save") }}</template>
  </NsModal>
</template>

<script>
import to from "await-to-js";
import { TaskService, UtilService } from "@nethserver/ns8-ui-lib";
import TaskEventsMixin from "@/mixins/taskEvents";
import {
  buildTrackFromMode,
  inferModeFromTrack,
  parseSemverTag,
} from "@/utils/versionTrack";

export default {
  name: "ModulePolicyModal",
  mixins: [TaskService, UtilService, TaskEventsMixin],
  props: {
    isShown: Boolean,
    app: {
      type: Object,
      default: null,
    },
    instance: {
      type: Object,
      default: null,
    },
  },
  data() {
    return {
      selectedRepository: "",
      selectedTrackMode: "latest",
      initialCustomTrack: "",
      loading: false,
      error: {
        general: "",
      },
    };
  },
  computed: {
    instanceLabel() {
      if (!this.instance) {
        return "";
      }
      return this.instance.ui_name
        ? `${this.instance.ui_name} (${this.instance.id})`
        : this.instance.id;
    },
    modalTitle() {
      if (!this.instance) {
        return this.$t("software_center.module_policy_title");
      }
      return this.$t("software_center.module_policy_title_for", {
        instance: this.instance.ui_name || this.instance.id,
      });
    },
    parsedVersion() {
      return this.instance ? parseSemverTag(this.instance.version) : null;
    },
    availableRepositories() {
      if (!this.app) {
        return [];
      }
      if (
        Array.isArray(this.app.repositories) &&
        this.app.repositories.length
      ) {
        return this.app.repositories;
      }
      if (this.app.repository && this.app.repository !== "__local__") {
        return [
          {
            name: this.app.repository,
            priority: this.app.priority,
            testing: false,
          },
        ];
      }
      return [];
    },
    effectiveVersionTrack() {
      if (this.selectedTrackMode === "custom") {
        return this.initialCustomTrack;
      }
      return buildTrackFromMode(
        this.selectedTrackMode,
        this.instance ? this.instance.version : ""
      );
    },
  },
  watch: {
    isShown(val) {
      if (val && this.instance) {
        this.error.general = "";
        this.loading = false;
        this.selectedRepository = this.instance.repository || "";
        const mode = inferModeFromTrack(
          this.instance.version_track,
          this.instance.version
        );
        this.selectedTrackMode = mode;
        this.initialCustomTrack =
          mode === "custom" ? this.instance.version_track || "" : "";
      }
    },
  },
  methods: {
    formatRepoOption(repo) {
      const parts = [repo.name];
      if (typeof repo.priority === "number") {
        parts.push(
          this.$t("software_center.repo_priority_short", {
            priority: repo.priority,
          })
        );
      }
      if (repo.testing) {
        parts.push(this.$t("software_center.discover_testing_tag"));
      }
      return parts.join(" · ");
    },
    onHideRequest() {
      if (this.loading) {
        return;
      }
      this.$emit("close");
    },
    async savePolicy() {
      if (!this.instance || this.loading) {
        return;
      }
      this.error.general = "";
      this.loading = true;
      const taskAction = "set-module-policy";
      const eventId = this.getUuid();

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: () => {
          this.loading = false;
          this.error.general = this.$t("error.generic_error");
        },
        validationFailed: (validationErrors) => {
          this.loading = false;
          const first = validationErrors && validationErrors[0];
          const key = first ? "software_center." + first.error : "";
          this.error.general =
            key && this.$te(key)
              ? this.$t(key)
              : this.$t("error.generic_error");
        },
        completed: () => {
          this.loading = false;
          this.$emit("policyUpdated");
          this.$emit("close");
        },
      });

      const payload = {
        instance: this.instance.id,
        version_track: this.effectiveVersionTrack,
      };
      const unchangedMissingRepo =
        this.instance.repository_missing &&
        this.selectedRepository === (this.instance.repository || "");
      if (!unchangedMissingRepo) {
        payload.repository = this.selectedRepository;
      }

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: payload,
          extra: {
            title: this.$t("action." + taskAction),
            description: this.$t("common.processing"),
            eventId,
          },
        })
      );
      if (res[0]) {
        cleanup();
        this.loading = false;
        this.error.general = this.getErrorMessage(res[0]);
      }
    },
  },
};
</script>

<style scoped lang="scss">
@import "../../styles/carbon-utils";
</style>
