<template>
  <div class="dashboard-page">
    <header class="dashboard-header">
      <div class="hero-copy">
        <p class="hero-eyebrow"><LayoutDashboard :size="15" aria-hidden="true" />业务工作台</p>
        <h1>经营概览</h1>
        <p class="hero-meta">
          <span>{{ todayLabel }}</span>
          <span v-if="refreshedAt" class="hero-updated">上次整页更新 · {{ formatTime(refreshedAt) }}</span>
        </p>
      </div>
      <div v-if="canRefresh || canCreateOrder" class="hero-actions">
        <RouterLink v-if="canCreateOrder" class="hero-action primary-action" to="/admin/sales/create">
          <Plus :size="18" aria-hidden="true" />
          新增订单
        </RouterLink>
        <button
          v-if="canRefresh"
          class="hero-action refresh-action"
          type="button"
          :disabled="loading"
          @click="refreshDashboard"
        >
          <RefreshCw :size="16" :class="{ spinning: refreshing }" aria-hidden="true" />
          {{ refreshing ? '刷新中…' : '刷新数据' }}
        </button>
      </div>
      <p class="visually-hidden" role="status">{{ refreshStatus }}</p>
    </header>

    <section class="summary-grid" aria-label="经营摘要" :aria-busy="ordersLoading || inventoryLoading">
      <article v-for="stat in summaryStats" :key="stat.key" class="summary-item">
        <div class="summary-top">
          <span class="summary-label">{{ stat.label }}</span>
          <span class="summary-icon" :class="`tone-${stat.tone}`">
            <component :is="stat.icon" :size="18" aria-hidden="true" />
          </span>
        </div>
        <strong class="summary-value">{{ stat.value }}</strong>
        <div class="summary-detail" :class="{ 'error-text': stat.error }">
          <small :role="stat.key === 'inventory' && stat.error && !canReadFinishedProducts ? 'alert' : undefined">
            {{ stat.detail }}
          </small>
          <button
            v-if="stat.key === 'inventory' && stat.error && !canReadFinishedProducts"
            class="retry-action"
            type="button"
            :disabled="inventoryLoading"
            @click="retrySection('inventory')"
          >{{ inventoryLoading ? '重试中…' : '重试库存' }}</button>
        </div>
      </article>
    </section>

    <div class="dashboard-columns work-grid">
      <section class="dashboard-panel todo-panel" aria-labelledby="dashboard-todo-title">
        <header class="panel-header">
          <div>
            <h2 id="dashboard-todo-title">业务待办</h2>
            <p>按当前账号权限展示，查看对应记录</p>
          </div>
          <span class="panel-emblem todo-emblem"><ClipboardList :size="19" aria-hidden="true" /></span>
        </header>

        <p v-if="!todoGroups.length" class="panel-message">当前账号没有业务待办的查看权限。</p>
        <div v-for="group in todoGroups" :key="group.key" class="todo-group" :aria-busy="group.loading">
          <h3>{{ group.label }}</h3>
          <template v-if="group.error">
            <div v-if="group.key === 'purchase'" class="todo-group-state error-state">
              <span role="alert">{{ group.error }}</span>
              <button
                class="retry-action"
                type="button"
                :disabled="group.loading"
                @click="retrySection('purchase')"
              >{{ group.loading ? '重试中…' : '重试采购待办' }}</button>
            </div>
            <p v-else class="todo-group-state error-text">暂不可用，可在「{{ group.retryLocation }}」重试。</p>
          </template>
          <p v-else-if="!group.ready" class="todo-group-state" role="status">正在加载{{ group.label }}…</p>
          <p v-else-if="!group.items.some(item => item.count > 0)" class="todo-group-state">
            <CircleCheck :size="16" aria-hidden="true" />
            {{ group.emptyText }}
          </p>
          <ul v-else class="todo-list">
            <li v-for="item in group.items" :key="item.label">
              <component
                :is="item.path ? RouterLink : 'div'"
                :to="item.path || undefined"
                class="todo-row"
                :class="{ 'todo-row-link': item.path }"
              >
                <span class="todo-icon" :class="`tone-${item.tone}`">
                  <component :is="item.icon" :size="16" aria-hidden="true" />
                </span>
                <span class="todo-label">
                  {{ item.label }}
                  <small v-if="!item.path">无对应页面权限</small>
                </span>
                <strong class="todo-count" :class="item.count ? `tone-${item.tone}` : 'tone-neutral'">
                  {{ formatCount(item.count) }}
                </strong>
                <span v-if="item.path" class="todo-open">查看 <ChevronRight :size="15" aria-hidden="true" /></span>
              </component>
            </li>
          </ul>
        </div>
      </section>

      <section class="dashboard-panel trend-panel" aria-labelledby="dashboard-trend-title">
        <header class="panel-header">
          <div>
            <h2 id="dashboard-trend-title">订单趋势</h2>
            <p>{{ trendRangeLabel }}</p>
          </div>
          <div v-if="canReadOrders && !orderError" class="range-control" role="group" aria-label="趋势周期">
            <button
              v-for="option in rangeOptions"
              :key="option.value"
              type="button"
              :aria-pressed="selectedRange === option.value"
              @click="selectedRange = option.value"
            >{{ option.label }}</button>
          </div>
        </header>
        <div v-if="!canReadOrders" class="panel-message">当前账号没有订单读取权限。</div>
        <div v-else-if="orderError" class="panel-message error-state">
          <span role="alert">{{ orderError }}</span>
          <button
            class="retry-action"
            type="button"
            :disabled="ordersLoading"
            @click="retrySection('orders')"
          >{{ ordersLoading ? '重试中…' : '重试订单' }}</button>
        </div>
        <div v-else-if="orders === null" class="panel-message" role="status">正在加载订单数据…</div>
        <template v-else>
          <div class="trend-metrics">
            <div>
              <span><i class="legend-dot" aria-hidden="true"></i>订单数量</span>
              <strong>{{ formatCount(rangeOrderCount) }} <small>单</small></strong>
            </div>
            <div>
              <span>订单应收额</span>
              <strong>{{ formatMoney(rangeOrderAmount) }}</strong>
            </div>
          </div>
          <template v-if="rangeOrderCount > 0">
            <div
              class="trend-chart"
              role="img"
              :aria-label="`${trendRangeLabel}，订单数量趋势，共 ${formatCount(rangeOrderCount)} 单`"
            >
              <div class="chart-y-axis" aria-hidden="true">
                <span v-for="line in gridLines" :key="line.y">{{ formatCount(line.value) }}</span>
              </div>
              <div class="chart-plot" aria-hidden="true">
                <svg :viewBox="`0 0 ${plotWidth} ${plotHeight}`" preserveAspectRatio="none">
                  <line v-for="line in gridLines" :key="line.y" x1="0" :y1="line.y" :x2="plotWidth" :y2="line.y" />
                  <path v-if="chartArea" :d="chartArea" />
                  <polyline v-if="chartPolyline" :points="chartPolyline" />
                </svg>
                <span
                  v-for="point in chartPoints"
                  :key="point.key"
                  class="chart-point"
                  :style="{ left: `${point.x / plotWidth * 100}%`, top: `${point.y / plotHeight * 100}%` }"
                  :title="`${point.label}：${formatCount(point.count)} 单`"
                ></span>
              </div>
              <div class="chart-x-axis" aria-hidden="true">
                <span
                  v-for="tick in chartTicks"
                  :key="tick.key"
                  :class="`tick-${tick.align}`"
                  :style="{ left: `${tick.x / plotWidth * 100}%` }"
                >{{ tick.label }}</span>
              </div>
            </div>
            <details class="trend-details">
              <summary>查看趋势数据</summary>
              <table>
                <caption class="visually-hidden">{{ trendRangeLabel }}订单数据</caption>
                <thead><tr><th scope="col">时段</th><th scope="col">订单量</th><th scope="col">应收额</th></tr></thead>
                <tbody>
                  <tr v-for="bucket in chartBuckets" :key="bucket.key">
                    <th scope="row">{{ bucket.label }}</th>
                    <td>{{ formatCount(bucket.count) }} 单</td>
                    <td>{{ formatMoney(bucket.amount) }}</td>
                  </tr>
                </tbody>
              </table>
            </details>
          </template>
          <p v-else class="panel-message chart-empty">所选周期暂无订单。</p>
        </template>
      </section>
    </div>

    <div class="dashboard-columns lower-columns">
      <section v-if="canReadFinishedProducts" class="dashboard-panel" aria-labelledby="dashboard-product-title">
        <header class="panel-header">
          <div>
            <h2 id="dashboard-product-title">商品概览</h2>
            <p>成品档案与启用状态</p>
          </div>
          <span class="panel-emblem"><PackageCheck :size="19" aria-hidden="true" /></span>
        </header>
        <div v-if="inventoryError" class="panel-message error-state">
          <span role="alert">{{ inventoryError }}</span>
          <button
            class="retry-action"
            type="button"
            :disabled="inventoryLoading"
            @click="retrySection('inventory')"
          >{{ inventoryLoading ? '重试中…' : '重试库存' }}</button>
        </div>
        <div v-else-if="inventorySummary === null" class="panel-message" role="status">正在加载库存数据…</div>
        <template v-else>
          <dl class="overview-metrics">
            <div>
              <dt>商品档案</dt>
              <dd>{{ formatCount(inventorySummary.products.total) }}</dd>
            </div>
            <div>
              <dt>启用商品</dt>
              <dd>{{ formatCount(inventorySummary.products.enabled) }}</dd>
            </div>
            <div>
              <dt>停用商品</dt>
              <dd>{{ formatCount(inventorySummary.products.disabled) }}</dd>
            </div>
          </dl>
          <div v-if="inventorySummary.products.total > 0" class="product-track" aria-hidden="true">
            <span :style="{ width: `${enabledProductShare}%` }"></span>
          </div>
        </template>
      </section>

      <section v-if="canReadEmployees" class="dashboard-panel" aria-labelledby="dashboard-staff-title">
        <header class="panel-header">
          <div>
            <h2 id="dashboard-staff-title">员工概览</h2>
            <p>员工档案与账号状态</p>
          </div>
          <span class="panel-emblem"><Users :size="19" aria-hidden="true" /></span>
        </header>
        <div v-if="employeeError" class="panel-message error-state">
          <span role="alert">{{ employeeError }}</span>
          <button
            class="retry-action"
            type="button"
            :disabled="employeesLoading"
            @click="retrySection('employees')"
          >{{ employeesLoading ? '重试中…' : '重试员工数据' }}</button>
        </div>
        <div v-else-if="employees === null" class="panel-message" role="status">正在加载员工数据…</div>
        <dl v-else class="overview-metrics">
          <div>
            <dt>员工档案</dt>
            <dd>{{ formatCount(employees.length) }}</dd>
          </div>
          <div>
            <dt>在职员工</dt>
            <dd>{{ formatCount(activeEmployeeCount) }}</dd>
          </div>
          <div>
            <dt>启用账号</dt>
            <dd>{{ formatCount(activeAccountCount) }}</dd>
          </div>
        </dl>
      </section>

      <section v-if="quickLinks.length" class="dashboard-panel links-panel" aria-labelledby="dashboard-links-title">
        <header class="panel-header">
          <div>
            <h2 id="dashboard-links-title">快捷入口</h2>
            <p>前往常用业务页面</p>
          </div>
          <span class="panel-emblem"><PanelsTopLeft :size="19" aria-hidden="true" /></span>
        </header>
        <ul class="quick-links">
          <li v-for="link in quickLinks" :key="link.label">
            <RouterLink class="quick-link" :to="link.path">
              <component :is="link.icon" :size="16" aria-hidden="true" />
              <span>{{ link.label }}</span>
              <ChevronRight :size="14" class="quick-link-arrow" aria-hidden="true" />
            </RouterLink>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, inject, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import {
  BadgeCheck,
  ChevronRight,
  CircleCheck,
  ClipboardList,
  LayoutDashboard,
  PackageCheck,
  PanelsTopLeft,
  Plus,
  RefreshCw,
  ShoppingCart,
  Truck,
  Users
} from '@lucide/vue'
import { useDashboardData } from '@/composables/useDashboardData'
import { useUserStore } from '@/stores/user'
import { ADMIN_SALES_ORDER_PERMISSIONS, ADMIN_EMPLOYEE_PERMISSIONS } from '@/utils/accessControl'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS } from '@/utils/adminAccess'
import { PERMISSIONS } from '@/utils/constants'
import { getDashboardSalesTodo, getOrderGroups, getOrderTrend, sumOrderAmounts } from '@/utils/dashboard'

const setHeaderActions = inject('setHeaderActions', null)
const userStore = useUserStore()
const selectedRange = ref('week')
const rangeOptions = [
  { value: 'day', label: '日' },
  { value: 'week', label: '周' },
  { value: 'month', label: '月' }
]

const canReadOrders = computed(() => userStore.hasPerm(PERMISSIONS.ORDER_READ))
const canReadEmployees = computed(() => userStore.hasPerm(ADMIN_EMPLOYEE_PERMISSIONS.READ))
const canOpenSales = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.SALES.ORDERS))
const canOpenLogistics = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.SALES.LOGISTICS))
const canCreateOrder = computed(() => canOpenSales.value && userStore.hasPerm(ADMIN_SALES_ORDER_PERMISSIONS.CREATE))
const canReadFinishedProducts = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.INVENTORY.PRODUCTS))
const canReadMaterials = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.INVENTORY.MATERIALS))
const canReadInventory = computed(() => canReadFinishedProducts.value || canReadMaterials.value)
const canReadPurchaseOrders = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.PURCHASE.ORDERS))
const canReadPurchaseInbound = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.PURCHASE.INBOUND))
const canRefresh = computed(() => canReadOrders.value || canReadEmployees.value
  || canReadInventory.value || canReadPurchaseInbound.value)

const {
  orders, employees, inventorySummary, purchaseTodos,
  orderError, employeeError, inventoryError, purchaseTodoError,
  ordersLoading, employeesLoading, inventoryLoading, purchaseLoading, loading,
  now, refreshedAt, loadDashboard, retrySection, resetDashboard
} = useDashboardData({ canReadOrders, canReadEmployees, canReadInventory, canReadFinishedProducts, canReadPurchaseInbound })

const dateFormatter = new Intl.DateTimeFormat('zh-CN', {
  year: 'numeric', month: 'long', day: 'numeric', weekday: 'long'
})
const timeFormatter = new Intl.DateTimeFormat('zh-CN', { hour: '2-digit', minute: '2-digit' })
const moneyFormatter = new Intl.NumberFormat('zh-CN', {
  style: 'currency', currency: 'CNY', minimumFractionDigits: 2, maximumFractionDigits: 2
})
const countFormatter = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 0 })
const todayLabel = computed(() => dateFormatter.format(now.value))
const formatTime = date => timeFormatter.format(date)
const formatMoney = value => moneyFormatter.format(value)
const formatCount = value => countFormatter.format(value)
const orderGroups = computed(() => getOrderGroups(orders.value || [], now.value))

const orderSummaryDetail = detail => {
  if (!canReadOrders.value) return '无订单读取权限'
  if (orderError.value) return '订单数据加载失败'
  if (orders.value === null) return '正在加载订单…'
  return detail
}
const summaryStats = computed(() => [
  {
    key: 'today-orders',
    label: '今日订单',
    value: canReadOrders.value && orders.value !== null ? formatCount(orderGroups.value.today.length) : '—',
    detail: orderSummaryDetail('按订单日期 · 单'),
    error: Boolean(orderError.value),
    icon: ShoppingCart,
    tone: 'green'
  },
  {
    key: 'today-amount',
    label: '今日订单额',
    value: canReadOrders.value && orders.value !== null ? formatMoney(sumOrderAmounts(orderGroups.value.today)) : '—',
    detail: orderSummaryDetail('订单应收金额（非实收）'),
    error: Boolean(orderError.value),
    icon: ClipboardList,
    tone: 'blue'
  },
  {
    key: 'inventory',
    label: '库存总值',
    value: canReadInventory.value && inventorySummary.value !== null ? formatMoney(inventorySummary.value.inventoryAmount) : '—',
    detail: !canReadInventory.value ? '无库存读取权限'
      : inventoryError.value ? (canReadFinishedProducts.value ? '加载失败 · 可在商品概览重试' : inventoryError.value)
        : inventorySummary.value === null ? '正在加载库存…' : '已入账库存成本（不含税）',
    error: Boolean(inventoryError.value),
    icon: PackageCheck,
    tone: 'amber'
  },
  {
    key: 'month-completed',
    label: '本月完成订单额',
    value: canReadOrders.value && orders.value !== null ? formatMoney(sumOrderAmounts(orderGroups.value.completed)) : '—',
    detail: orderSummaryDetail('已完成及已发货'),
    error: Boolean(orderError.value),
    icon: BadgeCheck,
    tone: 'coral'
  }
])

const plotWidth = 640
const plotHeight = 180
const chartBuckets = computed(() => getOrderTrend(orders.value || [], selectedRange.value, now.value))
const trendRangeLabel = computed(() => {
  if (selectedRange.value === 'day') return '今日 · 按小时'
  if (selectedRange.value === 'week') return '本周 · 按日'
  return '本月 · 按日'
})
const rangeOrderCount = computed(() => chartBuckets.value.reduce((sum, bucket) => sum + bucket.count, 0))
const rangeOrderAmount = computed(() => sumOrderAmounts(chartBuckets.value.map(bucket => ({ should_receive: bucket.amount }))))
const chartMaximum = computed(() => Math.max(3, Math.ceil(Math.max(0, ...chartBuckets.value.map(bucket => bucket.count)) / 3) * 3))
const gridLines = computed(() => Array.from({ length: 4 }, (_, index) => ({
  y: plotHeight * index / 3,
  value: chartMaximum.value * (3 - index) / 3
})))
const chartPoints = computed(() => {
  const buckets = chartBuckets.value
  return buckets.map((bucket, index) => ({
    ...bucket,
    x: buckets.length === 1 ? plotWidth / 2 : plotWidth * index / (buckets.length - 1),
    y: plotHeight * (1 - bucket.count / chartMaximum.value)
  }))
})
const chartPolyline = computed(() => chartPoints.value.map(point => `${point.x},${point.y}`).join(' '))
const chartArea = computed(() => {
  const points = chartPoints.value
  return points.length > 1
    ? `M ${points[0].x} ${plotHeight} L ${chartPolyline.value} L ${points.at(-1).x} ${plotHeight} Z`
    : ''
})
const chartTicks = computed(() => {
  const points = chartPoints.value
  if (!points.length) return []
  return [...new Set([0, Math.floor((points.length - 1) / 2), points.length - 1])].map(index => ({
    ...points[index],
    align: points.length === 1 ? 'middle' : index === 0 ? 'start' : index === points.length - 1 ? 'end' : 'middle'
  }))
})

const salesTodos = [
  { key: 'pending', mode: 'finance', icon: ClipboardList, tone: 'amber' },
  { key: 'logistics', mode: 'logistics', icon: Truck, tone: 'blue' },
  { key: 'audit', mode: 'finance', icon: BadgeCheck, tone: 'coral' }
]
const todoGroups = computed(() => [
  {
    key: 'sales',
    label: '销售订单',
    allowed: canReadOrders.value,
    ready: orders.value !== null,
    loading: ordersLoading.value,
    error: orderError.value,
    retryLocation: '订单趋势',
    emptyText: '暂无销售待办',
    items: salesTodos.map(({ key, mode, icon, tone }) => {
      const isLogistics = mode === 'logistics'
      const allowed = isLogistics ? canOpenLogistics.value : canOpenSales.value
      return {
        label: getDashboardSalesTodo(key, mode).label,
        count: orderGroups.value[key].length,
        icon,
        tone,
        path: allowed ? {
          path: isLogistics ? '/admin/sales/logistics' : '/admin/sales',
          query: { dashboardTodo: key }
        } : null
      }
    })
  },
  {
    key: 'purchase',
    label: '采购入库',
    allowed: canReadPurchaseInbound.value,
    ready: purchaseTodos.value !== null,
    loading: purchaseLoading.value,
    error: purchaseTodoError.value,
    emptyText: '暂无采购待办',
    items: [
      {
        label: '采购超期未收齐',
        count: canReadPurchaseOrders.value ? purchaseTodos.value?.overdueReceipts : null,
        icon: Truck,
        tone: 'coral',
        path: '/admin/purchase/inbound?status=outstanding&todo=overdue'
      },
      {
        label: '已入库待补供应商',
        count: purchaseTodos.value?.pendingSupplier,
        icon: ShoppingCart,
        tone: 'amber',
        path: '/admin/purchase/inbound?status=received_pending_review&todo=pending-supplier'
      }
    ].filter(item => Number.isInteger(item.count))
  },
  {
    key: 'inventory',
    label: '成品库存',
    allowed: canReadFinishedProducts.value,
    ready: inventorySummary.value !== null,
    loading: inventoryLoading.value,
    error: inventoryError.value,
    retryLocation: '商品概览',
    emptyText: '暂无商品库存预警',
    items: [{
      label: '商品库存预警',
      count: inventorySummary.value?.products?.lowStock ?? 0,
      icon: PackageCheck,
      tone: 'amber',
      path: '/admin/inventory?stockStatus=alert'
    }]
  }
].filter(group => group.allowed))

const activeEmployeeCount = computed(() => employees.value?.filter(employee => (
  ['active', 'probation'].includes(employee.employmentStatus)
)).length || 0)
const activeAccountCount = computed(() => employees.value?.filter(employee => (
  employee.accountStatus === 'active'
)).length || 0)
const enabledProductShare = computed(() => {
  const products = inventorySummary.value?.products
  return products?.total ? products.enabled / products.total * 100 : 0
})
const quickLinks = computed(() => [
  { allowed: canOpenSales.value, label: '订单列表', path: '/admin/sales', icon: ClipboardList },
  { allowed: canOpenLogistics.value, label: '物流订单', path: '/admin/sales/logistics', icon: Truck },
  { allowed: canReadFinishedProducts.value, label: '库存管理', path: '/admin/inventory', icon: PackageCheck },
  { allowed: canReadMaterials.value, label: '原材料库存', path: '/admin/inventory/materials', icon: PackageCheck },
  { allowed: canReadEmployees.value, label: '员工管理', path: '/admin/hr/employees', icon: Users }
].filter(link => link.allowed))

const refreshing = ref(false)
const refreshStatus = ref('')
let refreshToken = null
const refreshDashboard = async () => {
  if (loading.value) return
  const token = Symbol()
  refreshToken = token
  refreshing.value = true
  refreshStatus.value = ''
  const success = await loadDashboard()
  if (refreshToken !== token) return
  refreshing.value = false
  refreshStatus.value = success ? '经营概览已刷新。' : '有数据未能刷新，请查看对应模块。'
}

const resetView = () => {
  refreshToken = null
  refreshing.value = false
  refreshStatus.value = ''
  resetDashboard()
}

onMounted(() => {
  setHeaderActions?.(null)
  void loadDashboard()
})

watch(() => [
  userStore.id, userStore.isSuperAdmin, userStore.permissions,
  userStore.storeIds, userStore.warehouseIds, userStore.allStores, userStore.allWarehouses
], () => {
  resetView()
  void loadDashboard()
}, { deep: true })

onUnmounted(resetView)
</script>

<style scoped>
.dashboard-page {
  --dash-surface: var(--panel-bg, #fff);
  --dash-ink: var(--text, #172033);
  --dash-muted: var(--text-secondary, #596579);
  --dash-green: var(--accent-dark, #08745a);
  --dash-green-soft: #eaf6f1;
  --dash-border: #dce6e3;
  --dash-divider: #e8efec;
  --dash-wash: #f5f9f7;
  --dash-danger: #96343b;
  --dash-hero-text: #e4f4ee;
  --dash-radius: 12px;
  --dash-shadow: 0 1px 2px rgba(20, 57, 49, 0.05);

  container: dashboard / inline-size;
  display: grid;
  gap: 16px;
  width: 100%;
  min-width: 0;
  color: var(--dash-ink);
  line-height: 1.45;
}

.dashboard-header {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 16px 24px;
  padding: 20px;
  border-radius: var(--dash-radius);
  background: linear-gradient(106deg, #123a32 0%, #174a40 64%, #20594a 100%);
  color: #fff;
}

.dashboard-header::before {
  position: absolute;
  z-index: -1;
  top: -126px;
  right: -70px;
  width: 320px;
  aspect-ratio: 1;
  border: 1px solid rgba(229, 255, 243, 0.18);
  border-radius: 50%;
  box-shadow: 0 0 0 30px rgba(229, 255, 243, 0.06), 0 0 0 60px rgba(229, 255, 243, 0.04);
  pointer-events: none;
  content: '';
}

.hero-copy { min-width: 0; }

.hero-eyebrow,
.hero-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  color: var(--dash-hero-text);
}

.hero-eyebrow {
  gap: 7px;
  margin: 0 0 6px;
  font-size: 12px;
  font-weight: 650;
  letter-spacing: 0.08em;
}

.dashboard-header h1 {
  margin: 0;
  font-size: clamp(25px, 3.5cqi, 34px);
  line-height: 1.2;
  font-weight: 750;
}

.hero-meta {
  gap: 4px 12px;
  margin: 8px 0 0;
  font-size: 13px;
}

.hero-updated {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.hero-updated::before,
.legend-dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #95dec4;
  content: '';
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.hero-action {
  display: inline-flex;
  min-height: 44px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 8px 13px;
  border: 1px solid transparent;
  border-radius: 8px;
  font: inherit;
  font-size: 14px;
  font-weight: 650;
  text-decoration: none;
  cursor: pointer;
}

.primary-action {
  border-color: #dff7ec;
  background: #eafbf3;
  color: #0e5141;
}

.primary-action:hover { background: #c9f1e2; }

.refresh-action {
  border-color: #84ad9f;
  background: transparent;
  color: #fff;
}

.refresh-action:hover:not(:disabled) { background: rgba(255, 255, 255, 0.13); }
.hero-action:disabled { cursor: wait; opacity: 0.75; }

.hero-action:focus-visible {
  outline: 2px solid #fff;
  outline-offset: 3px;
}

.summary-grid,
.dashboard-columns {
  display: grid;
  gap: 12px;
  min-width: 0;
}

.summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.dashboard-columns { grid-template-columns: minmax(0, 1fr); }

.summary-item,
.dashboard-panel {
  box-sizing: border-box;
  min-width: 0;
  border: 1px solid var(--dash-border);
  border-radius: var(--dash-radius);
  background: var(--dash-surface);
  box-shadow: var(--dash-shadow);
}

.summary-item {
  display: grid;
  align-content: start;
  gap: 4px;
  padding: 12px;
}

.summary-top,
.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.summary-label {
  font-size: 13px;
  font-weight: 650;
}

.summary-icon,
.todo-icon,
.panel-emblem {
  display: grid;
  flex: none;
  place-items: center;
  border-radius: 8px;
}

.summary-icon,
.panel-emblem {
  width: 36px;
  height: 36px;
}

.summary-value {
  font-size: clamp(17px, 2.7cqi, 29px);
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
  overflow-wrap: anywhere;
}

.summary-detail {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 8px;
  color: var(--dash-muted);
}

.summary-detail small { font-size: 12px; }

.tone-green { background: var(--dash-green-soft); color: var(--dash-green); }
.tone-blue { background: #eaf2fc; color: #28547f; }
.tone-amber { background: #fdf2dd; color: #80521a; }
.tone-coral { background: #fceeea; color: #963f33; }
.tone-neutral { background: var(--dash-wash); color: var(--dash-muted); }

.dashboard-panel { padding: 16px; }
.panel-header { margin-bottom: 12px; }
.panel-header > div:first-child { min-width: 0; }

.panel-header h2 {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
  line-height: 1.3;
}

.panel-header p {
  margin: 4px 0 0;
  color: var(--dash-muted);
  font-size: 13px;
}

.panel-emblem { background: var(--dash-wash); color: var(--dash-green); }
.todo-emblem { background: var(--dash-green-soft); }

.todo-group h3 {
  margin: 0;
  padding: 6px 2px;
  color: var(--dash-muted);
  font-size: 13px;
  font-weight: 700;
}

.todo-group + .todo-group {
  margin-top: 6px;
  border-top: 1px solid var(--dash-divider);
}

.todo-list,
.quick-links {
  margin: 0;
  padding: 0;
  list-style: none;
}

.todo-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto 45px;
  align-items: center;
  gap: 8px;
  min-height: 46px;
  padding: 4px;
  border-radius: 7px;
  color: inherit;
  text-decoration: none;
}

.todo-icon { width: 30px; height: 30px; }
.todo-row-link:hover { background: var(--dash-wash); }
.todo-row-link:active { background: var(--dash-green-soft); }

.todo-label {
  overflow-wrap: anywhere;
  font-size: 14px;
  font-weight: 600;
}

.todo-label small {
  display: block;
  color: var(--dash-muted);
  font-size: 12px;
  font-weight: 400;
}

.todo-count {
  min-width: 2ch;
  padding: 2px 8px;
  border-radius: 6px;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.todo-open {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  color: var(--dash-green);
  font-size: 13px;
  font-weight: 650;
}

.todo-group-state,
.panel-message {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 4px 8px;
  padding: 8px;
  color: var(--dash-muted);
  font-size: 13px;
  overflow-wrap: anywhere;
}

.todo-group-state {
  justify-content: flex-start;
  min-height: 33px;
  margin: 0;
}

.todo-group-state svg { color: var(--dash-green); }

.panel-message {
  min-height: 70px;
  margin: 0;
  border-radius: 8px;
  background: var(--dash-wash);
  text-align: center;
}

.error-state {
  background: #fff4f4;
  color: var(--dash-danger);
  border-radius: 8px;
}

.error-text { color: var(--dash-danger); }

.retry-action {
  min-height: 44px;
  padding: 4px 8px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--dash-green);
  font: inherit;
  font-size: 13px;
  font-weight: 650;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

.retry-action:hover:not(:disabled) { background: var(--dash-green-soft); }
.retry-action:disabled { cursor: wait; opacity: 0.7; }

.range-control {
  display: inline-flex;
  flex: none;
  gap: 3px;
  padding: 3px;
  border: 1px solid var(--dash-border);
  border-radius: 9px;
  background: var(--dash-wash);
}

.range-control button {
  min-width: 44px;
  min-height: 44px;
  padding: 4px 8px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: var(--dash-muted);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}

.range-control button:hover { color: var(--dash-green); }
.range-control button[aria-pressed='true'] {
  border-color: #bad8cd;
  background: var(--dash-surface);
  color: var(--dash-green);
  font-weight: 700;
  box-shadow: var(--dash-shadow);
}

.trend-metrics {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.35fr);
  gap: 8px;
  margin: 0 0 20px;
  padding: 12px;
  border-radius: 8px;
  background: var(--dash-wash);
}

.trend-metrics > div {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.trend-metrics > div + div {
  padding-inline-start: 12px;
  border-inline-start: 1px solid var(--dash-border);
}

.trend-metrics span {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--dash-muted);
  font-size: 13px;
}

.legend-dot { background: var(--dash-green); }

.trend-metrics strong,
.overview-metrics dd {
  font-size: clamp(18px, 2.6cqi, 25px);
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}

.trend-metrics small { color: var(--dash-muted); font-size: 13px; }

.trend-chart {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  grid-template-rows: clamp(138px, 22cqi, 194px) auto;
  gap: 8px 10px;
  margin: 0 4px 0 0;
  color: var(--dash-muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.chart-y-axis {
  display: flex;
  margin-block: -0.72em;
  flex-direction: column;
  align-items: flex-end;
  justify-content: space-between;
}

.chart-plot { position: relative; }
.chart-plot svg { display: block; width: 100%; height: 100%; overflow: visible; }
.chart-plot line { stroke: var(--dash-border); vector-effect: non-scaling-stroke; }
.chart-plot path { fill: var(--dash-green-soft); }
.chart-plot polyline {
  fill: none;
  stroke: var(--dash-green);
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
  vector-effect: non-scaling-stroke;
}

.chart-point {
  position: absolute;
  box-sizing: border-box;
  width: 8px;
  height: 8px;
  border: 2px solid var(--dash-green);
  border-radius: 50%;
  background: var(--dash-surface);
  transform: translate(-50%, -50%);
}

.chart-x-axis {
  position: relative;
  grid-column: 2;
  min-height: 18px;
}

.chart-x-axis span { position: absolute; white-space: nowrap; }
.tick-middle { transform: translateX(-50%); }
.tick-end { transform: translateX(-100%); }
.trend-panel > .panel-message { min-height: 150px; }

.trend-details {
  margin-top: 8px;
  border-top: 1px solid var(--dash-divider);
}

.trend-details summary {
  box-sizing: border-box;
  min-height: 44px;
  padding: 11px 4px;
  border-radius: 6px;
  color: var(--dash-green);
  font-size: 13px;
  font-weight: 650;
  cursor: pointer;
}

.trend-details table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}

.trend-details th,
.trend-details td {
  padding: 6px 4px;
  border-top: 1px solid var(--dash-divider);
  text-align: right;
  overflow-wrap: anywhere;
}

.trend-details th:first-child { width: 28%; text-align: left; }
.trend-details thead th { color: var(--dash-muted); }
.trend-details tbody th { font-weight: 500; }

.overview-metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  margin: 0;
}

.overview-metrics > div { min-width: 0; padding: 6px 0; }
.overview-metrics > div + div { border-inline-start: 1px solid var(--dash-divider); padding-inline-start: 8px; }
.overview-metrics dt { color: var(--dash-muted); font-size: 13px; }
.overview-metrics dd { margin: 4px 0 0; font-weight: 700; }

.product-track {
  overflow: hidden;
  height: 6px;
  margin-block: 12px 8px;
  border-radius: 5px;
  background: var(--dash-divider);
}

.product-track span { display: block; height: 100%; background: var(--dash-green); }

.quick-links {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
}

.quick-link {
  display: flex;
  min-width: 0;
  min-height: 44px;
  align-items: center;
  gap: 6px;
  padding: 4px 6px;
  border-radius: 7px;
  color: var(--dash-ink);
  font-size: 13px;
  font-weight: 550;
  text-decoration: none;
}

.quick-link svg { flex: none; color: var(--dash-green); }
.quick-link span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.quick-link:hover { background: var(--dash-wash); color: var(--dash-green); }
.quick-link-arrow { margin-inline-start: auto; }

.todo-row-link:focus-visible,
.quick-link:focus-visible,
.range-control button:focus-visible,
.retry-action:focus-visible,
.trend-details summary:focus-visible {
  outline: 2px solid var(--dash-green);
  outline-offset: 2px;
}

.hero-action,
.todo-row-link,
.quick-link,
.range-control button,
.retry-action {
  touch-action: manipulation;
  transition: background-color 140ms ease, color 140ms ease;
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

.spinning { animation: dashboard-spin 0.9s linear infinite; }
@keyframes dashboard-spin { to { transform: rotate(360deg); } }

@container dashboard (min-width: 560px) {
  .lower-columns { grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); }
}

@container dashboard (min-width: 820px) {
  .dashboard-header { padding: 24px 28px; }
  .summary-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .summary-grid,
  .dashboard-columns { gap: 16px; }
  .summary-item { padding: 14px 16px; }
  .dashboard-panel { padding: 18px; }
  .work-grid { grid-template-columns: minmax(300px, 0.95fr) minmax(0, 1.25fr); }
}

@media (min-width: 1080px) {
  .dashboard-page { row-gap: 12px; }
}

@container dashboard (min-width: 1040px) {
  .dashboard-header { padding: 12px 20px; }
  .hero-copy {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: baseline;
    gap: 4px 16px;
  }
  .hero-eyebrow { grid-column: 1 / -1; margin: 0; }
  .dashboard-header h1 { font-size: 30px; }
  .hero-meta { margin: 0; }

  .summary-grid,
  .dashboard-columns { gap: 12px; }

  .summary-item {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 2px 12px;
    padding: 10px 14px;
  }
  .summary-top { display: contents; }
  .summary-icon { grid-area: 1 / 2 / 4 / 3; align-self: center; }
  .summary-label,
  .summary-value,
  .summary-detail { grid-column: 1; }

  .dashboard-panel { padding: 14px; }
  .panel-header { margin-bottom: 8px; }

  .todo-group {
    display: grid;
    grid-template-columns: 76px minmax(0, 1fr);
    align-items: start;
    gap: 8px;
  }
  .todo-group h3 { padding: 12px 2px; }
  .todo-group + .todo-group { margin-top: 4px; padding-top: 4px; }
  .todo-row { min-height: 44px; }
  .todo-group-state { min-height: 44px; }

  .trend-metrics { margin-bottom: 12px; padding: 8px 12px; }
  .trend-metrics > div {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 2px 12px;
  }
  .trend-chart { grid-template-rows: clamp(136px, 18dvh, 216px) auto; }
  .trend-details { margin-top: 4px; }

  .lower-columns:has(> :nth-child(3)) {
    grid-template-columns: repeat(2, minmax(0, 1fr)) minmax(0, 1.45fr);
  }
  .quick-links { grid-template-columns: repeat(auto-fit, minmax(min(100%, 120px), 1fr)); }
}

@container dashboard (max-width: 330px) {
  .dashboard-header,
  .dashboard-panel { padding: 12px; }
  .summary-item { padding: 8px; }
  .summary-icon { width: 30px; height: 30px; }
  .todo-row { gap: 6px; }
  .todo-count { padding-inline: 6px; }
  .quick-link-arrow { display: none; }
}

@media (prefers-reduced-motion: reduce) {
  .spinning { animation: none; }

  .hero-action,
  .todo-row-link,
  .quick-link,
  .range-control button,
  .retry-action { transition: none; }
}
</style>
