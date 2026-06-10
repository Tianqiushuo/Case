<script setup lang="ts">
import { computed, toRef } from 'vue'
import { useBodyScrollLock } from '../composables/useBodyScrollLock'
import type { CaseItem } from '../types/case'
import DetailContent from './DetailContent.vue'

const props = defineProps<{
  open: boolean
  item: CaseItem | null
  displayScale: (item: CaseItem) => string
  downloading: boolean
}>()

const emit = defineEmits<{
  close: []
  viewSource: []
  share: []
}>()

const defaultRequirements =
  '客户需要支撑多点位接入、统一策略管理和稳定运维，同时兼顾终端体验、安全准入与后续扩展。'

useBodyScrollLock(toRef(props, 'open'))

const drawerActions = computed(() => props.item?.type === 'standard')
</script>

<template>
  <div class="drawer-mask" :class="{ open }" :aria-hidden="!open" @click.self="emit('close')">
    <aside v-if="item" class="drawer" role="dialog" aria-modal="true" :aria-labelledby="'drawerTitle'">
      <div class="drawer-head">
        <div>
          <h2 id="drawerTitle">{{ item.name }}</h2>
          <p>{{ item.region || `${item.province} / ${item.city}` }} · {{ item.industry }} · {{ displayScale(item) }}</p>
        </div>
        <button class="close" type="button" aria-label="关闭" @click="emit('close')">×</button>
      </div>

      <div class="drawer-body">
        <template v-if="item.type === 'standard'">
          <div class="hero-card">
            <h3>{{ item.name }}</h3>
            <p>{{ item.industry }} · {{ displayScale(item) }} · {{ item.product }}</p>
            <div class="detail-tags">
              <span class="detail-tag">{{ item.region || `${item.province} / ${item.city}` }}</span>
              <span class="detail-tag">{{ item.product }}</span>
              <span class="detail-tag">{{ displayScale(item) }}</span>
            </div>
          </div>

          <div class="detail-modules">
            <section class="detail-module intro">
              <span class="module-icon">介</span>
              <div class="module-content">
                <h3>客户简介</h3>
                <DetailContent :content="item.projectBackground || item.summary" />
              </div>
            </section>

            <section class="detail-module need">
              <span class="module-icon">需</span>
              <div class="module-content">
                <h3>客户需求</h3>
                <DetailContent :content="item.requirements" :fallback="defaultRequirements" />
              </div>
            </section>

            <section v-if="item.solution || item.imagePath" class="detail-module solution">
              <span class="module-icon">案</span>
              <div class="module-content">
                <h3>方案介绍</h3>
                <div class="solution-block" :class="{ 'solution-block--full': !item.imagePath }">
                  <div v-if="item.imagePath" class="solution-image has-image">
                    <img :src="item.imagePath" :alt="`${item.name}解决方案页面`" />
                  </div>
                  <div class="solution-copy" :class="{ 'solution-copy--full': !item.imagePath }">
                    <DetailContent
                      :content="item.solution"
                      :fallback="`围绕${item.product}构建统一接入与集中管理方案，按院区、楼宇或病区分层部署。`"
                    />
                    <p v-if="item.imagePath" class="solution-hint">
                      方案拓扑与部署示意已随案例资料沉淀，可用于客户沟通和内部复盘。
                    </p>
                  </div>
                </div>
              </div>
            </section>

            <section class="detail-module effect">
              <span class="module-icon">效</span>
              <div class="module-content">
                <h3>方案效果</h3>
                <DetailContent :content="item.value" />
              </div>
            </section>
          </div>
        </template>

        <template v-else>
          <div class="hero-card">
            <h3>{{ item.name }}</h3>
            <p>{{ item.industry }} · {{ displayScale(item) }} · {{ item.product }}</p>
            <div class="detail-tags">
              <span class="detail-tag">{{ item.region || `${item.province} / ${item.city}` }}</span>
              <span class="detail-tag">{{ item.source || '线索池' }}</span>
            </div>
          </div>

          <div class="detail-modules">
            <section class="detail-module intro">
              <span class="module-icon">介</span>
              <div class="module-content">
                <h3>客户简介</h3>
                <DetailContent :content="item.summary" />
              </div>
            </section>
          </div>
        </template>
      </div>

      <div v-if="drawerActions" class="drawer-actions drawer-actions--sticky">
        <button
          class="plain-button"
          type="button"
          :disabled="!item.imageReady"
          @click="emit('viewSource')"
        >
          查看原始资料
        </button>
        <button
          class="primary-button"
          type="button"
          :disabled="!item.imageReady || downloading"
          @click="emit('share')"
        >
          {{ downloading ? '下载中...' : '分享' }}
        </button>
      </div>
    </aside>
  </div>
</template>
