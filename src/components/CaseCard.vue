<script setup lang="ts">
import { computed } from 'vue'
import type { CaseItem } from '../types/case'
import { cleanIntroDisplay, shouldShowCustomerIntro } from '../utils/caseContent'
import { displayCustomerName } from '../utils/displayName'
import { formatProjectDate } from '../utils/formatDisplay'

const props = defineProps<{
  item: CaseItem
  rank: number
  active: boolean
  clickable: boolean
  displayScale: (item: CaseItem) => string
}>()

const emit = defineEmits<{
  open: [id: number]
}>()

const mergedPills = computed(() => {
  const region = props.item.region || `${props.item.province} / ${props.item.city}`
  const meta = [region, props.item.industry, props.displayScale(props.item), props.item.fame].filter(
    (value) => value && value !== '未标注',
  )
  const seen = new Set<string>()
  const pills: string[] = []
  for (const value of [...meta, ...props.item.tags]) {
    const text = value.trim()
    if (!text || seen.has(text)) continue
    seen.add(text)
    pills.push(text)
  }
  return pills
})

const productParts = computed(() =>
  props.item.product
    .split(/[、,，]/)
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 4),
)

const showCardSummary = computed(() =>
  shouldShowCustomerIntro(props.item.projectBackground, props.item.summary),
)

const customerName = computed(() =>
  displayCustomerName(props.item.name, props.item.projectBackground || props.item.summary),
)

const isOpenable = computed(() => props.clickable && props.item.type === 'standard')

function onCardClick() {
  if (isOpenable.value) emit('open', props.item.id)
}
</script>

<template>
  <article
    class="case-card"
    :class="{
      active: isOpenable && active,
      'case-card--clickable': isOpenable,
      'case-card--static': !isOpenable,
    }"
    :role="isOpenable ? 'button' : undefined"
    :tabindex="isOpenable ? 0 : undefined"
    @click="onCardClick"
    @keydown.enter.prevent="onCardClick"
    @keydown.space.prevent="onCardClick"
  >
    <span class="rank">{{ rank }}</span>
    <span class="case-main">
      <span class="case-title-row">
        <span class="type-badge" :class="{ simple: item.type === 'nonstandard' }">
          {{ item.type === 'standard' ? '详细案例' : '精简案例' }}
        </span>
        <h3>{{ customerName }}</h3>
      </span>
      <span v-if="mergedPills.length" class="case-meta">
        <span v-for="pill in mergedPills" :key="pill" class="case-meta-item">{{ pill }}</span>
      </span>
      <span v-if="item.projectTime || item.type === 'standard'" class="case-meta case-meta--sale">
        <span v-if="item.projectTime" class="case-meta-item">建设时间 {{ formatProjectDate(item.projectTime) }}</span>
        <span v-if="item.type === 'standard'" class="case-meta-item">销售 {{ item.salesOwner || '未标注' }}</span>
      </span>
      <p v-if="showCardSummary" class="case-desc case-desc--clamped">
        {{ cleanIntroDisplay(item.projectBackground || item.summary, customerName) }}
      </p>
      <div v-if="productParts.length" class="product-tags">
        <span v-for="part in productParts" :key="part" class="product-tag">{{ part }}</span>
      </div>
    </span>
  </article>
</template>
