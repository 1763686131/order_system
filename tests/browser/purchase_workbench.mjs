import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve, sep } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { createServer } from 'vite'

// Run with node tests/browser/purchase_workbench.mjs [--preview]. The fixture uses no backend.
const root = fileURLToPath(new URL('../../', import.meta.url))
const preview = process.argv.includes('--preview')
const previewDir = join(root, 'purchase-preview.local')
const browserPath = [
  process.env.CHROME_BIN,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/chromium', '/usr/bin/google-chrome'
].find(path => path && existsSync(path))
if (!browserPath) throw new Error('Set CHROME_BIN to an installed Chromium browser')

const html = String.raw`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>采购列表 · 模拟数据验证</title></head>
<body><div id="app"></div><script type="module">
import { createApp, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory, RouterView } from 'vue-router'
import Admin from '/src/views/Admin.vue'
import PurchaseList from '/src/views/admin/purchase/PurchaseList.vue'
import tableLayout from '/src/directives/tableLayout.js'
import request from '/src/api/request.js'
import { useUserStore } from '/src/stores/user.js'
import '/src/assets/styles/main.css'
import '/src/assets/styles/resizable-columns.css'

const scenario = new URLSearchParams(location.search).get('fixture')
const readonly = scenario?.startsWith('readonly-')
const unavailable = scenario?.startsWith('error-')
const errors = []
const calls = []
let failNextList = unavailable
window.EventSource = undefined
window.addEventListener('error', event => errors.push(event.message))
window.addEventListener('unhandledrejection', event => errors.push(String(event.reason)))
const dateAt = offset => {
  const date = new Date()
  date.setDate(date.getDate() + offset)
  return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, '0'), String(date.getDate()).padStart(2, '0')].join('-')
}
const stores = ['城北门店', '滨江门店', '工业园共享备件及原材料中心'].map((name, index) => ({ id: index + 1, name, status: 'active' }))
const suppliers = ['长林五金配件有限公司', '盛泰包装材料供应中心', '嘉禾工业物资有限公司']
  .map((supplierName, index) => ({ id: index + 1, storeId: index + 1, supplierName }))
const items = ['M8 不锈钢内六角螺栓', '加厚瓦楞纸箱（五层）', '工业装配缓冲保护垫', '精密铝合金加工板', '纤维增强包装用打包带']
const order = (id, status, extra = {}) => {
  const store = stores[(id - 1) % stores.length]
  const supplier = suppliers[store.id - 1]
  const receivedQty = status === 'completed' ? 540 : status === 'partial' ? 180 : 0
  const unitPrice = (id % 7 + 1) * 12.8
  const totalAmount = Number((unitPrice * 540).toFixed(2))
  const estimatedAmount = Number((totalAmount * 1.13).toFixed(2))
  const paidAmount = status === 'completed' ? estimatedAmount : status === 'partial' ? Math.round(estimatedAmount / 3) : 0
  const estimatedUnpaidAmount = Number((estimatedAmount - paidAmount).toFixed(2))
  return {
    id, orderNo: 'DEMO-CG-' + String(id).padStart(3, '0'), orderDate: dateAt(-id % 6), createdAt: dateAt(-id % 6) + ' 08:30:00',
    expectedDate: dateAt(id % 4 - 2), sourceType: 'purchase-order', status, storeId: store.id, storeName: store.name,
    supplierId: supplier.id, supplierName: supplier.supplierName, warehouseName: '原材料仓库',
    creator: '陈采购', purchaser: '林文静', totalQuantity: 540, requestedTotalQuantity: 540, totalAmount,
    estimatedAmount, paidAmount, estimatedUnpaidAmount, unpaidAmount: estimatedUnpaidAmount,
    purchasePaymentStatus: !estimatedUnpaidAmount ? 'paid' : paidAmount ? 'partial' : 'unpaid',
    invoiceStatus: id % 2 ? 'unbilled' : 'partial', remark: id % 5 === 1 ? '分批到货，仓库核对批次号' : '',
    items: [{ id: id * 10, orderItemId: id * 10, productType: 'raw-material', productId: id + 100,
      productName: items[id % items.length], supplierName: supplier.supplierName, supplierId: supplier.id,
      productCode: 'CL-' + (id + 100), unit: '件', orderedQty: 540, effectivePurchaseQty: 540, receivedQty,
      remainingQty: 540 - receivedQty, unitPrice, amount: unitPrice * 540 }], ...extra
  }
}
const purchaseOrders = [order(1, 'approved', { expectedDate: dateAt(-2) }), order(2, 'partial', { expectedDate: dateAt(3) }),
  order(3, 'completed'), order(4, 'draft'), order(5, 'pending', { sourceType: 'inbound-application' }),
  order(6, 'pending', { sourceType: 'warehouse-inbound', inboundStatus: 'draft' }), order(7, 'approved', { expectedDate: dateAt(5) }),
  order(8, 'rejected', { sourceType: 'inbound-application' }), order(9, 'cancelled'), order(10, 'draft', { sourceType: 'inbound-application' }),
  order(11, 'partial', { shortClosure: { status: 'pending' } }), order(12, 'completed', { shortClosure: { status: 'closed' } }),
  ...Array.from({ length: 25 }, (_, index) => order(13 + index, ['completed', 'draft', 'cancelled'][index % 3], {
    orderDate: dateAt(-8 - index)
  }))]
const inbound = (id, status, extra = {}) => {
  const storeIndex = (id - 1) % stores.length
  return {
    id, documentNo: 'DEMO-RK-' + id, documentDate: dateAt(-id % 5), storeId: stores[storeIndex].id, storeName: stores[storeIndex].name,
    supplierName: suppliers[storeIndex].supplierName, warehouseName: '原材料仓库', inspector: '许仓管', status,
    totalAmount: 2560, items: [{ id: id * 10, productName: items[id % items.length], unit: '件', productType: 'raw-material',
      expectedQty: 200, receivedQty: 200, unitPrice: 12.8, totalAmount: 2560, batchNo: 'P2026-' + id }], ...extra
  }
}
const stockInbounds = [inbound(101, 'reviewed', { documentSource: 'other', settlementType: 'pending_supplier', supplierName: '' }),
  inbound(102, 'draft'), inbound(103, 'cancelled'), inbound(104, 'reviewed', { purchaseOrderId: 3 }),
  inbound(105, 'reviewed', { purchaseOrderId: 2 }), inbound(106, 'reviewed', { purchaseOrderId: 12 }),
  inbound(107, 'reviewed', { purchaseOrderId: 11 }), inbound(108, 'reviewed'),
  ...Array.from({ length: 25 }, (_, index) => inbound(109 + index, 'reviewed', { documentDate: dateAt(-8 - index) }))]
const returnStates = ['draft', 'audited', 'reversed', 'cancelled', 'audited', 'draft', 'audited', 'reversed']
const purchaseReturns = Array.from({ length: 34 }, (_, index) => {
  const store = stores[index % stores.length]
  const supplier = suppliers[store.id - 1]
  return { id: 201 + index, documentNo: 'DEMO-TH-' + (201 + index), businessDate: dateAt(-index),
    supplierName: supplier.supplierName, supplierId: supplier.id, storeId: store.id, storeName: store.name, status: returnStates[index % returnStates.length],
    originalCost: 648.21 + 200 * index, returnAmount: 600 + 175 * index, createdBy: '林文静', auditedBy: '陈采购',
    items: [{ productName: items[index % items.length], unit: '件', quantity: 35 + index }] }
})

const fixtureResponses = new Map([
  ['/stores', stores], ['/stock-inbounds', stockInbounds], ['/purchase-returns', { items: purchaseReturns }],
  ['/purchase-returns/options', { stores, suppliers }], ['/purchase-invoices', { items: [] }],
  ['/purchase-invoices/context', { storeId: 1, storeName: stores[0].name, suppliers: [] }],
  ['/admin/notifications', { notifications: [] }], ['/admin/messages/conversations', { conversations: [] }],
  ['/admin/peer-transfers/pending', { transfers: [] }]
])
request.defaults.adapter = async config => {
  const { method, url, params } = config
  calls.push({ method, url })
  if (failNextList && (url === '/purchase-orders' || url === '/purchase-returns')) {
    failNextList = false
    throw new Error('模拟网络中断')
  }
  let data
  if (method === 'get' && url === '/purchase-orders') {
    data = params?.excludeWarehouseInbound ? purchaseOrders.filter(row => row.sourceType !== 'warehouse-inbound') : purchaseOrders
  } else if (method === 'get' && fixtureResponses.has(url)) data = fixtureResponses.get(url)
  else if (method === 'get' && url.endsWith('/unread-count')) data = { unreadCount: 0 }
  else {
    const message = 'Unmocked purchase fixture request: ' + method + ' ' + url
    errors.push(message)
    throw new Error(message)
  }
  return { config, data: structuredClone(data), status: 200, statusText: 'OK', headers: {} }
}

const Blank = { render: () => null }
const router = createRouter({ history: createWebHistory(), routes: [{ path: '/admin', component: Admin, children: [
  { path: 'purchase/inbound', name: 'admin-purchase-inbound', component: PurchaseList, props: { mode: 'inbound' } },
  { path: 'purchase/orders', name: 'admin-purchase-orders', component: PurchaseList, props: { mode: 'orders' } },
  { path: 'purchase/returns', name: 'admin-purchase-returns', component: PurchaseList, props: { mode: 'returns' } },
  ...[
    ['purchase/inbound/create', 'admin-purchase-inbound-create'],
    ['purchase/inbound/application/create', 'admin-purchase-inbound-application-create'],
    ['purchase/orders/create', 'admin-purchase-order-create'],
    ['purchase/returns/create', 'admin-purchase-return-create'],
    ['purchase/returns/:id', 'admin-purchase-return-view'], ['settings', 'admin-settings']
  ].map(([path, name]) => ({ path, name, component: Blank }))
] }] })
const pinia = createPinia()
useUserStore(pinia).$patch({ id: 901, username: 'purchase-preview', name: '预览账号', canAccessAdmin: true,
  isSuperAdmin: !readonly, allStores: true, allWarehouses: true,
  permissions: ['admin.route.purchase.inbound', 'admin.route.purchase.orders', 'admin.route.purchase.returns'] })
const app = createApp(RouterView).use(pinia).use(router).directive('table-layout', tableLayout)
app.config.errorHandler = error => errors.push(String(error.stack || error))
app.mount('#app')

const assert = (condition, message) => { if (!condition) throw new Error(message) }
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
const waitFor = async (check, message) => {
  for (let index = 0; index < 130; index++) {
    const result = check()
    if (result) return result
    await pause(50)
  }
  throw new Error(message + (errors.length ? ' / ' + errors.join('; ') : ''))
}
const page = () => document.querySelector('.purchase-list-page')
const text = node => node?.textContent.trim().replace(/\s+/g, ' ') || ''
const visible = node => node?.getClientRects().length > 0 && getComputedStyle(node).visibility === 'visible'
const inViewport = node => {
  if (!visible(node)) return false
  const { left, top, right, bottom } = node.getBoundingClientRect()
  return left >= -1 && top >= -1 && right <= innerWidth + 1 && bottom <= innerHeight + 1
}
const controls = root => [...(root?.querySelectorAll('button, a[href]') || [])].filter(visible)
const control = (label, root = page()) => controls(root).find(node => text(node) === label || node.getAttribute('aria-label') === label)
const count = () => Number(page()?.querySelector('.purchase-search-result [aria-live]')?.textContent.match(/\d+/)?.[0])
const visibleDocument = no => controls(page()).find(node => text(node) === no)
const purchasePath = () => router.currentRoute.value.path
const refresh = () => page().querySelector('.refresh-button')
const rowCount = () => page().querySelectorAll('.record-row').length
const scrollRegion = () => page().querySelector('.table-scroll')
const mobileStatus = () => page().querySelector('select[aria-label="单据状态"]')
const allSelected = () => visible(mobileStatus()) ? mobileStatus().value === 'all'
  : page().querySelector('[data-status="all"]')?.getAttribute('aria-pressed') === 'true'
const setValue = async (input, value) => {
  assert(visible(input), 'Filter input is not visible')
  input.value = value
  input.dispatchEvent(new Event(input.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }))
  await nextTick()
}
const toggleNarrowFilters = async () => {
  const search = () => page()?.querySelector('input[type="search"]')
  if (visible(search())) return search()
  const trigger = controls(page()).find(node => node.hasAttribute('aria-expanded') && text(node).includes('筛选') && !text(node).includes('更多'))
  assert(trigger, 'Mobile filter controls need a visible toggle')
  trigger.click()
  return waitFor(() => visible(search()) && search(), 'Filter disclosure did not expose the search')
}
const selectStatus = async status => {
  const select = mobileStatus()
  if (visible(select)) {
    await setValue(select, status)
    assert(select.selectedOptions[0]?.value === status &&
      Number(text(select.selectedOptions[0]).match(/（(\d+)）$/)?.[1]) === count(), 'Mobile status option must report its matching records')
    return
  }
  const target = page().querySelector('button[data-status="' + status + '"]')
  assert(visible(target), 'Missing status: ' + status)
  target.click()
  await waitFor(() => target.getAttribute('aria-pressed') === 'true', 'Selected status not announced: ' + status)
}
const testModal = async no => {
  const record = await waitFor(() => visibleDocument(no), 'Cannot open ' + no)
  record.click()
  const close = await waitFor(() => document.querySelector('[aria-label="关闭详情"]'), 'No detail dialog for ' + no)
  assert(close.closest('[role="dialog"]')?.textContent.includes(no), 'Detail should retain the selected document number')
  close.click()
  await waitFor(() => !document.querySelector('[aria-label="关闭详情"]'), 'Document detail did not close')
}
const countListCalls = mode => calls.filter(call => call.url === (mode === 'returns' ? '/purchase-returns' : '/purchase-orders')).length
const layout = () => {
  const main = page().closest('main')
  const scroller = scrollRegion()
  const metrics = { viewport: [innerWidth, innerHeight], documentOverflow: document.documentElement.scrollWidth - innerWidth,
    mainOverflow: main.scrollWidth - main.clientWidth, pageOverflow: page().scrollWidth - page().clientWidth,
    tableOverflow: scroller.scrollWidth - scroller.clientWidth, tableBodyHeight: scroller.clientHeight,
    tableVerticalOverflow: scroller.scrollHeight - scroller.clientHeight,
    footerBottom: Math.round(page().querySelector('.table-footer').getBoundingClientRect().bottom) }
  assert(metrics.documentOverflow <= 1 && metrics.mainOverflow <= 1 && metrics.pageOverflow <= 1,
    'Only a table region may scroll horizontally: ' + JSON.stringify(metrics))
  return metrics
}
const checkStickyTable = async () => {
  const scroller = scrollRegion()
  assert(scroller.scrollHeight - scroller.clientHeight > 100, 'Long tables should scroll inside the list card on desktop')
  assert(inViewport(page().querySelector('.table-footer')), 'Pagination must be visible without scrolling the page')
  const header = scroller.querySelector('th')
  assert(inViewport(header), 'Column headings must be visible above records')
  const startingTop = header.getBoundingClientRect().top
  scroller.scrollTop = 120
  await nextTick()
  const remainingTop = header.getBoundingClientRect().top
  assert(scroller.scrollTop > 80 && Math.abs(remainingTop - startingTop) <= 2,
    'Table header must stay visible while scrolling records: ' + startingTop + ' to ' + remainingTop)
  scroller.scrollTop = 0
}
const checkColumnSettings = async () => {
  const settings = page().querySelector('.table-settings-button')
  assert(inViewport(settings), 'The column settings control should be reachable')
  settings.click()
  const dialog = await waitFor(() => document.querySelector('.column-order-dialog[role="dialog"]'), 'Column settings must open the existing dialog')
  assert(dialog.querySelectorAll('[role="switch"]').length > 0, 'Column settings must expose visibility options')
  control('关闭', dialog).click()
  await waitFor(() => !document.querySelector('.column-order-dialog'), 'Column settings did not close')
}
const checkPager = async () => {
  const first = page().querySelector('.record-row .document-link')
  const pagination = page().querySelector('.pagination')
  assert(rowCount() === 30 && !control('下一页', pagination)?.disabled, 'The fixture should contain more than one page')
  control('下一页', pagination).click()
  await waitFor(() => rowCount() > 0 && rowCount() < 30, 'Next page should contain the remaining records')
  assert(first !== page().querySelector('.record-row .document-link'), 'Next page should show different documents')
  control('上一页', pagination).click()
  await waitFor(() => rowCount() === 30, 'Previous page should restore page 1')
}
const checkConfirmation = async (button, title) => {
  assert(visible(button), 'Missing action with confirmation: ' + title)
  button.click()
  const dialog = await waitFor(() => document.querySelector('.custom-modal[aria-label="' + title + '"]'), 'Missing confirmation dialog: ' + title)
  control('取消', dialog).click()
  await waitFor(() => !document.querySelector('.custom-modal[aria-label="' + title + '"]'), 'Confirmation dialog did not close: ' + title)
}
const checkMobileState = node => {
  assert(visible(node), 'Missing mobile empty-state heading or retry control')
  node.scrollIntoView({ block: 'center', inline: 'nearest' })
  assert(inViewport(node), 'State content must be reachable without horizontal table scrolling: ' + text(node))
  assert(scrollRegion().scrollLeft === 0, 'Viewing a mobile empty or error state must not shift the table')
}

window.purchaseTest = {
  scenario,
  async ready() {
    await router.isReady()
    await waitFor(() => page() && Number.isFinite(count()) && count() > 0, 'Purchase list did not load for ' + scenario)
    await document.fonts.ready
  },
  async check() {
    const mode = purchasePath().split('/').at(-1)
    const titles = { inbound: '采购执行', orders: '采购订单', returns: '采购退货' }
    const documents = { inbound: 'DEMO-RK-101', orders: 'DEMO-CG-001', returns: 'DEMO-TH-201' }
    const primary = { inbound: '新增独立入库', orders: '新增采购订单', returns: '新增采购退货' }
    const initialCount = count()
    const mobile = innerWidth < 480
    const heading = page().querySelector('.purchase-page-toolbar h1')
    assert(inViewport(heading) && text(heading) === titles[mode], 'Shared page heading is missing or clipped for ' + mode)
    const measured = layout()
    if (mobile) {
      assert(measured.tableOverflow > 0, 'Wide columns must remain available in the mobile table')
      assert(visible(page().querySelector('.table-scroll-hint')), 'Narrow screens need a horizontal scrolling hint')
      assert(inViewport(mobileStatus()) && !visible(page().querySelector('.purchase-status-tabs')), 'Mobile must present one reachable status filter')
      assert(inViewport(page().querySelector('.record-row .document-link')), 'The first document link must fit below the mobile filter controls')
      for (const input of page().querySelectorAll('.compact-date-range input[type="date"]')) {
        assert(inViewport(input) && input.getBoundingClientRect().height >= 44, 'Mobile date controls need space and a touch-size target')
      }
      const scroller = scrollRegion()
      scroller.scrollLeft = scroller.scrollWidth
      assert(scroller.scrollLeft > 100 && scrollX === 0, 'Horizontal swipes should reach hidden columns without moving the page')
      const scrollBounds = scroller.getBoundingClientRect()
      const withinTableWidth = node => {
        if (!visible(node)) return false
        const bounds = node.getBoundingClientRect()
        return bounds.left >= scrollBounds.left - 1 && bounds.right <= scrollBounds.right + 1
      }
      assert(withinTableWidth(scroller.querySelector('th.table-action-column')), 'The mobile action column heading should fit after swiping')
      assert(controls(scroller.querySelector('.record-row .table-row-actions')).length > 0 &&
        controls(scroller.querySelector('.record-row .table-row-actions')).every(withinTableWidth), 'Mobile row actions must fit once scrolled into view')
      scroller.scrollLeft = 0
    } else {
      assert(!visible(mobileStatus()) && inViewport(page().querySelector('.slider-tab[data-status="all"]')), 'Desktop must present only the status chips')
      assert(inViewport(refresh()) && inViewport(page().querySelector('.compact-keyword input')), 'Default filter and refresh controls must fit on desktop')
      await checkStickyTable()
    }
    if (mode === 'returns') {
      const summary = page().querySelector('.return-summary')
      assert(inViewport(summary) && text(summary).includes('已审核') && text(summary).includes('退货金额'), 'Return accounting summary must remain visible')
    }
    if (readonly) {
      assert(!control(primary[mode]) && !control('导出 Excel'), 'Read-only user should not see create or export controls')
      assert(!page().querySelector('.table-row-actions :is([title="审核退货"], [title="编辑草稿"], [title="删除草稿"])'), 'Read-only user should not see editing, audit, or delete controls')
      assert(visibleDocument(documents[mode]), 'Read-only users must be able to view existing records')
    } else {
      const primaryAction = control(primary[mode], page().querySelector('.purchase-page-actions'))
      assert(inViewport(primaryAction) && refresh(), 'Missing or clipped create or refresh control for ' + mode)
      if (mobile) assert(primaryAction.getBoundingClientRect().height >= 44, 'The mobile create button must have a touch-size hit target')
      assert(visibleDocument(documents[mode]), 'Missing document link for ' + mode)
    }
    if (scenario.startsWith('desktop')) await checkColumnSettings()
    if (!readonly && !scenario.startsWith('laptop')) {
      await checkPager()
      const beforeRefresh = countListCalls(mode)
      refresh().click()
      await waitFor(() => countListCalls(mode) === beforeRefresh + 1 && count() === initialCount && !refresh().disabled, 'Refresh should reload the active list')
      const search = await toggleNarrowFilters()
      await setValue(search, documents[mode])
      await waitFor(() => count() === 1, 'Keyword filter should isolate ' + documents[mode])
      await setValue(search, 'no-matching-purchase-document')
      await waitFor(() => count() === 0, 'A nonexistent keyword must produce an empty list')
      if (mobile) {
        const empty = page().querySelector('.empty-state strong')
        checkMobileState(empty)
      }
      assert(control('重置'), 'The filter area needs a reset button')
      control('重置').click()
      await waitFor(() => count() === initialCount, 'Reset did not restore all records')
      const storeSelect = page().querySelector('.purchase-store-filter select[aria-label="门店"]')
      assert(storeSelect && [...storeSelect.options].some(option => option.value === '2' && text(option) === '滨江门店'), 'Store options are missing')
      await setValue(storeSelect, '2')
      assert(count() > 0 && count() < initialCount, 'Selected store must filter the purchase documents')
      await setValue(storeSelect, '')
      await waitFor(() => count() === initialCount, 'Clearing the store should restore all records')
      await setValue(page().querySelector('input[aria-label="开始日期"]'), dateAt(0))
      await setValue(page().querySelector('input[aria-label="结束日期"]'), dateAt(0))
      assert(count() > 0 && count() < initialCount, 'The chosen date range must filter the list')
      control('重置').click()
      await waitFor(() => count() === initialCount, 'Reset did not clear the date range')
      const all = page().querySelector('[data-status="all"]')
      const defaultBadge = mobile ? Number(text(mobileStatus().selectedOptions[0]).match(/（(\d+)）$/)?.[1])
        : Number(all?.querySelector('.count-badge')?.textContent)
      assert(initialCount === defaultBadge, 'All-status count must match the list')
      await selectStatus({ inbound: 'partial', orders: 'approved', returns: 'audited' }[mode])
      assert(count() > 0 && count() < initialCount, 'Status selection must filter the list')
      await selectStatus('all')
      if (mode !== 'inbound') {
        const more = controls(page()).find(node => text(node).startsWith('更多筛选'))
        assert(more, 'Advanced filters are missing')
        if (more.getAttribute('aria-expanded') !== 'true') more.click()
        const moreSelect = await waitFor(() => {
          const select = page().querySelector('.purchase-advanced-filters select')
          return visible(select) && select
        }, 'Advanced filters did not open')
        await setValue(moreSelect, mode === 'returns' ? '2' : 'partial')
        assert(count() > 0 && count() < initialCount, 'Advanced filter must change matching records')
        control('重置').click()
        await waitFor(() => count() === initialCount, 'Reset did not clear advanced criteria')
      }
      if (mode === 'inbound') {
        const checkbox = page().querySelector('input[aria-label="选择DEMO-RK-102"]')
        assert(checkbox && !checkbox.disabled, 'Draft receipts must remain selectable')
        checkbox.click()
        await waitFor(() => checkbox.checked && !!control('批量删除'), 'Selecting a draft must reveal the bulk action')
        await checkConfirmation(control('批量删除'), '确认批量删除')
        control('清空选择').click()
        await waitFor(() => !checkbox.checked && !control('批量删除'), 'Clearing selection must hide the bulk action')
      }
      if (mode === 'returns') await checkConfirmation(control('审核退货DEMO-TH-201'), '审核采购退货')
      const createRoute = { inbound: 'admin-purchase-inbound-create', orders: 'admin-purchase-order-create', returns: 'admin-purchase-return-create' }
      const listURL = router.currentRoute.value.fullPath
      control(primary[mode]).click()
      await waitFor(() => router.currentRoute.value.name === createRoute[mode], 'Create action must target the right document form')
      await router.push(listURL)
      await this.ready()
      if (mode === 'returns') {
        visibleDocument(documents[mode]).click()
        await waitFor(() => router.currentRoute.value.name === 'admin-purchase-return-view' && router.currentRoute.value.params.id === '201', 'Return detail must navigate to its own route')
      } else {
        await testModal(documents[mode])
        if (mode === 'inbound') {
          await router.push('/admin/purchase/inbound?status=outstanding&todo=overdue&source=fixture')
          await waitFor(() => count() === 1 && visibleDocument('DEMO-CG-001'), 'Dashboard overdue filter must resolve against the receipt queue')
          const chip = page().querySelector('.purchase-todo-filter')
          assert(visible(chip) && chip.getAttribute('aria-label').startsWith('清除首页待办筛选'), 'Dashboard filter needs an announced, clearable chip')
          chip.click()
          await waitFor(() => count() === initialCount && allSelected() && !router.currentRoute.value.query.status &&
            !router.currentRoute.value.query.todo && router.currentRoute.value.query.source === 'fixture', 'Clearing dashboard filter must restore All and keep unrelated query keys')
          await router.push('/admin/purchase/inbound?status=received_pending_review&todo=pending-supplier&source=fixture')
          await waitFor(() => count() === 1 && visibleDocument('DEMO-RK-101'), 'Dashboard pending-supplier filter must resolve against the receipt queue')
          const application = controls(page().querySelector('.purchase-flow-switch')).find(node => text(node).startsWith('采购申请'))
          assert(application, 'Purchase application queue switch is missing')
          application.click()
          await waitFor(() => router.currentRoute.value.query.view === 'applications' && visibleDocument('DEMO-CG-005') &&
            !router.currentRoute.value.query.todo && !router.currentRoute.value.query.status && router.currentRoute.value.query.source === 'fixture',
          'Applications must discard receipt filters, keep unrelated query keys, and show application documents')
          const applicationCreate = control('新增采购申请', page().querySelector('.purchase-page-actions'))
          assert(applicationCreate, 'Application queue must have a different create action')
          applicationCreate.click()
          await waitFor(() => router.currentRoute.value.name === 'admin-purchase-inbound-application-create', 'Application create must open its own form')
        }
      }
    }
    assert(calls.every(call => call.method === 'get') && !errors.length, JSON.stringify(errors))
    return { measured, records: initialCount, permission: readonly ? 'read-only' : 'full' }
  },
  async checkError() {
    await router.isReady()
    const retry = await waitFor(() => control('重新加载'), 'Missing retry control for failed purchase data')
    assert(retry.closest('[role="alert"]')?.textContent.includes('模拟网络中断'), 'Network error must be announced and explained')
    checkMobileState(retry)
    const mode = purchasePath().split('/').at(-1)
    const beforeRetry = countListCalls(mode)
    retry.click()
    await this.ready()
    assert(countListCalls(mode) === beforeRetry + 1 && !control('重新加载'), 'Retry should request the active data once and dismiss the error')
    assert(calls.every(call => call.method === 'get') && !errors.length, JSON.stringify(errors))
    return { mobileRetry: 'visible and functional', recordsAfterRetry: count() }
  }
}
</script></body></html>`

async function waitFor(check, message) {
  for (let index = 0; index < 150; index++) {
    const result = await check()
    if (result) return result
    await delay(100)
  }
  throw new Error(message)
}

const profile = await mkdtemp(join(tmpdir(), 'purchase-workbench-'))
const browserProfile = join(profile, 'chromium')
const server = await createServer({
  root, configFile: false, cacheDir: join(profile, 'vite'), logLevel: 'error',
  resolve: { alias: { '@': join(root, 'src') } },
  server: { host: '127.0.0.1', port: 0, open: false, hmr: false, forwardConsole: false },
  plugins: [vue(), {
    name: 'purchase-workbench-fixture',
    configureServer(vite) {
      vite.middlewares.use(async (req, res, next) => {
        const path = req.url?.split('?')[0]
        if (!/^\/admin\/purchase\/(inbound|orders|returns)$/.test(path) || req.method !== 'GET') return next()
        try {
          res.setHeader('Content-Type', 'text/html; charset=utf-8')
          res.end(await vite.transformIndexHtml(path, html))
        } catch (error) { next(error) }
      })
    }
  }]
})

try {
  await server.listen()
  const child = spawn(browserPath, [
    '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--disable-extensions', '--remote-debugging-port=0',
    '--user-data-dir=' + browserProfile, 'about:blank'
  ], { windowsHide: true })
  let launchError
  let stderr = ''
  child.stderr.on('data', data => { stderr = (stderr + data).slice(-2000) })
  const closed = new Promise(done => {
    child.on('error', error => { launchError = error; done() })
    child.on('close', done)
  })
  let socket
  let send
  try {
    const debugPort = await waitFor(async () => {
      if (launchError) throw launchError
      if (child.exitCode !== null) throw new Error('Chromium exited: ' + stderr)
      try { return Number((await readFile(join(browserProfile, 'DevToolsActivePort'), 'utf8')).split('\n')[0]) }
      catch { return null }
    }, 'Chromium did not publish its local port')
    const tabs = await (await fetch('http://127.0.0.1:' + debugPort + '/json/list')).json()
    socket = new WebSocket(tabs.find(tab => tab.type === 'page').webSocketDebuggerUrl)
    await new Promise((done, reject) => {
      const timer = setTimeout(() => reject(new Error('Chromium connection timed out')), 10000)
      socket.addEventListener('open', () => { clearTimeout(timer); done() }, { once: true })
      socket.addEventListener('error', () => { clearTimeout(timer); reject(new Error('Chromium connection failed')) }, { once: true })
    })
    let nextId = 0
    send = (method, params = {}) => new Promise((done, reject) => {
      const id = ++nextId
      const timeout = setTimeout(() => { socket.removeEventListener('message', receive); reject(new Error(method + ' timed out')) }, 22000)
      const receive = event => {
        const response = JSON.parse(event.data)
        if (response.id !== id) return
        clearTimeout(timeout)
        socket.removeEventListener('message', receive)
        if (response.error) reject(new Error(JSON.stringify(response.error)))
        else done(response.result)
      }
      socket.addEventListener('message', receive)
      socket.send(JSON.stringify({ id, method, params }))
    })
    const evaluate = async (expression, awaitPromise = false) => {
      const result = await send('Runtime.evaluate', { expression, awaitPromise, returnByValue: true })
      if (result.exceptionDetails) throw new Error(result.result?.description || result.exceptionDetails.text)
      return result.result.value
    }
    if (preview) await mkdir(previewDir, { recursive: true })
    const cases = [['desktop', 1920, 919], ['laptop', 1440, 900], ['mobile', 375, 812]]
      .flatMap(([name, width, height]) => ['inbound', 'orders', 'returns'].map(mode => [name + '-' + mode, width, height, mode]))
    cases.push(...['inbound', 'orders', 'returns'].map(mode => ['readonly-' + mode, 1440, 900, mode]))
    cases.push(['error-orders', 375, 812, 'orders'], ['error-returns', 375, 812, 'returns'])
    const port = server.httpServer.address().port
    const failures = []
    for (const [name, width, height, mode] of cases) {
      try {
        const mobile = width === 375
        await send('Emulation.setDeviceMetricsOverride', { width, height, mobile, deviceScaleFactor: 1 })
        await send('Emulation.setTouchEmulationEnabled', { enabled: mobile })
        await send('Page.navigate', { url: 'http://127.0.0.1:' + port + '/admin/purchase/' + mode + '?fixture=' + name })
        await waitFor(() => evaluate('window.purchaseTest?.scenario === ' + JSON.stringify(name)), 'Purchase fixture did not start: ' + name)
        if (name.startsWith('error-')) {
          const result = await evaluate('window.purchaseTest.checkError()', true)
          console.log(name + ': ' + JSON.stringify(result))
          continue
        }
        await evaluate('window.purchaseTest.ready()', true)
        if (preview && /^(desktop|mobile)-/.test(name)) {
          const screenshot = await send('Page.captureScreenshot', { format: 'png' })
          await writeFile(join(previewDir, name + '.png'), Buffer.from(screenshot.data, 'base64'))
        }
        const result = await evaluate('window.purchaseTest.check()', true)
        if (result.measured.viewport[0] !== width || result.measured.viewport[1] !== height) {
          throw new Error('Chromium did not use the requested viewport: ' + result.measured.viewport.join('×'))
        }
        console.log(name + ': ' + JSON.stringify(result))
      } catch (error) {
        failures.push(name)
        console.error(name + ': ' + error.message)
      }
    }
    if (preview) console.log('Synthetic previews: ' + previewDir)
    if (failures.length) throw new Error('Failed purchase workbench scenarios: ' + failures.join(', '))
  } finally {
    if (send && socket?.readyState === WebSocket.OPEN) await Promise.race([send('Browser.close').catch(() => {}), delay(1000)])
    socket?.close()
    if (child.exitCode === null && !launchError) child.kill()
    await closed
  }
} finally {
  await server.close()
  if (!resolve(profile).toLowerCase().startsWith((resolve(tmpdir()) + sep).toLowerCase())) {
    throw new Error('Refusing to clean a profile outside the temp directory')
  }
  await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
