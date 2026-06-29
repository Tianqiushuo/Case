<script setup lang="ts">
import { computed, toRef } from 'vue'
import { useBodyScrollLock } from '../composables/useBodyScrollLock'
import type { CaseItem } from '../types/case'
import { buildCaseDetailSections } from '../utils/caseDetailSections'
import { displayCustomerName } from '../utils/displayName'
import { formatProjectDate } from '../utils/formatDisplay'
import DetailContent from './DetailContent.vue'

const props = defineProps<{
  open: boolean
  item: CaseItem | null
  displayScale: (item: CaseItem) => string
  sharing?: boolean
}>()

const emit = defineEmits<{
  close: []
  viewSource: []
  share: []
}>()

useBodyScrollLock(toRef(props, 'open'))

const drawerActions = computed(
  () => props.item?.type === 'standard' && Boolean(props.item?.imageReady),
)

const companyName = computed(() => displayCustomerName(props.item?.name))

const detailSections = computed(() =>
  props.item ? buildCaseDetailSections(props.item, companyName.value) : [],
)

const detailPills = computed(() => {
  if (!props.item) return []
  const region = props.item.region || `${props.item.province} / ${props.item.city}`
  const skip = new Set(
    [region, props.item.product, props.displayScale(props.item)].filter(
      (value) => value && value !== '未标注产品',
    ),
  )
  const seen = new Set<string>()
  const pills: string[] = []
  for (const value of [props.item.fame, ...props.item.tags]) {
    const text = (value || '').trim()
    if (!text || text === '未标注' || skip.has(text) || seen.has(text)) continue
    seen.add(text)
    pills.push(text)
  }
  return pills
})

const caseBuildTime = computed(() => formatProjectDate(props.item?.projectTime))
const salesOwner = computed(() => (props.item?.salesOwner || '').trim())
const showCaseMeta = computed(() => Boolean(caseBuildTime.value || props.item?.type === 'standard'))
const shareBusy = computed(() => Boolean(props.sharing))
const salesOwnerLabel = computed(() => salesOwner.value || '未标注')
</script>

<template>
  <div class="drawer-mask" :class="{ open }" :aria-hidden="!open" @click.self="emit('close')">
    <aside v-if="item" class="drawer" role="dialog" aria-modal="true" :aria-labelledby="'drawerTitle'">
      <div class="drawer-head">
        <div>
          <h2 id="drawerTitle">{{ companyName }}</h2>
          <p>{{ item.region || `${item.province} / ${item.city}` }} · {{ item.industry }} · {{ displayScale(item) }}</p>
          <p v-if="showCaseMeta" class="drawer-head-meta case-sale-meta">
            <span v-if="caseBuildTime" class="case-sale-meta-item">
              <i class="fa-regular fa-calendar" aria-hidden="true" />
              案例建设时间：{{ caseBuildTime }}
            </span>
            <span class="case-sale-meta-item" :class="{ 'case-sale-meta-item--muted': !salesOwner }">
              <i class="fa-regular fa-user" aria-hidden="true" />
              销售人：{{ salesOwnerLabel }}
            </span>
          </p>
        </div>
        <button class="close" type="button" aria-label="关闭" @click="emit('close')">×</button>
      </div>

      <div class="drawer-body">
        <template v-if="item.type === 'standard'">
          <div class="hero-card">
            <h3>{{ companyName }}</h3>
            <p>
              {{ item.industry }} · {{ displayScale(item) }}
              <template v-if="item.product && item.product !== '未标注产品'"> · {{ item.product }}</template>
            </p>
            <div class="detail-tags">
              <span class="detail-tag">{{ item.region || `${item.province} / ${item.city}` }}</span>
              <span v-if="item.product && item.product !== '未标注产品'" class="detail-tag">{{ item.product }}</span>
              <span class="detail-tag">{{ displayScale(item) }}</span>
              <span v-for="pill in detailPills" :key="pill" class="detail-tag">{{ pill }}</span>
            </div>
            <div v-if="showCaseMeta" class="case-sale-meta">
              <span v-if="caseBuildTime" class="case-sale-meta-item">
                <i class="fa-regular fa-calendar" aria-hidden="true" />
                案例建设时间：{{ caseBuildTime }}
              </span>
              <span class="case-sale-meta-item" :class="{ 'case-sale-meta-item--muted': !salesOwner }">
                <i class="fa-regular fa-user" aria-hidden="true" />
                销售人：{{ salesOwnerLabel }}
              </span>
            </div>
          </div>

          <div class="detail-modules">
            <section
              v-for="(section, index) in detailSections"
              :key="`${section.moduleClass}-${index}-${section.title}`"
              class="detail-module"
              :class="section.moduleClass"
            >
              <div class="module-content">
                <h3 v-if="section.title">{{ section.title }}</h3>
                <div
                  v-if="section.showSolutionImage && item.imagePath"
                  class="solution-block"
                >
                  <div class="solution-image has-image">
                    <img :src="item.imagePath" :alt="`${companyName}解决方案页面`" />
                  </div>
                  <div v-if="section.content" class="solution-text">
                    <DetailContent :content="section.content" />
                    <p class="solution-hint">
                      方案拓扑与部署示意已随案例资料沉淀，可用于客户沟通和内部复盘。
                    </p>
                  </div>
                </div>
                <DetailContent v-else-if="section.content" :content="section.content" />
              </div>
            </section>
          </div>
        </template>

        <template v-else>
          <div class="hero-card">
            <h3>{{ companyName }}</h3>
            <p>{{ item.industry }} · {{ displayScale(item) }} · {{ item.product }}</p>
            <div class="detail-tags">
              <span class="detail-tag">{{ item.region || `${item.province} / ${item.city}` }}</span>
              <span class="detail-tag">{{ item.source || '线索池' }}</span>
            </div>
          </div>

          <div class="detail-modules">
            <section
              v-for="(section, index) in detailSections"
              :key="`nonstandard-${index}-${section.title}`"
              class="detail-module intro"
            >
              <div class="module-content">
                <h3 v-if="section.title">{{ section.title }}</h3>
                <DetailContent :content="section.content" />
              </div>
            </section>
          </div>
        </template>
      </div>

      <div v-if="drawerActions" class="drawer-actions drawer-actions--sticky">
        <button
          class="plain-button plain-button--source"
          type="button"
          :disabled="!item.imageReady"
          :title="item.imageReady ? '在新标签页打开案例 PDF' : '该案例暂无原始附件'"
          @click.stop.prevent="emit('viewSource')"
        >
          <i class="fa-regular fa-file-pdf" aria-hidden="true" />
          查看原始资料
        </button>
        <button
          class="primary-button"
          type="button"
          :disabled="!item.imageReady || shareBusy"
          :title="item.imageReady ? '分享案例 PDF 至企业微信/微信' : '该案例暂无原始附件'"
          @click="emit('share')"
        >
          <i class="fa-solid fa-share-nodes" aria-hidden="true" />
          {{ shareBusy ? '分享中...' : '分享' }}
        </button>
      </div>
    </aside>
  </div>
</template>
