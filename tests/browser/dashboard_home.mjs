import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdir, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve, sep } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

// node tests/browser/dashboard_home.mjs [--preview] [--measure]
const root = fileURLToPath(new URL('../../', import.meta.url))
const preview = process.argv.includes('--preview')
const measure = process.argv.includes('--measure')
const previewDir = join(root, 'dashboard-preview.local')
const browserPath = [
  process.env.CHROME_BIN,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/chromium',
  '/usr/bin/google-chrome'
].find(path => path && existsSync(path))
if (!browserPath) throw new Error('Set CHROME_BIN to an installed Chromium browser')

const html = `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>后台首页 · 模拟数据验证</title></head><body><div id="app"></div>
<script type="module">
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { createRouter, createWebHistory, RouterView } from 'vue-router'
import Admin from '/src/views/Admin.vue'
import Dashboard from '/src/views/admin/Dashboard.vue'
import OrderList from '/src/views/admin/sales/UnifiedOrderList.vue'
import tableLayout from '/src/directives/tableLayout.js'
import request from '/src/api/request.js'
import { useUserStore } from '/src/stores/user.js'
import { useOrderSelectionStore } from '/src/stores/orderSelection.js'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS } from '/src/utils/adminAccess.js'
import '/src/assets/styles/main.css'
import '/src/assets/styles/resizable-columns.css'

const fixture = new URLSearchParams(location.search).get('fixture')
const errors = []
const calls = []
window.addEventListener('error', event => errors.push(event.message))
window.addEventListener('unhandledrejection', event => errors.push(String(event.reason)))
window.EventSource = undefined
let failInventory = fixture === 'retry'
const purchaseOnly = fixture === 'purchase'
const dateAt = (daysAgo, hours) => {
  const value = new Date()
  value.setDate(value.getDate() - daysAgo)
  return [value.getFullYear(), String(value.getMonth() + 1).padStart(2, '0'),
    String(value.getDate()).padStart(2, '0')].join('-') + ' ' + String(hours).padStart(2, '0') + ':15:00'
}
const orderGroups = [
  ['pending', 0, 6], ['completed', 0, 5], ['shipped', 0, 4], ['shipped', 1, 5]
]
const sales = orderGroups.flatMap(([status, audit, count], group) => Array.from({ length: count }, (_, index) => {
  const date = dateAt((index * 3 + group) % 7, 8 + (index + group) % 9)
  const amount = 560 + (index * 781 + group * 323) % 9000
  return { id: group * 10 + index + 1, order_number: 'DEMO-' + group + '-' + index, order_client: '演示客户',
    order_date: date.slice(0, 10), date, completed_date: date, shipped_date: date,
    store_id: 1, status, audit_state: audit, total_amount: amount,
    order_goods: [{ product_id: 1, product_name: '演示商品', quantity: 1, price: amount }] }
}))
sales.push({ ...sales[11], id: 99, order_number: 'DEMO-INCOMPLETE', order_goods: [] })
const inactiveOrder = { ...sales[0], id: 100, store_id: 2, order_number: 'DEMO-INACTIVE' }
const pendingOrders = sales.slice(0, 6).map(order => order.order_number)
const logisticsOrders = sales.slice(6, 11).map(order => order.order_number)
const auditOrders = sales.slice(11, 15).map(order => order.order_number)
const products = { total: 126, enabled: 118, disabled: 8, lowStock: 3 }
const employees = Array.from({ length: 18 }, (_, index) => ({
  employmentStatus: index < 16 ? 'active' : 'inactive', accountStatus: index < 15 ? 'active' : 'disabled'
}))
const responses = new Map([
  ['/admin/dashboard/inventory', { success: true, inventoryAmount: 428650.8, products }],
  ['/admin/dashboard/purchase-todos', { success: true, overdueReceipts: purchaseOnly ? null : 2, pendingSupplier: 4 }],
  ['/admin/employees', { employees }],
  ['/stores', [{ id: 1, name: '演示门店', status: 'active' }, { id: 2, name: '停用门店', status: 'inactive' }]],
  ['/warehouses', []], ['/products/inventory', []],
  ['/logistics-shipments', [{ id: 101, shipment_no: 'DEMO-SHIPMENT', shipped_date: dateAt(0, 9), store_id: 1 }]],
  ['/admin/notifications', { notifications: [] }], ['/admin/messages/conversations', { conversations: [] }],
  ['/admin/peer-transfers/pending', { transfers: [] }],
  ['/settings/logistics-copy', { success: true, data: {} }],
  ['/settings/logistics-copy/resolve', { success: true, data: { fields: null } }]
])
request.defaults.adapter = async config => {
  const { method, url, params } = config
  calls.push({ method, url, activeOnly: params?.activeStoresOnly === 1 })
  if (method !== 'get' || (!responses.has(url) && url !== '/orders' && !url.endsWith('/unread-count'))) {
    const message = 'Unexpected fixture request: ' + method + ' ' + url
    errors.push(message)
    throw new Error(message)
  }
  if (url === '/admin/dashboard/inventory' && failInventory) throw new Error('模拟库存加载失败')
  const data = url === '/orders' ? (params?.activeStoresOnly === 1 ? sales : [...sales, inactiveOrder])
    : responses.get(url) ?? { unreadCount: 0 }
  return { config, data: structuredClone(data), status: 200, statusText: 'OK', headers: {} }
}

const Empty = { render: () => null }
const router = createRouter({ history: createWebHistory(), routes: [{ path: '/admin', component: Admin, children: [
  { path: 'dashboard', name: 'admin-dashboard', component: Dashboard },
  { path: 'sales', name: 'admin-sales', component: OrderList, props: { mode: 'finance' } },
  { path: 'sales/logistics', name: 'admin-sales-logistics', component: OrderList, props: { mode: 'logistics' } },
  { path: 'sales/create', name: 'admin-sales-create', component: Empty },
  { path: 'inventory', name: 'admin-inventory', component: Empty },
  { path: 'inventory/materials', name: 'admin-inventory-materials', component: Empty },
  { path: 'purchase/inbound', name: 'admin-purchase-inbound', component: Empty },
  { path: 'hr/employees', component: Empty },
  { path: 'settings', name: 'admin-settings', component: Empty }
] }] })
const pinia = createPinia()
useUserStore(pinia).$patch({ id: 9001, username: 'dashboard-fixture', name: '预览账号', canAccessAdmin: true,
  isSuperAdmin: !purchaseOnly, allStores: !purchaseOnly, allWarehouses: !purchaseOnly,
  permissions: purchaseOnly ? ['admin.route.dashboard', ADMIN_ROUTE_BRANCH_PERMISSIONS.PURCHASE.INBOUND] : [] })
const selectionStore = useOrderSelectionStore(pinia)
createApp(RouterView).use(pinia).use(router).directive('table-layout', tableLayout)
  .directive('resizable-columns', tableLayout).mount('#app')

const assert = (condition, message) => { if (!condition) throw new Error(message) }
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
const waitFor = async (predicate, message) => {
  for (let index = 0; index < 150; index++) {
    const result = predicate()
    if (result) return result
    await pause(50)
  }
  throw new Error(message)
}
const text = node => node?.textContent.trim().replace(/\\s+/g, ' ') ?? ''
const page = () => document.querySelector('.dashboard-page')
const card = label => [...(page()?.querySelectorAll('h2') ?? [])].find(heading => text(heading) === label)?.closest('section')
const refresh = () => [...(page()?.querySelectorAll('button') ?? [])].find(button => text(button).includes('刷新数据'))
const todoLink = value => card('业务待办')?.querySelector('a[href*="dashboardTodo=' + value + '"]')
const rows = () => [...document.querySelectorAll('.records-table tbody tr.record-row .document-link')].map(text)
const dashboardUrls = ['/orders', '/admin/employees', '/admin/dashboard/inventory', '/admin/dashboard/purchase-todos']
const dashboardCalls = () => calls.filter(call => dashboardUrls.includes(call.url))
const desktopFitFixture = fixture === 'wide' || fixture === 'desktop'
const panelTitles = ['业务待办', '订单趋势', '商品概览', '员工概览', '快捷入口']
const main = () => page()?.closest('main')

const measureCollapsed = () => {
  const scroller = main()
  const mainBox = scroller.getBoundingClientRect()
  const panelBoxes = [page().querySelector('header'), page().querySelector('.summary-grid'), ...panelTitles.map(card)]
    .map(panel => panel.getBoundingClientRect())
  const mainLeft = mainBox.left + scroller.clientLeft
  return {
    leftGutter: Math.round(Math.min(...panelBoxes.map(box => box.left)) - mainLeft),
    rightGutter: Math.round(mainLeft + scroller.clientWidth - Math.max(...panelBoxes.map(box => box.right))),
    overflow: scroller.scrollHeight - scroller.clientHeight,
    spaceBelowPanels: Math.round(mainBox.top + scroller.clientHeight - Math.max(...panelBoxes.map(box => box.bottom)))
  }
}

const checkTrendDetails = async () => {
  const trend = card('订单趋势')
  const details = trend.querySelector('details')
  assert(details && !details.open, 'Trend data must be collapsed by default')
  const day = [...trend.querySelectorAll('button')].find(button => text(button) === '日')
  assert(day, 'Day mode is required to exercise all 24 trend data rows')
  day.click()
  const summary = details.querySelector('summary')
  summary.click()
  const lastRow = await waitFor(() => {
    const rows = details.querySelectorAll('tbody tr')
    return details.open && rows.length === 24 && rows[23]
  }, 'Opening day trend data should expose all 24 rows')
  const scroller = main()
  assert(scroller.scrollHeight > scroller.clientHeight, 'Trend details should be able to extend the scrollable page')
  lastRow.scrollIntoView({ block: 'end', behavior: 'instant' })
  assert(scroller.scrollTop > 0 && lastRow.getBoundingClientRect().bottom <= scroller.getBoundingClientRect().bottom + 1, 'The last trend row should be reachable by scrolling')
  summary.click()
  await waitFor(() => !details.open && scroller.scrollHeight <= scroller.clientHeight + 1, 'Closing trend data should restore single-screen fit')
}

window.dashboardTest = {
  fixture,
  measureCollapsed,
  async ready() {
    await router.isReady()
    await waitFor(() => card('业务待办') && card('订单趋势'), 'Homepage cards did not render')
    if (purchaseOnly) await waitFor(() => card('业务待办').textContent.includes('已入库待补供应商'), 'Purchase-only list did not render')
    else if (fixture === 'retry') await waitFor(() => [...page().querySelectorAll('button')].some(button => text(button).includes('重试')), 'No module retry appeared')
    else await waitFor(() => todoLink('audit') && !refresh()?.disabled, 'Homepage data did not finish loading')
  },
  async check() {
    const checks = []
    const todo = card('业务待办')
    const trend = card('订单趋势')
    const narrow = innerWidth === 375
    const workColumns = () => {
      const todoBounds = todo.getBoundingClientRect()
      const trendBounds = trend.getBoundingClientRect()
      assert(page().scrollWidth <= page().clientWidth + 1, 'Homepage overflows horizontally')
      if (page().clientWidth < 820) {
        assert(todoBounds.bottom <= trendBounds.top && (todo.compareDocumentPosition(trend) & Node.DOCUMENT_POSITION_FOLLOWING), 'In one column the to-do list must be earlier both visually and semantically')
        return 'one column'
      }
      assert(Math.abs(todoBounds.top - trendBounds.top) < 2 && Math.abs(todoBounds.left - trendBounds.left) > 100, 'Desktop work areas should sit side by side')
      return 'two columns'
    }
    if (purchaseOnly) {
      assert(dashboardCalls().map(call => call.url).join() === '/admin/dashboard/purchase-todos', 'Purchase only must fetch only its authorized dataset')
      assert(todo.querySelector('a[href*="todo=pending-supplier"]'), 'Purchase-only role needs its own pending-supplier link')
      assert(!todo.textContent.includes('待处理订单') && !page().querySelector('a[href="/admin/sales/create"]'), 'Unauthorized sales controls must not render')
      checks.push('purchase-only role')
    } else if (fixture === 'retry') {
      const retries = [...page().querySelectorAll('button')].filter(button => !button.disabled && text(button).includes('重试'))
      assert(retries.length === 1, 'A failed inventory request must offer a single retry')
      const before = dashboardCalls().length
      failInventory = false
      retries[0].click()
      await waitFor(() => todo.querySelector('a[href*="stockStatus=alert"]'), 'Inventory retry did not restore the stock alert')
      assert(dashboardCalls().slice(before).map(call => call.url).join() === '/admin/dashboard/inventory', 'Inventory retry must not reload successful modules')
      checks.push('section-specific retry')
    } else if (fixture === 'short-desktop') {
      assert(innerWidth === 1366 && innerHeight === 768, 'The shorter desktop fixture must run at 1366×768')
      const dimensions = measureCollapsed()
      const lastPanel = card('快捷入口')
      lastPanel.scrollIntoView({ block: 'end', behavior: 'instant' })
      assert(lastPanel.getBoundingClientRect().bottom <= main().getBoundingClientRect().bottom + 1, 'A shorter desktop must allow scrolling to the last card')
      checks.push(workColumns(), 'reachable bottom cards ' + JSON.stringify(dimensions))
    } else if (fixture === 'compact' || fixture === 'landscape') {
      if (fixture === 'compact') {
        assert(page().clientWidth >= 820 && page().clientWidth <= 900, 'The expanded sidebar should leave 820–900px of actual dashboard content')
      } else {
        assert(innerWidth === 760 && innerHeight === 375, 'The landscape fixture must run at 760×375')
      }
      checks.push(workColumns())
    } else {
      const ordersRequest = dashboardCalls().find(call => call.url === '/orders')
      assert(ordersRequest?.activeOnly, 'Homepage counts must use the active-store order scope')
      assert(text(page().querySelector('h1')) === '经营概览', 'Homepage title is missing')
      const createAction = page().querySelector('header a[href="/admin/sales/create"]')
      assert(createAction && refresh(), 'Page header needs the create and refresh actions')
      checks.push(workColumns())
      if (narrow) {
        assert([createAction, refresh()].every(action => action.getBoundingClientRect().height >= 44), 'Mobile header actions need at least a 44px target')
      }
      checks.push(narrow ? '375px and action targets' : 'desktop work area and actions')

      if (desktopFitFixture) {
        const [width, height] = fixture === 'wide' ? [1920, 919] : [1440, 900]
        assert(innerWidth === width && innerHeight === height, 'The browser viewport must match the desktop fixture')
        const dimensions = measureCollapsed()
        const layout = JSON.stringify(dimensions)
        assert(page().querySelectorAll('.summary-grid article').length === 4, 'All four headline metrics must remain on the page')
        assert(card('业务待办').querySelectorAll('.todo-row').length === 6, 'One-screen layout must fit all six active to-do rows')
        assert(dimensions.leftGutter >= 11 && dimensions.leftGutter <= 17 && dimensions.rightGutter >= 11 && dimensions.rightGutter <= 17, 'Expected approximately 12–16px main gutters: ' + layout)
        assert(dimensions.overflow <= 1 && dimensions.spaceBelowPanels >= -1, 'All panels must fit within the scrolling main viewport by default: ' + layout)
        assert(main().scrollWidth <= main().clientWidth + 1, 'The desktop main viewport must not scroll horizontally')
        await checkTrendDetails()
        checks.push('one-screen fit ' + layout, 'expanded trend data scrolls')
      }

      const beforeRefresh = dashboardCalls().length
      refresh().click()
      await waitFor(() => dashboardCalls().length >= beforeRefresh + dashboardUrls.length && refresh() && !refresh().disabled, 'Full refresh did not finish')
      assert(dashboardCalls().slice(beforeRefresh).map(call => call.url).sort().join() === dashboardUrls.slice().sort().join(), 'Full refresh must request each authorized dataset once')
      checks.push('full refresh')

      for (const [key, path, expected] of [
        ['pending', '/admin/sales', pendingOrders],
        ['logistics', '/admin/sales/logistics', logisticsOrders],
        ['audit', '/admin/sales', auditOrders]
      ]) {
        const link = await waitFor(() => todoLink(key), 'Missing dashboard link: ' + key)
        assert(new URL(link.href).pathname === path, 'Unexpected target for ' + key)
        assert(text(link.querySelector('.todo-count')) === String(expected.length), 'Homepage row count should match the list: ' + key)
        selectionStore.setSelectedIds(key === 'logistics' ? 'logistics' : 'finance', 9001, [sales.at(-2).id])
        link.click()
        await waitFor(() => rows().length > 0 && router.currentRoute.value.query.dashboardTodo === key, 'Dashboard filter did not land: ' + key)
        assert(rows().slice().sort().join() === expected.slice().sort().join(), 'Filtered sales rows do not match the dashboard count: ' + key)
        assert(![...document.querySelectorAll('.records-table tbody input:checked')].length, 'An earlier selection must not leak into a dashboard filter')
        const clear = [...document.querySelectorAll('button')].find(button => (button.getAttribute('aria-label') ?? '').includes('清除') && (button.getAttribute('aria-label') ?? '').includes('待办'))
        assert(clear, 'The landing list needs a visible clear-filter control')
        clear.click()
        await waitFor(() => !router.currentRoute.value.query.dashboardTodo && rows().length > expected.length, 'Clearing the dashboard filter must restore normal records')
        if (key !== 'logistics') assert(document.querySelector('.records-table tbody input:checked'), 'Clearing the dashboard filter should restore the original selection')
        await router.push('/admin/dashboard')
        await this.ready()
      }
      checks.push('landing list counts, clear filter, and isolated selections')
    }
    assert(errors.length === 0, JSON.stringify(errors))
    return checks
  }
}
</script></body></html>`

const profile = await mkdtemp(join(tmpdir(), 'order-dashboard-home-'))
const server = await createServer({
  root,
  server: { host: '127.0.0.1', port: 0, open: false, hmr: false },
  plugins: [{
    name: 'dashboard-home-fixture',
    configureServer(vite) {
      vite.middlewares.use('/admin/dashboard', async (req, res, next) => {
        if (req.method !== 'GET') return next()
        try {
          res.setHeader('Content-Type', 'text/html; charset=utf-8')
          res.end(await vite.transformIndexHtml('/admin/dashboard', html))
        } catch (error) { next(error) }
      })
    }
  }]
})

const waitFor = async (fn, message) => {
  for (let index = 0; index < 150; index++) {
    const result = await fn()
    if (result) return result
    await delay(100)
  }
  throw new Error(message)
}

try {
  await server.listen()
  const browser = spawn(browserPath, [
    '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--disable-extensions', '--remote-debugging-port=0',
    '--user-data-dir=' + profile, 'about:blank'
  ], { windowsHide: true })
  let launchError
  let stderr = ''
  browser.stderr.on('data', data => { stderr = (stderr + data).slice(-2000) })
  const closed = new Promise(done => {
    browser.on('error', error => { launchError = error; done() })
    browser.on('close', done)
  })
  let socket
  let send
  try {
    const debugPort = await waitFor(async () => {
      if (launchError) throw launchError
      if (browser.exitCode !== null) throw new Error('Chromium exited: ' + stderr)
      try { return Number((await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0]) }
      catch { return null }
    }, 'Chromium did not publish its test debugging port')
    const tabs = await (await fetch('http://127.0.0.1:' + debugPort + '/json/list')).json()
    socket = new WebSocket(tabs.find(tab => tab.type === 'page').webSocketDebuggerUrl)
    await new Promise((done, reject) => {
      const timer = setTimeout(() => reject(new Error('Chromium connection timed out')), 10000)
      socket.addEventListener('open', () => { clearTimeout(timer); done() }, { once: true })
      socket.addEventListener('error', () => { clearTimeout(timer); reject(new Error('Chromium connection failed')) }, { once: true })
    })
    let nextId = 0
    send = (method, params = {}) => new Promise((done, reject) => {
      const id = ++nextId
      const timeout = setTimeout(() => { socket.removeEventListener('message', onMessage); reject(new Error(method + ' timed out')) }, 18000)
      const onMessage = event => {
        const response = JSON.parse(event.data)
        if (response.id !== id) return
        clearTimeout(timeout)
        socket.removeEventListener('message', onMessage)
        if (response.error) reject(new Error(JSON.stringify(response.error)))
        else done(response.result)
      }
      socket.addEventListener('message', onMessage)
      socket.send(JSON.stringify({ id, method, params }))
    })
    const evaluate = async (expression, awaitPromise = false) => {
      const result = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise })
      if (result.exceptionDetails) throw new Error(result.result?.description || result.exceptionDetails.text)
      return result.result.value
    }
    const port = server.httpServer.address().port
    if (preview) await mkdir(previewDir, { recursive: true })
    const desktopCases = [['wide', 1920, 919], ['desktop', 1440, 900]]
    const testCases = measure ? desktopCases : [...desktopCases, ['short-desktop', 1366, 768],
      ['mobile', 375, 900], ['compact', 1080, 780], ['landscape', 760, 375],
      ['purchase', 1200, 850], ['retry', 1200, 850]
    ]
    for (const [name, width, height] of testCases) {
      await send('Emulation.setDeviceMetricsOverride', { width, height, mobile: name === 'mobile' || name === 'landscape', deviceScaleFactor: 1 })
      await send('Page.navigate', { url: 'http://127.0.0.1:' + port + '/admin/dashboard?fixture=' + name })
      await waitFor(() => evaluate('window.dashboardTest?.fixture === ' + JSON.stringify(name)), 'Fixture script did not finish loading: ' + name)
      await evaluate('window.dashboardTest.ready()', true)
      if (preview || measure) await evaluate('document.fonts.ready.then(() => true)', true)
      if (measure) {
        console.log(name + ': ' + JSON.stringify(await evaluate('window.dashboardTest.measureCollapsed()')))
        continue
      }
      const screenshot = preview && name === 'wide' ? await send('Page.captureScreenshot', { format: 'png' }) : null
      const checks = await evaluate('window.dashboardTest.check()', true)
      assert.ok(checks.length)
      if (screenshot) await writeFile(join(previewDir, 'compact-desktop.png'), Buffer.from(screenshot.data, 'base64'))
      console.log(name + ': ' + checks.join('; '))
    }
    if (preview) console.log('Synthetic previews: ' + previewDir)
  } finally {
    if (send && socket?.readyState === WebSocket.OPEN) {
      await Promise.race([send('Browser.close').catch(() => {}), delay(1000)])
    }
    socket?.close()
    if (browser.exitCode === null && !launchError) browser.kill()
    await closed
  }
} finally {
  await server.close()
  if (!resolve(profile).toLowerCase().startsWith((resolve(tmpdir()) + sep).toLowerCase())) {
    throw new Error('Refusing to clean a profile outside the temp directory')
  }
  await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
