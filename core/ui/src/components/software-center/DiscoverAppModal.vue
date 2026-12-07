<!--
  Copyright (C) 2026 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <div v-if="app && selectedVariant">
    <NsModal
      size="large"
      :visible="isShown"
      @modal-hidden="$emit('close')"
      @primary-click="onPrimaryClick"
      :primary-button-disabled="!canExecutePrimary"
      class="no-pad-modal"
    >
      <template slot="title">{{ selectedVariant.name || app.id }}</template>
      <template v-if="isShown" slot="content">
        <NsInlineNotification
          v-if="fromDeepLink"
          kind="info"
          :title="$t('software_center.discover_deeplink_title')"
          :description="$t('software_center.discover_deeplink_description')"
          :showCloseButton="false"
        />

        <div class="logo-and-name">
          <div class="app-logo">
            <img
              :src="logoUrl"
              :alt="(selectedVariant.name || app.id) + ' logo'"
              @error="onLogoError"
            />
          </div>
          <div>
            <h3 data-modal-primary-focus>
              {{ selectedVariant.name || app.id }}
            </h3>
            <div class="meta-tags">
              <CertificationLevelBadge
                :level="selectedVariant.certification_level"
              />
              <NsTag
                kind="blue"
                :label="
                  $t('software_center.discover_quality_score', {
                    score: qualitySummary.passed,
                    total: qualitySummary.total,
                  })
                "
              />
              <NsTag
                v-if="selectedVariant.testing_only"
                kind="warm-gray"
                :label="$t('software_center.discover_testing_only')"
              />
              <NsTag
                v-if="selectedVariant.archived"
                kind="red"
                :label="$t('software_center.discover_archived')"
              />
            </div>
          </div>
        </div>

        <div v-if="safeScreenshots.length" class="mg-bottom-md">
          <ImageGallery :fullScreen="true" :images="safeScreenshots" />
        </div>

        <p class="description">
          {{ variantDescription }}
        </p>

        <NsInlineNotification
          v-if="selectedVariant.blocked_by_subscription"
          kind="error"
          :title="
            $t('software_center.discover_rootfull_subscription_blocked_title')
          "
          :description="
            $t(
              'software_center.no_version_reason.rootfull_certification_level_too_low',
              {
                certification_min: 3,
              }
            )
          "
          :showCloseButton="false"
        />
        <NsInlineNotification
          v-else-if="
            selectedVariant.rootfull && selectedVariant.certification_level < 3
          "
          kind="warning"
          :title="$t('software_center.rootfull_app_warning_title')"
          :description="
            $t('software_center.rootfull_app_warning_description', {
              appName: selectedVariant.name || app.id,
            })
          "
          :showCloseButton="false"
        />

        <NsInlineNotification
          v-if="!selectedVariant.min_core_ok"
          kind="error"
          :title="$t('software_center.discover_core_too_old_title')"
          :description="
            $t('software_center.no_version_reason.core_version_too_low', {
              core_min: selectedVariant.min_core,
            })
          "
          :showCloseButton="false"
        />

        <!-- variant selector when multiple developers package the same app -->
        <div v-if="app.variants.length > 1" class="mg-bottom-lg">
          <div class="section-label">
            {{
              $tc(
                "software_center.discover_compare_variants",
                app.variants.length,
                { count: app.variants.length }
              )
            }}
          </div>
          <div class="variant-table-wrap">
            <table class="bx--data-table bx--data-table--compact">
              <thead>
                <tr>
                  <th></th>
                  <th>{{ $t("software_center.discover_developer") }}</th>
                  <th>{{ $t("software_center.repository") }}</th>
                  <th>{{ $t("software_center.latest_version") }}</th>
                  <th>{{ $t("software_center.discover_quality") }}</th>
                  <th>{{ $t("software_center.discover_stars") }}</th>
                  <th>{{ $t("software_center.discover_runtime") }}</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(variant, idx) in app.variants"
                  :key="variant.source || `${variant.developer}-${idx}`"
                  :class="{
                    'variant-row': true,
                    'variant-row-selected': idx === selectedIndex,
                  }"
                  @click="selectedIndex = idx"
                >
                  <td>
                    <input
                      type="radio"
                      name="discover-variant"
                      :checked="idx === selectedIndex"
                      :aria-label="variant.developer"
                      @change="selectedIndex = idx"
                    />
                  </td>
                  <td>{{ variant.developer }}</td>
                  <td>{{ getForgeName(variant) }}</td>
                  <td>
                    {{ variant.stable || variant.testing || "-" }}
                    <span v-if="variant.testing_only">
                      ({{ $t("software_center.discover_testing_tag") }})
                    </span>
                  </td>
                  <td>{{ getVariantQuality(variant) }}</td>
                  <td>{{ variant.stars || 0 }}</td>
                  <td>
                    {{
                      variant.rootfull
                        ? $t("software_center.discover_rootfull")
                        : $t("software_center.discover_rootless")
                    }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="key-value-setting">
          <span class="label">{{
            $t("software_center.discover_developer")
          }}</span>
          <span class="value">{{ selectedVariant.developer }}</span>
        </div>
        <div class="key-value-setting">
          <span class="label">{{ $t("software_center.repository") }}</span>
          <span class="value">{{ getForgeName(selectedVariant) }}</span>
        </div>
        <div class="key-value-setting">
          <span class="label">{{ $t("software_center.latest_version") }}</span>
          <span class="value">
            {{ selectedVariant.stable || selectedVariant.testing || "-" }}
            <span v-if="selectedVariant.testing_only">
              ({{ $t("software_center.discover_testing_only") }})
            </span>
          </span>
        </div>
        <div v-if="selectedVariant.min_core" class="key-value-setting">
          <span class="label">{{
            $t("software_center.discover_min_core")
          }}</span>
          <span class="value">{{ selectedVariant.min_core }}</span>
        </div>
        <div class="key-value-setting">
          <span class="label">{{ $t("software_center.images_label") }}</span>
          <span class="value">
            <ul class="image-list unordered-list">
              <li v-for="(img, idx) in variantImages" :key="idx">
                {{ img }}
              </li>
            </ul>
          </span>
        </div>

        <!-- Permissions table reusing PR #1395 translations -->
        <div v-if="variantPermissions.length" class="key-value-setting">
          <div>
            <span class="label">
              {{ $t("software_center.permissions_label") }}
            </span>
          </div>
          <NsTile :light="true" class="permission-tile">
            <NsDataTable
              :allRows="variantPermissions"
              :columns="permissionColumnLabels"
              :rawColumns="permissionColumns"
              :sortable="true"
              :pageSizes="[10, 25, 50]"
              :itemsPerPageLabel="$t('pagination.items_per_page')"
              :rangeOfTotalItemsLabel="$t('pagination.range_of_total_items')"
              :ofTotalPagesLabel="$t('pagination.of_total_pages')"
              :backwardText="$t('pagination.previous_page')"
              :forwardText="$t('pagination.next_page')"
              :pageNumberLabel="$t('pagination.page_number')"
              @updatePage="permissionTablePage = $event"
            >
              <template slot="data">
                <cv-data-table-row
                  v-for="perm in permissionTablePage"
                  :key="perm.raw"
                  :value="perm.raw"
                >
                  <cv-data-table-cell>{{
                    perm.description
                  }}</cv-data-table-cell>
                  <cv-data-table-cell>{{ perm.target }}</cv-data-table-cell>
                  <cv-data-table-cell>{{ perm.raw }}</cv-data-table-cell>
                </cv-data-table-row>
              </template>
            </NsDataTable>
          </NsTile>
        </div>

        <!-- Quality checklist -->
        <div class="key-value-setting">
          <span class="label">
            {{
              $t("software_center.discover_quality_checks_title", {
                score: qualitySummary.passed,
                total: qualitySummary.total,
              })
            }}
          </span>
          <div class="quality-grid">
            <div
              v-for="item in qualityCheckItems"
              :key="item.key"
              :class="[
                'quality-item',
                item.passed ? 'quality-pass' : 'quality-fail',
              ]"
            >
              <span>{{ item.passed ? "✓" : "—" }}</span>
              <span>{{ item.label }}</span>
            </div>
          </div>
        </div>

        <template v-if="safeLinks.length">
          <div class="info-divider"></div>
          <div class="key-value-setting links-row">
            <template v-for="(link, idx) in safeLinks">
              <span :key="link.label">
                <span v-if="idx > 0"> &bull; </span>
                <cv-link
                  :href="link.url"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {{ link.label }}
                </cv-link>
              </span>
            </template>
          </div>
        </template>
      </template>
      <template slot="secondary-button">{{ $t("common.close") }}</template>
      <template slot="primary-button">{{ primaryButtonLabel }}</template>
    </NsModal>
  </div>
</template>

<script>
import ImageGallery from "./ImageGallery";
import CertificationLevelBadge from "./CertificationLevelBadge.vue";
import AppPermissionsMixin from "@/mixins/appPermissions";
import { isSafeHttpUrl } from "@/utils/safeUrl";

const QUALITY_KEYS = [
  "topic",
  "categories",
  "logo",
  "screenshots",
  "description",
  "translations",
  "docs",
  "min_core",
  "license",
];

export default {
  name: "DiscoverAppModal",
  components: {
    ImageGallery,
    CertificationLevelBadge,
  },
  mixins: [AppPermissionsMixin],
  props: {
    isShown: Boolean,
    app: {
      type: Object,
      default: null,
    },
    forges: {
      type: Array,
      default: () => [],
    },
    initialForgeId: {
      type: String,
      default: "",
    },
    fromDeepLink: Boolean,
  },
  data() {
    return {
      selectedIndex: 0,
      permissionColumns: ["description", "target", "raw"],
      permissionTablePage: [],
    };
  },
  computed: {
    forgeMap() {
      const map = {};
      for (const forge of this.forges) {
        map[forge.id] = forge;
      }
      return map;
    },
    selectedVariant() {
      if (!this.app || !this.app.variants || !this.app.variants.length) {
        return null;
      }
      return this.app.variants[this.selectedIndex] || this.app.variants[0];
    },
    selectedForge() {
      if (!this.selectedVariant) {
        return null;
      }
      const forgeId =
        (this.selectedVariant.forges && this.selectedVariant.forges[0]) || "";
      return this.forgeMap[forgeId] || null;
    },
    logoUrl() {
      const logo = this.selectedVariant && this.selectedVariant.logo;
      if (this.isSafeUrl(logo)) {
        return logo;
      }
      return require("@/assets/module_default_logo.png");
    },
    safeScreenshots() {
      if (!this.selectedVariant || !this.selectedVariant.screenshots) {
        return [];
      }
      return this.selectedVariant.screenshots.filter((s) => this.isSafeUrl(s));
    },
    variantDescription() {
      if (!this.selectedVariant) {
        return "";
      }
      const lang = this.$root.$i18n ? this.$root.$i18n.locale : "en";
      const desc = this.selectedVariant.description || {};
      const text = desc[lang] || desc.en || Object.values(desc)[0] || "";
      if (text.length < 60 && this.selectedVariant.about) {
        return this.selectedVariant.about;
      }
      return text;
    },
    variantImages() {
      if (!this.selectedVariant) {
        return [];
      }
      const list = [];
      const tag =
        this.selectedVariant.stable || this.selectedVariant.testing || "";
      if (this.selectedVariant.source) {
        list.push(
          tag
            ? `${this.selectedVariant.source}:${tag}`
            : this.selectedVariant.source
        );
      }
      const extra =
        (this.selectedVariant.tech && this.selectedVariant.tech.images) || [];
      return list.concat(extra);
    },
    permissionColumnLabels() {
      return [
        this.$t("software_center.permission_description"),
        this.$t("software_center.permission_target"),
        this.$t("software_center.permission_label"),
      ];
    },
    variantPermissions() {
      if (!this.selectedVariant) {
        return [];
      }
      const authz =
        (this.selectedVariant.tech &&
          this.selectedVariant.tech.authorizations) ||
        [];
      return this.resolveAppPermissions(
        Boolean(this.selectedVariant.rootfull),
        authz
      );
    },
    qualityCheckItems() {
      const checks =
        (this.selectedVariant && this.selectedVariant.checks) || {};
      return QUALITY_KEYS.map((key) => ({
        key,
        passed: Boolean(checks[key]),
        label: this.$t("software_center.discover_checks." + key),
      }));
    },
    qualitySummary() {
      const passed = this.qualityCheckItems.filter((i) => i.passed).length;
      return { passed, total: this.qualityCheckItems.length };
    },
    safeLinks() {
      if (!this.selectedVariant) {
        return [];
      }
      const docs = this.selectedVariant.docs || {};
      const codeUrl = this.selectedVariant.code_url || "";
      const relnotesUrl =
        docs.relnotes_url ||
        (codeUrl.startsWith("https://github.com/")
          ? `${codeUrl.replace(/\/+$/, "")}/releases`
          : "");
      const candidates = [
        {
          label: this.$t("software_center.documentation"),
          url: docs.documentation_url,
        },
        { label: this.$t("software_center.bugs"), url: docs.bug_url },
        { label: this.$t("software_center.source_code"), url: codeUrl },
        { label: this.$t("common.release_notes"), url: relnotesUrl },
      ];
      return candidates.filter((c) => this.isSafeUrl(c.url));
    },
    isInstalled() {
      return Boolean(
        this.selectedVariant &&
          this.selectedVariant.installed &&
          this.selectedVariant.installed.length
      );
    },
    canExecutePrimary() {
      if (this.isInstalled) {
        return true;
      }
      if (!this.selectedVariant || !this.selectedForge) {
        return false;
      }
      return Boolean(
        (this.selectedVariant.stable || this.selectedVariant.testing) &&
          this.selectedVariant.min_core_ok &&
          !this.selectedVariant.blocked_by_subscription
      );
    },
    primaryButtonLabel() {
      if (this.isInstalled) {
        return this.$t("software_center.instances");
      }
      if (
        this.selectedForge &&
        this.selectedForge.enabled &&
        (!this.selectedVariant.testing_only || this.selectedForge.testing)
      ) {
        return this.$t("software_center.install");
      }
      if (
        this.selectedForge &&
        this.selectedForge.enabled &&
        this.selectedVariant.testing_only &&
        !this.selectedForge.testing
      ) {
        return this.$t("software_center.discover_enable_testing_and_install");
      }
      if (this.selectedForge && this.selectedForge.configured) {
        return this.$t("software_center.discover_enable_repo_and_install");
      }
      return this.$t("software_center.discover_add_repo_and_install");
    },
  },
  watch: {
    isShown(val) {
      if (val) {
        this.syncInitialVariant();
      }
    },
    app() {
      this.syncInitialVariant();
    },
    initialForgeId() {
      this.syncInitialVariant();
    },
  },
  methods: {
    syncInitialVariant() {
      if (!this.app || !this.app.variants) {
        this.selectedIndex = 0;
        return;
      }
      if (this.initialForgeId) {
        const needle = this.initialForgeId.toLowerCase();
        const idx = this.app.variants.findIndex(
          (v) =>
            (v.forges || []).some((f) => f.toLowerCase() === needle) ||
            (v.developer || "").toLowerCase() === needle
        );
        this.selectedIndex = idx >= 0 ? idx : 0;
      } else {
        this.selectedIndex = 0;
      }
    },
    isSafeUrl(url) {
      return isSafeHttpUrl(url);
    },
    onLogoError(event) {
      event.target.onerror = null;
      event.target.src = require("@/assets/module_default_logo.png");
    },
    getForgeName(variant) {
      const id = (variant.forges && variant.forges[0]) || "";
      const forge = this.forgeMap[id];
      return forge ? forge.name : id;
    },
    getVariantQuality(variant) {
      const checks = variant.checks || {};
      const vals = Object.values(checks);
      const passed = vals.filter(Boolean).length;
      return `${passed}/${vals.length || 9}`;
    },
    onPrimaryClick() {
      if (!this.canExecutePrimary) {
        return;
      }
      if (this.isInstalled) {
        this.$emit("openInstalled", this.app);
        return;
      }
      this.$emit("install", {
        app: this.app,
        variant: this.selectedVariant,
      });
    },
  },
};
</script>

<style scoped lang="scss">
@import "../../styles/carbon-utils";

.logo-and-name {
  display: flex;
  align-items: center;
  margin-top: $spacing-04;
  margin-bottom: $spacing-05;
}

.app-logo {
  width: 4rem;
  height: 4rem;
  margin-right: $spacing-05;
  flex-shrink: 0;
}

.app-logo img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.meta-tags {
  display: flex;
  flex-wrap: wrap;
  gap: $spacing-02;
  margin-top: $spacing-02;
}

.description {
  margin-bottom: $spacing-05;
}

.section-label {
  font-weight: 600;
  margin-bottom: $spacing-03;
}

.variant-table-wrap {
  overflow-x: auto;
}

.variant-row {
  cursor: pointer;
}

.variant-row-selected {
  background-color: $highlight;
}

.image-list {
  margin-left: $spacing-03;
}

.permission-tile {
  margin-top: $spacing-03;
}

.quality-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: $spacing-02;
  margin-top: $spacing-03;
}

@media (max-width: $breakpoint-medium) {
  .quality-grid {
    grid-template-columns: 1fr;
  }
}

.quality-item {
  display: flex;
  align-items: center;
  gap: $spacing-02;
  padding: $spacing-02 $spacing-03;
  background-color: $ui-01;
  border: 1px solid $ui-03;
  font-size: 0.875rem;
}

.quality-pass {
  border-left: 3px solid $support-02;
}

.quality-fail {
  color: $text-02;
}

.info-divider {
  margin-top: $spacing-04;
  margin-bottom: $spacing-04;
  border-bottom: 1px solid $ui-04;
}
</style>
