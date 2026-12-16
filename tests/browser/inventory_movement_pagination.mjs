import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

// Run from the repository root: node tests/browser/inventory_movement_pagination.mjs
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
import { createRouter, createMemoryHistory, RouterView } from 'vue-router'
import InventoryList from '/src/views/admin/products/InventoryList.vue'
import tableLayout from '/src/directives/tableLayout.js'
import { useUserStore } from '/src/stores/user.js'
import request from '/src/api/request.js'

const result = { errors: [], checks: [] }
window.addEventListener('error', event => result.errors.push(event.message))
window.addEventListener('unhandledrejection', event => result.errors.push(String(event.reason)))
const assert = (condition, message) => { if (!condition) throw new Error(message) }
const pause = ms => new Promise(resolve => setTimeout(resolve, ms ?? 25))
const wait = async condition => {
  for (let index = 0; index < 200 && !condition(); index++) await pause()
  assert(condition(), 'Timed out waiting for inventory UI')
  await nextTick()
}
const calls = []
let delayMs = 0
const allRecords = Array.from({ length: 85 }, (_, index) => ({
  movementId: index + 1, documentNo: 'DOC-' + String(index + 1).padStart(3, '0'),
  movementType: index % 3 === 0 ? 'out' : 'in', receiptType: 'raw-material',
  sourceType: index % 3 === 0 ? 'material_outbound' : 'stock_inbound',
  quantity: 10, balanceAfter: index * 10,
  documentDate: new Date(Date.UTC(2026, 8, index + 1)).toISOString().slice(0, 10),
  createdAt: '2026-12-16 10:00:00', warehouseName: 'Test warehouse',
  producedQuantity: index % 6 === 0 ? 20 : null
}))
const summary = {
  totalCount: 85, inCount: 56, inQuantity: 560,
  outCount: 29, outQuantity: 290, producedCount: 15, producedQuantity: 300
}
request.defaults.adapter = async config => {
  let data
  const balance = { productId: 1, warehouseId: 1, storeId: 1, quantity: 270, availableQuantity: 270 }
  const product = { id: 1, code: 'SKU-1', name: 'Test product', warehouseId: 1, storeIds: [1], unitId: 1, enabled: true }
  if (config.url === '/raw-material-products') data = [product]
  else if (config.url === '/products/inventory') data = [{ ...product, stockByWarehouse: [balance] }]
  else if (config.url === '/stock-balances') data = [balance]
  else if (config.url === '/stores') data = [{ id: 1, name: 'Test store', status: 'active' }]
  else if (config.url === '/warehouses') data = [{ id: 1, storeId: 1, name: 'Test warehouse' }]
  else if (config.url === '/products/units/measurements') data = [{ id: 1, name: '公斤' }]
  else if (config.url === '/products/attributes') data = []
  else if (config.url === '/stock-movements') {
    calls.push(config)
    const query = { ...config.params }
    const delay = delayMs
    if (delay) await pause(delay)
    let rows = allRecords.filter(row =>
      (query.movementType === 'all' || query.movementType === row.movementType
        || (query.movementType === 'produced' && row.producedQuantity > 0))
      && row.documentNo.toLowerCase().includes(query.keyword.toLowerCase())
    ).sort((a, b) => (a.movementId - b.movementId) * (query.sortDirection === 'asc' ? 1 : -1))
    const total = rows.length
    data = {
      records: rows.slice((query.page - 1) * query.pageSize, query.page * query.pageSize),
      pagination: { page: query.page, pageSize: query.pageSize, total, totalPages: Math.max(1, Math.ceil(total / query.pageSize)) },
      summary
    }
  } else throw new Error('Unexpected request: ' + config.url)
  return { data, status: 200, statusText: 'OK', headers: {}, config }
}
const pinia = createPinia()
useUserStore(pinia).$patch({ id: 1, isSuperAdmin: true, allStores: true, allWarehouses: true })
const router = createRouter({ history: createMemoryHistory(), routes: [
  { path: '/inventory/:mode', component: InventoryList, props: route => ({ mode: route.params.mode }) }
] })
await router.push('/inventory/raw-material')
await router.isReady()
const app = createApp(RouterView)
app.use(pinia).use(router).directive('table-layout', tableLayout)
app.config.errorHandler = error => result.errors.push(String(error.stack || error))
app.mount('#app')
const dialog = () => document.querySelector('.inventory-detail-modal')
const rows = () => [...document.querySelectorAll('.movement-row')]
const button = label => dialog().querySelector('[aria-label="' + (label === '关闭' ? '关闭库存流水' : '库存流水' + label) + '"]')
const settled = () => dialog() && !dialog().querySelector('.inventory-detail-body').getAttribute('aria-busy').includes('true')
const search = value => {
  const input = dialog().querySelector('[aria-label="搜索库存流水"]')
  input.value = value
  input.dispatchEvent(new Event('input', { bubbles: true }))
}
const open = async () => {
  await wait(() => document.querySelector('button[title="库存流水"]') && !document.querySelector('.table-loading'))
  document.querySelector('button[title="库存流水"]').click()
  await wait(() => settled() && rows().length)
}
try {
  for (const mode of ['raw-material', 'finished-product']) {
    await router.push('/inventory/' + mode)
    await open()
    assert(calls.at(-1).params.type === mode, 'Each inventory mode must request its own movement type')
    assert(rows().length === 20 && calls.at(-1).params.pageSize === 20 && calls.at(-1).params.limit === undefined, 'Opening must request only twenty records')
    assert(rows()[0].textContent.includes('DOC-085') && rows()[0].querySelector('.movement-date').textContent === '2026-11-24', 'Default display must use the business date, not audit date')
    assert(dialog().querySelector('.metric-all').textContent.includes('85 笔'), 'Summary must use complete history counts')
    button('下一页').click()
    await wait(() => settled() && calls.at(-1).params.page === 2)
    assert(rows().length === 20 && rows()[0].textContent.includes('DOC-065'), 'Next page must fetch the next twenty records')
    assert(dialog().querySelector('.metric-in strong').textContent === '+560', 'Paging must not change cumulative quantities')
    for (const size of [30, 50]) {
      const select = dialog().querySelector('select')
      select.value = String(size)
      select.dispatchEvent(new Event('change', { bubbles: true }))
      await wait(() => settled() && rows().length === size)
      assert(calls.at(-1).params.page === 1 && calls.at(-1).params.pageSize === size, 'Changing page size must reset the page and fetch the chosen count')
    }
    button('末页').click()
    await wait(() => settled() && calls.at(-1).params.page === 2)
    assert(rows().length === 35 && button('下一页').disabled, 'Final partial page must disable next')
    dialog().querySelector('.metric-out').click()
    await wait(() => settled() && calls.at(-1).params.movementType === 'out')
    assert(rows().length === 29 && calls.at(-1).params.page === 1, 'Type filtering must fetch all matching documents, starting at page one')
    dialog().querySelector('.metric-produced').click()
    await wait(() => settled() && calls.at(-1).params.movementType === 'produced')
    assert(rows().length === 15, 'Produced filter must include only linked production documents')
    dialog().querySelector('.movement-reset').click()
    await wait(() => settled() && rows().length === 50)
    const beforeSearch = calls.length
    search('D'); search('DOC'); search('DOC-001')
    await pause(100)
    assert(calls.length === beforeSearch, 'Typing must be debounced')
    await wait(() => settled() && calls.at(-1).params.keyword === 'DOC-001')
    assert(calls.length === beforeSearch + 1 && rows().length === 1 && rows()[0].textContent.includes('DOC-001'), 'Search must find documents outside loaded pages with one request')
    dialog().querySelector('.movement-clear').click()
    await wait(() => settled() && rows().length === 50)
    dialog().querySelector('.movement-date-sort').click()
    await wait(() => settled() && calls.at(-1).params.sortDirection === 'asc')
    assert(rows()[0].textContent.includes('DOC-001') && calls.at(-1).params.page === 1, 'Date sorting must request a globally sorted page')
    assert(dialog().querySelector('tfoot').textContent.includes('本页合计'), 'The page subtotal must be explicitly labeled')
    assert(dialog().querySelector('.movement-export').textContent.includes('导出本页'), 'CSV export must identify its page scope')
    const footer = dialog().querySelector('.movement-pagination').getBoundingClientRect()
    assert(footer.bottom <= dialog().getBoundingClientRect().bottom && footer.top >= 0, 'The pager must remain visible below the scrolling table')
    dialog().style.width = '360px'
    await nextTick()
    const narrowPager = dialog().querySelector('.movement-pagination')
    assert(narrowPager.scrollWidth <= narrowPager.clientWidth, 'Pager controls must wrap inside a narrow dialog')
    dialog().style.width = ''
    delayMs = 600
    search('DOC-002')
    await wait(() => calls.at(-1).params.keyword === 'DOC-002')
    const obsolete = calls.at(-1)
    delayMs = 0
    search('DOC-003')
    dialog().querySelector('.metric-all').click()
    await wait(() => settled() && calls.at(-1).params.keyword === 'DOC-003')
    assert(obsolete.signal.aborted && rows()[0].textContent.includes('DOC-003'), 'New queries must abort obsolete requests')
    await pause(650)
    assert(rows().length === 1 && rows()[0].textContent.includes('DOC-003'), 'A late response must never overwrite the newest query')
    delayMs = 400
    search('DOC-004')
    await wait(() => calls.at(-1).params.keyword === 'DOC-004')
    const pending = calls.at(-1)
    button('关闭').click()
    await nextTick()
    assert(!dialog() && pending.signal.aborted, 'Closing the dialog must cancel its pending request')
    await pause(450)
    delayMs = 0
    await open()
    assert(rows().length === 20 && calls.at(-1).params.keyword === '' && calls.at(-1).params.sortDirection === 'desc', 'Reopening must reset to twenty records with no stale filters')
    button('关闭').click()
    await nextTick()
    result.checks.push(mode + ': paging, 20/30/50, source dates, full totals, search debounce, filters, sorting, pager layout, request cancellation')
  }
  assert(result.errors.length === 0, 'Inventory interactions must not report runtime errors')
  result.pass = true
} catch (error) {
  result.errors.push(String(error.stack || error))
  result.pass = false
}
app.unmount()
document.querySelector('#result').textContent = JSON.stringify(result)
</script></body></html>`

const profile = await mkdtemp(join(tmpdir(), 'inventory-movement-pagination-'))
const server = await createServer({
  root,
  server: { host: '127.0.0.1', port: 0, open: false },
  plugins: [{ name: 'inventory-movement-pagination-check', configureServer(server) {
    server.middlewares.use('/__movement-pagination-check', async (req, res, next) => {
      try {
        res.setHeader('Content-Type', 'text/html; charset=utf-8')
        res.end(await server.transformIndexHtml('/__movement-pagination-check', html))
      } catch (error) { next(error) }
    })
  } }]
})
try {
  await server.listen()
  const child = spawn(browserPath, [
    '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--disable-extensions', '--user-data-dir=' + profile,
    '--window-size=1600,900', '--remote-debugging-port=0',
    'http://127.0.0.1:' + server.httpServer.address().port + '/__movement-pagination-check'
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
      socket.addEventListener('open', resolve, { once: true })
      socket.addEventListener('error', reject, { once: true })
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
    for (let index = 0; index < 300; index++) {
      const response = await send('Runtime.evaluate', {
        expression: 'document.querySelector("#result")?.textContent', returnByValue: true
      })
      result = response.result?.value
      if (result && result !== 'pending') break
      await new Promise(resolve => setTimeout(resolve, 100))
    }
    console.log('inventory-movement-pagination: ' + (result || stderr.slice(-2000)))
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
