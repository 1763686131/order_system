import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve, sep } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { createServer } from 'vite'

// Run from the repository root: node tests/browser/inventory_workbench.mjs [--preview]
// Isolated Vite + Chromium, mock GET requests only; no backend or database.
const root = fileURLToPath(new URL('../../', import.meta.url))
const preview = process.argv.includes('--preview')
const caseFilter = process.argv.find(value => value.startsWith('--case='))?.slice(7)
const previewDir = join(root, 'inventory-preview.local')
const paths = {
  outbound: '/admin/inventory/material-outbounds',
  inbound: '/admin/inventory/finished-product-inbounds'
}
const browserPath = [
  process.env.CHROME_BIN,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/chromium', '/usr/bin/google-chrome'
].find(path => path && existsSync(path))
if (!browserPath) throw new Error('Set CHROME_BIN to an installed Chromium browser')

const html = String.raw`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>库存单据 · 模拟数据验证</title></head>
<body><div id="app"></div><script type="module">
import { createApp, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory, RouterView } from 'vue-router'
import Admin from '/src/views/Admin.vue'
import MaterialOutboundList from '/src/views/admin/products/MaterialOutboundList.vue'
import FinishedProductInboundList from '/src/views/admin/inventory/FinishedProductInboundList.vue'
import tableLayout from '/src/directives/tableLayout.js'
import request from '/src/api/request.js'
import { useUserStore } from '/src/stores/user.js'
import '/src/assets/styles/main.css'
import '/src/assets/styles/resizable-columns.css'

const scenario = new URLSearchParams(location.search).get('fixture')
const readonly = scenario.startsWith('readonly-')
let failNextList = scenario.startsWith('error-')
const errors = []
const requests = []
window.EventSource = undefined
window.addEventListener('error', event => errors.push(event.message))
window.addEventListener('unhandledrejection', event => errors.push(String(event.reason)))

const dateAt = offset => new Date(Date.UTC(2026, 11, 29 - offset)).toISOString().slice(0, 10)
const number = (kind, index) => 'DEMO-' + kind + '-' + String(index + 1).padStart(3, '0')
const stores = ['城北工厂', '滨江工厂', '工业园备件及生产基地'].map((name, index) => ({ id: 1 + index, name, status: 'active' }))
const warehouses = stores.flatMap((store, index) => [
  { id: 1 + index, storeId: store.id, name: ['一号原料仓', '二号原料仓', '辅料仓'][index] },
  { id: 11 + index, storeId: store.id, name: ['成品东仓', '成品西仓', '成品中转仓'][index] }
])
const products = ['聚醚多元醇 P-2000', '轻质碳酸钙', '环氧树脂 E-51', '高纯二氧化硅', '高分子弹性体']
  .map((productName, index) => ({ id: 51 + index, productName, name: productName, code: 'RM-' + (51 + index), unit: 'kg' }))
const suppliers = [{ id: 1, supplierName: '长林工业材料有限公司', name: '长林工业材料有限公司' }]
const finished = ['高强环氧结构胶', '聚氨酯密封胶', '复合材料灌封胶', '柔性粘接胶']
const actors = ['赵仓管', '陈洁', '林文静', '李工']
const outbound = Array.from({ length: 38 }, (_, i) => {
  const store = stores[i % stores.length]
  const material = products[i % products.length]
  const status = ['draft', 'reviewed', 'draft', 'reviewed', 'cancelled', 'reviewed'][i % 6]
  const source = i % 3 ? 'touch' : 'admin'
  const documentDate = dateAt(i)
  const totalQuantity = 48.5 + (i % 8) * 10
  const item = { id: 5001 + i, productId: material.id, productName: material.name,
    productCode: material.code, specification: '工业级 / 25kg', unit: material.unit, quantity: totalQuantity,
    outboundQuantity: totalQuantity, remark: i % 7 === 0 ? '包装批次与作业记录已核对' : '' }
  return {
    id: 701 + i, documentNo: number('CK', i), version: 1, documentDate, createdAt: documentDate + ' 09:28:00',
    createdBy: actors[i % actors.length], storeId: store.id, storeName: store.name, warehouseId: store.id,
    warehouseName: warehouses.find(row => row.id === store.id).name, source, touchProducedQuantity: i === 2 ? null : 36.2,
    status, totalQuantity, primaryItem: item, items: [item],
    remark: i % 5 === 0 ? '按生产工单领料，留意包装批次' : '',
    auditedBy: status === 'reviewed' ? '田审核' : '', auditedAt: status === 'reviewed' ? documentDate + ' 11:42:00' : '',
    finishedLinked: i === 1 ? true : false,
    finishedInboundId: i === 1 ? 1201 : null,
    finishedInboundNo: i === 1 ? number('RK', 0) : '',
    finishedInboundStatus: i === 1 ? 'draft' : '',
    finishedInboundNeedsCompletion: i === 1,
    deleteRequestedAt: i === 5 ? documentDate + ' 14:50:00' : '',
    canRequestDeletion: !readonly && i !== 5, canApproveDeletion: !readonly && i === 5,
    canWithdrawDeletion: !readonly && i === 5
  }
})

const inbound = Array.from({ length: 53 }, (_, i) => {
  const store = stores[i % stores.length]
  const raw = i === 4 || i % 9 === 8
  const incomplete = i === 0 || i % 11 === 10
  const status = incomplete ? 'draft' : ['reviewed', 'draft', 'posted', 'cancelled', 'posted'][i % 5]
  const warehouseId = raw ? store.id : store.id + 10
  const warehouse = warehouses.find(row => row.id === warehouseId)
  const productName = raw ? products[i % products.length].name : finished[i % finished.length]
  const quantity = 80 + (i % 12) * 8.5
  const item = { id: 6201 + i, productId: 190 + (i % finished.length), productName, productType: raw ? 'raw-material' : 'finished-product',
    productCode: (raw ? 'RM-' : 'CP-') + (201 + i), receivedQty: quantity, unit: raw ? 'kg' : '桶',
    specification: raw ? '工业级 / 25kg' : '20kg / 桶', unitPrice: 105.47, totalAmount: Number((quantity * 105.47).toFixed(2)),
    batchNo: 'P2612-' + String(29 - (i % 18)).padStart(2, '0') }
  return {
    id: 1201 + i, documentNo: number('RK', i), documentDate: dateAt(i),
    type: raw ? 'raw-material' : 'finished-product',
    documentSource: raw ? 'purchase' : 'production', purchaseOrderId: raw ? 440 + i : null,
    status, storeId: store.id, storeName: store.name, warehouseId, warehouseName: warehouse.name,
    supplierId: raw ? 1 : null, workshop: raw ? null : '装配一车间',
    createdBy: actors[i % actors.length], auditedBy: ['reviewed', 'posted'].includes(status) ? '田审核' : '',
    totalQuantity: incomplete ? 0 : quantity, totalAmount: incomplete ? 0 : item.totalAmount,
    remark: i % 4 === 1 ? '生产完工，入库前复核包装与批号' : '',
    sourceMaterialOutboundId: incomplete && !raw ? 702 : null,
    sourceMaterialOutboundNo: incomplete && !raw ? number('CK', 1) : '',
    needsCompletion: incomplete && !raw, items: incomplete && !raw ? [] : [item]
  }
})

const endpoints = new Map([
  ['/material-outbounds', outbound], ['/stock-inbounds', inbound],
  ['/material-outbound-settings', { configured: true, defaultStoreId: 1, defaultWarehouseId: 1, defaultProductId: 51,
    allowedProductIds: products.map(item => item.id), stores, warehouses, products }],
  ['/stores', stores], ['/warehouses', warehouses], ['/suppliers', suppliers],
  ['/admin/notifications', { notifications: [] }], ['/admin/messages/conversations', { conversations: [] }],
  ['/admin/peer-transfers/pending', { transfers: [] }]
])
request.defaults.adapter = async config => {
  const { method, url, params } = config
  requests.push({ method, url, params })
  if (failNextList && ['/material-outbounds', '/stock-inbounds'].includes(url)) {
    failNextList = false
    throw new Error('模拟网络中断')
  }
  let data
  if (method === 'get') {
    if (endpoints.has(url)) data = endpoints.get(url)
    else if (url.endsWith('/unread-count')) data = { unreadCount: 0 }
    else {
      const detail = url.match(/^\/(material-outbounds|stock-inbounds)\/(\d+)$/)
      if (detail) data = endpoints.get('/' + detail[1]).find(row => row.id === Number(detail[2]))
    }
  }
  if (data === undefined) {
    const message = 'Unmocked inventory request: ' + method + ' ' + url
    errors.push(message)
    throw new Error(message)
  }
  return { config, data: structuredClone(data), status: 200, statusText: 'OK', headers: {} }
}

const Outbound = 'admin-inventory-material-outbounds'
const Inbound = 'admin-inventory-finished-product-inbounds'
const Blank = { render: () => null }
const router = createRouter({ history: createWebHistory(), routes: [{ path: '/admin', component: Admin, children: [
  { path: 'inventory/material-outbounds', name: Outbound, component: MaterialOutboundList },
  { path: 'inventory/finished-product-inbounds', name: Inbound, component: FinishedProductInboundList },
  { path: 'inventory/material-outbounds/new', name: 'admin-inventory-material-outbound-new', component: Blank },
  { path: 'inventory/material-outbounds/:id/edit', name: 'admin-inventory-material-outbound-edit', component: Blank },
  { path: 'inventory/finished-product-inbounds/:id/edit', name: 'admin-inventory-finished-product-inbound-edit', component: Blank },
  { path: 'settings', name: 'admin-settings', component: Blank }
] }] })
const pinia = createPinia()
useUserStore(pinia).$patch({ id: 901, username: 'inventory-preview', name: '预览账号', canAccessAdmin: true,
  isSuperAdmin: !readonly, allStores: true, allWarehouses: true,
  permissions: ['admin.route.inventory.material_outbounds', 'admin.route.inventory.stock_in'] })
const app = createApp(RouterView).use(pinia).use(router).directive('table-layout', tableLayout).directive('resizable-columns', tableLayout)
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
const page = () => document.querySelector('.inventory-workbench')
const scroller = () => page()?.querySelector('.workbench-table-scroll')
const rows = () => [...(scroller()?.querySelectorAll('.record-row') || [])]
const footer = () => page()?.querySelector('.workbench-footer')
const text = node => node?.textContent.trim().replace(/\s+/g, ' ') || ''
const visible = node => node?.getClientRects().length > 0 && getComputedStyle(node).visibility === 'visible'
const inViewport = node => {
  if (!visible(node)) return false
  const { left, top, right, bottom } = node.getBoundingClientRect()
  return left >= -1 && top >= -1 && right <= innerWidth + 1 && bottom <= innerHeight + 1
}
const buttons = root => [...(root?.querySelectorAll('button, a[href]') || [])].filter(visible)
const button = (name, root = page()) => buttons(root).find(node =>
  text(node) === name || node.getAttribute('aria-label') === name || node.title === name)
const documentLink = no => rows().map(row => row.querySelector('.document-link')).find(node => text(node) === no)
const actionRow = index => documentLink(number('CK', index))?.closest('tr')
const rowMenu = () => document.querySelector('.inventory-list-actions-menu[role="menu"]')
const menuItems = menu => [...menu.querySelectorAll('[role="menuitem"]')]
const search = () => page()?.querySelector('input[type="search"]')
const current = () => router.currentRoute.value
const listCalls = mode => requests.filter(call => call.url === (mode === 'outbound' ? '/material-outbounds' : '/stock-inbounds'))
const dialog = mode => document.querySelector(mode === 'outbound' ? '.detail-modal[role="dialog"]' : '.detail-drawer[role="dialog"]')
const inputFor = (label, selector) => {
  const exact = page().querySelector(':is(input,select)[aria-label="' + label + '"]')
  const parent = [...page().querySelectorAll('label')].find(node => text(node).startsWith(label))
  return exact || parent?.querySelector(selector || 'input,select')
}
const setValue = async (input, value) => {
  assert(visible(input), 'Missing a visible filter: ' + value)
  input.value = value
  input.dispatchEvent(new Event(input.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }))
  await nextTick()
}
const click = (name, root) => {
  const control = button(name, root)
  assert(control && !control.disabled, 'Missing or disabled control: ' + name)
  control.click()
}
const pressKey = async (node, key) => {
  node.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
  await nextTick()
}
const openOutboundMenu = async index => {
  const group = actionRow(index)?.querySelector('.table-row-actions')
  assert(group, 'Missing action group for ' + number('CK', index))
  const trigger = button('更多操作', group)
  assert(trigger && !trigger.disabled && trigger.getAttribute('aria-haspopup') === 'menu' && trigger.getAttribute('aria-expanded') === 'false',
    'A permitted outbound row must have a named menu button')
  trigger.scrollIntoView({ block: 'center', inline: 'nearest' })
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  trigger.focus({ preventScroll: true })
  trigger.click()
  const menu = await waitFor(() => rowMenu(), 'More actions did not open for ' + number('CK', index))
  const items = menuItems(menu)
  await waitFor(() => document.activeElement === items[0], 'Opening the menu must focus its first action')
  assert(trigger.getAttribute('aria-expanded') === 'true' && trigger.getAttribute('aria-controls') === menu.id,
    'More actions must announce its expanded menu')
  return { trigger, menu, items }
}
const closeOutboundMenu = async trigger => {
  await pressKey(document.activeElement, 'Escape')
  await waitFor(() => !rowMenu() && document.activeElement === trigger && trigger.getAttribute('aria-expanded') === 'false',
    'Escape must close the menu and return focus to its button')
}
const expectMenuLabels = (items, labels) => {
  const actual = items.map(text)
  assert(JSON.stringify(actual) === JSON.stringify(labels), 'Expected menu actions ' + labels.join(', ') + '; found ' + actual.join(', '))
}
const chooseOutboundAction = async (index, label) => {
  const { items } = await openOutboundMenu(index)
  const action = items.find(item => text(item) === label)
  assert(action && !action.disabled, 'Missing or disabled outbound menu action: ' + label)
  action.click()
  await waitFor(() => !rowMenu(), 'Selecting a workflow action should close the menu')
}
const statusButton = (mode, status, label) => mode === 'inbound'
  ? page().querySelector('.status-tabs button[data-status="' + status + '"]')
  : [...page().querySelectorAll('.filter-tabs button')].find(node => text(node).startsWith(label))
const inboundStatusSelect = () => page().querySelector('select[aria-label="单据状态"]')
const setStatus = async (mode, status, label) => {
  const select = mode === 'inbound' ? inboundStatusSelect() : null
  if (visible(select)) {
    await setValue(select, status)
    assert(select.selectedOptions[0]?.value === status && text(select.selectedOptions[0]).includes(label), 'The mobile status option must announce the selected filter')
    return
  }
  const target = statusButton(mode, status, label)
  assert(visible(target), 'Missing status: ' + label)
  target.click()
  await waitFor(() => target.getAttribute('aria-pressed') === 'true', 'The selected status was not announced: ' + label)
}
const showDetail = async (mode, no) => {
  const link = await waitFor(() => documentLink(no), 'Cannot find inventory record ' + no)
  link.click()
  await waitFor(() => text(dialog(mode)?.querySelector('h2')) === no, 'Wrong detail or missing dialog: ' + no)
  return dialog(mode)
}
const hideDetail = async mode => {
  click('关闭', dialog(mode))
  await waitFor(() => !dialog(mode), 'Detail did not close')
}
const stateInViewport = node => {
  assert(visible(node), 'Feedback must have visible content')
  node.scrollIntoView({ block: 'center', inline: 'nearest' })
  assert(inViewport(node) && (!scroller() || !scroller().scrollLeft), 'Feedback should not require horizontal table scrolling')
}
const noAppErrors = () => assert(requests.every(call => call.method === 'get') && !errors.length, JSON.stringify(errors))

const layout = async mode => {
  const root = page()
  const main = root.closest('main')
  const header = root.querySelector('.workbench-header h1')
  const title = mode === 'outbound' ? '原材料出库' : '产成品入库'
  const mobile = innerWidth < 520
  const short = innerHeight < 520
  assert(inViewport(header) && text(header) === title, 'Missing or clipped title: ' + title)
  assert(root.querySelector('.workbench-card .workbench-table'), 'Inventory must use the shared table workbench')
  if (!short) assert(inViewport(search()) && inViewport(button('刷新列表')), 'Search and refresh must fit on-screen')
  if (!mobile && !short && mode === 'inbound' && scroller().scrollHeight - scroller().clientHeight < 100) {
    await setValue(inputFor('每页条数', 'select'), '20')
    await waitFor(() => rows().length === 20, 'Long fixture should have twenty records in the table')
  }
  const mainBounds = main.getBoundingClientRect()
  const pageBounds = root.getBoundingClientRect()
  const measured = {
    viewport: [innerWidth, innerHeight],
    gutters: [Math.round(pageBounds.left - mainBounds.left), Math.round(mainBounds.right - pageBounds.right)],
    outerX: [document.documentElement.scrollWidth - innerWidth, main.scrollWidth - main.clientWidth, root.scrollWidth - root.clientWidth],
    mainY: main.scrollHeight - main.clientHeight,
    tableX: scroller().scrollWidth - scroller().clientWidth,
    tableY: scroller().scrollHeight - scroller().clientHeight,
    footerBottom: Math.round(footer().getBoundingClientRect().bottom)
  }
  assert(measured.outerX.every(value => value <= 1), 'Only the table may overflow horizontally: ' + JSON.stringify(measured))
  if (mode === 'inbound') {
    const chips = page().querySelector('.status-tabs')
    assert(mobile ? inViewport(inboundStatusSelect()) && !visible(chips) : !visible(inboundStatusSelect()) && visible(chips),
      'Inbound must expose exactly one status control for the viewport')
  }
  const actionHead = scroller().querySelector(mode === 'outbound' ? 'th.table-action-column' : '.actions-column, .operation-column')
  const actionGroup = mode === 'outbound' ? rows()[0].querySelector('td.table-action-column .table-row-actions') : null
  if (mode === 'outbound') {
    assert(visible(actionHead) && visible(actionGroup) && getComputedStyle(actionHead).position === 'sticky' &&
      getComputedStyle(actionGroup.closest('td')).position === 'sticky', 'Outbound must keep its action header and row controls fixed at the right')
  }
  if (mobile || short) {
    const region = scroller()
    const firstDocument = rows()[0].querySelector('.document-link')
    assert(measured.tableX > 0, 'Mobile layout should keep the wide table horizontally scrollable')
    if (short) {
      for (const control of [search(), button('刷新列表'), firstDocument]) stateInViewport(control)
    } else {
      assert(inViewport(firstDocument), 'The first real record should be visible on a phone in portrait')
      if (mode === 'inbound') {
        const status = rows()[0].querySelector('.status-tag')
        assert(inViewport(status), 'Mobile status badge should fit without scrolling')
        const badge = status.getBoundingClientRect()
        assert(status.contains(document.elementFromPoint(badge.right - 3, (badge.top + badge.bottom) / 2)),
          'The first receipt status must not be covered by pinned actions')
      }
    }
    const pinnedRight = actionHead?.getBoundingClientRect().right
    region.scrollLeft = region.scrollWidth
    assert(region.scrollLeft > 100 && scrollX === 0, 'Swiping the table must not move the document')
    const regionBounds = region.getBoundingClientRect()
    const actionFits = node => visible(node) && node.getBoundingClientRect().left >= regionBounds.left - 1 &&
      node.getBoundingClientRect().right <= regionBounds.right + 1
    assert(actionFits(actionHead) && buttons(actionGroup || rows()[0].querySelector('.row-actions')).every(actionFits),
      'Right-hand action heading and row buttons should fit after swiping')
    if (mode === 'outbound') assert(Math.abs(actionHead.getBoundingClientRect().right - pinnedRight) < 2,
      'Sliding other columns must not displace the outbound actions')
    region.scrollLeft = 0
  } else {
    assert(measured.gutters.every(value => Math.abs(value - 16) <= 2), 'Desktop list gutters should be 16px: ' + JSON.stringify(measured))
    assert(measured.mainY <= 1 && inViewport(footer()) && measured.tableY > 100, 'Long tables should scroll internally and keep footer at hand: ' + JSON.stringify(measured))
    const region = scroller()
    const heading = region.querySelector('thead th')
    assert(inViewport(heading), 'The table header must be visible')
    const top = heading.getBoundingClientRect().top
    region.scrollTop = 120
    await nextTick()
    assert(region.scrollTop > 80 && Math.abs(heading.getBoundingClientRect().top - top) <= 2, 'Table headings must stick while rows scroll')
    region.scrollTop = 0
  }
  return measured
}

const testOutboundOperationColumn = async () => {
  const row = actionRow(0)
  const group = row?.querySelector('td.table-action-column .table-row-actions')
  const controls = buttons(group)
  const labels = readonly ? ['查看明细'] : ['查看明细', '更多操作']
  assert(JSON.stringify(controls.map(control => control.getAttribute('aria-label'))) === JSON.stringify(labels),
    'The row should show a detail icon followed only by a permitted More button')
  const minimumTarget = matchMedia('(pointer: coarse)').matches ? 44 : 24
  for (const control of controls) {
    const { width, height } = control.getBoundingClientRect()
    assert(control.classList.contains('table-action-button') && control.querySelector('svg[aria-hidden="true"]') && !text(control) &&
      width >= minimumTarget && height >= minimumTarget, 'The row action must be a named icon with an adequate hit target')
  }
  assert(!button('修改', row) && !button('删除', row), 'Workflow actions must not crowd the fixed column')
  controls[0].click()
  await waitFor(() => text(dialog('outbound')?.querySelector('h2')) === number('CK', 0), 'The detail icon must open the original outbound detail')
  await hideDetail('outbound')
  if (readonly) return

  const { trigger, menu, items } = await openOutboundMenu(0)
  expectMenuLabels(items, ['审核', '修改', '删除'])
  assert(!scroller().contains(menu) && inViewport(menu) && !dialog('outbound'),
    'More actions must stay inside the viewport, outside the table scroll area, and not open the row detail')
  for (const item of items) {
    const bounds = item.getBoundingClientRect()
    assert(item.contains(document.elementFromPoint(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2)),
      'The menu item must not be covered by the workbench or viewport edges')
  }
  await pressKey(document.activeElement, 'ArrowDown')
  assert(document.activeElement === items[1], 'ArrowDown must move focus to the next action')
  await pressKey(document.activeElement, 'End')
  assert(document.activeElement === items.at(-1), 'End must focus the last action')
  await pressKey(document.activeElement, 'ArrowDown')
  assert(document.activeElement === items[0], 'Keyboard menu navigation must wrap')
  await closeOutboundMenu(trigger)
}

const openLinked = async (mode, id, no) => {
  const routeName = mode === 'outbound' ? Outbound : Inbound
  await router.push({ name: routeName, query: { documentId: String(id), documentNo: no, source: 'fixture' } })
  await waitFor(() => text(dialog(mode)?.querySelector('h2')) === no, 'Linked document did not open: ' + no)
  const path = (mode === 'outbound' ? '/material-outbounds/' : '/stock-inbounds/') + id
  assert(requests.some(call => call.url === path && (mode !== 'outbound' || call.params?.view === 'admin')), 'Deep link must reload the scoped document')
  await hideDetail(mode)
  await waitFor(() => !current().query.documentId && !current().query.documentNo && current().query.source === 'fixture',
    'Closing a linked detail must remove its query while preserving unrelated keys')
}

const testOutbound = async () => {
  const initial = outbound.length
  const select = inputFor('门店', 'select')
  await setValue(select, '2')
  assert(rows().length > 0 && rows().length < initial && rows().every(row => text(row).includes(stores[1].name)), 'Store must restrict outbound records')
  click('重置筛选')
  await waitFor(() => rows().length === initial, 'Reset must restore all outbound records')
  await setStatus('outbound', 'draft', '待审核')
  assert(rows().length > 0 && rows().length < initial, 'Draft filter should restrict outbound rows')
  await setStatus('outbound', 'all', '全部')
  await setValue(inputFor('开始日期'), dateAt(0))
  await setValue(inputFor('结束日期'), dateAt(0))
  assert(rows().length === 1 && documentLink(number('CK', 0)), 'Date range must show the first outbound document only')
  click('重置筛选')
  await setValue(search(), number('RK', 0))
  await waitFor(() => rows().length === 1 && documentLink(number('CK', 1)), 'Search must find a linked inbound number')
  await setValue(search(), 'no-matching-outbound-record')
  const empty = await waitFor(() => page().querySelector('.list-feedback'), 'Outbound empty state is missing')
  assert(!rows().length && text(empty).includes('原材料出库'), 'Empty outbound state should explain which records are missing')
  if (innerWidth < 520) stateInViewport(empty.querySelector('strong, p') || empty)
  click('重置筛选')
  await waitFor(() => rows().length === initial, 'Reset must clear the outbound keyword')

  const toolbar = page().querySelector('.workbench-header')
  click('触屏录入设置', toolbar)
  const settings = await waitFor(() => document.querySelector('.settings-modal[role="dialog"]'), 'Touch entry settings did not open')
  assert(text(settings).includes('默认门店'), 'Touch settings should show the default store')
  click('关闭', settings)
  await waitFor(() => !document.querySelector('.settings-modal'), 'Touch settings dialog did not close')

  const first = actionRow(0)
  await chooseOutboundAction(0, '审核')
  const panel = await waitFor(() => dialog('outbound')?.querySelector('.audit-choice'), 'Audit should open the existing choice and slide confirmation')
  assert(text(panel).includes('生产领料') && text(panel).includes('仅原材料出库'), 'Both audit purpose choices must be present')
  assert(visible(dialog('outbound').querySelector('input[type="range"]')), 'Audit cannot bypass the slide step')
  click('取消审核', dialog('outbound'))
  await waitFor(() => !dialog('outbound')?.querySelector('.audit-choice'), 'Cancel audit should return to the document without writing')
  await hideDetail('outbound')
  const missingNo = number('CK', 2)
  const touchActions = await openOutboundMenu(2)
  assert(touchActions.items.some(item => text(item) === '审核' && !item.disabled), 'A blank touch estimate does not block audit')
  await closeOutboundMenu(touchActions.trigger)
  const missing = await showDetail('outbound', missingNo)
  click('审核并扣减库存', missing)
  const touchPurpose = await waitFor(() => missing.querySelector('.audit-choice'), 'Touch audit must offer an explicit purpose choice')
  assert(!touchPurpose.querySelector('input:checked') && missing.querySelector('input[type="range"]').disabled,
    'A touch draft has no preselected purpose and must choose before review')
  click('取消审核', missing)
  await hideDetail('outbound')

  const checkbox = first.querySelector('input[type="checkbox"]')
  assert(checkbox && !checkbox.disabled, 'Eligible draft should be selectable')
  checkbox.click()
  const batch = await waitFor(() => page().querySelector('.batch-toolbar'), 'Selecting a record should reveal the bulk action')
  click('批量删除', batch)
  const confirm = await waitFor(() => document.querySelector('[role="alertdialog"]'), 'Bulk actions need confirmation')
  click('取消', confirm)
  checkbox.click()
  await waitFor(() => !page().querySelector('.batch-toolbar'), 'Clearing selection should hide the bulk toolbar')
  if (innerWidth < 520) return

  const reviewedActions = await openOutboundMenu(1)
  expectMenuLabels(reviewedActions.items, ['反审核', '申请删除'])
  await closeOutboundMenu(reviewedActions.trigger)
  await chooseOutboundAction(1, '反审核')
  const reverse = await waitFor(() => document.querySelector('[role="alertdialog"]'), 'Reverse audit must retain its confirmation')
  assert(text(reverse).includes('原材料库存将按原流水回补') && button('确认反审核', reverse), 'Reverse audit should still explain the inventory effect')
  click('取消', reverse)
  await waitFor(() => !document.querySelector('[role="alertdialog"]'), 'Canceling reverse audit must dismiss the confirmation')

  const cancelledActions = await openOutboundMenu(4)
  expectMenuLabels(cancelledActions.items, ['重新启用', '删除'])
  await closeOutboundMenu(cancelledActions.trigger)
  const pendingActions = await openOutboundMenu(5)
  expectMenuLabels(pendingActions.items, ['批准作废', '驳回删除', '撤销删除'])
  await closeOutboundMenu(pendingActions.trigger)
  await chooseOutboundAction(5, '驳回删除')
  const reject = await waitFor(() => document.querySelector('[role="alertdialog"]'), 'Rejecting a deletion must retain its confirmation')
  assert(reject.querySelector('textarea[aria-required="true"]') && button('确认驳回', reject), 'Rejecting a deletion must still require a reason')
  click('取消', reject)
  await waitFor(() => !document.querySelector('[role="alertdialog"]'), 'Canceling the rejection must dismiss the confirmation')

  await openLinked('outbound', 702, number('CK', 1))
  const related = (await showDetail('outbound', number('CK', 1))).querySelector('.inbound-record-link')
  assert(related?.href.includes('finished-product-inbounds?documentId=1201'), 'Material outbound must link to its actual finished receipt')
  related.click()
  await waitFor(() => current().name === Inbound && text(dialog('inbound')?.querySelector('h2')) === number('RK', 0),
    'Linked finished receipt was not opened in its own drawer')
  await hideDetail('inbound')
  await router.push({ name: Outbound })
  await waitFor(() => documentLink(number('CK', 0)), 'Outbound list did not restore after viewing the linked receipt')
  click('录入出库单', page().querySelector('.workbench-header'))
  await waitFor(() => current().name === 'admin-inventory-material-outbound-new', 'Create action must open the existing outbound form')
}

const testInbound = async () => {
  const pageSize = inputFor('每页条数', 'select')
  await setValue(pageSize, '10')
  await waitFor(() => rows().length === 10, 'Inbound should initially show ten records')
  click('下一页', footer())
  await waitFor(() => documentLink(number('RK', 10)), 'Inbound pagination did not load the second page')
  await setValue(pageSize, '20')
  await waitFor(() => rows().length === 20 && documentLink(number('RK', 20)), 'Changing page size should keep a valid page and recompute its range')
  click('上一页', footer())
  await waitFor(() => rows().length === 20 && documentLink(number('RK', 0)), 'Previous page must restore the first records')
  const materialType = inputFor('物料类型', 'select')
  await setValue(materialType, 'raw-material')
  assert(rows().length > 0 && rows().length < 10 && !documentLink(number('RK', 0)), 'Material filter must keep only raw-material receipt records')
  click('重置')
  await setStatus('inbound', 'incomplete', '待补齐')
  assert(rows().length > 0 && rows().length < 20 && documentLink(number('RK', 0)), 'Incomplete status should find linked draft receipts')
  await setStatus('inbound', 'all', '全部')
  await setValue(inputFor('开始日期'), dateAt(1))
  await setValue(inputFor('结束日期'), dateAt(1))
  click('查询')
  await waitFor(() => rows().length === 1 && documentLink(number('RK', 1)), 'Explicit date search should isolate the target receipt')
  click('重置')
  const warehouse = page().querySelector('input[list="stock-warehouse-options"]')
  await setValue(warehouse, '成品西仓')
  click('查询')
  await waitFor(() => rows().length > 0 && rows().every(row => text(row).includes('成品西仓')), 'Warehouse search should restrict the receipts')
  click('重置')
  await setValue(search(), number('RK', 1))
  click('查询')
  await waitFor(() => rows().length === 1 && documentLink(number('RK', 1)), 'Inbound search should match the submitted exact number')
  await setValue(search(), 'no-matching-inbound-record')
  click('查询')
  const empty = await waitFor(() => page().querySelector('.empty-cell'), 'Inbound empty state is missing')
  assert(!rows().length && text(empty).includes('产成品入库'), 'Empty inbound state should explain which list is empty')
  if (innerWidth < 520) stateInViewport(empty.querySelector('strong, p') || empty)
  click('清除筛选', empty)
  await waitFor(() => documentLink(number('RK', 0)), 'Clearing the empty state should restore inbound records')
  assert(button('导出 Excel') && !buttons(page()).some(node => /新增.*(入库|单据)|录入入库/.test(text(node))),
    'Inbound must keep export for the authorized role but not add an inbound create action')

  const dialogBefore = await showDetail('inbound', number('RK', 1))
  assert(text(dialogBefore).includes(finished[1]), 'Inbound detail should show the correct product')
  await hideDetail('inbound')
  click('去审核', documentLink(number('RK', 1)).closest('tr'))
  await waitFor(() => text(dialog('inbound')?.querySelector('h2')) === number('RK', 1) && button('审核', dialog('inbound')),
    'Quick review must open the existing detail confirmation without submitting')
  await hideDetail('inbound')
  if (innerWidth < 520) return

  click('调整表格列')
  const columns = await waitFor(() => document.querySelector('.column-order-dialog[role="dialog"]'), 'Column settings must still open')
  assert(columns.querySelectorAll('[role="switch"]').length > 0, 'Column settings should expose visibility switches')
  click('关闭', columns)
  await waitFor(() => !document.querySelector('.column-order-dialog'), 'Column dialog did not close')
  await openLinked('inbound', 1202, number('RK', 1))
  const need = documentLink(number('RK', 0)).closest('tr')
  click('补齐', need)
  await waitFor(() => current().name === 'admin-inventory-finished-product-inbound-edit' && current().params.id === '1201',
    'The existing 补齐 action must route to the correct receipt editor')
}

window.inventoryFixture = {
  scenario,
  async ready() {
    await router.isReady()
    await waitFor(() => page() && rows().length > 0, 'Inventory workbench did not load: ' + scenario)
    await document.fonts.ready
  },
  async check(mode) {
    const measured = await layout(mode)
    if (mode === 'outbound') await testOutboundOperationColumn()
    if (readonly) {
      assert(!button('录入出库单') && !button('触屏录入设置') && !button('导出 Excel') && !button('打印单据'),
        'Read-only users must not gain create, settings, export, or print')
      if (mode === 'outbound') {
        assert(rows().every(row => {
          const controls = buttons(row.querySelector('.table-row-actions'))
          return controls.length === 1 && controls[0].getAttribute('aria-label') === '查看明细'
        }), 'Every read-only outbound row must offer only its detail action')
      }
      assert(!button('补齐') && !button('去审核'), 'Read-only users must not gain editing or audit')
      const no = number(mode === 'outbound' ? 'CK' : 'RK', 0)
      const detail = await showDetail(mode, no)
      assert(!button('修改', detail) && !button('审核并扣减库存', detail) && !button('审核', detail), 'Read-only detail must exclude write actions')
      await hideDetail(mode)
    } else if (/^(desktop|mobile)-/.test(scenario)) {
      const count = listCalls(mode).length
      click('刷新列表')
      await waitFor(() => listCalls(mode).length === count + 1 && rows().length > 0, 'Refresh must reload only the active records endpoint once')
      if (mode === 'outbound') await testOutbound()
      else await testInbound()
    }
    noAppErrors()
    return { ...measured, permission: readonly ? 'read-only' : 'full' }
  },
  async resizeOutboundColumn() {
    await router.push({ name: Outbound })
    await this.ready()
    const handle = scroller().querySelector('thead [role="separator"]')
    const originalWidth = handle?.getAttribute('aria-valuenow')
    assert(originalWidth, 'Expected a resizable outbound column')
    await pressKey(handle, 'ArrowRight')
    assert(handle.getAttribute('aria-valuenow') !== originalWidth, 'Resizing must change the column width')
    localStorage.removeItem('table-column-widths:inventory-material-outbound-list')
  },
  async checkOutboundWidthAfterResize() {
    await waitFor(() => matchMedia('(max-width: 600px)').matches, 'Expected the narrow layout after resizing the viewport')
    const cell = actionRow(0).querySelector('.table-action-column')
    const bounds = cell.getBoundingClientRect()
    const controls = buttons(cell)
    assert(controls.length === 2 && controls.every(control => {
      const { left, right, width } = control.getBoundingClientRect()
      return width >= 44 && left >= bounds.left && right <= bounds.right
    }), 'After a column resize, switching to a narrow viewport must not clip the pinned actions')
  },
  async checkFailure(mode) {
    await router.isReady()
    const retryLabel = mode === 'outbound' ? '重试' : '重新加载'
    const retry = await waitFor(() => button(retryLabel), 'Failed list should offer retry: ' + mode)
    assert(page().querySelector('[role="alert"]') && rows().length === 0, 'Failed records must be announced and must not look like live data')
    stateInViewport(retry)
    const count = listCalls(mode).length
    retry.click()
    await this.ready()
    assert(!button(retryLabel) && listCalls(mode).length === count + 1, 'Retry must restore live fixture rows once')
    noAppErrors()
    return { mobileRetry: true, records: rows().length }
  }
}
</script></body></html>`

const waitFor = async (check, message) => {
  for (let index = 0; index < 150; index++) {
    const result = await check()
    if (result) return result
    await delay(100)
  }
  throw new Error(message)
}

const profile = await mkdtemp(join(tmpdir(), 'inventory-workbench-'))
const browserProfile = join(profile, 'chromium')
const server = await createServer({
  root, configFile: false, cacheDir: join(profile, 'vite'), logLevel: 'error',
  resolve: { alias: { '@': join(root, 'src') } },
  server: { host: '127.0.0.1', port: 0, open: false, hmr: false, forwardConsole: false },
  plugins: [vue(), {
    name: 'inventory-workbench-fixture',
    configureServer(vite) {
      vite.middlewares.use(async (req, res, next) => {
        const path = req.url?.split('?')[0]
        if (req.method !== 'GET' || !Object.values(paths).includes(path)) return next()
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
    const targets = await (await fetch('http://127.0.0.1:' + debugPort + '/json/list')).json()
    socket = new WebSocket(targets.find(target => target.type === 'page').webSocketDebuggerUrl)
    await new Promise((done, reject) => {
      const timer = setTimeout(() => reject(new Error('Chromium connection timed out')), 10000)
      socket.addEventListener('open', () => { clearTimeout(timer); done() }, { once: true })
      socket.addEventListener('error', () => { clearTimeout(timer); reject(new Error('Chromium connection failed')) }, { once: true })
    })
    let nextId = 0
    const pending = new Map()
    socket.addEventListener('message', event => {
      const response = JSON.parse(event.data)
      const waiter = pending.get(response.id)
      if (!waiter) return
      pending.delete(response.id)
      clearTimeout(waiter.timer)
      if (response.error) waiter.reject(new Error(JSON.stringify(response.error)))
      else waiter.done(response.result)
    })
    send = (method, params = {}) => new Promise((done, reject) => {
      const id = ++nextId
      const timer = setTimeout(() => { pending.delete(id); reject(new Error(method + ' timed out')) }, 22000)
      pending.set(id, { timer, done, reject })
      socket.send(JSON.stringify({ id, method, params }))
    })
    const evaluate = async (expression, awaitPromise = false) => {
      const result = await send('Runtime.evaluate', { expression, awaitPromise, returnByValue: true })
      if (result.exceptionDetails) throw new Error(result.result?.description || result.exceptionDetails.text)
      return result.result.value
    }
    const modes = Object.keys(paths)
    const cases = [['desktop', 1920, 919], ['laptop', 1440, 900], ['mobile', 375, 812], ['landscape', 812, 375],
      ['readonly', 1440, 900], ['error', 375, 812]]
      .flatMap(([size, width, height]) => modes.map(mode => [size + '-' + mode, width, height, mode]))
      .filter(([name]) => !caseFilter || name.includes(caseFilter))
    if (!cases.length) throw new Error('No matching inventory fixture case: ' + caseFilter)
    if (preview) await mkdir(previewDir, { recursive: true })
    const port = server.httpServer.address().port
    const failures = []
    for (const [name, width, height, mode] of cases) {
      try {
        const mobile = width === 375 || name.startsWith('landscape-')
        await send('Emulation.setDeviceMetricsOverride', { width, height, mobile, deviceScaleFactor: 1 })
        await send('Emulation.setTouchEmulationEnabled', { enabled: mobile })
        await send('Page.navigate', { url: 'http://127.0.0.1:' + port + paths[mode] + '?fixture=' + name })
        await waitFor(() => evaluate('window.inventoryFixture?.scenario === ' + JSON.stringify(name)), 'Fixture did not start: ' + name)
        if (name.startsWith('error-')) {
          console.log(name + ': ' + JSON.stringify(await evaluate('window.inventoryFixture.checkFailure(' + JSON.stringify(mode) + ')', true)))
          continue
        }
        await evaluate('window.inventoryFixture.ready()', true)
        if (preview && /^(desktop|mobile)-/.test(name)) {
          const screenshot = await send('Page.captureScreenshot', { format: 'png' })
          await writeFile(join(previewDir, name + '.png'), Buffer.from(screenshot.data, 'base64'))
        }
        const metrics = await evaluate('window.inventoryFixture.check(' + JSON.stringify(mode) + ')', true)
        if (metrics.viewport[0] !== width || metrics.viewport[1] !== height) throw new Error('Wrong viewport: ' + metrics.viewport.join('×'))
        if (name === 'desktop-outbound') {
          await evaluate('window.inventoryFixture.resizeOutboundColumn()', true)
          await send('Emulation.setDeviceMetricsOverride', { width: 375, height: 812, mobile: true, deviceScaleFactor: 1 })
          await evaluate('window.inventoryFixture.checkOutboundWidthAfterResize()', true)
        }
        console.log(name + ': ' + JSON.stringify(metrics))
      } catch (error) {
        console.error(name + ': ' + error.message)
        failures.push(name)
      }
    }
    if (preview) console.log('Synthetic previews: ' + previewDir)
    if (failures.length) throw new Error('Failed inventory workbench cases: ' + failures.join(', '))
  } finally {
    if (send && socket?.readyState === WebSocket.OPEN) await Promise.race([send('Browser.close').catch(() => {}), delay(1000)])
    socket?.close()
    if (child.exitCode === null && !launchError) child.kill()
    await closed
  }
} finally {
  await server.close()
  if (!resolve(profile).toLowerCase().startsWith((resolve(tmpdir()) + sep).toLowerCase())) {
    throw new Error('Refusing cleanup outside the temp directory')
  }
  await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
