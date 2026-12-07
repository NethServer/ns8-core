<!--
  Copyright (C) 2023 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <div>
    <div class="bx--grid bx--grid--full-width">
      <div class="bx--row">
        <div class="bx--col-lg-16">
          <cv-breadcrumb
            aria-label="breadcrumb"
            :no-trailing-slash="true"
            class="breadcrumb"
          >
            <cv-breadcrumb-item>
              <cv-link to="/settings">{{ $t("settings.title") }}</cv-link>
            </cv-breadcrumb-item>
            <cv-breadcrumb-item>
              <span>{{ $t("settings_sw_repositories.title") }}</span>
            </cv-breadcrumb-item>
          </cv-breadcrumb>
        </div>
      </div>
      <div class="bx--row">
        <div class="bx--col-lg-16 subpage-title">
          <h3>{{ $t("settings_sw_repositories.title") }}</h3>
        </div>
      </div>
      <div class="bx--row landscape-warning">
        <div class="bx--col-lg-16">
          <NsInlineNotification
            kind="warning"
            :title="$t('common.use_landscape_mode')"
            :description="$t('common.use_landscape_mode_description')"
          />
        </div>
      </div>
      <div class="bx--row">
        <div class="bx--col-lg-16">
          <!-- repository being deleted -->
          <NsInlineNotification
            v-if="repoToDelete"
            kind="warning"
            :title="
              $t('settings_sw_repositories.repository_is_going_to_be_deleted', {
                object: repoToDelete.name,
              })
            "
            :actionLabel="$t('common.cancel')"
            @action="cancelDeleteRepository()"
            :showCloseButton="false"
            :timer="DELETE_DELAY"
          />
        </div>
      </div>
      <div class="bx--row">
        <div class="bx--col-lg-16">
          <cv-tile :light="true" class="mg-bottom-md">
            <h4 class="mg-bottom-sm">
              {{ $t("settings_sw_repositories.app_catalog_title") }}
            </h4>
            <p class="mg-bottom-md">
              {{ $t("settings_sw_repositories.app_catalog_description") }}
            </p>
            <NsInlineNotification
              v-if="error.listCatalog"
              kind="error"
              :title="$t('action.list-catalog')"
              :description="error.listCatalog"
              :showCloseButton="false"
            />
            <NsInlineNotification
              v-if="catalog.enabled && catalog.fetchError"
              kind="error"
              :title="$t('software_center.discover_catalog_unreachable_title')"
              :description="
                $t('software_center.discover_catalog_unreachable_description', {
                  url: catalog.url,
                })
              "
              :showCloseButton="false"
            />
            <NsInlineNotification
              v-if="
                catalogLoaded &&
                catalog.subscriptionIsActive &&
                !catalog.enabled
              "
              kind="info"
              :title="
                $t('settings_sw_repositories.app_catalog_subscription_title')
              "
              :description="
                $t(
                  'settings_sw_repositories.app_catalog_subscription_description'
                )
              "
              :showCloseButton="false"
            />
            <NsInlineNotification
              v-if="error.setAppCatalog"
              kind="error"
              :title="$t('action.set-app-catalog')"
              :description="error.setAppCatalog"
              :showCloseButton="false"
            />
            <cv-form @submit.prevent="saveAppCatalog">
              <cv-toggle
                :label="$t('settings_sw_repositories.app_catalog_status')"
                value="catalogEnabled"
                :form-item="true"
                v-model="catalog.enabled"
                :disabled="
                  !catalogLoaded || loading.listCatalog || loading.setAppCatalog
                "
              >
                <template slot="text-left">{{
                  $t("common.disabled")
                }}</template>
                <template slot="text-right">{{
                  $t("common.enabled")
                }}</template>
              </cv-toggle>
              <cv-text-input
                :label="$t('settings_sw_repositories.app_catalog_url')"
                :helper-text="
                  $t('settings_sw_repositories.app_catalog_url_helper', {
                    url: catalog.defaultUrl,
                  })
                "
                v-model.trim="catalog.url"
                :invalid-message="error.catalogUrl ? $t(error.catalogUrl) : ''"
                :disabled="
                  !catalogLoaded || loading.listCatalog || loading.setAppCatalog
                "
                ref="catalogUrl"
              />
              <div class="catalog-actions mg-top-md">
                <NsButton
                  kind="primary"
                  size="field"
                  :icon="Save20"
                  :loading="loading.setAppCatalog"
                  :disabled="
                    !catalogLoaded ||
                    loading.listCatalog ||
                    loading.setAppCatalog
                  "
                  >{{ $t("common.save") }}</NsButton
                >
                <NsButton
                  kind="ghost"
                  size="field"
                  type="button"
                  :disabled="
                    !catalogLoaded ||
                    loading.listCatalog ||
                    loading.setAppCatalog ||
                    catalog.url === catalog.defaultUrl
                  "
                  @click="resetCatalogUrl"
                  >{{
                    $t("settings_sw_repositories.reset_default_url")
                  }}</NsButton
                >
              </div>
            </cv-form>
          </cv-tile>
        </div>
      </div>
      <div class="bx--row">
        <div class="bx--col-lg-16">
          <cv-tile :light="true">
            <div class="toolbar">
              <NsButton
                v-if="repositories.length"
                kind="secondary"
                :icon="Add20"
                @click="showCreateRepoModal()"
                :disabled="loading.repositories"
                class="mg-right-sm"
                >{{
                  $t("settings_sw_repositories.create_repository")
                }}</NsButton
              >
              <NsButton
                v-if="catalogLoaded && catalog.enabled && !catalog.fetchError"
                kind="tertiary"
                :icon="Catalog20"
                @click="isShownBrowseForgesModal = true"
                :disabled="loading.listCatalog"
                >{{
                  $t("settings_sw_repositories.browse_community_repositories")
                }}</NsButton
              >
            </div>
            <NsDataTable
              :allRows="repositories"
              :columns="i18nTableColumns"
              :rawColumns="tableColumns"
              :sortable="true"
              :isSearchable="false"
              :isLoading="loading.repositories"
              :skeletonRows="5"
              :overflow-menu="true"
              :isErrorShown="!!error.listRepositories"
              :errorTitle="$t('action.list-repositories')"
              :errorDescription="error.listRepositories"
              :itemsPerPageLabel="$t('pagination.items_per_page')"
              :rangeOfTotalItemsLabel="$t('pagination.range_of_total_items')"
              :ofTotalPagesLabel="$t('pagination.of_total_pages')"
              :backwardText="$t('pagination.previous_page')"
              :forwardText="$t('pagination.next_page')"
              :pageNumberLabel="$t('pagination.page_number')"
              @updatePage="tablePage = $event"
              ref="table"
            >
              <template slot="empty-state">
                <NsEmptyState
                  :title="$t('settings_sw_repositories.no_sw_repositories')"
                >
                  <template #description>
                    <div>
                      {{
                        $t(
                          "settings_sw_repositories.no_sw_repositories_description"
                        )
                      }}
                    </div>
                    <NsButton
                      kind="primary"
                      :icon="Add20"
                      @click="showCreateRepoModal()"
                      class="empty-state-button"
                      >{{
                        $t("settings_sw_repositories.create_repository")
                      }}</NsButton
                    ></template
                  >
                </NsEmptyState>
              </template>
              <template slot="data">
                <cv-data-table-row
                  v-for="(row, rowIndex) in tablePage"
                  :key="`${rowIndex}`"
                  :value="`${rowIndex}`"
                >
                  <cv-data-table-cell>{{ row.name }}</cv-data-table-cell>
                  <cv-data-table-cell class="break-word">{{
                    row.url
                  }}</cv-data-table-cell>
                  <cv-data-table-cell>
                    <cv-tag
                      kind="gray"
                      :label="
                        String(
                          typeof row.priority === 'number' ? row.priority : 50
                        )
                      "
                      class="no-margin"
                    ></cv-tag>
                  </cv-data-table-cell>
                  <cv-data-table-cell>
                    <cv-tag
                      v-if="row.status"
                      kind="green"
                      :label="$t('common.enabled')"
                      class="no-margin"
                    ></cv-tag>
                    <cv-tag
                      v-else
                      kind="high-contrast"
                      :label="$t('common.disabled')"
                      class="no-margin"
                    ></cv-tag>
                  </cv-data-table-cell>
                  <cv-data-table-cell class="table-overflow-menu-cell">
                    <cv-overflow-menu flip-menu class="table-overflow-menu">
                      <cv-overflow-menu-item
                        @click="showEditRepoModal(row)"
                        :disabled="loading.editRepository"
                      >
                        <NsMenuItem
                          :icon="Edit20"
                          :label="
                            $t('settings_sw_repositories.edit_repository')
                          "
                        />
                      </cv-overflow-menu-item>
                      <cv-overflow-menu-item
                        @click="toggleRepoStatus(row)"
                        :disabled="loading.editRepository"
                      >
                        <NsMenuItem
                          :icon="Power20"
                          :label="
                            row.status
                              ? $t('common.disable')
                              : $t('common.enable')
                          "
                        />
                      </cv-overflow-menu-item>
                      <NsMenuDivider />
                      <cv-overflow-menu-item
                        danger
                        @click="willDeleteRepository(row)"
                      >
                        <NsMenuItem
                          :icon="TrashCan20"
                          :label="$t('common.delete')"
                        />
                      </cv-overflow-menu-item>
                    </cv-overflow-menu>
                  </cv-data-table-cell>
                </cv-data-table-row>
              </template>
            </NsDataTable>
          </cv-tile>
        </div>
      </div>
    </div>
    <!-- new repository modal -->
    <NsModal
      size="default"
      :visible="q.isShownCreateRepoModal"
      @modal-hidden="q.isShownCreateRepoModal = false"
      @primary-click="createRepository"
      :primary-button-disabled="loading.createRepository"
    >
      <template slot="title">{{
        $t("settings_sw_repositories.create_repository")
      }}</template>
      <template slot="content">
        <NsInlineNotification
          kind="warning"
          :title="
            $t('settings_sw_repositories.create_repository_warning_title')
          "
          :showCloseButton="false"
        >
          <template slot="description">
            <p class="mg-top-sm mg-bottom-sm">
              {{
                $t(
                  "settings_sw_repositories.create_repository_warning_description_1"
                )
              }}
            </p>
            <ul class="unordered-list">
              <li>
                {{
                  $t("settings_sw_repositories.create_repository_warning_li_1")
                }}
              </li>
              <li>
                {{
                  $t("settings_sw_repositories.create_repository_warning_li_2")
                }}
              </li>
              <li>
                {{
                  $t("settings_sw_repositories.create_repository_warning_li_3")
                }}
              </li>
              <li>
                {{
                  $t("settings_sw_repositories.create_repository_warning_li_4")
                }}
              </li>
              <li>
                {{
                  $t("settings_sw_repositories.create_repository_warning_li_5")
                }}
              </li>
              <p class="mg-top-sm">
                {{
                  $t(
                    "settings_sw_repositories.create_repository_warning_description_2"
                  )
                }}
              </p>
            </ul>
          </template>
        </NsInlineNotification>
        <cv-form @submit.prevent="createRepository">
          <cv-text-input
            :label="$t('settings_sw_repositories.name')"
            v-model.trim="q.newRepoName"
            :invalid-message="$t(error.name)"
            ref="name"
          >
          </cv-text-input>
          <cv-text-input
            :label="$t('settings_sw_repositories.url')"
            v-model.trim="q.newRepoUrl"
            :invalid-message="$t(error.url)"
            ref="url"
          >
          </cv-text-input>
          <cv-text-input
            type="text"
            inputmode="numeric"
            :label="$t('settings_sw_repositories.priority')"
            :placeholder="
              $t('settings_sw_repositories.priority_placeholder_auto')
            "
            :helper-text="$t('settings_sw_repositories.priority_helper')"
            v-model.trim="newRepoPriority"
            :invalid-message="error.priority ? $t(error.priority) : ''"
            ref="priority"
          >
          </cv-text-input>
          <cv-toggle
            :label="$t('settings_sw_repositories.status')"
            value="statusValue"
            :form-item="true"
            v-model="q.isNewRepoEnabled"
          >
            <template slot="text-left">{{ $t("common.disabled") }}</template>
            <template slot="text-right">{{ $t("common.enabled") }}</template>
          </cv-toggle>
        </cv-form>
        <NsInlineNotification
          v-if="error.addRepository"
          kind="error"
          :title="$t('action.add-repository')"
          :description="error.addRepository"
          :showCloseButton="false"
        />
      </template>
      <template slot="secondary-button">{{ $t("common.close") }}</template>
      <template slot="primary-button">{{
        $t("settings_sw_repositories.create_repository")
      }}</template>
    </NsModal>
    <!-- edit repository modal (priority / testing / status) -->
    <NsModal
      size="default"
      :visible="isShownEditRepoModal"
      :isLoading="loading.editRepository"
      :primary-button-disabled="loading.editRepository"
      autoHideOff
      @modal-hide-request="onEditRepoModalHideRequest"
      @secondary-click="onEditRepoModalHideRequest"
      @primary-click="saveEditedRepository"
    >
      <template slot="title">{{
        $t("settings_sw_repositories.edit_repository_title", {
          name: editRepo.name,
        })
      }}</template>
      <template slot="content">
        <cv-form @submit.prevent="saveEditedRepository">
          <cv-text-input
            type="text"
            inputmode="numeric"
            :label="$t('settings_sw_repositories.priority')"
            :helper-text="$t('settings_sw_repositories.priority_helper')"
            v-model.trim="editRepo.priority"
            :invalid-message="error.editPriority ? $t(error.editPriority) : ''"
            :disabled="loading.editRepository"
            ref="editPriority"
          />
          <cv-toggle
            :label="$t('settings_sw_repositories.status')"
            value="editRepoStatus"
            :form-item="true"
            v-model="editRepo.status"
            :disabled="loading.editRepository"
          >
            <template slot="text-left">{{ $t("common.disabled") }}</template>
            <template slot="text-right">{{ $t("common.enabled") }}</template>
          </cv-toggle>
          <cv-toggle
            :label="$t('settings_sw_repositories.testing')"
            value="editRepoTesting"
            :form-item="true"
            v-model="editRepo.testing"
            :disabled="loading.editRepository"
          >
            <template slot="text-left">{{ $t("common.disabled") }}</template>
            <template slot="text-right">{{ $t("common.enabled") }}</template>
          </cv-toggle>
        </cv-form>
        <NsInlineNotification
          v-if="error.alterRepository"
          kind="error"
          :title="$t('action.alter-repository')"
          :description="error.alterRepository"
          :showCloseButton="false"
        />
      </template>
      <template slot="secondary-button">{{ $t("common.cancel") }}</template>
      <template slot="primary-button">{{ $t("common.save") }}</template>
    </NsModal>
    <BrowseCommunityRepositoriesModal
      :isShown="isShownBrowseForgesModal"
      :forges="catalog.forges"
      :loading="loading.listCatalog"
      @close="isShownBrowseForgesModal = false"
      @repositoryChanged="onCommunityRepositoryChanged"
    />
  </div>
</template>

<script>
import to from "await-to-js";
import BrowseCommunityRepositoriesModal from "@/components/settings/BrowseCommunityRepositoriesModal.vue";
import TaskEventsMixin from "@/mixins/taskEvents";
import {
  QueryParamService,
  UtilService,
  TaskService,
  IconService,
  PageTitleService,
} from "@nethserver/ns8-ui-lib";

export default {
  name: "SettingsSoftwareRepositories",
  components: {
    BrowseCommunityRepositoriesModal,
  },
  mixins: [
    TaskService,
    UtilService,
    IconService,
    QueryParamService,
    PageTitleService,
    TaskEventsMixin,
  ],
  pageTitle() {
    return this.$t("settings_sw_repositories.title");
  },
  data() {
    return {
      q: {
        isShownCreateRepoModal: false,
        newRepoName: "",
        newRepoUrl: "",
        isNewRepoEnabled: true,
      },
      repositories: [],
      tablePage: [],
      tableColumns: ["name", "url", "priority", "status"],
      newRepoPriority: "",
      isShownEditRepoModal: false,
      editRepo: {
        name: "",
        priority: "50",
        status: true,
        testing: false,
      },
      repoToDelete: null,
      isShownBrowseForgesModal: false,
      catalogLoaded: false,
      catalog: {
        enabled: false,
        url: "",
        defaultUrl: "https://nethserver.github.io/ns8-apps/catalog.json",
        subscriptionIsActive: false,
        fetchError: "",
        forges: [],
      },
      loading: {
        repositories: true,
        createRepository: false,
        editRepository: false,
        listCatalog: true,
        setAppCatalog: false,
      },
      error: {
        name: "",
        url: "",
        priority: "",
        editPriority: "",
        catalogUrl: "",
        listCatalog: "",
        listRepositories: "",
        addRepository: "",
        alterRepository: "",
        setAppCatalog: "",
      },
    };
  },
  computed: {
    i18nTableColumns() {
      return this.tableColumns.map((column) => {
        return this.$t("settings_sw_repositories." + column);
      });
    },
  },
  watch: {
    "q.isShownCreateRepoModal": function () {
      if (this.q.isShownCreateRepoModal) {
        setTimeout(() => {
          this.focusElement("name");
        }, 300);
      }
    },
  },
  beforeRouteEnter(to, from, next) {
    next((vm) => {
      vm.watchQueryData(vm);
      vm.queryParamsToDataForCore(vm, to.query);
    });
  },
  beforeRouteUpdate(to, from, next) {
    this.queryParamsToDataForCore(this, to.query);
    next();
  },
  created() {
    this.listRepositories();
    this.listCatalog();
  },
  methods: {
    async listCatalog() {
      this.loading.listCatalog = true;
      this.error.listCatalog = "";
      const taskAction = "list-catalog";
      const eventId = this.getUuid();

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        completed: (taskContext, taskResult) => {
          const out = taskResult.output || {};
          this.catalog.enabled = Boolean(out.enabled);
          this.catalog.url = out.url || this.catalog.defaultUrl;
          this.catalog.defaultUrl = out.default_url || this.catalog.defaultUrl;
          this.catalog.subscriptionIsActive = Boolean(
            out.subscription_is_active
          );
          this.catalog.fetchError = out.fetch_error || "";
          this.catalog.forges = out.forges || [];
          this.catalogLoaded = true;
          this.loading.listCatalog = false;
        },
        aborted: () => {
          this.error.listCatalog = this.$t("error.generic_error");
          this.loading.listCatalog = false;
        },
      });

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {},
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      if (res[0]) {
        cleanup();
        console.error(`error creating task ${taskAction}`, res[0]);
        this.error.listCatalog = this.getErrorMessage(res[0]);
        this.loading.listCatalog = false;
      }
    },
    resetCatalogUrl() {
      this.catalog.url = this.catalog.defaultUrl;
      this.error.catalogUrl = "";
    },
    async saveAppCatalog() {
      this.error.setAppCatalog = "";
      this.error.catalogUrl = "";

      if (this.catalog.url && !/^https:\/\//i.test(this.catalog.url)) {
        this.error.catalogUrl = "settings_sw_repositories.invalid_catalog_url";
        this.focusElement("catalogUrl");
        return;
      }

      this.loading.setAppCatalog = true;
      const taskAction = "set-app-catalog";
      const eventId = this.getUuid();

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: () => {
          this.loading.setAppCatalog = false;
          this.error.setAppCatalog = this.$t("error.generic_error");
        },
        validationFailed: (validationErrors) => {
          this.loading.setAppCatalog = false;
          let handledUrl = false;
          for (const err of validationErrors || []) {
            if (err.parameter === "url") {
              this.error.catalogUrl = "settings_sw_repositories." + err.error;
              this.focusElement("catalogUrl");
              handledUrl = true;
            }
          }
          if (!handledUrl) {
            this.error.setAppCatalog = this.$t("error.generic_error");
          }
        },
        completed: () => {
          this.loading.setAppCatalog = false;
          this.listCatalog();
        },
      });

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {
            enabled: this.catalog.enabled,
            url: this.catalog.url,
          },
          extra: {
            title: this.$t("action." + taskAction),
            description: this.$t("common.processing"),
            eventId,
          },
        })
      );
      if (res[0]) {
        cleanup();
        this.loading.setAppCatalog = false;
        this.error.setAppCatalog = this.getErrorMessage(res[0]);
      }
    },
    clearCreateRepoErrors() {
      this.error.name = "";
      this.error.url = "";
      this.error.priority = "";
      this.error.addRepository = "";
    },
    parsePriority(raw) {
      if (raw === "" || raw === null || typeof raw === "undefined") {
        return null;
      }
      if (!/^\d+$/.test(String(raw).trim())) {
        return NaN;
      }
      const num = parseInt(String(raw).trim(), 10);
      if (num < 0 || num > 1000) {
        return NaN;
      }
      return num;
    },
    onEditRepoModalHideRequest() {
      if (this.loading.editRepository) {
        return;
      }
      this.isShownEditRepoModal = false;
    },
    showEditRepoModal(repo) {
      this.error.editPriority = "";
      this.error.alterRepository = "";
      this.editRepo = {
        name: repo.name,
        priority: String(
          typeof repo.priority === "number" ? repo.priority : 50
        ),
        status: Boolean(repo.status),
        testing: Boolean(repo.testing),
      };
      this.isShownEditRepoModal = true;
    },
    async saveEditedRepository() {
      this.error.editPriority = "";
      this.error.alterRepository = "";
      const parsedPrio = this.parsePriority(this.editRepo.priority);
      if (parsedPrio === null || Number.isNaN(parsedPrio)) {
        this.error.editPriority = "settings_sw_repositories.invalid_priority";
        this.focusElement("editPriority");
        return;
      }

      this.loading.editRepository = true;
      const taskAction = "alter-repository";
      const eventId = this.getUuid();

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: () => {
          this.loading.editRepository = false;
          this.error.alterRepository = this.$t("error.generic_error");
        },
        validationFailed: (validationErrors) => {
          this.loading.editRepository = false;
          const first = validationErrors && validationErrors[0];
          if (first && first.parameter === "priority") {
            this.error.editPriority =
              "settings_sw_repositories.invalid_priority";
            this.focusElement("editPriority");
          } else {
            this.error.alterRepository = this.$t("error.generic_error");
          }
        },
        completed: () => {
          this.loading.editRepository = false;
          this.isShownEditRepoModal = false;
          this.listRepositories();
          this.listCatalog();
        },
      });

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {
            name: this.editRepo.name,
            status: Boolean(this.editRepo.status),
            testing: Boolean(this.editRepo.testing),
            priority: parsedPrio,
          },
          extra: {
            title: this.$t("settings_sw_repositories.edit_repository_title", {
              name: this.editRepo.name,
            }),
            description: this.$t("common.processing"),
            eventId,
          },
        })
      );
      if (res[0]) {
        cleanup();
        this.loading.editRepository = false;
        this.error.alterRepository = this.getErrorMessage(res[0]);
      }
    },
    onCommunityRepositoryChanged() {
      this.listRepositories();
      this.listCatalog();
    },
    addRepositoryValidationFailed(validationErrors) {
      // enable "Create repository" button
      this.loading.createRepository = false;

      // enable "Edit repository" button
      this.loading.editRepository = false;

      let focusAlreadySet = false;

      for (const validationError of validationErrors) {
        const param = validationError.parameter;
        // set i18n error message
        if (param === "priority") {
          this.error.priority = "settings_sw_repositories.invalid_priority";
        } else {
          const key = "settings_sw_repositories." + validationError.error;
          this.error[param] = this.$te(key) ? key : "error.generic_error";
        }

        if (!focusAlreadySet) {
          this.focusElement(param);
          focusAlreadySet = true;
        }
      }
    },
    showCreateRepoModal() {
      this.clearCreateRepoErrors();
      this.newRepoPriority = "";
      this.q.isShownCreateRepoModal = true;
    },
    async listRepositories() {
      this.loading.repositories = true;
      this.error.listRepositories = "";
      const taskAction = "list-repositories";

      // register to task completion
      this.$root.$once(
        taskAction + "-completed",
        this.listRepositoriesCompleted
      );

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.listRepositories = this.getErrorMessage(err);
        this.loading.repositories = false;
        return;
      }
    },
    listRepositoriesCompleted(taskContext, taskResult) {
      const repositories = taskResult.output || [];
      this.repositories = repositories.sort((a, b) => {
        const pa = typeof a.priority === "number" ? a.priority : 50;
        const pb = typeof b.priority === "number" ? b.priority : 50;
        if (pb !== pa) {
          return pb - pa;
        }
        const na = String(a.name || "");
        const nb = String(b.name || "");
        if (nb > na) {
          return 1;
        }
        if (nb < na) {
          return -1;
        }
        return 0;
      });
      this.loading.repositories = false;
    },
    validateNewRepository() {
      this.clearCreateRepoErrors();
      let isValidationOk = true;

      if (!this.q.newRepoName) {
        this.error.name = "common.required";
        isValidationOk = false;
      }

      if (!this.q.newRepoUrl) {
        this.error.url = "common.required";
        isValidationOk = false;
      }

      const parsedPrio = this.parsePriority(this.newRepoPriority);
      if (parsedPrio !== null && Number.isNaN(parsedPrio)) {
        this.error.priority = "settings_sw_repositories.invalid_priority";
        isValidationOk = false;
      }

      return isValidationOk;
    },
    async createRepository() {
      this.loading.createRepository = true;
      this.error.addRepository = "";

      if (!this.validateNewRepository()) {
        this.loading.createRepository = false;
        return;
      }

      const taskAction = "add-repository";
      const eventId = this.getUuid();

      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.addRepositoryAborted
      );

      // register to task validation
      this.$root.$once(
        `${taskAction}-validation-ok-${eventId}`,
        this.addRepositoryValidationOk
      );
      this.$root.$once(
        `${taskAction}-validation-failed-${eventId}`,
        this.addRepositoryValidationFailed
      );

      // register to task completion
      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.addRepositoryCompleted
      );

      const parsedPriority = this.parsePriority(this.newRepoPriority);
      const payload = {
        name: this.q.newRepoName,
        url: this.q.newRepoUrl,
        status: this.q.isNewRepoEnabled,
      };
      if (parsedPriority !== null && !Number.isNaN(parsedPriority)) {
        payload.priority = parsedPriority;
      }

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: payload,
          extra: {
            title: this.$t("action." + taskAction),
            isNotificationHidden: true,
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.addRepository = this.getErrorMessage(err);
        this.loading.createRepository = false;
        return;
      }
    },
    addRepositoryAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.addRepository = this.$t("error.generic_error");
      this.loading.createRepository = false;

      // hide modal so that user can see error notification
      this.q.isShownCreateRepoModal = false;
    },
    addRepositoryValidationOk() {
      // hide modal after validation
      this.q.isShownCreateRepoModal = false;

      // enable "Create repository" button
      this.loading.createRepository = false;
    },
    alterRepositoryValidationOk() {
      // enable "Edit repository" button
      this.loading.editRepository = false;
    },
    async toggleRepoStatus(repo) {
      this.loading.editRepository = true;
      this.error.alterRepository = "";
      const taskAction = "alter-repository";
      const eventId = this.getUuid();

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: () => {
          this.loading.editRepository = false;
          this.error.alterRepository = this.$t("error.generic_error");
        },
        validationFailed: () => {
          this.loading.editRepository = false;
          this.error.alterRepository = this.$t("error.generic_error");
        },
        completed: () => {
          this.loading.editRepository = false;
          this.listRepositories();
          this.listCatalog();
        },
      });

      const notificationTitle = repo.status
        ? this.$t("settings_sw_repositories.disable_repository", {
            name: repo.name,
          })
        : this.$t("settings_sw_repositories.enable_repository", {
            name: repo.name,
          });

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {
            name: repo.name,
            status: !repo.status,
            testing: Boolean(repo.testing),
            ...(typeof repo.priority === "number"
              ? { priority: repo.priority }
              : {}),
          },
          extra: {
            title: notificationTitle,
            description: this.$t("common.processing"),
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        cleanup();
        console.error(`error creating task ${taskAction}`, err);
        this.error.alterRepository = this.getErrorMessage(err);
        this.loading.editRepository = false;
        return;
      }
    },
    addRepositoryCompleted() {
      this.q.newRepoName = "";
      this.q.newRepoUrl = "";
      this.newRepoPriority = "";
      this.q.isNewRepoEnabled = true;
      this.listRepositories();
      this.listCatalog();
    },
    alterRepositoryAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.alterRepository = this.$t("error.generic_error");
      this.loading.editRepository = false;
    },
    alterRepositoryCompleted() {
      this.listRepositories();
      this.listCatalog();
    },
    willDeleteRepository(repo) {
      const timeout = setTimeout(() => {
        this.deleteRepository(repo);
        this.repoToDelete = null;
      }, this.DELETE_DELAY);

      repo.timeout = timeout;
      this.repoToDelete = repo;

      // remove repo from table
      this.repositories = this.repositories.filter((r) => {
        return r.name != repo.name;
      });
    },
    async deleteRepository(repo) {
      const taskAction = "remove-repository";

      // register to task completion (using $on instead of $once for multiple revertable deletions)
      this.$root.$on(taskAction + "-completed", this.removeRepositoryCompleted);

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {
            name: repo.name,
          },
          extra: {
            title: this.$t("action." + taskAction),
            description: this.$t("common.processing"),
          },
        })
      );
      const err = res[0];

      if (err) {
        this.createErrorNotification(
          err,
          this.$t("task.cannot_create_task", { action: taskAction })
        );
        return;
      }
    },
    removeRepositoryCompleted() {
      this.listRepositories();
      this.listCatalog();
    },
    cancelDeleteRepository() {
      clearTimeout(this.repoToDelete.timeout);
      this.repoToDelete = null;
      this.listRepositories();
    },
  },
};
</script>

<style scoped lang="scss">
@import "../../styles/carbon-utils";

.break-word {
  word-wrap: break-word;
  max-width: 20vw;
}

.catalog-actions {
  display: flex;
  align-items: center;
  gap: $spacing-03;
  flex-wrap: wrap;
}
</style>
