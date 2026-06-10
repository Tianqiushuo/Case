import { onUnmounted, watch, type Ref } from 'vue'

let lockCount = 0

export function lockBodyScroll() {
  lockCount += 1
  if (lockCount === 1) {
    document.body.style.overflow = 'hidden'
  }
}

export function unlockBodyScroll() {
  lockCount = Math.max(0, lockCount - 1)
  if (lockCount === 0) {
    document.body.style.overflow = ''
  }
}

export function useBodyScrollLock(active: Ref<boolean>) {
  watch(
    active,
    (value) => {
      if (value) lockBodyScroll()
      else unlockBodyScroll()
    },
    { immediate: true },
  )

  onUnmounted(() => {
    if (active.value) unlockBodyScroll()
  })
}
