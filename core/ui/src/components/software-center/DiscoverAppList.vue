<!--
  Copyright (C) 2026 Nethesis S.r.l.
  SPDX-License-Identifier: GPL-3.0-or-later
-->
<template>
  <div class="discover-app-list">
    <!-- filter bar (Discover tab) -->
    <cv-tile v-if="showFilters && !skeleton" light class="filter-tile">
      <div class="filter-grid">
        <cv-select
          :label="$t('software_center.discover_category')"
          v-model="selectedCategory"
        >
          <cv-select-option value="all">{{
            $t("software_center.discover_all_categories")
          }}</cv-select-option>
          <cv-select-option
            v-for="cat in availableCategories"
            :key="cat"
            :value="cat"
            >{{ formatCategory(cat) }}</cv-select-option
          >
        </cv-select>

        <cv-select
          :label="$t('software_center.discover_repository')"
          v-model="selectedForge"
        >
          <cv-select-option value="all">{{
            $t("software_center.discover_all_repositories", {
              count: forges.length,
            })
          }}</cv-select-option>
          <cv-select-option
            v-for="forge in forges"
            :key="forge.id"
            :value="forge.id"
          >
            {{ forge.name }} ({{ forge.app_count || 0 }}){{
              forge.enabled ? " ✓" : ""
            }}
          </cv-select-option>
        </cv-select>

        <cv-select
          :label="$t('software_center.discover_tier')"
          v-model="selectedTier"
        >
          <cv-select-option value="all">{{
            $t("software_center.discover_all_tiers")
          }}</cv-select-option>
          <cv-select-option value="official">{{
            $t("software_center.discover_tier_official")
          }}</cv-select-option>
          <cv-select-option value="nethforge">{{
            $t("software_center.discover_tier_nethforge")
          }}</cv-select-option>
          <cv-select-option value="community">{{
            $t("software_center.discover_tier_community")
          }}</cv-select-option>
        </cv-select>

        <cv-select
          :label="$t('software_center.discover_sort')"
          v-model="selectedSort"
        >
          <cv-select-option value="quality">{{
            $t("software_center.discover_sort_quality")
          }}</cv-select-option>
          <cv-select-option value="updated">{{
            $t("software_center.discover_sort_updated")
          }}</cv-select-option>
          <cv-select-option value="stars">{{
            $t("software_center.discover_sort_stars")
          }}</cv-select-option>
          <cv-select-option value="name">{{
            $t("software_center.discover_sort_name")
          }}</cv-select-option>
        </cv-select>
      </div>

      <div class="filter-footer">
        <NsCheckbox
          v-model="includeTestingOnly"
          value="includeTestingOnly"
          :label="
            $t('software_center.discover_include_testing_only', {
              count: testingOnlyCount,
            })
          "
        />
        <div class="filter-summary">
          <span>{{
            $t("software_center.discover_showing_count", {
              shown: visibleApps.length,
              total: filteredApps.length,
            })
          }}</span>
          <NsButton
            v-if="hasActiveFilters"
            kind="ghost"
            size="small"
            @click="clearFilters"
            >{{ $t("software_center.discover_clear_filters") }}</NsButton
          >
        </div>
      </div>
    </cv-tile>

    <!-- skeleton grid -->
    <div
      v-if="skeleton"
      class="card-grid grid-cols-1 sm:grid-cols-2 2xl:grid-cols-3 3xl:grid-cols-4"
    >
      <cv-tile
        v-for="index in 8"
        :key="index"
        kind="standard"
        class="app"
        light
      >
        <cv-skeleton-text
          :paragraph="true"
          :line-count="7"
          heading
        ></cv-skeleton-text>
      </cv-tile>
    </div>

    <!-- empty state -->
    <cv-tile v-else-if="!visibleApps.length" light>
      <NsEmptyState :title="$t('software_center.no_app_found')">
        <template #description>
          <div>{{ $t("software_center.discover_no_matching_apps") }}</div>
          <NsButton
            v-if="showFilters && hasActiveFilters"
            kind="secondary"
            size="field"
            class="mg-top-md"
            @click="clearFilters"
            >{{ $t("software_center.discover_clear_filters") }}</NsButton
          >
        </template>
      </NsEmptyState>
    </cv-tile>

    <!-- app cards grid -->
    <div v-else>
      <div
        class="card-grid grid-cols-1 sm:grid-cols-2 2xl:grid-cols-3 3xl:grid-cols-4"
      >
        <cv-tile
          v-for="app in visibleApps"
          :key="app.id"
          kind="standard"
          class="app discover-card"
          light
        >
          <div class="app-logo app-row">
            <a @click="$emit('inspect', app)">
              <img
                :src="getLogoUrl(app)"
                :alt="(app.primary.name || app.id) + ' logo'"
                @error="onLogoError"
              />
            </a>
          </div>
          <div class="app-name app-row">
            <a @click="$emit('inspect', app)">{{
              app.primary.name || app.id
            }}</a>
          </div>
          <div class="app-tags app-row">
            <CertificationLevelBadge :level="app.bestCert" />
            <NsTag
              kind="blue"
              :label="
                $t('software_center.discover_quality_score', {
                  score: app.bestQuality,
                  total: app.primary.qualityTotal,
                })
              "
            />
            <NsTag
              v-if="app.variants.length > 1"
              kind="purple"
              :label="
                $tc('software_center.discover_variants', app.variants.length, {
                  count: app.variants.length,
                })
              "
            />
            <NsTag
              v-if="app.testingOnlyApp"
              kind="warm-gray"
              :label="$t('software_center.discover_testing_only')"
            />
            <NsTag
              v-if="app.primary.rootfull"
              kind="red"
              :label="$t('software_center.discover_rootfull')"
            />
            <NsTag
              v-if="app.primary.blocked_by_subscription"
              kind="red"
              :label="$t('software_center.discover_blocked_subscription')"
            />
            <NsTag
              v-else-if="!app.primary.min_core_ok"
              kind="gray"
              :label="
                $t('software_center.discover_needs_core', {
                  version: app.primary.min_core,
                })
              "
            />
            <NsTag
              v-if="app.primary.archived"
              kind="red"
              :label="$t('software_center.discover_archived')"
            />
            <NsTag
              v-else-if="app.primary.stale"
              kind="gray"
              :label="$t('software_center.discover_unmaintained')"
            />
          </div>
          <div class="app-description app-row">
            {{ getDescription(app.primary) }}
          </div>
          <div
            v-if="app.categories && app.categories.length"
            class="app-categories app-row"
          >
            <span v-for="(cat, idx) in app.categories.slice(0, 3)" :key="cat">
              {{ formatCategory(cat) }}
              <span v-if="idx < Math.min(app.categories.length, 3) - 1"
                >&bull;</span
              >
            </span>
          </div>
          <div class="app-repo-meta app-row">
            <span class="developer-name">{{ getDeveloperSummary(app) }}</span>
            <NsTag
              v-if="app.primaryForge && app.primaryForge.enabled"
              kind="green"
              :label="
                $t('software_center.discover_repo_enabled', {
                  name: app.primaryForge.local_name,
                })
              "
            />
            <NsTag
              v-else-if="app.primaryForge && app.primaryForge.configured"
              kind="gray"
              :label="
                $t('software_center.discover_repo_disabled', {
                  name: app.primaryForge.local_name,
                })
              "
            />
            <NsTag
              v-else
              kind="cyan"
              :label="$t('software_center.discover_requires_community_repo')"
            />
          </div>
          <div class="app-actions app-row">
            <NsButton
              v-if="app.allInstalled.length"
              kind="ghost"
              size="field"
              :icon="Application20"
              @click="$emit('openInstalled', app)"
            >
              {{ $t("software_center.instances") }}
            </NsButton>
            <NsButton
              v-else-if="app.variants.length > 1"
              kind="secondary"
              size="field"
              :icon="Download20"
              @click="$emit('inspect', app)"
            >
              {{ $t("software_center.discover_compare_and_install") }}
            </NsButton>
            <NsButton
              v-else
              kind="secondary"
              size="field"
              :icon="Download20"
              :disabled="!canInstallVariant(app.primary)"
              @click="$emit('install', { app, variant: app.primary })"
            >
              {{ $t("software_center.install") }}
            </NsButton>
            <NsButton kind="ghost" size="field" @click="$emit('inspect', app)">
              {{ $t("common.more_info") }}
            </NsButton>
          </div>
        </cv-tile>
      </div>

      <div
        v-if="showFilters && filteredApps.length > visibleApps.length"
        class="load-more-row"
      >
        <NsButton kind="secondary" size="field" @click="pageLimit += pageSize">
          {{
            $t("software_center.discover_show_more", {
              remaining: filteredApps.length - visibleApps.length,
            })
          }}
        </NsButton>
      </div>
    </div>
  </div>
</template>

<script>
import { IconService } from "@nethserver/ns8-ui-lib";
import CertificationLevelBadge from "./CertificationLevelBadge.vue";
import { isSafeHttpUrl } from "@/utils/safeUrl";

const ONE_YEAR_MS = 365 * 24 * 60 * 60 * 1000;

export default {
  name: "DiscoverAppList",
  components: {
    CertificationLevelBadge,
  },
  mixins: [IconService],
  props: {
    apps: {
      type: Array,
      default: () => [],
    },
    forges: {
      type: Array,
      default: () => [],
    },
    searchQuery: {
      type: String,
      default: "",
    },
    skeleton: Boolean,
    showFilters: {
      type: Boolean,
      default: true,
    },
    maxItems: {
      type: Number,
      default: 0,
    },
  },
  data() {
    return {
      selectedCategory: "all",
      selectedForge: "all",
      selectedTier: "all",
      selectedSort: "quality",
      includeTestingOnly: false,
      pageSize: 24,
      pageLimit: 24,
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
    normalizedApps() {
      const now = Date.now();
      return this.apps
        .filter((app) => app.variants && app.variants.length)
        .map((app) => {
          const variants = app.variants.map((v) => {
            const checks = v.checks || {};
            const checkValues = Object.values(checks);
            const qualityScore = checkValues.filter(Boolean).length;
            const qualityTotal = checkValues.length || 9;
            const stale =
              Boolean(v.released_at) &&
              !v.testing &&
              now - new Date(v.released_at).getTime() > ONE_YEAR_MS;
            const primaryForgeId = (v.forges && v.forges[0]) || "";
            return {
              ...v,
              qualityScore,
              qualityTotal,
              stale,
              primaryForgeId,
              primaryForge: this.forgeMap[primaryForgeId] || null,
            };
          });
          const matchingVariant =
            (this.showFilters &&
              variants.find(
                (v) =>
                  (this.selectedForge === "all" ||
                    (v.forges || []).includes(this.selectedForge)) &&
                  (this.selectedTier === "all" || v.kind === this.selectedTier)
              )) ||
            variants[0];
          const primary = matchingVariant;
          const bestCert = Math.max(
            ...variants.map((v) => v.certification_level || 1)
          );
          const bestQuality = Math.max(...variants.map((v) => v.qualityScore));
          const latestRelease = variants
            .map((v) => v.released_at || "")
            .sort()
            .pop();
          const hasStable = variants.some((v) => Boolean(v.stable));
          const hasTesting = variants.some((v) => Boolean(v.testing));
          const allInstalled = variants.reduce(
            (acc, v) => acc.concat(v.installed || []),
            []
          );
          return {
            ...app,
            variants,
            primary,
            primaryForge: primary.primaryForge,
            bestCert,
            bestQuality,
            latestRelease: latestRelease || "",
            hasStable,
            testingOnlyApp: !hasStable && hasTesting,
            allInstalled,
          };
        });
    },
    availableCategories() {
      const set = new Set();
      for (const app of this.normalizedApps) {
        for (const cat of app.categories || []) {
          set.add(cat);
        }
      }
      return Array.from(set).sort();
    },
    testingOnlyCount() {
      return this.normalizedApps.filter((a) => a.testingOnlyApp).length;
    },
    hasActiveFilters() {
      return (
        this.selectedCategory !== "all" ||
        this.selectedForge !== "all" ||
        this.selectedTier !== "all" ||
        this.selectedSort !== "quality" ||
        this.includeTestingOnly ||
        Boolean(this.searchQuery && this.searchQuery.trim())
      );
    },
    filteredApps() {
      let list = this.normalizedApps.slice();

      if (this.showFilters && !this.includeTestingOnly) {
        list = list.filter((a) => a.hasStable);
      }

      const q = (this.searchQuery || "").trim().toLowerCase();
      if (q) {
        list = list.filter((app) => {
          if (app.id.toLowerCase().includes(q)) {
            return true;
          }
          if (
            (app.categories || []).some(
              (c) =>
                c.toLowerCase().includes(q) ||
                this.formatCategory(c).toLowerCase().includes(q)
            )
          ) {
            return true;
          }
          return app.variants.some((v) => {
            const desc = this.getDescription(v).toLowerCase();
            return (
              (v.name || "").toLowerCase().includes(q) ||
              (v.developer || "").toLowerCase().includes(q) ||
              desc.includes(q) ||
              (v.forges || []).some((f) => f.toLowerCase().includes(q))
            );
          });
        });
      }

      if (this.showFilters) {
        if (this.selectedCategory !== "all") {
          list = list.filter((a) =>
            (a.categories || []).includes(this.selectedCategory)
          );
        }
        if (this.selectedForge !== "all") {
          list = list.filter((a) =>
            a.variants.some((v) =>
              (v.forges || []).includes(this.selectedForge)
            )
          );
        }
        if (this.selectedTier !== "all") {
          list = list.filter((a) =>
            a.variants.some((v) => v.kind === this.selectedTier)
          );
        }
      }

      if (this.selectedSort === "updated") {
        list.sort((a, b) => b.latestRelease.localeCompare(a.latestRelease));
      } else if (this.selectedSort === "stars") {
        list.sort(
          (a, b) =>
            (b.stars || 0) - (a.stars || 0) || b.bestQuality - a.bestQuality
        );
      } else if (this.selectedSort === "name") {
        list.sort((a, b) =>
          (a.primary.name || a.id).localeCompare(b.primary.name || b.id)
        );
      } else {
        list.sort(
          (a, b) =>
            b.bestQuality - a.bestQuality ||
            Number(Boolean(b.official)) - Number(Boolean(a.official)) ||
            (b.stars || 0) - (a.stars || 0) ||
            b.latestRelease.localeCompare(a.latestRelease)
        );
      }
      return list;
    },
    visibleApps() {
      if (this.maxItems > 0) {
        return this.filteredApps.slice(0, this.maxItems);
      }
      return this.filteredApps.slice(0, this.pageLimit);
    },
  },
  watch: {
    searchQuery() {
      this.pageLimit = this.pageSize;
    },
    selectedCategory() {
      this.pageLimit = this.pageSize;
    },
    selectedForge() {
      this.pageLimit = this.pageSize;
    },
    selectedTier() {
      this.pageLimit = this.pageSize;
    },
    includeTestingOnly() {
      this.pageLimit = this.pageSize;
    },
  },
  methods: {
    formatCategory(cat) {
      const key = "software_center.app_categories." + cat;
      if (this.$te(key)) {
        return this.$t(key);
      }
      return cat
        .replace(/[_-]/g, " ")
        .replace(/^./, (letter) => letter.toUpperCase());
    },
    getDescription(variant) {
      const lang = this.$root.$i18n ? this.$root.$i18n.locale : "en";
      const desc = variant.description || {};
      const text = desc[lang] || desc.en || Object.values(desc)[0] || "";
      if (text.length < 60 && variant.about) {
        return variant.about;
      }
      return text;
    },
    getLogoUrl(app) {
      const logo = app.primary && app.primary.logo;
      if (isSafeHttpUrl(logo)) {
        return logo;
      }
      return require("@/assets/module_default_logo.png");
    },
    onLogoError(event) {
      event.target.onerror = null;
      event.target.src = require("@/assets/module_default_logo.png");
    },
    getDeveloperSummary(app) {
      if (app.variants.length <= 1) {
        return app.primary.developer;
      }
      const names = app.variants.map((v) => v.developer);
      if (names.length <= 2) {
        return names.join(", ");
      }
      return `${names.slice(0, 2).join(", ")} +${names.length - 2}`;
    },
    canInstallVariant(variant) {
      return Boolean(
        variant &&
          variant.primaryForge &&
          (variant.stable || variant.testing) &&
          variant.min_core_ok &&
          !variant.blocked_by_subscription
      );
    },
    clearFilters() {
      this.selectedCategory = "all";
      this.selectedForge = "all";
      this.selectedTier = "all";
      this.selectedSort = "quality";
      this.includeTestingOnly = false;
      this.pageLimit = this.pageSize;
      this.$emit("clearSearch");
    },
  },
};
</script>

<style scoped lang="scss">
@import "../../styles/carbon-utils";

.filter-tile {
  margin-bottom: $spacing-05;
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: $spacing-04;
}

@media (max-width: $breakpoint-large) {
  .filter-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: $breakpoint-medium) {
  .filter-grid {
    grid-template-columns: 1fr;
  }
}

.filter-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: $spacing-04;
  margin-top: $spacing-04;
  padding-top: $spacing-03;
  border-top: 1px solid $ui-03;
}

.filter-summary {
  display: flex;
  align-items: center;
  gap: $spacing-03;
  color: $text-02;
}

.discover-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}

.app-row {
  margin-top: $spacing-03;
  margin-bottom: $spacing-03;
}

.app-logo {
  width: 4rem;
  height: 4rem;
  flex-shrink: 0;
}

.app-logo img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.app-name {
  font-weight: bold;
}

.app-tags {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: $spacing-02;
}

.app-description {
  color: $text-02;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  min-height: 2.5rem;
}

.app-categories {
  color: $text-02;
  font-style: italic;
}

.app-repo-meta {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: $spacing-02;
}

.developer-name {
  color: $text-02;
  font-size: 0.875rem;
}

.app-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: $spacing-02;
  margin-top: auto;
}

.load-more-row {
  display: flex;
  justify-content: center;
  margin-top: $spacing-06;
}
</style>
