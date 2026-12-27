<template>
  <main class="receivable-snapshot-page">
    <header class="snapshot-header">
      <div>
        <p class="eyebrow">财务 · 应收分析</p>
        <h1>客户应收账龄与期间快照</h1>
        <p class="snapshot-note">只读报表；按订单、收款和退货单的业务日期重建余额，账龄按未核销应收来源单据日期计算。</p>
      </div>
      <button v-if="canExport" class="snapshot-button" type="button" :disabled="loading || !items.length" @click="exportReport">导出 Excel</button>
    </header>

    <section class="snapshot-filters" aria-label="查询条件">
      <label>
        <span>期间开始</span>
        <input v-model="filters.periodStart" type="date" :max="filters.asOf || undefined" @change="loadReport" />
      </label>
      <label>
        <span>截止日期</span>
        <input v-model="filters.asOf" type="date" :min="filters.periodStart || undefined" @change="loadReport" />
      </label>
      <label>
        <span>门店</span>
        <select v-model="filters.storeId" @change="loadReport">
          <option value="">全部授权门店</option>
          <option v-for="store in stores" :key="store.id" :value="String(store.id)">{{ store.name }}</option>
        </select>
      </label>
      <label class="search-filter">
        <span>客户</span>
        <input v-model.trim="filters.keyword" type="search" placeholder="名称或编号" />
      </label>
      <button class="snapshot-button secondary" type="button" :disabled="loading" @click="loadReport">{{ loading ? '查询中…' : '查询' }}</button>
    </section>

    <p v-if="error" class="snapshot-error" role="alert">{{ error }}</p>

    <section class="snapshot-cards" aria-label="期间汇总" :aria-busy="loading">
      <article class="snapshot-card"><span>期初未核销应收</span><strong>{{ money(summary.openingReceivable) }}</strong></article>
      <article class="snapshot-card"><span>期间新增应收</span><strong>{{ money(summary.periodIncrease) }}</strong></article>
      <article class="snapshot-card"><span>期间收款／核销</span><strong>{{ money(summary.periodReduction) }}</strong></article>
      <article class="snapshot-card result"><span>截止日未核销应收</span><strong>{{ money(summary.closingReceivable) }}</strong></article>
    </section>

    <section class="aging-overview" aria-label="账龄汇总">
      <div><span>0–30 天</span><strong>{{ money(summary.aging?.days0To30) }}</strong></div>
      <div><span>31–60 天</span><strong>{{ money(summary.aging?.days31To60) }}</strong></div>
      <div><span>61–90 天</span><strong>{{ money(summary.aging?.days61To90) }}</strong></div>
      <div><span>90 天以上</span><strong>{{ money(summary.aging?.days90Plus) }}</strong></div>
      <small>账龄起算：未核销单据业务日期（期初欠款使用期初日期）</small>
    </section>

    <section class="snapshot-table-panel">
      <div class="snapshot-table-scroll">
        <table>
          <thead>
            <tr>
              <th>客户 / 门店</th>
              <th>期初</th>
              <th>新增</th>
              <th>收款／核销</th>
              <th>期末</th>
              <th>0–30 天</th>
              <th>31–60 天</th>
              <th>61–90 天</th>
              <th>90 天以上</th>
              <th>明细</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading && !items.length"><td colspan="10" class="empty-state">正在读取应收流水…</td></tr>
            <tr v-else-if="!visibleItems.length"><td colspan="10" class="empty-state">当前条件下没有未核销应收</td></tr>
            <template v-else>
              <template v-for="item in visibleItems" :key="item.customerId">
                <tr class="customer-row">
                  <td class="customer-cell">
                    <strong>{{ item.customerName || '未命名客户' }}</strong>
                    <span>#{{ item.customerCode || item.customerId }} · {{ item.storeName || '未关联门店' }}</span>
                  </td>
                  <td>{{ money(item.openingReceivable) }}</td>
                  <td>{{ money(item.periodIncrease) }}</td>
                  <td>{{ money(item.periodReduction) }}</td>
                  <td class="closing-cell">{{ money(item.closingReceivable) }}</td>
                  <td>{{ money(item.aging.days0To30) }}</td>
                  <td>{{ money(item.aging.days31To60) }}</td>
                  <td>{{ money(item.aging.days61To90) }}</td>
                  <td>{{ money(item.aging.days90Plus) }}</td>
                  <td><button class="text-button" type="button" :aria-expanded="expanded[item.customerId] || false" @click="toggle(item.customerId)">{{ expanded[item.customerId] ? '收起' : `查看 ${item.openDocuments.length} 笔` }}</button></td>
                </tr>
                <tr v-if="expanded[item.customerId]" class="detail-row">
                  <td colspan="10">
                    <div class="detail-scroll">
                      <table class="detail-table">
                        <thead><tr><th>来源单据</th><th>单据日期</th><th>原始应收</th><th>截止日未核销</th><th>账龄</th></tr></thead>
                        <tbody>
                          <tr v-for="document in item.openDocuments" :key="`${document.sourceType}:${document.sourceId}`">
                            <td>{{ document.documentNo || '—' }}</td>
                            <td>{{ document.documentDate || '—' }}</td>
                            <td>{{ money(document.amount) }}</td>
                            <td>{{ money(document.outstandingAmount) }}</td>
                            <td>{{ document.ageDays == null ? '日期缺失' : `${document.ageDays} 天` }}</td>
                          </tr>
                        </tbody>
                      </table>
                    </div>
                  </td>
                </tr>
              </template>
            </template>
          </tbody>
        </table>
      </div>
      <footer class="snapshot-footer">共 {{ visibleItems.length }} 个客户 · 期间净变动 {{ money(summary.periodNetChange) }} · 结果以未核销明细汇总</footer>
    </section>
  </main>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import request from '@/api/request'
import { exportToExcel, DATA_STYLE, TITLE_STYLE } from '@/utils/excelExport'
import { localDate } from '@/composables/documents/documentModels'
import { useUserStore } from '@/stores/user'

const user = useUserStore()
const canExport = computed(() => user.hasPerm('admin.finance.receivable.export'))
defineExpose({ canExport, exportExcel: exportReport })

const today = localDate()
const filters = reactive({
  periodStart: `${today.slice(0, 7)}-01`,
  asOf: today,
  storeId: '',
  keyword: ''
})
const stores = ref([])
const items = ref([])
const summary = ref({ aging: {} })
const loading = ref(false)
const error = ref('')
const expanded = reactive({})
let requestToken = 0

const visibleItems = computed(() => {
  const keyword = filters.keyword.toLowerCase()
  if (!keyword) return items.value
  return items.value.filter(item => `${item.customerCode} ${item.customerName} ${item.storeName}`.toLowerCase().includes(keyword))
})

const cents = value => Math.round((Number(value) || 0) * 100)
const money = value => `¥${new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(cents(value) / 100)}`

async function loadReport() {
  const token = ++requestToken
  loading.value = true
  error.value = ''
  try {
    const [report, storeRows] = await Promise.all([
      request.get('/customer-receivables/snapshot', {
        params: {
          periodStart: filters.periodStart,
          asOf: filters.asOf,
          storeId: filters.storeId || undefined
        }
      }),
      stores.value.length ? Promise.resolve(stores.value) : request.get('/stores')
    ])
    if (token !== requestToken) return
    items.value = Array.isArray(report?.items) ? report.items : []
    summary.value = report?.summary || { aging: {} }
    stores.value = Array.isArray(storeRows) ? storeRows.filter(row => row.status !== 'inactive') : []
    Object.keys(expanded).forEach(key => { if (!items.value.some(item => String(item.customerId) === key)) delete expanded[key] })
  } catch (err) {
    if (token !== requestToken) return
    items.value = []
    error.value = err?.response?.data?.message || err?.message || '应收快照加载失败，请重试。'
  } finally {
    if (token === requestToken) loading.value = false
  }
}

function toggle(customerId) {
  expanded[customerId] = !expanded[customerId]
}

async function exportReport() {
  if (!canExport.value) return
  try {
    await request.get('/customer-receivables/snapshot', { params: {
      periodStart: filters.periodStart, asOf: filters.asOf, storeId: filters.storeId || undefined, export: '1'
    } })
  } catch (err) {
    error.value = err.response?.data?.message || err.message || '导出授权失败'
    return
  }
  const rows = visibleItems.value
  const data = [
    ['客户应收账龄与期间快照', '', '', '', '', '', '', '', '', ''],
    [`期间：${filters.periodStart} 至 ${filters.asOf}`, '', '', '', '', '', '', '', '', ''],
    ['客户编号', '客户名称', '门店', '期初应收', '期间新增', '期间收款/核销', '期末应收', '0–30天', '31–60天', '61–90天', '90天以上'],
    ...rows.map(item => [
      item.customerCode || item.customerId,
      item.customerName,
      item.storeName,
      item.openingReceivable,
      item.periodIncrease,
      item.periodReduction,
      item.closingReceivable,
      item.aging.days0To30,
      item.aging.days31To60,
      item.aging.days61To90,
      item.aging.days90Plus
    ])
  ]
  exportToExcel({
    filename: `客户应收账龄-${filters.asOf}`,
    sheetName: '应收快照',
    data,
    colWidths: [14, 22, 18, 16, 16, 18, 16, 14, 14, 14, 14].map(wch => ({ wch })),
    rowHeights: data.map((_, index) => ({ hpt: index === 0 ? 30 : 24 })),
    styles: {
      defaultStyle: DATA_STYLE,
      titleRow: 0,
      titleStyle: TITLE_STYLE,
      headerRow: 2,
      headerStyle: { font: { name: '微软雅黑', sz: 11, bold: true }, fill: { fgColor: { rgb: 'E2E8F0' } } }
    }
  })
}

onMounted(loadReport)
</script>

<style scoped>
.receivable-snapshot-page { display: grid; gap: 18px; padding: 24px; color: #203047; }
.snapshot-header, .snapshot-filters, .snapshot-cards, .aging-overview, .snapshot-table-panel { background: #fff; border: 1px solid #e2e8f0; border-radius: 14px; box-shadow: 0 5px 18px #1e293b08; }
.snapshot-header { display: flex; align-items: center; justify-content: space-between; gap: 18px; padding: 22px 24px; }
.snapshot-header h1 { margin: 3px 0 7px; font-size: 22px; }
.snapshot-header p { margin: 0; color: #718096; font-size: 13px; }
.snapshot-header .eyebrow { color: #3b82f6; font-size: 12px; font-weight: 700; }
.snapshot-button { min-height: 38px; padding: 0 16px; color: #fff; background: #2563eb; border: 1px solid #2563eb; border-radius: 9px; font-weight: 650; cursor: pointer; }
.snapshot-button:disabled { opacity: .5; cursor: not-allowed; }
.snapshot-button.secondary { color: #334155; background: #f8fafc; border-color: #dbe3ed; }
.snapshot-filters { display: flex; align-items: end; flex-wrap: wrap; gap: 12px; padding: 16px; }
.snapshot-filters label { display: grid; gap: 6px; min-width: 145px; color: #64748b; font-size: 12px; }
.snapshot-filters input, .snapshot-filters select { height: 37px; padding: 0 10px; color: #1f2937; background: #fff; border: 1px solid #d8e0ea; border-radius: 8px; }
.snapshot-filters .search-filter { flex: 1; min-width: 180px; }
.snapshot-cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1px; overflow: hidden; }
.snapshot-card { display: grid; gap: 9px; min-height: 88px; padding: 18px; background: #fff; }
.snapshot-card span, .aging-overview span { color: #64748b; font-size: 12px; }
.snapshot-card strong { color: #334155; font-size: 20px; font-variant-numeric: tabular-nums; }
.snapshot-card.result strong { color: #0f766e; }
.aging-overview { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)) auto; align-items: center; gap: 18px; padding: 16px 20px; }
.aging-overview div { display: grid; gap: 7px; }
.aging-overview strong { font-size: 16px; font-variant-numeric: tabular-nums; }
.aging-overview small { max-width: 190px; color: #718096; line-height: 1.5; }
.snapshot-table-panel { overflow: hidden; }
.snapshot-table-scroll, .detail-scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; white-space: nowrap; }
th, td { padding: 12px 13px; border-bottom: 1px solid #edf1f6; text-align: right; font-size: 12px; font-variant-numeric: tabular-nums; }
th { color: #66758a; background: #f8fafc; font-weight: 700; }
th:first-child, td:first-child { text-align: left; }
.customer-row:hover { background: #fafcff; }
.customer-cell { display: grid; gap: 5px; min-width: 160px; }
.customer-cell strong { color: #26364c; font-size: 13px; }
.customer-cell span { color: #8290a3; font-size: 11px; }
.closing-cell { color: #0f766e; font-weight: 700; }
.text-button { padding: 4px 0; color: #2563eb; background: none; border: 0; cursor: pointer; }
.detail-row td { padding: 0 18px 14px; background: #f8fafc; }
.detail-table { min-width: 620px; }
.detail-table th, .detail-table td { padding: 9px 10px; }
.empty-state { padding: 42px; color: #8290a3; text-align: center !important; }
.snapshot-footer { padding: 12px 16px; color: #718096; background: #fbfcfe; font-size: 12px; }
.snapshot-error { margin: 0; padding: 11px 14px; color: #b42318; background: #fff4f2; border: 1px solid #fecdca; border-radius: 9px; }
@media (max-width: 900px) { .aging-overview { grid-template-columns: repeat(2, minmax(0, 1fr)); } .aging-overview small { max-width: none; } }
@media (max-width: 640px) { .receivable-snapshot-page { padding: 12px; gap: 12px; } .snapshot-header { align-items: flex-start; flex-direction: column; padding: 17px; } .snapshot-header h1 { font-size: 19px; } .snapshot-filters { display: grid; grid-template-columns: 1fr 1fr; } .snapshot-filters label { min-width: 0; } .snapshot-filters .search-filter { grid-column: 1 / -1; } .snapshot-filters button { grid-column: 1 / -1; } .snapshot-cards { grid-template-columns: 1fr 1fr; } .snapshot-card { min-height: 76px; padding: 13px; } .snapshot-card strong { font-size: 16px; } .aging-overview { gap: 14px; padding: 14px; } }
</style>
