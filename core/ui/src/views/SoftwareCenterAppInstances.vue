<!--
  Copyright (C) 2023 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <div>
    <cv-grid fullWidth>
      <cv-row>
        <cv-column>
          <cv-breadcrumb
            aria-label="breadcrumb"
            :no-trailing-slash="true"
            class="breadcrumb"
          >
            <cv-breadcrumb-item>
              <cv-link to="/software-center">{{
                $t("software_center.title")
              }}</cv-link>
            </cv-breadcrumb-item>
            <cv-breadcrumb-item>
              <span>{{ appName }}</span>
            </cv-breadcrumb-item>
          </cv-breadcrumb>
        </cv-column>
      </cv-row>
      <cv-row>
        <cv-column class="subpage-title">
          <h3>
            {{ $t("software_center.app_instances", { app: this.appName }) }}
          </h3>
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
      <cv-row v-if="error.updateModule">
        <cv-column>
          <NsInlineNotification
            kind="error"
            :title="$t('action.update-module')"
            :description="error.updateModule"
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
      <cv-row v-if="updateInstancesTimeout">
        <cv-column>
          <NsInlineNotification
            kind="info"
            :title="
              $t('software_center.instances_update_will_start_in_a_moment')
            "
            :actionLabel="$t('common.cancel')"
            @action="cancelUpdateInstances"
            :showCloseButton="false"
            :timer="UPDATE_DELAY"
          />
        </cv-column>
      </cv-row>
      <cv-row v-if="app" class="toolbar">
        <cv-column>
          <NsButton
            v-if="isStableUpdateAvailableForAnyInstance()"
            kind="primary"
            :icon="Upgrade20"
            :disabled="isUpdateInProgress"
            @click="willUpdateAllInstances()"
            class="mg-right-sm"
            >{{ $t("software_center.update_all_instances") }}
          </NsButton>
          <div
            v-if="app.installed && app.installed.length"
            class="inline-flex items-center"
          >
            <NsButton
              kind="secondary"
              :icon="Download20"
              :disabled="!hasInstallableVersion"
              @click="installInstance()"
              >{{ $t("software_center.install_new_instance") }}
            </NsButton>
            <cv-interactive-tooltip
              v-if="
                !hasInstallableVersion &&
                app.no_version_reason &&
                app.no_version_reason.message
              "
              alignment="center"
              direction="bottom"
              class="info mg-left-sm"
            >
              <template slot="trigger">
                <Information16 />
              </template>
              <template slot="content">
                {{
                  $t(
                    `software_center.no_version_reason.${app.no_version_reason.message}`,
                    app.no_version_reason.params
                  )
                }}
              </template>
            </cv-interactive-tooltip>
          </div>
        </cv-column>
      </cv-row>
      <cv-row>
        <template v-if="loading.modules">
          <cv-column>
            <!-- skeleton card grid -->
            <div
              class="card-grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 3xl:grid-cols-4"
            >
              <cv-tile v-for="index in 2" :key="index" light>
                <cv-skeleton-text
                  :paragraph="true"
                  :line-count="7"
                  heading
                ></cv-skeleton-text>
              </cv-tile>
            </div>
          </cv-column>
        </template>
        <cv-column v-else-if="!app || !app.installed.length">
          <NsEmptyState :title="$t('software_center.no_instance_installed')">
            <template #description>
              <div v-if="app" class="inline-flex items-center">
                <NsButton
                  kind="primary"
                  :icon="Download20"
                  :disabled="!hasInstallableVersion"
                  @click="installInstance()"
                  >{{ $t("software_center.install_new_instance") }}
                </NsButton>
                <cv-interactive-tooltip
                  v-if="
                    !hasInstallableVersion &&
                    app.no_version_reason &&
                    app.no_version_reason.message
                  "
                  alignment="center"
                  direction="bottom"
                  class="info mg-left-sm"
                >
                  <template slot="trigger">
                    <Information16 />
                  </template>
                  <template slot="content">
                    {{
                      $t(
                        `software_center.no_version_reason.${app.no_version_reason.message}`,
                        app.no_version_reason.params
                      )
                    }}
                  </template>
                </cv-interactive-tooltip>
              </div>
            </template>
          </NsEmptyState>
        </cv-column>
        <cv-column v-else>
          <!-- card grid -->
          <div
            class="card-grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 3xl:grid-cols-4"
          >
            <NsInfoCard
              v-for="(instance, index) in app.installed"
              :key="index"
              light
              :title="instance.ui_name ? instance.ui_name : instance.id"
              :icon="Application32"
              :class="{
                'highlight-me':
                  isElementHighlighted && elementToHighlight == instance.id,
              }"
            >
              <template #menu>
                <cv-overflow-menu
                  :flip-menu="true"
                  tip-position="top"
                  tip-alignment="end"
                  class="top-right-overflow-menu"
                  :data-test-id="index == 0 ? 'first' : ''"
                >
                  <cv-overflow-menu-item
                    primary-focus
                    v-if="isStableUpdateAvailable(app, instance)"
                    @click="openInstance(instance)"
                  >
                    <NsMenuItem
                      :icon="Application20"
                      :label="$t('software_center.open_app')"
                    />
                  </cv-overflow-menu-item>
                  <!-- update to stable version -->
                  <cv-overflow-menu-item
                    v-if="isStableUpdateAvailable(app, instance)"
                    :disabled="isUpdateInProgress"
                    @click="updateInstance(instance, false)"
                  >
                    <NsMenuItem
                      :icon="Upgrade20"
                      :label="
                        $t(
                          isTestingUpdateAvailable(app, instance)
                            ? 'software_center.update_to_stable_version'
                            : 'software_center.update'
                        )
                      "
                    />
                  </cv-overflow-menu-item>
                  <!-- update to testing version -->
                  <cv-overflow-menu-item
                    v-if="isTestingUpdateAvailable(app, instance)"
                    :disabled="isUpdateInProgress"
                    @click="updateInstance(instance, true)"
                  >
                    <NsMenuItem
                      :icon="Upgrade20"
                      :label="$t('software_center.update_to_testing_version')"
                    />
                  </cv-overflow-menu-item>
                  <!-- manual version selection (e.g. switch subversion or cross track) -->
                  <cv-overflow-menu-item
                    v-if="
                      !isStableUpdateAvailable(app, instance) &&
                      hasSelectableVersions(app, instance)
                    "
                    :disabled="isUpdateInProgress"
                    @click="updateInstance(instance, false)"
                  >
                    <NsMenuItem
                      :icon="Upgrade20"
                      :label="$t('software_center.select_version')"
                    />
                  </cv-overflow-menu-item>
                  <!-- repository pin & version track policy -->
                  <cv-overflow-menu-item
                    @click="showModulePolicyModal(instance)"
                  >
                    <NsMenuItem
                      :icon="Settings20"
                      :label="$t('software_center.module_policy_action')"
                    />
                  </cv-overflow-menu-item>
                  <cv-overflow-menu-item
                    v-if="!favoriteApps.includes(instance.id)"
                    @click="addFavorite(instance)"
                  >
                    <NsMenuItem
                      :icon="Star20"
                      :label="$t('software_center.add_to_favorites')"
                    />
                  </cv-overflow-menu-item>
                  <cv-overflow-menu-item
                    v-if="favoriteApps.includes(instance.id)"
                    @click="removeFavorite(instance)"
                  >
                    <NsMenuItem
                      :icon="Star20"
                      :label="$t('software_center.remove_from_favorites')"
                    />
                  </cv-overflow-menu-item>
                  <cv-overflow-menu-item
                    @click="showSetInstanceLabelModal(instance)"
                  >
                    <NsMenuItem
                      :icon="Edit20"
                      :label="$t('software_center.edit_instance_label')"
                    />
                  </cv-overflow-menu-item>
                  <cv-overflow-menu-item
                    @click="showRestartModuleModal(instance)"
                  >
                    <NsMenuItem
                      :icon="Restart20"
                      :label="$t('software_center.restart_instance')"
                    />
                  </cv-overflow-menu-item>
                  <!-- enable/disable automatic updates -->
                  <cv-overflow-menu-item
                    v-if="isAutomaticUpdatesToggleShown(instance)"
                    @click="toggleInstanceAutomaticUpdates(instance)"
                  >
                    <NsMenuItem
                      :icon="
                        instance.automatic_updates
                          ? PauseOutline20
                          : PlayOutline20
                      "
                      :label="
                        instance.automatic_updates
                          ? $t('software_center.disable_automatic_updates')
                          : $t('software_center.enable_automatic_updates')
                      "
                    />
                  </cv-overflow-menu-item>
                  <cv-overflow-menu-item
                    @click="showCloneAppModal(instance)"
                    :data-test-id="index == 0 ? 'first-clone' : ''"
                  >
                    <NsMenuItem
                      :icon="Copy20"
                      :label="$t('software_center.clone')"
                    />
                  </cv-overflow-menu-item>
                  <cv-overflow-menu-item
                    @click="showMoveAppModal(instance)"
                    :disabled="clusterNodes.length < 2"
                  >
                    <NsMenuItem
                      :icon="ArrowRight20"
                      :label="$t('software_center.move')"
                    />
                  </cv-overflow-menu-item>
                  <NsMenuDivider />
                  <cv-overflow-menu-item
                    danger
                    @click="showUninstallModal(app, instance)"
                    :data-test-id="index == 0 ? 'first-uninstall' : ''"
                  >
                    <NsMenuItem
                      :icon="TrashCan20"
                      :label="$t('software_center.uninstall')"
                    />
                  </cv-overflow-menu-item>
                </cv-overflow-menu>
              </template>
              <template #content>
                <div class="instance-card-content">
                  <div v-if="instance.ui_name" class="row">
                    {{ instance.id }}
                  </div>
                  <div class="row icon-and-text">
                    <NsSvg :svg="Chip20" class="icon" />
                    <span v-if="instance.node_ui_name">{{
                      instance.node_ui_name
                    }}</span>
                    <span v-else
                      >{{ $t("common.node") }} {{ instance.node }}</span
                    >
                  </div>
                  <div class="row">
                    <span
                      >{{ $t("common.version") }} {{ instance.version }}</span
                    >
                  </div>
                  <div
                    v-if="
                      instance.repository ||
                      instance.effective_repository ||
                      instance.version_track
                    "
                    class="row policy-tags"
                  >
                    <cv-tag
                      v-if="instance.repository_missing && instance.repository"
                      kind="red"
                      :label="
                        $t('software_center.repository_missing_tag', {
                          repository: instance.repository,
                        })
                      "
                      class="no-margin"
                    />
                    <cv-tag
                      v-else-if="
                        instance.repository || instance.effective_repository
                      "
                      kind="gray"
                      :label="
                        $t('software_center.repository_tag', {
                          repository:
                            instance.repository ||
                            instance.effective_repository,
                        })
                      "
                      class="no-margin"
                    />
                    <cv-tag
                      v-if="instance.version_track"
                      kind="blue"
                      :label="formatVersionTrackTag(instance.version_track)"
                      class="no-margin"
                    />
                  </div>
                  <div
                    v-if="isStableUpdateAvailable(app, instance)"
                    class="row"
                  >
                    {{
                      $t("software_center.version_version_available", {
                        version: stableUpdateVersion(app, instance),
                      })
                    }}
                  </div>
                  <div v-if="isUpdatesDisabledShown(instance)" class="row">
                    <cv-tag
                      kind="high-contrast"
                      :label="$t('software_center.updates_disabled')"
                    />
                  </div>
                  <div
                    v-if="
                      app.docs.relnotes_url &&
                      isStableUpdateAvailable(app, instance)
                    "
                    class="row"
                  >
                    <cv-link
                      class="row icon-and-text"
                      :href="app.docs.relnotes_url"
                      target="_blank"
                    >
                      <NsButton kind="ghost" :icon="Launch20">
                        {{ $t("common.release_notes") }}
                      </NsButton>
                    </cv-link>
                  </div>
                  <div class="row actions">
                    <!-- app is installed and can be updated -->
                    <template v-if="isStableUpdateAvailable(app, instance)">
                      <NsButton
                        kind="secondary"
                        :icon="Upgrade20"
                        @click="updateInstance(instance, false)"
                        :disabled="isUpdateInProgress"
                        >{{ $t("software_center.update") }}</NsButton
                      >
                    </template>
                    <!-- app is installed, no update available -->
                    <template v-else>
                      <NsButton
                        kind="ghost"
                        :icon="Application20"
                        @click="openInstance(instance)"
                        >{{ $t("software_center.open_app") }}</NsButton
                      >
                    </template>
                  </div>
                </div>
              </template>
            </NsInfoCard>
          </div>
        </cv-column>
      </cv-row>
    </cv-grid>
    <InstallAppModal
      :isShown="isShownInstallModal"
      :app="app"
      @close="isShownInstallModal = false"
      @installationCompleted="onInstallationCompleted"
    />
    <UpdateAppModal
      :isShown="isShownUpdateModal"
      :app="app"
      :instance="instanceToUpdate"
      :isUpdatingToTestingVersion="isUpdatingToTestingVersion"
      @hide="isShownUpdateModal = false"
      @updateCompleted="onUpdateCompleted"
    />
    <ModulePolicyModal
      :isShown="isShownModulePolicyModal"
      :app="app"
      :instance="instanceForPolicy"
      @close="isShownModulePolicyModal = false"
      @policyUpdated="listModules"
    />
    <!-- automatic updates modal -->
    <AutomaticUpdatesModal
      :visible="isShownAutomaticUpdatesModal"
      :enable="enableAutomaticUpdatesForInstance"
      :instance="instanceToToggleAutomaticUpdates"
      @hide="isShownAutomaticUpdatesModal = false"
      @completed="onInstanceAutomaticUpdatesChanged"
    />
    <!-- Restart instance modal -->
    <RestartModuleModal
      :visible="isShowRestartModuleModal"
      :instanceToRestart="instanceToRestart"
      @hide="hideRestartModuleModal"
    />

    <!-- uninstall instance modal -->
    <NsDangerDeleteModal
      :isShown="isShownUninstallModal"
      :name="instanceToUninstall ? instanceToUninstall.id : ''"
      :title="
        $t('software_center.app_uninstallation', {
          app: instanceToUninstallLabel,
        })
      "
      :warning="$t('common.please_read_carefully')"
      :description="
        $t('software_center.uninstall_app', {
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
    <!-- set instance label modal -->
    <SetInstanceLabelModal
      :visible="isShownEditInstanceLabel"
      :currentInstance="currentInstance"
      :newInstanceLabel="newInstanceLabel"
      @hide="hideSetInstanceLabelModal"
      @setInstanceLabelCompleted="listModules"
    />
    <CloneOrMoveAppModal
      :isShown="cloneOrMove.isModalShown"
      :isClone="cloneOrMove.isClone"
      :instanceId="cloneOrMove.instanceId"
      :instanceUiName="cloneOrMove.instanceUiName"
      :installationNode="cloneOrMove.installationNode"
      :app="app"
      @hide="cloneOrMove.isModalShown = false"
      @cloneOrMoveCompleted="onCloneOrMoveCompleted"
    />
  </div>
</template>

<script>
import to from "await-to-js";
import InstallAppModal from "../components/software-center/InstallAppModal";
import {
  QueryParamService,
  UtilService,
  TaskService,
  IconService,
  PageTitleService,
} from "@nethserver/ns8-ui-lib";
import { mapState, mapActions } from "vuex";
import CloneOrMoveAppModal from "@/components/software-center/CloneOrMoveAppModal";
import UpdateAppModal from "../components/software-center/UpdateAppModal";
import ModulePolicyModal from "../components/software-center/ModulePolicyModal.vue";
import SetInstanceLabelModal from "@/components/software-center/SetInstanceLabelModal.vue";
import RestartModuleModal from "@/components/software-center/RestartModuleModal.vue";
import Information16 from "@carbon/icons-vue/es/information/16";
import PauseOutline20 from "@carbon/icons-vue/es/pause--outline/20";
import PlayOutline20 from "@carbon/icons-vue/es/play--outline/20";
import AutomaticUpdatesModal from "@/components/software-center/AutomaticUpdatesModal";

export default {
  name: "SoftwareCenterAppInstances",
  components: {
    InstallAppModal,
    CloneOrMoveAppModal,
    UpdateAppModal,
    ModulePolicyModal,
    Information16,
    SetInstanceLabelModal,
    RestartModuleModal,
    AutomaticUpdatesModal,
  },
  mixins: [
    TaskService,
    UtilService,
    IconService,
    QueryParamService,
    PageTitleService,
  ],
  pageTitle() {
    return this.$t("software_center.app_instances_no_name");
  },
  data() {
    return {
      // you have 10 seconds to cancel "Update core" and "Update all apps"
      UPDATE_DELAY: 10000,
      appName: "",
      appSource: "",
      app: null,
      PauseOutline20,
      PlayOutline20,
      subscriptionIsActive: false,
      applyUpdatesIsActive: false,
      isShownAutomaticUpdatesModal: false,
      instanceToToggleAutomaticUpdates: null,
      isShownModulePolicyModal: false,
      instanceForPolicy: null,
      isShownInstallModal: false,
      isShownEditInstanceLabel: false,
      isShownUninstallModal: false,
      isShowRestartModuleModal: false,
      appToUninstall: null,
      instanceToUninstall: null,
      instanceToRestart: null,
      currentInstance: null,
      newInstanceLabel: "",
      elementToHighlight: "",
      isElementHighlighted: false,
      isShownUpdateModal: false,
      instanceToUpdate: null,
      updateInstancesTimeout: 0,
      isUpdatingToTestingVersion: false,
      cloneOrMove: {
        isModalShown: false,
        isClone: true,
        instanceId: "",
        instanceUiName: "",
        installationNode: 0,
      },
      loading: {
        modules: true,
        updateModule: false,
      },
      error: {
        listModules: "",
        removeModule: "",
        addFavorite: "",
        removeFavorite: "",
        setNodeLabel: "",
        updateModule: "",
      },
    };
  },
  beforeRouteEnter(to, from, next) {
    next((vm) => {
      vm.watchQueryData(vm);
      vm.queryParamsToDataForCore(vm, to.query);
    });
  },
  beforeRouteUpdate(to, from, next) {
    this.queryParamsToDataForCore(this, to.query);
    this.app = null;
    this.appName = to.params.appName;
    this.appSource = to.query.source || "";
    this.listModules();
    next();
  },
  created() {
    this.appName = this.$route.params.appName;
    this.appSource = this.$route.query.source || "";
    this.listModules();
  },
  computed: {
    ...mapState(["favoriteApps", "clusterNodes", "isUpdateInProgress"]),
    hasInstallableVersion() {
      if (!this.app) {
        return false;
      }
      if (Array.isArray(this.app.versions) && this.app.versions.length > 0) {
        return true;
      }
      return (
        Array.isArray(this.app.repositories) &&
        this.app.repositories.some(
          (r) => Array.isArray(r.versions) && r.versions.length > 0
        )
      );
    },
    instanceToUninstallLabel() {
      if (!this.instanceToUninstall) {
        return "";
      }

      return this.instanceToUninstall.ui_name
        ? `${this.instanceToUninstall.ui_name} (${this.instanceToUninstall.id})`
        : this.instanceToUninstall.id;
    },
    updatableInstancesIds() {
      if (this.app && Array.isArray(this.app.updates)) {
        return this.app.updates
          .filter((instance) => Boolean(instance.update))
          .map((instance) => instance.id);
      }
      return [];
    },
    // gates both the menu entry and the tag
    isAutomaticUpdatesOptOutAvailable() {
      return this.subscriptionIsActive && this.applyUpdatesIsActive;
    },
    enableAutomaticUpdatesForInstance() {
      const instance = this.instanceToToggleAutomaticUpdates;
      return instance ? instance.automatic_updates === false : false;
    },
  },
  methods: {
    ...mapActions(["setAppDrawerShownInStore", "setUpdateInProgressInStore"]),
    async listModules() {
      this.loading.modules = true;
      this.error.listModules = "";
      const taskAction = "list-modules";

      // register to task completion
      this.$root.$once(taskAction + "-completed", this.listModulesCompleted);
      this.$root.$once(taskAction + "-aborted", this.listModulesAborted);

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
        this.loading.modules = false;
        this.error.listModules = this.getErrorMessage(err);
        return;
      }
    },
    listModulesAborted(taskResult) {
      console.error("list-modules aborted", taskResult);
      this.loading.modules = false;
      this.error.listModules = this.$t("error.generic_error");
    },
    isUpdatesDisabledShown(instance) {
      return (
        this.isAutomaticUpdatesOptOutAvailable &&
        instance.automatic_updates === false
      );
    },
    isAutomaticUpdatesToggleShown(instance) {
      // only level 5 apps come from the subscription repository, the
      // source of automatic updates; still allow to re-enable a previous
      // opt-out, shown by its tag
      return (
        this.isAutomaticUpdatesOptOutAvailable &&
        (this.app.certification_level >= 5 ||
          instance.automatic_updates === false)
      );
    },
    toggleInstanceAutomaticUpdates(instance) {
      this.instanceToToggleAutomaticUpdates = instance;
      this.isShownAutomaticUpdatesModal = true;
    },
    onInstanceAutomaticUpdatesChanged(enable) {
      // apply the reported value instead of re-listing the whole catalogue.
      // the instance is kept until the next toggle: the closing modal reads it
      if (this.instanceToToggleAutomaticUpdates) {
        this.instanceToToggleAutomaticUpdates.automatic_updates = enable;
      }
    },
    listModulesCompleted(taskContext, taskResult) {
      this.loading.modules = false;
      let modules = taskResult.output;
      let app =
        (this.appSource &&
          modules.find((module) => module.source === this.appSource)) ||
        modules.find((module) => module.name === this.appName);

      if (app) {
        app.installed.sort(this.sortModuleInstances());
        this.app = app;
      }

      // flags are repeated on every module: an empty list carries none
      if (modules.length) {
        this.subscriptionIsActive = !!modules[0].subscription_is_active;
        this.applyUpdatesIsActive = !!modules[0].apply_updates_is_active;
      }

      // highlight instance
      if (this.elementToHighlight) {
        this.isElementHighlighted = true;

        setTimeout(() => {
          this.isElementHighlighted = false;
          this.elementToHighlight = "";
        }, 5000);
      }
    },
    isStableUpdateAvailable(app, instance) {
      return (
        app.updates &&
        app.updates.find((update) => {
          return update.id === instance.id && update.update;
        })
      );
    },
    isStableUpdateAvailableForAnyInstance() {
      if (this.app && this.app.updates) {
        return this.app.updates.some((update) => update.update);
      }
      return false;
    },
    stableUpdateVersion(app, instance) {
      if (app.updates.length) {
        const updateFound = app.updates.find((update) => {
          return update.id === instance.id && update.update;
        });

        if (updateFound) {
          return updateFound.update;
        } else {
          return "latest";
        }
      }
    },
    isTestingUpdateAvailable(app, instance) {
      return (
        app.updates &&
        app.updates.find((update) => {
          return update.id === instance.id && update.testing_update;
        })
      );
    },
    openInstance(instance) {
      this.$router.push(`/apps/${instance.id}`);
    },
    updateInstance(instance, isUpdatingToTestingVersion) {
      this.instanceToUpdate = instance;
      this.isUpdatingToTestingVersion = isUpdatingToTestingVersion;
      this.isShownUpdateModal = true;
    },
    showModulePolicyModal(instance) {
      this.instanceForPolicy = instance;
      this.isShownModulePolicyModal = true;
    },
    formatVersionTrackTag(track) {
      if (!track) {
        return "";
      }
      if (track.startsWith("=")) {
        return this.$t("software_center.pinned_version_tag", {
          version: track.slice(1),
        });
      }
      return this.$t("software_center.version_track_tag", { track });
    },
    hasSelectableVersions(app, instance) {
      if (!app || !instance || instance.repository_missing) {
        return false;
      }
      return (
        Array.isArray(instance.available_versions) &&
        instance.available_versions.length > 0
      );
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
          data: {
            instance: app.id,
          },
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
          data: {
            instance: app.id,
          },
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
    showUninstallModal(app, instance) {
      this.appToUninstall = app;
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
            title: this.$t("software_center.instance_uninstallation", {
              instance: this.instanceToUninstall.ui_name
                ? this.instanceToUninstall.ui_name
                : this.instanceToUninstall.id,
            }),
            description: this.$t("software_center.uninstalling"),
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
    showRestartModuleModal(instance) {
      this.instanceToRestart = instance;
      this.isShowRestartModuleModal = true;
    },
    hideRestartModuleModal() {
      this.isShowRestartModuleModal = false;
    },
    installInstance() {
      this.isShownInstallModal = true;
    },
    showSetInstanceLabelModal(instance) {
      this.currentInstance = instance;
      this.newInstanceLabel = instance.ui_name;
      this.isShownEditInstanceLabel = true;
    },
    hideSetInstanceLabelModal() {
      this.isShownEditInstanceLabel = false;
    },
    showCloneAppModal(instance) {
      this.cloneOrMove.isClone = true;
      this.cloneOrMove.instanceId = instance.id;
      this.cloneOrMove.instanceUiName = instance.ui_name;
      this.cloneOrMove.installationNode = parseInt(instance.node);
      this.cloneOrMove.isModalShown = true;
    },
    showMoveAppModal(instance) {
      this.cloneOrMove.isClone = false;
      this.cloneOrMove.instanceId = instance.id;
      this.cloneOrMove.instanceUiName = instance.ui_name;
      this.cloneOrMove.installationNode = parseInt(instance.node);
      this.cloneOrMove.isModalShown = true;
    },
    onCloneOrMoveCompleted(newModuleId) {
      this.elementToHighlight = newModuleId;
      this.listModules();
    },
    onInstallationCompleted(newModuleId) {
      this.elementToHighlight = newModuleId;
      this.listModules();
    },
    onUpdateCompleted() {
      this.listModules();
    },
    willUpdateAllInstances() {
      this.updateInstancesTimeout = setTimeout(() => {
        this.updateAllInstances();
        this.updateInstancesTimeout = 0;
      }, this.UPDATE_DELAY);
    },
    async updateAllInstances() {
      this.error.updateModule = "";
      this.setUpdateInProgressInStore(true);
      const taskAction = "update-modules";
      const eventId = this.getUuid();

      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.updateModuleAborted
      );

      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.updateModuleCompleted
      );

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {
            instances: this.updatableInstancesIds,
          },
          extra: {
            title: this.$t("software_center.update_app_instances", {
              app: this.app.name,
            }),
            description: this.$tc(
              "software_center.updating_n_instances_c",
              this.updatableInstancesIds.length,
              {
                num: this.updatableInstancesIds.length,
              }
            ),
            eventId,
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.updateModule = this.getErrorMessage(err);
        this.setUpdateInProgressInStore(false);
        return;
      }
    },
    updateModuleAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.setUpdateInProgressInStore(false);
    },
    updateModuleCompleted() {
      this.setUpdateInProgressInStore(false);
      this.listModules();
    },
    cancelUpdateInstances() {
      clearTimeout(this.updateInstancesTimeout);
      this.updateInstancesTimeout = 0;
    },
  },
};
</script>

<style scoped lang="scss">
@import "../styles/carbon-utils";

.instance-card-content .row {
  margin-bottom: $spacing-05;
  text-align: center;
}

.instance-card-content .row:last-child {
  margin-bottom: 0;
}

.actions {
  margin-top: $spacing-06;
}

.policy-tags {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: $spacing-02;
}
</style>
