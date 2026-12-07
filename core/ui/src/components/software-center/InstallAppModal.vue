<!--
  Copyright (C) 2023 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <NsWizard
    size="default"
    :visible="isShown"
    @modal-hidden="onModalHidden"
    @modal-shown="onModalShown"
    class="no-pad-modal"
    :cancelLabel="$t('common.cancel')"
    :previousLabel="$t('common.previous')"
    :nextLabel="
      isLastStep || shouldShowInstallLabel
        ? $t('software_center.install')
        : $t('common.next')
    "
    :isPreviousDisabled="isFirstStep || isLoading"
    @previousStep="previousStep"
    @nextStep="nextStep"
    @cancel="onModalHidden"
    :isNextDisabled="isNextButtonDisabled"
    :isPreviousShown="hasAdditionalStorageAvailable"
    :isLastStep="isLastStep"
  >
    <template slot="title">{{
      app ? $t("software_center.app_installation", { app: app.name }) : ""
    }}</template>

    <template v-if="app" slot="content">
      <cv-form @submit.prevent="nextStep">
        <template v-if="step == 'node'">
          <!-- warning for rootfull app -->
          <NsInlineNotification
            v-if="effectiveRootfull && effectiveCertLevel < 3"
            kind="warning"
            :title="$t('software_center.rootfull_app_warning_title')"
            :description="
              $t('software_center.rootfull_app_warning_description', {
                appName: app.name,
              })
            "
            :showCloseButton="false"
          />
          <!-- repository, subversion, and update track selection -->
          <div class="install-options mg-bottom-md">
            <cv-select
              v-if="availableRepositories.length > 1"
              :label="$t('software_center.install_repository')"
              :helper-text="$t('software_center.install_repository_helper')"
              v-model="selectedRepoName"
              :disabled="isLoading"
              class="mg-bottom-sm"
            >
              <cv-select-option
                v-for="repo in availableRepositories"
                :key="repo.name"
                :value="repo.name"
              >
                {{ formatRepoOption(repo) }}
              </cv-select-option>
            </cv-select>
            <cv-select
              v-if="availableVersions.length > 1"
              :label="$t('software_center.install_version')"
              :helper-text="$t('software_center.install_version_helper')"
              v-model="selectedVersionTag"
              :disabled="isLoading"
              class="mg-bottom-sm"
            >
              <cv-select-option
                v-for="(ver, idx) in availableVersions"
                :key="ver.tag"
                :value="ver.tag"
              >
                {{ formatVersionOption(ver, idx) }}
              </cv-select-option>
            </cv-select>
            <cv-select
              v-if="parsedSelectedVersion"
              :label="$t('software_center.version_track_label')"
              :helper-text="$t('software_center.version_track_helper')"
              v-model="selectedTrackMode"
              :disabled="isLoading"
            >
              <cv-select-option value="latest">{{
                $t("software_center.version_track_latest")
              }}</cv-select-option>
              <cv-select-option value="major">
                {{
                  $t("software_center.version_track_major", {
                    track: `${parsedSelectedVersion.major}.x`,
                  })
                }}
              </cv-select-option>
              <cv-select-option value="minor">
                {{
                  $t("software_center.version_track_minor", {
                    track: `${parsedSelectedVersion.major}.${parsedSelectedVersion.minor}.x`,
                  })
                }}
              </cv-select-option>
              <cv-select-option value="pin">
                {{
                  $t("software_center.version_track_pin", {
                    version: appVersion,
                  })
                }}
              </cv-select-option>
            </cv-select>
          </div>
          <!-- node selection -->
          <div v-if="clusterNodesCount > 1">
            {{
              $t("software_center.choose_node_for_installation", {
                app: app.name,
                version: appVersion,
              })
            }}
          </div>
          <div v-else>
            {{
              $t("software_center.installation_node_for_app", {
                app: app.name,
                version: appVersion,
              })
            }}
          </div>
          <NsInlineNotification
            v-if="error.getClusterStatus"
            kind="error"
            :title="$t('action.get-cluster-status')"
            :description="error.getClusterStatus"
            :showCloseButton="false"
          />
          <NsInlineNotification
            v-if="error.nodesList"
            kind="error"
            :title="$t('action.list-nodes')"
            :description="error.nodesList"
            :showCloseButton="false"
          />
          <NsInlineNotification
            v-if="error.listMountPoints"
            kind="error"
            :title="$t('action.list-mountpoints')"
            :description="error.listMountPoints"
            :showCloseButton="false"
          />
          <NsInlineNotification
            v-if="clusterNodesCount == disabledNodes.length && !isLoading"
            kind="info"
            :title="$t('software_center.no_node_eligible_for_app_installation')"
            :showCloseButton="false"
          />
          <NodeSelector
            @selectNode="onSelectNode"
            :disabledNodes="disabledNodes"
            :nodesWithAdditionalStorage="nodesWithAdditionalStorage"
            :nodesDefaultDiskInfo="nodesDefaultDiskInfo"
            :loading="isLoading"
            class="mg-top-lg"
          >
            <template v-for="(nodeInfoMessage, nodeId) in nodesInfo">
              <template :slot="`node-${nodeId}`">
                {{ nodeInfoMessage }}
              </template>
            </template>
          </NodeSelector>
          <!-- terms and conditions -->
          <NsCheckbox
            v-if="app.docs.terms_url"
            v-model="agreeTerms"
            value="checkTerms"
          >
            <template slot="label">
              <i18n
                path="software_center.agree_terms_before_install"
                tag="span"
              >
                <template v-slot:appName>
                  {{ app.name }}
                </template>
                <template v-slot:terms>
                  <cv-link
                    :href="app.docs.terms_url"
                    target="_blank"
                    rel="noreferrer"
                    class="inline"
                  >
                    {{ $t("common.terms_and_conditions") }}
                  </cv-link>
                </template>
              </i18n>
            </template>
          </NsCheckbox>
        </template>
        <template v-else-if="step == 'volumes' && selectedNode">
          <div>
            {{
              $t("software_center.select_node_volume_for_installation", {
                node: this.getNodeLabel(selectedNode) || "",
              })
            }}. {{ $t("software_center.other_files_remain_on_default_volume") }}
          </div>
          <!-- additional volumes -->
          <AdditionalVolumesSelector
            @selectVolume="onSelectVolume"
            :volumes="additionalVolumes"
            :light="true"
            class="mg-top-lg"
          />
        </template>
        <!-- add-module error -->
        <NsInlineNotification
          v-if="error.addModule"
          kind="error"
          :title="$t('action.add-module')"
          :description="error.addModule"
          :showCloseButton="false"
        />
      </cv-form>
    </template>
  </NsWizard>
</template>

<script>
import { UtilService, TaskService, IconService } from "@nethserver/ns8-ui-lib";
import to from "await-to-js";
import NotificationService from "@/mixins/notification";
import NodeSelector from "@/components/nodes/NodeSelector";
import AdditionalVolumesSelector from "@/components/software-center/AdditionalVolumesSelector.vue";
import {
  buildTrackFromMode,
  compareSemver,
  parseSemverTag,
} from "@/utils/versionTrack";
import { mapState } from "vuex";

export default {
  name: "InstallAppModal",
  components: { NodeSelector, AdditionalVolumesSelector },
  mixins: [UtilService, TaskService, IconService, NotificationService],
  props: {
    isShown: Boolean,
    app: { type: [Object, null] },
    initialRepository: { type: String, default: "" },
  },
  data() {
    return {
      selectedNode: null,
      selectedRepoName: "",
      selectedVersionTag: "",
      selectedTrackMode: "latest",
      agreeTerms: false,
      step: "node",
      steps: ["node", "volumes"],
      loading: {
        getClusterStatus: true,
        nodesList: true,
      },
      clusterStatus: [],
      nodesList: [],
      selectedVolume: {},
      nodesDefaultDiskInfo: {},
      nodesAdditionalDiskInfo: {},
      error: {
        addModule: "",
        getClusterStatus: "",
        nodesList: "",
        listMountPoints: "",
      },
    };
  },
  computed: {
    ...mapState(["clusterNodes"]),
    isLoading() {
      return this.loading.getClusterStatus || this.loading.nodesList;
    },
    clusterNodesCount() {
      return this.clusterNodes.length;
    },
    stepIndex() {
      return this.steps.indexOf(this.step);
    },
    isFirstStep() {
      return this.stepIndex == 0;
    },
    isLastStep() {
      if (this.step == "node" && this.selectedNode) {
        // If volumes step will be skipped, current step is the last step
        if (
          !this.nodesWithAdditionalStorage.includes(this.selectedNode.id) ||
          this.appVolumes.length === 0
        ) {
          return true;
        }
      }
      return this.stepIndex == this.steps.length - 1;
    },
    shouldShowInstallLabel() {
      return (
        this.step == "node" &&
        this.selectedNode &&
        (!this.nodesWithAdditionalStorage.includes(this.selectedNode.id) ||
          this.appVolumes.length === 0)
      );
    },
    isNextButtonDisabled() {
      if (this.step == "node") {
        return (
          this.isLoading ||
          !this.selectedVersionObj ||
          !this.selectedNode ||
          this.disabledNodes.includes(this.selectedNode.id) ||
          this.clusterNodesCount == this.disabledNodes.length ||
          (this.app && this.app.docs.terms_url && !this.agreeTerms)
        );
      } else if (this.step == "volumes") {
        return (
          !this.selectedNode ||
          !this.selectedVolume ||
          Object.keys(this.selectedVolume).length === 0
        );
      }
      return false;
    },
    firstNodeLabel() {
      if (this.clusterNodesCount && this.clusterNodes[0]) {
        if (this.clusterNodes[0].ui_name) {
          return `${this.clusterNodes[0].ui_name} (${this.$t("common.node")} ${
            this.clusterNodes[0].id
          })`;
        } else {
          return `${this.$t("common.node")} ${this.clusterNodes[0].id}`;
        }
      } else {
        return "";
      }
    },
    availableRepositories() {
      if (!this.app) {
        return [];
      }
      if (
        Array.isArray(this.app.repositories) &&
        this.app.repositories.length
      ) {
        const withVersions = this.app.repositories.filter(
          (r) => Array.isArray(r.versions) && r.versions.length > 0
        );
        return withVersions.length ? withVersions : this.app.repositories;
      }
      if (this.app.repository && this.app.repository !== "__local__") {
        return [
          {
            name: this.app.repository,
            priority: this.app.priority,
            testing: false,
            certification_level: this.app.certification_level,
            rootfull: this.app.rootfull,
            versions: this.app.versions || [],
          },
        ];
      }
      return [];
    },
    activeRepoOffer() {
      if (!this.availableRepositories.length) {
        return null;
      }
      return (
        this.availableRepositories.find(
          (r) => r.name === this.selectedRepoName
        ) || this.availableRepositories[0]
      );
    },
    availableVersions() {
      if (
        this.activeRepoOffer &&
        Array.isArray(this.activeRepoOffer.versions)
      ) {
        return this.activeRepoOffer.versions;
      }
      return (this.app && this.app.versions) || [];
    },
    selectedVersionObj() {
      if (!this.availableVersions.length) {
        return null;
      }
      return (
        this.availableVersions.find((v) => v.tag === this.selectedVersionTag) ||
        this.availableVersions[0]
      );
    },
    effectiveCertLevel() {
      if (
        this.activeRepoOffer &&
        typeof this.activeRepoOffer.certification_level === "number"
      ) {
        return this.activeRepoOffer.certification_level;
      }
      return this.app ? this.app.certification_level : 0;
    },
    effectiveRootfull() {
      if (
        this.selectedVersionObj &&
        this.selectedVersionObj.labels &&
        typeof this.selectedVersionObj.labels["org.nethserver.rootfull"] !==
          "undefined"
      ) {
        return (
          this.selectedVersionObj.labels["org.nethserver.rootfull"] === "1"
        );
      }
      if (this.activeRepoOffer) {
        return Boolean(this.activeRepoOffer.rootfull);
      }
      return Boolean(this.app && this.app.rootfull);
    },
    appVersion() {
      if (this.selectedVersionObj) {
        return this.selectedVersionObj.tag;
      } else {
        return "-"; // this value is never sent. It would fail the backend validation
      }
    },
    parsedSelectedVersion() {
      return parseSemverTag(this.appVersion);
    },
    effectiveVersionTrack() {
      return buildTrackFromMode(this.selectedTrackMode, this.appVersion);
    },
    effectiveInstallDestinations() {
      if (!this.app || !Array.isArray(this.app.install_destinations)) {
        return [];
      }
      const labels =
        (this.selectedVersionObj && this.selectedVersionObj.labels) || null;
      if (!labels) {
        return this.app.install_destinations;
      }
      const rawMax = labels["org.nethserver.max-per-node"];
      const parsedMax =
        rawMax !== undefined && rawMax !== null && /^\d+$/.test(String(rawMax))
          ? parseInt(String(rawMax), 10)
          : 9999;
      const minCoreStr = labels["org.nethserver.min-core"] || "";
      const parsedMinCore = parseSemverTag(minCoreStr);

      return this.app.install_destinations.map((nodeInfo) => {
        const instances = nodeInfo.instances || 0;
        if (instances >= parsedMax) {
          return {
            ...nodeInfo,
            eligible: false,
            reject_reason: {
              message: "max_per_node_limit",
              parameter: String(parsedMax),
            },
          };
        }
        if (parsedMinCore && nodeInfo.core_version) {
          const nodeCore = parseSemverTag(nodeInfo.core_version);
          if (nodeCore && compareSemver(nodeCore, parsedMinCore) < 0) {
            return {
              ...nodeInfo,
              eligible: false,
              reject_reason: {
                message: "min_core_requirement",
                parameter: minCoreStr,
              },
            };
          }
        }
        return {
          ...nodeInfo,
          eligible: true,
          reject_reason: null,
        };
      });
    },
    canInstallOnSingleNode() {
      if (!this.clusterNodes.length) {
        return false;
      }
      const installDestination = this.effectiveInstallDestinations.find(
        (nodeInfo) => nodeInfo.node_id == this.clusterNodes[0].id
      );
      return Boolean(installDestination && installDestination.eligible);
    },
    nodesInfo() {
      const nodesInfo = {};

      if (this.app) {
        for (const nodeInfo of this.effectiveInstallDestinations) {
          if (!nodeInfo.eligible) {
            // show reason why node is not eligible
            const rejectReason = nodeInfo.reject_reason;

            if (rejectReason.message === "max_per_node_limit") {
              const numMaxInstances = rejectReason.parameter;
              nodesInfo[nodeInfo.node_id] = this.$tc(
                `software_center.reason_${rejectReason.message}`,
                numMaxInstances,
                { param: numMaxInstances }
              );
            } else {
              nodesInfo[nodeInfo.node_id] = this.$t(
                `software_center.reason_${rejectReason.message}`,
                { param: rejectReason.parameter }
              );
            }
          } else if (nodeInfo.instances) {
            // show number of instances installed
            nodesInfo[nodeInfo.node_id] = this.$tc(
              "software_center.num_instances_installed",
              nodeInfo.instances,
              { num: nodeInfo.instances }
            );
          }
        }
        // Add offline nodes message
        for (const node of this.clusterStatus) {
          if (!node.online) {
            nodesInfo[node.id] = this.$t("software_center.node_offline");
          }
        }
      }
      return nodesInfo;
    },
    disabledNodes() {
      // Get non-eligible nodes from effectiveInstallDestinations
      const nonEligibleNodeIds = this.effectiveInstallDestinations
        .filter((nodeInfo) => !nodeInfo.eligible)
        .map((nodeInfo) => nodeInfo.node_id);
      // Get offline nodes from clusterStatus
      const offlineNodeIds = this.clusterStatus
        .filter((node) => !node.online)
        .map((node) => node.id);
      // Combine and remove duplicates
      return [...new Set([...nonEligibleNodeIds, ...offlineNodeIds])];
    },
    nodesWithAdditionalStorage() {
      // If app doesn't require volumes, no nodes have additional storage for it
      if (this.appVolumes.length === 0) {
        return [];
      }
      if (!Array.isArray(this.nodesList)) {
        return [];
      }
      return this.nodesList
        .filter((node) => node.additional_disk_count > 0)
        .map((node) => node.node_id);
    },
    hasAdditionalStorageAvailable() {
      return this.nodesWithAdditionalStorage.length > 0;
    },
    additionalVolumes() {
      const output = this.nodesAdditionalDiskInfo[this.selectedNode?.id];
      if (!output) return [];
      const volumes = [...output.mountpoints];
      if (output.default_disk) {
        volumes.push({ ...output.default_disk, default: true });
      }
      return volumes;
    },
    appVolumes() {
      if (
        this.selectedVersionObj &&
        this.selectedVersionObj.labels &&
        this.selectedVersionObj.labels["org.nethserver.volumes"]
      ) {
        const volumesString =
          this.selectedVersionObj.labels["org.nethserver.volumes"];
        return volumesString.split(" ").map((v) => v.trim());
      }
      return [];
    },
  },
  watch: {
    selectedRepoName() {
      if (!this.availableVersions.length) {
        this.selectedVersionTag = "";
        return;
      }
      this.selectedVersionTag = this.availableVersions[0].tag;
    },
    disabledNodes(newDisabled) {
      if (this.selectedNode && newDisabled.includes(this.selectedNode.id)) {
        this.selectedNode = null;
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
      if (typeof repo.certification_level === "number") {
        parts.push(
          this.$t("software_center.level_level", {
            level: `${repo.certification_level}/5`,
          })
        );
      }
      if (repo.testing) {
        parts.push(this.$t("software_center.discover_testing_tag"));
      }
      return parts.join(" · ");
    },
    formatVersionOption(ver, idx) {
      const tags = [];
      if (idx === 0) {
        tags.push(this.$t("software_center.latest_tag"));
      }
      if (ver.testing) {
        tags.push(this.$t("software_center.discover_testing_tag"));
      }
      return tags.length ? `${ver.tag} (${tags.join(", ")})` : ver.tag;
    },
    nextStep() {
      if (this.isNextButtonDisabled) {
        return;
      }

      if (this.isLastStep) {
        this.installInstance(this.selectedVolume);
      } else {
        // Check if we should skip the volumes step
        if (
          this.step == "node" &&
          (!this.nodesWithAdditionalStorage.includes(this.selectedNode.id) ||
            this.appVolumes.length === 0)
        ) {
          // Skip volumes step, go directly to installation
          this.installInstance();
        } else {
          this.step = this.steps[this.stepIndex + 1];
        }
      }
    },
    previousStep() {
      if (!this.isFirstStep) {
        this.selectedVolume = {}; // reset selected volume when going back to node selection
        this.step = this.steps[this.stepIndex - 1];
      }
    },
    onModalShown() {
      this.agreeTerms = false;
      // initialize repository, version, and track selection
      const preferred = this.initialRepository
        ? this.availableRepositories.find(
            (r) => r.name === this.initialRepository
          )
        : null;
      const defaultOffer = preferred || this.availableRepositories[0] || null;
      this.selectedRepoName = defaultOffer ? defaultOffer.name : "";
      const defaultVersions =
        defaultOffer && Array.isArray(defaultOffer.versions)
          ? defaultOffer.versions
          : (this.app && this.app.versions) || [];
      this.selectedVersionTag = defaultVersions.length
        ? defaultVersions[0].tag
        : "";
      this.selectedTrackMode = "latest";
      // reset state before showing modal
      this.clearErrors();
      this.clusterStatus = [];
      this.nodesList = [];
      this.selectedVolume = {};
      this.nodesDefaultDiskInfo = {};
      this.nodesAdditionalDiskInfo = {};
      // Force selection to node 1 if only available
      if (this.clusterNodesCount == 1 && this.canInstallOnSingleNode) {
        this.selectedNode = { ...this.clusterNodes[0], selected: true };
      } else {
        this.selectedNode = null;
      }

      // start both task concurrently
      this.listNodes();
      this.getClusterStatus();
    },
    async getClusterStatus() {
      this.loading.getClusterStatus = true;
      this.error.getClusterStatus = "";
      const taskAction = "get-cluster-status";
      const eventId = this.getUuid();

      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.getClusterStatusAborted
      );

      // register to task completion
      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.getClusterStatusCompleted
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
        this.error.getClusterStatus = this.getErrorMessage(err);
        return;
      }
    },
    getClusterStatusAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.getClusterStatus = this.$t("error.generic_error");
      this.loading.getClusterStatus = false;
    },
    getClusterStatusCompleted(taskContext, taskResult) {
      this.clusterStatus = taskResult.output.nodes;
      // Fetch default disk info for online nodes only
      for (const node of this.clusterStatus.filter((n) => n.online)) {
        this.listMountPoints(node.id);
      }
      this.loading.getClusterStatus = false;
    },
    async listNodes() {
      this.error.nodesList = "";
      this.loading.nodesList = true;
      const taskAction = "list-nodes";
      const eventId = this.getUuid();

      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.listNodesAborted
      );

      // register to task completion
      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.listNodesCompleted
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
        this.error.nodesList = this.getErrorMessage(err);
        return;
      }
    },
    listNodesAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.nodesList = this.$t("error.generic_error");
      this.loading.nodesList = false;
    },
    listNodesCompleted(taskContext, taskResult) {
      this.nodesList = taskResult.output.nodes;
      this.loading.nodesList = false;
    },
    async listMountPoints(nodeId) {
      const taskAction = "list-mountpoints";
      const eventId = this.getUuid();

      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.listMountPointsAborted
      );
      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        (taskContext, taskResult) =>
          this.listMountPointsCompleted(taskContext, taskResult, nodeId)
      );

      const res = await to(
        this.createNodeTask(nodeId, {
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
        console.error(
          `error creating task ${taskAction} for node ${nodeId}`,
          err
        );
        this.error.listMountPoints = this.getErrorMessage(err);
        return;
      }
    },
    listMountPointsAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
      this.error.listMountPoints = this.$t("error.generic_error");
    },
    listMountPointsCompleted(taskContext, taskResult, nodeId) {
      const output = taskResult.output;
      this.$set(this.nodesAdditionalDiskInfo, nodeId, output);
      if (output.default_disk) {
        this.$set(this.nodesDefaultDiskInfo, nodeId, output.default_disk);
      }
    },
    async installInstance(volumes) {
      this.error.addModule = "";
      const taskAction = "add-module";
      const eventId = this.getUuid();

      // register to task error
      this.$root.$once(
        `${taskAction}-aborted-${eventId}`,
        this.addModuleAborted
      );

      this.$root.$once(
        `${taskAction}-completed-${eventId}`,
        this.addModuleCompleted
      );

      const nodeName =
        this.selectedNode.ui_name ||
        this.$t("common.node") + ` ${this.selectedNode.id}`;

      const data = {
        image: this.app.source + ":" + this.appVersion,
        node: parseInt(this.selectedNode.id),
      };
      if (this.selectedRepoName && this.selectedRepoName !== "__local__") {
        data.repository = this.selectedRepoName;
      }
      if (this.effectiveVersionTrack) {
        data.version_track = this.effectiveVersionTrack;
      }

      // Add volumes path if any and if app requires volumes
      if (volumes?.path && this.appVolumes.length) {
        data.volumes = {};
        this.appVolumes.forEach((volume) => {
          data.volumes[volume] = volumes.path;
        });
      }

      const res = await to(
        this.createClusterTask({
          action: taskAction,
          data,
          extra: {
            title: this.$t("software_center.app_installation", {
              app: this.app.name,
            }),
            description: this.$t("software_center.installing_on_node", {
              node: nodeName,
            }),
            node: nodeName,
            eventId,
            completion: {
              i18nString: "software_center.instance_installed_on_node",
              extraTextParams: ["node"],
              outputTextParams: ["module_id"],
            },
          },
        })
      );
      const err = res[0];

      if (err) {
        console.error(`error creating task ${taskAction}`, err);
        this.error.addModule = this.getErrorMessage(err);
        return;
      }

      // emit event to close modal
      this.$emit("close");
    },
    addModuleAborted(taskResult, taskContext) {
      console.error(`${taskContext.action} aborted`, taskResult);
    },
    addModuleCompleted(taskContext, taskResult) {
      const moduleId = taskResult.output.module_id;

      // reload instances and highlight new instance
      this.$emit("installationCompleted", moduleId);

      // show new app in app drawer
      this.$root.$emit("reloadAppDrawer");
      // backup notification

      setTimeout(() => {
        const notification = {
          title: this.$t("backup.schedule_backup"),
          description: this.$t("backup.schedule_backup_for_instance", {
            instance: moduleId,
          }),
          type: "info",
          actionLabel: this.$t("backup.schedule_action"),
          action: {
            type: "changeRoute",
            url: `/backup`,
          },
        };
        this.createNotification(notification);
      }, 15000);
    },
    onModalHidden() {
      this.$emit("close");
      this.clearErrors();
      // reset state
      this.selectedNode = null;
      this.selectedRepoName = "";
      this.selectedVersionTag = "";
      this.selectedTrackMode = "latest";
      this.selectedVolume = {};
      this.clusterStatus = [];
      this.nodesList = [];
      this.nodesAdditionalDiskInfo = {};
      this.step = this.steps[0];
    },
    onSelectNode(selectedNode) {
      this.selectedNode = selectedNode;
    },
    onSelectVolume(selectedVolume) {
      this.selectedVolume = selectedVolume;
    },
  },
};
</script>

<style scoped lang="scss">
@import "../../styles/carbon-utils";
</style>
