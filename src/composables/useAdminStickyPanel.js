import {
  computed,
  inject,
  nextTick,
  onBeforeUnmount,
  onMounted,
  provide,
  ref,
  shallowRef
} from 'vue'

const adminStickyPanelKey = Symbol('adminStickyPanel')
const MOBILE_QUERY = '(max-width: 780px)'

export function provideAdminStickyPanel(mainContentRef, headerRef) {
  const activePanel = shallowRef(null)
  const pinned = ref(false)
  const expanded = ref(false)
  const placeholderHeight = ref(0)
  const geometry = ref({ left: 0, top: 0, width: 0, maxHeight: 0, scrollable: false })
  const isMobile = ref(typeof window !== 'undefined' && window.matchMedia(MOBILE_QUERY).matches)
  let resizeObserver = null
  let mobileQueryList = null

  // 手机端：面板默认完全隐藏，只能通过顶栏下方的按钮展开/收起
  const headerToggleOnly = computed(() =>
    isMobile.value && Boolean(activePanel.value?.mobileHeaderToggle)
  )

  const updatePosition = () => {
    const container = mainContentRef.value
    const header = headerRef.value
    const content = activePanel.value?.contentRef.value
    if (!container || !header || !content) return

    const rect = container.getBoundingClientRect()
    const padding = getComputedStyle(container)
    const leftPadding = parseFloat(padding.paddingLeft) || 0
    const rightPadding = parseFloat(padding.paddingRight) || 0
    const top = header.getBoundingClientRect().bottom
    const maxHeight = Math.max(0, window.innerHeight - top - 12)
    const nextGeometry = {
      left: rect.left + container.clientLeft + leftPadding,
      top,
      width: container.clientWidth - leftPadding - rightPadding,
      maxHeight,
      scrollable: content.scrollHeight > maxHeight
    }
    if (Object.keys(nextGeometry).some(key => geometry.value[key] !== nextGeometry[key])) {
      geometry.value = nextGeometry
    }
  }

  const restore = () => {
    if (pinned.value) activePanel.value?.onRestore?.()
    pinned.value = false
    expanded.value = false
  }

  const collapse = () => {
    if (!expanded.value) return
    expanded.value = false
    activePanel.value?.onCollapse?.()
  }

  const reset = () => {
    collapse()
    restore()
    placeholderHeight.value = 0
    if (mainContentRef.value) mainContentRef.value.scrollTop = 0
  }

  const handleScroll = () => {
    const panel = activePanel.value
    const scrollTop = mainContentRef.value?.scrollTop || 0
    if (!panel) return

    // 移动端输入筛选条件或聚焦输入框也会引发滚动，只响应面板外的操作。
    if (headerToggleOnly.value) return

    if (scrollTop <= 0) {
      restore()
      return
    }

    collapse()
    if (!pinned.value && scrollTop > (panel.threshold ?? 24)) {
      // Preserve the list's layout while its filter panel is displayed below the header.
      placeholderHeight.value = panel.placeholderRef.value.getBoundingClientRect().height
      updatePosition()
      panel.onPin?.()
      pinned.value = true
      expanded.value = false
      panel.onCollapse?.()
    }
  }

  const handleWheel = event => {
    if (headerToggleOnly.value && activePanel.value?.contentRef.value?.contains(event.target)) return
    if (event.deltaX || event.deltaY) collapse()
  }

  const expand = () => {
    if (!activePanel.value || !(pinned.value || headerToggleOnly.value)) return
    expanded.value = true
    activePanel.value.onExpand?.()
    nextTick(updatePosition)
  }

  const toggle = () => (expanded.value ? collapse() : expand())

  // 手机端点击面板和顶栏按钮以外的地方时收起
  const handleOutsidePointerDown = event => {
    if (!headerToggleOnly.value || !expanded.value) return
    const content = activePanel.value?.contentRef.value
    if (content?.contains(event.target) || event.target.closest?.('.sticky-panel-toggle')) return
    collapse()
  }

  const handleMobileQueryChange = event => {
    isMobile.value = event.matches
    restore()
    nextTick(handleScroll)
  }

  const register = panel => {
    restore()
    resizeObserver?.disconnect()
    activePanel.value = panel
    resizeObserver = new ResizeObserver(updatePosition)
    for (const element of [
      mainContentRef.value,
      headerRef.value,
      panel.contentRef.value
    ]) {
      if (element) resizeObserver.observe(element)
    }
    nextTick(() => {
      if (activePanel.value !== panel) return
      updatePosition()
      handleScroll()
    })

    return () => {
      if (activePanel.value !== panel) return
      restore()
      resizeObserver?.disconnect()
      resizeObserver = null
      activePanel.value = null
    }
  }

  const placeholderStyle = computed(() =>
    pinned.value && !headerToggleOnly.value ? { height: `${placeholderHeight.value}px` } : {}
  )
  const contentStyle = computed(() => {
    if (!pinned.value && !headerToggleOnly.value) return {}
    if (!expanded.value) return { display: 'none' }
    return {
      position: 'fixed',
      // 手机端展开时给顶栏下方的收起按钮留出位置，避免盖住面板内容
      paddingTop: headerToggleOnly.value ? '30px' : undefined,
      top: `${geometry.value.top}px`,
      left: `${geometry.value.left}px`,
      width: `${geometry.value.width}px`,
      maxHeight: `${geometry.value.maxHeight}px`,
      overflowY: geometry.value.scrollable ? 'auto' : undefined,
      zIndex: 80
    }
  })

  provide(adminStickyPanelKey, {
    activePanel,
    pinned,
    placeholderStyle,
    contentStyle,
    reset,
    register
  })
  onMounted(() => {
    window.addEventListener('resize', updatePosition)
    document.addEventListener('pointerdown', handleOutsidePointerDown, true)
    mobileQueryList = window.matchMedia(MOBILE_QUERY)
    mobileQueryList.addEventListener?.('change', handleMobileQueryChange)
  })
  onBeforeUnmount(() => {
    window.removeEventListener('resize', updatePosition)
    document.removeEventListener('pointerdown', handleOutsidePointerDown, true)
    mobileQueryList?.removeEventListener?.('change', handleMobileQueryChange)
    resizeObserver?.disconnect()
  })

  return {
    // 手机端按钮常驻，用来展开和收起；桌面端只在固定后、未展开时出现
    visible: computed(() => Boolean(activePanel.value) &&
      (headerToggleOnly.value || (pinned.value && !expanded.value))),
    expanded,
    panelId: computed(() => activePanel.value?.id),
    buttonLabel: computed(() =>
      `${expanded.value ? '收起' : '展开'}${activePanel.value?.label || '筛选栏'}`
    ),
    handleScroll,
    handleWheel,
    expand: toggle
  }
}

export function useAdminStickyPanel(placeholderRef, contentRef, options = {}) {
  const controller = inject(adminStickyPanelKey, null)
  const panel = { ...options, placeholderRef, contentRef }
  const isActive = computed(() => controller?.activePanel.value === panel)
  let unregister = null

  onMounted(() => {
    if (placeholderRef.value && contentRef.value) {
      unregister = controller?.register(panel)
    }
  })
  onBeforeUnmount(() => unregister?.())

  return {
    reset: () => {
      if (isActive.value) controller.reset()
    },
    pinned: computed(() => isActive.value && controller.pinned.value),
    placeholderStyle: computed(() => isActive.value ? controller.placeholderStyle.value : {}),
    contentStyle: computed(() => isActive.value ? controller.contentStyle.value : {})
  }
}
