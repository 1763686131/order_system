import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { basename, dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../../', import.meta.url))
const route = '/__inventory-inbound-entry-check'
const browser = [
  process.env.CHROME_BIN,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/chromium'
].find(path => path && existsSync(path))
assert.ok(browser, 'Set CHROME_BIN to an installed Chromium browser')

const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<div id="app"></div><pre id="result">pending</pre>
<script type="module">
import { createApp, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { RouterView } from 'vue-router'
import * as XLSX from 'xlsx'
import router from '/src/router/index.js'
import request from '/src/api/request.js'
import tableLayout from '/src/directives/tableLayout.js'
import { useUserStore } from '/src/stores/user.js'
import '/src/assets/styles/main.css'
import '/src/assets/styles/resizable-columns.css'

const result = { pass: false, checks: [], errors: [] }
const inboundPath = '/admin/inventory/finished-product-inbounds'
const inboundRoute = 'admin-inventory-finished-product-inbounds'
const inboundEditRoute = 'admin-inventory-finished-product-inbound-edit'
const oldInboundPath = '/admin/stock/in'
// The Admin shell otherwise starts a notification stream outside Axios.
window.EventSource = undefined
window.addEventListener('error', event => result.errors.push(event.message))
window.addEventListener('unhandledrejection', event => result.errors.push(String(event.reason)))
const assert = (condition, message) => { if (!condition) throw new Error(message) }
const same = (actual, expected, message) => assert(JSON.stringify(actual) === JSON.stringify(expected), message + ': ' + JSON.stringify(actual))
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
const waitFor = async (read, message) => {
  for (let i = 0; i < 300; i++) {
    const value = read()
    if (value) return value
    await pause(20)
  }
  throw new Error(message)
}
const sheet = () => document.querySelector('.stock-in-sheet')
const receiptTotal = () => sheet().querySelector('.detail-table tfoot td.numeric').textContent.trim()
const lines = () => [...(sheet()?.querySelectorAll('.detail-table tbody tr') || [])]
const button = (label, scope = document) => [...scope.querySelectorAll('button')].find(element =>
  [element.textContent.trim(), element.getAttribute('aria-label'), element.title].includes(label))
const click = async (label, scope) => {
  const element = button(label, scope)
  assert(element && !element.disabled, 'Must have an enabled button: ' + label)
  element.click()
  await nextTick()
}
const drawer = () => document.querySelector('.detail-drawer')
const actionPanel = () => document.querySelector('.production-action-dialog[open]')
const selectIncompleteStatus = async () => {
  const select = document.querySelector('select[aria-label="单据状态"]')
  if (select?.getClientRects().length) {
    select.value = 'incomplete'
    select.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
    assert(select.selectedOptions[0]?.value === 'incomplete', 'The native status control must retain the selected filter')
    return
  }
  const status = await waitFor(() => document.querySelector('.status-tabs button[data-status="incomplete"]'),
    'The inbound list must offer the incomplete status filter')
  status.click()
  await nextTick()
  assert(status.getAttribute('aria-pressed') === 'true', 'The incomplete status must announce selection')
}
const readExport = async sheetName => {
  let workbookBlob
  const createObjectURL = URL.createObjectURL
  URL.createObjectURL = blob => { workbookBlob = blob; return createObjectURL.call(URL, blob) }
  const cancelDownload = event => {
    if (event.target instanceof HTMLAnchorElement && event.target.hasAttribute('download')) event.preventDefault()
  }
  document.addEventListener('click', cancelDownload, true)
  try {
    await click('导出 Excel')
  } finally {
    document.removeEventListener('click', cancelDownload, true)
    URL.createObjectURL = createObjectURL
  }
  assert(workbookBlob instanceof Blob, 'Export must create an Excel workbook')
  const workbook = XLSX.read(await workbookBlob.arrayBuffer(), { type: 'array' })
  assert(workbook.Sheets[sheetName], 'The exported workbook must contain ' + sheetName)
  return XLSX.utils.sheet_to_json(workbook.Sheets[sheetName], { header: 1, defval: '' })
}
const exportHeaders = counterparty => [
  '单据编号', '业务类型', '单据日期', '仓库', counterparty, '物料名称', '总品种数', '总数量', '价税合计', '制单人', '状态'
]
const enter = async (element, value) => {
  assert(element && !element.disabled && !element.readOnly, 'Must have an editable field for ' + value)
  element.value = value
  element.dispatchEvent(new Event(element.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }))
  await nextTick()
}
const field = (name, selector = 'input, select, textarea') => [...sheet().querySelectorAll('label')]
  .find(label => label.querySelector('span')?.textContent.trim().startsWith(name))?.querySelector(selector)
const cellInput = (i, label) => lines()[i].querySelector('[aria-label="第 ' + (i + 1) + ' 行' + label + '"]')
const productTrigger = i => lines()[i].querySelector('[data-inbound-product-key]')
const assertBlankProductTrigger = i => {
  const trigger = productTrigger(i)
  assert(trigger?.textContent.trim() === '' && trigger.querySelector('svg[aria-hidden="true"]') &&
    trigger.getAttribute('aria-label') === '第 ' + (i + 1) + ' 行选择商品' && trigger.getAttribute('aria-haspopup') === 'dialog' &&
    !trigger.disabled, 'An empty product cell has no placeholder text, but keeps an enabled, named search control')
}
const option = name => [...document.querySelectorAll('.stock-in-picker [data-picker-option]')]
  .find(element => element.textContent.includes(name))
const selectProduct = async (i, name, search, ...filteredOut) => {
  productTrigger(i).click()
  const searchInput = await waitFor(() => document.querySelector('.stock-in-picker input[aria-label="搜索商品"]'), 'Row picker must open')
  await enter(searchInput, search)
  const product = await waitFor(() => option(name), 'Search must find ' + name + ' by ' + search)
  for (const excluded of filteredOut) assert(!option(excluded), 'Search or store scope must exclude ' + excluded)
  product.click()
  await nextTick()
  assert(!document.querySelector('.stock-in-picker'), 'Picking a product must close the filter panel')
}
const searchForm = () => document.querySelector('.stock-record-page .search-grid')
const numberField = () => searchForm()?.querySelector('label:first-child input[type="search"]')
const recordsTable = () => document.querySelector('.stock-record-page .records-table')
const inboundMenu = () => button('产成品入库', document.querySelector('#admin-sidebar'))
const tableHeaders = () => [...recordsTable().tHead.rows[0].cells]
const columnOrder = () => tableHeaders().map(header => header.dataset.columnKey)
const recordRow = record => button(record.documentNo, recordsTable())?.closest('tr')
const recordCell = (record, key) => recordRow(record).querySelector('td[data-column-key="' + key + '"]')
const headerCell = key => recordsTable().querySelector('th[data-column-key="' + key + '"]')
const columnSettings = () => document.querySelector('.column-order-dialog')
const pageHeading = () => document.querySelector('.inbound-entry-page h1')
const sourcePanel = () => document.querySelector('.inbound-material-source')
const sourceDetails = () => sourcePanel()?.querySelector('details.inbound-material-source__details')
const sourceTable = () => sourceDetails()?.querySelector('.source-table')
const sourceFooter = () => sourcePanel()?.querySelector('.source-footer')
const sourceFooterFields = () => [...sourceFooter().children].map(field =>
  [field.querySelector('dt').textContent.trim(), field.querySelector('dd').textContent.trim()])
const detailTable = () => sheet()?.querySelector('.detail-table')
const columnOf = (table, key) => table.tHead.querySelector('th[data-column-key="' + key + '"]')
const layoutRow = (dialog, key) => dialog.querySelector('[data-column-order-key="' + key + '"]')
const assertTableLayout = (table, order) => {
  const keys = cells => Array.from(cells, cell => cell.dataset.columnKey)
  same(keys(table.tHead.rows[0].cells), order, 'Table headings follow the configured order')
  same(keys(table.querySelectorAll(':scope > colgroup > col')), order, 'Column definitions follow the configured order')
  for (const row of table.tBodies[0].rows) same(keys(row.cells), order, 'Each detail row stays aligned with its heading')
}
const assertDetailFooter = (table, order) => {
  const cells = [...table.tFoot.rows[0].cells]
  const columnSpan = list => list.reduce((sum, cell) => sum + cell.colSpan, 0)
  same(columnSpan(cells), order.length, 'The merged receipt footer covers the table exactly once')
  for (const key of ['received-quantity', 'tax', 'total-amount']) {
    const cell = cells.find(element => element.dataset.columnKey === key)
    assert(cell, 'The receipt footer retains ' + key)
    same(columnSpan(cells.slice(0, cells.indexOf(cell))), order.indexOf(key), 'The receipt footer stays beneath ' + key)
    const columnBox = columnOf(table, key).getBoundingClientRect()
    const cellBox = cell.getBoundingClientRect()
    assert(Math.abs(columnBox.left - cellBox.left) < 2 && Math.abs(columnBox.width - cellBox.width) < 2,
      'The receipt footer visually aligns with ' + key)
  }
}
const dispatchPointer = (element, type, pointerId, options = {}) => element.dispatchEvent(new PointerEvent(type, {
  bubbles: true, cancelable: true, pointerId, isPrimary: true, pointerType: window.innerWidth < 760 ? 'touch' : 'mouse', ...options
}))
const openTableLayout = (table, key) => {
  columnOf(table, key).dispatchEvent(new MouseEvent('dblclick', { bubbles: true, cancelable: true, detail: 2 }))
  return waitFor(columnSettings, 'The shared column settings opens from the header')
}
const reorderTableColumn = async (dialog, moving, target, order, storageKey) => {
  const bounds = layoutRow(dialog, target).getBoundingClientRect()
  dispatchPointer(layoutRow(dialog, moving).querySelector('.column-order-grip'), 'pointerdown', 8, { button: 0 })
  dispatchPointer(document, 'pointermove', 8, { clientX: bounds.left + 70, clientY: bounds.top + 6 })
  dispatchPointer(document, 'pointerup', 8)
  await nextTick()
  same([...dialog.querySelectorAll('[data-column-order-key]')].map(row => row.dataset.columnOrderKey), order,
    'Dragging the shared grip changes the draft column order')
  await click('应用设置', dialog)
  await waitFor(() => !columnSettings(), 'Applying the custom order closes the dialog')
  same(JSON.parse(localStorage.getItem('table-column-order:' + storageKey)), order, 'Each table keeps its own stored order')
}
const resizeTableColumn = (table, key, delta, storageKey) => {
  const header = columnOf(table, key)
  const handle = header.querySelector('[role="separator"]')
  assert(handle?.tabIndex === 0 && handle.getBoundingClientRect().width > 0, 'The shared resize handle is visible and focusable')
  const { right, top, height, width } = header.getBoundingClientRect()
  const tableWidth = table.getBoundingClientRect().width
  dispatchPointer(handle, 'pointerdown', 9, { button: 0, clientX: right, clientY: top + height / 2 })
  dispatchPointer(document, 'pointermove', 9, { clientX: right + delta })
  dispatchPointer(document, 'pointerup', 9)
  const adjustedWidth = header.getBoundingClientRect().width
  assert(Math.sign(delta) * (adjustedWidth - width) > 12 && Math.abs(table.getBoundingClientRect().width - tableWidth) < 2,
    'Dragging the header edge adjusts the column while keeping the table width')
  const persisted = JSON.parse(localStorage.getItem('table-column-widths:' + storageKey))?.[key]
  assert(Math.abs(persisted - adjustedWidth) < 2, 'The new column width is saved for this table')
  return adjustedWidth
}
const assertSourceTracksWidth = async table => {
  const scroller = table.parentElement
  // A narrow viewport can reach the columns' combined minimum; keep this case above that floor.
  if (scroller.clientWidth < 900) return false
  const tableFits = () => scroller.scrollWidth <= scroller.clientWidth + 1 &&
    Math.abs(scroller.clientWidth - table.getBoundingClientRect().width) < 2
  const initialWidth = scroller.clientWidth
  const product = columnOf(table, 'product')
  const remark = columnOf(table, 'remark')
  const productWidth = product.getBoundingClientRect().width
  const remarkWidth = remark.getBoundingClientRect().width
  assert(tableFits(), 'The source table fits its wrapper after a resize has been saved')
  try {
    scroller.style.width = (initialWidth - 100) + 'px'
    await waitFor(() => tableFits() && remark.getBoundingClientRect().width < remarkWidth - 60,
      'Narrowing the source wrapper must resize the remark column without horizontal overflow')
    assert(Math.abs(product.getBoundingClientRect().width - productWidth) < 2,
      'The user-adjusted product column keeps its width when the wrapper changes')
  } finally {
    scroller.style.removeProperty('width')
  }
  await waitFor(() => tableFits() && Math.abs(remark.getBoundingClientRect().width - remarkWidth) < 2,
    'Widening the wrapper grows the source remark column to fill the available space again')
  return true
}
const appearsAbove = (above, below) => above && below
  && (above.compareDocumentPosition(below) & Node.DOCUMENT_POSITION_FOLLOWING)
  && above.getBoundingClientRect().bottom <= below.getBoundingClientRect().top
const shownDocuments = () => [...document.querySelectorAll('.records-table .document-link')]
  .map(element => element.textContent.trim()).sort()
const searchNumber = async number => {
  await enter(numberField(), number)
  await click('查询', searchForm())
}
const waitList = () => waitFor(() => router.currentRoute.value.name === inboundRoute &&
  document.querySelector('.stock-record-page.theme-inbound') && !sheet(),
  'Must return to the inventory inbound list')
const waitEditor = message => waitFor(() => sheet() && button('提交审核', sheet())?.disabled === false, message)

const stores = [{ id: 1, name: '测试门店', status: 'active' }, { id: 2, name: '外部门店', status: 'active' }]
const warehouses = [{ id: 11, storeId: 1, name: '一号仓', status: 'active' },
  { id: 12, storeId: 1, name: '停用仓', status: 'inactive' },
  { id: 13, storeId: 1, name: '无权仓', status: 'active' },
  { id: 14, storeId: 1, name: '旧明细仓', status: 'active' },
  { id: 15, storeId: 1, name: '新目标仓', status: 'active' },
  { id: 22, storeId: 2, name: '外部仓', status: 'active' }]
const suppliers = [{ id: 31, storeId: 1, name: '测试供应商', status: 'active' }]
const products = [
  { id: 10, storeId: 1, code: 'FP-10', name: '测试成品胶', specification: 'F-100', unitName: '件' },
  { id: 11, storeId: 1, code: 'FP-11', name: '其他成品', specification: 'F-101', unitName: '件' },
  { id: 12, storeId: 2, code: 'FP-10-X', name: '外部成品', specification: 'F-102', unitName: '件' }
]
const draft = {
  id: 91, documentNo: 'RK20261228000091', documentDate: '2026-12-28', status: 'draft', type: 'finished-product',
  documentSource: 'production', sourceMaterialOutboundId: 311, sourceMaterialOutboundNo: 'CLCK20261228000311',
  storeId: 1, storeName: '测试门店', warehouseId: 11, workshop: '大车间', version: 2, createdBy: '原制单人', needsCompletion: false,
  auditedBy: '已撤回的审核人', remark: '  ', settlementRemark: '原结算备注',
  inspector: '原检验员', qualityNo: 'QC-91', attachments: [{ name: 'report.pdf' }],
  items: [{ productId: 10, name: products[0].name, unit: '件', receivedQty: 4, batchNo: 'B-91', unitPrice: 2, remark: '原明细备注' }]
}
const completionDraft = {
  id: 95, documentNo: 'RK20261228000095', documentDate: '2026-12-28', status: 'draft', type: 'finished-product',
  documentSource: 'production', sourceMaterialOutboundId: 315, sourceMaterialOutboundNo: 'CLCK20261228000315',
  needsCompletion: true, sourceDeletionPending: true, storeId: 1, warehouseId: null, workshop: '小车间', version: 1, items: [],
  remark: '白管'.repeat(100) + '｜成品数量：25.5 kg'
}
const withdrawn = { ...completionDraft, id: 97, documentNo: 'RK20261228000097', sourceMaterialOutboundId: 317,
  sourceMaterialOutboundNo: 'CLCK20261228000317', status: 'cancelled', needsCompletion: false, sourceDeletionPending: false, sourceVoided: true }
const reopened = {
  ...completionDraft, id: 98, documentNo: 'RK20261228000098', sourceMaterialOutboundId: 318,
  sourceMaterialOutboundNo: 'CLCK20261228000318', warehouseId: 11, version: 6, sourceDeletionPending: false,
  remark: '保留原单据备注', inspector: '历史检验员', qualityNo: 'QC-98',
  attachments: [{ name: 'legacy.pdf', url: '/mock/legacy.pdf', type: 'application/pdf' }, '旧附件名称'],
  items: [11, 14, 14, 12].map((warehouseId, index) => ({
    ...draft.items[0], warehouseId, batchNo: 'B-98-' + index, binCode: '位-' + index,
    expectedQty: 5, remark: '保留明细-' + index
  }))
}
const legacyDraft = { ...draft, id: 92, documentNo: 'RK20261228000092', sourceMaterialOutboundId: null,
  sourceMaterialOutboundNo: '', remark: '另一张单', qualityNo: '', inspector: '', attachments: [] }
const posted = { ...draft, id: 93, documentNo: 'RK20261228000093', status: 'posted',
  sourceMaterialOutboundId: 313, sourceMaterialOutboundNo: 'CLCK20261228000313', totalAmount: 19.8,
  auditedBy: '库存审核员', procurementAuditedBy: '采购审核员', remark: '  生产检验通过\\n请分区堆放  ' }
const purchased = { ...draft, id: 94, documentNo: 'RK20261228000094', documentSource: 'purchase-order',
  purchaseOrderId: 51, supplierId: 31, sourceMaterialOutboundId: null, sourceMaterialOutboundNo: '',
  items: [...draft.items, { ...draft.items[0], receivedQty: 3 },
    { productId: 11, name: products[1].name, unit: '公斤', receivedQty: 1.25 }] }
const unpriced = { ...purchased, id: 99, documentNo: 'RK20261228000099', status: 'reviewed', documentSource: 'other',
  purchaseOrderId: null, totalAmount: 0, auditedBy: '', procurementAuditedBy: '采购审核员',
  items: [{ ...draft.items[0], unitPrice: null }] }
const freeReceipt = { ...unpriced, id: 100, documentNo: 'RK20261228000100', audited_by: '库存复核员',
  items: [{ ...unpriced.items[0], unitPrice: 0 }] }
const inboundDocs = [draft, legacyDraft, posted, purchased, completionDraft, withdrawn, reopened, unpriced, freeReceipt]
const completionSource = {
  id: 315, storeId: 1, finishedInboundId: 95, documentDate: '2026-12-27', warehouseName: '原料仓',
  remark: '来源出库单据备注\\n请核对原料批次', createdBy: '来源制单员', auditedBy: '来源审核员',
  items: [{ id: 500, productName: '测试原料', productCode: 'RM-050', specification: '25kg/袋',
    variantName: 'A 型', quantity: 25.5, unit: '公斤', remark: '领料备注' },
  { id: 501, productName: '第二项原料', productCode: 'RM-051', quantity: 3, unit: '公斤' }]
}
const outbound = { id: 401, documentNo: 'CK20261228000401', status: 'posted', type: 'sales', warehouseId: 11,
  sourceMaterialOutboundNo: draft.sourceMaterialOutboundNo }
const legacyCreatePaths = [oldInboundPath + '/new/raw-material', oldInboundPath + '/new/finished-product']
const listPermission = 'admin.route.inventory.stock_in'
const createPermission = 'admin.inventory.stock_inbound.create'
const editPermission = 'admin.inventory.stock_inbound.edit'
const materialOutboundPermission = 'admin.route.inventory.material_outbounds'
const originalPermissions = [listPermission, createPermission, 'admin.route.inventory.stock_out', 'admin.route.purchase.inbound',
  editPermission, materialOutboundPermission, 'admin.inventory.stock_inbound.export', 'admin.inventory.stock_outbound.export',
  'admin.route.inventory.stocktakes', 'admin.route.inventory.transfers',
  'admin.inventory.stock_inbound.audit', 'admin.inventory.stock_inbound.cancel', 'admin.inventory.stock_inbound.restart',
  'admin.inventory.stock_inbound.delete', 'admin.inventory.stock_inbound.reverse_audit']
const calls = []
const countRequests = (method, url) => calls.filter(call => call.method === method && call.url === url).length
let editPayload, sharedPayload, legacyPayload, completionPayload, completionDraftPayload, reopenedPayload, reopenedDraftPayload
let reversePreviewCount = 0
let pauseListLoad
request.defaults.adapter = async config => {
  const { method, url } = config
  const input = config.data ? JSON.parse(config.data) : {}
  calls.push({ method, url, params: config.params, input })
  let data
  if (method === 'get' && url === '/stock-inbounds') {
    if (pauseListLoad) await pauseListLoad
    data = inboundDocs
  }
  else if (method === 'get' && url === '/orders') data = [outbound]
  else if (method === 'get' && url === '/stock-inbounds/96') {
    const problem = { message: '无权访问该仓库数据' }
    throw Object.assign(new Error(problem.message), { response: { status: 403, data: problem } })
  }
  else if (method === 'get' && url.startsWith('/stock-inbounds/')) data = inboundDocs.find(doc => String(doc.id) === url.split('/').at(-1))
  else if (method === 'get' && url.startsWith('/material-outbounds/')) {
    assert(config.params?.view === 'admin', 'Source requests must use the scoped admin view')
    if (url === '/material-outbounds/315') data = completionSource
    else {
      const problem = { message: '无权访问此原材料出库单' }
      throw Object.assign(new Error(problem.message), { response: { status: 403, data: problem } })
    }
  }
  else if (url === '/stores') data = stores
  else if (url === '/warehouses') data = warehouses
  else if (url === '/suppliers') data = suppliers
  else if (url === '/products') data = products
  else if (url === '/products/units/measurements') data = []
  else if (url === '/settings/ai') data = { enabled: false }
  else if (url === '/admin/notifications') data = { notifications: [] }
  else if (url === '/admin/notifications/unread-count') data = { unreadCount: 0 }
  else if (method === 'put' && url === '/stock-inbounds/92') {
    legacyPayload = input
    data = { stockIn: { ...legacyDraft, ...legacyPayload, version: 3 } }
  } else if ((method === 'put' || method === 'post' || method === 'delete') && url.startsWith('/stock-inbounds/')) {
    const [, , rawId, action] = url.split('/')
    const index = inboundDocs.findIndex(doc => Number(doc.id) === Number(rawId))
    const current = inboundDocs[index]
    const time = '2026-12-29 08:25:00'
    const patch = {}
    const workflowEvent = (type, reason = '') => ({ id: current.version + 1, action: type, actor: '测试库管', createdAt: time, reason })
    assert(current && input.version === current.version, 'Linked writes must include the latest server version: ' + url)
    if (method === 'put') {
      assert(current.needsCompletion, 'Only a shared draft may be updated')
      if (current.id === 91 && !input.saveDraft && countRequests(method, url) === 2) {
        const problem = { message: '测试：暂时无法提交' }
        throw Object.assign(new Error(problem.message), { response: { status: 503, data: problem } })
      }
      if (current.id === 91) { if (input.saveDraft) sharedPayload = input; else editPayload = input }
      if (current.id === 95) { if (input.saveDraft) completionDraftPayload = input; else completionPayload = input }
      if (current.id === 98) { if (input.saveDraft) reopenedDraftPayload = input; else reopenedPayload = input }
      Object.assign(patch, input, { needsCompletion: input.saveDraft, canWithdrawSubmission: !input.saveDraft,
        draftSavedBy: '测试库管', draftSavedAt: time, submittedAt: input.saveDraft ? null : time })
      if (!input.saveDraft) Object.assign(patch, { workflowHistory: [...(current.workflowHistory || []), workflowEvent('submitted')], returnReason: '' })
    } else if (action === 'return-for-completion' || action === 'withdraw-submission') {
      const isReturn = action === 'return-for-completion'
      assert(!current.needsCompletion && (!isReturn || input.reason), 'Rollback from pending validates state and a return reason')
      Object.assign(patch, { needsCompletion: true, canWithdrawSubmission: false, submittedAt: null, returnReason: input.reason || '',
        workflowHistory: [...(current.workflowHistory || []), workflowEvent(isReturn ? 'returned' : 'submission-withdrawn', input.reason)] })
    } else if (action === 'audit' && method === 'post') {
      assert(!current.needsCompletion && !current.sourceDeletionPending, 'Approval must not be attempted before completion or during deletion')
      Object.assign(patch, { status: 'reviewed', canWithdrawSubmission: false, zeroProduction: Boolean(current.zeroReason),
        workflowHistory: [...(current.workflowHistory || []), workflowEvent('reviewed')] })
    } else if (action === 'audit' && method === 'delete') {
      if (current.id === 93 && (!input.forceNegativeStock || reversePreviewCount === 1)) {
        if (input.forceNegativeStock) assert(input.confirmation === 'preview-1' && input.reason, 'A forced attempt includes its preview and reason')
        reversePreviewCount += 1
        const problem = { code: 'NEGATIVE_STOCK_CONFIRMATION_REQUIRED', message: '冲销将形成负库存', confirmation: 'preview-' + reversePreviewCount,
          shortages: [{ productId: 10, productName: products[0].name, warehouseId: 11, warehouseName: '一号仓',
            batchNo: 'B-91', binCode: 'F-区', variantId: 1, availableQuantity: 3, resultingQuantity: -reversePreviewCount }] }
        throw Object.assign(new Error(problem.message), { response: { status: 409, data: problem } })
      }
      if (current.id === 93) assert(input.forceNegativeStock && input.confirmation === 'preview-2' && input.reason === '修正历史数量',
        'Forced reversal must confirm the refreshed balance and keep its typed reason')
      else assert(!input.forceNegativeStock, 'Zero receipt reverse must not require forced stock changes')
      Object.assign(patch, { status: 'draft', needsCompletion: true, zeroProduction: false,
        workflowHistory: [...(current.workflowHistory || []), workflowEvent('reversed', input.reason || current.zeroReason)] })
    } else {
      throw new Error('Unsupported workflow mock: ' + url)
    }
    inboundDocs[index] = { ...current, ...patch, version: current.version + 1 }
    const returned = { ...inboundDocs[index] }
    if (method === 'put') delete returned.sourceMaterialOutbound
    data = { stockIn: returned }
  } else {
    result.errors.push('Unexpected request to mock: ' + method + ' ' + url)
    throw new Error(result.errors.at(-1))
  }
  return { config, data: structuredClone(data), status: 200, statusText: 'OK', headers: {} }
}

const pinia = createPinia()
const app = createApp({ render: () => h(RouterView) }).use(pinia)
app.directive('table-layout', tableLayout)
app.directive('resizable-columns', tableLayout)
app.config.errorHandler = error => result.errors.push(String(error.stack || error))
const user = useUserStore(pinia)
const setPermissions = (permissions, scopes = {}) => user.setUser({ id: 2, username: 'fixture', displayName: '测试库管',
  canAccessAdmin: true, allStores: true, allWarehouses: true, permissions, ...scopes })
setPermissions(originalPermissions)

try {
  await router.push(legacyCreatePaths[0])
  app.use(router).mount('#app')
  await waitList()
  assert(router.currentRoute.value.path === inboundPath && !document.querySelector('.inbound-entry-page'),
    'The old raw-material URL must redirect to the stock-in list without an entry form')
  assert(inboundMenu()?.getAttribute('aria-current') === 'page' &&
    document.querySelector('.header-page-title')?.textContent.trim().endsWith('产成品入库') &&
    recordsTable().getAttribute('aria-label')?.includes('产成品入库'),
    'Menu, header and accessible table label must show the renamed inbound page')
  const inventoryMenu = inboundMenu().closest('.nav-submenu')
  same([...inventoryMenu.querySelectorAll('.nav-sublabel')].map(item => item.textContent.trim()),
    ['原材料出库', '产成品入库', '库存盘点', '仓库调拨', '出库记录'], 'Finished inbound immediately follows raw material outbound in the sidebar')
  assert(!button('新增原材料入库单') && !button('新增成品入库单'), 'Neither manual create action may appear even with create permission')
  const purchaseEntry = router.resolve('/admin/purchase/inbound/create')
  assert(purchaseEntry.name === 'admin-purchase-inbound-create' && !purchaseEntry.matched.at(-1)?.redirect,
    'Purchase execution must keep its own create route')
  if (window.innerWidth >= 760) {
    await click('教程手册')
    const manual = document.querySelector('#admin-tutorial-manual[open]')
    assert(manual, 'The tutorial manual must open')
    assert(!manual.textContent.includes('新建入库单（库存记录）'), 'The manual must not offer obsolete stock-in creation guidance')
    await click('关闭教程手册', manual)
  }

  await waitFor(() => button(draft.documentNo), 'The inbound list must load before searching')
  const defaultHeaders = ['入库单号', '状态', '类型／来源', '日期', '门店', '仓库', '入库明细', '实收数量', '价税合计', '审核人', '备注', '操作']
  same(columnOrder(), ['document-no', 'status', 'type-source', 'date', 'store', 'warehouse', 'details', 'received-quantity',
    'total-amount', 'auditor', 'remark', 'actions'], 'Inbound must assign stable keys to the default columns')
  same(tableHeaders().map(header => header.textContent.trim()), defaultHeaders, 'Inbound must have the workflow-oriented default columns')
  assert(recordCell(draft, 'type-source').textContent.includes(draft.sourceMaterialOutboundNo) &&
    recordCell(purchased, 'type-source').textContent.includes('测试供应商') &&
    !recordCell(completionDraft, 'type-source').textContent.includes('未关联供应商'),
  'Production must show its outbound number; purchases must show their actual supplier')
  same([...recordCell(purchased, 'received-quantity').querySelectorAll('span')].map(cell => cell.textContent.trim()),
    ['7 件', '1.25 公斤'], 'Actual receipts must group like units without summing unlike units')
  assert(recordCell(purchased, 'details').textContent.includes('共 2 种物料') &&
    recordCell(completionDraft, 'details').textContent.trim() === '待录入成品' &&
    recordCell(completionDraft, 'received-quantity').textContent.trim() === '—' &&
    recordCell(withdrawn, 'status').textContent.includes('已撤回'),
  'Incomplete or withdrawn receipts must not pretend to have received stock; purchasing details keep the distinct variety count')
  const cellText = (record, column) => recordCell(record, column).textContent.trim()
  same([cellText(draft, 'store'), cellText(posted, 'total-amount'), cellText(completionDraft, 'total-amount'),
    cellText(withdrawn, 'total-amount'), cellText(posted, 'auditor'), cellText(draft, 'auditor')],
  ['测试门店', '¥19.80', '—', '—', '库存审核员', '—'],
  'Inbound columns show the store and actual amount and auditor without implying a blank draft was received or audited')
  same([cellText(unpriced, 'total-amount'), cellText(unpriced, 'auditor'), cellText(freeReceipt, 'total-amount'),
    cellText(freeReceipt, 'auditor')], ['—', '—', '¥0.00', '库存复核员'],
  'Unpriced receipts and procurement-only approval are not shown as a free receipt or an inventory audit')
  const foldLines = value => value.trim().replace(/\\s+/g, ' ')
  same([foldLines(cellText(posted, 'remark')), cellText(draft, 'remark')], [foldLines(posted.remark), '—'],
    'The list must show the document remark, never an item or settlement remark in its place')
  const longRemark = recordCell(completionDraft, 'remark')
  assert(longRemark.textContent.includes('白管') && [longRemark, longRemark.firstElementChild].filter(Boolean).some(element => {
    const style = getComputedStyle(element)
    return style.whiteSpace === 'nowrap' && style.textOverflow === 'ellipsis' && element.scrollWidth > element.clientWidth
  }), 'A long remark must be truncated on one line without widening the table')

  const [inboundHeader, ...inboundRows] = await readExport('入库记录')
  same(inboundHeader, [...exportHeaders('供应商'), '备注'], 'Inbound Excel must append remarks to the existing export columns')
  const exportedRemarks = new Map(inboundRows.map(row => [row[0], row.at(-1)]))
  same([exportedRemarks.get(posted.documentNo), exportedRemarks.get(draft.documentNo), exportedRemarks.get(completionDraft.documentNo)],
    [posted.remark.trim(), '', completionDraft.remark], 'Excel must export untruncated document remarks and no remark from a different field')

  await click('查看详情', recordRow(draft))
  const draftDetail = await waitFor(() => document.querySelector('.detail-drawer'), 'Record details must still open from row operations')
  assert(draftDetail.textContent.includes('原制单人') && draftDetail.textContent.includes('¥8.00') &&
    !draftDetail.textContent.includes('未关联供应商'), 'Production details retain creator and amounts without a fake supplier')
  await click('关闭', draftDetail)
  await waitFor(() => !document.querySelector('.detail-drawer'), 'Close the draft detail before opening column settings')
  await click('查看详情', recordRow(posted))
  const postedDetail = await waitFor(() => document.querySelector('.detail-drawer'), 'Posted receipt details must open')
  assert(postedDetail.textContent.includes(posted.remark.trim()), 'The details drawer must preserve the remark and its line break')
  await click('关闭', postedDetail)
  await waitFor(() => !document.querySelector('.detail-drawer'), 'Close the posted detail before opening column settings')

  const settingsTrigger = button('调整表格列')
  settingsTrigger.focus()
  await click('调整表格列')
  const layout = await waitFor(columnSettings, 'The visible settings action must open the shared dialog')
  const fixedActionColumn = layout.querySelector('[data-column-order-key="actions"]')
  assert(fixedActionColumn.querySelector('.column-order-lock') && fixedActionColumn.querySelector('[role="switch"]').disabled,
    'The operation column cannot be moved or hidden')
  const remarkColumn = layout.querySelector('[data-column-order-key="remark"]')
  assert(remarkColumn?.querySelector('.column-order-grip') && !remarkColumn.querySelector('[role="switch"]').disabled,
    'The default remark column can still be reordered or hidden in column settings')
  const pointerType = window.innerWidth < 760 ? 'touch' : 'mouse'
  const typeGrip = layout.querySelector('[data-column-order-key="type-source"] .column-order-grip')
  const statusBounds = layout.querySelector('[data-column-order-key="status"]').getBoundingClientRect()
  typeGrip.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, cancelable: true, button: 0, pointerId: 5, isPrimary: true, pointerType }))
  document.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, cancelable: true, pointerId: 5, pointerType,
    clientX: statusBounds.left + 80, clientY: statusBounds.top + 5 }))
  document.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 5, pointerType }))
  await click('显示仓库列', layout)
  const detailGrip = layout.querySelector('[data-column-order-key="details"] .column-order-grip')
  detailGrip.focus()
  detailGrip.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowUp', bubbles: true, cancelable: true }))
  await click('应用设置', layout)
  await waitFor(() => !columnSettings(), 'Applying column layout must close the shared dialog')
  const customOrder = ['document-no', 'type-source', 'status', 'date', 'store', 'details', 'received-quantity',
    'total-amount', 'auditor', 'remark', 'actions']
  // The keyboard move is relative to the full list, including the now-hidden warehouse.
  same(columnOrder(), customOrder, 'Pointer and keyboard order changes must keep operations at the far right')
  same(JSON.parse(localStorage.getItem('table-column-order:inventory-stock-inbound-list')),
    ['document-no', 'type-source', 'status', 'date', 'store', 'details', 'warehouse', 'received-quantity', 'total-amount', 'auditor', 'remark', 'actions'],
    'Both order changes must persist by key even for hidden columns')
  same([...recordRow(draft).cells].map(cell => cell.dataset.columnKey), customOrder, 'Body and header columns must stay aligned after applying layout')
  assert(document.activeElement === settingsTrigger, 'The shared dialog must restore focus to the settings trigger')

  const scrollContainer = recordsTable().parentElement
  const actions = headerCell('actions')
  const actionWidth = actions.getBoundingClientRect().width
  const pinnedActions = window.innerWidth > 520
  assert(Math.abs(actionWidth - 144) < 2 && !actions.querySelector('.table-column-resize-handle') &&
    (!pinnedActions || getComputedStyle(actions).position === 'sticky'), 'Actions must retain a fixed width and be pinned on larger screens')
  if (scrollContainer.scrollWidth > scrollContainer.clientWidth) {
    const left = actions.getBoundingClientRect().left
    scrollContainer.scrollLeft = scrollContainer.scrollWidth
    const actionShift = Math.abs(left - actions.getBoundingClientRect().left)
    assert(pinnedActions ? actionShift < 2 : actionShift > 2,
      'Actions must stay in view on larger screens and scroll with the table on phones')
    scrollContainer.scrollLeft = 0
  }
  const statusHeader = headerCell('status')
  const statusWidth = statusHeader.getBoundingClientRect().width
  const widthHandle = statusHeader.querySelector('[role="separator"]')
  widthHandle.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, cancelable: true, button: 0, pointerId: 7, pointerType }))
  document.dispatchEvent(new PointerEvent('pointermove', { bubbles: true, cancelable: true, pointerId: 7, pointerType, clientX: 20 }))
  document.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 7, pointerType }))
  assert(statusHeader.getBoundingClientRect().width >= statusWidth + 15, 'Dragging a column edge must adjust its width')
  widthHandle.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true, cancelable: true }))
  const savedStatusWidth = statusHeader.getBoundingClientRect().width
  assert(Math.abs(savedStatusWidth - statusWidth - 10) < 2 && Math.abs(actions.getBoundingClientRect().width - actionWidth) < 2,
    'Keyboard resizing must leave the action column unchanged')

  let releaseList
  pauseListLoad = new Promise(resolve => { releaseList = resolve })
  try {
    await click('刷新列表')
    const skeletons = [...recordsTable().querySelectorAll('.skeleton-row')]
    assert(skeletons.length && skeletons.every(row => row.cells.length === columnOrder().length),
      'Loading skeletons must align with the customized columns')
  } finally {
    pauseListLoad = undefined
    releaseList()
  }
  await waitFor(() => button(draft.documentNo), 'The refreshed list must restore record rows after skeletons')

  same([numberField().closest('label').querySelector('span').textContent, numberField().placeholder],
    ['单据编号', '请输入入库单号或原材料出库单号'], 'One existing field must explain both supported inbound numbers')
  await searchNumber(' k20261228000092 ')
  same(shownDocuments(), [legacyDraft.documentNo], 'A case-insensitive partial inbound number finds a receipt without a linked origin')
  await searchNumber(' ck20261228000311 ')
  same(shownDocuments(), [draft.documentNo], 'A case-insensitive partial source number finds the linked receipt')
  await selectIncompleteStatus()
  same(shownDocuments(), [], 'The source number and status filter must both match')
  await click('重置', searchForm())
  await searchNumber('clck-no-such-document')
  const emptyCell = document.querySelector('.empty-cell')
  assert(!shownDocuments().length && emptyCell?.colSpan === customOrder.length && emptyCell.textContent.includes('产成品入库'),
    'A number that matches neither field must not return any inbound records')

  await router.push({ name: 'admin-stock-out' })
  await waitFor(() => button(outbound.documentNo), 'The outbound list must load before searching')
  same(tableHeaders().map(column => column.textContent.trim()), [...exportHeaders('客户名称'), '操作'],
    'Inbound columns must not change the outbound table')
  assert(!button('调整表格列'), 'Inbound layout settings must not appear on the outbound table')
  same((await readExport('出库记录'))[0], exportHeaders('客户名称'), 'Outbound Excel must keep its existing columns without remarks')
  same(numberField().placeholder, '请输入出库编号', 'Outbound keeps its existing number prompt')
  await searchNumber('clck20261228000311')
  same(shownDocuments(), [], 'Outbound search must not match the inbound-only source number field')
  await searchNumber('ck202612280004')
  same(shownDocuments(), [outbound.documentNo], 'Outbound still matches a partial own document number')
  await router.push(legacyCreatePaths[1])
  await waitList()
  assert(router.currentRoute.value.path === inboundPath && !document.querySelector('.inbound-entry-page'),
    'The old finished-product URL must also redirect to the stock-in list without an entry form')
  result.checks.push('manual entry retired with legacy redirects and no obsolete desktop tutorial; purchase entry remains',
    'one inbound number filter matches own or source number, combines with status and rejects nonmatches; outbound is unchanged')

  await waitFor(() => button(draft.documentNo), 'The refreshed list must show the generated production draft')
  same(columnOrder(), customOrder, 'Order and hidden columns must persist when returning to the inbound page')
  assert(Math.abs(headerCell('status').getBoundingClientRect().width - savedStatusWidth) < 2, 'Width must persist when returning to the inbound page')

  await router.push({ name: 'admin-stock-out' })
  await waitFor(() => button(outbound.documentNo), 'Leave the inbound table before loading old preferences')
  const legacyOrder = ['status', 'document-no', 'type-source', 'date', 'warehouse', 'details', 'received-quantity', 'actions']
  const legacyWidth = 110
  localStorage.setItem('table-column-order:inventory-stock-inbound-list', JSON.stringify(legacyOrder))
  localStorage.setItem('table-column-hidden:inventory-stock-inbound-list', JSON.stringify(['warehouse']))
  localStorage.setItem('table-column-widths:inventory-stock-inbound-list', JSON.stringify({ status: legacyWidth }))
  await router.push({ name: inboundRoute })
  await waitFor(() => button(draft.documentNo), 'The inbound list must reload with the stored previous-version layout')
  same(columnOrder(), [...legacyOrder.filter(key => key !== 'warehouse' && key !== 'actions'),
    'store', 'total-amount', 'auditor', 'remark', 'actions'],
  'A saved eight-column layout keeps its order and hidden columns, and new fields appear before the fixed actions')
  assert(Math.abs(headerCell('status').getBoundingClientRect().width - legacyWidth) < 2,
    'The previous eight-column layout must retain its saved status width')
  const header = recordsTable().tHead
  header.focus()
  header.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }))
  const keyboardSettings = await waitFor(columnSettings, 'Keyboard users can open settings from the table headings')
  await click('恢复默认', keyboardSettings)
  await click('应用设置', keyboardSettings)
  same(tableHeaders().map(column => column.textContent.trim()), defaultHeaders, 'Default order can be restored with all columns visible')
  result.checks.push('inbound type/source and unit aggregation; store, actual amount, auditor, document remark preview and full detail; inbound and outbound Excel headers',
    'shared layout settings, reorder, hide, keyboard and edge resizing, sticky actions, loading, empty rows and legacy preferences')

  await click(draft.documentNo)
  await waitFor(() => drawer() && button('退回补齐', drawer())?.disabled === false, 'Pending linked receipt must offer return for completion')
  assert(!button('修改草稿', drawer()) && !button('补齐成品入库', drawer()), 'Pending linked receipt cannot be edited')
  await click('退回补齐', drawer())
  await waitFor(actionPanel, 'Reviewer must confirm the return')
  await click('确认退回', actionPanel())
  assert(!countRequests('post', '/stock-inbounds/91/return-for-completion'), 'A return must have a reason')
  await enter(actionPanel().querySelector('textarea'), '请复核成品数量')
  await click('确认退回', actionPanel())
  const editDrawer = await waitFor(() => drawer() && button('补齐成品入库', drawer())?.disabled === false && drawer(), 'Returned receipt must offer completion')
  assert(!actionPanel() && editDrawer.textContent.includes('请复核成品数量') && editDrawer.textContent.includes('退回补齐'),
    'Return reason persists with the same receipt in the history and overview')
  assert(document.activeElement === editDrawer.querySelector('h2'), 'Completing a workflow dialog focuses the surviving drawer heading')
  await click('补齐成品入库', editDrawer)
  await waitEditor('Returned production draft must open in the inline editor')
  assert(!sheet().matches('dialog, [role="dialog"]') && sheet().closest('main'), 'The editor must render inline, not as a modal')
  assert(router.currentRoute.value.name === inboundEditRoute && router.currentRoute.value.path === inboundPath + '/91/edit' &&
    router.currentRoute.value.params.id === '91' && inboundMenu()?.getAttribute('aria-current') === 'page',
    'Edit opens the existing receipt on the canonical route and keeps the inbound menu active')
  const sourceField = field('原材料出库来源')
  assert(sourceField?.readOnly && sourceField.value === draft.sourceMaterialOutboundNo, 'Generated draft must show its read-only origin number')
  await waitFor(() => countRequests('get', '/material-outbounds/311'), 'Attempt to read source through the scoped route')
  assert(sourcePanel()?.textContent.includes(draft.sourceMaterialOutboundNo) && !sourceDetails() && !sourceFooter() && !sourcePanel().querySelector('a'),
    'An out-of-scope source must not expose details or a link')
  assert(sheet().querySelector('.quality-toggle').getAttribute('aria-expanded') === 'true' && sheet().textContent.includes('report.pdf'), 'Existing quality details and attachments must be visible')
  assert(!field('生产车间') && productTrigger(0).textContent.trim() === draft.items[0].name && sheet().textContent.includes('请复核成品数量'),
    'Returned draft editing hides the workshop control and retains product and return reason')
  same(lines().length, 6, 'Existing lines count toward the six-row minimum')
  assertBlankProductTrigger(1)
  const table = sheet().querySelector('.detail-table')
  if (window.innerWidth < 760) assert(table.parentElement.scrollWidth > table.parentElement.clientWidth,
    'The narrow viewport must scroll the details horizontally')
  await click('在第 1 行下方插入', sheet())
  same(lines().length, 7, 'Insert must add a line below')
  await click('删除第 2 行', sheet())
  same(lines().length, 6, 'Delete must restore the six-row minimum')
  await enter(cellInput(1, '备注'), '此行缺商品')
  await click('提交审核', sheet())
  assert(!countRequests('put', '/stock-inbounds/91') && lines()[1].querySelector('[role="alert"]')?.textContent.includes('选择'),
    'A partially entered placeholder must be reported and not submitted')
  await enter(cellInput(1, '备注'), '')
  await enter(cellInput(0, '实收数量'), '1e-12')
  assert(receiptTotal().toLowerCase() === '1e-12' && !field('零产出原因'), 'An extremely small positive receipt stays nonzero')
  await enter(cellInput(0, '实收数量'), '0.00001')
  same(receiptTotal(), '0.00001', 'Linked sheet total retains positive fractions below both legacy display precisions')
  await enter(cellInput(0, '备注'), '修改明细')
  await enter(field('单据备注'), '修改原单')
  await click('暂存草稿', sheet())
  await waitFor(() => sheet()?.textContent.includes('共享草稿已暂存') && button('提交审核', sheet())?.disabled === false, 'Save shared draft without leaving')
  same([sharedPayload.saveDraft, sharedPayload.version, sharedPayload.remark], [true, 3, '修改原单'], 'Save the current version to the shared draft')
  assert(sheet().textContent.includes('最近暂存：测试库管 · 2026-12-29 08:25'), 'The latest saver and time are visible')
  await router.push(oldInboundPath + '/' + legacyDraft.id + '/edit?bookmark=1#old-edit')
  await waitEditor('An already saved manual production draft must still open for editing')
  same([router.currentRoute.value.name, router.currentRoute.value.path, router.currentRoute.value.query.bookmark, router.currentRoute.value.hash],
    [inboundEditRoute, inboundPath + '/' + legacyDraft.id + '/edit', '1', '#old-edit'],
    'An old edit bookmark must preserve its receipt ID, query, and hash')
  const legacyNumber = field('入库单号')
  assert(legacyNumber?.readOnly && legacyNumber.value === legacyDraft.documentNo && !field('原材料出库来源') && !sourcePanel(),
    'The existing manual draft keeps its own read-only number and has no source field')
  same([field('单据备注').value, field('单据备注').maxLength, button('质检与附件', sheet()).getAttribute('aria-expanded')],
    [legacyDraft.remark, 200, 'false'], 'A session edit draft must not leak to another ID; regular remarks and quality defaults are unchanged')
  await enter(field('单据备注'), '不保留这次改动')
  let navigated = false
  const leave = router.push({ name: inboundRoute }).then(() => { navigated = true })
  const confirmation = await waitFor(() => document.querySelector('[role="alertdialog"]'), 'Leaving a dirty editor must ask before discarding')
  assert(!navigated, 'The route must not leave before confirmation')
  await click('继续编辑', confirmation)
  await leave
  assert(sheet() && router.currentRoute.value.name === inboundEditRoute, 'Continuing to edit must cancel navigation')
  const discard = router.push({ name: inboundRoute })
  await click('放弃修改', await waitFor(() => document.querySelector('[role="alertdialog"]'), 'Dirty navigation must reopen confirmation'))
  await discard
  await waitList()
  await router.push({ name: 'admin-stock-in-edit', params: { id: legacyDraft.id } })
  await waitEditor('A manual production draft must reopen without the discarded changes')
  assert(router.currentRoute.value.name === inboundEditRoute && router.currentRoute.value.params.id === String(legacyDraft.id),
    'The old named edit location must redirect to the same canonical receipt')
  same(field('单据备注').value, legacyDraft.remark, 'Discarding must not change the stored remark')
  await enter(field('单据备注'), '修改历史单')
  await click('提交审核', sheet())
  await waitList()
  same([legacyPayload.id, legacyPayload.documentNo, legacyPayload.remark, legacyPayload.status],
    [legacyDraft.id, legacyDraft.documentNo, '修改历史单', 'draft'], 'An existing manual production receipt must still update by PUT')
  assert(!legacyPayload.sourceMaterialOutboundId && !legacyPayload.sourceMaterialOutboundNo,
    'Updating an existing manual receipt must not invent a source number')

  await router.push({ name: inboundEditRoute, params: { id: 91 } })
  await waitEditor('The edited document must finish loading before saving')
  same([field('单据备注').value, cellInput(0, '备注').value], ['修改原单', '修改明细'],
    'Authoritative server draft restores document and line remarks')
  await click('提交审核', sheet())
  await waitFor(() => sheet()?.textContent.includes('测试：暂时无法提交'), 'Server failure should leave the sheet open with an explanation')
  same([cellInput(0, '实收数量').value, cellInput(0, '备注').value], ['0.00001', '修改明细'], 'Server failure must retain entered values for retry')
  await click('提交审核', sheet())
  await waitList()
  same([editPayload.id, editPayload.documentNo, editPayload.sourceMaterialOutboundId, editPayload.sourceMaterialOutboundNo, editPayload.status],
    [91, draft.documentNo, 311, draft.sourceMaterialOutboundNo, 'draft'], 'Editing must update the same pending record and preserve its inbound source and number')
  same([editPayload.workshop, editPayload.version], [draft.workshop, 4], 'Save updates the live version without changing the hidden historical workshop')
  same(editPayload.items.map(line => [Number(line.productId), line.receivedQty, line.batchNo, line.remark]),
    [[10, 0.00001, 'B-91', '修改明细']], 'Untouched placeholders must never reach the inbound payload')
  assert(!calls.some(call => call.url.endsWith('/audit')), 'Editing must not audit any document')
  await waitFor(() => recordRow(draft), 'The tiny positive receipt is still listed after submit')
  same(recordCell(draft, 'received-quantity').textContent.trim(), '0.00001 件', 'Linked list groups precise received quantities by unit')
  await click(draft.documentNo)
  const precisionDrawer = await waitFor(() => drawer()?.textContent.includes(draft.documentNo) && drawer(), 'Tiny receipt opens the detail drawer')
  same(precisionDrawer.querySelectorAll('.summary-strip strong')[1].textContent.trim(), '0.00001 件', 'Linked drawer total keeps the same precision')
  same(precisionDrawer.querySelector('.detail-table tbody .numeric').textContent.trim(), '0.00001', 'Linked item detail must not round a positive actual to zero')
  await click('关闭', precisionDrawer)
  await waitFor(() => !drawer(), 'Close the precise receipt detail before changing routes')
  result.checks.push('reviewer return with reason; shared server draft/version, inline linked and legacy editors, narrow table scroll, validation, dirty navigation, PUT retry and tiny positive actuals')
  for (const id of [93, 94]) {
    await router.push({ name: inboundEditRoute, params: { id } })
    await waitFor(() => calls.some(call => call.url === '/stock-inbounds/' + id) &&
      document.querySelector('.inbound-entry-page [role="alert"]'), 'A direct edit route must check the stored document and report ineligibility')
    await nextTick()
    assert(!sheet(), 'Posted or non-production documents must not open an editor')
    await router.push({ name: inboundRoute })
  }

  const completionScopes = { allStores: false, storeIds: [1], allWarehouses: false, warehouseIds: [11, 12] }
  setPermissions(originalPermissions, completionScopes)
  const completionRow = (await waitFor(() => button(completionDraft.documentNo), 'Generated blank receipt must appear in inventory')).closest('tr')
  assert(completionRow.textContent.includes('待补齐') && !completionRow.textContent.includes('待审核'),
    'Generated blank receipt must have its own UI status')
  await selectIncompleteStatus()
  assert(button(completionDraft.documentNo) && !button(draft.documentNo), 'The completion tab must only show incomplete receipts')
  setPermissions(originalPermissions.filter(permission => permission !== editPermission), completionScopes)
  await nextTick()
  assert(!button('补齐', recordRow(completionDraft)) && button('查看详情', recordRow(completionDraft)),
    'A read-only user must still see incomplete records but cannot directly complete them')
  setPermissions(originalPermissions, completionScopes)
  await nextTick()
  await click('补齐', recordRow(completionDraft))
  await waitEditor('The list completion action must open the existing form')
  assert(router.currentRoute.value.params.id === '95' && !document.querySelector('.detail-drawer'),
    'Direct completion must open the same receipt without opening the drawer')
  const materials = await waitFor(sourceDetails, 'Authorized users must see the collapsible material source details')
  assert(pageHeading()?.textContent.trim() === '补齐成品入库单' && appearsAbove(sourcePanel(), pageHeading()) &&
    appearsAbove(pageHeading(), sheet()) && document.querySelectorAll('.inbound-material-source').length === 1,
    'Completion puts one source document before the page title and editable receipt, in reading and visual order')
  const sourceSummary = materials.querySelector('summary')
  assert(materials.open && sourceSummary.textContent.trim() === '原材料出库明细' &&
    sourcePanel().textContent.includes(completionDraft.sourceMaterialOutboundNo) &&
    sourcePanel().querySelector('a')?.getAttribute('href').includes('documentId=315'),
    'Open the source details by default and keep the source number and specific original document link visible')
  assert(['测试原料', 'RM-050', '25kg/袋', 'A 型', '25.5 公斤', '领料备注']
    .every(value => materials.textContent.includes(value)), 'The expanded source displays raw materials without treating them as inbound product lines')
  const expectedSourceFooter = [['单据备注', completionSource.remark], ['制单人', completionSource.createdBy], ['审核人', completionSource.auditedBy]]
  same(columnOf(sourceTable(), 'remark').textContent.trim(), '行内备注', 'The source table labels its line remarks separately')
  same(sourceTable().querySelector('tbody [data-column-key="remark"]').textContent.trim(), '领料备注', 'Each source line displays its own remark')
  assert(appearsAbove(materials, sourceFooter()) && appearsAbove(sourceFooter(), pageHeading()),
    'The source document footer is below the raw line table and above the finished receipt')
  same(sourceFooterFields(), expectedSourceFooter, 'The source footer shows its full document remark, creator and reviewer')
  same(field('单据备注').value, completionDraft.remark, 'The editable receipt keeps its own document remark')
  const sourceLayoutKey = 'inventory-finished-inbound-source-lines'
  const detailLayoutKey = 'inventory-finished-inbound-entry-lines'
  const sourceIndex = sourceTable().tHead.rows[0].cells[0]
  same(sourceIndex.textContent.trim(), '序号', 'The first source column is the line number')
  const sourceOrder = ['index', 'remark', 'product', 'code', 'specification', 'attribute', 'quantity']
  const detailOrder = ['selection', 'index', 'actions', 'received-quantity', 'product', 'model', 'unit', 'expected-quantity',
    'bin', 'batch', 'unit-price', 'tax', 'total-amount', 'remark']
  assertTableLayout(sourceTable(), ['index', 'product', 'code', 'specification', 'attribute', 'quantity', 'remark'])
  const originalProductOrder = ['selection', 'index', 'actions', 'product', 'model', 'unit', 'expected-quantity', 'received-quantity',
    'bin', 'batch', 'unit-price', 'tax', 'total-amount', 'remark']
  assertTableLayout(detailTable(), originalProductOrder)
  assertDetailFooter(detailTable(), originalProductOrder)
  const sourceLayoutDialog = await openTableLayout(sourceTable(), 'product')
  assert(layoutRow(sourceLayoutDialog, 'index')?.querySelector('.column-order-lock') && !sourceIndex.querySelector('[role="separator"]'),
    'The source line number cannot be moved or resized')
  await reorderTableColumn(sourceLayoutDialog, 'remark', 'product', sourceOrder, sourceLayoutKey)
  assertTableLayout(sourceTable(), sourceOrder)
  same([...sourceTable().tBodies[0].rows].map(row => row.cells[0].textContent.trim()), ['1', '2'],
    'Source line numbers retain their order when sorting column positions')
  const firstSourceRow = sourceTable().tBodies[0].rows[0]
  same([firstSourceRow.cells[1], firstSourceRow.lastElementChild].map(cell => cell.textContent.trim()),
    ['领料备注', '25.5 公斤'], 'Source quantity and remark stay attached to their headings')
  const remarkHeader = columnOf(sourceTable(), 'remark')
  const quantityHeader = columnOf(sourceTable(), 'quantity')
  const sourceRemarkWidth = remarkHeader.getBoundingClientRect().width
  const sourceQuantityWidth = quantityHeader.getBoundingClientRect().width
  const sourceProductWidth = resizeTableColumn(sourceTable(), 'product', -20, sourceLayoutKey)
  assert(remarkHeader.getBoundingClientRect().width > sourceRemarkWidth + 15
    && Math.abs(quantityHeader.getBoundingClientRect().width - sourceQuantityWidth) < 2,
    'The remark remains the flexible column even after moving it away from the end')
  if (await assertSourceTracksWidth(sourceTable())) result.checks.push('source remarks fill the resized table wrapper without horizontal overflow')
  assertTableLayout(detailTable(), originalProductOrder)
  const detailLayoutDialog = await openTableLayout(detailTable(), 'product')
  assert(detailOrder.slice(0, 3).every(key => layoutRow(detailLayoutDialog, key)?.querySelector('.column-order-lock')
    && !columnOf(detailTable(), key).querySelector('[role="separator"]')), 'Selection, line number and actions stay fixed')
  await reorderTableColumn(detailLayoutDialog, 'received-quantity', 'product', detailOrder, detailLayoutKey)
  assertTableLayout(detailTable(), detailOrder)
  assertDetailFooter(detailTable(), detailOrder)
  assert(lines()[0].cells[3].contains(cellInput(0, '实收数量')) && lines()[0].cells[4].contains(productTrigger(0)),
    'The product picker and received quantity input move with their editable cells')
  const detailProductWidth = resizeTableColumn(detailTable(), 'product', -20, detailLayoutKey)
  same(columnOf(sourceTable(), 'product').getBoundingClientRect().width, sourceProductWidth,
    'Resizing the receipt does not change the independently configured source width')
  await click('在第 1 行下方插入', sheet())
  await click('删除第 2 行', sheet())
  assertTableLayout(detailTable(), detailOrder)
  assertDetailFooter(detailTable(), detailOrder)
  sourceSummary.click()
  assert(!materials.open, 'The initially open source can be collapsed')
  same(sourceFooterFields(), expectedSourceFooter, 'Closing the line table does not hide the source document metadata')
  sourceSummary.click()
  assert(materials.open, 'A collapsed source can be opened again')
  const sourceRequestCount = countRequests('get', '/material-outbounds/315')
  setPermissions(originalPermissions.filter(permission => permission !== materialOutboundPermission), completionScopes)
  await waitFor(() => !sourceDetails(), 'Removing source permission must immediately hide privileged details')
  assert(sourcePanel().textContent.includes(completionDraft.sourceMaterialOutboundNo) && !sourcePanel().querySelector('a') && !sourceFooter() &&
    !sourcePanel().textContent.includes('测试原料') && appearsAbove(sourcePanel(), pageHeading()) &&
    countRequests('get', '/material-outbounds/315') === sourceRequestCount, 'Without source access retain only the receipt’s source number')
  await router.push({ name: inboundRoute })
  await waitList()

  inboundDocs.find(doc => doc.id === completionDraft.id).sourceMaterialOutbound = {
    ...completionSource, items: completionSource.items.map(item => ({ ...item, remark: '' }))
  }
  await router.push({ name: inboundEditRoute, params: { id: String(completionDraft.id) } })
  await waitEditor('Receipt editor with a projected source opens without raw scope')
  assert(sourceDetails()?.open && sourceDetails().textContent.includes('测试原料') && !sourcePanel().querySelector('a') &&
    countRequests('get', '/material-outbounds/315') === sourceRequestCount,
    'Receipt-scoped projection shows its expanded source even when the raw page is not readable')
  assertTableLayout(sourceTable(), sourceOrder)
  same(columnOf(sourceTable(), 'remark').textContent.trim(), '行内备注', 'The source keeps its remark column even when every line remark is empty')
  same(sourceTable().querySelector('tbody [data-column-key="remark"]').textContent.trim(), '—', 'A blank line remark is not replaced with the document remark')
  same(sourceFooterFields(), expectedSourceFooter, 'The receipt-scoped source projection supplies its footer without raw page access')
  assertTableLayout(detailTable(), detailOrder)
  assertDetailFooter(detailTable(), detailOrder)
  assert(Math.abs(columnOf(sourceTable(), 'product').getBoundingClientRect().width - sourceProductWidth) < 2
    && Math.abs(columnOf(detailTable(), 'product').getBoundingClientRect().width - detailProductWidth) < 2,
    'Reopening the same receipt independently restores the source and detail widths')
  result.checks.push('source and receipt table header settings, drag reorder and resize, aligned rows and totals, independent persisted layouts')
  await enter(field('单据日期'), '')
  await click('暂存草稿', sheet())
  await waitFor(() => sheet()?.textContent.includes('共享草稿已暂存') && !button('提交审核', sheet())?.disabled, 'Saving an omitted date keeps the draft')
  same([completionDraftPayload.documentDate, field('单据日期').value], ['', ''], 'A deliberately cleared date stays blank after server save')
  assert(sourceDetails()?.open && !sourcePanel().querySelector('a'), 'The authorized source remains visible if draft response omits the projection')
  same(sourceFooterFields(), expectedSourceFooter, 'The authorized source footer also survives the draft save response')
  result.checks.push('source line and document remarks, source creator and reviewer, receipt projection and access isolation')
  await click('提交审核', sheet())
  assert(!completionPayload && sheet().textContent.includes('请选择单据日期'), 'An intentionally blank date still blocks submission until selected')
  await enter(field('单据日期'), completionDraft.documentDate)
  await click('暂存草稿', sheet())
  await waitFor(() => completionDraftPayload.documentDate === completionDraft.documentDate && !button('提交审核', sheet())?.disabled,
    'Complete the date for the following handoff tests')
  await router.push({ name: inboundRoute })
  await waitList()
  setPermissions(originalPermissions, completionScopes)

  await router.push({ name: 'admin-stock-in', query: { documentId: '95', documentNo: completionDraft.documentNo }, hash: '#stored-notice' })
  await waitFor(() => drawer()?.textContent.includes(completionDraft.documentNo), 'Old completion notification must open the scoped receipt by ID')
  same([router.currentRoute.value.name, router.currentRoute.value.path, router.currentRoute.value.query, router.currentRoute.value.hash],
    [inboundRoute, inboundPath, { documentId: '95', documentNo: completionDraft.documentNo }, '#stored-notice'],
    'A stored notification with the old name must preserve its query and hash on the new route')
  assert(calls.some(call => call.method === 'get' && call.url === '/stock-inbounds/95') &&
    !button('审核', drawer()) && !button('红冲 / 作废', drawer()) && !drawer().querySelector('.summary-strip'),
    'The unopened shell must be fetched, shows no fake quantity or amount, and cannot be audited or independently voided')
  assert(drawer().textContent.includes(completionDraft.remark), 'The details drawer shows the complete remark even before a receipt is filled')
  await click('补齐成品入库', drawer())
  await waitFor(sheet, 'Store-scoped user must be able to edit the unassigned shell')
  await waitFor(() => button('提交审核', sheet())?.disabled === false, 'The incomplete sheet must finish loading')
  assert(sheet().querySelector('.status-pill').textContent === '待补齐' && field('门店')?.readOnly,
    'Incomplete editor must keep source store locked and show its distinct status')
  assert(!field('生产车间') && lines().length === 6, 'Completion hides the workshop control and renders the complete blank grid')
  lines().forEach((_, index) => assertBlankProductTrigger(index))
  same([field('门店').value, field('制单人').value, field('原材料出库来源').value],
    ['测试门店', '系统生成', completionDraft.sourceMaterialOutboundNo], 'Generated source data must be populated read-only')
  same([field('单据备注').value, field('单据备注').maxLength],
    [completionDraft.remark, 500], 'The linked receipt displays the entire prefilled remark and allows editing beyond 200 characters')
  same([...field('目标仓库', 'select').options].map(option => option.value), ['', '11'],
    'Only active same-store warehouses available to the user are offered')
  await click('提交审核', sheet())
  assert(!completionPayload && sheet().textContent.includes('请选择目标仓库'), 'Completing requires both a target warehouse and product details')
  await selectProduct(0, '测试成品胶', 'fp-10', '其他成品', '外部成品')
  assert(productTrigger(0).textContent.trim() === products[0].name && lines()[0].textContent.includes('F-100'),
    'Scoped product selection by code must display the selected name and autofill the model')
  productTrigger(0).click()
  await click('清空已选', await waitFor(() => document.querySelector('.stock-in-picker'), 'A selected product can be reopened'))
  assertBlankProductTrigger(0)
  await selectProduct(0, '测试成品胶', 'fp-10', '其他成品', '外部成品')
  assert(sheet().textContent.includes('原料单正在审批作废'), 'Deletion freeze is visible but does not disable saving or submitting')
  await click('暂存草稿', sheet())
  await waitFor(() => sheet()?.textContent.includes('共享草稿已暂存') && button('提交审核', sheet())?.disabled === false, 'Allow saving an incomplete draft')
  same([completionDraftPayload.warehouseId, completionDraftPayload.items[0].receivedQty, cellInput(0, '实收数量').value], [null, null, ''],
    'Saving and reopening the shared draft must not confuse a blank quantity with 0')
  same(receiptTotal(), '', 'A blank shared draft has no received total yet')
  await enter(field('目标仓库', 'select'), '11')
  await click('提交审核', sheet())
  assert(!completionPayload && sheet().textContent.includes('为零请明确输入 0'), 'Blank receipt is never treated as a zero receipt')
  await enter(cellInput(0, '实收数量'), '5')
  await click('提交审核', sheet())
  assert(!completionPayload && sheet().textContent.includes('批次号不能为空'), 'A positive receipt needs an actual batch')
  await enter(cellInput(0, '实收数量'), '0')
  same(receiptTotal(), '0', 'An explicitly entered zero displays as zero, unlike a blank actual')
  await click('提交审核', sheet())
  assert(!completionPayload && sheet().textContent.includes('请填写零产出原因'), 'All-zero actuals must have an explicit reason')
  await enter(field('零产出原因'), '该批次没有成品')
  await click('提交审核', sheet())
  await waitList()
  same([completionPayload.id, completionPayload.storeId, completionPayload.warehouseId, completionPayload.status, completionPayload.items.length],
    [95, 1, 11, 'draft', 1], 'Completion PUT must update the same pending receipt without posting stock')
  same(completionPayload.workshop, completionDraft.workshop, 'Completing a receipt must also preserve an existing workshop value')
  same(completionPayload.remark, completionDraft.remark, 'The prefilled remark reaches the completion payload without truncation')
  same([completionPayload.items[0].receivedQty, completionPayload.items[0].batchNo, completionPayload.zeroReason], [0, '', '该批次没有成品'],
    'Zero receipt sends a real SKU, explicit 0 and a reason without creating a batch')
  assert(!calls.some(call => call.url.endsWith('/audit')), 'Completion does not automatically audit')
  await router.push(oldInboundPath + '?documentId=95&documentNo=' + completionDraft.documentNo + '#old-list')
  await waitFor(() => drawer()?.textContent.includes(completionDraft.documentNo), 'An old list bookmark must open the now-submitted receipt')
  same([router.currentRoute.value.name, router.currentRoute.value.query.documentNo, router.currentRoute.value.hash],
    [inboundRoute, completionDraft.documentNo, '#old-list'], 'The old list URL must preserve its receipt query and hash')
  assert(button('审核', drawer())?.disabled && drawer().textContent.includes('暂不能审核入库') && !button('补齐成品入库', drawer()),
    'Submitted receipt stays locked and cannot post while the source deletion is awaiting approval')
  await router.push({ name: inboundEditRoute, params: { id: 95 } })
  await waitFor(() => drawer()?.textContent.includes(completionDraft.documentNo) && !sheet(), 'A bookmarked edit of a pending linked receipt opens read-only detail')
  await click('撤回提交', drawer())
  await click('确认撤回', await waitFor(actionPanel, 'Withdrawal asks for confirmation'))
  await waitFor(() => drawer() && button('补齐成品入库', drawer())?.disabled === false, 'Withdrawn submission returns to the shared draft')
  await click('补齐成品入库', drawer())
  await waitEditor('Withdrawn submission must be editable before resubmitting')
  same([cellInput(0, '实收数量').value, field('零产出原因').value], ['0', '该批次没有成品'], 'Withdrawal retains zero and its reason')
  await click('提交审核', sheet())
  await waitList()
  const currentCompletion = inboundDocs.find(doc => doc.id === 95)
  currentCompletion.sourceDeletionPending = false
  await router.push({ name: inboundRoute, query: { documentId: '95' } })
  await waitFor(() => drawer() && button('审核', drawer())?.disabled === false, 'Original submission can be approved after the freeze is removed')
  await click('审核', drawer())
  await waitFor(() => drawer()?.textContent.includes('零入库审核通过'), 'Zero receipt approval arrives in the original drawer')
  assert(drawer().textContent.includes('已审核 · 零入库') && drawer().textContent.includes('该批次没有成品'), 'Approved zero receipt is distinguished and shows reason')
  await click('反审核', drawer())
  await waitFor(actionPanel, 'Zero receipt has a reversal confirmation')
  assert(actionPanel().textContent.includes('不改变库存'), 'Reverse a zero receipt without stock')
  await click('确认反审核', actionPanel())
  await waitFor(() => !actionPanel() && drawer()?.textContent.includes('原单已恢复为待补齐'), 'Zero reversal returns to the same shared receipt')
  await router.push({ name: inboundRoute, query: { documentId: '93' } })
  await waitFor(() => drawer()?.textContent.includes(posted.documentNo), 'Posted receipt detail must open')
  await click('反审核', drawer())
  await click('确认反审核', await waitFor(actionPanel, 'First confirm normal reversal'))
  await waitFor(() => actionPanel()?.textContent.includes('确认负库存冲销'), 'Eligible shortages present a separate confirmation')
  assert(['测试成品胶', '一号仓', 'B-91', '-1'].every(value => actionPanel().textContent.includes(value)), 'Preview identifies exact products, batches and future balances')
  const actionBounds = actionPanel().getBoundingClientRect()
  assert(actionBounds.left >= 0 && actionBounds.right <= window.innerWidth && actionBounds.bottom <= window.innerHeight,
    'The native action dialog fits within the viewport')
  await click('确认强制冲销', actionPanel())
  assert(countRequests('delete', '/stock-inbounds/93/audit') === 1, 'Forced reversal cannot proceed without reason and acknowledgement')
  await enter(actionPanel().querySelector('textarea'), '修正历史数量')
  actionPanel().querySelector('[type="checkbox"]').click()
  await nextTick()
  await click('确认强制冲销', actionPanel())
  await waitFor(() => actionPanel()?.textContent.includes('库存已有变化') && actionPanel()?.textContent.includes('-2'), 'Changed balance refreshes preview before confirming again')
  assert(!actionPanel().querySelector('[type="checkbox"]').checked && actionPanel().querySelector('textarea').value === '修正历史数量',
    'Refreshing confirmation clears acknowledgement and preserves reason for review')
  actionPanel().querySelector('[type="checkbox"]').click()
  await nextTick()
  await click('确认强制冲销', actionPanel())
  await waitFor(() => !actionPanel() && drawer()?.textContent.includes('已按核对结果强制冲销'), 'A confirmed force reversal retains the document and returns to completion')
  await router.push({ name: inboundRoute, query: { documentId: '96' } })
  await waitFor(() => document.querySelector('.load-message[role="alert"]')?.textContent.includes('无权'), 'A notification must not bypass warehouse authorization')
  assert(!drawer() || !drawer().textContent.includes(completionDraft.documentNo) || !document.querySelector('.drawer-layer:not(.drawer-leave-active)'),
    'Previous notification details must not remain open after a denied target')
  await router.push({ name: inboundRoute, query: { documentId: '97' } })
  await waitFor(() => drawer()?.textContent.includes(withdrawn.documentNo), 'Withdrawn linked history must still be readable')
  assert(drawer().textContent.includes(withdrawn.sourceMaterialOutboundNo) && drawer().textContent.includes('已撤回') &&
    !button('重新启用', drawer()) && !button('删除', drawer()), 'Withdrawn receipts preserve source and cannot independently restart or be deleted')
  await click('关闭', drawer())
  await waitFor(() => !router.currentRoute.value.query.documentId, 'Closing notification details clears the consumed link')
  result.checks.push('source-first authorized completion, safe source fallback and icon-only product cells; blank vs 0, reason, freeze/resume, read-only pending, withdraw, audit and reverse zero, forced reversal with refreshed preview, archived linked history')

  setPermissions(originalPermissions, { allStores: false, storeIds: [1], allWarehouses: false, warehouseIds: [11, 12, 14, 15] })
  const openReopened = async () => {
    await router.push({ name: inboundEditRoute, params: { id: 98 } })
    await waitFor(() => sheet() && button('提交审核', sheet())?.disabled === false, 'Reopened receipt must be editable')
  }
  const lineWarehouses = () => reopened.items.map((_item, index) => cellInput(index, '明细仓库').value)
  await openReopened()
  assertTableLayout(detailTable(), [...detailOrder, 'line-warehouse'])
  assertDetailFooter(detailTable(), [...detailOrder, 'line-warehouse'])
  same(lineWarehouses(), ['', '14', '14', '12'], 'Distinct inherited warehouse assignments are visible, even if one became unavailable')
  assert(sheet().textContent.includes('单独指定的明细仓库保持不变'), 'The sheet explains how the target warehouse affects lines')
  same([...cellInput(1, '明细仓库').options].map(option => option.value), ['', '11', '14', '15'],
    'Line warehouse options exclude other stores, disabled warehouses and out-of-scope warehouses')
  await enter(field('目标仓库', 'select'), '15')
  same(lineWarehouses(), ['', '14', '14', '12'], 'Changing the target must keep separate line choices intact')
  await enter(cellInput(2, '明细仓库'), '')
  await click('提交审核', sheet())
  assert(!reopenedPayload && sheet().textContent.includes('明细仓库不可用，请重新选择'), 'An unavailable line warehouse requires explicit reassignment')
  await enter(cellInput(3, '明细仓库'), '11')
  const selectedFiles = new DataTransfer()
  selectedFiles.items.add(new File(['new'], 'new.pdf', { type: 'application/pdf' }))
  selectedFiles.items.add(new File(['discard'], 'discard.pdf', { type: 'application/pdf' }))
  const attachmentInput = field('添加附件', 'input')
  attachmentInput.files = selectedFiles.files
  attachmentInput.dispatchEvent(new Event('change', { bubbles: true }))
  await nextTick()
  await click('移除附件 discard.pdf', sheet())
  await click('暂存草稿', sheet())
  await waitFor(() => reopenedDraftPayload && sheet()?.textContent.includes('共享草稿已暂存'), 'Reopened document saves a shared draft')
  await router.push({ name: inboundRoute })
  await waitList()
  await openReopened()
  same(lineWarehouses(), ['', '14', '', '11'], 'Shared drafts retain the reassigned and inherited warehouse choices')
  assert(sheet().textContent.includes('legacy.pdf') && sheet().textContent.includes('new.pdf'), 'Adding an attachment retains legacy attachments across draft restore')
  await click('提交审核', sheet())
  await waitList()
  same([reopenedPayload.warehouseId, ...reopenedPayload.items.map(item => item.warehouseId ?? reopenedPayload.warehouseId)],
    [15, 15, 14, 15, 11], 'Only rows following the header move automatically; explicit warehouse assignments round-trip')
  same([reopenedPayload.remark, reopenedPayload.inspector, reopenedPayload.qualityNo], [reopened.remark, reopened.inspector, reopened.qualityNo],
    'Resubmitting a reopened receipt preserves document remarks and quality data')
  same(reopenedPayload.items.map(({ remark, binCode, batchNo, expectedQty }) => [remark, binCode, batchNo, expectedQty]),
    reopened.items.map(({ remark, binCode, batchNo, expectedQty }) => [remark, binCode, batchNo, expectedQty]), 'Legacy line fields round-trip')
  same(reopenedPayload.attachments, [...reopened.attachments, { name: 'new.pdf', size: 3, type: 'application/pdf' }],
    'Resubmitting a reopened receipt preserves attachment metadata and only removes explicitly removed attachments')
  result.checks.push('reopened multi-warehouse receipt preserves or explicitly reassigns line warehouses, remarks and attachments across draft save and submit')

  setPermissions([listPermission])
  for (const path of [inboundPath + '/92/edit', oldInboundPath + '/92/edit', ...legacyCreatePaths]) {
    await router.push(path)
    assert(router.currentRoute.value.name === inboundRoute && !sheet(), 'A stock-in viewer without edit permission can only open the list: ' + path)
  }
  setPermissions(originalPermissions)
  await router.push({ name: 'admin-stock-out' })
  let deniedDestination
  // Observe the denied destination without mounting another application view.
  const stopBeforeResolve = router.beforeResolve(to => { deniedDestination = to.path; return false })
  try {
    for (const [permissions, fallback] of [[[], '/main'], [['admin.route.inventory.products'], '/admin/inventory']]) {
      setPermissions([createPermission, editPermission, ...permissions])
      for (const path of [inboundPath, inboundPath + '/92/edit', inboundPath.toUpperCase(),
        oldInboundPath, oldInboundPath + '/92/edit', ...legacyCreatePaths, '/admin/STOCK/IN/new/raw-material']) {
        deniedDestination = undefined
        await router.push(path)
        assert(deniedDestination === fallback, 'Neither action nor generic inventory access can bypass stock-in list permission: ' + path)
      }
    }
  } finally {
    stopBeforeResolve()
  }
  assert(!countRequests('post', '/stock-inbounds'), 'The retired stock-in creation routes must never POST a new receipt')
  result.checks.push('canonical finished-product inbound naming and route, old edit/list bookmarks and named notifications, list and edit permissions on both URL families')
  assert(!result.errors.length, result.errors.join('\\n'))
  result.pass = true
} catch (error) {
  result.error = String(error.stack || error)
} finally {
  app.unmount()
  document.querySelector('#result').textContent = JSON.stringify(result)
}
</script></html>`

// Block all backend traffic; only Vite serves the frontend and the fixture.
const unexpected = []
const server = await createServer({
  root, configFile: false,
  resolve: { alias: { '@': join(root, 'src') } },
  server: { host: '127.0.0.1', port: 0, open: false },
  plugins: [vue({ template: { compilerOptions: { isCustomElement: tag => tag === 'print-designer' } } }),
    { name: 'inventory-inbound-entry-check', configureServer(vite) {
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

const prefix = 'inventory-inbound-entry-'
const profile = await mkdtemp(join(tmpdir(), prefix))
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
let child, closed, socket
try {
  await server.listen()
  child = spawn(browser, [
    '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--disable-extensions', '--user-data-dir=' + profile,
    '--window-size=' + (process.env.INBOUND_VIEWPORT || '1440,1000'), '--remote-debugging-port=0',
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
  const readResult = () => new Promise((resolve, reject) => {
    const requestId = ++id
    const timeout = setTimeout(() => {
      socket.removeEventListener('message', receive)
      reject(new Error('Chromium evaluation timed out'))
    }, 5000)
    const receive = event => {
      const response = JSON.parse(event.data)
      if (response.id !== requestId) return
      clearTimeout(timeout)
      socket.removeEventListener('message', receive)
      resolve(response.result?.result?.value)
    }
    socket.addEventListener('message', receive)
    socket.send(JSON.stringify({ id: requestId, method: 'Runtime.evaluate',
      params: { expression: 'document.querySelector("#result")?.textContent', returnByValue: true } }))
  })
  let result
  for (let i = 0; i < 300; i++) {
    const output = await readResult()
    if (output && output !== 'pending') { result = JSON.parse(output); break }
    await pause(100)
  }
  console.log(JSON.stringify(result || { pass: false, error: 'Timed out', stderr }))
  assert.deepEqual(unexpected, [], 'Browser must not request backend data outside the mocks')
  assert.equal(result?.pass, true, result?.error || 'Browser regression timed out')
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
