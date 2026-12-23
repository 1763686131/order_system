import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

// Exercise the real editor and print designer using isolated templates and browser storage.
const root = fileURLToPath(new URL('../../', import.meta.url))
const browserPath = [
  process.env.CHROME_BIN,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/chromium'
].find(path => path && existsSync(path))
assert.ok(browserPath, 'Set CHROME_BIN to an installed Chromium browser')
const route = '/__print-template-variables-check'
const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"></head>
<body><div id="app"></div><pre id="result">pending</pre><script type="module">
import { createApp, h, nextTick } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import Editor from '/src/components/print/PrintDesignerEditor.vue'
import { printBusinessTypes, printTemplateSampleData } from '/src/utils/printTemplateDefaults.js'
import { getPrintTemplateSampleData } from '/src/utils/printTemplateVariables.js'
const result = { pass: false, checks: [], errors: [] }
window.addEventListener('error', event => result.errors.push(event.message))
window.addEventListener('unhandledrejection', event => result.errors.push(String(event.reason)))
const assert = (condition, message) => { if (!condition) throw new Error(message) }
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
const waitFor = async (read, message) => {
  for (let i = 0; i < 200; i++) {
    if (read()) return read()
    await pause(25)
  }
  throw new Error(message)
}
const detailTable = () => ({
  id: 'detail-table', type: 'table', x: 20, y: 30, width: 600, height: 120,
  variable: '@items', showHeader: true, showFooter: true, style: {},
  columns: [
    { field: 'index', header: '序号', width: 60 },
    { field: 'goodsName', header: '商品名称', width: 240 },
    { field: 'quantity', header: '数量', width: 120 },
    { field: 'totalAmount', header: '含税金额', width: 180 },
    { field: 'attributeColumn', header: '属性/规格', width: 120 }
  ],
  data: [{ index: { value: '@index' }, goodsName: { value: '@goodsName' },
    quantity: { value: '@quantity' }, totalAmount: { value: '@totalAmount' }, attributeColumn: { value: '@variantName' } }],
  footerData: [{ index: { value: '合计' }, goodsName: { value: '自定义合计' },
    quantity: { value: '@totalQuantity' }, totalAmount: { value: '@totalTaxAmount' } }]
})
const template = (id, type) => ({
  id, name: type + '-template-' + id, businessType: type, pageWidth: 210, pageHeight: 140,
  content: { pages: [{ id: 'page', elements: [detailTable()] }], canvasSize: { width: 794, height: 529 },
    testData: { ...printTemplateSampleData } }
})
const templates = [
  template(1, 'sale'), template(2, 'purchase'), template(3, 'return'),
  template(4, 'purchase')
]
templates[1].content.testData.supplierName = '保留的供应商'
templates[3].content.testData.supplierName = '四号采购供应商'
const router = createRouter({ history: createWebHistory(), routes: [{ path: '/:pathMatch(.*)*', component: {} }] })
localStorage.setItem('order-system-print-client-config', JSON.stringify({ mode: 'browser' }))
let saved
const mountEditor = async selectedTemplate => {
  const app = createApp({ render: () => h(Editor, {
    visible: true, template: selectedTemplate, templates, onSave: value => { saved = value }
  }) })
  app.config.errorHandler = error => result.errors.push(String(error.stack || error))
  app.use(router)
  await router.isReady()
  app.mount('#app')
  return app
}
let app = await mountEditor(templates[3])
try {
  const designer = await waitFor(() => {
    const element = document.querySelector('.print-designer-canvas print-designer')
    return element?.getTemplate?.('4') && element
  }, 'Designer must load the supplied templates')
  assert(designer.templateStore.currentTemplateId === '4', 'Opening a non-first template must keep it selected')
  assert(designer.getTemplates().map(item => item.id).sort().join(',') === '2,4',
    'Opening a purchase template must filter its sibling templates')
  result.checks.push('initial category and non-first template selection')
  const select = document.querySelector('[aria-label="业务类型"]')
  const selectType = async type => {
    select.value = type
    select.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
    await pause(40)
  }
  const fields = () => designer.getTemplateData().ext.availableVariables.flatMap(group => group.children.map(field => field.id))
  const templateIds = () => designer.getTemplates().map(item => item.id).sort()
  const fixtureNames = new Set(templates.map(item => item.name))
  const visibleTemplateNames = () => Array.from(designer.shadowRoot.querySelectorAll('[title]'))
    .map(element => element.title).filter(name => fixtureNames.has(name)).sort()
  const expectedIds = {
    sale: ['1'], purchase: ['2', '4'], return: ['3'],
    transfer: [], inventory: [], receipt: [], payment: []
  }
  for (const { value: type } of printBusinessTypes) {
    await selectType(type)
    assert(JSON.stringify(templateIds()) === JSON.stringify(expectedIds[type]), type + ' list must only contain matching templates')
    assert(JSON.stringify(visibleTemplateNames()) === JSON.stringify(expectedIds[type].map(id => templates.find(item => String(item.id) === id).name).sort()),
      type + ' sidebar must show only matching template rows')
    assert(designer.getTemplates({ includeData: true }).every(item => item.data.ext.businessType === type),
      type + ' template data must match the active category')
    const data = designer.getTestData()
    if (type === 'purchase') {
      assert(data.supplierName === '四号采购供应商', 'Purchase template must load its own sample data')
    } else {
      assert(JSON.stringify(data) === JSON.stringify(getPrintTemplateSampleData(type)), type + ' samples must replace the previous type')
    }
    assert(JSON.stringify(designer.getVariables()) === JSON.stringify(data), type + ' runtime variables must match test data')
    if (data.items) {
      assert(fields().includes('variantName') && fields().includes('attribute'), type + ' must expose product attributes')
      assert(data.items[0].variantName === '草莓味' && data.items[0].spec === '标准规格', type + ' must keep attributes separate from product specifications')
    }
    if (type !== 'sale') assert(!fields().includes('shouldReceive'), type + ' must remove sales-only variables')
    assert(type === 'sale' || fields().includes({ purchase: 'purchaseNumber', return: 'refundAmount', transfer: 'transferNumber', inventory: 'inventoryNumber', receipt: 'documentNo', payment: 'documentNo' }[type]),
      type + ' must expose its own variable fields')
    if (!expectedIds[type].length) {
      assert(designer.templateStore.currentTemplateId === null, type + ' with no templates must open a new blank design')
      assert(designer.getTemplateData().pages[0].elements.length === 0, type + ' blank design must not carry another category layout')
    }
  }
  result.checks.push('seven category filters and matching sidebar rows', 'category specific variables and blank designs')

  await selectType('sale')
  await selectType('purchase')
  const variableTab = Array.from(designer.shadowRoot.querySelectorAll('button'))
    .find(button => button.textContent.trim() === '可用变量')
  assert(variableTab, 'Available variables tab must exist')
  variableTab.click()
  await nextTick()
  assert(designer.shadowRoot.textContent.includes('采购单信息'), 'Available variable groups must update in the actual designer UI')
  assert(!designer.shadowRoot.textContent.includes('合计与收款'), 'Purchase UI must remove the sales summary')
  const table = designer.getTemplateData().pages[0].elements[0]
  assert(table.columns[3].field === 'taxIncludedAmount', 'Purchase detail binding must match its tax-included amount field')
  assert(table.columns[4].field === 'variantName', 'Attribute column must bind to the saved attribute name')
  assert(table.footerData[0].taxIncludedAmount.value === '@totalTaxIncludedAmount', 'Purchase footer must use the tax-included total')
  assert(table.footerData[0].goodsName.value === '自定义合计', 'Custom footer values must survive type changes')
  result.checks.push('live variable panel')

  const templateTab = Array.from(designer.shadowRoot.querySelectorAll('button'))
    .find(button => button.textContent.trim() === '模版列表')
  assert(templateTab, 'Template list tab must exist')
  templateTab.click()
  await nextTick()
  const purchaseRow = Array.from(designer.shadowRoot.querySelectorAll('[title]'))
    .find(element => element.title === 'purchase-template-2')
  assert(purchaseRow, 'Other purchase templates must be present in the filtered sidebar')
  purchaseRow.click()
  await waitFor(() => designer.templateStore.currentTemplateId === '2' && select.value === 'purchase', 'Selecting a purchase row must load that template')
  await pause(350)
  assert(designer.getTestData().supplierName === '保留的供应商', 'Switching purchase templates must load their own test data')
  assert(!fields().includes('customerName'), 'Purchase templates must use suppliers')
  assert(designer.getTestData().totalTaxAmount === 162.5, 'Legacy sales tax samples must be migrated')
  assert(designer.getTemplateData().pages[0].elements[0].footerData[0].taxIncludedAmount.value === '@totalTaxIncludedAmount', 'Legacy non-sales footers must use the correct total')
  const nameInput = document.querySelector('[aria-label="模板名称"]')
  nameInput.value = '采购模板自定义名称'
  nameInput.dispatchEvent(new Event('input', { bubbles: true }))
  await nextTick()
  const purchaseDesign = designer.getTemplateData()
  purchaseDesign.pages[0].elements[0].x = 77
  designer.loadTemplateData(purchaseDesign)
  const data = { ...designer.getTestData(), supplierName: '测试采购供应商', currentPayment: 1250 }
  await designer.setTestData(data, { merge: false })
  await selectType('return')
  assert(JSON.stringify(templateIds()) === JSON.stringify(['3']), 'Switching to return must filter out purchase templates')
  await selectType('purchase')
  await waitFor(() => designer.templateStore.currentTemplateId === '2' && nameInput.value === '采购模板自定义名称',
    'Returning to purchase must restore its selected template and edited name')
  assert(designer.getTemplateData().pages[0].elements[0].x === 77, 'Returning to purchase must preserve its edited layout')
  assert(designer.getTestData().supplierName === data.supplierName && designer.getVariables().currentPayment === 1250,
    'Returning to purchase must preserve custom test data')
  result.checks.push('template selection and per-category draft restoration')

  document.querySelector('.designer-actions > button').click()
  const preview = await waitFor(() => document.querySelector('.preview-driver')?.getTestData?.().supplierName === data.supplierName
    && document.querySelector('.preview-driver')?.getVariables?.().currentPayment === 1250
    && document.querySelector('.preview-driver'), 'Preview must receive current purchase test data')
  assert(preview.getVariables().currentPayment === 1250, 'Preview must preserve manually edited test values')
  assert(preview.getVariables().items[0].variantName === '草莓味' && preview.getVariables().items[0].attribute === '草莓味', 'Preview must receive product attributes and their compatibility alias')
  assert(preview.getTestData().customerReceivable === undefined, 'Preview must exclude inherited sales fields')
  document.querySelector('.preview-close').click()
  await waitFor(() => !document.querySelector('.order-print-preview-overlay'), 'Preview must close')
  document.querySelector('.designer-save-main').click()
  await nextTick()
  document.querySelector('.btn-modal-confirm').click()
  await waitFor(() => saved, 'Save must emit a template')
  assert(saved.id === 2 && saved.businessType === 'purchase', 'Save must retain the selected purchase template')
  assert(saved.content.ext.businessType === 'purchase', 'Save must identify the test data business type')
  assert(saved.content.testData.supplierName === data.supplierName && saved.content.testData.currentPayment === 1250, 'Save must retain current custom test data')
  assert(saved.content.ext.availableVariables.some(group => group.id === 'purchaseInfo'), 'Save must persist matching available variables')
  assert(saved.content.pages[0].elements[0].x === 77, 'Save must preserve the edited layout')
  result.checks.push('preview and save with custom data')

  await selectType('inventory')
  nameInput.value = '自定义盘点模板'
  nameInput.dispatchEvent(new Event('input', { bubbles: true }))
  await nextTick()
  const inventoryDesign = designer.getTemplateData()
  inventoryDesign.canvasSize.width = 900
  designer.loadTemplateData(inventoryDesign)
  await designer.setTestData({ ...designer.getTestData(), inventoryPerson: '夜班盘点人' }, { merge: false })
  await selectType('return')
  await selectType('inventory')
  await waitFor(() => nameInput.value === '自定义盘点模板' && designer.getTestData().inventoryPerson === '夜班盘点人',
    'Returning to an empty category must restore its draft')
  assert(designer.getTemplateData().canvasSize.width === 900, 'Empty-category draft must preserve its canvas settings')
  document.querySelector('.designer-save-main').click()
  await nextTick()
  document.querySelector('.btn-modal-confirm').click()
  await waitFor(() => saved?.businessType === 'inventory', 'Saving an empty-category draft must emit a template')
  assert(saved.id === null && saved.content.testData.inventoryPerson === '夜班盘点人',
    'Saving an empty-category draft must create a new template with its own data')
  result.checks.push('empty-category draft restoration and create save')

  app.unmount()
  document.querySelector('#app').replaceChildren()
  app = await mountEditor({
    id: null, name: '新建采购模板', businessType: 'purchase', pageWidth: 210, pageHeight: 140,
    content: { pages: [{ id: 'new-page', elements: [] }], testData: getPrintTemplateSampleData('purchase') }
  })
  const newDesigner = await waitFor(() => {
    const element = document.querySelector('.print-designer-canvas print-designer')
    return element?.templateStore?.currentTemplateId === '__order_system_new_template__' && element
  }, 'New templates must appear in their own category')
  assert(newDesigner.getTemplates().map(item => item.id).sort().join(',') === '2,4,__order_system_new_template__',
    'New purchase template must be listed with the purchase templates only')
  const newTypeSelect = document.querySelector('[aria-label="业务类型"]')
  newTypeSelect.value = 'return'
  newTypeSelect.dispatchEvent(new Event('change', { bubbles: true }))
  await nextTick()
  await pause(40)
  newTypeSelect.value = 'purchase'
  newTypeSelect.dispatchEvent(new Event('change', { bubbles: true }))
  await nextTick()
  await waitFor(() => newDesigner.templateStore.currentTemplateId === '__order_system_new_template__',
    'Changing category must restore the unsaved new template')
  assert(document.querySelector('[aria-label="模板名称"]').value === '新建采购模板',
    'Changing category must preserve the new template name')
  result.checks.push('new-template category filtering and restoration')

  assert(result.errors.length === 0, result.errors.join('\\n'))
  result.pass = true
} catch (error) {
  result.error = String(error.stack || error)
} finally {
  app.unmount()
  document.querySelector('#result').textContent = JSON.stringify(result)
}
</script></body></html>`

const server = await createServer({
  root,
  server: { host: '127.0.0.1', port: 0 },
  plugins: [{
    name: 'print-template-variables-check',
    configureServer(vite) {
      vite.middlewares.use(route, async (_request, response, next) => {
        try {
          response.setHeader('Content-Type', 'text/html; charset=utf-8')
          response.end(await vite.transformIndexHtml(route, html))
        } catch (error) { next(error) }
      })
    }
  }]
})
const profile = await mkdtemp(join(tmpdir(), 'print-template-variables-'))
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
let child
let closed
let socket
try {
  await server.listen()
  child = spawn(browserPath, [
    '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--disable-extensions', '--disable-background-timer-throttling',
    '--user-data-dir=' + profile, '--window-size=1600,1000', '--remote-debugging-port=0',
    'http://127.0.0.1:' + server.httpServer.address().port + route
  ], { windowsHide: true })
  let stderr = ''
  child.stderr.on('data', chunk => { stderr = (stderr + chunk).slice(-3000) })
  closed = new Promise((resolve, reject) => {
    child.once('error', reject)
    child.once('close', resolve)
  })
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
    const timeout = setTimeout(() => {
      socket.removeEventListener('message', receive)
      reject(new Error('Browser evaluation timed out'))
    }, 15000)
    const receive = event => {
      const response = JSON.parse(event.data)
      if (response.id !== requestId) return
      clearTimeout(timeout)
      socket.removeEventListener('message', receive)
      if (response.error) reject(new Error(JSON.stringify(response.error)))
      else resolve(response.result?.result?.value)
    }
    socket.addEventListener('message', receive)
    socket.send(JSON.stringify({ id: requestId, method: 'Runtime.evaluate', params: { expression, returnByValue: true } }))
  })
  let result
  for (let i = 0; i < 400; i++) {
    const output = await evaluate('document.querySelector("#result")?.textContent')
    if (output && output !== 'pending') {
      result = JSON.parse(output)
      break
    }
    await pause(100)
  }
  console.log(JSON.stringify(result || { pass: false, error: 'Timed out', stderr }))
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
  if (!resolve(profile).toLowerCase().startsWith((resolve(tmpdir()) + sep).toLowerCase())) {
    throw new Error('Refusing cleanup outside the temporary directory')
  }
  await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
