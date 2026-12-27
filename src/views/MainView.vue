<template>
  <div id="mainSection">
    <!-- 顶部导航栏 -->
    <div class="nav-bar" :class="{ 'nav-bar-hidden': navBarHidden }">
      <div
        v-for="tab in tabs"
        :key="tab.index"
        class="nav-item"
        :class="{ active: nomiStore.currentTab === tab.index }"
        @click="switchTab(tab.index)"
      >
        {{ tab.label }}
        <span
          v-if="nomiStore.currentTab === tab.index && isIdleReturnTab"
          class="nav-item-countdown"
          :class="{ 'is-urgent': idleReturnSeconds <= 10 }"
          role="timer"
          :aria-label="`${idleReturnSeconds}秒后返回未完成订单`"
        >{{ idleReturnSeconds }}s</span>
      </div>
    </div>

    <!-- Tab 0: 未完成订单 -->
    <div
      id="tab-0"
      v-if="canReadOrders"
      class="tab-pane"
      :class="{ active: nomiStore.currentTab === 0 }"
    >
      <OrderList
        :orders="pendingOrders"
        status-type="pending"
        @complete="handleComplete"
        @copy="handleCopy"
      />
    </div>

    <!-- Tab 1: 已完成订单 -->
    <div
      id="tab-1"
      v-if="canReadOrders"
      class="tab-pane"
      :class="{ active: nomiStore.currentTab === 1 }"
    >
      <OrderList
        :orders="completedOrders"
        status-type="completed"
        @uncomplete="handleUncomplete"
        @delete="handleDelete"
        @copy="handleCopy"
      />
    </div>

    <!-- Tab 2: 物流订单 -->
    <div
      id="tab-2"
      v-if="canReadOrders"
      class="tab-pane"
      :class="{ active: nomiStore.currentTab === 2 }"
    >
      <ShippedOrderList
        :orders="shippedOrders"
        :filter-start="orderStore.nomiActiveFilterStart"
        :filter-end="orderStore.nomiActiveFilterEnd"
        @refresh="fetchOrders"
        @audit="handleAudit"
        @logistics="handleLogistics"
        @manage-receipt="handleManageReceipt"
        @view-receipt="handleViewReceipt"
      />
    </div>

    <!-- Tab 3: 原材料出库 -->
    <div
      id="tab-3"
      v-if="canReadMaterials"
      class="tab-pane"
      :class="{ active: nomiStore.currentTab === 3 }"
    >
      <div class="material-tab-content">
        <div v-if="materialStockProducts.length" class="material-stock-line">
          <span
            v-for="product in materialStockProducts"
            :key="product.id"
            class="material-stock-item"
          >
            {{ product.name }}剩余库存：
            <strong>{{ formatMaterialStock(product.currentStock) }}</strong>
            <small>{{ product.unit || '' }}</small>
          </span>
        </div>

        <div class="material-record-list">
          <MaterialDisplay />
        </div>
      </div>
    </div>

    <p v-if="!tabs.length" role="status">当前账号没有可访问的触屏页面，请联系管理员配置读取权限。</p>

    <!-- 各种弹窗组件 -->
    <ConfirmModal ref="confirmModal" />
    <ShippedOrderActionModal ref="shippedActionModal" />
    <UploadMaterialModal ref="uploadMaterialModal" />

    <!-- 固固助手：触屏工具模式 -->
    <GuGuAssistant
      mode="touch"
      @create-material="handleCreateMaterial"
      @date-filter="handleDateFilter"
    />
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useOrderStore } from '@/stores/order'
import { useUserStore } from '@/stores/user'
import { useNomiStore } from '@/stores/nomi'
import request from '@/api/request'
import OrderList from '@/views/front/OrderList.vue'
import ShippedOrderList from '@/views/front/ShippedOrderList.vue'
import MaterialDisplay from '@/views/front/MaterialDisplay.vue'
import ConfirmModal from '@/components/common/ConfirmModal.vue'
import ShippedOrderActionModal from '@/components/common/ShippedOrderActionModal.vue'
import UploadMaterialModal from '@/components/front/UploadMaterialModal.vue'
import GuGuAssistant from '@/components/common/GuGuAssistant.vue'

const orderStore = useOrderStore()
const userStore = useUserStore()
const nomiStore = useNomiStore()

const navBarHidden = ref(false)
const materialStockProducts = ref([])

// 弹窗引用
const confirmModal = ref(null)
const shippedActionModal = ref(null)
const uploadMaterialModal = ref(null)

const canReadOrders = computed(() => userStore.hasPerm('touch.order.read'))
const canReadMaterials = computed(() => userStore.hasPerm('touch.material.read'))
const tabs = computed(() => [
  { label: '未完成订单', index: 0, allowed: canReadOrders.value },
  { label: '已完成订单', index: 1, allowed: canReadOrders.value },
  { label: '物流订单', index: 2, allowed: canReadOrders.value },
  { label: '原材料出库', index: 3, allowed: canReadMaterials.value }
].filter(tab => tab.allowed))
watch(tabs, available => {
  if (!available.some(tab => tab.index === nomiStore.currentTab)) nomiStore.currentTab = available[0]?.index ?? -1
}, { immediate: true })

const IDLE_RETURN_DELAY_MS = 60 * 1000
const idleReturnSeconds = ref(IDLE_RETURN_DELAY_MS / 1000)
const isIdleReturnTab = computed(() => nomiStore.currentTab === 1 || nomiStore.currentTab === 2)
const idleActivityEvents = ['click', 'pointerdown', 'pointermove', 'keydown', 'input', 'wheel', 'scroll', 'touchstart', 'touchmove']
let idleReturnDeadline = 0
let idleReturnInterval = null

const resetIdleReturnCountdown = () => {
  if (!isIdleReturnTab.value) return

  idleReturnDeadline = Date.now() + IDLE_RETURN_DELAY_MS
  idleReturnSeconds.value = IDLE_RETURN_DELAY_MS / 1000
}

const stopIdleReturnCountdown = () => {
  if (idleReturnInterval !== null) {
    clearInterval(idleReturnInterval)
    idleReturnInterval = null
  }
  idleReturnDeadline = 0
  idleReturnSeconds.value = IDLE_RETURN_DELAY_MS / 1000
}

const updateIdleReturnCountdown = () => {
  if (!isIdleReturnTab.value || !idleReturnDeadline) return

  idleReturnSeconds.value = Math.max(0, Math.ceil((idleReturnDeadline - Date.now()) / 1000))
  if (idleReturnSeconds.value === 0) {
    navBarHidden.value = false
    switchTab(0)
  }
}

const syncIdleReturnCountdown = () => {
  stopIdleReturnCountdown()
  if (!isIdleReturnTab.value) return

  resetIdleReturnCountdown()
  idleReturnInterval = setInterval(updateIdleReturnCountdown, 250)
}

const handleIdleVisibilityChange = () => {
  if (document.visibilityState === 'visible') {
    updateIdleReturnCountdown()
  }
}

const formatMaterialStock = value => Number(value || 0).toLocaleString('zh-CN', {
  maximumFractionDigits: 3
})

const fetchMaterialStocks = async () => {
  if (!canReadMaterials.value) return
  try {
    const response = await request({
      url: '/material-outbound-settings',
      method: 'GET'
    })
    materialStockProducts.value = Array.isArray(response?.allowedProducts)
      ? response.allowedProducts
      : []
  } catch (error) {
    console.error('原材料剩余库存加载失败:', error)
  }
}

// 计算属性：根据状态筛选订单
const pendingOrders = computed(() => {
  return orderStore.allOrders
    .filter(o => o.status === 'pending')
    .sort((a, b) => (b.date || '').localeCompare(a.date || ''))
})

const completedOrders = computed(() => {
  return orderStore.allOrders
    .filter(o => o.status === 'completed')
    .sort((a, b) => (b.completed_date || '').localeCompare(a.completed_date || ''))
})

const shippedOrders = computed(() => {
  let orders = orderStore.allOrders.filter(o => o.status === 'completed' || o.status === 'shipped')

  // 日期筛选逻辑
  const { nomiActiveFilterStart, nomiActiveFilterEnd } = orderStore

  if (nomiActiveFilterStart && nomiActiveFilterEnd) {
    const startT = new Date(nomiActiveFilterStart.replace(/-/g, '/')).getTime()
    const endT = new Date(nomiActiveFilterEnd.replace(/-/g, '/')).getTime() + 86400000 - 1

    orders = orders.filter(o => {
      const dateStr = o.shipped_date || o.completed_date || ''
      if (!dateStr) return false
      const t = new Date(dateStr.substring(0, 10).replace(/-/g, '/')).getTime()
      return t >= startT && t <= endT
    })
  } else {
    // 默认显示按发货/完成时间倒序排列的最近 30 条
    orders = orders
      .filter(o => o.shipped_date || o.completed_date)
      .sort((a, b) => {
        const timeA = a.shipped_date || a.completed_date || ''
        const timeB = b.shipped_date || b.completed_date || ''
        return timeB.localeCompare(timeA)
      })
      .slice(0, 30)
  }

  return orders
})

// 切换 Tab
const switchTab = (index) => {
  if (!tabs.value.some(tab => tab.index === index)) return
  nomiStore.currentTab = index
  orderStore.setCurrentTab(index)

  if (index === 0 || index === 1 || index === 2) {
    fetchOrders()
  } else if (index === 3) {
    fetchMaterialStocks()
  }

  if (index === 2 || index === 3) {
    nomiStore.showFilterPrompt(index === 2 ? 'shipped' : 'material')
  } else if (nomiStore.speechBubbleType !== 'text') {
    nomiStore.hideSpeechBubble()
  }
}

// 获取订单数据
const fetchOrders = async () => {
  if (!canReadOrders.value) return
  if (nomiStore.currentTab !== 0 && nomiStore.currentTab !== 1 && nomiStore.currentTab !== 2) return

  try {
    await orderStore.fetchOrders()
  } catch (error) {
    console.error('Failed to fetch orders:', error)
  }
}

// 处理完成订单
const handleComplete = (orderId) => {
  const order = orderStore.allOrders.find(o => o.id === orderId)
  if (order) {
    window.triggerStatusConfirm(order, 'completed')
  }
}

// 处理撤销完成
const handleUncomplete = (orderId) => {
  const order = orderStore.allOrders.find(o => o.id === orderId)
  if (order) {
    window.triggerStatusConfirm(order, 'pending')
  }
}

// 处理删除
const handleDelete = (orderId) => {
  window.deleteOrder(orderId)
}

// 处理复制
const handleCopy = (orderId) => {
  window.copyOrderInfo(orderId)
}

// 处理审核（已出库订单）
const findShippedOrder = orderId => shippedOrders.value.find(
  item => String(item.id) === String(orderId)
)

const handleAudit = (orderId) => {
  window.triggerShippedActionModal(orderId, 'audit', findShippedOrder(orderId))
}

const handleLogistics = (orderId) => {
  const order = findShippedOrder(orderId)
  const logistics = String(order?.logistics_no || '').trim()
  const hasNumber = Boolean(logistics) && !['暂未录入单号', '无单号记录', '暂无记录'].includes(logistics)
  window.triggerShippedActionModal(orderId, hasNumber ? 'edit' : 'entry', order)
}

// 处理管理回单
const handleManageReceipt = (orderId) => {
  window.triggerShippedActionModal(orderId, 'receipt', findShippedOrder(orderId))
}

// 处理查看回单
const handleViewReceipt = (orderId) => {
  window.triggerShippedActionModal(orderId, 'view_receipt', findShippedOrder(orderId))
}

// 获取当前 Tab 名称（供固固助手使用）
const getCurrentTabName = () => {
  const tabNames = ['pending', 'completed', 'shipped', 'materials']
  return tabNames[nomiStore.currentTab] || 'pending'
}

// 固固助手：创建原材料
const handleCreateMaterial = () => {
  if (!canReadMaterials.value || !userStore.hasPerm('touch.material.create')) return
  uploadMaterialModal.value?.open()
}

// 固固助手：日期筛选
const handleDateFilter = ({ type, startDate, endDate }) => {
  if (type === 'shipped') {
    if (startDate && endDate) {
      orderStore.setDateFilter(startDate, endDate)
    } else {
      orderStore.clearDateFilter()
    }
  } else if (type === 'material') {
    // 触发原材料日期筛选事件
    window.dispatchEvent(new CustomEvent('filter-material-date', {
      detail: { startDate, endDate }
    }))
  }
}

// 移动端导航栏隐藏逻辑
let lastScrollY = 0
let ticking = false
let orderEventSource = null
let fallbackPollingInterval = null
let tab0 = null
let tab1 = null
let switchTabHandler = null

const handleHorizontalScroll = (e) => {
  if (e.deltaY !== 0) {
    e.preventDefault()
    e.currentTarget.scrollLeft += e.deltaY
  }
}

const handleScroll = () => {
  if (!ticking) {
    window.requestAnimationFrame(() => {
      const currentScrollY = window.scrollY || document.documentElement.scrollTop

      if (window.innerWidth <= 768) {
        if (currentScrollY > lastScrollY && currentScrollY > 100) {
          navBarHidden.value = true
        } else {
          navBarHidden.value = false
        }
      } else {
        navBarHidden.value = false
      }

      lastScrollY = currentScrollY
      ticking = false
    })
    ticking = true
  }
}

// 监听后端订单变更事件，订单保存后由服务器主动推送到所有前台页面
const connectOrderEvents = () => {
  if (!canReadOrders.value) return
  if (typeof EventSource === 'undefined') {
    console.warn('当前浏览器不支持 SSE，启用轮询降级方案')
    fallbackPollingInterval = setInterval(fetchOrders, 3000)
    return
  }

  const eventSource = new EventSource('/api/orders/events')
  orderEventSource = eventSource
  let hasConnected = false

  eventSource.addEventListener('order-change', (event) => {
    try {
      orderStore.applyOrderEvent(JSON.parse(event.data))
    } catch (error) {
      console.error('解析订单实时事件失败:', error)
    }
  })

  eventSource.onopen = () => {
    // 首次连接前已经有初始化请求；重连后重新拉取一次，补回断线期间错过的事件。
    if (hasConnected) {
      fetchOrders()
    }
    hasConnected = true
  }

  eventSource.onerror = () => {
    // EventSource 会按照服务端返回的 retry 值自动重连，这里不主动关闭连接。
    console.warn('订单实时连接暂时断开，等待自动重连')
  }
}

onMounted(() => {
  watch(() => nomiStore.currentTab, syncIdleReturnCountdown, { immediate: true, flush: 'sync' })
  // 捕获阶段监听，弹窗内的操作和不冒泡的滚动也会重置倒计时。
  idleActivityEvents.forEach(event => {
    document.addEventListener(event, resetIdleReturnCountdown, { capture: true, passive: true })
  })
  document.addEventListener('visibilitychange', handleIdleVisibilityChange)

  // 先建立实时连接，再加载初始数据
  connectOrderEvents()
  fetchOrders()
  fetchMaterialStocks()

  // 监听滚动事件
  window.addEventListener('scroll', handleScroll, { passive: true })

  // 🖱️ 鼠标滚轮横向滚动 (Tab 0 和 Tab 1)
  tab0 = document.getElementById('tab-0')
  tab1 = document.getElementById('tab-1')

  if (tab0) {
    tab0.addEventListener('wheel', handleHorizontalScroll, { passive: false })
  }
  if (tab1) {
    tab1.addEventListener('wheel', handleHorizontalScroll, { passive: false })
  }

  // 监听刷新事件
  window.addEventListener('refresh-orders', fetchOrders)
  window.addEventListener('refresh-materials', fetchMaterialStocks)
  window.addEventListener('refresh-material-outbounds', fetchMaterialStocks)
  window.addEventListener('refresh-material-stocks', fetchMaterialStocks)

  // 监听切换 tab 事件
  switchTabHandler = (e) => {
    if (e.detail && e.detail.index !== undefined) {
      switchTab(e.detail.index)
    }
  }
  window.addEventListener('switch-tab', switchTabHandler)

  // 挂载全局函数（供子组件和原始逻辑调用）
  window.triggerStatusConfirm = (order, status) => {
    confirmModal.value?.open(order, status)
  }
  window.triggerShippedActionModal = (orderId, mode, order) => {
    shippedActionModal.value?.open(orderId, mode, order)
  }
  window.openShippedOrderActionModal = (orderId, mode, imgUrl) => {
    shippedActionModal.value?.open(orderId, mode)
  }
  window.openEditOrderModal = (orderId) => {
    orderFormModal.value?.openEdit(orderId)
  }
  window.openUploadMaterialModal = () => {
    uploadMaterialModal.value?.open()
  }

  // 复制订单信息到剪贴板
  window.copyOrderInfo = (orderId) => {
    const order = orderStore.allOrders.find(o => o.id === orderId)
    if (!order) return

    const isEmployee = !userStore.canAccessAdmin

    // 订单类型文本
    const typeText = (order.type == 1) ? '绝缘订单' : '中固订单'

    // 名称字符数量限制
    let nameLimit = (order.type == 1) ? 8 : 9
    let shortGoodsName = (order.goods_name || '').replace(/\n/g, '').trim().substring(0, nameLimit)

    // 构建复制文本（原生格式）
    let clipText = `【${typeText}】\n`
    if (order.receiver_name) clipText += `姓名：${order.receiver_name}\n`
    if (!isEmployee && order.receiver_phone) clipText += `电话：${order.receiver_phone}\n`
    if (order.receiver_address) clipText += `地址：${order.receiver_address}\n`
    if (shortGoodsName) clipText += `名称：${shortGoodsName}\n`
    if (order.goods_weight) clipText += `重量：${order.goods_weight}\n`
    if (order.goods_quantity) clipText += `件数：${order.goods_quantity}\n`
    if (order.goods_packaging) clipText += `包装：${order.goods_packaging}\n`
    if (!isEmployee && order.logistics_service) clipText += `服务：${order.logistics_service}\n`
    if (order.remark) clipText += `备注：${order.remark}\n`

    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(clipText).then(() => {
        alert('✅ 极简物流信息已成功复制！')
      }).catch(() => {
        fallbackCopyTextToClipboard(clipText)
      })
    } else {
      fallbackCopyTextToClipboard(clipText)
    }
  }

  // 降级复制方案
  const fallbackCopyTextToClipboard = (text) => {
    const textArea = document.createElement('textarea')
    textArea.value = text
    textArea.style.position = 'fixed'
    textArea.style.top = '0'
    textArea.style.left = '0'
    textArea.style.opacity = '0'
    document.body.appendChild(textArea)
    textArea.focus()
    textArea.select()
    try {
      document.execCommand('copy')
      alert('✅ 极简物流信息已成功复制！')
    } catch (err) {
      alert('复制失败，请手动复制')
    }
    document.body.removeChild(textArea)
  }

  // 删除订单
  window.deleteOrder = async (orderId) => {
    if (!confirm('严重安全警告：您确定要彻底物理删除这条订单记录吗？此操作无法撤销！')) {
      return
    }

    try {
      await orderStore.deleteOrderById(orderId)
      fetchOrders()
    } catch (error) {
      alert('网络异常，删除失败')
    }
  }

  // 清理函数
})

onUnmounted(() => {
  stopIdleReturnCountdown()
  idleActivityEvents.forEach(event => {
    document.removeEventListener(event, resetIdleReturnCountdown, true)
  })
  document.removeEventListener('visibilitychange', handleIdleVisibilityChange)

  orderEventSource?.close()
  if (fallbackPollingInterval) {
    clearInterval(fallbackPollingInterval)
  }

  window.removeEventListener('scroll', handleScroll)
  window.removeEventListener('refresh-orders', fetchOrders)
  window.removeEventListener('refresh-materials', fetchMaterialStocks)
  window.removeEventListener('refresh-material-outbounds', fetchMaterialStocks)
  window.removeEventListener('refresh-material-stocks', fetchMaterialStocks)
  if (switchTabHandler) {
    window.removeEventListener('switch-tab', switchTabHandler)
  }

  if (tab0) {
    tab0.removeEventListener('wheel', handleHorizontalScroll)
  }
  if (tab1) {
    tab1.removeEventListener('wheel', handleHorizontalScroll)
  }
})
</script>

<style>
/* 全局body样式重置 */
body {
  background-color: #EDF5FC !important;
  overflow-x: hidden !important;
  padding: 160px 60px 80px 60px !important;
  font-size: 18px !important;
}

/* 电脑端横向滚动 */
@media screen and (min-width: 769px) {
  body {
    min-width: 1920px !important;
    overflow: hidden !important;
  }
}

/* 移动端padding调整 */
@media (max-width: 768px) {
  body {
    padding: 160px 16px 20px 16px !important;
    font-size: 15px !important;
    overflow-y: auto !important;
    overflow-x: hidden !important;
  }
}
</style>

<style scoped>
#mainSection {
  width: 100%;
  min-height: 100vh;
  background: #EDF5FC;
  margin: -160px -60px -80px -60px;
  padding: 160px 60px 80px 60px;
}

.nav-item {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
}

.nav-item-countdown {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-sizing: border-box;
  min-width: 42px;
  padding: 2px 7px;
  border: 1px solid currentColor;
  border-radius: 4px;
  background: rgba(24, 144, 255, 0.08);
  font-size: 14px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1.5;
}

.nav-item-countdown.is-urgent {
  color: #d4380d;
  background: #fff2e8;
}

.tab-pane {
  display: none;
}

.tab-pane.active {
  display: flex;
  gap: 48px;
  align-items: flex-start;
  justify-content: flex-start;
}

/* Tab 0 和 Tab 1 横向滚动布局 */
#tab-0, #tab-1 {
  flex-wrap: nowrap;
  overflow-x: auto;
  overflow-y: hidden;
  height: calc(100vh - 280px);
  align-items: stretch;
  padding-top: 15px;
  padding-bottom: 32px;
  gap: 64px;
  -ms-overflow-style: none;
  scrollbar-width: none;
}

#tab-0::-webkit-scrollbar,
#tab-1::-webkit-scrollbar {
  display: none;
}

/* 电脑端横向滚动增强 */
@media screen and (min-width: 769px) {
  #tab-0.active, #tab-1.active {
    display: flex !important;
    flex-wrap: nowrap !important;
    overflow-x: auto !important;
    overflow-y: hidden !important;
    gap: 30px !important;
    width: 100vw !important;
    margin-left: -60px !important;
    padding: 0 20px 20px 20px !important;
    box-sizing: border-box !important;
    height: calc(100vh - 260px) !important;
    align-items: stretch !important;
    scrollbar-width: none;
    -ms-overflow-style: none;
  }

  #tab-0.active::-webkit-scrollbar,
  #tab-1.active::-webkit-scrollbar {
    display: none !important;
  }

  /* 右侧隐形卡片留白 */
  #tab-0.active::after,
  #tab-1.active::after {
    content: "" !important;
    display: block !important;
    flex: 0 0 20px !important;
    height: 100% !important;
    pointer-events: none !important;
  }
}

/* Tab 2 和 Tab 3 保持默认布局 */
#tab-2, #tab-3 {
  flex-wrap: wrap;
  height: auto;
  overflow: visible;
  gap: 32px;
}

.material-tab-content {
  width: 100%;
}

.material-stock-line {
  display: flex;
  width: 100%;
  align-items: baseline;
  gap: 34px;
  overflow-x: auto;
  padding: 10px 20px 22px;
  color: #344054;
  scrollbar-width: none;
}

.material-stock-line::-webkit-scrollbar {
  display: none;
}

.material-stock-item {
  flex-shrink: 0;
  font-size: 23px;
  font-weight: 750;
  line-height: 1.5;
  white-space: nowrap;
}

.material-stock-item strong {
  color: #08745a;
  font-size: 30px;
  font-weight: 900;
}

.material-stock-item small {
  margin-left: 5px;
  color: #64748b;
  font-size: 15px;
  font-weight: 700;
}

.material-record-list {
  width: 100%;
  padding: 0 20px 40px;
}

/* 移动端响应 */
@media (max-width: 768px) {
  .material-stock-line {
    gap: 22px;
    padding: 8px 0 18px;
  }

  .material-stock-item {
    font-size: 18px;
  }

  .material-stock-item strong {
    font-size: 24px;
  }

  .material-record-list {
    padding: 0 0 24px;
  }

  #tab-0, #tab-1 {
    height: auto !important;
    flex-wrap: wrap !important;
    overflow: visible !important;
    padding-bottom: 0 !important;
    gap: 24px !important;
  }
}
</style>
