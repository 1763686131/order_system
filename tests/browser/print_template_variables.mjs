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
    { field: 'totalAmount', header: '含税金额', width: 180 }
  ],
  data: [{ index: { value: '@index' }, goodsName: { value: '@goodsName' },
    quantity: { value: '@quantity' }, totalAmount: { value: '@totalAmount' } }],
  footerData: [{ index: { value: '合计' }, goodsName: { value: '自定义合计' },
    quantity: { value: '@totalQuantity' }, totalAmount: { value: '@totalTaxAmount' } }]
})
const template = (id, type) => ({
  id, name: type + '-template', businessType: type, pageWidth: 210, pageHeight: 140,
  content: { pages: [{ id: 'page', elements: [detailTable()] }], canvasSize: { width: 794, height: 529 },
    testData: { ...printTemplateSampleData } }
})
const templates = [template(1, 'sale'), template(2, 'purchase'), template(3, 'return')]
templates[1].content.testData.supplierName = '保留的供应商'
const router = createRouter({ history: createWebHistory(), routes: [{ path: '/:pathMatch(.*)*', component: {} }] })
localStorage.setItem('order-system-print-client-config', JSON.stringify({ mode: 'browser' }))
let saved
const app = createApp({ render: () => h(Editor, {
  visible: true, template: templates[0], templates, onSave: value => { saved = value }
}) })
app.config.errorHandler = error => result.errors.push(String(error.stack || error))
app.use(router)
await router.isReady()
app.mount('#app')
try {
  const designer = await waitFor(() => {
    const element = document.querySelector('.print-designer-canvas print-designer')
    return element?.getTemplate?.('1') && element
  }, 'Designer must load the supplied templates')
  const select = document.querySelector('[aria-label="业务类型"]')
  const selectType = async type => {
    select.value = type
    select.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
    await pause(40)
  }
  const fields = () => designer.getTemplateData().ext.availableVariables.flatMap(group => group.children.map(field => field.id))
  for (const { value: type } of printBusinessTypes) {
    await selectType(type)
    const data = designer.getTestData()
    assert(JSON.stringify(data) === JSON.stringify(getPrintTemplateSampleData(type)), type + ' samples must replace the previous type')
    assert(JSON.stringify(designer.getVariables()) === JSON.stringify(data), type + ' runtime variables must match test data')
    if (type !== 'sale') assert(!fields().includes('shouldReceive'), type + ' must remove sales-only variables')
  }
  assert(designer.getTemplateData().pages[0].id === 'page', 'Type changes must preserve the canvas')
  assert(designer.getTemplateData().pages[0].elements[0].id === 'detail-table', 'Type changes must preserve existing elements')
  result.checks.push('seven business types and repeated changes', 'canvas preservation')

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
  assert(table.footerData[0].taxIncludedAmount.value === '@totalTaxIncludedAmount', 'Purchase footer must use the tax-included total')
  assert(table.footerData[0].goodsName.value === '自定义合计', 'Custom footer values must survive type changes')
  result.checks.push('live variable panel')

  designer.loadTemplate('2')
  await waitFor(() => select.value === 'purchase' && designer.getTestData().supplierName === '保留的供应商', 'Switching templates must restore their own data')
  assert(!fields().includes('customerName'), 'Purchase templates must use suppliers')
  assert(designer.getTestData().totalTaxAmount === 162.5, 'Legacy sales tax samples must be migrated')
  assert(designer.getTemplateData().pages[0].elements[0].footerData[0].taxIncludedAmount.value === '@totalTaxIncludedAmount', 'Legacy non-sales footers must use the correct total')
  designer.loadTemplate('3')
  await waitFor(() => select.value === 'return' && designer.getVariables().returnNumber, 'Switching to a return template must refresh runtime variables')
  assert(fields().includes('refundAmount') && !fields().includes('orderNumber'), 'Return templates must offer return fields')
  result.checks.push('template selection and legacy samples')

  await selectType('purchase')
  designer.loadTemplate('2')
  await waitFor(() => designer.getVariables().supplierName === '保留的供应商', 'Template switch must finish')
  designer.loadTemplate('3')
  await waitFor(() => select.value === 'purchase' && designer.getVariables().purchaseNumber, 'Changing type must survive selecting another template and returning')
  const data = { ...designer.getTestData(), supplierName: '测试采购供应商', currentPayment: 1250 }
  await designer.setTestData(data, { merge: false })
  document.querySelector('.designer-actions > button').click()
  const preview = await waitFor(() => document.querySelector('.preview-driver')?.getTestData?.().supplierName === data.supplierName
    && document.querySelector('.preview-driver'), 'Preview must receive current purchase test data')
  assert(preview.getVariables().currentPayment === 1250, 'Preview must preserve manually edited test values')
  assert(preview.getTestData().customerReceivable === undefined, 'Preview must exclude inherited sales fields')
  document.querySelector('.preview-close').click()
  await waitFor(() => !document.querySelector('.order-print-preview-overlay'), 'Preview must close')
  document.querySelector('.designer-save-main').click()
  await nextTick()
  document.querySelector('.btn-modal-confirm').click()
  await waitFor(() => saved, 'Save must emit a template')
  assert(saved.id === 3 && saved.businessType === 'purchase', 'Save must retain the selected template and changed type')
  assert(saved.content.ext.businessType === 'purchase', 'Save must identify the test data business type')
  assert(saved.content.testData.supplierName === data.supplierName && saved.content.testData.currentPayment === 1250, 'Save must retain current custom test data')
  assert(saved.content.ext.availableVariables.some(group => group.id === 'purchaseInfo'), 'Save must persist matching available variables')
  assert(saved.content.pages[0].id === 'page', 'Save must preserve the canvas')
  result.checks.push('preview and save with custom data')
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
