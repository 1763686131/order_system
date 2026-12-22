import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { mkdtemp, readFile, rm } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../../', import.meta.url))
const browserPath = [
  process.env.CHROME_BIN,
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  '/usr/bin/chromium'
].find(path => path && existsSync(path))
if (!browserPath) throw new Error('Set CHROME_BIN to an installed Chromium browser')

const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<div id="app"></div><pre id="result">pending</pre>
<script type="module">
import { createApp, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import Admin from '/src/views/Admin.vue'
import Settings from '/src/views/admin/system/Settings.vue'
import MaterialOutboundList from '/src/views/admin/products/MaterialOutboundList.vue'
import tableLayout from '/src/directives/tableLayout.js'
import request from '/src/api/request.js'
import { useUserStore } from '/src/stores/user.js'
import '/src/assets/styles/main.css'

const errors = []
const checks = []
window.addEventListener('error', event => errors.push(event.message))
window.addEventListener('unhandledrejection', event => errors.push(String(event.reason)))
window.EventSource = undefined
let confirm = false
window.confirm = () => confirm

const calls = []
let switches = { allowNegativeStock: true, allowNegativeRawMaterial: true, attributeStockMerged: true }
let paths = {
  reportPath: '/reports', documentPath: '/documents', receiptPath: '/receipts',
  receiptAttachmentPath: '/receipts/attachments', paymentAttachmentPath: '/payments',
  bankCardBgPath: '/cards/backgrounds', bankIconPath: '/cards/icons', databaseBackupPath: '/app/Backup/data'
}
const chosenPaths = Object.fromEntries(Object.keys(paths).map(key => [key, '/data/' + key]))
let invoice = false
let logRetentionDays = null
let databaseBackupIntervalDays = 7
let failSecurityRead = true
let finishSecuritySave
const securitySavedMessage = '安全设置已保存，日志保留策略已更新'
let personnel = { salesDepartmentId: null, purchaseDepartmentId: null }
const departments = [{ id: 3, name: '总经办' }, { id: 2, name: '财务部' }, { id: 1, name: '销售部' },
  ...['仓储部', '人事行政', '生产部', '运营部', '质量部', '工程部'].map((name, index) => ({ id: index + 4, name }))]
const personnelSavedMessage = '单据人员部门绑定已保存'
let numberRules = [
  { type: 'sales_order', label: '销售订单', prefix: 'ZG', dateParts: ['year', 'month', 'day'], digits: 3, mode: 'daily' },
  { type: 'purchase_order', label: '采购订单', prefix: 'CG', dateParts: ['year', 'month', 'day'], digits: 4, mode: 'total' }
]
let finishRuleSave
const ruleSavedMessage = '销售订单编号规则已更新'
let ai = { provider: 'test', baseUrl: 'https://mock.invalid/v1', model: 'test-model', configured: false,
  activeProvider: 'test', activeConfigured: false, providers: [{ id: 'test', name: '测试服务商' }] }
let sessions = Array.from({ length: 23 }, (_, index) => ({
  id: index + 1, deviceName: '测试设备-' + (index + 1), currentSession: index === 0,
  status: index > 1 ? 'expired' : 'active', username: 'tester', ipAddress: '192.0.2.' + (index + 1),
  browser: 'Chromium', operatingSystem: 'Test', sessionKind: index === 1 ? 'touch' : 'admin'
}))
const directoryStatus = { is_directory: true, readable: true, writable: true }
request.defaults.adapter = async config => {
  const method = config.method.toUpperCase()
  const url = config.url
  const body = config.data ? JSON.parse(config.data) : undefined
  calls.push({ method, url, body })
  let data
  if (url === '/settings/parameters') {
    if (method === 'PUT') switches = { ...body }
    data = { success: true, data: switches }
  } else if (url === '/settings/security') {
    if (method === 'GET' && failSecurityRead) throw new Error('模拟安全设置加载失败')
    if (method === 'PUT') {
      const accepted = await new Promise(resolve => { finishSecuritySave = resolve })
      finishSecuritySave = null
      if (accepted) {
        if (Object.hasOwn(body, 'operationLogRetentionDays')) logRetentionDays = body.operationLogRetentionDays
        if (Object.hasOwn(body, 'databaseBackupIntervalDays')) databaseBackupIntervalDays = body.databaseBackupIntervalDays
      }
      data = accepted ? { success: true, message: securitySavedMessage, data: { operationLogRetentionDays: logRetentionDays, databaseBackupIntervalDays } }
        : { success: false, message: '模拟安全设置保存失败' }
    } else data = { success: true, data: { operationLogRetentionDays: logRetentionDays, databaseBackupIntervalDays } }
  } else if (url === '/settings/paths') {
    if (method === 'PUT') paths = { ...body }
    data = { success: true, data: { ...paths, reportPathDefault: '/reports', reportStatus: directoryStatus, databaseBackupStatus: directoryStatus } }
  } else if (url === '/settings/paths/test') {
    data = { success: true, data: directoryStatus }
  } else if (url === '/settings/directories') {
    const path = config.params?.path || ''
    data = { success: true, data: { path, message: path ? '读取成功' : '请选择服务器目录',
      parent_path: path ? '/data' : '', directories: path ? [] : Object.values(chosenPaths).map(path => ({ name: path, path })) } }
  } else if (url === '/settings/ai') {
    if (method === 'PUT') {
      ai = { ...ai, baseUrl: body.baseUrl, model: body.model, activeConfigured: true, configured: true, maskedApiKey: 'sk-****' }
    }
    data = { success: true, data: ai }
  } else if (url === '/supplier-finance/rules') {
    if (method === 'PUT') invoice = body.paymentRequireInvoice
    data = { paymentRequireInvoice: invoice }
  } else if (url === '/settings/document-personnel') {
    if (method === 'PUT') personnel = { ...personnel, ...body }
    data = { success: true, message: personnelSavedMessage, data: { ...personnel, departments } }
  } else if (url === '/settings/document-numbers') {
    if (method === 'PUT') {
      const accepted = await new Promise(resolve => { finishRuleSave = resolve })
      finishRuleSave = null
      if (accepted) numberRules = numberRules.map(rule => ({ ...rule, ...body.rules.find(item => item.type === rule.type) }))
      data = accepted ? { success: true, message: ruleSavedMessage, data: { rules: numberRules } }
        : { success: false, message: '规则保存失败，请重试' }
    } else {
      data = { success: true, data: { rules: numberRules } }
    }
  } else if (url === '/settings/login-devices') {
    data = { success: true, data: sessions }
  } else if (url.startsWith('/settings/login-devices/')) {
    const id = Number(url.split('/')[3])
    sessions = method === 'DELETE' ? sessions.filter(item => item.id !== id)
      : sessions.map(item => item.id === id ? { ...item, status: 'revoked' } : item)
    data = { success: true }
  } else if (url === '/admin/notifications') data = { notifications: [] }
  else if (url === '/admin/messages/conversations') data = { conversations: [] }
  else if (url === '/admin/peer-transfers/pending') data = { transfers: [] }
  else if (url.endsWith('/unread-count')) data = { unreadCount: 0 }
  else if (url === '/settings/logistics-copy') data = { success: true, data: {} }
  else if (url === '/material-outbounds') data = []
  else if (url === '/material-outbound-settings') data = { stores: [], warehouses: [], products: [], allowedProductIds: [] }
  else {
    errors.push('Unexpected API call: ' + method + ' ' + url)
    throw new Error('Unmocked URL: ' + url)
  }
  return { config, data, status: 200, statusText: 'OK', headers: {} }
}

const EmptyPage = { render: () => null }
const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/', redirect: '/admin/settings' },
    { path: '/admin', component: Admin, children: [
      { path: 'settings', name: 'admin-settings', component: Settings },
      { path: 'inventory/material-outbounds', name: 'admin-inventory-material-outbounds', component: MaterialOutboundList },
      ...['roles', 'operation-logs', 'export-templates', 'print-template', 'stores'].map(name => (
        { path: name, name: 'admin-' + name, component: EmptyPage }
      ))
    ] },
    { path: '/login', name: 'login', component: EmptyPage }
  ]
})
const pinia = createPinia()
const user = useUserStore(pinia)
user.$patch({ id: 1, username: 'tester', canAccessAdmin: true, isSuperAdmin: true, authChecked: true })
const app = createApp(RouterView).use(pinia).use(router)
app.directive('table-layout', tableLayout)
await router.push({ name: 'admin-settings' })
app.mount('#app')

const select = (selector, parent = document) => parent.querySelector(selector)
const all = (selector, parent = document) => [...parent.querySelectorAll(selector)]
const assert = (condition, message) => { if (!condition) throw new Error(message) }
const count = (method, url) => calls.filter(call => call.method === method && call.url === url).length
const waitFor = async (condition, label) => {
  for (let i = 0; i < 50; i++) {
    if (condition()) return
    await new Promise(resolve => setTimeout(resolve, 50))
  }
  throw new Error('Timed out: ' + label)
}
const button = (name, parent = document) => all('button', parent).find(el => el.textContent.trim().includes(name))
const click = (el, label) => {
  assert(el && !el.disabled, 'Button/link not available: ' + label)
  el.click()
}
const input = (el, value) => {
  el.value = value
  el.dispatchEvent(new Event('input', { bubbles: true }))
}
async function section(id) {
  click(select('.sc-nav a[href*="section=' + id + '"]'), id)
  await waitFor(() => select('#settings-title-' + id), id)
  assert(all('.sc-panel').length === 1 && all('.sc-nav [aria-current="page"]').length === 1, 'Exactly one panel and navigation item are active')
}

try {
  await waitFor(() => select('#allowNegativeStock'), 'initial switch')
  assert(select('#attributeStockMerged')?.checked, 'Attribute stock merging must appear enabled')
  const nav = select('.sc-nav')
  assert(all('a', nav).length === 9, 'Super administrator must see nine sections')
  assert(calls.filter(call => call.url.startsWith('/settings/')).map(call => call.url).join() === '/settings/parameters', 'Only the initial panel should fetch data')
  assert(nav.getBoundingClientRect().right < select('.sc-panel').getBoundingClientRect().left, 'Desktop panel must appear beside the navigation')
  const layout = select('.system-settings')
  layout.style.width = '378px'
  assert(nav.getBoundingClientRect().bottom < select('.sc-panel').getBoundingClientRect().top && nav.scrollWidth > nav.clientWidth, 'Narrow screens must stack the panel under a horizontally scrollable nav')
  layout.style.width = ''
  click(select('#allowNegativeStock'), 'stock switch')
  await section('path')
  await waitFor(() => all('.path-card').length === 8, 'path cards')
  const cards = all('.path-card').map(el => el.getBoundingClientRect())
  assert(cards[0].top === cards[1].top && cards[0].left < cards[1].left && cards[2].top > cards[0].top, 'Path cards must form two columns on desktop')
  const expectedDraft = { ...paths }
  for (const [key, path] of Object.entries(chosenPaths)) {
    const card = select('#settings-' + key).closest('.path-card')
    click(select('button[aria-haspopup="dialog"]', card), 'directory picker for ' + key)
    const dialog = select('dialog[open]')
    await waitFor(() => select('.directory-item', dialog), 'server directories')
    click(button(path, dialog), path)
    await waitFor(() => select('code', dialog)?.textContent === path && !button('使用当前目录', dialog).disabled, 'selected directory')
    click(button('使用当前目录', dialog), 'apply directory')
    await nextTick()
    expectedDraft[key] = path
    assert(!select('dialog[open]') && Object.entries(expectedDraft).every(([field, expected]) => select('#settings-' + field).value === expected),
      'Picker must write only to the selected field: ' + key)
  }
  assert(count('PUT', '/settings/paths') === 0, 'Selecting directories must not save automatically')
  click(button('一键测试全部'), 'test all paths')
  await waitFor(() => select('#settings-paths-form').querySelectorAll('[role="status"]').length === 8, 'path test results')
  assert(calls.filter(call => call.url === '/settings/paths/test').map(call => call.body.path).join() === Object.values(chosenPaths).join(), 'Test all must use the eight drafted paths')
  click(button('保存路径配置'), 'save paths')
  await waitFor(() => Object.entries(chosenPaths).every(([key, path]) => paths[key] === path) && button('保存路径配置').disabled, 'stored paths')
  await section('parameters')
  assert(!select('#allowNegativeStock').checked && count('GET', '/settings/parameters') === 1, 'Changed toggle must stay in memory after switching tabs')
  click(select('#attributeStockMerged'), 'attribute stock merging switch')
  click(button('保存参数'), 'save switches')
  await waitFor(() => !switches.allowNegativeStock && button('保存参数').disabled, 'stored switches')
  assert(switches.allowNegativeRawMaterial, 'Unchanged switch must not be altered')
  assert(switches.attributeStockMerged === false, 'Attribute stock merging must save separately from negative stock settings')
  checks.push('desktop/mobile layout', 'deferred API reads', 'all eight directory pickers and field isolation', 'eight tests and save', 'switch draft retained and saved')

  await section('numbering')
  await waitFor(() => all('.rules-table tbody tr').length === 2, 'number rules')
  const numberDialog = select('.number-rule-dialog')
  const numberRows = all('.rules-table tbody tr')
  const editSalesRule = button('编辑', numberRows[0])
  assert(all('button', select('.sc-panel')).every(el => !el.textContent.includes('保存单号规则')), 'Save belongs inside the editing dialog')
  click(editSalesRule, 'edit sales number rule')
  await nextTick()
  const prefix = select('input[type="text"]', numberDialog)
  const saveRule = select('button[type="submit"]', numberDialog)
  input(prefix, 'xs')
  await nextTick()
  click(saveRule, 'save current number rule')
  await waitFor(() => finishRuleSave && saveRule.disabled, 'pending rule save')
  assert(numberDialog.open && numberRows[0].textContent.includes('ZG'), 'Keep original rule visible until the server confirms')
  assert(!select('.page-notice'), 'Success must wait for the server')
  finishRuleSave(false)
  await waitFor(() => select('[role="alert"]', numberDialog) && !saveRule.disabled, 'failed rule save')
  assert(numberDialog.open && prefix.value === 'xs' && select('[role="alert"]', numberDialog).textContent === '规则保存失败，请重试', 'Failed save must retain the draft and show the server error')
  click(saveRule, 'retry rule save')
  await waitFor(() => finishRuleSave, 'pending retry')
  finishRuleSave(true)
  await waitFor(() => !numberDialog.open && select('.page-notice'), 'rule save confirmation')
  const ruleUpdates = calls.filter(call => call.method === 'PUT' && call.url === '/settings/document-numbers')
  assert(ruleUpdates.length === 2 && ruleUpdates.every(call => call.body.rules.length === 1 && call.body.rules[0].type === 'sales_order' && call.body.rules[0].prefix === 'XS'), 'Each save must submit just the current rule')
  assert(numberRows[0].textContent.includes('XS') && numberRows[1].textContent.includes('CG'), 'Successful response must refresh the rule list')
  const ruleNotice = select('.page-notice')
  assert(ruleNotice.textContent.trim() === ruleSavedMessage && ruleNotice.getAttribute('role') === 'status' && getComputedStyle(ruleNotice).position === 'fixed', 'Server message must appear in the top notice')
  checks.push('per-rule save, error retry, server success notice')

  await router.push({ name: 'admin-settings', query: { section: 'nomi' } })
  await waitFor(() => select('#settings-ai-key'), 'AI deep link')
  input(select('#settings-ai-key'), 'sk-test-value')
  await nextTick()
  click(button('验证并启用'), 'validate/enable AI')
  await waitFor(() => ai.configured && select('#settings-ai-key').value === '', 'AI save and secret cleared')
  assert(select('#settings-ai-key').type === 'password' && select('#settings-ai-key').placeholder === 'sk-****', 'Saved key must only be displayed masked')
  await section('message')
  click(button('查看通知'), 'open audit notifications')
  await waitFor(() => select('.is-notification-panel'), 'shell notification panel')
  click(button('查看留言'), 'open messages')
  await waitFor(() => select('.message-inbox-panel:not(.is-notification-panel)'), 'shell messages panel')
  await section('security')
  assert(!select('.sc-panel input') && select('.sc-panel').textContent.includes('系统内置'), 'Built-in security policies must not be editable mock inputs')
  await waitFor(() => select('.sc-panel [role="alert"]') && button('重新读取'), 'security loading error')
  assert(!select('#settings-log-retention') && !button('保存安全设置'), 'Failed loads must not show editable default values')
  failSecurityRead = false
  click(button('重新读取'), 'retry loading security settings')
  await waitFor(() => select('#settings-log-retention'), 'loaded retention policy')
  const retentionSelect = () => select('#settings-log-retention')
  assert(retentionSelect().selectedOptions[0]?.textContent.includes('无') && logRetentionDays === null, 'Automatic cleanup must default to none')
  assert(select('.sc-row-title label[for="settings-log-retention"]').textContent === '操作日志保留期限', 'Retention setting must be named positively')
  assert([...retentionSelect().options].map(option => option.textContent.trim()).join(',') === '保留 30 天,保留 90 天,保留 180 天,保留 365 天,无（不自动清除）', 'Retention must offer 30, 90, 180, 365 days and none')
  assert(button('保存安全设置').disabled && count('PUT', '/settings/security') === 0, 'Reading the default must not save the policy')
  const selectRetention = async index => {
    retentionSelect().selectedIndex = index
    retentionSelect().dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
  }
  await selectRetention(0)
  click(button('保存安全设置'), 'save 30-day retention')
  await waitFor(() => finishSecuritySave, 'pending security write')
  assert(retentionSelect().disabled && button('保存中…').disabled && logRetentionDays === null && !select('.page-notice'), 'Pending saves must prevent duplicates and wait for the server')
  finishSecuritySave(false)
  await waitFor(() => select('.sc-panel [role="alert"]') && !button('保存安全设置').disabled, 'failed save can be retried')
  assert(retentionSelect().value === '30' && logRetentionDays === null, 'Failed save must preserve the draft and existing policy')
  click(button('保存安全设置'), 'retry 30-day retention save')
  await waitFor(() => finishSecuritySave, 'retry security write')
  finishSecuritySave(true)
  await waitFor(() => logRetentionDays === 30 && button('保存安全设置')?.disabled, 'server-confirmed 30-day retention value')
  assert(select('.page-notice')?.textContent.trim() === securitySavedMessage, 'Server success message must be shown')
  assert(select('.page-notice').getAttribute('role') === 'status', 'Saved security response is announced')
  await selectRetention(1)
  assert(!button('保存安全设置').disabled, 'Changing the saved policy must enable saving')
  await selectRetention(0)
  assert(button('保存安全设置').disabled, 'Returning to the confirmed policy must disable saving')
  for (const [index, days] of [[1, 90], [2, 180], [3, 365], [4, null]]) {
    await selectRetention(index)
    click(button('保存安全设置'), 'save retention ' + days)
    await waitFor(() => finishSecuritySave, 'pending retention write ' + days)
    finishSecuritySave(true)
    await waitFor(() => logRetentionDays === days && button('保存安全设置')?.disabled, 'saved retention ' + days)
    const saved = calls.filter(call => call.method === 'PUT' && call.url === '/settings/security').at(-1)
    assert(JSON.stringify(saved.body) === JSON.stringify({ operationLogRetentionDays: days }), 'Retention saves only the selected value with its proper JSON type')
  }
  checks.push('log retention default and all options', 'security loading retry and failed save recovery', 'security server confirmation and duplicate prevention')
  await section('templates')
  click(button('设置字段'), 'copy settings')
  await waitFor(() => select('.logistics-copy-settings-dialog'), 'shell copy settings dialog')
  click(select('.logistics-copy-settings-dialog [aria-label="关闭"]'), 'close copy settings')
  await section('business')
  assert(select('.sc-panel a[href="/admin/stores"]'), 'Store configuration must link to the existing store manager')
  await waitFor(() => select('#settings-invoice-rule'), 'invoice rule')
  const departmentSelects = () => all('.personnel-fields [role="combobox"]')
  await waitFor(() => departmentSelects().length === 2, 'separate personnel bindings')
  const [salesDepartment, purchaseDepartment] = departmentSelects()
  assert(departmentSelects().every(field => field.textContent.includes('全部员工')), 'Both roles default to all employees')
  const departmentMenu = field => document.getElementById(field.getAttribute('aria-controls'))
  const departmentOption = (field, name) => all('[role="option"]', departmentMenu(field)).find(el => el.textContent.includes(name))
  const press = (el, key) => el.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
  click(salesDepartment, 'open sales department menu')
  await nextTick()
  const unbound = departmentOption(salesDepartment, '全部员工（不绑定）')
  assert(unbound === select('[role="option"]', departmentMenu(salesDepartment)) && unbound.textContent.includes('默认') && unbound.getAttribute('aria-selected') === 'true', 'The default option is pinned at the top and announced as selected')
  const departmentRows = select('.department-picker-options', departmentMenu(salesDepartment))
  assert(departmentRows.scrollHeight > departmentRows.clientHeight, 'Long department lists must scroll within the menu')
  press(salesDepartment, 'End')
  await nextTick()
  assert(departmentRows.scrollTop > 0 && salesDepartment.getAttribute('aria-activedescendant') === departmentOption(salesDepartment, '工程部').id, 'Keyboard navigation scrolls the active department into view')
  click(departmentOption(salesDepartment, '财务部'), 'choose finance department')
  await nextTick()
  assert(!departmentMenu(salesDepartment) && salesDepartment.textContent.includes('财务部') && purchaseDepartment.textContent.includes('全部员工'), 'Mouse selection closes the menu and changes only sales')
  click(salesDepartment, 'reopen sales department menu')
  await nextTick()
  const financeOption = departmentOption(salesDepartment, '财务部')
  assert(financeOption.classList.contains('is-selected') && financeOption.getAttribute('aria-selected') === 'true' && select('.department-picker-check', financeOption), 'Selected department displays the highlighted row and checkmark')
  select('#settings-title-business').dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
  await nextTick()
  assert(!departmentMenu(salesDepartment), 'Pointer down outside closes the dropdown')
  press(purchaseDepartment, 'ArrowDown')
  await nextTick()
  press(purchaseDepartment, '销')
  await nextTick()
  assert(purchaseDepartment.getAttribute('aria-activedescendant') === departmentOption(purchaseDepartment, '销售部').id, 'Typing jumps to a matching department')
  press(purchaseDepartment, 'Enter')
  await nextTick()
  assert(!departmentMenu(purchaseDepartment) && purchaseDepartment.textContent.includes('销售部'), 'Keyboard selection closes the purchase menu')
  assert(count('PUT', '/settings/document-personnel') === 0, 'Selecting a department must not save before confirmation')
  click(button('保存业务规则'), 'save department bindings')
  await waitFor(() => select('.sc-footer-status').textContent.includes(personnelSavedMessage), 'server confirmation')
  assert(personnel.salesDepartmentId === 2 && personnel.purchaseDepartmentId === 1, 'Each role saves its own department ID')
  assert(count('PUT', '/supplier-finance/rules') === 0, 'Saving departments must not resubmit the invoice rule')
  layout.style.width = '378px'
  click(purchaseDepartment, 'open the department dropdown on a narrow layout')
  await nextTick()
  const mobileMenu = departmentMenu(purchaseDepartment).getBoundingClientRect()
  const mobileTrigger = purchaseDepartment.closest('.department-picker').getBoundingClientRect()
  const scroller = purchaseDepartment.closest('.main-content').getBoundingClientRect()
  assert(Math.abs(mobileMenu.width - mobileTrigger.width) < 1 && mobileMenu.top >= scroller.top && mobileMenu.bottom <= scroller.bottom, 'Narrow dropdown aligns with the field and stays inside the scrolling viewport')
  press(purchaseDepartment, 'Escape')
  await nextTick()
  assert(!departmentMenu(purchaseDepartment) && document.activeElement === purchaseDepartment, 'Escape closes the dropdown and restores focus')
  layout.style.width = ''
  click(select('[aria-label="清除销售订单业务员部门绑定"]'), 'clear the sales binding')
  await nextTick()
  assert(salesDepartment.textContent.includes('全部员工') && !select('[aria-label="清除销售订单业务员部门绑定"]') && personnel.salesDepartmentId === 2, 'Clear restores the default as a draft without making a request')
  click(button('保存业务规则'), 'clear sales department')
  await waitFor(() => button('保存业务规则').disabled && personnel.salesDepartmentId === null, 'clear persisted binding')
  const lastPersonnelWrite = calls.filter(call => call.method === 'PUT' && call.url === '/settings/document-personnel').at(-1)
  assert(JSON.stringify(lastPersonnelWrite.body) === '{"salesDepartmentId":null}' && personnel.purchaseDepartmentId === 1, 'Clearing one binding must not save the other')
  click(select('#settings-invoice-rule'), 'change invoice rule')
  await nextTick()
  click(button('保存业务规则'), 'save invoice rule')
  await waitFor(() => invoice, 'stored invoice rule')
  click(select('.sc-panel a[href*="settings=touch"]'), 'open touch configuration')
  await waitFor(() => select('#outboundSettingsTitle'), 'existing material-outbound dialog')
  checks.push('AI deep link and masked key', 'notification/message/copy shortcuts', 'read-only security policy', 'department menu mouse/keyboard and mobile layout', 'personnel bindings and confirmation', 'invoice save', 'touch settings shortcut')

  await router.push({ name: 'admin-settings', query: { section: 'devices' } })
  const rows = () => all('.device-table tbody tr')
  await waitFor(() => rows().length === 20, 'first device page')
  click(select('[aria-label="下一页"]'), 'next device page')
  await waitFor(() => rows().length === 3, 'second device page')
  const search = select('.device-search input')
  input(search, '192.0.2.2')
  click(button('有效', select('.device-filters')), 'active session filter')
  await waitFor(() => rows().length === 1 && rows()[0].textContent.includes('触屏端'), 'filter by status and IP')
  click(button('撤销登录', rows()[0]), 'cancel device confirmation')
  assert(count('POST', '/settings/login-devices/2/revoke') === 0, 'Cancelling confirmation must not revoke the device')
  confirm = true
  click(button('撤销登录', rows()[0]), 'confirm revoke')
  await waitFor(() => count('POST', '/settings/login-devices/2/revoke') === 1 && rows().length === 0, 'revoked device leaves active filter')
  await waitFor(() => !button('刷新').disabled, 'device list refreshed')
  click(button('已撤销', select('.device-filters')), 'revoked filter')
  await waitFor(() => rows().length === 1, 'revoked session record')
  click(button('删除记录', rows()[0]), 'delete revoked session')
  await waitFor(() => count('DELETE', '/settings/login-devices/2') === 1 && rows().length === 0, 'deleted record')
  await waitFor(() => !button('刷新').disabled, 'device list refreshed after deletion')
  const reads = count('GET', '/settings/login-devices')
  user.isSuperAdmin = false
  await waitFor(() => select('#settings-title-parameters'), 'permission-based fallback')
  assert(!select('.sc-nav a[href*="section=devices"]') && count('GET', '/settings/login-devices') === reads, 'Restricted device section must be hidden and not read')
  user.isSuperAdmin = true
  await waitFor(() => rows().length === 20, 'device access restored')
  click(button('撤销登录', rows()[0]), 'revoke own session')
  await waitFor(() => router.currentRoute.value.name === 'login' && !user.isLoggedIn, 'current device exits to login')
  checks.push('device filters and pagination', 'confirm/revoke/delete', 'super-admin restriction', 'current-session sign-out')
} catch (error) {
  errors.push(String(error.stack || error))
}
document.querySelector('#result').textContent = JSON.stringify({ checks, errors, pass: !errors.length })
</script></html>`

const route = '/__system-settings-check'
const unexpectedRequests = []
const server = await createServer({
  root,
  server: { host: '127.0.0.1', port: 0, open: false },
  plugins: [{
    name: 'system-settings-check',
    configureServer(vite) {
      // Never allow an unmocked browser request to fall through to the project's API proxy.
      vite.middlewares.use((req, res, next) => {
        if (!/^\/(api|uploads)(\/|\?|$)/.test(req.url)) return next()
        unexpectedRequests.push(req.method + ' ' + req.url)
        res.writeHead(500).end()
      })
      vite.middlewares.use(route, async (_req, res, next) => {
        try {
          res.setHeader('Content-Type', 'text/html; charset=utf-8')
          res.end(await vite.transformIndexHtml(route, html))
        } catch (error) { next(error) }
      })
    }
  }]
})
const profile = await mkdtemp(join(tmpdir(), 'system-settings-check-'))
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))
try {
  await server.listen()
  const child = spawn(browserPath, [
    '--headless', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
    '--disable-extensions', '--user-data-dir=' + profile, '--window-size=1760,1000', '--remote-debugging-port=0',
    'http://127.0.0.1:' + server.httpServer.address().port + route
  ], { windowsHide: true })
  let stderr = ''
  child.stderr.on('data', chunk => { stderr = (stderr + chunk).slice(-3000) })
  const closed = new Promise(resolve => { child.once('close', resolve) })
  child.once('error', error => { stderr += error.message })
  let socket
  try {
    let port
    for (let i = 0; i < 100 && !port; i++) {
      try { port = Number((await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n')[0]) }
      catch { await pause(100) }
    }
    if (!port) throw new Error('Failed to open Chromium: ' + stderr)
    const targets = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()
    socket = new WebSocket(targets.find(target => target.type === 'page').webSocketDebuggerUrl)
    await new Promise((resolve, reject) => {
      socket.addEventListener('open', resolve, { once: true })
      socket.addEventListener('error', reject, { once: true })
    })
    let id = 0
    const send = (method, params = {}) => new Promise(resolve => {
      const requestId = ++id
      const receive = event => {
        const response = JSON.parse(event.data)
        if (response.id !== requestId) return
        socket.removeEventListener('message', receive)
        resolve(response.result)
      }
      socket.addEventListener('message', receive)
      socket.send(JSON.stringify({ id: requestId, method, params }))
    })
    let result
    for (let i = 0; i < 220; i++) {
      const response = await send('Runtime.evaluate', { expression: 'document.querySelector("#result")?.textContent', returnByValue: true })
      result = response?.result?.value
      if (result && result !== 'pending') break
      await pause(100)
    }
    if (!result || result === 'pending') throw new Error('Settings regression timed out: ' + stderr)
    console.log(result)
    if (unexpectedRequests.length) throw new Error('Unmocked network requests: ' + unexpectedRequests.join(', '))
    if (!JSON.parse(result).pass) process.exitCode = 1
  } finally {
    if (socket?.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify({ id: -1, method: 'Browser.close' }))
      await Promise.race([closed, pause(1500)])
    }
    socket?.close()
    if (child.exitCode === null) child.kill()
    await closed
  }
} finally {
  await server.close()
  if (!resolve(profile).toLowerCase().startsWith((resolve(tmpdir()) + sep).toLowerCase())) {
    throw new Error('Refusing to remove a profile outside the temporary directory')
  }
  await rm(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
