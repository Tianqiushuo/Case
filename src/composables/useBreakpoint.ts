import { onMounted, onUnmounted, ref } from 'vue'

const MOBILE_MQ = '(max-width: 760px)'
const SMALL_MQ = '(max-width: 520px)'
const TABLET_MQ = '(max-width: 1024px)'

let sharedMobile = false
let sharedSmall = false
let sharedTablet = false
const listeners = new Set<() => void>()

function syncShared() {
  if (typeof window === 'undefined') return
  sharedMobile = window.matchMedia(MOBILE_MQ).matches
  sharedSmall = window.matchMedia(SMALL_MQ).matches
  sharedTablet = window.matchMedia(TABLET_MQ).matches
  listeners.forEach((fn) => fn())
}

if (typeof window !== 'undefined') {
  syncShared()
  window.matchMedia(MOBILE_MQ).addEventListener('change', syncShared)
  window.matchMedia(SMALL_MQ).addEventListener('change', syncShared)
  window.matchMedia(TABLET_MQ).addEventListener('change', syncShared)
}

export function useSharedBreakpoint() {
  const isMobile = ref(sharedMobile)
  const isSmall = ref(sharedSmall)
  const isTablet = ref(sharedTablet)

  const update = () => {
    isMobile.value = sharedMobile
    isSmall.value = sharedSmall
    isTablet.value = sharedTablet
  }

  onMounted(() => {
    update()
    listeners.add(update)
  })

  onUnmounted(() => {
    listeners.delete(update)
  })

  return { isMobile, isSmall, isTablet }
}
