import { computed, nextTick, onBeforeUnmount, ref, shallowRef, useId, watch } from 'vue'
import request from '@/api/request'

const TITLES = {
  contactPerson: '历史联系人',
  logisticsService: '物流服务',
  packaging: '包装方式'
}
const ADD_PACKAGING_OPTION = { value: '+新增包装', create: true }

const matchText = value => String(value || '').normalize('NFKC').toLowerCase()

export function useSalesOrderHistory(ui, enabled) {
  const field = ref('')
  const query = ref('')
  const activeIndex = ref(-1)
  const panel = shallowRef(null)
  const position = ref({})
  const data = shallowRef(null)
  const loading = ref(false)
  const error = ref('')
  const listId = useId()
  let anchor = null
  let pendingRequest = null
  let selectOnClick = false

  const hasCustomer = computed(() => Boolean(ui.form.storeId && ui.form.customerId))
  const productUsage = computed(() => data.value?.productUsage)
  const variantUsage = computed(() => data.value?.variantUsage || {})
  const isContact = computed(() => field.value === 'contactPerson')
  const title = computed(() => TITLES[field.value])
  const valueOptions = computed(() => {
    if (!field.value) return []
    let rows
    if (isContact.value) {
      rows = (data.value?.contacts || []).map(({ name, phone, address }) => ({
        key: JSON.stringify([name, phone, address]), value: name, phone, address
      }))
    } else {
      const packaging = field.value === 'packaging'
      const saved = new Set((packaging ? data.value?.packagingOptions : data.value?.logisticsServices) || [])
      const presets = packaging ? ui.packagingOptions : ui.logisticsServiceOptions
      rows = [...new Set([...saved, ...presets])].map(value => ({ key: value, value, historical: saved.has(value) }))
    }

    const tokens = matchText(query.value).trim().split(/\s+/).filter(Boolean)
    if (!tokens.length) return rows
    return rows.filter(({ value, phone, address }) => {
      const text = matchText([value, phone, address].filter(Boolean).join(' '))
      const digits = matchText(phone).replace(/\D/g, '')
      return tokens.every(token => text.includes(token) || (/^\d+$/.test(token) && digits.includes(token)))
    })
  })
  const addPackagingOption = computed(() => field.value === 'packaging' ? ADD_PACKAGING_OPTION : null)
  const options = computed(() => addPackagingOption.value
    ? [...valueOptions.value, addPackagingOption.value]
    : valueOptions.value)

  const emptyLabel = computed(() => query.value.trim()
    ? '没有匹配项，可继续手动填写'
    : '暂无历史联系人，可手动填写')

  const load = async () => {
    if (!enabled.value || !hasCustomer.value || data.value) return
    if (pendingRequest) return pendingRequest.promise
    const controller = new AbortController()
    pendingRequest = controller
    loading.value = true
    error.value = ''
    try {
      controller.promise = request.get('/orders/customer-history', {
        params: { storeId: ui.form.storeId, customerId: ui.form.customerId },
        signal: controller.signal
      }).then(response => {
        if (pendingRequest === controller) data.value = response
      }).catch(problem => {
        if (pendingRequest === controller) error.value = problem.response?.data?.message || '历史记录加载失败，重新点开可重试'
      })
      await controller.promise
    } catch (problem) {
      if (pendingRequest === controller) {
        error.value = problem.response?.data?.message || '历史记录加载失败，重新点开可重试'
      }
    } finally {
      if (pendingRequest === controller) {
        pendingRequest = null
        loading.value = false
      }
    }
  }

  const close = () => {
    field.value = ''
    query.value = ''
    activeIndex.value = -1
    anchor = null
    selectOnClick = false
  }

  const reset = () => {
    close()
    const controller = pendingRequest
    pendingRequest = null
    controller?.abort()
    data.value = null
    loading.value = false
    error.value = ''
  }
  watch([() => ui.form.storeId, () => ui.form.customerId, () => ui.userStore?.id, enabled], () => {
    reset()
    void load()
  }, { immediate: true })
  onBeforeUnmount(reset)

  const placePanel = () => {
    if (!anchor) return
    const rect = anchor.getBoundingClientRect()
    const viewport = window.visualViewport
    const edge = 8
    const top = (viewport?.offsetTop || 0) + edge
    const left = (viewport?.offsetLeft || 0) + edge
    const bottom = top + (viewport?.height || window.innerHeight) - edge * 2
    const widthLimit = (viewport?.width || window.innerWidth) - edge * 2
    if (rect.bottom <= top || rect.top >= bottom) {
      close()
      return
    }
    const gap = 4
    const below = bottom - rect.bottom - gap
    const above = rect.top - top - gap
    const openAbove = below < 185 && above > below
    const width = Math.min(widthLimit, Math.max(rect.width, isContact.value ? 350 : 240))
    position.value = {
      left: `${Math.min(Math.max(rect.left, left), left + widthLimit - width)}px`,
      width: `${width}px`,
      maxHeight: `${Math.max(0, Math.min(300, openAbove ? above : below))}px`,
      top: openAbove ? 'auto' : `${rect.bottom + gap}px`,
      bottom: openAbove ? `${window.innerHeight - rect.top + gap}px` : 'auto'
    }
  }

  watch(() => Boolean(field.value), (open, _, onCleanup) => {
    if (!open) return
    const viewport = window.visualViewport
    let frame = 0
    const schedulePosition = event => {
      if (event.target instanceof Node && panel.value?.contains(event.target)) return
      if (!frame) frame = requestAnimationFrame(() => { frame = 0; placePanel() })
    }
    const handleOutside = event => {
      if (!anchor?.contains(event.target) && !panel.value?.contains(event.target)) close()
    }
    document.addEventListener('pointerdown', handleOutside)
    window.addEventListener('resize', schedulePosition)
    window.addEventListener('scroll', schedulePosition, true)
    viewport?.addEventListener('resize', schedulePosition)
    viewport?.addEventListener('scroll', schedulePosition)
    onCleanup(() => {
      cancelAnimationFrame(frame)
      document.removeEventListener('pointerdown', handleOutside)
      window.removeEventListener('resize', schedulePosition)
      window.removeEventListener('scroll', schedulePosition, true)
      viewport?.removeEventListener('resize', schedulePosition)
      viewport?.removeEventListener('scroll', schedulePosition)
    })
  })

  const open = (key, input) => {
    if (field.value === key) return false
    ui.closeCustomerDropdown?.()
    anchor = input
    field.value = key
    query.value = ''
    activeIndex.value = -1
    placePanel()
    void load()
    return true
  }

  const pick = option => {
    const key = field.value
    if (!key || !enabled.value) return
    close()
    if (option.create) {
      void ui.handlePackagingChange()
      return
    }
    ui.form[key] = option.value
    ui.dismissValidationHint?.(key)
    if (key === 'contactPerson') {
      ui.form.contactPhone = option.phone
      ui.form.contactAddress = option.address
      ui.dismissValidationHint?.('contactPhone')
    }
  }

  const setPanel = element => { panel.value = element }
  const optionId = index => `${listId}-${index}`
  const inputBindings = key => {
    const available = enabled.value && (key !== 'contactPerson' || hasCustomer.value)
    if (!available) return {}
    const expanded = field.value === key
    return {
      role: 'combobox',
      'aria-autocomplete': 'list',
      'aria-expanded': expanded,
      'aria-controls': expanded ? listId : undefined,
      'aria-activedescendant': expanded && activeIndex.value >= 0 ? optionId(activeIndex.value) : undefined,
      onPointerdown: () => { selectOnClick = field.value !== key },
      onFocus: event => { if (open(key, event.currentTarget)) event.currentTarget.select() },
      onClick: event => {
        if (open(key, event.currentTarget) || selectOnClick) event.currentTarget.select()
        selectOnClick = false
      },
      onBlur: () => { if (field.value === key) close() },
      onInput: event => {
        if (event.isComposing || event.target.composing) return
        const value = event.target.value
        open(key, event.currentTarget)
        query.value = value
        activeIndex.value = -1
      },
      onKeydown: event => {
        if (event.isComposing || event.keyCode === 229) return
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
          event.preventDefault()
          open(key, event.currentTarget)
          const count = options.value.length
          if (!count) return
          const direction = event.key === 'ArrowDown' ? 1 : -1
          activeIndex.value = activeIndex.value < 0
            ? (direction > 0 ? 0 : count - 1)
            : (activeIndex.value + direction + count) % count
          nextTick(() => document.getElementById(optionId(activeIndex.value))?.scrollIntoView({ block: 'nearest' }))
        } else if (field.value === key && event.key === 'Escape') {
          event.preventDefault()
          event.stopPropagation()
          close()
        } else if (field.value === key && event.key === 'Enter') {
          event.preventDefault()
          const option = options.value[activeIndex.value]
          if (option) pick(option)
          else close()
        }
      }
    }
  }

  return {
    field, isContact, title, listId, addPackagingOption, valueOptions, emptyLabel, loading, error,
    position, activeIndex, setPanel, optionId, inputBindings, pick, close, productUsage, variantUsage, load
  }
}
