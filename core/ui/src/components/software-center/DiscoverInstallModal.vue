<!--
  Copyright (C) 2026 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <NsModal
    size="default"
    :visible="isShown"
    :isLoading="loading"
    :primaryButtonDisabled="!canSubmit || loading"
    autoHideOff
    @modal-hide-request="onHideRequest"
    @secondary-click="onHideRequest"
    @primary-click="submitConsent"
  >
    <template slot="title">{{ modalTitle }}</template>
    <template v-if="isShown && variant && forge" slot="content">
      <NsInlineNotification
        v-if="error.general"
        kind="error"
        :title="error.title"
        :description="error.general"
        :showCloseButton="false"
      />
      <NsInlineNotification
        v-if="fallbackNotice"
        kind="info"
        :title="$t('settings_sw_repositories.fallback_url_used_title')"
        :description="fallbackNotice"
        :showCloseButton="false"
      />

      <!-- New community repository consent -->
      <template v-if="needsAddRepo">
        <NsInlineNotification
          kind="info"
          :title="$t('software_center.discover_consent_third_party_title')"
          :description="
            $t('software_center.discover_consent_third_party_description', {
              appName: variant.name || app.id,
            })
          "
          :showCloseButton="false"
        />

        <div class="key-value-setting">
          <span class="label">{{ $t("software_center.repository") }}</span>
          <span class="value">{{ forge.name }}</span>
        </div>
        <div class="key-value-setting">
          <span class="label">{{ $t("software_center.certification") }}</span>
          <span class="value">
            <CertificationLevelBadge :level="variant.certification_level" />
          </span>
        </div>
        <div class="key-value-setting">
          <span class="label">{{ $t("settings_sw_repositories.url") }}</span>
          <span class="value repo-url">{{ forge.url }}</span>
        </div>

        <cv-form @submit.prevent="submitConsent" class="mg-top-md">
          <cv-text-input
            :label="$t('settings_sw_repositories.name')"
            :helper-text="$t('software_center.discover_repo_name_helper')"
            v-model.trim="repoName"
            :invalid-message="error.name ? $t(error.name) : ''"
            :disabled="loading"
            ref="repoName"
          />
        </cv-form>
      </template>

      <!-- Existing disabled repository (e.g. NethForge) -->
      <NsInlineNotification
        v-else-if="needsEnableRepo"
        kind="info"
        :title="
          $t('software_center.discover_consent_enable_title', {
            name: forge.local_name,
          })
        "
        :description="
          $t('software_center.discover_consent_enable_description', {
            name: forge.local_name,
            url: forge.url,
          })
        "
        :showCloseButton="false"
      />

      <!-- Rootfull warning -->
      <NsInlineNotification
        v-if="variant.rootfull && variant.certification_level < 3"
        kind="warning"
        :title="$t('software_center.rootfull_app_warning_title')"
        :description="
          $t('software_center.rootfull_app_warning_description', {
            appName: variant.name || app.id,
          })
        "
        :showCloseButton="false"
      />

      <!-- Strict opt-in guard for testing-only apps -->
      <template v-if="needsTestingOptIn">
        <NsInlineNotification
          kind="warning"
          :title="$t('software_center.discover_testing_optin_title')"
          :description="
            $t('software_center.discover_testing_optin_description', {
              appName: variant.name || app.id,
              version: variant.testing,
              repoName: effectiveRepoName,
            })
          "
          :showCloseButton="false"
        />
        <NsCheckbox
          v-model="testingAccepted"
          value="testingAccepted"
          :disabled="loading"
          :label="$t('software_center.discover_testing_optin_checkbox')"
        />
      </template>
    </template>
    <template slot="secondary-button">{{ $t("common.cancel") }}</template>
    <template slot="primary-button">{{ primaryLabel }}</template>
  </NsModal>
</template>

<script>
import to from "await-to-js";
import { TaskService, UtilService } from "@nethserver/ns8-ui-lib";
import TaskEventsMixin from "@/mixins/taskEvents";
import CertificationLevelBadge from "./CertificationLevelBadge.vue";

export default {
  name: "DiscoverInstallModal",
  components: {
    CertificationLevelBadge,
  },
  mixins: [TaskService, UtilService, TaskEventsMixin],
  props: {
    isShown: Boolean,
    app: {
      type: Object,
      default: null,
    },
    variant: {
      type: Object,
      default: null,
    },
    forge: {
      type: Object,
      default: null,
    },
  },
  data() {
    return {
      repoName: "",
      testingAccepted: false,
      loading: false,
      fallbackNotice: "",
      error: {
        name: "",
        general: "",
        title: "",
      },
    };
  },
  computed: {
    needsAddRepo() {
      return Boolean(this.forge && !this.forge.configured);
    },
    needsEnableRepo() {
      return Boolean(
        this.forge && this.forge.configured && !this.forge.enabled
      );
    },
    needsTestingOptIn() {
      return Boolean(
        this.variant &&
          this.variant.testing_only &&
          !(this.forge && this.forge.configured && this.forge.testing)
      );
    },
    effectiveRepoName() {
      if (this.needsAddRepo) {
        return this.repoName;
      }
      return (this.forge && this.forge.local_name) || "";
    },
    modalTitle() {
      if (!this.variant || !this.app) {
        return "";
      }
      return this.$t("software_center.app_installation", {
        app: this.variant.name || this.app.id,
      });
    },
    primaryLabel() {
      if (this.needsAddRepo) {
        return this.$t("software_center.discover_add_repo_and_continue");
      }
      return this.$t("software_center.discover_enable_and_continue");
    },
    canSubmit() {
      if (this.needsAddRepo && !this.repoName) {
        return false;
      }
      if (this.needsTestingOptIn && !this.testingAccepted) {
        return false;
      }
      return true;
    },
  },
  watch: {
    isShown(val) {
      if (val && this.forge) {
        this.repoName = this.forge.suggested_repo_name || "";
        this.testingAccepted = false;
        this.loading = false;
        this.fallbackNotice = "";
        this.error = { name: "", general: "", title: "" };
      }
    },
  },
  methods: {
    translateRepoError(errorCode) {
      const key = "settings_sw_repositories." + errorCode;
      return this.$te(key) ? this.$t(key) : this.$t("error.generic_error");
    },
    onHideRequest() {
      if (this.loading) {
        return;
      }
      this.$emit("close");
    },
    submitConsent() {
      if (!this.canSubmit || this.loading || !this.forge) {
        return;
      }
      this.error = { name: "", general: "", title: "" };
      this.fallbackNotice = "";
      this.loading = true;

      if (this.needsAddRepo) {
        this.runAddRepository(false);
      } else {
        this.runAlterRepository();
      }
    },
    async runAddRepository(useAltUrl) {
      const taskAction = "add-repository";
      const eventId = this.getUuid();
      const targetUrl = useAltUrl ? this.forge.alt_url : this.forge.url;
      this.error.title = this.$t("action." + taskAction);

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: () => {
          this.loading = false;
          if (useAltUrl) {
            this.fallbackNotice = "";
          }
          this.error.general = this.$t("error.generic_error");
        },
        validationFailed: (validationErrors) => {
          const isUnreachable =
            Array.isArray(validationErrors) &&
            validationErrors.some(
              (e) =>
                e.error === "repository_not_accessible" ||
                e.error === "repodata_not_found"
            );
          if (!useAltUrl && isUnreachable && this.forge.alt_url) {
            this.fallbackNotice = this.$t(
              "settings_sw_repositories.fallback_url_used_description",
              { name: this.repoName, url: this.forge.alt_url }
            );
            this.runAddRepository(true);
            return;
          }
          if (useAltUrl) {
            this.fallbackNotice = "";
          }
          this.loading = false;
          for (const err of validationErrors || []) {
            if (err.parameter === "name") {
              const key = "settings_sw_repositories." + err.error;
              this.error.name = this.$te(key) ? key : "error.generic_error";
            } else {
              this.error.general = this.translateRepoError(err.error);
            }
          }
        },
        completed: () => {
          this.runCleanCacheAndFinish();
        },
      });

      const addData = {
        name: this.repoName,
        url: targetUrl,
        status: true,
        testing: this.needsTestingOptIn ? this.testingAccepted : false,
      };
      if (typeof this.forge.suggested_priority === "number") {
        addData.priority = this.forge.suggested_priority;
      }

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: addData,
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
    async runAlterRepository() {
      const taskAction = "alter-repository";
      const eventId = this.getUuid();
      this.error.title = this.$t("action." + taskAction);

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: () => {
          this.loading = false;
          this.error.general = this.$t("error.generic_error");
        },
        validationFailed: (validationErrors) => {
          this.loading = false;
          const first = validationErrors && validationErrors[0];
          this.error.general = first
            ? this.translateRepoError(first.error)
            : this.$t("error.generic_error");
        },
        completed: () => {
          this.runCleanCacheAndFinish();
        },
      });

      const enableTesting = this.needsTestingOptIn
        ? this.testingAccepted
        : Boolean(this.forge.testing);

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {
            name: this.forge.local_name,
            status: true,
            testing: enableTesting,
            ...(typeof this.forge.priority === "number"
              ? { priority: this.forge.priority }
              : {}),
          },
          extra: {
            title: this.$t("settings_sw_repositories.enable_repository", {
              name: this.forge.local_name,
            }),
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
    async runCleanCacheAndFinish() {
      const taskAction = "clean-repositories-cache";
      const eventId = this.getUuid();

      const finish = () => {
        this.loading = false;
        this.$emit("readyToInstall", {
          app: this.app,
          variant: this.variant,
          repository: this.effectiveRepoName,
        });
      };

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        completed: finish,
        aborted: finish,
      });

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      if (res[0]) {
        cleanup();
        finish();
      }
    },
  },
};
</script>

<style scoped lang="scss">
@import "../../styles/carbon-utils";

.repo-url {
  word-break: break-all;
}
</style>
