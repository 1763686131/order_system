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
const selectProduct = async (i, name, search, filteredOut) => {
  lines()[i].querySelector('[data-inbound-product-key]').click()
  const searchInput = await waitFor(() => document.querySelector('.stock-in-picker input[aria-label="搜索商品"]'), 'Row picker must open')
  await enter(searchInput, search)
  const product = await waitFor(() => option(name), 'Search must find ' + name + ' by ' + search)
  assert(!option(filteredOut), 'Search or store scope must exclude ' + filteredOut)
  product.click()
  await nextTick()
  assert(!document.querySelector('.stock-in-picker'), 'Picking a product must close the filter panel')
}
const waitList = () => waitFor(() => router.currentRoute.value.name === 'admin-stock-in' && !sheet() && button('新增原材料入库单'), 'Must return to the inventory inbound list')
const openNew = async type => {
  await click(type === 'raw-material' ? '新增原材料入库单' : '新增成品入库单')
  await waitFor(sheet, 'New ' + type + ' must display an inline sheet')
  assert(!sheet().matches('dialog, [role="dialog"]') && sheet().closest('main'), 'The sheet must render in the admin page, not as a modal')
  assert(router.currentRoute.value.name === 'admin-stock-in-new' && router.currentRoute.value.params.type === type, 'Create action must use the correct entry URL')
}

const stores = [{ id: 1, name: '测试门店', status: 'active' }, { id: 2, name: '外部门店', status: 'active' }]
const warehouses = [{ id: 11, storeId: 1, name: '一号仓', status: 'active' },
  { id: 12, storeId: 1, name: '停用仓', status: 'inactive' },
  { id: 13, storeId: 1, name: '无权仓', status: 'active' },
  { id: 14, storeId: 1, name: '旧明细仓', status: 'active' },
  { id: 15, storeId: 1, name: '新目标仓', status: 'active' },
  { id: 22, storeId: 2, name: '外部仓', status: 'active' }]
const suppliers = [{ id: 31, storeId: 1, name: '测试供应商', status: 'active' }]
const rawMaterials = [
  { id: 20, storeId: 1, code: 'RM-20', name: '测试树脂', specification: 'R-100', unitName: '公斤', costPrice: 12 },
  { id: 21, storeId: 1, code: 'RM-21', name: '测试固化剂', specification: 'R-101', unitName: '公斤' },
  { id: 22, storeId: 2, code: 'RM-20-X', name: '外部树脂', specification: 'R-102', unitName: '公斤' }
]
const products = [{ id: 10, storeId: 1, code: 'FP-10', name: '测试成品胶', specification: 'F-100', unitName: '件' }]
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
const newDocumentNo = 'RK20261228000099'
const inboundDocs = [draft,
  { ...draft, id: 92, documentNo: 'RK20261228000092', remark: '另一张单', qualityNo: '', inspector: '', attachments: [] },
  { ...draft, id: 93, documentNo: 'RK20261228000093', status: 'posted' },
  { ...draft, id: 94, documentNo: 'RK20261228000094', documentSource: 'purchase' },
  completionDraft, withdrawn, reopened
]
const originalPermissions = ['admin.route.inventory.stock_in', 'admin.inventory.stock_inbound.create', 'admin.inventory.stock_inbound.edit',
  'admin.inventory.stock_inbound.audit', 'admin.inventory.stock_inbound.cancel', 'admin.inventory.stock_inbound.restart',
  'admin.inventory.stock_inbound.delete', 'admin.inventory.stock_inbound.reverse_audit']
const calls = []
let createPayload, editPayload, completionPayload, reopenedPayload
let rejectCreateOnce = true
request.defaults.adapter = async config => {
  const { method, url } = config
  calls.push({ method, url })
  let data
  if (method === 'get' && url === '/stock-inbounds') data = inboundDocs
  else if (method === 'get' && url === '/stock-inbounds/96') {
    const problem = { message: '无权访问该仓库数据' }
    throw Object.assign(new Error(problem.message), { response: { status: 403, data: problem } })
  }
  else if (method === 'get' && url.startsWith('/stock-inbounds/')) data = inboundDocs.find(doc => String(doc.id) === url.split('/').at(-1))
  else if (url === '/stores') data = stores
  else if (url === '/warehouses') data = warehouses
  else if (url === '/suppliers') data = suppliers
  else if (url === '/raw-material-products') data = rawMaterials
  else if (url === '/products') data = products
  else if (url === '/products/units/measurements') data = []
  else if (url === '/settings/ai') data = { enabled: false }
  else if (url === '/admin/notifications') data = { notifications: [] }
  else if (url === '/admin/notifications/unread-count') data = { unreadCount: 0 }
  else if (method === 'post' && url === '/stock-inbounds') {
    createPayload = JSON.parse(config.data)
    if (rejectCreateOnce) {
      rejectCreateOnce = false
      const problem = { message: '测试：暂时无法提交' }
      throw Object.assign(new Error(problem.message), { response: { status: 503, data: problem } })
    }
    data = { stockIn: { ...createPayload, id: 99, documentNo: newDocumentNo } }
    inboundDocs.unshift(data.stockIn)
  } else if (method === 'put' && url === '/stock-inbounds/91') {
    editPayload = JSON.parse(config.data)
    data = { stockIn: { ...draft, ...editPayload, version: 3 } }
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
  await router.push({ name: 'admin-stock-in' })
  app.use(router).mount('#app')
  await waitList()
  assert(router.resolve('/admin/purchase/inbound/create').name === 'admin-purchase-inbound-create', 'Purchase execution must keep its own route')
  if (window.innerWidth >= 760) {
    await click('教程手册')
    const manual = document.querySelector('#admin-tutorial-manual[open]')
    assert(manual, 'The tutorial manual must open')
    const topic = [...manual.querySelectorAll('.manual-topic')]
      .find(element => element.textContent.includes('新建入库单（库存记录）'))
    assert(topic, 'Users with create permission must be offered the inventory inbound tutorial')
    topic.click()
    const spotlight = await waitFor(() => document.querySelector('.tutorial-card'), 'Starting the tutorial must show the list step')
    await waitFor(() => button('下一步', spotlight)?.disabled === false, 'The tutorial must find the list create action')
    await click('下一步', spotlight)
    await waitFor(() => sheet() && document.querySelector('#tutorial-step-title')?.textContent === '填写单据基本信息',
      'The tutorial must continue on the routed editor')
    await click('退出引导', document.querySelector('.tutorial-card'))
    await click('关闭入库单', sheet())
    await waitList()
    result.checks.push('tutorial transitions from list into the inline materials editor')
  }
  await openNew('raw-material')
  same(lines().length, 6, 'A blank create sheet must show six rows')
  same(field('单据备注').maxLength, 200, 'Regular inbound remarks keep their existing limit')
  assert(field('入库单号')?.readOnly && !field('入库单号').value,
    'The read-only number must not be assigned in the frontend before saving')
  assert(button('质检与附件', sheet()).getAttribute('aria-expanded') === 'false', 'Quality fields should default to collapsed')
  const table = sheet().querySelector('.detail-table')
  if (window.innerWidth < 760) assert(table.parentElement.scrollWidth > table.parentElement.clientWidth,
    'The narrow viewport must scroll the details horizontally')
  await click('在第 1 行下方插入', sheet())
  same(lines().length, 7, 'Insert must add a line below')
  await click('删除第 2 行', sheet())
  same(lines().length, 6, 'Delete must restore the six-row minimum')
  await waitFor(() => field('门店', 'select')?.options.length > 1, 'Store choices must load')
  await enter(field('门店', 'select'), '1')
  await enter(sheet().querySelector('[data-tutorial-target="stock-in-warehouse"] select'), '11')
  await selectProduct(0, '测试树脂', 'rm-20', '外部树脂')
  assert(lines()[0].textContent.includes('R-100'), 'Picking by code must autofill the model')
  await enter(lines()[0].querySelector('[data-inbound-quantity-key]'), '5')
  await enter(cellInput(0, '批次号'), 'B-20')
  await enter(cellInput(0, '备注'), '第一行备注')
  await click('提交审核', sheet())
  assert(!createPayload, 'A material receipt cannot submit without its supplier')
  await enter(field('供应商', 'select'), '31')
  await enter(cellInput(1, '备注'), '此行缺商品')
  await click('提交审核', sheet())
  assert(!createPayload && lines()[1].querySelector('[role="alert"]')?.textContent.includes('选择'),
    'A partially entered placeholder must be reported and not submitted')
  await enter(cellInput(1, '备注'), '')
  await click('暂存草稿', sheet())
  await waitList()
  assert(!createPayload, 'Saving in the current session must not POST an inbound record')
  result.checks.push('inline raw entry, narrow table scroll when applicable, row operations, scoped code search, supplier and partial-row validation')

  await openNew('finished-product')
  assert(!lines()[0].querySelector('[data-inbound-quantity-key]')?.value && !field('供应商', 'select'),
    'A material session draft must not populate a different document type')
  await enter(field('单据备注'), '本地成品草稿')
  await click('暂存草稿', sheet())
  await waitList()
  await openNew('raw-material')
  await waitFor(() => field('供应商', 'select')?.value === '31', 'The same-type local draft must restore')
  same(cellInput(0, '备注').value, '第一行备注', 'Line remark should restore from its mode-scoped session draft')
  await click('提交审核', sheet())
  await waitFor(() => sheet()?.textContent.includes('测试：暂时无法提交'), 'Server failure should leave the sheet open with an explanation')
  same(lines()[0].querySelector('[data-inbound-quantity-key]').value, '5', 'Server failure must retain entered values')
  await click('提交审核', sheet())
  await waitList()
  const saved = await waitFor(() => button(newDocumentNo), 'The refreshed list must show the server-generated inbound number')
  assert(saved.closest('tr').textContent.includes('待审核'), 'The saved receipt must appear as pending review')
  same(createPayload.items.map(line => [Number(line.productId), line.receivedQty, line.batchNo, line.remark]),
    [[20, 5, 'B-20', '第一行备注']], 'Untouched placeholders must never reach the inbound payload')
  assert(!createPayload.documentNo && createPayload.status === 'draft' && !calls.some(call => call.url.endsWith('/audit')),
    'Submit must let the server number the pending draft without auditing')
  await openNew('finished-product')
  same(field('单据备注').value, '本地成品草稿', 'Saving the material form should not clear the finished draft')
  await enter(field('单据备注'), '不保留这次改动')
  let navigated = false
  const leave = router.push({ name: 'admin-stock-in' }).then(() => { navigated = true })
  const confirmation = await waitFor(() => document.querySelector('[role="alertdialog"]'), 'Leaving a dirty sheet must ask before discarding')
  assert(!navigated, 'The route must not leave before confirmation')
  await click('继续编辑', confirmation)
  await leave
  assert(sheet() && router.currentRoute.value.name === 'admin-stock-in-new', 'Continuing to edit must cancel the navigation')
  const discard = router.push({ name: 'admin-stock-in' })
  await click('放弃修改', await waitFor(() => document.querySelector('[role="alertdialog"]'), 'Dirty navigation must reopen confirmation'))
  await discard
  await waitList()
  result.checks.push('independent create drafts, one-line draft payload with remark, no audit, retry after failed submit, route-leave confirmation')

  await waitFor(() => button(draft.documentNo), 'The refreshed list must show the generated production draft')
  await click(draft.documentNo)
  await click('修改草稿', await waitFor(() => button('修改草稿')?.closest('[role="dialog"]') || (button('修改草稿') && document), 'Production draft detail must offer editing'))
  await waitFor(sheet, 'Existing production draft must open in the inline editor')
  assert(router.currentRoute.value.name === 'admin-stock-in-edit' && router.currentRoute.value.params.id === '91', 'Edit action must keep the existing ID in the URL')
  const sourceField = field('原材料出库来源')
  assert(sourceField?.readOnly && sourceField.value === draft.sourceMaterialOutboundNo, 'Generated draft must show its read-only origin number')
  assert(sheet().querySelector('.quality-toggle').getAttribute('aria-expanded') === 'true' && sheet().textContent.includes('report.pdf'), 'Existing quality details and attachments must be visible')
  same(lines().length, 6, 'Existing lines count toward the six-row minimum')
  await enter(field('单据备注'), '修改原单')
  await click('暂存草稿', sheet())
  await waitList()
  await router.push({ name: 'admin-stock-in-edit', params: { id: 92 } })
  await waitFor(sheet, 'Another production draft must open independently')
  same(field('单据备注').value, '另一张单', 'A session edit draft must not leak to another document ID')
  await router.push({ name: 'admin-stock-in' })
  await router.push({ name: 'admin-stock-in-edit', params: { id: 91 } })
  await waitFor(() => sheet() && field('单据备注')?.value === '修改原单', 'Matching edit draft must restore after fetching the authoritative record')
  await waitFor(() => button('提交审核', sheet())?.disabled === false, 'The edited document must finish loading before saving')
  await click('提交审核', sheet())
  await waitList()
  same([editPayload.id, editPayload.documentNo, editPayload.sourceMaterialOutboundId, editPayload.sourceMaterialOutboundNo, editPayload.status, editPayload.items.length],
    [91, draft.documentNo, 311, draft.sourceMaterialOutboundNo, 'draft', 1], 'Editing must update the same pending record and preserve its inbound source and number')
  assert(!calls.some(call => call.url.endsWith('/audit')), 'Editing must not audit any document')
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
  await selectProduct(0, '测试成品胶', 'fp-10', '外部成品')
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

  setPermissions(originalPermissions.slice(0, 1))
  await router.push({ name: 'admin-stock-in-edit', params: { id: 92 } })
  assert(router.currentRoute.value.name === 'admin-stock-in' && !sheet(), 'A user without edit permission must not open a direct edit URL')
  await router.push({ name: 'admin-stock-in-new', params: { type: 'raw-material' } })
  assert(router.currentRoute.value.name === 'admin-stock-in' && !sheet(), 'A user without create permission must not open a direct create URL')
  setPermissions(originalPermissions.slice(1))
  let deniedDestination
  const stopBeforeResolve = router.beforeResolve(to => { deniedDestination = to.path; return false })
  await router.push('/admin/STOCK/IN/new/raw-material')
  stopBeforeResolve()
  assert(deniedDestination === '/main', 'Create permission alone must not bypass the inventory entry permission via a case-insensitive route')
  result.checks.push('generated production draft source and existing quality data, same-ID update, edit draft isolation and direct-route guards')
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
