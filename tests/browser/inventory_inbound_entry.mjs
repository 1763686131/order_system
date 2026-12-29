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
import router from '/src/router/index.js'
import request from '/src/api/request.js'
import tableLayout from '/src/directives/tableLayout.js'
import { useUserStore } from '/src/stores/user.js'
import '/src/assets/styles/main.css'
import '/src/assets/styles/resizable-columns.css'

const result = { pass: false, checks: [], errors: [] }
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
const lines = () => [...(sheet()?.querySelectorAll('.detail-table tbody tr') || [])]
const button = (label, scope = document) => [...scope.querySelectorAll('button')].find(element =>
  [element.textContent.trim(), element.getAttribute('aria-label'), element.title].includes(label))
const click = async (label, scope) => {
  const element = button(label, scope)
  assert(element && !element.disabled, 'Must have an enabled button: ' + label)
  element.click()
  await nextTick()
}
const enter = async (element, value) => {
  assert(element && !element.disabled && !element.readOnly, 'Must have an editable field for ' + value)
  element.value = value
  element.dispatchEvent(new Event(element.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }))
  await nextTick()
}
const field = (name, selector = 'input, select, textarea') => [...sheet().querySelectorAll('label')]
  .find(label => label.querySelector('span')?.textContent.trim().startsWith(name))?.querySelector(selector)
const cellInput = (i, label) => lines()[i].querySelector('[aria-label="第 ' + (i + 1) + ' 行' + label + '"]')
const option = name => [...document.querySelectorAll('.stock-in-picker [data-picker-option]')]
  .find(element => element.textContent.includes(name))
const selectProduct = async (i, name, search, ...filteredOut) => {
  lines()[i].querySelector('[data-inbound-product-key]').click()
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
const shownDocuments = () => [...document.querySelectorAll('.records-table .document-link')]
  .map(element => element.textContent.trim()).sort()
const searchNumber = async number => {
  await enter(numberField(), number)
  await click('查询', searchForm())
}
const waitList = () => waitFor(() => router.currentRoute.value.name === 'admin-stock-in' &&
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
  storeId: 1, warehouseId: 11, workshop: '大车间', version: 2, createdBy: '原制单人',
  inspector: '原检验员', qualityNo: 'QC-91', attachments: [{ name: 'report.pdf' }],
  items: [{ productId: 10, name: products[0].name, unit: '件', receivedQty: 4, batchNo: 'B-91', unitPrice: 2, remark: '原明细备注' }]
}
const completionDraft = {
  id: 95, documentNo: 'RK20261228000095', documentDate: '2026-12-28', status: 'draft', type: 'finished-product',
  documentSource: 'production', sourceMaterialOutboundId: 315, sourceMaterialOutboundNo: 'CLCK20261228000315',
  needsCompletion: true, storeId: 1, warehouseId: null, version: 1, items: [],
  remark: '白管'.repeat(100) + '｜成品数量：25.5 kg'
}
const withdrawn = { ...completionDraft, id: 97, documentNo: 'RK20261228000097', sourceMaterialOutboundId: 317,
  sourceMaterialOutboundNo: 'CLCK20261228000317', status: 'cancelled', needsCompletion: false }
const reopened = {
  ...completionDraft, id: 98, documentNo: 'RK20261228000098', sourceMaterialOutboundId: 318,
  sourceMaterialOutboundNo: 'CLCK20261228000318', warehouseId: 11, version: 6,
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
  sourceMaterialOutboundId: 313, sourceMaterialOutboundNo: 'CLCK20261228000313' }
const inboundDocs = [draft, legacyDraft, posted,
  { ...posted, id: 94, documentNo: 'RK20261228000094', documentSource: 'purchase', status: 'draft',
    sourceMaterialOutboundId: null, sourceMaterialOutboundNo: '' },
  completionDraft, withdrawn, reopened
]
const outbound = { id: 401, documentNo: 'CK20261228000401', status: 'posted', type: 'sales', warehouseId: 11,
  sourceMaterialOutboundNo: draft.sourceMaterialOutboundNo }
const legacyCreatePaths = ['/admin/stock/in/new/raw-material', '/admin/stock/in/new/finished-product']
const listPermission = 'admin.route.inventory.stock_in'
const createPermission = 'admin.inventory.stock_inbound.create'
const originalPermissions = [listPermission, createPermission, 'admin.route.inventory.stock_out', 'admin.route.purchase.inbound',
  'admin.inventory.stock_inbound.edit',
  'admin.inventory.stock_inbound.audit', 'admin.inventory.stock_inbound.cancel', 'admin.inventory.stock_inbound.restart',
  'admin.inventory.stock_inbound.delete', 'admin.inventory.stock_inbound.reverse_audit']
const calls = []
const countRequests = (method, url) => calls.filter(call => call.method === method && call.url === url).length
let editPayload, legacyPayload, completionPayload, reopenedPayload
request.defaults.adapter = async config => {
  const { method, url } = config
  calls.push({ method, url })
  let data
  if (method === 'get' && url === '/stock-inbounds') data = inboundDocs
  else if (method === 'get' && url === '/orders') data = [outbound]
  else if (method === 'get' && url === '/stock-inbounds/96') {
    const problem = { message: '无权访问该仓库数据' }
    throw Object.assign(new Error(problem.message), { response: { status: 403, data: problem } })
  }
  else if (method === 'get' && url.startsWith('/stock-inbounds/')) data = inboundDocs.find(doc => String(doc.id) === url.split('/').at(-1))
  else if (url === '/stores') data = stores
  else if (url === '/warehouses') data = warehouses
  else if (url === '/suppliers') data = suppliers
  else if (url === '/products') data = products
  else if (url === '/products/units/measurements') data = []
  else if (url === '/settings/ai') data = { enabled: false }
  else if (url === '/admin/notifications') data = { notifications: [] }
  else if (url === '/admin/notifications/unread-count') data = { unreadCount: 0 }
  else if (method === 'put' && url === '/stock-inbounds/91') {
    if (countRequests(method, url) === 1) {
      const problem = { message: '测试：暂时无法提交' }
      throw Object.assign(new Error(problem.message), { response: { status: 503, data: problem } })
    }
    editPayload = JSON.parse(config.data)
    data = { stockIn: { ...draft, ...editPayload, version: 3 } }
  } else if (method === 'put' && url === '/stock-inbounds/92') {
    legacyPayload = JSON.parse(config.data)
    data = { stockIn: { ...legacyDraft, ...legacyPayload, version: 3 } }
  } else if (method === 'put' && url === '/stock-inbounds/95') {
    completionPayload = JSON.parse(config.data)
    data = { stockIn: { ...completionDraft, ...completionPayload, needsCompletion: false, version: 2 } }
    inboundDocs.splice(inboundDocs.findIndex(doc => doc.id === 95), 1, data.stockIn)
  } else if (method === 'put' && url === '/stock-inbounds/98') {
    reopenedPayload = JSON.parse(config.data)
    data = { stockIn: { ...reopened, ...reopenedPayload, needsCompletion: false, version: 7 } }
    inboundDocs.splice(inboundDocs.findIndex(doc => doc.id === 98), 1, data.stockIn)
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
  assert(router.currentRoute.value.path === '/admin/stock/in' && !document.querySelector('.inbound-entry-page'),
    'The old raw-material URL must redirect to the stock-in list without an entry form')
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
  same([numberField().closest('label').querySelector('span').textContent, numberField().placeholder],
    ['单据编号', '请输入入库单号或原材料出库单号'], 'One existing field must explain both supported inbound numbers')
  await searchNumber(' k20261228000092 ')
  same(shownDocuments(), [legacyDraft.documentNo], 'A case-insensitive partial inbound number finds a receipt without a linked origin')
  await searchNumber(' ck20261228000311 ')
  same(shownDocuments(), [draft.documentNo], 'A case-insensitive partial source number finds the linked receipt')
  await enter(searchForm().querySelector('input[list="stock-status-options"]'), '待补齐')
  await click('查询', searchForm())
  same(shownDocuments(), [], 'The source number and status filter must both match')
  await click('重置', searchForm())
  await searchNumber('clck-no-such-document')
  assert(!shownDocuments().length && document.querySelector('.empty-cell')?.textContent.includes('暂无匹配的入库记录'),
    'A number that matches neither field must not return any inbound records')

  await router.push({ name: 'admin-stock-out' })
  await waitFor(() => button(outbound.documentNo), 'The outbound list must load before searching')
  same(numberField().placeholder, '请输入出库编号', 'Outbound keeps its existing number prompt')
  await searchNumber('clck20261228000311')
  same(shownDocuments(), [], 'Outbound search must not match the inbound-only source number field')
  await searchNumber('ck202612280004')
  same(shownDocuments(), [outbound.documentNo], 'Outbound still matches a partial own document number')
  await router.push(legacyCreatePaths[1])
  await waitList()
  assert(router.currentRoute.value.path === '/admin/stock/in' && !document.querySelector('.inbound-entry-page'),
    'The old finished-product URL must also redirect to the stock-in list without an entry form')
  result.checks.push('manual entry retired with legacy redirects and no obsolete desktop tutorial; purchase entry remains',
    'one inbound number filter matches own or source number, combines with status and rejects nonmatches; outbound is unchanged')

  await waitFor(() => button(draft.documentNo), 'The refreshed list must show the generated production draft')
  await click(draft.documentNo)
  await click('修改草稿', await waitFor(() => button('修改草稿')?.closest('[role="dialog"]') || (button('修改草稿') && document), 'Production draft detail must offer editing'))
  await waitEditor('Existing production draft must open in the inline editor')
  assert(!sheet().matches('dialog, [role="dialog"]') && sheet().closest('main'), 'The editor must render inline, not as a modal')
  assert(router.currentRoute.value.name === 'admin-stock-in-edit' && router.currentRoute.value.params.id === '91', 'Edit action must keep the existing ID in the URL')
  const sourceField = field('原材料出库来源')
  assert(sourceField?.readOnly && sourceField.value === draft.sourceMaterialOutboundNo, 'Generated draft must show its read-only origin number')
  assert(sheet().querySelector('.quality-toggle').getAttribute('aria-expanded') === 'true' && sheet().textContent.includes('report.pdf'), 'Existing quality details and attachments must be visible')
  same(lines().length, 6, 'Existing lines count toward the six-row minimum')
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
  await enter(cellInput(0, '实收数量'), '5')
  await enter(cellInput(0, '备注'), '修改明细')
  await enter(field('单据备注'), '修改原单')
  await click('暂存草稿', sheet())
  await waitList()
  assert(!countRequests('put', '/stock-inbounds/91'), 'Saving an edit draft in this session must not update the receipt yet')
  await router.push({ name: 'admin-stock-in-edit', params: { id: legacyDraft.id } })
  await waitEditor('An already saved manual production draft must still open for editing')
  const legacyNumber = field('入库单号')
  assert(legacyNumber?.readOnly && legacyNumber.value === legacyDraft.documentNo && !field('原材料出库来源'),
    'The existing manual draft keeps its own read-only number and has no source field')
  same([field('单据备注').value, field('单据备注').maxLength, button('质检与附件', sheet()).getAttribute('aria-expanded')],
    [legacyDraft.remark, 200, 'false'], 'A session edit draft must not leak to another ID; regular remarks and quality defaults are unchanged')
  await enter(field('单据备注'), '不保留这次改动')
  let navigated = false
  const leave = router.push({ name: 'admin-stock-in' }).then(() => { navigated = true })
  const confirmation = await waitFor(() => document.querySelector('[role="alertdialog"]'), 'Leaving a dirty editor must ask before discarding')
  assert(!navigated, 'The route must not leave before confirmation')
  await click('继续编辑', confirmation)
  await leave
  assert(sheet() && router.currentRoute.value.name === 'admin-stock-in-edit', 'Continuing to edit must cancel navigation')
  const discard = router.push({ name: 'admin-stock-in' })
  await click('放弃修改', await waitFor(() => document.querySelector('[role="alertdialog"]'), 'Dirty navigation must reopen confirmation'))
  await discard
  await waitList()
  await router.push({ name: 'admin-stock-in-edit', params: { id: legacyDraft.id } })
  await waitEditor('A manual production draft must reopen without the discarded changes')
  same(field('单据备注').value, legacyDraft.remark, 'Discarding must not change the stored remark')
  await enter(field('单据备注'), '修改历史单')
  await click('提交审核', sheet())
  await waitList()
  same([legacyPayload.id, legacyPayload.documentNo, legacyPayload.remark, legacyPayload.status],
    [legacyDraft.id, legacyDraft.documentNo, '修改历史单', 'draft'], 'An existing manual production receipt must still update by PUT')
  assert(!legacyPayload.sourceMaterialOutboundId && !legacyPayload.sourceMaterialOutboundNo,
    'Updating an existing manual receipt must not invent a source number')

  await router.push({ name: 'admin-stock-in-edit', params: { id: 91 } })
  await waitEditor('The edited document must finish loading before saving')
  same([field('单据备注').value, cellInput(0, '备注').value], ['修改原单', '修改明细'],
    'Matching edit draft must restore document and line remarks after fetching the authoritative record')
  await click('提交审核', sheet())
  await waitFor(() => sheet()?.textContent.includes('测试：暂时无法提交'), 'Server failure should leave the sheet open with an explanation')
  same([cellInput(0, '实收数量').value, cellInput(0, '备注').value], ['5', '修改明细'], 'Server failure must retain entered values for retry')
  await click('提交审核', sheet())
  await waitList()
  same([editPayload.id, editPayload.documentNo, editPayload.sourceMaterialOutboundId, editPayload.sourceMaterialOutboundNo, editPayload.status],
    [91, draft.documentNo, 311, draft.sourceMaterialOutboundNo, 'draft'], 'Editing must update the same pending record and preserve its inbound source and number')
  same(editPayload.items.map(line => [Number(line.productId), line.receivedQty, line.batchNo, line.remark]),
    [[10, 5, 'B-91', '修改明细']], 'Untouched placeholders must never reach the inbound payload')
  assert(!calls.some(call => call.url.endsWith('/audit')), 'Editing must not audit any document')
  result.checks.push('inline linked and legacy editors, narrow table scroll when applicable, row validation, isolated drafts, dirty navigation and PUT retry')
  for (const id of [93, 94]) {
    await router.push({ name: 'admin-stock-in-edit', params: { id } })
    await waitFor(() => calls.some(call => call.url === '/stock-inbounds/' + id) &&
      document.querySelector('.inbound-entry-page [role="alert"]'), 'A direct edit route must check the stored document and report ineligibility')
    await nextTick()
    assert(!sheet(), 'Posted or non-production documents must not open an editor')
    await router.push({ name: 'admin-stock-in' })
  }

  setPermissions(originalPermissions, { allStores: false, storeIds: [1], allWarehouses: false, warehouseIds: [11, 12] })
  const completionRow = (await waitFor(() => button(completionDraft.documentNo), 'Generated blank receipt must appear in inventory')).closest('tr')
  assert(completionRow.textContent.includes('待补齐') && !completionRow.textContent.includes('待审核'),
    'Generated blank receipt must have its own UI status')
  const incompleteTab = [...document.querySelectorAll('.status-tabs [role="tab"]')].find(tab => tab.textContent.includes('待补齐'))
  incompleteTab.click()
  await nextTick()
  assert(button(completionDraft.documentNo) && !button(draft.documentNo), 'The completion tab must only show incomplete receipts')
  const drawer = () => document.querySelector('.detail-drawer')
  await router.push({ name: 'admin-stock-in', query: { documentId: '95' } })
  await waitFor(() => drawer()?.textContent.includes(completionDraft.documentNo), 'Completion notification must open the scoped receipt by ID')
  assert(calls.some(call => call.method === 'get' && call.url === '/stock-inbounds/95') &&
    !button('审核', drawer()) && !button('红冲 / 作废', drawer()), 'The unopened shell must be fetched and cannot be audited or independently voided')
  await click('补齐成品入库', drawer())
  await waitFor(sheet, 'Store-scoped user must be able to edit the unassigned shell')
  await waitFor(() => button('提交审核', sheet())?.disabled === false, 'The incomplete sheet must finish loading')
  assert(sheet().querySelector('.status-pill').textContent === '待补齐' && field('门店')?.readOnly,
    'Incomplete editor must keep source store locked and show its distinct status')
  same([field('门店').value, field('制单人').value, field('原材料出库来源').value],
    ['测试门店', '系统生成', completionDraft.sourceMaterialOutboundNo], 'Generated source data must be populated read-only')
  same([field('单据备注').value, field('单据备注').maxLength],
    [completionDraft.remark, 500], 'The linked receipt displays the entire prefilled remark and allows editing beyond 200 characters')
  same([...field('目标仓库', 'select').options].map(option => option.value), ['', '11'],
    'Only active same-store warehouses available to the user are offered')
  await click('提交审核', sheet())
  assert(!completionPayload && sheet().textContent.includes('请选择目标仓库'), 'Completing requires both a target warehouse and product details')
  await enter(field('目标仓库', 'select'), '11')
  await selectProduct(0, '测试成品胶', 'fp-10', '其他成品', '外部成品')
  assert(lines()[0].textContent.includes('F-100'), 'Scoped product selection by code must autofill the model')
  await enter(cellInput(0, '实收数量'), '5')
  await enter(cellInput(0, '批次号'), 'B-95')
  await click('提交审核', sheet())
  await waitList()
  same([completionPayload.id, completionPayload.storeId, completionPayload.warehouseId, completionPayload.status, completionPayload.items.length],
    [95, 1, 11, 'draft', 1], 'Completion PUT must update the same pending receipt without posting stock')
  same(completionPayload.remark, completionDraft.remark, 'The prefilled remark reaches the completion payload without truncation')
  assert(!calls.some(call => call.url.endsWith('/audit')), 'Completion does not automatically audit')
  await router.push({ name: 'admin-stock-in', query: { documentId: '95' } })
  await waitFor(() => drawer()?.textContent.includes(completionDraft.documentNo), 'Audit notification must open the now-submitted receipt')
  assert(button('审核', drawer()) && !button('补齐成品入库', drawer()), 'Only the submitted receipt offers audit')
  await router.push({ name: 'admin-stock-in', query: { documentId: '96' } })
  await waitFor(() => document.querySelector('.load-message[role="alert"]')?.textContent.includes('无权'), 'A notification must not bypass warehouse authorization')
  assert(!drawer() || !drawer().textContent.includes(completionDraft.documentNo) || !document.querySelector('.drawer-layer:not(.drawer-leave-active)'),
    'Previous notification details must not remain open after a denied target')
  await router.push({ name: 'admin-stock-in', query: { documentId: '97' } })
  await waitFor(() => drawer()?.textContent.includes(withdrawn.documentNo), 'Withdrawn linked history must still be readable')
  assert(drawer().textContent.includes(withdrawn.sourceMaterialOutboundNo) && drawer().textContent.includes('已撤回') &&
    !button('重新启用', drawer()) && !button('删除', drawer()), 'Withdrawn receipts preserve source and cannot independently restart or be deleted')
  await click('关闭', drawer())
  await waitFor(() => !router.currentRoute.value.query.documentId, 'Closing notification details clears the consumed link')
  result.checks.push('production completion filter, scoped unassigned deep link, locked source store and warehouse options, completion PUT then audit action, denied notification and withdrawn history')

  setPermissions(originalPermissions, { allStores: false, storeIds: [1], allWarehouses: false, warehouseIds: [11, 12, 14, 15] })
  const openReopened = async () => {
    await router.push({ name: 'admin-stock-in-edit', params: { id: 98 } })
    await waitFor(() => sheet() && button('提交审核', sheet())?.disabled === false, 'Reopened receipt must be editable')
  }
  const lineWarehouses = () => reopened.items.map((_item, index) => cellInput(index, '明细仓库').value)
  await openReopened()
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
  await waitList()
  await openReopened()
  same(lineWarehouses(), ['', '14', '', '11'], 'Local drafts retain the reassigned and inherited warehouse choices')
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
  await router.push({ name: 'admin-stock-in-edit', params: { id: 92 } })
  assert(router.currentRoute.value.name === 'admin-stock-in' && !sheet(), 'A user without edit permission must not open a direct edit URL')
  for (const path of legacyCreatePaths) {
    await router.push(path)
    assert(router.currentRoute.value.name === 'admin-stock-in' && !sheet(), 'Stock-in viewers can follow old URLs only to the list: ' + path)
  }
  setPermissions(originalPermissions)
  await router.push({ name: 'admin-stock-out' })
  setPermissions([createPermission])
  let deniedDestination
  // Observe the denied destination without mounting the unrelated main app.
  const stopBeforeResolve = router.beforeResolve(to => { deniedDestination = to.path; return false })
  try {
    for (const path of [...legacyCreatePaths, '/admin/STOCK/IN/new/raw-material']) {
      deniedDestination = undefined
      await router.push(path)
      assert(deniedDestination === '/main', 'Create permission alone must not bypass stock-in page permission: ' + path)
    }
  } finally {
    stopBeforeResolve()
  }
  assert(!countRequests('post', '/stock-inbounds'), 'The retired stock-in creation routes must never POST a new receipt')
  result.checks.push('direct edit remains guarded and both old paths respect the stock-in list permission')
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
