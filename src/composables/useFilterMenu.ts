import { computed, ref } from 'vue'

const openMenuId = ref<string | null>(null)

export function useFilterMenu(menuId: string) {
  const isOpen = computed({
    get: () => openMenuId.value === menuId,
    set: (value: boolean) => {
      openMenuId.value = value ? menuId : openMenuId.value === menuId ? null : openMenuId.value
    },
  })

  function open() {
    openMenuId.value = menuId
  }

  function close() {
    if (openMenuId.value === menuId) openMenuId.value = null
  }

  function toggle() {
    isOpen.value = !isOpen.value
  }

  return { isOpen, open, close, toggle }
}
