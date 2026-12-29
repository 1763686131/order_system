import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

// Run from the repository root: node tests/browser/material_display_stock_history.mjs
const root = fileURLToPath(new URL('../../', import.meta.url))
const browserPath = [
  process.env.CHROME_BIN,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/chromium'
].find(path => path && existsSync(path))
if (!browserPath) throw new Error('Set CHROME_BIN to an installed Chromium browser')

const html = `<!doctype html><html><head><meta charset="utf-8"></head><body>
<div id="app"></div><pre id="result">pending</pre><script type="module">
import { createApp, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import MaterialDisplay from '/src/views/front/MaterialDisplay.vue'
import UploadMaterialModal from '/src/components/front/UploadMaterialModal.vue'
import MaterialOutboundList from '/src/views/admin/products/MaterialOutboundList.vue'
import { useUserStore } from '/src/stores/user.js'
import request from '/src/api/request.js'

const result = { errors: [], checks: [] }
window.addEventListener('error', event => result.errors.push(event.message))
window.addEventListener('unhandledrejection', event => result.errors.push(String(event.reason)))
let materialEvents
window.EventSource = class extends EventTarget {
  constructor() { super(); materialEvents = this }
  close() {}
}
const assert = (condition, message) => { if (!condition) throw new Error(message) }
const pause = () => new Promise(resolve => setTimeout(resolve, 50))
const waitFor = async (read, message) => {
  for (let count = 0; count < 100; count++) {
    const value = read()
    if (value) return value
    await pause()
  }
  throw new Error(message)
}
const button = (text, root = document) => [...root.querySelectorAll('button')]
  .find(element => element.textContent.trim() === text && !element.disabled)
const setValue = async (element, value, event = 'input') => {
  element.value = value
  element.dispatchEvent(new Event(event, { bubbles: true }))
  await nextTick()
}
const item = (quantity, stockBefore, stockAfter, lineNo = 1) => ({
  productId: 1, productCode: 'M1', productName: 'Test material', unit: 'kg',
  quantity, stockBefore, stockAfter, lineNo
})
const record = (id, documentNo, status, items) => ({
  id, documentNo, status, documentDate: '2026-11-13',
  createdAt: '2026-11-13 08:00:00', warehouseId: 1, storeId: 1,
  totalQuantity: items.reduce((sum, row) => sum + row.quantity, 0), items
})
let recordData = [
  { ...record(1, 'HISTORY', 'reviewed', [item(20, 100, 80, 1), item(30, 80, 50, 2)]),
    finishedInboundId: 10, finishedInboundNo: 'RK10', finishedInboundStatus: 'draft', finishedInboundNeedsCompletion: true,
    finishedProductName: 'Legacy produced product', producedQuantity: 800 },
  { ...record(2, 'ZERO', 'posted', [item(100, 100, 0)]), finishedLinked: false },
  record(3, 'LEGACY', 'reviewed', [item(20, null, null)]),
  record(4, 'EMPTY-SNAPSHOT', 'reviewed', [item(20, '', '')]),
  { ...record(5, 'DRAFT-OLDER', 'draft', [{ ...item(10), remark: '蓝色批次' }]), source: 'touch', remark: '白管', touchProducedQuantity: 25.5 },
  { ...record(6, 'DRAFT-NEWER', 'draft', [item(15)]), source: 'touch', touchProducedQuantity: 5.25 }
]
let liveStock = 500
let failStock = false
let adminPayload, editPayload, touchEditPayload
const touchPayloads = []
const auditPayloads = []
const settings = {
  configured: true, defaultStoreId: 1, defaultWarehouseId: 1, defaultProductId: 1,
  stores: [{ id: 1, name: '材料门店' }, { id: 2, name: '其他门店' }],
  warehouses: [{ id: 1, storeId: 1, name: '原料仓' }],
  products: [{ id: 1, name: 'Test material', code: 'M1', unit: 'kg', currentStock: 500 }],
  allowedProductIds: [1], remarkTags: ['白管']
}
request.defaults.adapter = async config => {
  let data
  const payload = () => typeof config.data === 'string' ? JSON.parse(config.data) : config.data
  if (config.url === '/health') data = { serverDate: '2026-11-13' }
  else if (config.url === '/material-outbounds' && config.method === 'post') {
    const touchPayload = payload()
    touchPayloads.push(touchPayload)
    data = { materialOutbound: record(40, 'TOUCH', 'draft', [item(touchPayload.quantity)]) }
  } else if (config.url === '/material-outbounds') data = recordData
  else if (config.url === '/material-outbounds/admin') {
    adminPayload = payload()
    data = { materialOutbound: record(41, 'ADMIN-NEW', 'draft', [item(adminPayload.quantity)]) }
  } else if (config.url === '/material-outbounds/42' && config.method === 'put') {
    editPayload = payload()
    data = { materialOutbound: recordData.find(row => row.id === 42) }
  } else if (config.url === '/material-outbounds/44' && config.method === 'put') {
    touchEditPayload = payload()
    recordData = recordData.map(row => row.id === 44 ? { ...row, touchProducedQuantity: touchEditPayload.producedQuantity } : row)
    data = { materialOutbound: recordData.find(row => row.id === 44) }
  } else if (config.url.endsWith('/audit')) {
    const id = Number(config.url.split('/').at(-2))
    const body = payload()
    auditPayloads.push(body)
    recordData = recordData.map(row => row.id === id ? {
      ...row, status: 'reviewed', finishedLinked: body.finishedLinked,
      ...(body.finishedLinked ? {
        finishedInboundId: 51, finishedInboundNo: 'RK00051', finishedInboundStatus: 'draft', finishedInboundNeedsCompletion: true
      } : {})
    } : row)
    data = { materialOutbound: recordData.find(row => row.id === id) }
  } else if (config.url === '/stores') data = settings.stores
  else if (config.url === '/warehouses') data = settings.warehouses
  else if (config.url === '/products/units/measurements') data = []
  else if (config.url === '/stock-balances') {
    if (failStock) throw new Error('Simulated stock service failure')
    data = [
      { productId: 1, warehouseId: 1, storeId: 1, productType: 'raw-material', quantity: liveStock },
      { productId: 1, warehouseId: 2, storeId: 1, productType: 'raw-material', quantity: 9999 }
    ]
  } else if (config.url === '/material-outbound-settings') data = settings
  else throw new Error('Unexpected request: ' + config.url)
  return { data, status: 200, statusText: 'OK', headers: {}, config }
}
let app
let display
const mount = async () => {
  app = createApp(MaterialDisplay)
  app.config.errorHandler = error => result.errors.push(String(error.stack || error))
  display = app.mount('#app')
  for (let count = 0; count < 100 && !document.querySelector('.material-card'); count++) await pause()
  await nextTick()
}
const card = documentNo => [...document.querySelectorAll('.material-card')].find(element =>
  element.querySelector('.card-document-no').textContent.trim() === documentNo
)
const balance = documentNo => card(documentNo).querySelector('.stock-balance strong').firstChild.textContent.trim()
const refresh = async () => { await display.refresh(); await nextTick() }
const assertHistory = () => {
  assert(balance('HISTORY-01') === '80' && balance('HISTORY-02') === '50', 'Each reviewed line must show its own historical balance')
  assert(balance('ZERO') === '0', 'A saved zero must remain a known historical balance')
  assert(balance('LEGACY') === '-' && balance('EMPTY-SNAPSHOT') === '-', 'Missing historical snapshots must never fall back to live stock or zero')
  assert(card('LEGACY').textContent.includes('历史库存未记录'), 'Old records must explain why their historical balance is unknown')
  assert(card('HISTORY-01').textContent.includes('100 - 20 = 80'), 'Reviewed calculations must use the saved pre-audit stock')
  assert(card('HISTORY-01').querySelector('.stock-balance .column-label').textContent === '审核后剩余库存', 'Reviewed balances must identify the time of the balance')
}
try {
  await mount()
  assertHistory()
  assert(card('HISTORY-01').textContent.includes('成品单待补齐') && card('HISTORY-01').textContent.includes('RK10'), 'Touch list shows only the linked receipt progress and number')
  assert(!card('HISTORY-01').textContent.includes('Legacy produced product') && !card('HISTORY-01').textContent.includes('800'), 'Touch list does not mistake legacy declarations for received inventory')
  assert(card('ZERO').textContent.includes('仅原料出库'), 'An unlinked reviewed document shows raw-only progress')
  assert(card('DRAFT-OLDER').querySelector('.raw-remark').textContent.trim() === '白管、蓝色批次｜成品数量：25.5 kg', 'Touch records preserve header and line remarks with the declared output quantity')
  assert(card('DRAFT-NEWER').querySelector('.raw-remark').textContent.trim() === '成品数量：5.25 kg', 'A blank ordinary remark still shows the declared output quantity')
  recordData = recordData.map(row => row.id === 1 ? { ...row, finishedInboundNeedsCompletion: false } : row)
  materialEvents.dispatchEvent(new Event('material-outbound-change'))
  await waitFor(() => card('HISTORY-01').textContent.includes('成品单待审核'), 'Realtime events show when the finished receipt is ready for audit')
  recordData = recordData.map(row => row.id === 1 ? { ...row, finishedInboundStatus: 'reviewed' } : row)
  materialEvents.dispatchEvent(new Event('material-outbound-change'))
  await waitFor(() => card('HISTORY-01').textContent.includes('成品入库已审核'), 'Realtime events show when the finished receipt has been audited')
  assert(balance('DRAFT-NEWER') === '485' && balance('DRAFT-OLDER') === '475', 'Draft balances must still use live stock and pending deductions')
  liveStock = 750
  await refresh()
  assertHistory()
  assert(balance('DRAFT-NEWER') === '735' && balance('DRAFT-OLDER') === '725', 'Only draft estimates must change when stock changes')
  app.unmount()
  await mount()
  assertHistory()
  failStock = true
  await refresh()
  assertHistory()
  assert(balance('DRAFT-NEWER') === '-', 'Draft estimates must be unknown when live stock is unavailable')
  failStock = false
  recordData = recordData.map(row => row.documentNo === 'HISTORY'
    ? { ...row, status: 'draft', items: row.items.map(value => ({ ...value, stockBefore: null, stockAfter: null })) }
    : row)
  await refresh()
  assert(card('HISTORY-01').querySelector('.stock-balance .column-label').textContent === '预计剩余库存', 'Reversed records must return to live estimates')
  assert(balance('HISTORY-01') === '705', 'Reversed lines must deduct from the current stock estimate')
  recordData = recordData.map(row => row.documentNo === 'HISTORY'
    ? { ...row, status: 'reviewed', items: [item(20, 750, 730, 1), item(30, 730, 700, 2)] }
    : row)
  await refresh()
  assert(balance('HISTORY-01') === '730' && balance('HISTORY-02') === '700', 'Re-audited lines must use their new snapshots')
  recordData = recordData.filter(row => row.documentNo === 'HISTORY')
  liveStock = 900
  await refresh()
  assert(balance('HISTORY-01') === '730' && balance('HISTORY-02') === '700', 'Historical balances must not depend on other visible records or current stock')
  app.unmount()
  app = createApp(UploadMaterialModal)
  app.config.errorHandler = error => result.errors.push(String(error.stack || error))
  app.mount('#app')
  window.dispatchEvent(new CustomEvent('open-upload-material-modal'))
  const touch = await waitFor(() => document.querySelector('#materialInputUse'), 'Touch raw form opens')
  const touchModal = touch.closest('.material-modal')
  const produced = touchModal.querySelector('#materialInputProduct')
  const press = key => button(key, touchModal).click()
  assert(produced.readOnly && produced.getAttribute('aria-required') === 'true', 'The finished quantity is required and uses the touch keypad')
  press('2')
  const submitTouch = button('提交待审核草稿', touchModal)
  submitTouch.click()
  await waitFor(() => touchModal.querySelector('.submit-error')?.textContent.includes('成品数量'), 'The touch form rejects a missing finished quantity')
  assert(touchPayloads.length === 0 && produced.classList.contains('active'), 'Missing quantity switches the touch keypad without submitting')
  press('0')
  submitTouch.click()
  await nextTick()
  assert(touchPayloads.length === 0 && produced.value === '0', 'The touch form rejects a zero finished quantity')
  press('清空重输')
  press('2')
  press('5')
  press('.')
  press('5')
  touch.click()
  press('3')
  await nextTick()
  assert(touch.value === '23' && produced.value === '25.5', 'The shared keypad keeps raw quantity and declared output separate')
  submitTouch.click()
  await waitFor(() => touchPayloads.length === 1, 'Touch issue posts a positive decimal quantity')
  assert(touchPayloads[0].quantity === 23 && touchPayloads[0].producedQuantity === 25.5
    && touchPayloads[0].remark === '' && !('finishedLinked' in touchPayloads[0]), 'The touch payload has the required quantity and keeps the ordinary remark optional')
  await waitFor(() => button('我知道了'), 'Touch success shows the submitted quantities')
  assert(document.querySelector('.success-modal').textContent.includes('成品数量：25.5 kg'), 'Confirmation includes the declared output quantity')
  button('我知道了').click()
  window.dispatchEvent(new CustomEvent('open-upload-material-modal'))
  const reopenedTouch = await waitFor(() => document.querySelector('#materialInputUse'), 'Touch form reopens')
  const reopenedModal = reopenedTouch.closest('.material-modal')
  const reopenedProduced = reopenedModal.querySelector('#materialInputProduct')
  assert(reopenedTouch.value === '' && reopenedProduced.value === '' && reopenedTouch.classList.contains('active'), 'Reopening resets both inputs and returns the keypad to the raw quantity')
  button('2', reopenedModal).click()
  reopenedProduced.click()
  button('1', reopenedModal).click()
  button('白管', reopenedModal).click()
  button('提交待审核草稿', reopenedModal).click()
  await waitFor(() => touchPayloads.length === 2, 'Touch issue posts a tagged remark')
  assert(touchPayloads[1].remark === '白管' && touchPayloads[1].producedQuantity === 1, 'Common tags are sent without appending the numeric quantity to the free-text remark')
  app.unmount()
  const raw = { ...item(20, null, null), id: 420 }
  recordData = [
    { ...record(42, 'ADMIN-REVERSE', 'draft', [raw]), primaryItem: raw, hasFinishedInbound: true, finishedLinked: true,
      finishedInboundId: 51, finishedInboundNo: 'RK00051', finishedInboundStatus: 'cancelled', finishedProductName: 'Legacy', producedQuantity: 3 },
    { ...record(43, 'ADMIN-RAW-ONLY', 'draft', [item(5)]), primaryItem: item(5), finishedLinked: false },
    { ...record(44, 'TOUCH-LEGACY', 'draft', [{ ...raw, id: 440 }]),
      source: 'touch', primaryItem: { ...raw, id: 440 }, touchProducedQuantity: null, remark: '白管' }
  ]
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { name: 'admin-inventory-material-outbounds', path: '/outbound', component: MaterialOutboundList },
    { name: 'admin-stock-in', path: '/inbound', component: { template: '<div>Inbound</div>' } }
  ] })
  await router.push('/outbound')
  const pinia = createPinia()
  app = createApp(MaterialOutboundList).use(pinia).use(router)
  app.config.errorHandler = error => result.errors.push(String(error.stack || error))
  const userStore = useUserStore(pinia)
  userStore.setUser({ id: 7, username: 'operator', canAccessAdmin: true, permissions: [
    'admin.inventory.material_outbound.create', 'admin.inventory.material_outbound.edit', 'admin.inventory.material_outbound.audit', 'admin.route.inventory.stock_in'
  ] })
  app.mount('#app')
  await waitFor(() => button('ADMIN-REVERSE'), 'Admin outbound list loads')
  button('录入出库单').click()
  const outboundForm = await waitFor(() => document.querySelector('.material-edit-form .products-table'), 'Admin raw form opens')
  const form = outboundForm.closest('form')
  const producedEditor = 'input[aria-label="成品数量（kg）"]'
  assert(!form.querySelector('[aria-label="成品商品"]') && !form.querySelector('[aria-label="入库仓库"]')
    && !form.querySelector(producedEditor), 'Admin create contains no finished product, quantity or warehouse fields')
  await setValue(form.querySelector('[aria-label="门店"]'), 1, 'change')
  await setValue(form.querySelector('[aria-label="出库仓库"]'), 1, 'change')
  form.querySelector('[aria-label="原材料商品"]').focus()
  const candidate = await waitFor(() => form.querySelector('.picker-options button'), 'Raw product picker populates')
  candidate.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }))
  await nextTick()
  await setValue(form.querySelector('[aria-label="出库数量"]'), 25)
  form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
  await waitFor(() => adminPayload, 'Admin issue posts a raw payload')
  assert(adminPayload.items[0].quantity === 25 && !Object.keys(adminPayload).some(key => /finished|produced/i.test(key)), 'Admin create does not send completion information')
  await waitFor(() => document.querySelector('.detail-modal'), 'Admin create returns to detail')
  button('关闭', document.querySelector('.detail-modal')).click()
  await nextTick()
  button('ADMIN-REVERSE').click()
  await nextTick()
  button('修改', document.querySelector('.detail-modal')).click()
  const locked = await waitFor(() => document.querySelector('.material-edit-form [aria-label="门店"]'), 'Historical outbound opens editor')
  assert(locked.disabled, 'The original store is locked when a finished receipt has been linked')
  assert(!locked.closest('form').querySelector(producedEditor), 'Only a touch-source draft can change its declared finished quantity')
  locked.closest('form').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
  await waitFor(() => editPayload, 'Admin edits only raw data')
  assert(editPayload.items[0].id === 420 && !Object.keys(editPayload.items[0]).some(key => /finished|produced/i.test(key)), 'Edits retain the raw line id without sending finished fields')
  for (const [name, linked] of [['ADMIN-REVERSE', true], ['ADMIN-RAW-ONLY', false]]) {
    const detail = await waitFor(() => document.querySelector('.detail-modal'), 'Admin detail returns after edit/audit')
    if (!detail.textContent.includes(name)) {
      button('关闭', detail).click()
      await nextTick()
      button(name).click()
      await nextTick()
    }
    button('审核并扣减库存', document.querySelector('.detail-modal')).click()
    const selection = await waitFor(() => document.querySelector('.audit-choice input:checked'), 'Audit asks for the linked/raw-only choice')
    assert(selection.closest('label').textContent.includes(linked ? '生成成品待补齐单' : '仅原料出库'), 'Audit preserves the preselected branch')
    const range = document.querySelector('.audit-slide-input')
    await setValue(range, '100', 'input')
    range.dispatchEvent(new Event('change', { bubbles: true }))
    await waitFor(() => document.querySelector('.detail-modal').textContent.includes(linked ? '成品单待补齐' : '仅原料出库')
      && !document.querySelector('.audit-choice'), 'Audit completes without any finished lines')
  }
  assert(auditPayloads.length === 2 && auditPayloads.every((payload, index) =>
    Object.keys(payload).length === 1 && payload.finishedLinked === (index === 0)), 'Audit sends only the approved branch choices')
  button('关闭', document.querySelector('.detail-modal')).click()
  await nextTick()
  button('ADMIN-REVERSE').click()
  await nextTick()
  const receiptLink = document.querySelector('.detail-modal .inbound-record-link')
  assert(receiptLink?.getAttribute('href') === '/inbound?documentId=51', 'Authorized users can open the linked receipt by id')
  userStore.permissions = userStore.permissions.filter(perm => perm !== 'admin.route.inventory.stock_in')
  await nextTick()
  assert(!document.querySelector('.detail-modal .inbound-record-link') && document.querySelector('.detail-modal').textContent.includes('RK00051'), 'Outbound-only users see the receipt number without an inbound navigation link')
  button('关闭', document.querySelector('.detail-modal')).click()
  await nextTick()
  button('TOUCH-LEGACY').click()
  const legacyDetail = await waitFor(() => document.querySelector('.detail-modal'), 'Legacy touch draft opens in the outbound list')
  const legacyAudit = [...legacyDetail.querySelectorAll('button')].find(candidate => candidate.textContent.trim() === '审核并扣减库存')
  assert(legacyAudit?.disabled && legacyDetail.textContent.includes('补录'), 'Legacy touch drafts missing a declared quantity cannot be audited')
  const permissionsWithEdit = userStore.permissions.slice()
  userStore.permissions = permissionsWithEdit.filter(perm => perm !== 'admin.inventory.material_outbound.edit')
  await nextTick()
  assert(!button('修改', legacyDetail) && legacyDetail.textContent.includes('请联系有权修改草稿的人员'), 'Audit-only users cannot fill in the quantity')
  userStore.permissions = permissionsWithEdit
  await nextTick()
  button('修改', legacyDetail).click()
  const legacyQuantity = await waitFor(() => document.querySelector('.material-edit-form ' + producedEditor), 'Outbound draft editor has a finished quantity input')
  assert(legacyQuantity.value === '' && !legacyQuantity.readOnly, 'Missing quantity can be entered by an editor')
  const legacyForm = legacyQuantity.closest('form')
  const submitLegacy = () => legacyForm.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
  await setValue(legacyQuantity, '0')
  submitLegacy()
  await waitFor(() => legacyForm.textContent.includes('请填写大于 0 的成品数量'), 'Legacy draft form rejects an invalid quantity')
  assert(!touchEditPayload, 'Invalid legacy draft is not submitted')
  await setValue(legacyQuantity, '6.25')
  submitLegacy()
  await waitFor(() => touchEditPayload, 'Authorized draft editor sends the declared quantity')
  assert(touchEditPayload.producedQuantity === 6.25 && touchEditPayload.remark === '白管', 'Draft supplementation sends a separate numeric quantity')
  await waitFor(() => document.querySelector('.detail-modal')?.textContent.includes('白管｜成品数量：6.25 kg')
    && button('审核并扣减库存', document.querySelector('.detail-modal')), 'Supplemented draft shows the remark and allows ordinary review')
  assert(result.errors.length === 0, 'Rendering and refresh must not report runtime errors')
  result.checks = ['per-line snapshots', 'zero balance', 'missing legacy history', 'live draft estimates', 'stock changes', 'remount', 'live stock unavailable', 'reverse and re-audit', 'filtered history', 'read-only finished receipt progress', 'live receipt progress', 'touch output quantity keypad, validation and remarks', 'admin raw-only create and edit', 'locked source store', 'both outbound audit branches', 'permission-gated receipt link', 'legacy touch draft quantity supplementation and permissions']
  result.pass = true
} catch (error) {
  result.errors.push(String(error.stack || error))
  result.pass = false
}
document.querySelector('#result').textContent = JSON.stringify(result)
app?.unmount()
</script></body></html>`

const profile = await mkdtemp(join(tmpdir(), 'material-stock-history-'))
const server = await createServer({
  root,
  server: { host: '127.0.0.1', port: 0, open: false },
  plugins: [{
    name: 'material-stock-history-check',
    configureServer(server) {
      server.middlewares.use('/__material-stock-history-check', async (req, res, next) => {
        try {
          res.setHeader('Content-Type', 'text/html; charset=utf-8')
          res.end(await server.transformIndexHtml('/__material-stock-history-check', html))
        } catch (error) { next(error) }
      })
    }
  }]
})
try {
  await server.listen()
  const port = server.httpServer.address().port
  const child = spawn(browserPath, [
    '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--disable-extensions',
    '--user-data-dir=' + profile, '--window-size=1600,900', '--remote-debugging-port=0',
    'http://127.0.0.1:' + port + '/__material-stock-history-check'
  ], { windowsHide: true })
  let stderr = ''
  child.stderr.on('data', data => { stderr += data })
  const closed = new Promise((resolve, reject) => { child.once('error', reject); child.once('close', resolve) })
  let socket
  try {
    let debugPort
    for (let index = 0; index < 100 && !debugPort; index++) {
      try { debugPort = Number((await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0]) }
      catch { await new Promise(resolve => setTimeout(resolve, 100)) }
    }
    if (!debugPort) throw new Error('Chrome failed to start: ' + stderr.slice(-2000))
    const targets = await (await fetch('http://127.0.0.1:' + debugPort + '/json/list')).json()
    socket = new WebSocket(targets.find(target => target.type === 'page').webSocketDebuggerUrl)
    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error('Chrome DevTools connection timed out')), 10000)
      socket.addEventListener('open', () => { clearTimeout(timer); resolve() }, { once: true })
      socket.addEventListener('error', error => { clearTimeout(timer); reject(error) }, { once: true })
    })
    let nextId = 0
    const send = (method, params = {}) => new Promise((resolve, reject) => {
      const id = ++nextId
      const timer = setTimeout(() => {
        socket.removeEventListener('message', receive)
        reject(new Error('Chrome command timed out: ' + method))
      }, 10000)
      const receive = event => {
        const response = JSON.parse(event.data)
        if (response.id !== id) return
        clearTimeout(timer)
        socket.removeEventListener('message', receive)
        if (response.error) reject(new Error(JSON.stringify(response.error)))
        else resolve(response.result)
      }
      socket.addEventListener('message', receive)
      socket.send(JSON.stringify({ id, method, params }))
    })
    let result
    for (let index = 0; index < 200; index++) {
      const response = await send('Runtime.evaluate', {
        expression: 'document.querySelector("#result")?.textContent', returnByValue: true
      })
      result = response.result?.value
      if (result && result !== 'pending') break
      await new Promise(resolve => setTimeout(resolve, 100))
    }
    console.log('material-stock-history: ' + (result || stderr.slice(-2000)))
    if (!result || result === 'pending' || !JSON.parse(result).pass) process.exitCode = 1
    await send('Browser.close')
  } finally {
    socket?.close()
    if (child.exitCode === null) child.kill()
    await closed
  }
} finally {
  await server.close()
  if (!resolve(profile).toLowerCase().startsWith((resolve(tmpdir()) + sep).toLowerCase())) {
    throw new Error('Refusing cleanup outside the temp directory')
  }
  await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
