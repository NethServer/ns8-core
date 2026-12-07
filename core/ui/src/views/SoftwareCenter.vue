<!--
  Copyright (C) 2023 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <div>
    <cv-grid fullWidth>
      <cv-row>
        <cv-column :md="4" :xlg="10" class="page-title">
          <h2>
            {{ $t("software_center.title") }}
          </h2>
        </cv-column>
        <cv-column :md="4" :xlg="6">
          <div class="page-toolbar">
            <NsButton
              kind="secondary"
              size="field"
              :icon="Restart20"
              @click="cleanRepositoriesCache()"
              :disabled="loading.cleanRepositoriesCache"
              :loading="loading.cleanRepositoriesCache"
              class="page-toolbar-item"
              >{{
                $t("software_center.reload_software_repositories")
              }}</NsButton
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
              <cv-overflow-menu-item @click="showSoftwareCenterCoreApps()">
                <NsMenuItem
                  :icon="ArrowRight20"
                  :label="$t('software_center.go_to_core_applications')"
                />
              </cv-overflow-menu-item>
              <cv-overflow-menu-item
                @click="goToSettingsSoftwareRepositories()"
              >
                <NsMenuItem
                  :icon="ArrowRight20"
                  :label="$t('software_center.go_to_software_repositories')"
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
      <cv-row v-if="error.listCoreModules">
        <cv-column>
          <NsInlineNotification
            kind="error"
            :title="$t('action.list-core-modules')"
            :description="error.listCoreModules"
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
      <cv-row v-if="error.cleanRepositoriesCache">
        <cv-column>
          <NsInlineNotification
            kind="error"
            :title="$t('action.clean-repositories-cache')"
            :description="error.cleanRepositoriesCache"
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
      <cv-row v-if="q.view !== 'updates'">
        <cv-column
          v-if="
            (isCoreUpdateAvailable || appUpdates.length) &&
            !loading.listCoreModules
          "
        >
          <NsInlineNotification
            kind="warning"
            :title="$t('software_center.software_updates')"
            :description="updatesNotificationDescription"
            :actionLabel="$t('software_center.go_to_updates')"
            @action="goToUpdates"
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
      <cv-row v-if="error.updateCore">
        <cv-column>
          <NsInlineNotification
            kind="error"
            :title="$t('action.update-core')"
            :description="error.updateCore"
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
      <cv-row v-if="testingRepositories.length">
        <cv-column>
          <NsInlineNotification
            kind="warning"
            :title="$t('software_center.testing_warning_title')"
            :description="
              $tc(
                'software_center.testing_warning_description',
                testingRepositories.length,
                { repos: testingRepositories.join(', ') }
              )
            "
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
      <cv-row v-if="updatesAreDisabledForMigration">
        <cv-column>
          <NsInlineNotification
            kind="info"
            :title="$t('software_center.updates_disabled_ns7_migration_title')"
            :description="
              $t('software_center.updates_disabled_ns7_migration_description')
            "
            :showCloseButton="false"
          />
        </cv-column>
      </cv-row>
      <div>
        <cv-search
          :label="$t('software_center.search_placeholder')"
          :placeholder="$t('software_center.search_placeholder')"
          size="xl"
          :clear-aria-label="$t('common.clear_search')"
          v-model="q.search"
          v-debounce="searchApp"
          class="app-search"
          :light="true"
        >
        </cv-search>
        <cv-content-switcher
          class="switcher"
          @selected="contentSwitcherSelected"
        >
          <cv-content-switcher-button
            owner-id="all"
            :selected="csbAllSelected"
            :disabled="loading.listModules || loading.listCoreModules"
            >{{ $t("software_center.all") }}</cv-content-switcher-button
          >
          <cv-content-switcher-button
            owner-id="installed"
            :selected="csbInstalledSelected"
            :disabled="loading.listModules || loading.listCoreModules"
            >{{ $t("software_center.installed") }}</cv-content-switcher-button
          >
          <cv-content-switcher-button
            owner-id="updates"
            :selected="csbUpdatesSelected"
            :disabled="loading.listModules || loading.listCoreModules"
            >{{ $t("software_center.updates") }}</cv-content-switcher-button
          >
          <cv-content-switcher-button
            owner-id="discover"
            :selected="csbDiscoverSelected"
            >{{ $t("software_center.discover") }}</cv-content-switcher-button
          >
        </cv-content-switcher>

        <section
          v-if="['all', 'installed', 'updates', 'discover'].includes(q.view)"
        >
          <div v-if="csbAllSelected">
            <cv-tile v-if="!modules.length && !loading.listModules" light>
              <NsEmptyState
                :title="$t('software_center.no_apps')"
                key="all-empty-state"
              />
            </cv-tile>
            <AppList
              v-else
              :apps="modules"
              :skeleton="loading.listModules || loading.listCoreModules"
              tab="all"
              @install="openInstallModal"
              key="all-app-list"
              :light="true"
            />
          </div>
          <div v-if="csbInstalledSelected">
            <cv-tile
              v-if="!installedModules.length && !loading.listModules"
              light
            >
              <NsEmptyState
                :title="$t('software_center.no_apps')"
                key="installed-empty-state"
              />
            </cv-tile>
            <AppList
              v-else
              :apps="installedModules"
              :skeleton="loading.listModules || loading.listCoreModules"
              tab="installed"
              @install="openInstallModal"
              key="installed-app-list"
              :light="true"
            />
          </div>
          <div v-if="csbUpdatesSelected">
            <NsInlineNotification
              v-if="error.updateModules"
              kind="error"
              :title="$t('action.update-modules')"
              :description="error.updateModules"
              :showCloseButton="false"
            />
            <!-- holds the only Cancel: must stay mounted while the list reloads -->
            <NsInlineNotification
              v-if="updateAllAppsTimeout"
              kind="info"
              :title="
                $tc(
                  'software_center.n_instances_will_be_updated_c',
                  numInstancesToUpdate,
                  {
                    num: numInstancesToUpdate,
                  }
                )
              "
              :actionLabel="$t('common.cancel')"
              @action="cancelUpdateAllApps"
              :showCloseButton="false"
              :timer="UPDATE_DELAY"
            />
            <!-- core update -->
            <template v-if="isCoreUpdateAvailable && !loadingUpdates">
              <h4 class="mg-bottom-lg">
                {{ $t("software_center.core_update") }}
              </h4>
              <p class="title-description mg-bottom-lg">
                {{ $t("software_center.core_update_description") }}
              </p>
              <AppList
                :apps="[coreApp]"
                :skeleton="false"
                tab="updates"
                key="core-update"
                :light="true"
              />
            </template>
            <!-- apps updates -->
            <template v-if="appUpdates.length && !loadingUpdates">
              <h4 class="mg-bottom-lg">
                {{ $t("software_center.applications_update") }}
              </h4>
              <p
                v-if="subscriptionIsActive && applyUpdatesIsActive"
                class="title-description mg-bottom-lg"
              >
                {{ $t("software_center.applications_update_description") }}
              </p>
              <div v-if="!updateAllAppsTimeout" class="toolbar">
                <NsButton
                  kind="primary"
                  :icon="Upgrade20"
                  @click="willUpdateAllApps()"
                  :disabled="isUpdateInProgress"
                  >{{ $t("software_center.update_all_apps") }}</NsButton
                >
              </div>
              <AppList
                :apps="appUpdates"
                :skeleton="false"
                tab="updates"
                @install="openInstallModal"
                key="updates-app-list"
                :light="true"
              />
            </template>
            <!-- loading skeleton -->
            <AppList
              v-if="loadingUpdates"
              :apps="[]"
              :skeleton="true"
              tab="updates"
              key="updates-skeleton"
              :light="true"
            />
            <!-- no updates: not to be claimed when a listing failed -->
            <cv-tile
              v-if="
                !appUpdates.length &&
                !isCoreUpdateAvailable &&
                !loadingUpdates &&
                !error.listModules &&
                !error.listCoreModules
              "
              kind="standard"
              :light="true"
            >
              <NsEmptyState
                :title="$t('software_center.cluster_up_to_date')"
                :animationData="RocketLottie"
                animationTitle="rocket"
                :loop="1"
                key="updates-empty-state"
              >
                <template #description>
                  <p>{{ $t("software_center.no_updates_available") }}</p>
                </template>
              </NsEmptyState>
            </cv-tile>
          </div>
          <div v-if="csbDiscoverSelected">
            <NsInlineNotification
              v-if="discoverNotice"
              kind="info"
              :title="discoverNotice.title"
              :description="discoverNotice.description"
              :actionLabel="discoverNotice.actionLabel || ''"
              @action="onDiscoverNoticeAction"
              @close="discoverNotice = null"
            />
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
              :actionLabel="$t('software_center.go_to_software_repositories')"
              @action="goToSettingsSoftwareRepositories"
              :showCloseButton="false"
            />
            <cv-tile
              v-if="
                !loading.listCatalog && !error.listCatalog && !catalog.enabled
              "
              kind="standard"
              :light="true"
            >
              <NsEmptyState
                :title="$t('software_center.discover_disabled_title')"
                key="discover-disabled-state"
              >
                <template #description>
                  <p class="mg-bottom-md">
                    {{
                      catalog.subscriptionIsActive
                        ? $t(
                            "software_center.discover_disabled_subscription_description"
                          )
                        : $t("software_center.discover_disabled_description")
                    }}
                  </p>
                  <div class="discover-empty-actions">
                    <NsButton
                      kind="primary"
                      size="field"
                      :loading="loading.enableCatalog"
                      :disabled="loading.enableCatalog"
                      @click="enableCatalogInline"
                    >
                      {{ $t("software_center.discover_enable_catalog") }}
                    </NsButton>
                    <NsButton
                      kind="secondary"
                      size="field"
                      @click="goToSettingsSoftwareRepositories"
                    >
                      {{ $t("software_center.go_to_software_repositories") }}
                    </NsButton>
                  </div>
                </template>
              </NsEmptyState>
            </cv-tile>
            <DiscoverAppList
              v-else-if="!catalog.fetchError && !error.listCatalog"
              :apps="catalog.apps"
              :forges="catalog.forges"
              :searchQuery="q.search"
              :skeleton="loading.listCatalog"
              :showFilters="true"
              @inspect="openDiscoverAppModal"
              @install="onDiscoverInstall"
              @openInstalled="goToInstalledFromDiscover"
              @clearSearch="q.search = ''"
            />
          </div>
        </section>
        <!-- search results -->
        <div v-if="q.view === 'search'">
          <h6 class="search-results-title">
            {{ $t("software_center.search_results") }}
          </h6>
          <cv-tile
            v-if="!searchResults.length && !loading.listModules"
            kind="standard"
            :light="true"
          >
            <NsEmptyState
              :title="$t('software_center.no_app_found')"
              :animationData="GhostLottie"
              animationTitle="ghost"
              :loop="1"
              key="search-empty-state"
            >
              <template #description>
                {{ $t("software_center.no_app_found_description") }}
              </template>
            </NsEmptyState>
          </cv-tile>
          <AppList
            v-else
            :apps="searchResults"
            :skeleton="loading.listModules || loading.listCoreModules"
            tab="search"
            @install="openInstallModal"
            key="search-app-list"
            :light="true"
          />
          <!-- unified global search community matches -->
          <div
            v-if="
              catalog.enabled &&
              !catalog.fetchError &&
              communitySearchMatches.length
            "
            class="community-search-section"
          >
            <div class="community-search-header">
              <h6 class="search-results-title">
                {{
                  $t("software_center.discover_also_in_community", {
                    count: communitySearchMatches.length,
                  })
                }}
              </h6>
              <NsButton
                kind="ghost"
                size="small"
                :icon="ArrowRight20"
                @click="openCommunitySearchInDiscover"
              >
                {{
                  $t("software_center.discover_view_all_matches", {
                    count: communitySearchMatches.length,
                  })
                }}
              </NsButton>
            </div>
            <DiscoverAppList
              :apps="communitySearchMatches"
              :forges="catalog.forges"
              :searchQuery="''"
              :skeleton="false"
              :showFilters="false"
              :maxItems="8"
              @inspect="openDiscoverAppModal"
              @install="onDiscoverInstall"
              @openInstalled="goToInstalledFromDiscover"
            />
          </div>
        </div>
      </div>
    </cv-grid>
    <InstallAppModal
      :isShown="isShownInstallModal"
      :app="appToInstall"
      :initialRepository="installModalInitialRepository"
      @close="closeInstallModal"
      @installationCompleted="onInstallationCompleted"
    />
    <AutomaticUpdatesModal
      :visible="isShownAutomaticUpdatesModal"
      :enable="!applyUpdatesIsActive"
      @hide="isShownAutomaticUpdatesModal = false"
      @completed="onAutomaticUpdatesChanged"
    />
    <DiscoverAppModal
      :isShown="discoverAppModal.isShown"
      :app="discoverAppModal.app"
      :forges="catalog.forges"
      :initialForgeId="discoverAppModal.initialForgeId"
      :fromDeepLink="discoverAppModal.fromDeepLink"
      @close="discoverAppModal.isShown = false"
      @install="onDiscoverInstall"
      @openInstalled="goToInstalledFromDiscover"
    />
    <DiscoverInstallModal
      :isShown="discoverInstallModal.isShown"
      :app="discoverInstallModal.app"
      :variant="discoverInstallModal.variant"
      :forge="discoverInstallModal.forge"
      @close="discoverInstallModal.isShown = false"
      @readyToInstall="onDiscoverReadyToInstall"
    />
  </div>
</template>

<script>
import AppList from "@/components/software-center/AppList";
import DiscoverAppList from "@/components/software-center/DiscoverAppList.vue";
import DiscoverAppModal from "@/components/software-center/DiscoverAppModal.vue";
import DiscoverInstallModal from "@/components/software-center/DiscoverInstallModal.vue";
import TaskEventsMixin from "@/mixins/taskEvents";
import to from "await-to-js";
import InstallAppModal from "@/components/software-center/InstallAppModal";
import AutomaticUpdatesModal from "@/components/software-center/AutomaticUpdatesModal";
import PauseOutline20 from "@carbon/icons-vue/es/pause--outline/20";
import PlayOutline20 from "@carbon/icons-vue/es/play--outline/20";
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
  name: "SoftwareCenter",
  components: {
    AppList,
    DiscoverAppList,
    DiscoverAppModal,
    DiscoverInstallModal,
    InstallAppModal,
    AutomaticUpdatesModal,
  },
  mixins: [
    IconService,
    QueryParamService,
    UtilService,
    TaskService,
    LottieService,
    PageTitleService,
    TaskEventsMixin,
  ],
  pageTitle() {
    return this.$t("software_center.title");
  },
  data() {
    return {
      // you have 10 seconds to cancel "Update core" and "Update all apps"
      UPDATE_DELAY: 10000,
      q: {
        search: "",
        view: "all",
      },
      minCharsForSearch: 1,
      maxResults: 50,
      searchFields: ["name", "description", "categories"],
      searchResults: [],
      modules: [],
      appUpdates: [],
      coreModules: [],
      repositories: [],
      updateAllAppsTimeout: 0,
      updateCoreTimeout: 0,
      isShownInstallModal: false,
      appToInstall: null,
      installModalInitialRepository: "",
      isCoreUpdateAvailable: false,
      coreApp: null,
      applyUpdatesIsActive: false,
      subscriptionIsActive: false,
      isShownAutomaticUpdatesModal: false,
      PauseOutline20,
      PlayOutline20,
      catalogLoaded: false,
      catalog: {
        enabled: true,
        url: "",
        subscriptionIsActive: false,
        fetchError: "",
        forges: [],
        apps: [],
      },
      discoverAppModal: {
        isShown: false,
        app: null,
        initialForgeId: "",
        fromDeepLink: false,
      },
      discoverInstallModal: {
        isShown: false,
        app: null,
        variant: null,
        forge: null,
      },
      pendingInstallSource: "",
      pendingInstallRepository: "",
      pendingDeepLink: null,
      latestListModulesEventId: "",
      discoverNotice: null,
      loading: {
        listModules: true,
        cleanRepositoriesCache: false,
        listCoreModules: true,
        listCatalog: false,
        enableCatalog: false,
      },
      error: {
        listModules: "",
        cleanRepositoriesCache: "",
        listCoreModules: "",
        updateCore: "",
        updateModules: "",
        listCatalog: "",
      },
    };
  },
  computed: {
    ...mapState(["isUpdateInProgress"]),
    csbAllSelected() {
      return this.q.view === "all";
    },
    csbInstalledSelected() {
      return this.q.view === "installed";
    },
    csbUpdatesSelected() {
      return this.q.view === "updates";
    },
    csbDiscoverSelected() {
      return this.q.view === "discover";
    },
    communitySearchMatches() {
      const q = (this.q.search || "").trim().toLowerCase();
      if (
        q.length < 2 ||
        !this.catalog.enabled ||
        this.catalog.fetchError ||
        !this.catalog.apps.length
      ) {
        return [];
      }
      const localSources = new Set(this.modules.map((m) => m.source));
      return this.catalog.apps.filter((app) => {
        const variants = app.variants || [];
        const hasStableNonLocal = variants.some(
          (v) => Boolean(v.stable) && !localSources.has(v.source)
        );
        if (!hasStableNonLocal) {
          return false;
        }
        if (app.id.toLowerCase().includes(q)) {
          return true;
        }
        if ((app.categories || []).some((c) => c.toLowerCase().includes(q))) {
          return true;
        }
        return variants.some((v) => {
          const desc = v.description
            ? Object.values(v.description).join(" ")
            : "";
          return (
            (v.name || "").toLowerCase().includes(q) ||
            (v.developer || "").toLowerCase().includes(q) ||
            desc.toLowerCase().includes(q) ||
            (v.forges || []).some((f) => f.toLowerCase().includes(q))
          );
        });
      });
    },
    loadingUpdates() {
      return this.loading.listModules || this.loading.listCoreModules;
    },
    updatesNotificationDescription() {
      if (this.isCoreUpdateAvailable && this.appUpdates.length) {
        return this.$tc(
          "software_center.core_and_app_updates_available",
          this.appUpdates.length,
          { numUpdates: this.appUpdates.length }
        );
      }
      if (this.isCoreUpdateAvailable) {
        return this.$t("software_center.core_updates_available_description");
      }
      return this.$tc(
        "software_center.you_have_updates",
        this.appUpdates.length,
        { numUpdates: this.appUpdates.length }
      );
    },
    installedModules() {
      return this.modules.filter((app) => {
        return app.installed.length;
      });
    },
    numInstancesToUpdate() {
      let numInstancesToUpdate = 0;

      for (const appToUpdate of this.appUpdates) {
        const instancesToUpdate = appToUpdate.updates.filter(
          (update) => update.update
        );
        numInstancesToUpdate += instancesToUpdate.length;
      }
      return numInstancesToUpdate;
    },
    testingRepositories() {
      return this.repositories
        .filter((repository) => repository.testing)
        .map((repository) => repository.name);
    },
    updatesAreDisabledForMigration() {
      return this.modules.some(
        (m) => m["disabled_updates_reason"] == "ns7_migration"
      );
    },
  },
  watch: {
    modules() {
      // perform search again when modules are updated
      if (this.q.view === "search" && this.q.search) {
        this.searchApp(this.q.search);
      }
    },
  },
  beforeRouteEnter(to, from, next) {
    next((vm) => {
      vm.watchQueryData(vm);
      vm.queryParamsToDataForCore(vm, to.query);
      vm.handleRouteQuery(to.query);
    });
  },
  beforeRouteUpdate(to, from, next) {
    this.queryParamsToDataForCore(this, to.query);
    this.handleRouteQuery(to.query);
    next();
  },
  created() {
    this.listModules();
    this.listRepositories();
  },
  methods: {
    ...mapActions(["setUpdateInProgressInStore"]),
    async listModules() {
      this.loading.listModules = true;
      this.error.listModules = "";
      const taskAction = "list-modules";
      const eventId = this.getUuid();
      this.latestListModulesEventId = eventId;

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        completed: (taskContext, taskResult) => {
          if (eventId !== this.latestListModulesEventId) {
            return;
          }
          this.listModulesCompleted(taskContext, taskResult);
        },
        aborted: (taskResult) => {
          if (eventId !== this.latestListModulesEventId) {
            return;
          }
          this.listModulesAborted(taskResult);
        },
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
      const err = res[0];

      if (err) {
        cleanup();
        console.error(`error creating task ${taskAction}`, err);
        this.error.listModules = this.getErrorMessage(err);
        this.loading.listModules = false;
        this.pendingInstallSource = "";
        this.pendingInstallRepository = "";
        return;
      }
    },
    listModulesAborted(taskResult) {
      console.error("list-modules aborted", taskResult);
      // the cluster-wide automatic updates flags travel with this output
      this.loading.listModules = false;
      this.loading.listCoreModules = false;
      this.pendingInstallSource = "";
      this.pendingInstallRepository = "";
      this.error.listModules = this.$t("error.generic_error");
    },
    // List repositories to show the warning inline message in case some of them have testing switch turned on
    async listRepositories() {
      const taskAction = "list-repositories";

      this.$root.$once(
        taskAction + "-completed",
        this.listRepositoriesCompleted
      );

      await to(
        this.createClusterTask({
          action: taskAction,
          extra: {
            isNotificationHidden: true,
          },
        })
      );
    },
    listRepositoriesCompleted(taskContext, taskResult) {
      this.repositories = taskResult.output;
    },
    listModulesCompleted(taskContext, taskResult) {
      this.loading.listModules = false;
      let modules = taskResult.output;
      modules.sort(this.sortByProperty("name"));
      let appUpdates = [];

      for (const module of modules) {
        const hasStableUpdate = module.updates.some((update) => update.update);

        if (hasStableUpdate) {
          appUpdates.push(module);
        }

        // sort installed instances
        module.installed.sort(this.sortModuleInstances());
      }
      this.appUpdates = appUpdates;
      this.modules = modules;

      // cluster-wide automatic updates flags are repeated on every module
      if (modules.length) {
        this.applyUpdatesIsActive = !!modules[0].apply_updates_is_active;
        this.subscriptionIsActive = !!modules[0].subscription_is_active;
      }
      if (this.pendingInstallSource) {
        const targetSource = this.pendingInstallSource;
        const targetRepo = this.pendingInstallRepository;
        this.pendingInstallSource = "";
        this.pendingInstallRepository = "";
        const matched = modules.find((m) => m.source === targetSource);
        if (matched) {
          this.handoffToInstallModal(matched, targetRepo);
        } else {
          this.discoverNotice = {
            title: this.$t("software_center.discover_no_installable_version"),
            description: targetSource,
          };
        }
      }
      this.listCoreModules();
    },
    async listCoreModules() {
      this.error.listCoreModules = "";
      this.loading.listCoreModules = true;
      const taskAction = "list-core-modules";
      const eventId = this.getUuid();

      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.listCoreModulesAborted
      );

      // register to task completion
      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.listCoreModulesCompleted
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
        this.error.listCoreModules = this.getErrorMessage(err);
        this.loading.listCoreModules = false;
        return;
      }
    },
    listCoreModulesAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.listCoreModules = this.$t("error.generic_error");
      this.loading.listCoreModules = false;
    },
    listCoreModulesCompleted(taskContext, taskResult) {
      const coreModules = taskResult.output;
      let isCoreUpdateAvailable = false;

      this.coreApp = {
        id: "core",
        name: this.$t("software_center.core_app_name", {
          productName: this.$root.config.PRODUCT_NAME,
        }),
        description: {
          en: this.$t("software_center.core_app_description", {
            productName: this.$root.config.PRODUCT_NAME,
          }),
        },
        installed: coreModules,
      };

      // check for core updates

      for (const coreApp of coreModules) {
        for (const coreInstance of coreApp.instances) {
          if (coreInstance.update) {
            isCoreUpdateAvailable = true;
          }
        }
      }

      if (isCoreUpdateAvailable) {
        this.isCoreUpdateAvailable = true;
      } else {
        this.isCoreUpdateAvailable = false;
      }
      this.coreModules = coreModules;
      this.loading.listCoreModules = false;
    },
    searchApp(query) {
      // keep search scoped inside Discover when the Discover tab is active
      if (this.q.view === "discover") {
        this.ensureCatalogLoaded();
        return;
      }

      // clean query
      const cleanRegex = /[^a-zA-Z0-9]/g;
      const queryText = query.replace(cleanRegex, "");

      // empty search
      if (queryText.length == 0) {
        this.q.view = "all";
        return;
      }

      if (queryText.length < this.minCharsForSearch) {
        this.searchResults = this.modules;
        return;
      }

      // show search results
      this.q.view = "search";

      // lazy-load community catalog for unified global search results
      if (queryText.length >= 2) {
        this.ensureCatalogLoaded();
      }

      // search
      this.searchResults = this.modules.filter((app) => {
        // compare query text with search fields of apps
        return this.searchFields.some((searchField) => {
          if (app[searchField]) {
            if (searchField === "description") {
              const langCode = this.$root.$i18n.locale;
              let appDescription = app.description[langCode];

              if (!appDescription) {
                // fallback to english
                appDescription = app.description.en;
              }

              return new RegExp(queryText, "i").test(
                appDescription.replace(cleanRegex, "")
              );
            } else if (searchField === "categories") {
              return app.categories.some((category) => {
                return new RegExp(queryText, "i").test(
                  category.replace(cleanRegex, "")
                );
              });
            } else {
              // standard string search field
              return new RegExp(queryText, "i").test(
                app[searchField].replace(cleanRegex, "")
              );
            }
          } else {
            return false;
          }
        });
      }, this);

      if (this.searchResults.length) {
        // limit maximum number of apps
        if (this.searchResults.length > this.maxResults) {
          this.searchResults = this.searchResults.slice(0, this.maxResults);
        }
      }
    },
    contentSwitcherSelected(value) {
      if (value !== this.q.view) {
        this.q.search = "";
        this.q.view = value;
      }
      if (value === "discover") {
        this.ensureCatalogLoaded();
      }
    },
    isAccountProviderApp(app) {
      if (!app) {
        return false;
      }
      const versionLists = [];
      if (Array.isArray(app.versions)) {
        versionLists.push(app.versions);
      }
      if (Array.isArray(app.repositories)) {
        for (const repo of app.repositories) {
          if (repo && Array.isArray(repo.versions)) {
            versionLists.push(repo.versions);
          }
        }
      }
      return versionLists.some((versions) =>
        versions.some(
          (v) =>
            v &&
            v.labels &&
            v.labels["org.nethserver.flags"] &&
            v.labels["org.nethserver.flags"].includes("account_provider")
        )
      );
    },
    handoffToInstallModal(localModule, initialRepo = "") {
      if (this.isAccountProviderApp(localModule)) {
        this.discoverNotice = {
          title: localModule.name,
          description: this.$t(
            "software_center.discover_account_provider_redirect"
          ),
          actionLabel: this.$t("domains.title"),
          route: "/domains",
        };
        return;
      }
      const hasAnyVersion =
        (Array.isArray(localModule.versions) &&
          localModule.versions.length > 0) ||
        (Array.isArray(localModule.repositories) &&
          localModule.repositories.some(
            (r) => Array.isArray(r.versions) && r.versions.length > 0
          ));
      if (!hasAnyVersion) {
        this.discoverNotice = {
          title: this.$t("software_center.discover_no_installable_version"),
          description:
            (localModule.no_version_reason &&
              localModule.no_version_reason.message &&
              this.$te(
                "software_center.no_version_reason." +
                  localModule.no_version_reason.message
              ) &&
              this.$t(
                "software_center.no_version_reason." +
                  localModule.no_version_reason.message,
                localModule.no_version_reason.params || {}
              )) ||
            localModule.name,
        };
        return;
      }
      this.openInstallModal(localModule, initialRepo);
    },
    onDiscoverNoticeAction() {
      if (this.discoverNotice && this.discoverNotice.route) {
        const target = this.discoverNotice.route;
        this.discoverNotice = null;
        this.$router.push(target);
      }
    },
    handleRouteQuery(query) {
      if (!query) {
        return;
      }
      if (query.app) {
        this.pendingDeepLink = {
          app: String(query.app),
          forge: query.forge ? String(query.forge) : "",
        };
        this.q.view = "discover";
        this.ensureCatalogLoaded();
        if (this.catalogLoaded) {
          this.consumePendingDeepLink();
        }
      } else if (query.view === "discover") {
        this.ensureCatalogLoaded();
      }
    },
    ensureCatalogLoaded() {
      if (!this.catalogLoaded && !this.loading.listCatalog) {
        this.listCatalog(false);
      }
    },
    async listCatalog(forceRefresh = false) {
      this.loading.listCatalog = true;
      this.error.listCatalog = "";
      const taskAction = "list-catalog";
      const eventId = this.getUuid();

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: () => {
          this.loading.listCatalog = false;
          this.error.listCatalog = this.$t("error.generic_error");
        },
        completed: (taskContext, taskResult) => {
          const out = taskResult.output || {};
          this.catalog.enabled = Boolean(out.enabled);
          this.catalog.url = out.url || "";
          this.catalog.subscriptionIsActive = Boolean(
            out.subscription_is_active
          );
          this.catalog.fetchError = out.fetch_error || "";
          this.catalog.forges = out.forges || [];
          this.catalog.apps = out.apps || [];
          this.catalogLoaded = true;
          this.loading.listCatalog = false;
          this.consumePendingDeepLink();
        },
      });

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {
            force_refresh: Boolean(forceRefresh),
          },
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
    consumePendingDeepLink() {
      if (!this.pendingDeepLink || !this.catalogLoaded) {
        return;
      }
      // keep pendingDeepLink until the admin opts in so enabling inline opens the app
      if (!this.catalog.enabled || this.catalog.fetchError) {
        return;
      }
      const dl = this.pendingDeepLink;
      this.pendingDeepLink = null;
      const needle = dl.app.toLowerCase();
      const matched = this.catalog.apps.find(
        (a) => a.id.toLowerCase() === needle
      );
      if (matched) {
        this.openDiscoverAppModal(matched, {
          initialForgeId: dl.forge,
          fromDeepLink: true,
        });
      } else {
        this.discoverNotice = {
          title: this.$t("software_center.discover_deeplink_not_found", {
            app: dl.app,
          }),
          description: "",
        };
      }
    },
    async enableCatalogInline() {
      this.loading.enableCatalog = true;
      this.error.listCatalog = "";
      const taskAction = "set-app-catalog";
      const eventId = this.getUuid();

      const cleanup = this.registerTaskListeners(taskAction, eventId, {
        aborted: () => {
          this.loading.enableCatalog = false;
          this.error.listCatalog = this.$t("error.generic_error");
        },
        validationFailed: () => {
          this.loading.enableCatalog = false;
          this.error.listCatalog = this.$t("error.generic_error");
        },
        completed: () => {
          this.loading.enableCatalog = false;
          this.listCatalog(true);
        },
      });

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {
            enabled: true,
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
        this.loading.enableCatalog = false;
        this.error.listCatalog = this.getErrorMessage(res[0]);
      }
    },
    openDiscoverAppModal(app, options = {}) {
      this.discoverNotice = null;
      this.discoverAppModal = {
        isShown: true,
        app,
        initialForgeId: options.initialForgeId || "",
        fromDeepLink: Boolean(options.fromDeepLink),
      };
    },
    onDiscoverInstall({ app, variant }) {
      this.discoverAppModal.isShown = false;
      this.discoverNotice = null;
      const forgeId = (variant.forges && variant.forges[0]) || "";
      const forge = this.catalog.forges.find((f) => f.id === forgeId) || null;
      const forgeReady = Boolean(
        forge && forge.enabled && (!variant.testing_only || forge.testing)
      );

      if (forgeReady) {
        const localModule = this.modules.find(
          (m) => m.source === variant.source
        );
        if (localModule) {
          this.handoffToInstallModal(localModule, forge.local_name || "");
          return;
        }
        this.pendingInstallSource = variant.source;
        this.pendingInstallRepository = forge.local_name || "";
        this.cleanRepositoriesCache();
        return;
      }

      if (forge) {
        this.discoverInstallModal = {
          isShown: true,
          app,
          variant,
          forge,
        };
      }
    },
    onDiscoverReadyToInstall({ variant, repository }) {
      this.discoverInstallModal.isShown = false;
      this.pendingInstallSource = variant.source;
      this.pendingInstallRepository = repository || "";
      this.listRepositories();
      this.listModules();
      this.listCatalog(false);
    },
    onInstallationCompleted() {
      this.listModules();
      if (this.catalogLoaded) {
        this.listCatalog(false);
      }
    },
    openCommunitySearchInDiscover() {
      this.q.view = "discover";
      this.ensureCatalogLoaded();
    },
    goToInstalledFromDiscover(app) {
      this.discoverAppModal.isShown = false;
      const local = this.modules.find(
        (m) =>
          (app.variants || []).some((v) => v.source === m.source) &&
          m.installed &&
          m.installed.length
      );
      if (local) {
        this.$router.push({
          name: "SoftwareCenterAppInstances",
          params: { appName: local.name },
          query: local.source ? { source: local.source } : {},
        });
      } else {
        this.q.view = "installed";
      }
    },
    goToUpdates() {
      this.$router.replace("/software-center?view=updates");
    },
    goToSettingsSoftwareRepositories() {
      this.$router.push("/settings/software-repository");
    },
    willUpdateAllApps() {
      this.error.updateModules = "";
      this.updateAllAppsTimeout = setTimeout(() => {
        this.updateModules();
        this.updateAllAppsTimeout = 0;
      }, this.UPDATE_DELAY);
    },
    cancelUpdateAllApps() {
      clearTimeout(this.updateAllAppsTimeout);
      this.updateAllAppsTimeout = 0;
    },
    async updateModules() {
      this.error.updateModules = "";
      this.setUpdateInProgressInStore(true);
      const taskAction = "update-modules";
      const eventId = this.getUuid();
      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.updateModulesAborted
      );

      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.updateModulesCompleted
      );

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data: {},
          extra: {
            title: this.$t("software_center.update_all_apps"),
            description: this.$tc(
              "software_center.updating_n_instances_c",
              this.numInstancesToUpdate,
              {
                num: this.numInstancesToUpdate,
              }
            ),
            eventId,
            numInstances: this.numInstancesToUpdate,
            completion: {
              i18nString: "software_center.num_instances_updated",
              extraTextParams: ["numInstances"],
            },
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.updateModules = this.getErrorMessage(err);
        this.setUpdateInProgressInStore(false);
        return;
      }
    },
    updateModulesAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.setUpdateInProgressInStore(false);
    },
    updateModulesCompleted() {
      this.setUpdateInProgressInStore(false);
      this.listModules();
    },
    openInstallModal(app, initialRepo = "") {
      this.appToInstall = app;
      this.installModalInitialRepository = initialRepo || "";
      this.isShownInstallModal = true;
    },
    closeInstallModal() {
      this.isShownInstallModal = false;
      this.installModalInitialRepository = "";
    },
    async cleanRepositoriesCache() {
      this.loading.cleanRepositoriesCache = true;
      this.error.cleanRepositoriesCache = "";
      const taskAction = "clean-repositories-cache";

      // register to task error
      this.$root.$off(taskAction + "-aborted");
      this.$root.$once(
        taskAction + "-aborted",
        this.cleanRepositoriesCacheAborted
      );

      // register to task completion
      this.$root.$off(taskAction + "-completed");
      this.$root.$once(
        taskAction + "-completed",
        this.cleanRepositoriesCacheCompleted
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
        this.loading.cleanRepositoriesCache = false;
        this.error.cleanRepositoriesCache = this.getErrorMessage(err);
        return;
      }
    },
    cleanRepositoriesCacheAborted(taskResult, taskContext) {
      this.loading.cleanRepositoriesCache = false;
      this.pendingInstallSource = "";
      this.pendingInstallRepository = "";
      console.error(`${taskContext.action} aborted`, taskResult);
    },
    cleanRepositoriesCacheCompleted() {
      this.loading.cleanRepositoriesCache = false;
      this.listModules();
      if (this.catalogLoaded) {
        this.listCatalog(true);
      }
    },
    showSoftwareCenterCoreApps() {
      this.$router.push("/software-center/core-apps");
    },
    toggleAutomaticUpdates() {
      this.isShownAutomaticUpdatesModal = true;
    },
    onAutomaticUpdatesChanged(enable) {
      // apply the reported value instead of re-listing the whole catalogue
      this.applyUpdatesIsActive = enable;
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

.discover-empty-actions {
  display: flex;
  justify-content: center;
  gap: $spacing-03;
  flex-wrap: wrap;
}

.community-search-section {
  margin-top: $spacing-07;
  padding-top: $spacing-05;
  border-top: 1px solid $ui-03;
}

.community-search-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: $spacing-03;
  margin-bottom: $spacing-03;
}
</style>
