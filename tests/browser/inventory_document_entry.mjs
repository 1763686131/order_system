import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { basename, dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { createServer } from 'vite'

// Use the real Vue pages with an in-memory API and no development backend proxy.
const root = fileURLToPath(new URL('../../', import.meta.url))
const route = '/__inventory-document-entry-check'
const browser = [
  process.env.CHROME_BIN,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/chromium'
].find(path => path && existsSync(path))
assert.ok(browser, 'Set CHROME_BIN to an installed Chromium browser')

const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body.fixture { margin: 0; padding: 12px !important; background: #f6f7f9; font-family: system-ui, sans-serif; }</style>
<body class="fixture"><div id="app"></div><pre id="result" hidden>pending</pre>
<script type="module">
import { createApp, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import request from '/src/api/request.js'
import '/src/assets/styles/main.css'
import '/src/assets/styles/resizable-columns.css'
import tableLayout from '/src/directives/tableLayout.js'
import { useUserStore } from '/src/stores/user.js'
import InventoryStocktakes from '/src/views/admin/inventory/InventoryStocktakes.vue'
import InventoryStocktakeEntry from '/src/views/admin/inventory/InventoryStocktakeEntry.vue'
import WarehouseTransfers from '/src/views/admin/inventory/WarehouseTransfers.vue'

const viewport = new URLSearchParams(location.search).get('viewport') || 'desktop'
const result = { pass: false, viewport, checks: [], errors: [] }
window.addEventListener('error', event => result.errors.push(event.message))
window.addEventListener('unhandledrejection', event => result.errors.push(String(event.reason)))
const assert = (condition, message) => { if (!condition) throw new Error(message) }
const same = (actual, expected, message) => assert(JSON.stringify(actual) === JSON.stringify(expected), message + ': ' + JSON.stringify(actual))
const waitFor = async (read, message) => {
  for (let i = 0; i < 200; i++) {
    const value = read()
    if (value) return value
    await new Promise(resolve => setTimeout(resolve, 15))
  }
  throw new Error(message)
}
const quantity = (dialog, label) => dialog.querySelector('input[aria-label="' + label + '"]')
const visibleDialog = () => document.querySelector('.transfer-editor, .stocktake-dialog, .stocktake-editor')
const findButton = (label, scope = document) => [...scope.querySelectorAll('button')]
  .find(button => button.getAttribute('aria-label') === label || button.textContent.trim() === label)
const documentRow = number => findButton(number)?.closest('tr')
const rowMenu = () => document.querySelector('[role="menu"]')
const menuItem = (menu, label) => [...menu.querySelectorAll('[role="menuitem"]')]
  .find(item => item.textContent.trim() === label)
const click = async (label, scope) => {
  const button = findButton(label, scope)
  assert(button && !button.disabled, 'Must have an enabled button: ' + label)
  button.click()
  await nextTick()
}
const pressKey = async (element, key) => {
  element.focus()
  element.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
  await nextTick()
}
const openRowMenu = async (row, label) => {
  const trigger = findButton('更多操作', row)
  assert(trigger && !trigger.disabled && trigger.getAttribute('aria-expanded') === 'false',
    'A permitted row must have an enabled, closed more-actions button')
  trigger.focus({ preventScroll: true })
  trigger.click()
  const menu = await waitFor(rowMenu, 'More actions must open a menu')
  const item = menuItem(menu, label)
  assert(item && !item.disabled && item.getAttribute('aria-disabled') !== 'true' && trigger.getAttribute('aria-expanded') === 'true',
    'The expanded menu must offer the permitted action: ' + label)
  await waitFor(() => menu.contains(document.activeElement), 'Opening the menu must move focus to its actions')
  return { trigger, menu, item }
}
const closeRowMenuWithEscape = async trigger => {
  await pressKey(document.activeElement, 'Escape')
  await waitFor(() => !rowMenu() && document.activeElement === trigger, 'Escape must close the menu and restore trigger focus')
  assert(trigger.getAttribute('aria-expanded') === 'false', 'The closed more-actions button must reset its expanded state')
}
const clickRowMenuItem = async (row, label) => {
  const { item } = await openRowMenu(row, label)
  item.click()
  await nextTick()
}
const verifyReverseConfirmation = async (row, documentNo) => {
  const originalConfirm = window.confirm
  const previousCalls = calls.length
  let prompt
  window.confirm = text => { prompt = text; return false }
  try {
    await clickRowMenuItem(row, '反审核')
    assert(!rowMenu() && prompt?.includes(documentNo) && calls.length === previousCalls && row.textContent.includes('已审核'),
      'Canceling the original reverse-audit confirmation must leave the document untouched')
  } finally {
    window.confirm = originalConfirm
  }
}
const enter = async (element, value) => {
  assert(element && !element.disabled, 'Must have an enabled field for ' + value)
  element.value = value
  element.dispatchEvent(new Event('input', { bubbles: true }))
  await nextTick()
}
const confirmations = []
window.confirm = message => { confirmations.push(message); return true }
const calls = []
const mockDate = '2026-12-24'
const stores = [{ id: 1, name: '测试门店', status: 'active' }]
const warehouses = [
  { id: 11, name: '一号仓', storeId: 1, status: 'active' },
  { id: 12, name: '二号仓', storeId: 1, status: 'active' }
]
const products = [
  { balanceId: 101, productType: 'finished-product', productId: 10, productName: '测试成品胶',
    productCode: 'FP-10', unit: '件', specification: '10kg/组', categoryName: '成品胶', variantName: '蓝桶', variantId: 2, batchNo: 'F-01', binCode: 'A-01', quantity: 10, bookQuantity: 10 },
  { balanceId: 102, productType: 'raw-material', productId: 20, productName: '测试树脂',
    productCode: 'RM-20', unit: '公斤', specification: '25kg/袋', variantName: '', variantId: 0, batchNo: 'R-01', binCode: 'B-01', quantity: 6, bookQuantity: 6 }
]
const noBalance = { balanceId: null, productType: 'finished-product', productId: 30,
  productName: '零库存成品', productCode: 'FP-30', unit: '件', specification: '5kg/组', variantId: 0,
  batchNo: '', binCode: '', bookQuantity: 0 }
const transfers = [{ id: 1, documentNo: 'DBT20261224000001', documentDate: mockDate, storeId: 1,
  sourceWarehouseId: 11, destinationWarehouseId: 12, status: 'posted', createdBy: '测试库管', items: [] }]
const stocktakes = [{ id: 20, documentNo: 'PD20261224-000020', documentDate: mockDate, storeId: 1,
  warehouseId: 11, status: 'audited', createdBy: '测试库管', items: [] }]
let transferPayload, stocktakePayload, awaitingStocktakeRefresh = true, emptyLists = false
const countRequests = (method, url) => calls.filter(call => call.method === method && call.url === url).length
request.defaults.adapter = async config => {
  const { method, url, params } = config
  calls.push({ method, url })
  let data
  if (url === '/stores') data = stores
  else if (url === '/warehouses') data = warehouses
  else if (url === '/warehouse-transfer-balances') {
    assert(params.storeId === 1 && params.warehouseId === 11, 'Transfer picker must request only its source scope')
    data = { items: products, attributeStockMerged: false }
  } else if (url === '/inventory-stocktakes/options') {
    assert(params.storeId === 1 && params.warehouseId === 11, 'Stocktake picker must request only its warehouse scope')
    data = { data: [...products, noBalance], attributeStockMerged: false }
  } else if (method === 'get' && url === '/warehouse-transfers') data = { items: emptyLists ? [] : [...transfers] }
  else if (method === 'get' && url === '/inventory-stocktakes') data = { items: emptyLists ? [] : [...stocktakes] }
  else if (method === 'get' && url.startsWith('/warehouse-transfers/')) {
    data = { transfer: transfers.find(item => item.id === Number(url.split('/').at(-1))) }
  } else if (method === 'get' && url.startsWith('/inventory-stocktakes/')) {
    data = { stocktake: stocktakes.find(item => item.id === Number(url.split('/').at(-1))) }
  } else if (method === 'post' && url === '/warehouse-transfers') {
    transferPayload = JSON.parse(config.data)
    assert(!transferPayload.postStock, 'Transfer save must not request posting')
    const transfer = { ...transferPayload, id: 2, documentNo: 'DBT20261224000002', status: 'draft', version: 1,
      createdBy: '测试库管', items: transferPayload.items.map(line => ({ ...products.find(product => product.balanceId === line.balanceId), id: line.balanceId, quantity: line.quantity })) }
    transfers.unshift(transfer)
    data = { transfer }
  } else if (method === 'post' && url === '/inventory-stocktakes') {
    stocktakePayload = JSON.parse(config.data)
    assert(!stocktakePayload.postStock, 'Stocktake save must not request posting')
    if (awaitingStocktakeRefresh) {
      awaitingStocktakeRefresh = false
      products[1] = { ...products[1], bookQuantity: 7 }
      const issue = { code: 'STOCKTAKE_BOOK_CHANGED', message: '测试树脂的账面数量已变化，请刷新账面数量后再保存。' }
      throw Object.assign(new Error(issue.message), { response: { status: 409, data: issue } })
    }
    const items = stocktakePayload.items.map((line, index) => ({
      ...[...products, noBalance].find(product => product.productId === line.productId), ...line,
      id: 201 + index, snapshotQuantity: line.bookQuantity, expectedAtCount: line.bookQuantity
    }))
    const stocktake = { ...stocktakePayload, id: 20 + stocktakes.length,
      documentNo: 'PD20261224-0000' + (20 + stocktakes.length), createdBy: '测试库管',
      status: 'draft', version: 1, documentAttributeStockMerged: stocktakePayload.attributeStockMerged, items,
      countedItemCount: items.length, itemCount: items.length }
    stocktakes.unshift(stocktake)
    data = { stocktake }
  } else if (method === 'post' && url === '/warehouse-transfers/2/audit') {
    const transfer = transfers.find(item => item.id === 2)
    assert(transfer?.status === 'draft', 'Only a saved transfer can be audited')
    same(JSON.parse(config.data), { version: transfer.version }, 'Transfer audit must use the saved version')
    Object.assign(transfer, { status: 'posted', version: transfer.version + 1 })
    data = { transfer }
  } else if (method === 'post' && url === '/inventory-stocktakes/21/audit') {
    const stocktake = stocktakes.find(item => item.id === 21)
    assert(stocktake?.status === 'draft', 'Only a saved stocktake can be audited')
    same(JSON.parse(config.data), { version: stocktake.version, attributeStockMerged: false }, 'Stocktake audit must use the saved version and stock mode')
    Object.assign(stocktake, { status: 'audited', version: stocktake.version + 1 })
    data = { stocktake }
  } else throw new Error('Unexpected mock request: ' + method + ' ' + url)
  return { config, data: structuredClone(data), status: 200, statusText: 'OK', headers: {} }
}

let app
const mount = async (path, { audit = false, create = true, scoped = true, empty = false } = {}) => {
  app?.unmount()
  emptyLists = empty
  const pinia = createPinia()
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { path: '/transfers', name: 'admin-inventory-transfers', component: WarehouseTransfers },
    { path: '/transfers/new', name: 'admin-inventory-transfer-new', component: WarehouseTransfers },
    { path: '/transfers/:id', name: 'admin-inventory-transfer-detail', component: WarehouseTransfers },
    { path: '/stocktakes', name: 'admin-inventory-stocktakes', component: InventoryStocktakes },
    { path: '/stocktakes/new', name: 'admin-inventory-stocktake-new', component: InventoryStocktakeEntry },
    { path: '/stocktakes/:id', name: 'admin-inventory-stocktake-detail', component: InventoryStocktakeEntry }
  ] })
  await router.push({ path, query: scoped ? { storeId: 1, warehouseId: 11 } : {} })
  await router.isReady()
  app = createApp({ render: () => h(RouterView) }).use(pinia).use(router)
  app.directive('table-layout', tableLayout)
  app.config.errorHandler = error => result.errors.push(String(error.stack || error))
  const actions = [...(create ? ['create'] : []), ...(audit ? ['audit', 'reverse_audit'] : [])]
  useUserStore(pinia).setUser({ id: 2, username: 'fixture', displayName: '测试库管',
    canAccessAdmin: true, allStores: true, allWarehouses: true,
    permissions: ['stocktake', 'transfer'].flatMap(kind =>
      actions.map(action => 'admin.inventory.' + kind + '.' + action)) })
  app.mount('#app')
}
const transferPicker = dialog => dialog.querySelector('section[aria-label="选择调拨商品"]')
const transferOption = (dialog, name) => [...(transferPicker(dialog)?.querySelectorAll('tbody tr') || [])]
  .find(row => row.textContent.includes(name))?.querySelector('button')
const stocktakePicker = dialog => dialog.querySelector('[aria-label="选择盘点商品"]')
const stocktakeOption = (dialog, name) => [...(stocktakePicker(dialog)?.querySelectorAll('.picker-option button') || [])]
  .find(button => button.textContent.includes(name))
const pickerIsBelow = (picker, trigger) => {
  if (!picker || !trigger) return false
  const pickerRect = picker.getBoundingClientRect()
  const triggerRect = trigger.getBoundingClientRect()
  return getComputedStyle(picker).position === 'fixed' && pickerRect.top >= triggerRect.bottom - 1
}
const getTable = (scope, label) => scope.querySelector('table[aria-label="' + label + '"]')
const getHeader = (table, key) => table.querySelector('thead th[data-column-key="' + key + '"]')
const columnOrder = table => [...table.tHead.rows[0].cells].map(cell => cell.dataset.columnKey)
const assertNoProductHint = (input, picker) => {
  assert(input?.matches('input[type="text"]') && !input.value && !input.placeholder && !picker,
    'An empty product cell must show a blank input and keep the picker closed')
}
const assertPickerRow = (button, expected) => {
  const row = button.closest('tr')
  const cell = key => row.querySelector('td[data-column-key="' + key + '"]')
  same(['name', 'model-code', 'type', 'category', 'attributes', 'batch', 'bin', 'quantity', 'unit'].map(key =>
    cell(key)?.textContent.trim()), expected, 'Picker must expose complete stock and product data')
  assert(Math.abs(cell('quantity').getBoundingClientRect().top - cell('unit').getBoundingClientRect().top) < 1,
    'Picker stock quantity and unit must appear on the same line')
}
const verifyTableLayout = async (table, storageKey, firstKey, secondKey) => {
  const first = getHeader(table, firstKey)
  const second = getHeader(table, secondKey)
  const index = first.cellIndex
  const firstCell = table.tBodies[0].rows[0].cells[index]
  const width = first.getBoundingClientRect().width
  const tableWidth = table.getBoundingClientRect().width
  const handle = first.querySelector('.table-column-resize-handle')
  assert(handle, storageKey + ' must expose a column resize handle')
  const pointer = (target, type, x) => target.dispatchEvent(new PointerEvent(type, {
    bubbles: true, cancelable: true, button: 0, pointerId: 1, clientX: x
  }))
  pointer(handle, 'pointerdown', 100)
  pointer(document, 'pointermove', 116)
  pointer(document, 'pointerup', 116)
  await nextTick()
  assert(first.getBoundingClientRect().width > width + 5 &&
    Math.abs(table.getBoundingClientRect().width - tableWidth) < 2, storageKey + ' must resize with a fixed table width')
  assert(localStorage.getItem('table-column-widths:' + storageKey), storageKey + ' must remember column widths')
  first.dispatchEvent(new MouseEvent('dblclick', { bubbles: true, cancelable: true }))
  const settings = await waitFor(() => document.querySelector('.column-order-dialog'), 'Double-click must open column settings')
  const grip = findButton('调整' + second.textContent.trim() + '的位置', settings)
  assert(grip, 'Column settings must allow moving ' + secondKey)
  grip.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp', bubbles: true, cancelable: true }))
  await nextTick()
  await click('应用设置', settings)
  assert(columnOrder(table)[index] === secondKey && columnOrder(table)[index + 1] === firstKey &&
    table.tBodies[0].rows[0].cells[index + 1] === firstCell, storageKey + ' must move both headings and data cells')
  same(JSON.parse(localStorage.getItem('table-column-order:' + storageKey)), columnOrder(table), storageKey + ' saved order')
}

const layouts = [
  { path: '/transfers', endpoint: '/warehouse-transfers', document: 'DBT20261224000001', label: '仓库调拨单据', create: '新建调拨',
    lines: '调拨商品明细', save: '保存调拨单' },
  { path: '/stocktakes', endpoint: '/inventory-stocktakes', document: 'PD20261224-000020', label: '盘点单据', create: '新建盘点单',
    lines: '盘点商品明细', save: '保存盘点单' }
]
const assertContained = (child, parent, message) => {
  assert(child && parent, message)
  const { left, right, width, height } = child.getBoundingClientRect()
  const bounds = parent.getBoundingClientRect()
  assert(width > 0 && height > 0 && left >= bounds.left - 1 && right <= bounds.right + 1, message)
}
const verifyRowActions = async (fixture, table, scroll) => {
  const row = documentRow(fixture.document)
  const head = getHeader(table, 'actions')
  const cell = row.querySelector('td[data-column-key="actions"]')
  const group = cell?.querySelector('.table-row-actions')
  const detail = group && findButton('查看明细', group)
  const more = group && findButton('更多操作', group)
  assert(head?.classList.contains('table-action-column') && cell?.classList.contains('table-action-column') && group,
    'The action column must reuse the sales header and cell styles')
  same([...group.querySelectorAll('button')].map(button => button.getAttribute('aria-label')), ['查看明细', '更多操作'],
    'Show the detail icon before the overflow menu, without adding unrelated actions')
  for (const icon of [detail, more]) {
    assert(icon?.classList.contains('table-action-button') && icon.querySelector('svg[aria-hidden="true"]') && !icon.textContent.trim(),
      'Each inline action must have a named button with only a decorative icon')
    const { width, height } = icon.getBoundingClientRect()
    assert(width >= 24 && height >= 24, 'A compact icon must still have a usable pointer target')
  }
  assert(more.getAttribute('aria-haspopup') === 'menu' && !findButton('反审核', row),
    'The secondary action must be in the overflow menu, not shown as a text button')
  for (const element of [head, cell, detail, more]) assertContained(element, scroll, 'Pinned operations must start in view')
  if (viewport !== 'desktop') {
    const pinnedRight = cell.getBoundingClientRect().right
    assert(scroll.scrollWidth > scroll.clientWidth, 'Wide columns must remain scrollable inside the table region')
    scroll.scrollLeft = scroll.scrollWidth
    assert(scroll.scrollLeft > 0 && Math.abs(cell.getBoundingClientRect().right - pinnedRight) <= 1,
      'The action column must stay fixed as the other columns scroll')
    for (const element of [head, cell, detail, more]) assertContained(element, scroll, 'Pinned operations must stay in view after scrolling')
    // Let the native scroll event finish before opening the next overlay.
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  }
  const page = scroll.closest('.inventory-document-page')
  // Exercise a row near the bottom edge of a short viewport without adding dummy records.
  const bottomGap = innerHeight - more.getBoundingClientRect().bottom
  if (viewport === 'landscape' && bottomGap > 8) page.style.paddingTop = (bottomGap - 8) + 'px'
  try {
    const { trigger, menu, item } = await openRowMenu(row, '反审核')
    const bounds = menu.getBoundingClientRect()
    const choice = item.getBoundingClientRect()
    assert(document.body.contains(menu) && !scroll.contains(menu) && bounds.width > 0 && bounds.height > 0 &&
      bounds.left >= 0 && bounds.top >= 0 && bounds.right <= innerWidth + 1 && bounds.bottom <= innerHeight + 1 &&
      item.contains(document.elementFromPoint(choice.x + choice.width / 2, choice.y + choice.height / 2)),
      'The menu must remain fully visible and clickable outside the table scroll container')
    await closeRowMenuWithEscape(trigger)
  } finally {
    page.style.paddingTop = ''
  }
}
const verifyList = async fixture => {
  await mount(fixture.path, { scoped: false, audit: true })
  await waitFor(() => findButton(fixture.document), 'The document list must load: ' + fixture.path)
  const page = document.querySelector('.inventory-document-page')
  const heading = page?.querySelector('.inventory-document-heading')
  const panel = page?.querySelector('.inventory-document-panel')
  const filters = panel?.querySelector('.inventory-document-filters')
  const scroll = panel?.querySelector('.inventory-document-table-scroll')
  const footer = panel?.querySelector('.inventory-document-list-footer')
  assert(heading?.querySelector('h1') && findButton(fixture.create, heading)?.classList.contains('is-primary'),
    'The heading must contain the title and the primary create action')
  const search = filters?.querySelector('input[type="search"]')
  const refresh = filters && (findButton('刷新列表', filters) || findButton('刷新', filters))
  assert(search?.getAttribute('aria-label') && refresh, 'The toolbar must expose search and refresh')
  const selects = [...filters.querySelectorAll('select')]
  same(selects.map(select => select.labels[0]?.querySelector('span')?.textContent.trim()), ['门店', '状态'],
    'Store and status filters must have visible labels')
  const table = scroll && getTable(scroll, fixture.label)
  assert(table?.tHead?.rows[0].cells.length > 0 && footer, 'Show the semantic document table and result summary')
  await waitFor(() => !refresh.disabled && footer.textContent.includes('共 1 张单据'), 'Show the loaded result count')
  assert(scroll.getAttribute('role') === 'region' && scroll.tabIndex === 0,
    'The table scroll region must be keyboard accessible')
  scroll.focus()
  assert(document.activeElement === scroll, 'The table scroll region must accept focus')

  assert(document.documentElement.scrollWidth <= innerWidth + 1 && page.scrollWidth <= page.clientWidth + 1,
    'Only the table may overflow horizontally')
  assert([document.documentElement, document.body].every(element => getComputedStyle(element).touchAction === 'auto'),
    'The legacy order screen styles must not restrict touch gestures or pinch-zoom on the inventory pages')
  for (const control of [search, ...selects, refresh]) {
    assertContained(control, filters, 'Filter controls must fit within the toolbar')
  }
  await verifyRowActions(fixture, table, scroll)

  await enter(search, 'not-a-matching-document')
  const empty = panel.querySelector('.inventory-document-empty')
  const clear = empty && findButton('清除筛选', empty)
  assert(empty?.textContent.includes('没有符合筛选条件') && footer.textContent.includes('0 / 1 张单据') && clear,
    'A filtered empty list must distinguish no matches and offer a clear action')
  assertContained(clear, panel, 'The clear action must remain visible without scrolling the table')
  await click('清除筛选', empty)
  assert(!search.value && documentRow(fixture.document) && footer.textContent.includes('共 1 张单据') && document.activeElement === search,
    'Clearing filters must restore the saved document, its result count, and keyboard focus')

  const status = selects[1]
  status.value = 'draft'
  status.dispatchEvent(new Event('change', { bubbles: true }))
  await nextTick()
  assert(!documentRow(fixture.document) && footer.textContent.includes('0 / 1 张单据'),
    'Changing status must update both visible rows and count')
  await click('清除筛选', panel.querySelector('.inventory-document-empty'))
  assert(!status.value && documentRow(fixture.document), 'Clearing filters must also reset status')
  const previousReads = countRequests('get', fixture.endpoint)
  refresh.click()
  await waitFor(() => countRequests('get', fixture.endpoint) === previousReads + 1 &&
    !refresh.disabled && documentRow(fixture.document), 'Refreshing must reload the documents')

  await mount(fixture.path, { scoped: false, create: false })
  const viewerRow = await waitFor(() => documentRow(fixture.document), 'A viewer can still read the documents')
  assert(findButton('查看明细', viewerRow) && !findButton('更多操作', viewerRow),
    'A read-only viewer must have a detail icon but no overflow actions')

  await mount(fixture.path, { scoped: false, create: false, empty: true })
  const emptyPage = await waitFor(() => {
    const empty = document.querySelector('.inventory-document-empty')
    return empty && /暂无|没有/.test(empty.textContent) ? empty : null
  }, 'A genuinely empty list must have a separate empty state')
  assert(!findButton(fixture.create) && !emptyPage.textContent.includes(fixture.create) && !findButton('清除筛选', emptyPage),
    'A viewer without create permission must not be prompted to create a document or clear inactive filters')
  result.checks.push(fixture.path + ' list structure, keyboard scroll, filters, counts, and permission-aware empty states')
  result.checks.push(fixture.path + ' pinned action icons, overflow clipping, Escape focus restore, and row permissions')
}

const verifyNarrowEntry = async fixture => {
  await mount(fixture.path + '/new')
  const table = await waitFor(() => getTable(document, fixture.lines), 'The new document editor must load')
  const page = document.querySelector('.inventory-document-page')
  const dialog = visibleDialog()
  const scroll = table.parentElement
  assert(page?.querySelector('h1') === document.activeElement && dialog, 'The document editor must focus its top-level title on entry')
  assert(document.documentElement.scrollWidth <= innerWidth + 1 && page.scrollWidth <= page.clientWidth + 1,
    'Only the line table may overflow horizontally in the editor')
  assertContained(scroll, dialog, 'The wide line table must stay within the editor')
  assert(scroll.scrollWidth > scroll.clientWidth, 'All line columns must remain accessible on a narrow screen')
  assertContained(findButton(fixture.save, dialog), dialog, 'The save action must not overflow the editor')
  result.checks.push(fixture.path + ' editor heading, line grid, and save action fit the narrow viewport')
}

const verifyEntryWorkflows = async () => {
  await mount('/transfers', { audit: true })
  await waitFor(() => findButton('DBT20261224000001'), 'Transfer list must load saved documents')
  assert(!visibleDialog() && !document.querySelector('[aria-label="调拨商品明细"]'), 'Transfer entry must start on the document list only')
  await click('新建调拨')
  let dialog = await waitFor(() => {
    const editor = visibleDialog()
    return editor?.querySelector('[aria-label="调拨商品明细"] tbody tr') && editor
  }, 'New transfer must show the loaded editor and line grid')
  assert(!dialog.matches('dialog'), 'Transfer editor must be rendered in the current page')
  assert(dialog.querySelector('[aria-label="调拨商品明细"] tbody tr'), 'Transfer editor must contain an editable line grid')
  assert(!countRequests('post', '/warehouse-transfers'), 'Opening transfer entry must not save an empty document')
  const transferProductTrigger = quantity(dialog, '为第 1 行选择商品')
  assertNoProductHint(transferProductTrigger, transferPicker(dialog))
  await verifyTableLayout(getTable(dialog, '调拨商品明细'), 'inventory-transfer-entry-lines', 'product', 'model-code')
  await click('选择商品', dialog)
  await click('关闭商品选择', transferPicker(dialog))
  await pressKey(transferProductTrigger, 'Enter')
  await waitFor(() => transferPicker(dialog)?.contains(document.activeElement), 'Keyboard opening must focus the transfer picker')
  await pressKey(document.activeElement, 'Escape')
  assert(!transferPicker(dialog) && document.activeElement === transferProductTrigger, 'Escape must return focus to the transfer product field')
  transferProductTrigger.click()
  await nextTick()
  await waitFor(() => transferPicker(dialog), 'Transfer picker must reopen from the row')
  assert(pickerIsBelow(transferPicker(dialog), transferProductTrigger), 'Transfer picker must appear below the clicked row input')
  await waitFor(() => transferOption(dialog, '测试成品胶'), 'Transfer picker must show finished stock')
  await click('成品库存', transferPicker(dialog))
  assert(transferOption(dialog, '测试成品胶') && !transferOption(dialog, '测试树脂'), 'Finished stock filter must show only finished goods')
  assertPickerRow(transferOption(dialog, '测试成品胶'), ['测试成品胶', 'FP-10', '成品', '成品胶', '蓝桶', 'F-01', 'A-01', '10', '件'])
  await verifyTableLayout(getTable(transferPicker(dialog), '调拨商品选择列表'), 'inventory-transfer-product-picker', 'name', 'type')
  transferOption(dialog, '测试成品胶').click()
  await nextTick()
  await enter(quantity(dialog, '第 1 行调拨数量'), '12')
  await click('选择商品', dialog)
  await click('原材料库存', transferPicker(dialog))
  const rawTransfer = await waitFor(() => transferOption(dialog, '测试树脂'), 'Raw material stock must be available in the same transfer')
  assert(columnOrder(rawTransfer.closest('table'))[0] === 'type', 'Transfer picker must restore its customized order')
  assert(!transferOption(dialog, '测试成品胶'), 'Raw material filter must hide finished goods')
  rawTransfer.click()
  await nextTick()
  await enter(quantity(dialog, '第 2 行调拨数量'), '2')
  await click('保存调拨单', dialog)
  assert(dialog.querySelector('[role="alert"]')?.textContent.includes('不超过在库数量'), 'Transfer must reject quantity that exceeds source stock')
  assert(!countRequests('post', '/warehouse-transfers') && !confirmations.length, 'Invalid transfer must not confirm or send a write')
  await enter(quantity(dialog, '第 1 行调拨数量'), '3')
  assert(!findButton('审核', dialog) && !findButton('保存并过账', dialog), 'Transfer editor must only offer saving')
  await click('保存调拨单', dialog)
  const transferRow = () => documentRow('DBT20261224000002')
  await waitFor(() => !visibleDialog() && transferRow(), 'Saved transfer must return to the document list')
  same(transferPayload.items, [{ balanceId: 101, quantity: 3, remark: '' }, { balanceId: 102, quantity: 2, remark: '' }], 'Transfer must save just the selected stock lines')
  assert(transferPayload.sourceWarehouseId === 11 && transferPayload.destinationWarehouseId === 12, 'Transfer must save distinct warehouses')
  assert(transferPayload.attributeStockMerged === false, 'Transfer must save with the selected attribute stock mode')
  assert(transferRow().textContent.includes('待审核') && !countRequests('post', '/warehouse-transfers/2/audit') && !confirmations.length,
    'Saving a transfer must leave it pending without auditing or confirming posting')
  await clickRowMenuItem(transferRow(), '审核')
  await waitFor(() => !rowMenu() && transferRow()?.textContent.includes('已审核') && findButton('更多操作', transferRow())?.disabled === false,
    'Transfer list must show the audited document and close the menu')
  assert(countRequests('post', '/warehouse-transfers/2/audit') === 1, 'Clicking audit must post the saved transfer once')
  await verifyReverseConfirmation(transferRow(), 'DBT20261224000002')
  await click('查看明细', transferRow())
  dialog = await waitFor(visibleDialog, 'Saved transfer must reopen in the inline editor')
  await waitFor(() => dialog.textContent.includes('测试树脂'), 'Transfer detail must display the saved lines')
  assert(dialog.textContent.includes('测试成品胶') && !dialog.querySelector('button[type="submit"]'), 'Posted transfer must be displayed read-only')
  await click('关闭调拨单', dialog)
  result.checks.push('transfer list-first, separate entry route without a write, type filters, line quantity validation, mixed draft save, list audit, and read-only reopening')

  await mount('/stocktakes', { audit: true })
  await waitFor(() => findButton('PD20261224-000020'), 'Stocktake list must load saved documents')
  assert(!visibleDialog() && !document.querySelector('[aria-label="盘点商品明细"]'), 'Stocktake entry must start on the document list only')
  await click('新建盘点单')
  dialog = await waitFor(visibleDialog, 'New stocktake must show the inline editor')
  assert(!dialog.matches('dialog'), 'Stocktake editor must be rendered in the current page')
  assert(dialog.querySelector('[aria-label="盘点商品明细"] tbody tr'), 'Stocktake editor must contain an editable line grid')
  assert(!countRequests('post', '/inventory-stocktakes'), 'Opening stocktake entry must not save an empty draft')
  const stocktakeProductTrigger = quantity(dialog, '第 1 行商品：选择商品')
  assertNoProductHint(stocktakeProductTrigger, stocktakePicker(dialog))
  await verifyTableLayout(getTable(dialog, '盘点商品明细'), 'inventory-stocktake-entry-lines', 'product', 'attribute')
  await click('选择商品', dialog)
  await click('关闭商品选择', stocktakePicker(dialog))
  await pressKey(stocktakeProductTrigger, 'Enter')
  await waitFor(() => stocktakePicker(dialog)?.contains(document.activeElement), 'Keyboard opening must focus the stocktake picker')
  await pressKey(document.activeElement, 'Escape')
  assert(!stocktakePicker(dialog) && document.activeElement === stocktakeProductTrigger, 'Escape must return focus to the stocktake product field')
  stocktakeProductTrigger.click()
  await nextTick()
  await waitFor(() => stocktakePicker(dialog), 'Stocktake picker must reopen from the row')
  assert(pickerIsBelow(stocktakePicker(dialog), stocktakeProductTrigger), 'Stocktake picker must appear below the clicked row input')
  await click('成品库存', stocktakePicker(dialog))
  const finishedCount = await waitFor(() => stocktakeOption(dialog, '零库存成品'), 'Count picker must offer a finished product with no warehouse balance')
  assert(!stocktakeOption(dialog, '测试树脂'), 'Finished stocktake filter must hide raw materials')
  assertPickerRow(stocktakeOption(dialog, '测试成品胶'), ['测试成品胶', 'FP-10', '成品', '成品胶', '蓝桶', 'F-01', 'A-01', '10', '件'])
  assert(columnOrder(finishedCount.closest('table'))[0] === 'name', 'Stocktake picker must not inherit the transfer picker layout')
  await verifyTableLayout(getTable(stocktakePicker(dialog), '盘点商品选择列表'), 'inventory-stocktake-product-picker', 'name', 'type')
  finishedCount.click()
  await nextTick()
  await enter(quantity(dialog, '第 1 行实际数量'), '4')
  await click('选择商品', dialog)
  await click('原材料库存', stocktakePicker(dialog))
  const rawCount = await waitFor(() => stocktakeOption(dialog, '测试树脂'), 'Count picker must also allow raw materials')
  assert(columnOrder(rawCount.closest('table'))[0] === 'type', 'Stocktake picker must restore its customized order')
  rawCount.click()
  await nextTick()
  await click('保存盘点单', dialog)
  assert(dialog.querySelector('[role="alert"]')?.textContent.includes('第 2 行实际数量'), 'Selected stocktake line must require an explicit count')
  assert(!countRequests('post', '/inventory-stocktakes'), 'Incomplete stocktake must not send a write')
  await enter(quantity(dialog, '第 2 行实际数量'), '0')
  assert(!findButton('审核', dialog) && !findButton('保存并过账', dialog), 'Stocktake editor must only offer saving')
  await click('保存盘点单', dialog)
  await waitFor(() => findButton('刷新账面数量', dialog), 'Changed stock must leave the dialog open with a recovery action')
  await click('刷新账面数量', dialog)
  await waitFor(() => {
    const button = findButton('保存盘点单', dialog)
    return button && !button.disabled
  }, 'Refreshed stocktake can be saved again')
  assert(quantity(dialog, '第 1 行实际数量').value === '4' && quantity(dialog, '第 2 行实际数量').value === '0', 'Refreshing book stock must preserve the entered counts')
  await click('保存盘点单', dialog)
  const stocktakeRow = () => documentRow('PD20261224-000021')
  await waitFor(() => !visibleDialog() && stocktakeRow(), 'Saved stocktake must return to the document list')
  same(stocktakePayload.items.map(item => [item.productType, item.productId, item.countedQuantity, item.bookQuantity]), [
    ['finished-product', 30, 4, 0], ['raw-material', 20, 0, 7]
  ], 'Stocktake must retain zero count and refreshed book quantity in the single document')
  assert(stocktakeRow().textContent.includes('待审核') && !countRequests('post', '/inventory-stocktakes/21/audit'),
    'Saving a stocktake must leave it pending even for an auditor')
  await clickRowMenuItem(stocktakeRow(), '审核')
  await waitFor(() => !rowMenu() && stocktakeRow()?.textContent.includes('已审核') && findButton('更多操作', stocktakeRow())?.disabled === false,
    'Stocktake list must show the audited document and close the menu')
  assert(countRequests('post', '/inventory-stocktakes/21/audit') === 1, 'Clicking audit must post the saved stocktake once')
  await verifyReverseConfirmation(stocktakeRow(), 'PD20261224-000021')
  await click('查看明细', stocktakeRow())
  dialog = await waitFor(visibleDialog, 'Saved stocktake must reopen in the inline editor')
  await waitFor(() => dialog.textContent.includes('零库存成品'), 'Stocktake detail must display the saved finished product')
  assert(dialog.textContent.includes('测试树脂') && !dialog.querySelector('button[type="submit"]'), 'Posted stocktake must be displayed read-only')
  await click('关闭盘点单', dialog)
  result.checks.push('stocktake list-first, separate entry route, no precreated draft, mixed types with zero book/count, stock conflict recovery, list audit, and read-only reopening')

  await mount('/stocktakes')
  await waitFor(() => findButton('新建盘点单') && !findButton('新建盘点单').disabled, 'Stocktake scope must load for ordinary clerk')
  await click('新建盘点单')
  dialog = await waitFor(visibleDialog, 'Ordinary clerk must have a stocktake inline editor')
  await click('选择商品', dialog)
  const clerkProduct = await waitFor(() => stocktakeOption(dialog, '测试成品胶'), 'Clerk must be able to select a product')
  clerkProduct.click()
  await nextTick()
  await enter(quantity(dialog, '第 1 行实际数量'), '10')
  await click('保存盘点单', dialog)
  const clerkRow = await waitFor(() => !visibleDialog() && documentRow('PD20261224-000022'), 'Clerk must be able to save for review')
  assert(clerkRow.textContent.includes('待审核') && !findButton('更多操作', clerkRow) && !countRequests('post', '/inventory-stocktakes/22/audit'),
    'Clerk must save for review without seeing the audit action')
  result.checks.push('stocktake audit permission, pending-review save')
  result.checks.push('reverse-audit confirmation is preserved and canceling makes no request')
  result.checks.push('blank product inputs, anchored pickers, complete stock columns, and persistent resize/reorder on all four tables')
}

try {
  for (const fixture of layouts) {
    await verifyList(fixture)
    if (viewport !== 'desktop') await verifyNarrowEntry(fixture)
  }
  if (viewport === 'desktop') await verifyEntryWorkflows()
  // Measure with the inventory route mounted, after it overrides the legacy desktop minimum width.
  result.size = [innerWidth, innerHeight]
  assert(!result.errors.length, result.errors.join('\\n'))
  result.pass = true
} catch (error) {
  result.error = String(error.stack || error)
} finally {
  app?.unmount()
  document.querySelector('#result').textContent = JSON.stringify(result)
}
</script></body></html>`

const unexpected = []
const server = await createServer({
  root, configFile: false,
  resolve: { alias: { '@': join(root, 'src') } },
  server: { host: '127.0.0.1', port: 0, open: false },
  plugins: [vue(), { name: 'inventory-document-entry-check', configureServer(vite) {
    vite.middlewares.use((req, res, next) => {
      if (!/^\/(api|uploads)(\/|\?|$)/.test(req.url)) return next()
      unexpected.push(req.url)
      res.writeHead(500).end()
    })
    vite.middlewares.use(route, async (_req, res, next) => {
      try {
        res.setHeader('Content-Type', 'text/html; charset=utf-8')
        res.end(await vite.transformIndexHtml(route, html))
      } catch (error) { next(error) }
    })
  } }]
})

const prefix = 'inventory-document-entry-'
const profile = await mkdtemp(join(tmpdir(), prefix))
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
let child, closed, socket
try {
  await server.listen()
  child = spawn(browser, [
    '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--disable-extensions', '--user-data-dir=' + profile,
    '--window-size=1440,1000', '--remote-debugging-port=0',
    'http://127.0.0.1:' + server.httpServer.address().port + route
  ], { windowsHide: true })
  let stderr = ''
  child.stderr.on('data', chunk => { stderr = (stderr + chunk).slice(-3000) })
  child.once('error', error => { stderr += error.message })
  closed = new Promise(resolve => child.once('close', resolve))
  let port
  for (let i = 0; i < 100 && !port; i++) {
    try { port = Number((await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0]) }
    catch { await pause(100) }
  }
  assert.ok(port, 'Chromium must start: ' + stderr)
  const targets = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()
  const target = targets.find(page => page.url.endsWith(route)) || targets.find(page => page.type === 'page')
  socket = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((resolve, reject) => {
    socket.addEventListener('open', resolve, { once: true })
    socket.addEventListener('error', reject, { once: true })
  })
  let id = 0
  const send = (method, params) => new Promise((resolve, reject) => {
    const requestId = ++id
    const timeout = setTimeout(() => {
      socket.removeEventListener('message', receive)
      reject(new Error(method + ' timed out'))
    }, 5000)
    const receive = event => {
      const response = JSON.parse(event.data)
      if (response.id !== requestId) return
      clearTimeout(timeout)
      socket.removeEventListener('message', receive)
      if (response.error) reject(new Error(response.error.message))
      else resolve(response.result)
    }
    socket.addEventListener('message', receive)
    socket.send(JSON.stringify({ id: requestId, method, params }))
  })
  const verifyResult = async (viewport, size) => {
    let result
    for (let i = 0; i < 200; i++) {
      const response = await send('Runtime.evaluate', {
        expression: 'document.querySelector("#result")?.textContent',
        returnByValue: true
      })
      const output = response.result?.value
      if (output && output !== 'pending') {
        const candidate = JSON.parse(output)
        if (candidate.viewport === viewport) { result = candidate; break }
      }
      await pause(100)
    }
    console.log(JSON.stringify(result || { pass: false, viewport, error: 'Timed out', stderr }))
    assert.equal(result?.pass, true, result?.error || 'Browser regression timed out: ' + viewport)
    if (size) assert.deepEqual(result.size, size, 'The responsive test must run at the requested viewport')
  }
  await verifyResult('desktop')
  await send('Emulation.setTouchEmulationEnabled', { enabled: true })
  for (const [viewport, width, height] of [['mobile', 375, 812], ['landscape', 812, 375]]) {
    await send('Emulation.setDeviceMetricsOverride', { width, height, mobile: true, deviceScaleFactor: 1 })
    if (viewport === 'landscape') {
      await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] })
    }
    const { errorText } = await send('Page.navigate', {
      url: 'http://127.0.0.1:' + server.httpServer.address().port + route + '?viewport=' + viewport
    })
    assert.ok(!errorText, errorText)
    await verifyResult(viewport, [width, height])
  }
  assert.deepEqual(unexpected, [], 'Browser must not request application data outside the mocks')
} finally {
  if (socket?.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({ id: -1, method: 'Browser.close' }))
    await Promise.race([closed, pause(1500)])
  }
  socket?.close()
  if (child && child.exitCode === null) child.kill()
  if (closed) await closed
  await server.close()
  if (dirname(resolve(profile)).toLowerCase() !== resolve(tmpdir()).toLowerCase() || !basename(profile).startsWith(prefix)) {
    throw new Error('Refusing cleanup outside the temporary browser profile')
  }
  await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
