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
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import MaterialDisplay from '/src/views/front/MaterialDisplay.vue'
import UploadMaterialModal from '/src/components/front/UploadMaterialModal.vue'
import MaterialOutboundList from '/src/views/admin/products/MaterialOutboundList.vue'
import MaterialOutboundEntry from '/src/views/admin/inventory/MaterialOutboundEntry.vue'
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
const adminDetailReads = []
const settings = {
  configured: true, defaultStoreId: 1, defaultWarehouseId: 1, defaultProductId: 1,
  stores: [{ id: 1, name: '材料门店' }, { id: 2, name: '其他门店' }],
  warehouses: [{ id: 1, storeId: 1, name: '原料仓' }],
  products: [{ id: 1, name: 'Test material', code: 'M1', unit: 'kg', currentStock: 500 }],
  allowedProductIds: [1], remarkTags: ['白管']
}
const catalog = [
  { ...settings.products[0], attributeStockMerged: false },
  { id: 2, name: 'Catalog-only raw material', code: 'M2', specification: 'MODEL-C', unit: 'kg', storeIds: [1],
    attributeStockMerged: false, enableAttributes: true,
    attributeCombinations: [{ id: 21, name: '白色' }, { id: 22, name: '蓝色' }] },
  { id: 3, name: 'Other-store raw material', code: 'M3', storeIds: [2], attributeStockMerged: false }
]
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
    const rawLine = { ...item(adminPayload.quantity), id: 410, productId: 2, productCode: 'M2', productName: catalog[1].name }
    const created = { ...record(41, 'ADMIN-NEW', 'draft', [rawLine]), source: 'admin', primaryItem: rawLine, remark: adminPayload.remark }
    recordData = [...recordData, created]
    data = { materialOutbound: created }
  } else if (config.url === '/material-outbounds/42' && config.method === 'put') {
    editPayload = payload()
    recordData = recordData.map(row => row.id === 42 ? { ...row, documentDate: editPayload.documentDate } : row)
    data = { materialOutbound: recordData.find(row => row.id === 42) }
  } else if (config.url === '/material-outbounds/44' && config.method === 'put') {
    touchEditPayload = payload()
    recordData = recordData.map(row => row.id === 44 ? { ...row, touchProducedQuantity: touchEditPayload.producedQuantity } : row)
    data = { materialOutbound: recordData.find(row => row.id === 44) }
  } else if (config.url.startsWith('/material-outbounds/') && config.method === 'get') {
    const id = Number(config.url.split('/').at(-1))
    adminDetailReads.push({ id, view: config.params?.view })
    data = recordData.find(row => row.id === id)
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
  else if (config.url === '/warehouses') data = [...settings.warehouses, { id: 2, storeId: 1, name: '备用原料仓' }]
  else if (config.url === '/products/units/measurements') data = []
  else if (config.url === '/raw-material-products') data = catalog
  else if (config.url === '/stock-balances') {
    if (failStock) throw new Error('Simulated stock service failure')
    data = [
      { productId: 1, warehouseId: 1, storeId: 1, productType: 'raw-material', quantity: liveStock },
      { productId: 1, warehouseId: 2, storeId: 1, productType: 'raw-material', quantity: 9999 },
      { productId: 2, variantId: 21, warehouseId: 1, storeId: 1, productType: 'raw-material', quantity: 40 },
      { productId: 2, variantId: 22, warehouseId: 1, storeId: 1, productType: 'raw-material', quantity: 70 },
      { productId: 2, variantId: 22, warehouseId: 2, storeId: 1, productType: 'raw-material', quantity: 90 }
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
  const listPath = '/admin/inventory/material-outbounds'
  const inboundPath = '/admin/inventory/finished-product-inbounds'
  const router = createRouter({ history: createMemoryHistory(), routes: [
    { name: 'admin-inventory-material-outbounds', path: listPath, component: MaterialOutboundList },
    { name: 'admin-inventory-material-outbound-new', path: listPath + '/new', component: MaterialOutboundEntry, props: { mode: 'create' } },
    { name: 'admin-inventory-material-outbound-edit', path: listPath + '/:id/edit', component: MaterialOutboundEntry,
      props: route => ({ mode: 'edit', id: route.params.id }) },
    { name: 'admin-inventory-finished-product-inbounds', path: inboundPath, component: { template: '<div>产成品入库</div>' } }
  ] })
  await router.push(listPath)
  const pinia = createPinia()
  app = createApp(RouterView).use(pinia).use(router)
  app.config.errorHandler = error => result.errors.push(String(error.stack || error))
  const userStore = useUserStore(pinia)
  userStore.setUser({ id: 7, username: 'operator', canAccessAdmin: true, allStores: true, allWarehouses: true, permissions: [
    'admin.route.inventory.material_outbounds',
    'admin.inventory.material_outbound.create', 'admin.inventory.material_outbound.edit', 'admin.inventory.material_outbound.audit', 'admin.route.inventory.stock_in'
  ] })
  app.mount('#app')
  const findEditor = saveText => {
    const form = document.querySelector('form.inventory-document-editor.material-outbound-editor')
    return form && button(saveText, form) ? form : null
  }
  const openCreate = async () => {
    const create = await waitFor(() => button('录入出库单'), 'Admin outbound list loads')
    create.click()
    return waitFor(() => findEditor('保存出库草稿'), 'Admin raw form opens')
  }
  const abandonedForm = await openCreate()
  await setValue(abandonedForm.querySelector('[aria-label="门店"]'), 1, 'change')
  button('取消录入', abandonedForm).click()
  const footerDiscard = await waitFor(() => abandonedForm.querySelector('dialog[open]'), 'Cancel warns about unsaved changes')
  button('继续编辑', footerDiscard).click()
  await nextTick()
  const closeEntry = abandonedForm.querySelector('.inventory-editor-header [aria-label="关闭出库单"]')
  assert(closeEntry && !closeEntry.disabled, 'The shared header has an accessible close action')
  closeEntry.click()
  const discard = await waitFor(() => abandonedForm.querySelector('dialog[open]'), 'Closing the header warns about unsaved changes')
  button('放弃修改', discard).click()
  await waitFor(() => router.currentRoute.value.path === listPath, 'Discard returns to the outbound list')
  const form = await openCreate()
  assert(router.currentRoute.value.path === listPath + '/new' && form.closest('#app')
    && !form.closest('[aria-modal="true"]') && !document.querySelector('.detail-modal'), 'Create is a standalone inline editor')
  assert(form.querySelector('.inventory-editor-header h1')?.textContent.trim() === '新建出库单'
    && form.querySelector('.inventory-editor-fields')?.contains(form.querySelector('[aria-label="门店"]'))
    && form.querySelector('.inventory-editor-footer')?.contains(button('保存出库草稿', form)), 'Create uses the shared document heading, fields and action footer')
  const rows = () => [...form.querySelectorAll('tbody tr')]
  const selectedRow = index => form.querySelector('input[aria-label="选择第 ' + index + ' 行"]')
  const selectAll = form.querySelector('input[aria-label="选择全部出库行"]')
  const totalText = selector => form.querySelector('tfoot ' + selector)?.textContent.replace(/\\s+/g, '')
  assert(rows().length === 6 && rows().every(line => line.matches('.row-pristine')
    && line.querySelector('[data-outbound-product-key]') && line.querySelector('[data-outbound-quantity-key]')?.value === ''),
    'A new outbound presents six empty, usable detail rows')
  assert(selectAll?.disabled && rows().every((_, index) => selectedRow(index + 1)?.disabled)
    && totalText('th') === '合计已录入0行' && totalText('.quantity-total') === '0',
    'Empty detail rows cannot be selected and are not counted in the table total')
  const producedEditor = 'input[aria-label="成品数量（kg）"]'
  assert(!form.querySelector('[aria-label="成品商品"]') && !form.querySelector('[aria-label="入库仓库"]')
    && !form.querySelector(producedEditor), 'Admin create contains no finished product, quantity or warehouse fields')
  await setValue(form.querySelector('[aria-label="门店"]'), 1, 'change')
  await setValue(form.querySelector('[aria-label="出库仓库"]'), 1, 'change')
  button('保存出库草稿', form).click()
  const emptySummary = await waitFor(() => form.querySelector('#outbound-validation-title')?.closest('[role="alert"]'),
    'Saving the empty grid opens the validation summary')
  assert(emptySummary.textContent.includes('请添加至少一条原材料') && document.activeElement === emptySummary && !adminPayload,
    'Six empty detail rows still need a product, and validation blocks the draft request')
  const pendingNavigation = router.push(inboundPath)
  const navigationWarning = await waitFor(() => form.querySelector('dialog[open]'), 'Navigation warns about unsaved changes')
  button('继续编辑', navigationWarning).click()
  await pendingNavigation
  assert(router.currentRoute.value.path === listPath + '/new' && !adminPayload
    && form.querySelector('[aria-label="出库仓库"]').value === '1', 'Continuing editing keeps the selected location')
  const trigger = form.querySelector('[data-outbound-product-key]')
  assert(trigger.textContent.trim() === '' && trigger.querySelector('svg[aria-hidden="true"]')
    && trigger.getAttribute('aria-label') === '第 1 行选择原材料', 'A blank row keeps an accessible search icon without placeholder text')
  trigger.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true }))
  const search = await waitFor(() => document.querySelector('.inventory-document-picker [aria-label="搜索商品"]'), 'Raw product picker opens via keyboard')
  const picker = search.closest('.inventory-document-picker')
  assert(picker.textContent.includes('Catalog-only raw material') && !picker.textContent.includes('Other-store raw material'), 'Admin picker uses the full catalog scoped to the chosen store')
  await setValue(search, 'MODEL-C')
  assert(picker.querySelectorAll('[data-picker-option]').length === 1, 'Raw product picker searches by model code')
  search.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
  await nextTick()
  const row = trigger.closest('tr')
  const variant = row.querySelector('[aria-label$="原材料属性"]')
  const stockCell = row.querySelector('.stock-value')
  assert(variant.value === '21' && stockCell.textContent.trim() === '40', 'Raw picker shows stock for the selected default attribute')
  await setValue(variant, 22, 'change')
  assert(stockCell.textContent.trim() === '70', 'Changing material attribute updates raw stock')
  const warehouse = form.querySelector('[aria-label="出库仓库"]')
  await setValue(warehouse, 2, 'change')
  assert(stockCell.textContent.trim() === '90' && row.textContent.includes('备用原料仓')
    && form.querySelectorAll('[aria-label="出库仓库"]').length === 1, 'The one document warehouse controls every detail row')
  const initialRows = form.querySelectorAll('tbody tr').length
  row.querySelector('[aria-label="在第 1 行下方插入"]').click()
  await nextTick()
  assert(form.querySelectorAll('tbody tr').length === initialRows + 1, 'The shared row action inserts below the current raw line')
  form.querySelector('[aria-label="删除第 2 行"]').click()
  await nextTick()
  assert(form.querySelectorAll('tbody tr').length === initialRows, 'Inserted blank row can be removed')
  await setValue(row.querySelector('[aria-label$="出库数量"]'), 25)
  await setValue(row.querySelector('[aria-label$="原材料行备注"]'), '蓝色批次')
  const secondRow = rows()[1]
  secondRow.querySelector('[data-outbound-product-key]').click()
  const secondProduct = await waitFor(() => [...document.querySelectorAll('.inventory-document-picker [data-picker-option]')]
    .find(option => option.textContent.includes('Test material')), 'A second placeholder can pick a raw material')
  secondProduct.click()
  await nextTick()
  await setValue(secondRow.querySelector('[data-outbound-quantity-key]'), 5)
  assert(totalText('th small') === '已录入2行' && totalText('.quantity-total') === '30kg',
    'The table footer counts and totals populated rows by unit')
  selectedRow(1).click()
  await nextTick()
  assert(selectAll.indeterminate && button('批量删除（1）', form), 'Selecting one filled row enables contextual bulk actions')
  selectAll.click()
  await nextTick()
  assert(selectedRow(1).checked && selectedRow(2).checked && selectedRow(3).disabled && !selectedRow(3).checked
    && button('批量删除（2）', form), 'Select all includes only filled rows')
  selectAll.click()
  await nextTick()
  assert(!selectedRow(1).checked && !selectedRow(2).checked && !button('批量删除（2）', form), 'Clearing the selection removes the bulk action')
  selectedRow(2).click()
  await nextTick()
  button('批量删除（1）', form).click()
  await nextTick()
  assert(rows().length === 6 && rows()[0] === row && rows()[1].matches('.row-pristine')
    && totalText('th small') === '已录入1行' && totalText('.quantity-total') === '25kg',
    'Bulk deletion keeps the other item and replenishes the six-row grid')
  await setValue(form.querySelector('[aria-label="单据日期"]'), '2026-11-16')
  await setValue(form.querySelector('input[placeholder="可选填"]'), '原料出库备注')
  button('保存出库草稿', form).click()
  await waitFor(() => adminPayload, 'Admin issue posts a raw payload')
  assert(adminPayload.items.length === 1 && adminPayload.items[0].quantity === 25 && adminPayload.items[0].variantId === 22
    && adminPayload.items[0].remark === '蓝色批次' && adminPayload.warehouseId === 2 && adminPayload.remark === '原料出库备注'
    && adminPayload.documentDate === '2026-11-16' && adminPayload.source === 'admin'
    && !Object.keys(adminPayload).some(key => /finished|produced/i.test(key)), 'Admin create keeps the raw lines, location, notes and date without completion information')
  await waitFor(() => document.querySelector('.detail-modal')?.textContent.includes('ADMIN-NEW'), 'Admin create returns to the saved draft detail')
  assert(router.currentRoute.value.path === listPath && !document.querySelector('dialog[open]') && auditPayloads.length === 0, 'Successful save returns without a confirmation or audit')
  button('关闭', document.querySelector('.detail-modal')).click()
  await nextTick()
  button('ADMIN-REVERSE').click()
  await nextTick()
  button('修改', document.querySelector('.detail-modal')).click()
  const editForm = await waitFor(() => findEditor('保存修改'), 'Historical outbound opens editor')
  const locked = editForm.querySelector('[aria-label="门店"]')
  assert(router.currentRoute.value.path === listPath + '/42/edit' && !document.querySelector('.detail-modal')
    && adminDetailReads.at(-1)?.id === 42 && adminDetailReads.at(-1)?.view === 'admin', 'Edit opens an inline page with the fetched draft')
  assert(locked.disabled && locked.value === '1', 'The original store is locked when a finished receipt has been linked')
  assert(editForm.querySelector('[aria-label="单据日期"]').value === '2026-11-13'
    && editForm.querySelector('[aria-label$="出库数量"]').value === '20', 'The editor preloads the draft date and raw quantity')
  assert(!editForm.querySelector(producedEditor), 'Only a touch-source draft can change its declared finished quantity')
  await setValue(editForm.querySelector('[aria-label="单据日期"]'), '2026-11-17')
  button('保存修改', editForm).click()
  await waitFor(() => editPayload, 'Admin edits only raw data')
  assert(editPayload.items[0].id === 420 && editPayload.documentDate === '2026-11-17'
    && !Object.keys(editPayload.items[0]).some(key => /finished|produced/i.test(key)), 'Edits retain the raw line id without sending finished fields')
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
  assert(receiptLink?.getAttribute('href') === inboundPath + '?documentId=51', 'Authorized users can open the linked receipt on the canonical inbound route')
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
  const legacyQuantity = await waitFor(() => findEditor('保存修改')?.querySelector(producedEditor), 'Outbound draft editor has a finished quantity input')
  assert(legacyQuantity.value === '' && !legacyQuantity.disabled, 'Missing quantity can be entered by an editor')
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
  button('修改', document.querySelector('.detail-modal')).click()
  const reloadedQuantity = await waitFor(() => findEditor('保存修改')?.querySelector(producedEditor), 'Saved touch quantity reloads in the editor')
  assert(reloadedQuantity.value === '6.25', 'A stored touch quantity is populated from the fetched draft')
  assert(result.errors.length === 0, 'Rendering and refresh must not report runtime errors')
  result.checks = ['per-line snapshots', 'zero balance', 'missing legacy history', 'live draft estimates', 'stock changes', 'remount', 'live stock unavailable', 'reverse and re-audit', 'filtered history', 'read-only finished receipt progress', 'live receipt progress', 'touch output quantity keypad, validation and remarks', 'inline admin raw-only create and edit', 'shared outbound layout, six-row grid and empty validation', 'filled-row selection, bulk removal and unit totals', 'unsaved navigation', 'scoped admin catalog, attribute stock and one warehouse', 'locked source store', 'both outbound audit branches', 'permission-gated receipt link', 'legacy touch draft quantity supplementation and permissions']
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
