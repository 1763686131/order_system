import { computed, ref, shallowRef } from 'vue'
import request from '@/api/request'

const productCountFields = ['total', 'enabled', 'disabled', 'lowStock']
const purchaseCountFields = ['overdueReceipts', 'pendingSupplier']

const requireData = (valid, value, label) => {
  if (!valid) throw new Error(`${label}数据格式无效`)
  return value
}

const createSection = (permission, path, parse, failureMessage, params) => ({
  permission,
  path,
  params,
  parse,
  failureMessage,
  data: shallowRef(null),
  error: ref(''),
  loading: ref(false),
  pending: null
})

export function useDashboardData({
  canReadOrders,
  canReadEmployees,
  canReadInventory,
  canReadFinishedProducts,
  canReadPurchaseInbound
}) {
  const sections = new Map([
    ['orders', createSection(canReadOrders, '/orders',
      data => requireData(Array.isArray(data), data, '订单'),
      '订单数据加载失败，请重试。', { activeStoresOnly: 1 })],
    ['employees', createSection(canReadEmployees, '/admin/employees',
      data => requireData(Array.isArray(data?.employees), data?.employees, '员工'),
      '员工数据加载失败，请重试。')],
    ['inventory', createSection(canReadInventory, '/admin/dashboard/inventory', data => requireData(
      data?.success && Number.isFinite(data.inventoryAmount) && (!canReadFinishedProducts.value
        || productCountFields.every(key => Number.isInteger(data.products?.[key]) && data.products[key] >= 0)),
      data, '库存概览'
    ), '库存数据加载失败，请重试。')],
    ['purchase', createSection(canReadPurchaseInbound, '/admin/dashboard/purchase-todos', data => requireData(
      data?.success && purchaseCountFields.every(key => data[key] === null || Number.isInteger(data[key])),
      data, '采购待办'
    ), '采购待办加载失败，请重试。')]
  ])
  const orderSection = sections.get('orders')
  const employeeSection = sections.get('employees')
  const inventorySection = sections.get('inventory')
  const purchaseSection = sections.get('purchase')
  const now = ref(new Date())
  const refreshedAt = ref(null)
  const loading = computed(() => [...sections.values()].some(section => section.loading.value))
  let pendingDashboard = null

  const loadSection = section => {
    if (!section?.permission.value) return Promise.resolve(false)
    if (section.pending) return section.pending.promise

    const pending = { controller: new AbortController() }
    const isCurrent = () => section.pending === pending && section.permission.value
    section.pending = pending
    section.loading.value = true
    section.error.value = ''
    pending.promise = (async () => {
      try {
        const data = await request.get(section.path, { params: section.params, signal: pending.controller.signal })
        if (!isCurrent()) return false
        section.data.value = section.parse(data)
        return true
      } catch (error) {
        if (isCurrent()) {
          section.data.value = null
          section.error.value = error?.response?.data?.message || error?.message || section.failureMessage
        }
        return false
      } finally {
        if (section.pending === pending) {
          section.pending = null
          section.loading.value = false
        }
      }
    })()
    return pending.promise
  }

  const loadDashboard = () => {
    if (pendingDashboard) return pendingDashboard
    now.value = new Date()
    const available = [...sections.values()].filter(section => section.permission.value)
    if (!available.length) return Promise.resolve(false)

    // Only a successful refresh of every available section advances the dashboard timestamp.
    const refresh = Promise.all(available.map(loadSection)).then(results => {
      if (pendingDashboard !== refresh || !results.every(Boolean)) return false
      refreshedAt.value = new Date()
      return true
    }).finally(() => {
      if (pendingDashboard === refresh) pendingDashboard = null
    })
    pendingDashboard = refresh
    return refresh
  }

  const retrySection = key => {
    const section = sections.get(key)
    if (section === orderSection && section.permission.value && !section.pending) now.value = new Date()
    return loadSection(section)
  }

  const resetDashboard = () => {
    pendingDashboard = null
    for (const section of sections.values()) {
      const pending = section.pending
      section.pending = null
      pending?.controller.abort()
      section.data.value = null
      section.error.value = ''
      section.loading.value = false
    }
    refreshedAt.value = null
  }

  return {
    orders: orderSection.data,
    employees: employeeSection.data,
    inventorySummary: inventorySection.data,
    purchaseTodos: purchaseSection.data,
    orderError: orderSection.error,
    employeeError: employeeSection.error,
    inventoryError: inventorySection.error,
    purchaseTodoError: purchaseSection.error,
    ordersLoading: orderSection.loading,
    employeesLoading: employeeSection.loading,
    inventoryLoading: inventorySection.loading,
    purchaseLoading: purchaseSection.loading,
    loading,
    now,
    refreshedAt,
    loadDashboard,
    retrySection,
    resetDashboard
  }
}
