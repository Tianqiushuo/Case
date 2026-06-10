<script setup lang="ts">
import { computed } from 'vue'
import type { CaseItem } from '../types/case'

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

const metaItems = computed(() => {
  const region = props.item.region || `${props.item.province} / ${props.item.city}`
  return [region, props.item.industry, props.displayScale(props.item), props.item.fame]
})

const productParts = computed(() =>
  props.item.product
    .split(/[、,，]/)
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 4),
)
</script>

<template>
  <component
    :is="clickable && item.type === 'standard' ? 'button' : 'article'"
    class="case-card"
    :class="{ active: clickable && active, 'case-card--static': !clickable || item.type === 'nonstandard' }"
    :type="clickable && item.type === 'standard' ? 'button' : undefined"
    :aria-disabled="!clickable || item.type === 'nonstandard' ? 'true' : undefined"
    @click="clickable && item.type === 'standard' && emit('open', item.id)"
  >
    <span class="rank">{{ rank }}</span>
    <span class="case-main">
      <span class="case-title-row">
        <span class="type-badge" :class="{ simple: item.type === 'nonstandard' }">
          {{ item.type === 'standard' ? '详细案例' : '精简案例' }}
        </span>
        <h3>{{ item.name }}</h3>
        <span class="case-meta">
          <span v-for="(meta, index) in metaItems" :key="index" class="case-meta-item">{{ meta }}</span>
        </span>
      </span>
      <p class="case-desc">{{ item.summary }}</p>
      <div v-if="item.tags.length" class="tags">
        <span v-for="tag in item.tags" :key="tag" class="tag">{{ tag }}</span>
      </div>
      <div v-if="productParts.length" class="product-tags">
        <span v-for="part in productParts" :key="part" class="product-tag">{{ part }}</span>
      </div>
    </span>
  </component>
</template>
