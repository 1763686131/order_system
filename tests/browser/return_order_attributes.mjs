import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../../', import.meta.url))
const browserPath = [process.env.CHROME_BIN,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', '/usr/bin/chromium'
].find(path => path && existsSync(path))
assert.ok(browserPath, 'Set CHROME_BIN to an installed Chromium browser')

const route = '/__return-order-attributes-check'
const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<div id="app"></div><pre id="result">pending</pre><script type="module">
import { createApp, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import ReturnOrderList from '/src/views/admin/sales/ReturnOrderList.vue'
import request from '/src/api/request.js'
const result = { pass: false, checks: [], errors: [] }
window.addEventListener('error', event => result.errors.push(event.message))
window.addEventListener('unhandledrejection', event => result.errors.push(String(event.reason)))
const assert = (condition, message) => { if (!condition) throw new Error(message) }
const waitFor = async (read, message) => {
  for (let i = 0; i < 150; i++) {
    if (read()) return read()
    await new Promise(resolve => setTimeout(resolve, 20))
  }
  throw new Error(message)
}
const summaries = [1, 2].map(id => ({ id, returnNumber: 'TH-' + id,
  originalOrderNumber: 'SALE-' + id, returnDate: '2026-12-18', customerName: '客户' + id,
  goodsName: '棒棒糖', totalQuantity: 3, totalAmount: 6, units: '支', status: 'draft' }))
const details = {
  1: { items: [
    { id: 11, goodsName: '棒棒糖', specification: '100支/箱', variantId: 3, variantName: '草莓味', unit: '支', quantity: 2, price: 2, taxIncludedAmount: 4 },
    { id: 12, goodsName: '纸袋', specification: '小号', variantId: 0, variantName: '', unit: '只', quantity: 1, price: 2, taxIncludedAmount: 2 }
  ] },
  2: { items: [{ id: 21, goodsName: '棒棒糖', specification: '100支/箱', variantId: 4, variantName: '葡萄味', unit: '支', quantity: 1 }] }
}
let fail = false
let defer = false
let finishDeferred
request.defaults.adapter = async config => {
  let data
  if (config.url === '/returns') data = summaries
  else if (/^\\/returns\\/[12]$/.test(config.url)) {
    if (fail) throw new Error('模拟明细读取失败')
    if (defer) {
      defer = false
      await new Promise(resolve => { finishDeferred = resolve })
    }
    data = details[Number(config.url.split('/').pop())]
  } else throw new Error('Unexpected request: ' + config.url)
  return { config, data, status: 200, statusText: 'OK', headers: {} }
}
const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/', component: {} }] })
const app = createApp(ReturnOrderList).use(router)
app.config.errorHandler = error => result.errors.push(String(error.stack || error))
await router.push('/')
app.mount('#app')
const open = id => [...document.querySelectorAll('.record-row')].find(row => row.textContent.includes('TH-' + id)).click()
const close = () => document.querySelector('.detail-modal-close').click()
const cells = () => [...document.querySelectorAll('.return-items-table tbody tr')].map(row => [...row.querySelectorAll('td')].map(cell => cell.textContent.trim()))
try {
  await waitFor(() => document.querySelectorAll('.record-row').length === 2, 'Return summaries must load')
  open(1)
  await waitFor(() => cells().length === 2 && cells()[0][3] === '草莓味', 'Opening details must fetch attribute snapshots')
  const headings = [...document.querySelectorAll('.return-items-table th')].map(cell => cell.textContent)
  assert(headings[2] === '型号编码' && headings[3] === '属性/规格', 'Attribute/specification must appear directly after model code')
  assert(cells()[0][2] === '100支/箱' && cells()[1][3] === '无', 'Keep specifications separate and show no attribute explicitly')
  result.checks.push('detail fetch, separate specification and attribute columns, no attribute display')
  close()
  fail = true
  open(1)
  await waitFor(() => document.querySelector('.return-items-table [role="alert"]'), 'Failed reads must show an error')
  assert(cells().length === 1, 'A failed read must not display stale item attributes')
  fail = false
  document.querySelector('.return-items-table button').click()
  await waitFor(() => cells()[0]?.[3] === '草莓味', 'Retry must restore full item details')
  result.checks.push('read error and retry')
  close()
  defer = true
  open(1)
  await waitFor(() => finishDeferred, 'First detail request must be pending')
  close()
  open(2)
  await waitFor(() => cells()[0]?.[3] === '葡萄味', 'Second order detail must load')
  finishDeferred()
  await nextTick()
  await new Promise(resolve => setTimeout(resolve, 50))
  assert(cells().length === 1 && cells()[0][3] === '葡萄味', 'A stale response must not overwrite the current order attributes')
  result.checks.push('stale detail responses ignored')
  assert(!result.errors.length, result.errors.join('\\n'))
  result.pass = true
} catch (error) { result.error = String(error.stack || error) }
finally { app.unmount(); document.querySelector('#result').textContent = JSON.stringify(result) }
</script></html>`

const unexpected = []
const server = await createServer({ root, server: { host: '127.0.0.1', port: 0, open: false },
  plugins: [{ name: 'return-order-attributes-check', configureServer(vite) {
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
const profile = await mkdtemp(join(tmpdir(), 'return-order-attributes-'))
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
  for (let i = 0; i < 200; i++) {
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
