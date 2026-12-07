<!--
  Copyright (C) 2026 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <NsModal
    size="large"
    :visible="isShown"
    @modal-hidden="$emit('close')"
    class="no-pad-modal"
  >
    <template slot="title">{{
      $t("settings_sw_repositories.browse_community_repositories")
    }}</template>
    <template v-if="isShown" slot="content">
      <p class="mg-bottom-md">
        {{
          $t(
            "settings_sw_repositories.browse_community_repositories_description"
          )
        }}
      </p>
      <NsInlineNotification
        v-if="error.action"
        kind="error"
        :title="error.actionTitle"
        :description="error.action"
        :showCloseButton="false"
      />
      <NsInlineNotification
        v-if="fallbackNotice"
        kind="info"
        :title="$t('settings_sw_repositories.fallback_url_used_title')"
        :description="fallbackNotice"
        :showCloseButton="false"
      />
      <NsDataTable
        :allRows="forges"
        :columns="i18nColumns"
        :rawColumns="columns"
        :sortable="true"
        :isSearchable="true"
        :searchPlaceholder="$t('settings_sw_repositories.search_forges')"
        :searchClearLabel="$t('common.clear_search')"
        :noSearchResultsLabel="$t('common.no_search_results')"
        :noSearchResultsDescription="$t('common.no_search_results_description')"
        :isLoading="loading"
        :skeletonRows="6"
        :itemsPerPageLabel="$t('pagination.items_per_page')"
        :rangeOfTotalItemsLabel="$t('pagination.range_of_total_items')"
        :ofTotalPagesLabel="$t('pagination.of_total_pages')"
        :backwardText="$t('pagination.previous_page')"
        :forwardText="$t('pagination.next_page')"
        :pageNumberLabel="$t('pagination.page_number')"
        @updatePage="tablePage = $event"
      >
        <template slot="empty-state">
          <NsEmptyState
            :title="$t('settings_sw_repositories.no_community_repositories')"
          />
        </template>
        <template slot="data">
          <cv-data-table-row
            v-for="forge in tablePage"
            :key="forge.id"
            :value="forge.id"
          >
            <cv-data-table-cell>
              <cv-link
                v-if="isSafeUrl(forge.homepage)"
                :href="forge.homepage"
                target="_blank"
                rel="noopener noreferrer"
              >
                {{ forge.name }}
              </cv-link>
              <span v-else>{{ forge.name }}</span>
            </cv-data-table-cell>
            <cv-data-table-cell>
              <cv-tag
                :kind="getTierTagKind(forge.kind)"
                :label="getTierLabel(forge.kind)"
                class="no-margin"
              />
            </cv-data-table-cell>
            <cv-data-table-cell>{{ forge.app_count || 0 }}</cv-data-table-cell>
            <cv-data-table-cell class="forge-url">{{
              forge.url
            }}</cv-data-table-cell>
            <cv-data-table-cell>
              <cv-tag
                v-if="forge.enabled"
                kind="green"
                :label="
                  $t('settings_sw_repositories.forge_enabled_as', {
                    name: forge.local_name,
                  })
                "
                class="no-margin"
              />
              <NsButton
                v-else-if="forge.configured"
                kind="tertiary"
                size="small"
                :disabled="Boolean(busyForgeId)"
                :loading="busyForgeId === forge.id"
                @click="enableForge(forge)"
              >
                {{ $t("common.enable") }}
              </NsButton>
              <NsButton
                v-else
                kind="secondary"
                size="small"
                :icon="Add20"
                :disabled="Boolean(busyForgeId)"
                :loading="busyForgeId === forge.id"
                @click="addForge(forge, false)"
              >
                {{
                  $t("settings_sw_repositories.add_forge_as", {
                    name: forge.suggested_repo_name,
                  })
                }}
              </NsButton>
            </cv-data-table-cell>
          </cv-data-table-row>
        </template>
      </NsDataTable>
    </template>
    <template slot="secondary-button">{{ $t("common.close") }}</template>
  </NsModal>
</template>

<script>
import to from "await-to-js";
import { IconService, TaskService, UtilService } from "@nethserver/ns8-ui-lib";
import TaskEventsMixin from "@/mixins/taskEvents";
import { isSafeHttpUrl } from "@/utils/safeUrl";

export default {
  name: "BrowseCommunityRepositoriesModal",
  mixins: [IconService, TaskService, UtilService, TaskEventsMixin],
  props: {
    isShown: Boolean,
    forges: {
      type: Array,
      default: () => [],
    },
    loading: Boolean,
  },
  data() {
    return {
      columns: ["name", "kind", "app_count", "url", "actions"],
      tablePage: [],
      busyForgeId: "",
      fallbackNotice: "",
      error: {
        action: "",
        actionTitle: "",
      },
    };
  },
  computed: {
    i18nColumns() {
      return [
        this.$t("settings_sw_repositories.name"),
        this.$t("settings_sw_repositories.tier"),
        this.$t("settings_sw_repositories.apps_count"),
        this.$t("settings_sw_repositories.url"),
        this.$t("settings_sw_repositories.actions"),
      ];
    },
  },
  watch: {
    isShown(val) {
      if (val) {
        this.error.action = "";
        this.error.actionTitle = "";
        this.fallbackNotice = "";
        this.busyForgeId = "";
      }
    },
  },
  methods: {
    isSafeUrl(url) {
      return isSafeHttpUrl(url);
    },
    translateRepoError(errorCode) {
      const key = "settings_sw_repositories." + errorCode;
      return this.$te(key) ? this.$t(key) : this.$t("error.generic_error");
    },
    getTierTagKind(kind) {
      if (kind === "official") {
        return "green";
      }
      if (kind === "nethforge") {
        return "blue";
      }
      return "gray";
    },
    getTierLabel(kind) {
      if (kind === "official") {
        return this.$t("software_center.discover_tier_official");
      }
      if (kind === "nethforge") {
        return this.$t("software_center.discover_tier_nethforge");
      }
      return this.$t("software_center.discover_tier_community");
    },
    async addForge(forge, useAltUrl) {
      this.busyForgeId = forge.id;
      this.error.action = "";
      if (!useAltUrl) {
        this.fallbackNotice = "";
      }
      this.error.actionTitle = this.$t("action.add-repository");
      const targetUrl = useAltUrl ? forge.alt_url : forge.url;
      const taskAction = "add-repository";
      const eventId = this.getUuid();

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: () => {
          this.busyForgeId = "";
          if (useAltUrl) {
            this.fallbackNotice = "";
          }
          this.error.action = this.$t("error.generic_error");
        },
        validationFailed: (validationErrors) => {
          const isUnreachable =
            Array.isArray(validationErrors) &&
            validationErrors.some(
              (e) =>
                e.error === "repository_not_accessible" ||
                e.error === "repodata_not_found"
            );
          if (!useAltUrl && isUnreachable && forge.alt_url) {
            this.fallbackNotice = this.$t(
              "settings_sw_repositories.fallback_url_used_description",
              { name: forge.suggested_repo_name, url: forge.alt_url }
            );
            this.addForge(forge, true);
            return;
          }
          if (useAltUrl) {
            this.fallbackNotice = "";
          }
          this.busyForgeId = "";
          const first = validationErrors && validationErrors[0];
          this.error.action = first
            ? this.translateRepoError(first.error)
            : this.$t("error.generic_error");
        },
        completed: () => {
          this.busyForgeId = "";
          this.$emit("repositoryChanged");
        },
      });

      const addData = {
        name: forge.suggested_repo_name,
        url: targetUrl,
        status: true,
        testing: false,
      };
      if (typeof forge.suggested_priority === "number") {
        addData.priority = forge.suggested_priority;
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
        this.busyForgeId = "";
        this.error.action = this.getErrorMessage(res[0]);
      }
    },
    async enableForge(forge) {
      this.busyForgeId = forge.id;
      this.error.action = "";
      this.fallbackNotice = "";
      this.error.actionTitle = this.$t("action.alter-repository");
      const taskAction = "alter-repository";
      const eventId = this.getUuid();

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: () => {
          this.busyForgeId = "";
          this.error.action = this.$t("error.generic_error");
        },
        validationFailed: (validationErrors) => {
          this.busyForgeId = "";
          const first = validationErrors && validationErrors[0];
          this.error.action = first
            ? this.translateRepoError(first.error)
            : this.$t("error.generic_error");
        },
        completed: () => {
          this.busyForgeId = "";
          this.$emit("repositoryChanged");
        },
      });

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {
            name: forge.local_name,
            status: true,
            testing: Boolean(forge.testing),
            ...(typeof forge.priority === "number"
              ? { priority: forge.priority }
              : {}),
          },
          extra: {
            title: this.$t("settings_sw_repositories.enable_repository", {
              name: forge.local_name,
            }),
            description: this.$t("common.processing"),
            eventId,
          },
        })
      );
      if (res[0]) {
        cleanup();
        this.busyForgeId = "";
        this.error.action = this.getErrorMessage(res[0]);
      }
    },
  },
};
</script>

<style scoped lang="scss">
@import "../../styles/carbon-utils";

.forge-url {
  word-break: break-all;
  max-width: 18rem;
}
</style>
