<!--
  Copyright (C) 2023 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <NsModal
    size="default"
    :visible="isShown"
    @modal-hidden="onModalHidden"
    @primary-click="updateModule"
    :primary-button-disabled="!selectedTargetTag || isSubmitting"
    :isLoading="isSubmitting"
    class="no-pad-modal"
  >
    <template slot="title">{{
      app ? $t("software_center.update_app", { app: app.name }) : ""
    }}</template>
    <template v-if="app && instance" slot="content">
      <cv-form @submit.prevent="updateModule">
        <NsInlineNotification
          v-if="isSelectedTargetTesting"
          kind="warning"
          :title="$t('software_center.update_to_testing_version')"
          :description="
            $t('software_center.update_to_testing_version_warning', {
              appName: app.name,
            })
          "
          :showCloseButton="false"
        />
        <div class="mg-bottom-md">
          {{
            $t(
              isSelectedTargetTesting
                ? "software_center.about_to_update_app_to_testing_version"
                : "software_center.about_to_update_app",
              {
                app: instanceLabel,
                version: instance.version,
                newVersion: selectedTargetTag || appVersion,
              }
            )
          }}
        </div>
        <div v-if="effectiveRepositoryName" class="mg-bottom-sm repo-hint">
          {{
            $t("software_center.update_source_repository", {
              repository: effectiveRepositoryName,
            })
          }}
        </div>
        <cv-select
          v-if="targetVersions.length > 1"
          :label="$t('software_center.target_version')"
          :helper-text="$t('software_center.target_version_helper')"
          v-model="selectedTargetTag"
          :disabled="isSubmitting"
          class="mg-bottom-md"
        >
          <cv-select-option
            v-for="ver in targetVersions"
            :key="ver.tag"
            :value="ver.tag"
          >
            {{ formatTargetVersion(ver) }}
          </cv-select-option>
        </cv-select>
        <template v-if="isSelectedOutsideTrack">
          <NsInlineNotification
            kind="info"
            :title="$t('software_center.outside_track_update_title')"
            :description="
              $t('software_center.outside_track_update_description', {
                currentTrack: instance.version_track,
                newTrack: suggestedNewTrackLabel,
              })
            "
            :showCloseButton="false"
          />
          <NsCheckbox
            v-model="updateTrackOnUpgrade"
            value="updateTrackOnUpgrade"
            :disabled="isSubmitting"
            :label="
              $t('software_center.update_track_checkbox', {
                newTrack: suggestedNewTrackLabel,
              })
            "
          />
        </template>
        <div v-if="error.updateModule">
          <NsInlineNotification
            kind="error"
            :title="$t('action.update-module')"
            :description="error.updateModule"
            :showCloseButton="false"
          />
        </div>
      </cv-form>
    </template>
    <template slot="secondary-button">{{ $t("common.cancel") }}</template>
    <template slot="primary-button">{{
      $t("software_center.update")
    }}</template>
  </NsModal>
</template>

<script>
import { UtilService, TaskService, IconService } from "@nethserver/ns8-ui-lib";
import TaskEventsMixin from "@/mixins/taskEvents";
import { trackForTargetVersion } from "@/utils/versionTrack";
import to from "await-to-js";

export default {
  name: "UpdateAppModal",
  mixins: [UtilService, TaskService, IconService, TaskEventsMixin],
  props: {
    isShown: Boolean,
    app: { type: [Object, null] },
    instance: { type: [Object, null] },
    isUpdatingToTestingVersion: { type: Boolean, default: false },
  },
  data() {
    return {
      selectedTargetTag: "",
      updateTrackOnUpgrade: true,
      isSubmitting: false,
      activeSubmissionId: "",
      error: {
        updateModule: "",
      },
    };
  },
  computed: {
    instanceLabel() {
      if (!this.instance) {
        return "";
      }

      if (this.instance.ui_name) {
        return `${this.instance.ui_name} (${this.instance.id})`;
      } else {
        return this.instance.id;
      }
    },
    instanceUpdate() {
      if (!this.app || !this.instance || !Array.isArray(this.app.updates)) {
        return null;
      }
      return this.app.updates.find((u) => u.id === this.instance.id) || null;
    },
    effectiveRepositoryName() {
      if (this.instance && this.instance.repository_missing) {
        return "";
      }
      if (this.instanceUpdate && this.instanceUpdate.repository) {
        return this.instanceUpdate.repository;
      }
      if (this.instance && this.instance.effective_repository) {
        return this.instance.effective_repository;
      }
      return this.app && this.app.repository !== "__local__"
        ? this.app.repository
        : "";
    },
    effectiveRepoOffer() {
      if (
        !this.app ||
        !Array.isArray(this.app.repositories) ||
        !this.effectiveRepositoryName
      ) {
        return null;
      }
      return (
        this.app.repositories.find(
          (r) => r.name === this.effectiveRepositoryName
        ) || null
      );
    },
    targetVersions() {
      if (!this.instance || this.instance.repository_missing) {
        return [];
      }
      const serverVersions =
        (this.instanceUpdate &&
          Array.isArray(this.instanceUpdate.available_versions) &&
          this.instanceUpdate.available_versions.length &&
          this.instanceUpdate.available_versions) ||
        (Array.isArray(this.instance.available_versions) &&
          this.instance.available_versions) ||
        [];
      if (!serverVersions.length) {
        return [];
      }
      if (this.isUpdatingToTestingVersion) {
        const testingOnly = serverVersions.filter((v) => v.testing);
        return testingOnly.length ? testingOnly : serverVersions;
      }
      const allowTesting = Boolean(
        this.effectiveRepoOffer && this.effectiveRepoOffer.testing
      );
      const filtered = serverVersions.filter(
        (v) =>
          allowTesting ||
          !v.testing ||
          (this.instanceUpdate && v.tag === this.instanceUpdate.update)
      );
      return filtered.length ? filtered : serverVersions;
    },
    appVersion() {
      if (this.instance && this.instance.repository_missing) {
        return "";
      }
      if (this.isUpdatingToTestingVersion) {
        if (this.instanceUpdate && this.instanceUpdate.testing_update) {
          return this.instanceUpdate.testing_update;
        }
        return this.targetVersions.length ? this.targetVersions[0].tag : "";
      } else {
        if (this.instanceUpdate && this.instanceUpdate.update) {
          return this.instanceUpdate.update;
        }
        return this.targetVersions.length ? this.targetVersions[0].tag : "";
      }
    },
    selectedTargetObj() {
      return (
        this.targetVersions.find((v) => v.tag === this.selectedTargetTag) ||
        null
      );
    },
    isSelectedTargetTesting() {
      if (this.selectedTargetObj) {
        return Boolean(this.selectedTargetObj.testing);
      }
      return this.isUpdatingToTestingVersion;
    },
    isSelectedOutsideTrack() {
      return Boolean(
        this.instance &&
          this.instance.version_track &&
          this.selectedTargetObj &&
          this.selectedTargetObj.in_track === false
      );
    },
    suggestedNewTrack() {
      if (!this.isSelectedOutsideTrack) {
        return this.instance ? this.instance.version_track || "" : "";
      }
      return trackForTargetVersion(
        this.instance.version_track,
        this.selectedTargetTag
      );
    },
    suggestedNewTrackLabel() {
      return (
        this.suggestedNewTrack ||
        this.$t("software_center.version_track_latest")
      );
    },
  },
  watch: {
    isShown(val) {
      if (val) {
        this.error.updateModule = "";
        this.isSubmitting = false;
        this.activeSubmissionId = "";
        this.updateTrackOnUpgrade = true;
        this.selectedTargetTag = this.appVersion;
      }
    },
    appVersion(val) {
      if (this.isShown && !this.selectedTargetTag && val) {
        this.selectedTargetTag = val;
      }
    },
  },
  methods: {
    formatTargetVersion(ver) {
      const notes = [];
      if (
        (!this.isUpdatingToTestingVersion &&
          this.instanceUpdate &&
          ver.tag === this.instanceUpdate.update) ||
        (this.isUpdatingToTestingVersion &&
          this.instanceUpdate &&
          ver.tag === this.instanceUpdate.testing_update)
      ) {
        notes.push(this.$t("software_center.recommended_tag"));
      }
      if (ver.testing) {
        notes.push(this.$t("software_center.discover_testing_tag"));
      }
      if (ver.in_track === false) {
        notes.push(this.$t("software_center.outside_track_tag"));
      }
      return notes.length ? `${ver.tag} (${notes.join(", ")})` : ver.tag;
    },
    async updateModule() {
      const targetVersion = this.selectedTargetTag || this.appVersion;
      if (!targetVersion || !this.app || !this.instance || this.isSubmitting) {
        return;
      }
      this.error.updateModule = "";
      this.isSubmitting = true;
      const shouldUpdateTrack =
        this.isSelectedOutsideTrack && this.updateTrackOnUpgrade;
      const targetInstanceId = this.instance.id;
      const taskAction = "update-module";
      const eventId = this.getUuid();
      this.activeSubmissionId = eventId;

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: (taskResult, taskContext) => {
          if (this.activeSubmissionId === eventId) {
            this.isSubmitting = false;
          }
          console.error(`${taskContext.action} aborted`, taskResult);
        },
        validationFailed: () => {
          if (this.activeSubmissionId === eventId) {
            this.isSubmitting = false;
          }
        },
        completed: () => {
          if (this.activeSubmissionId === eventId) {
            this.isSubmitting = false;
          }
          this.$emit("updateCompleted");
        },
      });

      const payload = {
        module_url: this.app.source + ":" + targetVersion,
        instances: [targetInstanceId],
      };
      if (shouldUpdateTrack) {
        payload.version_track = this.suggestedNewTrack;
      }

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: payload,
          extra: {
            title: this.$t("software_center.update_app", {
              app: this.instance.ui_name || this.instance.id,
            }),
            description: this.$t("software_center.updating_to_version", {
              version: targetVersion,
            }),
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        cleanup();
        if (this.activeSubmissionId === eventId) {
          this.isSubmitting = false;
        }
        console.error(`error creating task ${taskAction}`, err);
        this.error.updateModule = this.getErrorMessage(err);
        return;
      }

      // emit event to close modal
      this.$emit("hide");
    },
    onModalHidden() {
      this.clearErrors();
      this.isSubmitting = false;
      this.activeSubmissionId = "";
      this.$emit("hide");
    },
  },
};
</script>

<style scoped lang="scss">
@import "../../styles/carbon-utils";

.repo-hint {
  color: $text-02;
  font-size: 0.875rem;
}
</style>
