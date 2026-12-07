<!--
  Copyright (C) 2025 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <div>
    <cv-grid fullWidth>
      <cv-row>
        <cv-column :md="4" :xlg="10" class="page-title">
          <h2>
            {{ $t("applications.title") }}
            <cv-interactive-tooltip
              alignment="start"
              direction="right"
              class="info"
            >
              <template slot="content">
                <i18n path="applications.title_tooltip" tag="p">
                  <template v-slot:software>
                    <cv-link @click="goToSoftwareCenter">
                      {{ $t("software_center.title") }}
                    </cv-link>
                  </template>
                </i18n>
              </template>
            </cv-interactive-tooltip>
          </h2>
        </cv-column>
        <cv-column :md="4" :xlg="6">
          <div class="page-toolbar">
            <NsButton
              kind="tertiary"
              size="field"
              :icon="ArrowRight20"
              @click="showSoftwareCenterCoreApps()"
              class="page-toolbar-item"
              >{{ $t("software_center.go_to_core_applications") }}</NsButton
            >
            <NsIconMenu
              :flipMenu="true"
              tipPosition="top"
              tipAlignment="end"
              class="page-toolbar-item"
            >
              <cv-overflow-menu-item
                v-if="subscriptionIsActive"
                @click="toggleAutomaticUpdates()"
              >
                <NsMenuItem
                  :icon="applyUpdatesIsActive ? PauseOutline20 : PlayOutline20"
                  :label="
                    applyUpdatesIsActive
                      ? $t('software_center.disable_automatic_updates')
                      : $t('software_center.enable_automatic_updates')
                  "
                />
              </cv-overflow-menu-item>
              <cv-overflow-menu-item @click="goToSoftwareCenter()">
                <NsMenuItem
                  :icon="ArrowRight20"
                  :label="$t('applications.go_to_software_center')"
                />
              </cv-overflow-menu-item>
            </NsIconMenu>
          </div>
        </cv-column>
      </cv-row>
      <cv-row v-if="error.listModules">
        <cv-column>
          <NsInlineNotification
            kind="error"
            :title="$t('action.list-modules')"
            :description="error.listModules"
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
      <cv-row v-if="subscriptionIsActive && !applyUpdatesIsActive">
        <cv-column>
          <NsInlineNotification
            kind="warning"
            :title="$t('software_center.automatic_updates_disabled_title')"
            :description="
              $t('software_center.automatic_updates_disabled_description')
            "
            :actionLabel="$t('software_center.enable_automatic_updates')"
            @action="toggleAutomaticUpdates"
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
      <cv-row v-if="error.addFavorite">
        <cv-column>
          <NsInlineNotification
            kind="error"
            :title="$t('action.add-favorite')"
            :description="error.addFavorite"
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
      <cv-row v-if="error.removeFavorite">
        <cv-column>
          <NsInlineNotification
            kind="error"
            :title="$t('action.remove-favorite')"
            :description="error.removeFavorite"
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
    </cv-grid>
    <cv-grid fullWidth>
      <cv-row>
        <cv-column>
          <cv-tile light>
            <div class="data-table-filters">
              <cv-search
                :label="$t('common.search')"
                :placeholder="$t('applications.filter_applications')"
                :clear-aria-label="$t('common.clear_search')"
                v-model="filter.text"
                :disabled="loading.listModules"
                size="large"
                ref="tableSearch"
                class="self-end search-limited-width"
              >
              </cv-search>
              <NsComboBox
                v-model="filter.moduleType"
                :label="$t('common.choose')"
                :title="$t('applications.type')"
                :auto-filter="true"
                :auto-highlight="true"
                :options="moduleTypeOptions"
                :disabled="loading.listModules"
              >
              </NsComboBox>
              <NsComboBox
                v-model="q.selectedNodeId"
                :label="$t('common.choose')"
                :title="$t('common.node')"
                :auto-filter="true"
                :auto-highlight="true"
                :options="nodesTypeOptions"
                :disabled="loading.listModules"
              >
              </NsComboBox>
              <cv-link @click="clearFilters()" class="self-end mb-3 shrink-0"
                >{{ $t("common.clear_filters") }}
              </cv-link>
            </div>

            <NsDataTable
              :allRows="filteredModules"
              :columns="i18nTableColumns"
              :rawColumns="tableColumns"
              :sortable="true"
              :pageSizes="[10, 25, 50, 100]"
              :isSearchable="false"
              :overflow-menu="true"
              :searchPlaceholder="$t('common.search')"
              :searchClearLabel="$t('common.clear_search')"
              :noSearchResultsLabel="$t('common.no_search_results')"
              :noSearchResultsDescription="
                $t('common.no_search_results_description')
              "
              :isLoading="loading.listModules"
              :skeletonRows="5"
              :isErrorShown="!!error.listModules"
              :errorTitle="$t('action.list-modules')"
              :errorDescription="error.listModules"
              :itemsPerPageLabel="$t('pagination.items_per_page')"
              :rangeOfTotalItemsLabel="$t('pagination.range_of_total_items')"
              :ofTotalPagesLabel="$t('pagination.of_total_pages')"
              :backwardText="$t('pagination.previous_page')"
              :forwardText="$t('pagination.next_page')"
              :pageNumberLabel="$t('pagination.page_number')"
              @updatePage="tablePage = $event"
            >
              <template slot="empty-state">
                <template v-if="hasActiveFilters && modules.length">
                  <!-- no search results -->
                  <NsEmptyState
                    :title="$t('common.no_search_results')"
                    key="no-results-empty-state"
                  >
                    <template #description>
                      <div class="flex flex-col items-center text-center gap-2">
                        <p>
                          {{ $t("common.no_search_results_description") }}
                        </p>
                        <NsButton
                          kind="ghost"
                          size="field"
                          @click="clearFilters()"
                          >{{ $t("common.clear_filters") }}
                        </NsButton>
                      </div>
                    </template>
                  </NsEmptyState>
                </template>
                <template v-else>
                  <!-- no applications installed -->
                  <NsEmptyState :title="$t('applications.no_application')">
                    <template #pictogram>
                      <AppsPictogram />
                    </template>
                    <template #description>
                      <div>
                        {{ $t("applications.no_application_description") }}
                      </div>
                      <NsButton
                        kind="primary"
                        class="empty-state-button"
                        :icon="ArrowRight20"
                        @click="goToSoftwareCenter"
                        :disabled="loading.listModules"
                        >{{ $t("applications.go_to_software_center") }}
                      </NsButton>
                    </template>
                  </NsEmptyState>
                </template>
              </template>
              <template slot="data">
                <cv-data-table-row
                  v-for="(row, rowIndex) in tablePage"
                  :key="`${rowIndex}`"
                  :value="`${rowIndex}`"
                >
                  <cv-data-table-cell>
                    <span>
                      <a class="app-name" @click="openInstance(row)">
                        {{
                          row.ui_name
                            ? row.ui_name + " (" + row.id + ")"
                            : row.id
                        }}
                      </a>
                    </span>
                    <cv-interactive-tooltip
                      v-if="row.ui_note"
                      alignment="start"
                      direction="right"
                      class="info margin-left-sm"
                    >
                      <template slot="content">
                        <span class="underline-tooltip">
                          {{ row.ui_note }}
                        </span>
                      </template>
                    </cv-interactive-tooltip>
                  </cv-data-table-cell>
                  <cv-data-table-cell>
                    <a @click="showAppInfo(row.appInfoData)">
                      <img
                        :src="
                          row.logo
                            ? row.logo
                            : require('@/assets/module_default_logo.png')
                        "
                        :alt="row.name + ' logo'"
                        class="module-logo"
                      />
                      <span class="app-name">{{ row.module }}</span>
                    </a>
                  </cv-data-table-cell>
                  <cv-data-table-cell>
                    <span>{{
                      row.node_ui_name
                        ? row.node_ui_name +
                          " (" +
                          $t("common.node") +
                          " " +
                          row.node +
                          ")"
                        : $t("common.node") + " " + row.node
                    }}</span>
                  </cv-data-table-cell>
                  <cv-data-table-cell>
                    <div class="flex items-center">
                      <span>{{ row.version }}</span>
                      <cv-tag
                        v-if="row.update"
                        class="mg-left-sm"
                        kind="green"
                        :label="$t('applications.update_available')"
                      />
                      <cv-tag
                        v-if="isUpdatesDisabledShown(row)"
                        class="mg-left-sm"
                        kind="high-contrast"
                        :label="$t('software_center.updates_disabled')"
                      />
                    </div>
                  </cv-data-table-cell>
                  <cv-data-table-cell class="table-overflow-menu-cell">
                    <cv-overflow-menu flip-menu class="table-overflow-menu">
                      <cv-overflow-menu-item
                        primary-focus
                        @click="openInstance(row)"
                      >
                        <NsMenuItem
                          :icon="Application20"
                          :label="$t('applications.open')"
                        />
                      </cv-overflow-menu-item>
                      <cv-overflow-menu-item
                        @click="showSetInstanceLabelModal(row)"
                      >
                        <NsMenuItem
                          :icon="Edit20"
                          :label="$t('applications.edit_label')"
                        />
                      </cv-overflow-menu-item>
                      <cv-overflow-menu-item @click="showAddNoteModal(row)">
                        <NsMenuItem
                          :label="
                            row.ui_note
                              ? $t('applications.edit_note')
                              : $t('applications.add_note')
                          "
                        >
                          <template slot="icon">
                            <RequestQuote20 />
                          </template>
                        </NsMenuItem>
                      </cv-overflow-menu-item>
                      <!-- update to stable version -->
                      <cv-overflow-menu-item
                        v-if="row.update"
                        :disabled="isUpdateInProgress"
                        @click="updateInstance(row, false)"
                      >
                        <NsMenuItem
                          :icon="Upgrade20"
                          :label="$t('applications.update')"
                        />
                      </cv-overflow-menu-item>
                      <!-- update to testing version -->
                      <cv-overflow-menu-item
                        v-if="isTestingUpdateAvailable(row)"
                        :disabled="isUpdateInProgress"
                        @click="updateInstance(row, true)"
                      >
                        <NsMenuItem
                          :icon="Upgrade20"
                          :label="
                            $t('software_center.update_to_testing_version')
                          "
                        />
                      </cv-overflow-menu-item>
                      <!-- enable/disable automatic updates -->
                      <cv-overflow-menu-item
                        v-if="isAutomaticUpdatesToggleShown(row)"
                        @click="toggleInstanceAutomaticUpdates(row)"
                      >
                        <NsMenuItem
                          :icon="
                            row.automatic_updates
                              ? PauseOutline20
                              : PlayOutline20
                          "
                          :label="
                            row.automatic_updates
                              ? $t('software_center.disable_automatic_updates')
                              : $t('software_center.enable_automatic_updates')
                          "
                        />
                      </cv-overflow-menu-item>
                      <!-- add to favorites -->
                      <cv-overflow-menu-item
                        v-if="!favoriteApps.includes(row.id)"
                        @click="addFavorite(row)"
                      >
                        <NsMenuItem
                          :icon="Star20"
                          :label="$t('software_center.add_to_favorites')"
                        />
                      </cv-overflow-menu-item>
                      <!-- remove from favorites -->
                      <cv-overflow-menu-item
                        v-if="favoriteApps.includes(row.id)"
                        @click="removeFavorite(row)"
                      >
                        <NsMenuItem
                          :icon="Star20"
                          :label="$t('software_center.remove_from_favorites')"
                        />
                      </cv-overflow-menu-item>
                      <cv-overflow-menu-item @click="showCloneAppModal(row)">
                        <NsMenuItem
                          :icon="Copy20"
                          :label="$t('applications.clone')"
                        />
                      </cv-overflow-menu-item>
                      <cv-overflow-menu-item
                        @click="showMoveAppModal(row)"
                        :disabled="clusterNodes.length < 2"
                      >
                        <NsMenuItem
                          :icon="ArrowRight20"
                          :label="$t('applications.move')"
                        />
                      </cv-overflow-menu-item>

                      <cv-overflow-menu-item
                        @click="showRestartModuleModal(row)"
                      >
                        <NsMenuItem
                          :icon="Restart20"
                          :label="$t('applications.restart')"
                        />
                      </cv-overflow-menu-item>

                      <NsMenuDivider />
                      <cv-overflow-menu-item
                        danger
                        @click="showUninstallModal(row)"
                      >
                        <NsMenuItem
                          :icon="TrashCan20"
                          :label="$t('applications.uninstall')"
                        />
                      </cv-overflow-menu-item>
                    </cv-overflow-menu>
                  </cv-data-table-cell>
                </cv-data-table-row>
              </template>
            </NsDataTable>
          </cv-tile>
        </cv-column>
      </cv-row>
    </cv-grid>
    <!-- set instance label modal -->
    <SetInstanceLabelModal
      :visible="isShownEditInstanceLabel"
      :currentInstance="currentInstance"
      :newInstanceLabel="newInstanceLabel"
      @hide="hideSetInstanceLabelModal"
      @setInstanceLabelCompleted="listModules"
    />
    <!-- uninstall instance modal -->
    <NsDangerDeleteModal
      :isShown="isShownUninstallModal"
      :name="instanceToUninstall ? instanceToUninstall.id : ''"
      :title="
        $t('applications.app_uninstallation', {
          app: instanceToUninstallLabel,
        })
      "
      :warning="$t('common.please_read_carefully')"
      :description="
        $t('applications.uninstall_app', {
          name: instanceToUninstallLabel,
        })
      "
      :typeToConfirm="
        $t('common.type_to_confirm', {
          name: instanceToUninstall ? instanceToUninstall.id : '',
        })
      "
      :isErrorShown="!!error.removeModule"
      :errorTitle="$t('action.remove-module')"
      :errorDescription="error.removeModule"
      @hide="isShownUninstallModal = false"
      @confirmDelete="uninstallInstance"
    />
    <!-- automatic updates modal -->
    <AutomaticUpdatesModal
      :visible="isShownAutomaticUpdatesModal"
      :enable="enableAutomaticUpdates"
      :instance="instanceToToggleAutomaticUpdates"
      @hide="isShownAutomaticUpdatesModal = false"
      @completed="onAutomaticUpdatesChanged"
    />
    <!-- Restart instance modal -->
    <RestartModuleModal
      :visible="isShowRestartModuleModal"
      :instanceToRestart="instanceToRestart"
      @hide="hideRestartModuleModal"
    />
    <!-- Clone or Move instance modal -->
    <CloneOrMoveAppModal
      :isShown="cloneOrMove.isModalShown"
      :isClone="cloneOrMove.isClone"
      :instanceId="cloneOrMove.instanceId"
      :instanceUiName="cloneOrMove.instanceUiName"
      :installationNode="cloneOrMove.installationNode"
      :app="appInfoData"
      @hide="cloneOrMove.isModalShown = false"
      @cloneOrMoveCompleted="listModules"
    />
    <!-- Update instance modal -->
    <UpdateAppModal
      :isShown="isShownUpdateModal"
      :app="app"
      :instance="instanceToUpdate"
      :isUpdatingToTestingVersion="isUpdatingToTestingVersion"
      @hide="isShownUpdateModal = false"
      @updateCompleted="listModules"
    />
    <!-- Add note modal -->
    <AddNoteModal
      :visible="isShowNote"
      :isEdit="noteText.length > 0"
      :currentNote="noteText"
      :noteInstance="noteInstance"
      @hide="hideAddNoteModal"
      @saveNoteCompleted="listModules"
    />
    <AppInfoModal
      :app="appInfo.app"
      :isShown="appInfo.isShown"
      @close="onClose"
    />
  </div>
</template>

<script>
import to from "await-to-js";
import CloneOrMoveAppModal from "@/components/software-center/CloneOrMoveAppModal";
import UpdateAppModal from "../components/software-center/UpdateAppModal";
import SetInstanceLabelModal from "@/components/software-center/SetInstanceLabelModal.vue";
import RestartModuleModal from "@/components/software-center/RestartModuleModal.vue";
import AddNoteModal from "@/components/applications-center/AddNoteModal.vue";
import RequestQuote20 from "@carbon/icons-vue/es/request-quote/20";
import PauseOutline20 from "@carbon/icons-vue/es/pause--outline/20";
import PlayOutline20 from "@carbon/icons-vue/es/play--outline/20";
import AppInfoModal from "@/components/software-center/AppInfoModal.vue";
import AutomaticUpdatesModal from "@/components/software-center/AutomaticUpdatesModal";

import {
  QueryParamService,
  UtilService,
  TaskService,
  IconService,
  LottieService,
  PageTitleService,
} from "@nethserver/ns8-ui-lib";
import { mapState, mapActions } from "vuex";

export default {
  name: "ApplicationsCenter",
  components: {
    CloneOrMoveAppModal,
    UpdateAppModal,
    SetInstanceLabelModal,
    RestartModuleModal,
    AddNoteModal,
    RequestQuote20,
    AppInfoModal,
    AutomaticUpdatesModal,
  },
  mixins: [
    IconService,
    QueryParamService,
    UtilService,
    TaskService,
    LottieService,
    PageTitleService,
  ],
  pageTitle() {
    return this.$t("applications.title");
  },
  data() {
    return {
      q: {
        selectedNodeId: "",
      },
      isShownEditInstanceLabel: false,
      currentInstance: null,
      newInstanceLabel: "",
      instanceToUninstall: null,
      isShownUninstallModal: false,
      isShowRestartModuleModal: false,
      instanceToRestart: null,
      cloneOrMove: {
        isModalShown: false,
        isClone: false,
        instanceId: "",
        instanceUiName: null,
        installationNode: 1,
      },
      appInfoData: {
        install_destinations: [],
      },
      instanceToUpdate: null,
      isShownUpdateModal: false,
      isUpdatingToTestingVersion: false,
      appUpdates: [],
      app: null,
      modules: [],
      PauseOutline20,
      PlayOutline20,
      subscriptionIsActive: false,
      applyUpdatesIsActive: false,
      isShownAutomaticUpdatesModal: false,
      instanceToToggleAutomaticUpdates: null,
      tableColumns: ["name", "type", "node", "version"],
      tablePage: [],
      filter: {
        moduleType: "",
        text: "",
      },
      moduleTypeOptions: [],
      nodesTypeOptions: [],
      loading: {
        listModules: true,
        addNote: false,
      },
      error: {
        listModules: "",
        removeModule: "",
        addNote: "",
        addFavorite: "",
        removeFavorite: "",
      },
      isShowNote: false,
      noteInstance: null,
      noteText: "",
      appInfo: {
        isShown: false,
        app: null,
      },
    };
  },
  computed: {
    ...mapState(["isUpdateInProgress", "clusterNodes", "favoriteApps"]),
    instanceToUninstallLabel() {
      if (!this.instanceToUninstall) {
        return "";
      }

      return this.instanceToUninstall.ui_name
        ? `${this.instanceToUninstall.ui_name} (${this.instanceToUninstall.id})`
        : this.instanceToUninstall.id;
    },
    i18nTableColumns() {
      return this.tableColumns.map((column) => {
        return this.$t("applications." + column);
      });
    },
    hasActiveFilters() {
      return (
        (this.filter.text && this.filter.text.trim() !== "") ||
        (this.filter.moduleType && this.filter.moduleType !== "any") ||
        (this.q.selectedNodeId && this.q.selectedNodeId !== "any")
      );
    },
    filteredModules() {
      let filteredModules = this.modules;

      // filter by module type
      if (
        this.filter.moduleType &&
        this.filter.moduleType !== "any" &&
        this.filter.moduleType.length > 0
      ) {
        filteredModules = filteredModules.filter(
          (module) => module.module === this.filter.moduleType
        );
      }

      // filter by selected node id
      if (
        this.q.selectedNodeId &&
        this.q.selectedNodeId !== "any" &&
        this.q.selectedNodeId.length > 0
      ) {
        filteredModules = filteredModules.filter(
          (module) => module.node === this.q.selectedNodeId
        );
      }
      // filter by text
      if (this.filter.text && this.filter.text.length > 0) {
        const searchText = this.filter.text.toLowerCase();
        filteredModules = filteredModules.filter((module) => {
          return (
            (module.ui_name &&
              module.ui_name.toLowerCase().includes(searchText)) ||
            module.id.toLowerCase().includes(searchText) ||
            module.module.toLowerCase().includes(searchText) ||
            (module.node_ui_name &&
              module.node_ui_name.toLowerCase().includes(searchText)) ||
            module.node.toLowerCase().includes(searchText) ||
            module.version.toLowerCase().includes(searchText)
          );
        });
      }

      return filteredModules;
    },
    // gates both the menu entry and the tag
    isAutomaticUpdatesOptOutAvailable() {
      return this.subscriptionIsActive && this.applyUpdatesIsActive;
    },
    // no instance means the modal was opened for the cluster-wide toggle
    enableAutomaticUpdates() {
      const instance = this.instanceToToggleAutomaticUpdates;
      return instance
        ? instance.automatic_updates === false
        : !this.applyUpdatesIsActive;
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
    this.listModules();
  },
  methods: {
    ...mapActions(["setUpdateInProgressInStore", "setAppDrawerShownInStore"]),
    showAppInfo(app) {
      this.appInfo.isShown = true;
      this.appInfo.app = app;
    },
    isUpdatesDisabledShown(row) {
      return (
        this.isAutomaticUpdatesOptOutAvailable &&
        row.automatic_updates === false
      );
    },
    isAutomaticUpdatesToggleShown(row) {
      // only level 5 apps come from the subscription repository, the
      // source of automatic updates; still allow to re-enable a previous
      // opt-out, shown by its tag
      return (
        this.isAutomaticUpdatesOptOutAvailable &&
        (row.appInfoData.certification_level >= 5 ||
          row.automatic_updates === false)
      );
    },
    toggleInstanceAutomaticUpdates(row) {
      this.instanceToToggleAutomaticUpdates = row;
      this.isShownAutomaticUpdatesModal = true;
    },
    toggleAutomaticUpdates() {
      // the previous instance outlives its modal: clear it or the cluster-wide
      // toggle would retarget the last app the user opted out
      this.instanceToToggleAutomaticUpdates = null;
      this.isShownAutomaticUpdatesModal = true;
    },
    onAutomaticUpdatesChanged(enable) {
      // apply the reported value instead of re-listing the whole catalogue.
      // the instance is kept until the next toggle: the closing modal reads it
      if (this.instanceToToggleAutomaticUpdates) {
        this.instanceToToggleAutomaticUpdates.automatic_updates = enable;
      } else {
        this.applyUpdatesIsActive = enable;
      }
    },
    onClose() {
      const context = this;

      // needed to reset modal scroll to top
      setTimeout(() => {
        context.appInfo.isShown = false;
      }, 250);
    },
    clearFilters() {
      this.q.selectedNodeId = "any";
      this.filter.text = "";
      this.filter.moduleType = "any";
    },
    updateInstance(instance, isUpdatingToTestingVersion = false) {
      this.instanceToUpdate = instance;
      this.isUpdatingToTestingVersion = isUpdatingToTestingVersion;
      this.app =
        instance.appInfoData ||
        this.appUpdates.find((app) => app.source === instance.source);
      this.isShownUpdateModal = true;
    },
    isTestingUpdateAvailable(instance) {
      const app =
        instance.appInfoData ||
        this.appUpdates.find((a) => a.source === instance.source);

      if (!app || !app.updates) {
        return false;
      }

      return app.updates.find((update) => {
        return update.id === instance.id && update.testing_update;
      });
    },
    addFavoriteCompleted() {
      this.$root.$emit("reloadAppDrawer");
      this.setAppDrawerShownInStore(true);
    },
    addFavoriteAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.addFavorite = this.$t("error.generic_error");
    },
    async addFavorite(app) {
      this.error.addFavorite = "";
      const taskAction = "add-favorite";
      const eventId = this.getUuid();

      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.addFavoriteAborted
      );

      // register to task completion
      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.addFavoriteCompleted
      );
      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: { instance: app.id },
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
        this.error.addFavorite = this.getErrorMessage(err);
        this.$root.$off(
          `${taskAction}-completed-${eventId}`,
          this.addFavoriteCompleted
        );
        this.$root.$off(
          `${taskAction}-aborted-${eventId}`,
          this.addFavoriteAborted
        );
        return;
      }
    },
    removeFavoriteCompleted() {
      this.$root.$emit("reloadAppDrawer");
      this.setAppDrawerShownInStore(true);
    },
    removeFavoriteAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.removeFavorite = this.$t("error.generic_error");
    },
    async removeFavorite(app) {
      this.error.removeFavorite = "";
      const taskAction = "remove-favorite";
      const eventId = this.getUuid();

      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.removeFavoriteAborted
      );

      // register to task completion
      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.removeFavoriteCompleted
      );
      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: { instance: app.id },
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
        this.error.removeFavorite = this.getErrorMessage(err);
        this.$root.$off(
          `${taskAction}-completed-${eventId}`,
          this.removeFavoriteCompleted
        );
        this.$root.$off(
          `${taskAction}-aborted-${eventId}`,
          this.removeFavoriteAborted
        );
        return;
      }
    },
    showCloneAppModal(instance) {
      this.cloneOrMove.isClone = true;
      this.cloneOrMove.instanceId = instance.id;
      this.cloneOrMove.instanceUiName = instance.ui_name;
      this.cloneOrMove.installationNode = parseInt(instance.node);
      this.appInfoData = instance.appInfoData;
      this.cloneOrMove.isModalShown = true;
    },
    showMoveAppModal(instance) {
      this.cloneOrMove.isClone = false;
      this.cloneOrMove.instanceId = instance.id;
      this.cloneOrMove.instanceUiName = instance.ui_name;
      this.cloneOrMove.installationNode = parseInt(instance.node);
      this.appInfoData = instance.appInfoData;
      this.cloneOrMove.isModalShown = true;
    },
    showRestartModuleModal(instance) {
      this.instanceToRestart = instance;
      this.isShowRestartModuleModal = true;
    },
    hideRestartModuleModal() {
      this.isShowRestartModuleModal = false;
    },
    showUninstallModal(instance) {
      this.instanceToUninstall = instance;
      this.error.removeModule = "";
      this.isShownUninstallModal = true;
    },
    async uninstallInstance() {
      this.error.removeModule = "";
      const taskAction = "remove-module";
      const eventId = this.getUuid();

      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.removeModuleAborted
      );

      // register to task completion
      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.removeModuleCompleted
      );

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {
            module_id: this.instanceToUninstall.id,
            preserve_data: false,
          },
          extra: {
            title: this.$t("applications.instance_uninstallation", {
              instance: this.instanceToUninstall.ui_name
                ? this.instanceToUninstall.ui_name
                : this.instanceToUninstall.id,
            }),
            description: this.$t("applications.uninstalling"),
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.removeModule = this.getErrorMessage(err);
        return;
      }
      this.isShownUninstallModal = false;
    },
    removeModuleAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.removeModule = this.$t("error.generic_error");
    },
    removeModuleCompleted() {
      this.listModules();
      // the drawer lists the same estate: it would keep the removed app
      this.$root.$emit("reloadAppDrawer");
    },
    showSetInstanceLabelModal(instance) {
      this.currentInstance = instance;
      this.newInstanceLabel = instance.ui_name;
      this.isShownEditInstanceLabel = true;
    },
    hideSetInstanceLabelModal() {
      this.isShownEditInstanceLabel = false;
    },
    openInstance(instance) {
      this.$router.push(`/apps/${instance.id}`);
    },
    goToSoftwareCenter() {
      this.$router.push("/software-center");
    },
    async listModules() {
      this.loading.listModules = true;
      this.error.listModules = "";
      const taskAction = "list-modules";
      const eventId = this.getUuid();

      // register to task completion
      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.listModulesCompleted
      );
      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.listModulesAborted
      );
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
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.listModules = this.getErrorMessage(err);
        this.loading.listModules = false;
        return;
      }
    },
    listModulesAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.listModules = this.$t("error.generic_error");
      this.loading.listModules = false;
    },
    listModulesCompleted(taskContext, taskResult) {
      let modules = taskResult.output;
      let appUpdates = [];

      for (const module of modules) {
        const hasStableUpdate = module.updates.some((update) => update.update);
        const hasTestingUpdate = module.updates.some(
          (update) => update.testing_update
        );

        if (hasStableUpdate || hasTestingUpdate) {
          appUpdates.push(module);
        }

        // sort installed instances
        module.installed.sort(this.sortModuleInstances());
      }
      this.appUpdates = appUpdates;

      // extract installed modules
      const extractedModules = [];
      for (const moduleData of modules) {
        const updates = moduleData.updates;
        for (const item of moduleData.installed) {
          // look for updates for this item
          const updateEntry = updates.find((u) => u.id === item.id);
          // if found, merge data from updateEntry into item
          const installedData = updateEntry || item;
          extractedModules.push({
            id: installedData.id || "",
            logo: moduleData.logo || "",
            module: moduleData.name || "", // we want a humanized module name
            node: installedData.node || "",
            node_ui_name: installedData.node_ui_name || "",
            ui_name: installedData.ui_name || "",
            ui_note: installedData.ui_note || "",
            version: installedData.version || "",
            update: installedData.update || "",
            source: item.source || moduleData.source || "",
            repository: item.repository || null,
            repository_missing: Boolean(item.repository_missing),
            effective_repository: item.effective_repository || null,
            version_track: item.version_track || "",
            available_versions: item.available_versions || [],
            automatic_updates: item.automatic_updates,
            appInfoData: moduleData, // needed for clone/move/info modals
          });
        }
      }
      // sort by id
      extractedModules.sort(this.sortByProperty("id"));
      this.modules = extractedModules;

      // flags are repeated on every module: an empty list carries none
      if (modules.length) {
        this.subscriptionIsActive = !!modules[0].subscription_is_active;
        this.applyUpdatesIsActive = !!modules[0].apply_updates_is_active;
      }

      // map module types for filter
      const moduleTypes = [
        {
          name: "any",
          label: this.$t("common.any"),
          value: "any",
        },
        ...Array.from(
          new Map(
            this.modules.map((m) => [
              m.module,
              {
                name: m.module,
                value: m.module,
                label: m.module.charAt(0).toUpperCase() + m.module.slice(1),
              },
            ])
          ).values()
        ),
      ];
      this.moduleTypeOptions = moduleTypes;

      // Ensure unique node values for filter
      const nodesForFilter = [
        {
          name: "any",
          label: this.$t("common.any"),
          value: "any",
        },
        ...Array.from(
          new Map(
            this.modules.map((m) => [
              m.node,
              {
                name: m.node,
                value: m.node,
                label: m.node_ui_name
                  ? `${m.node_ui_name} (${this.$t("common.node")} ${m.node})`
                  : `${this.$t("common.node")} ${m.node}`,
              },
            ])
          ).values()
        ),
      ];
      this.nodesTypeOptions = nodesForFilter;

      this.$nextTick(() => {
        if (!this.q.selectedNodeId) {
          this.q.selectedNodeId = "any";
        } else {
          const nodeId = this.q.selectedNodeId;
          // workaround to update combo box
          this.q.selectedNodeId = "";
          this.$nextTick(() => {
            this.q.selectedNodeId = nodeId;
          });
        }
        if (!this.filter.moduleType) {
          this.filter.moduleType = "any";
        } else {
          const moduleType = this.filter.moduleType;
          // workaround to update combo box
          this.filter.moduleType = "";
          this.$nextTick(() => {
            this.filter.moduleType = moduleType;
          });
        }
      });

      this.loading.listModules = false;
    },
    showSoftwareCenterCoreApps() {
      this.$router.push("/software-center/core-apps");
    },
    hideAddNoteModal() {
      this.isShowNote = false;
    },
    showAddNoteModal(instance) {
      this.noteInstance = instance;
      this.noteText = instance.ui_note || "";
      this.isShowNote = true;
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";

.app-search {
  margin-bottom: $spacing-07;
}

.switcher {
  margin-bottom: $spacing-05;
}

.search-results-title {
  margin-top: $spacing-07;
  margin-bottom: $spacing-03;
}

.search-limited-width {
  max-width: 16.625rem; // 266px / 16
  min-width: 11.25rem; // 180px / 16
}

.module-logo {
  height: 32px;
  vertical-align: middle;
  margin-right: 8px;
}
.app-name {
  font-weight: 600;
}
</style>
