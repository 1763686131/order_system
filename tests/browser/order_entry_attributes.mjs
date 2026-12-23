import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

// Mount the actual entry components against in-memory API fixtures.
const root = fileURLToPath(new URL('../../', import.meta.url))
const browserPath = [process.env.CHROME_BIN,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', '/usr/bin/chromium'
].find(path => path && existsSync(path))
assert.ok(browserPath, 'Set CHROME_BIN to an installed Chromium browser')

const route = '/__order-entry-attributes-check'
const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<div id="app"></div><pre id="result">pending</pre><script type="module">
import { createApp, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import BusinessDocumentForm from '/src/components/admin/BusinessDocumentForm.vue'
import MobileOrderEditor from '/src/components/admin/MobileOrderEditor.vue'
import tableLayout from '/src/directives/tableLayout.js'
import request from '/src/api/request.js'
const result = { pass: false, checks: [], errors: [] }
window.addEventListener('error', event => result.errors.push(event.message))
window.addEventListener('unhandledrejection', event => result.errors.push(String(event.reason)))
const assert = (condition, message) => { if (!condition) throw new Error(message) }
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
const waitFor = async (read, message) => {
  for (let i = 0; i < 180; i++) {
    if (read()) return read()
    await pause(20)
  }
  throw new Error(message)
}
const stock = quantity => [{ storeId: 1, warehouseId: 1, quantity, availableQuantity: quantity }]
const products = [
  { id: 10, name: '棒棒糖', code: 'SP10', storeIds: [1], warehouseId: 1, unitId: 1,
    productType: 'finished-product', specification: '100支/箱', price: 2, attributeStockMerged: true,
    stockByWarehouse: stock(100), enableAttributes: true, attributeCombinations: [
      { id: 1, name: '草莓味', retailPrice: 3, stockByWarehouse: stock(20) },
      { id: 2, name: '香橙味', retailPrice: 4, stockByWarehouse: stock(80) },
      { id: 3, name: '停用属性', enabled: false }
    ] },
  { id: 20, name: '纸袋', code: 'SP20', storeIds: [1], warehouseId: 1, unitId: 1,
    productType: 'finished-product', specification: '小号', price: 1, stockByWarehouse: stock(50) }
]
const rawProducts = products.map(product => ({ ...product, productType: 'raw-material' }))
let historyDeferred = null, finishHistory = null, historyCalls = 0, saved = null, savedInbound = null
const historyData = { productUsage: { 20: 1, 10: 5 }, variantUsage: { 10: { 1: 1, 2: 5 } } }
const postponeHistory = () => { historyDeferred = new Promise(resolve => { finishHistory = resolve }) }
request.defaults.adapter = async config => {
  let data
  if (config.method === 'post' && config.url === '/orders') {
    saved = JSON.parse(config.data)
    data = { success: true, orderNumber: 'XS202612180001', data: { id: 1, order_number: 'XS202612180001' } }
  } else if (config.method === 'post' && config.url === '/stock-inbounds') {
    savedInbound = JSON.parse(config.data)
    data = { success: true, id: 9, stockIn: { ...savedInbound, id: 9, documentNo: 'RK202612180001', status: 'draft', items: savedInbound.items.map(item => ({ ...item, productName: item.name, receivedQty: item.receivedQty, unitPrice: item.unitPrice, totalAmount: 2, taxAmount: 0 })) } }
  } else if (config.url === '/orders/customer-history') {
    historyCalls++
    if (historyDeferred) await historyDeferred
    data = historyData
  } else if (config.url === '/stores') data = [{ id: 1, name: '测试门店' }]
  else if (config.url === '/warehouses') data = [{ id: 1, name: '测试仓库', storeId: 1 }]
  else if (config.url === '/customers') data = [{ id: 1, customerName: '测试客户', storeId: 1 }]
  else if (config.url === '/customers/1') data = { receivable: 0 }
  else if (config.url === '/products/inventory' || config.url === '/products') data = products
  else if (config.url === '/products/units/measurements') data = [{ id: 1, name: '支' }]
  else if (config.url === '/products/units/packagings') data = []
  else if (config.url === '/bank-accounts/options') data = { data: [] }
  else if (config.url === '/admin/directory/document-personnel') data = { success: true, employees: [] }
  else if (config.url === '/orders/next-number') data = { number: 'XS202612180001' }
  else if (config.url === '/orders/history-price') data = { success: true, price: null }
  else if (config.url === '/purchase-orders/7/available-inbound') data = {
    orderId: 7, version: 1, storeId: 1, supplierId: 1, supplierName: 'Test supplier',
    items: [{ orderItemId: 700, productType: 'finished-product', productId: 10, productName: products[0].name,
      productCode: products[0].code, specification: products[0].specification, unit: 'case', unitPrice: 2,
      remainingQty: 5, warehouseId: 1 }]
  }
  else if (config.url === '/print-templates') data = { success: true, data: [] }
  else if (config.url === '/raw-material-products') data = rawProducts
  else if (['/suppliers', '/stock-balances', '/stock-inbounds'].includes(config.url)) data = []
  else throw new Error('Unexpected request: ' + config.url)
  return { config, data, status: 200, statusText: 'OK', headers: {} }
}
let app
const mount = async (component, props, slots) => {
  app?.unmount()
  document.querySelector('#app').innerHTML = ''
  sessionStorage.clear()
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: {} }] })
  app = createApp({ render: () => h(component, props, slots) }).use(createPinia()).use(router)
  app.config.errorHandler = error => result.errors.push(String(error.stack || error))
  app.directive('table-layout', tableLayout)
  await router.push('/')
  app.mount('#app')
  return waitFor(() => {
    const element = document.querySelector('.business-document-form')
    const ui = element?.__vueParentComponent?.setupState?.ui
    return ui && !ui.loading && ui
  }, 'Entry form must load')
}
const row = index => document.querySelectorAll('.products-table tbody tr')[index]
const options = () => [...document.querySelectorAll('.product-dropdown-results .product-option')]
const attribute = index => row(index)?.querySelector('select[aria-label$="商品属性"]')
const input = (element, value, type = 'input') => {
  element.value = value
  element.dispatchEvent(new Event(type, { bubbles: true }))
}
const openProducts = async (ui, index = 0) => {
  ui.showProductDropdown(index)
  await nextTick()
  await waitFor(() => options().length > 0, 'Product options must open')
}
try {
  const ui = await mount(BusinessDocumentForm, { documentType: 'sale' })
  assert(!ui.loadFailed, 'Sales entry must load')
  const headings = [...document.querySelectorAll('.products-table th')].map(cell => cell.textContent)
  assert(headings.indexOf('属性/规格') === headings.indexOf('型号编码') + 1, 'Attribute/specification must follow model code')
  assert(!attribute(0) && row(0).querySelector('[aria-label="商品属性"]').value === '', 'Blank rows must not show attribute choices')
  Object.assign(ui.form, { storeId: 1, warehouseId: 1, customerId: 1, contactPerson: '客户', contactPhone: '13800000000' })
  postponeHistory()
  await nextTick()
  await openProducts(ui)
  const pickerHeadings = [...document.querySelectorAll('.product-dropdown .dropdown-heading span')].map(cell => cell.textContent)
  assert(pickerHeadings[2] === '型号编码' && pickerHeadings[3] === '属性/规格', 'Product picker must show separate attribute/specification column')
  options().find(option => option.textContent.includes('棒棒糖')).click()
  options().find(option => option.textContent.includes('纸袋')).click()
  finishHistory()
  historyDeferred = null
  await waitFor(() => ui.form.items[0].productId === 20, 'Latest pending product selection must win')
  assert(!attribute(0) && row(0).querySelector('[aria-label="商品属性"]').value === '无', 'Products without attributes display no attribute')
  result.checks.push('picker attribute column, blank rows, no-attribute products, latest pending selection')
  ui.clearProductRowData(0)
  await openProducts(ui)
  assert(options()[0].textContent.includes('棒棒糖'), 'Product options must follow customer history')
  options()[0].click()
  await waitFor(() => String(ui.form.items[0].variantId) === '2', 'Default attribute must follow customer history')
  assert(attribute(0).value === '2' && [...attribute(0).options].map(option => option.textContent).join(',') === '无,香橙味,草莓味', 'Active attribute options must follow customer history')
  assert(row(0).querySelector('[aria-label="型号编码"]').value === '100支/箱', 'Attribute selection must preserve specification')
  assert(ui.form.items[0].currentStock === 100, 'Merged mode must show shared stock')
  input(attribute(0), '', 'change')
  await nextTick()
  assert(!ui.form.items[0].variantId && ui.form.items[0].currentStock === 100, 'Merged mode supports no attribute')
  input(attribute(0), '2', 'change')
  ui.form.items[0].quantity = 2
  await nextTick()
  assert(ui.validateForm(), 'Valid historical default attribute must validate')
  await ui.handleSave()
  assert(saved?.items[0].variantId === 2 && saved.items[0].variantName === '香橙味' && saved.items[0].spec === '100支/箱', 'Sales save must preserve separate specification and attribute snapshots')
  result.checks.push('customer history ordering and default, optional blank, shared stock, saved snapshots')
  ui.closePrintTemplateDialog()
  Object.assign(ui.form, { storeId: 1, warehouseId: 1, customerId: 1, contactPerson: '客户', contactPhone: '13800000000' })
  products[0].attributeStockMerged = false
  await nextTick()
  await openProducts(ui)
  options().find(option => option.textContent.includes('棒棒糖')).click()
  await waitFor(() => ui.form.items[0].productId === 10 && attribute(0), 'Separate-stock product must select')
  input(attribute(0), '1', 'change')
  await nextTick()
  assert(ui.form.items[0].currentStock === 20, 'Separate mode must show selected attribute stock')
  input(attribute(0), '', 'change')
  ui.form.items[0].quantity = 2
  await nextTick()
  assert(!ui.validateForm() && ui.validationHint.key === 'item-spec-0', 'Separate mode must require an attribute')
  result.checks.push('separate stock selection and required-attribute validation')
  products[0].attributeStockMerged = false
  const purchase = await mount(BusinessDocumentForm, { documentType: 'purchase', purchaseOrderId: 7, productType: 'finished-product' })
  assert(!purchase.loadFailed, 'Purchase entry must load')
  await nextTick()
  assert(attribute(0)?.value === '1' && !attribute(0).disabled, 'Linked inbound must default and allow choosing an attribute with split stock')
  input(attribute(0), '2', 'change')
  await nextTick()
  assert(purchase.form.items[0].variantName === '香橙味' && purchase.form.items[0].specification === '100支/箱', 'Inbound attribute must stay separate from specification')
  purchase.form.items[0].quantity = 1
  purchase.form.items[0].batchNo = 'LOT-1'
  await purchase.save()
  assert(savedInbound?.purchaseOrderId === 7 && savedInbound.items[0].variantId === 2
    && savedInbound.items[0].variantName === '香橙味' && savedInbound.items[0].specification === '100克/盒',
  'Linked inbound request must preserve the selected attribute and specification snapshot')
  result.checks.push('linked inbound keeps split-stock attribute selectable and sends its value to the API')
  app.unmount()
  document.querySelector('#app').innerHTML = ''
  let mobile
  products[0].attributeStockMerged = true
  const mobileOrder = { id: 1, store_id: 1, customer_id: 1, warehouse_id: 1,
    order_number: 'XS202612180001', date: '2026-12-18', contact_person: '客户', contact_phone: '13800000000', order_goods: [] }
  app = createApp({ render: () => h(MobileOrderEditor, { order: mobileOrder, editing: true, products, warehouses: [{ id: 1, storeId: 1, name: '测试仓库' }] },
    { default: scope => { mobile = scope; return h('button', { id: 'mobile-add', onClick: scope.addItem }, '新增商品') } }) })
  app.config.errorHandler = error => result.errors.push(String(error.stack || error))
  app.mount('#app')
  await waitFor(() => mobile?.unitsReady, 'Mobile measurement units must load')
  const initialHistoryCalls = historyCalls
  document.querySelector('#mobile-add').click()
  await waitFor(() => document.querySelector('.mobile-product-dialog'), 'Mobile item dialog must open')
  document.querySelector('.mobile-product-dialog [aria-label="商品"]').focus()
  await waitFor(() => document.querySelectorAll('.product-search-option').length === 2, 'Mobile product options must open')
  assert(document.querySelector('.product-search-option').textContent.includes('棒棒糖'), 'Mobile products must follow customer history')
  document.querySelector('.product-search-option').click()
  await waitFor(() => document.querySelector('select[aria-label="商品属性"]')?.value === '2', 'Mobile default must follow attribute history')
  assert(historyCalls === initialHistoryCalls, 'Mobile cached history must avoid another selection request')
  input(document.querySelector('select[aria-label="商品属性"]'), '', 'change')
  input(document.querySelector('.mobile-product-dialog [aria-label="数量"]'), '2')
  document.querySelector('.product-dialog-form').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
  await nextTick()
  assert(mobile.form.items.length === 1 && !mobile.form.items[0].variantId && mobile.form.items[0].spec === '100支/箱', 'Mobile entry must accept optional no attribute and retain specification')
  result.checks.push('mobile history default, cached history, optional no attribute and separate specification')
  assert(!result.errors.length, result.errors.join('\\n'))
  result.pass = true
} catch (error) { result.error = String(error.stack || error) }
finally { app?.unmount(); document.querySelector('#result').textContent = JSON.stringify(result) }
</script></html>`

const unexpected = []
const server = await createServer({ root, server: { host: '127.0.0.1', port: 0, open: false },
  plugins: [{ name: 'order-entry-attributes-check', configureServer(vite) {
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
const profile = await mkdtemp(join(tmpdir(), 'order-entry-attributes-'))
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
let child, closed, socket
try {
  await server.listen()
  child = spawn(browserPath, ['--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--disable-extensions', '--user-data-dir=' + profile,
    '--window-size=1440,1000', '--remote-debugging-port=0',
    'http://127.0.0.1:' + server.httpServer.address().port + route], { windowsHide: true })
  let stderr = ''
  child.stderr.on('data', chunk => { stderr = (stderr + chunk).slice(-3000) })
  closed = new Promise(resolve => child.once('close', resolve))
  child.once('error', error => { stderr += error.message })
  let port
  for (let i = 0; i < 100 && !port; i++) {
    try { port = Number((await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0]) }
    catch { await pause(100) }
  }
  assert.ok(port, 'Chromium must start: ' + stderr)
  const targets = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()
  socket = new WebSocket(targets.find(target => target.type === 'page').webSocketDebuggerUrl)
  await new Promise((resolve, reject) => {
    socket.addEventListener('open', resolve, { once: true })
    socket.addEventListener('error', reject, { once: true })
  })
  let id = 0
  const evaluate = expression => new Promise((resolve, reject) => {
    const requestId = ++id
    const timeout = setTimeout(() => { socket.removeEventListener('message', receive); reject(new Error('Browser evaluation timed out')) }, 10000)
    const receive = event => {
      const response = JSON.parse(event.data)
      if (response.id !== requestId) return
      clearTimeout(timeout)
      socket.removeEventListener('message', receive)
      resolve(response.result?.result?.value)
    }
    socket.addEventListener('message', receive)
    socket.send(JSON.stringify({ id: requestId, method: 'Runtime.evaluate', params: { expression, returnByValue: true } }))
  })
  let result
  for (let i = 0; i < 250; i++) {
    const output = await evaluate('document.querySelector("#result")?.textContent')
    if (output && output !== 'pending') { result = JSON.parse(output); break }
    await pause(100)
  }
  console.log(JSON.stringify(result || { pass: false, error: 'Timed out', stderr }))
  assert.deepEqual(unexpected, [], 'Browser must not access the application data')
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
  if (!resolve(profile).toLowerCase().startsWith((resolve(tmpdir()) + sep).toLowerCase())) throw new Error('Unsafe profile cleanup path')
  await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
