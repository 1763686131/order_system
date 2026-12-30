<template>
  <Teleport to="body">
    <div v-if="item" class="inventory-detail-layer" @click.self="close" @keydown.esc.stop.prevent="close" @keydown.tab="trapFocus">
      <section ref="dialog" class="inventory-detail-modal" role="dialog" aria-modal="true" aria-labelledby="inventoryMovementTitle">
        <header class="inventory-detail-header">
          <div class="inventory-detail-title">
            <span class="inventory-detail-icon"><Package :size="18" aria-hidden="true" /></span>
            <div>
              <h2 id="inventoryMovementTitle" :title="`${item.productName}库存明细`">{{ item.productName }}库存明细</h2>
              <p>库存流水 · {{ item.storeName || '全部门店' }} · {{ item.warehouseName || '全部仓库' }}</p>
            </div>
          </div>
          <button ref="closeButton" class="movement-icon-button inventory-detail-close" type="button" title="关闭" aria-label="关闭库存流水" @click="close">
            <X :size="16" aria-hidden="true" />
          </button>
        </header>

        <div class="inventory-detail-body" :aria-busy="loading">
          <div class="movement-summary" role="group" aria-label="按库存指标筛选">
            <button
              v-for="metric in metrics"
              :key="metric.key"
              type="button"
              class="movement-metric"
              :class="[`metric-${metric.key}`, { 'is-active': filterType === metric.key }]"
              :aria-pressed="filterType === metric.key"
              @click="changeQuery({ movementType: metric.key })"
            >
              <span class="metric-label">
                {{ metric.label }}
                <small>{{ metric.count }}</small>
              </span>
              <span class="metric-value">
                <strong>{{ metric.signed ? formatSigned(metric.value) : formatNumber(metric.value) }}</strong>
                <small v-if="metric.unit">{{ metric.unit }}</small>
              </span>
            </button>
          </div>

          <div class="movement-toolbar">
            <div class="movement-toolbar-group movement-search-group">
              <div class="movement-search">
                <Search :size="14" class="movement-search-icon" aria-hidden="true" />
                <input
                  ref="searchInput"
                  v-model="keyword"
                  type="search"
                  aria-label="搜索库存流水"
                  placeholder="搜索单据编号或用途..."
                />
                <button v-if="keyword" class="movement-icon-button movement-clear" type="button" aria-label="清空搜索" @click="clearSearch">
                  <X :size="14" aria-hidden="true" />
                </button>
              </div>
              <button v-if="filterType !== 'all' || keyword" class="movement-reset" type="button" @click="resetFilters">
                重置筛选
              </button>
            </div>
            <div class="movement-toolbar-group">
              <label class="movement-switch">
                显示仓库列
                <input v-model="showWarehouse" type="checkbox" role="switch" />
                <span class="movement-switch-track" aria-hidden="true"></span>
              </label>
              <button class="movement-export" type="button" :disabled="loading || !!error || !filteredRecords.length" @click="exportCsv">
                <Download :size="14" aria-hidden="true" />
                导出本页 CSV
              </button>
            </div>
          </div>

          <div v-if="loading" class="movement-state" role="status">正在加载库存流水…</div>
          <div v-else-if="error" class="movement-state movement-out" role="alert">
            {{ error }} <button class="movement-reset" type="button" @click="changeQuery({ page: query.page })">重新加载</button>
          </div>
          <div
            v-else
            class="movement-table-wrap"
            role="region"
            aria-label="库存流水表格"
            :tabindex="filteredRecords.length ? 0 : -1"
          >
            <table
              class="movement-table"
              :class="{ 'has-warehouse': showWarehouse, 'has-attribute': isFinishedProduct }"
              v-table-layout="{ storageKey: 'inventory-movement-detail-v2', resizeMode: 'fit', minWidth: 64 }"
            >
              <colgroup>
                <col class="movement-col-document" />
                <col class="movement-col-date" />
                <col class="movement-col-type" />
                <col class="movement-col-quantity" />
                <col class="movement-col-balance" />
                <col v-if="showWarehouse" class="movement-col-warehouse" />
                <col />
                <col v-if="isFinishedProduct" class="movement-col-attribute" />
                <col class="movement-col-produced" />
              </colgroup>
              <thead>
                <tr>
                  <th scope="col" data-column-key="documentNo" data-min-width="155">单据编号</th>
                  <th
                    scope="col"
                    data-column-key="date"
                    data-min-width="92"
                    :aria-sort="dateSortDirection === 'asc' ? 'ascending' : 'descending'"
                  >
                    <button
                      class="movement-date-sort"
                      type="button"
                      :aria-label="dateSortDirection === 'asc' ? '单据日期正序，点击切换为倒序' : '单据日期倒序，点击切换为正序'"
                      :title="dateSortDirection === 'asc' ? '当前按单据日期正序，点击切换倒序' : '当前按单据日期倒序，点击切换正序'"
                      @click="toggleDateSort"
                    >
                      单据日期
                      <ArrowDown v-if="dateSortDirection === 'desc'" :size="13" aria-hidden="true" />
                      <ArrowUp v-else :size="13" aria-hidden="true" />
                    </button>
                  </th>
                  <th scope="col" data-column-key="type" data-min-width="60">类型</th>
                  <th scope="col" class="movement-number" data-column-key="quantity" data-min-width="105">变动数量</th>
                  <th scope="col" class="movement-number" data-column-key="balanceAfter" data-min-width="110" title="按单据日期、同日单据创建顺序累计">变动后结存</th>
                  <th v-if="showWarehouse" scope="col" data-column-key="warehouse" data-column-hideable="false" data-min-width="86">仓库</th>
                  <th scope="col" data-column-key="purpose" data-min-width="94">用途</th>
                  <th v-if="isFinishedProduct" scope="col" data-column-key="attribute" data-min-width="80">属性/规格</th>
                  <th scope="col" class="movement-number" data-column-key="producedQuantity" data-min-width="104">成品数量</th>
                </tr>
              </thead>
              <tbody>
                <template v-for="movement in filteredRecords" :key="movement.key">
                  <tr class="movement-row" :class="{ 'is-expanded': expandedKey === movement.key }" @click="toggleDetails(movement.key)">
                    <td>
                      <div class="movement-document">
                        <button
                          class="movement-document-number"
                          type="button"
                          :aria-expanded="expandedKey === movement.key"
                          :title="movement.documentNo || '展开流水详情'"
                          @click.stop="toggleDetails(movement.key)"
                        >
                          {{ movement.documentNo || '—' }}
                        </button>
                        <button
                          v-if="movement.documentNo"
                          class="movement-icon-button movement-copy"
                          type="button"
                          :aria-label="`复制单据编号 ${movement.documentNo}`"
                          :title="copyFeedback.key === movement.key ? copyFeedback.message : '复制单据编号'"
                          @click.stop="copyDocument(movement)"
                        >
                          <Check v-if="copyFeedback.key === movement.key && copyFeedback.copied" :size="13" aria-hidden="true" />
                          <Copy v-else :size="13" aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                    <td class="movement-date" :title="movement.documentDate || undefined">{{ movement.date || '—' }}</td>
                    <td><span :class="['movement-type', movement.tone]">{{ movement.typeLabel }}</span></td>
                    <td :class="['movement-number', movement.tone]">
                      <span>{{ formatSigned(movement.delta) }}</span><small v-if="materialUnit">{{ materialUnit }}</small>
                    </td>
                    <td class="movement-number" :title="movement.warehouseName || undefined">
                      <template v-if="movement.balanceAfter !== null">
                        <span>{{ formatNumber(movement.balanceAfter) }}</span><small v-if="materialUnit">{{ materialUnit }}</small>
                      </template>
                      <span v-else class="movement-muted">—</span>
                    </td>
                    <td v-if="showWarehouse" class="movement-warehouse">{{ movement.warehouseName || '—' }}</td>
                    <td class="movement-purpose" :class="{ 'movement-muted': !movement.purpose }">
                      {{ movement.purpose || '—' }}
                      <small v-if="movement.sourceDocumentDeleted" class="movement-archived">单据已删除</small>
                    </td>
                    <td v-if="isFinishedProduct" class="movement-attribute" :title="movement.variantName || undefined">{{ movement.variantName || '—' }}</td>
                    <td class="movement-number">
                      <template v-if="movement.produced !== null">
                        <span>{{ formatNumber(movement.produced) }}</span><small>公斤</small>
                      </template>
                      <span v-else class="movement-muted">—</span>
                    </td>
                  </tr>
                  <tr v-if="expandedKey === movement.key" class="movement-detail-row">
                    <td :colspan="(showWarehouse ? 8 : 7) + (isFinishedProduct ? 1 : 0)">
                      <div class="movement-line-detail">
                        <div class="movement-balance-change">
                          <span>结存变动</span>
                          <strong>{{ formatNumber(movement.balanceBefore) }}</strong>
                          <ArrowRight :size="13" aria-hidden="true" />
                          <strong :class="movement.tone">{{ formatSigned(movement.delta) }}</strong>
                          <ArrowRight :size="13" aria-hidden="true" />
                          <strong>{{ formatNumber(movement.balanceAfter) }}<small v-if="movement.balanceAfter !== null && materialUnit">{{ materialUnit }}</small></strong>
                        </div>
                        <div><span>所属仓库</span> {{ movement.warehouseName || '—' }}</div>
                        <div v-if="movement.variantName"><span>属性/规格</span> {{ movement.variantName }}</div>
                        <div><span>单据日期</span> {{ movement.documentDate || '—' }}</div>
                        <div><span>记账时间</span> {{ movement.createdAt || '—' }}</div>
                        <div><span>用途</span> {{ movement.purpose || '—' }}</div>
                        <div v-if="movement.remark && movement.remark !== movement.purpose"><span>备注</span> {{ movement.remark }}</div>
                        <RouterLink v-if="movement.documentRoute" class="movement-source-link" :to="movement.documentRoute" @click.stop="close">
                          查看{{ movement.sourceDocumentDeleted ? '已删除单据' : '来源单据' }}
                        </RouterLink>
                      </div>
                    </td>
                  </tr>
                </template>
              </tbody>
              <tfoot v-if="filteredRecords.length">
                <tr>
                  <td colspan="3">本页合计 · <strong>{{ filteredRecords.length }}</strong> 笔流水</td>
                  <td class="movement-number">
                    <strong :class="quantityTone(filteredTotals.delta)">{{ formatSigned(filteredTotals.delta) }}</strong><small v-if="materialUnit">{{ materialUnit }}</small>
                  </td>
                  <td class="movement-number movement-muted">—</td>
                  <td v-if="showWarehouse"></td>
                  <td></td>
                  <td v-if="isFinishedProduct"></td>
                  <td class="movement-number"><strong>{{ formatNumber(filteredTotals.produced) }}</strong><small>公斤</small></td>
                </tr>
              </tfoot>
            </table>
            <div v-if="!filteredRecords.length" class="movement-state movement-table-empty" role="status">
              {{ summary.totalCount ? '暂无匹配的库存流水' : '暂无已审核的入库或出库记录' }}
            </div>
          </div>
          <footer class="movement-pagination" aria-label="库存流水分页">
            <span class="movement-page-count" role="status">
              {{ loading ? '正在加载…' : `共 ${pagination.total} 条 · ${pageRange}` }}
            </span>
            <div class="movement-page-controls">
              <label class="movement-page-size">
                每页
                <select :value="query.pageSize" :disabled="loading" aria-label="库存流水每页条数" @change="changeQuery({ pageSize: Number($event.target.value) })">
                  <option v-for="size in [20, 30, 50]" :key="size" :value="size">{{ size }} 条</option>
                </select>
              </label>
              <button type="button" aria-label="库存流水首页" :disabled="loading || !!error || query.page <= 1" @click="changeQuery({ page: 1 })"><ChevronsLeft :size="15" /></button>
              <button type="button" aria-label="库存流水上一页" :disabled="loading || !!error || query.page <= 1" @click="changeQuery({ page: query.page - 1 })"><ChevronLeft :size="15" /></button>
              <span class="movement-page-position">第 {{ query.page }} / {{ pagination.totalPages }} 页</span>
              <button type="button" aria-label="库存流水下一页" :disabled="loading || !!error || query.page >= pagination.totalPages" @click="changeQuery({ page: query.page + 1 })"><ChevronRight :size="15" /></button>
              <button type="button" aria-label="库存流水末页" :disabled="loading || !!error || query.page >= pagination.totalPages" @click="changeQuery({ page: pagination.totalPages })"><ChevronsRight :size="15" /></button>
            </div>
          </footer>
        </div>
        <div v-if="copyFeedback.message" class="movement-copy-notice" role="status">{{ copyFeedback.message }}</div>
      </section>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ArrowDown, ArrowRight, ArrowUp, Check, ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, Copy, Download, Package, Search, X } from '@lucide/vue'
import { RouterLink } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS } from '@/utils/adminAccess'
import { copyToClipboard } from '@/utils/tools'

const props = defineProps({
  item: { type: Object, default: null },
  isFinishedProduct: { type: Boolean, default: false },
  records: { type: Array, default: () => [] },
  query: { type: Object, default: () => ({ page: 1, pageSize: 20, movementType: 'all', keyword: '', sortDirection: 'desc' }) },
  pagination: { type: Object, default: () => ({ total: 0, totalPages: 1 }) },
  summary: { type: Object, default: () => ({}) },
  loading: { type: Boolean, default: false },
  error: { type: String, default: '' }
})
const emit = defineEmits(['close', 'query-change'])
const userStore = useUserStore()
const dialog = ref(null)
const closeButton = ref(null)
const searchInput = ref(null)
const filterType = computed(() => props.query.movementType)
const keyword = ref('')
const showWarehouse = ref(false)
const dateSortDirection = computed(() => props.query.sortDirection)
const expandedKey = ref(null)
const copyFeedback = ref({})
let copyTimer
let searchTimer

const numberFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 3 })
const formatNumber = value => value === null ? '—' : numberFormat.format(value)
const formatSigned = value => `${value > 0 ? '+' : ''}${formatNumber(value)}`
const nullableNumber = value => value == null || value === '' || !Number.isFinite(Number(value)) ? null : Number(value)
const quantityTone = quantity => quantity > 0 ? 'movement-in' : quantity < 0 ? 'movement-out' : ''
const materialUnit = computed(() => props.item?.unit === '未设置' ? '' : props.item?.unit || '')
const inventoryRoutePermissions = ADMIN_ROUTE_BRANCH_PERMISSIONS.INVENTORY
const sourceLabels = {
  sales_shipment: '销售发货',
  sales_shipment_reversal: '撤销发货',
  sales_return: '销售退货',
  stocktake: '库存盘点',
  stocktake_reversal: '盘点反审核',
  warehouse_transfer: '仓库调拨',
  warehouse_transfer_reversal: '调拨反审核',
  material_outbound_reversal: '原料出库冲销',
  stock_inbound_reversal: '成品入库冲销'
}

function sourceDocumentRoute(record) {
  const id = Number(record.sourceDocumentId)
  if (!Number.isSafeInteger(id) || id <= 0) return null
  const params = { id: String(id) }
  if (['stocktake', 'stocktake_reversal'].includes(record.sourceType) &&
    userStore.hasPerm(inventoryRoutePermissions.STOCKTAKES)) return { name: 'admin-inventory-stocktake-detail', params }
  if (['warehouse_transfer', 'warehouse_transfer_reversal'].includes(record.sourceType) &&
    userStore.hasPerm(inventoryRoutePermissions.TRANSFERS)) return { name: 'admin-inventory-transfer-detail', params }
  const query = { documentId: String(id), documentNo: record.documentNo || '' }
  if (record.sourceType === 'material_outbound_reversal' &&
    userStore.hasPerm(inventoryRoutePermissions.MATERIAL_OUTBOUNDS)) return { name: 'admin-inventory-material-outbounds', query }
  if (record.sourceType === 'stock_inbound_reversal' &&
    userStore.hasPerm(inventoryRoutePermissions.STOCK_IN)) return { name: 'admin-inventory-finished-product-inbounds', query }
  return null
}

const filteredRecords = computed(() => props.records.map(record => {
  const incoming = record.movementType === 'in'
  const quantity = Math.abs(nullableNumber(record.quantity) ?? 0)
  const delta = incoming ? quantity : -quantity
  const balanceAfter = nullableNumber(record.balanceAfter)
  const produced = nullableNumber(record.producedQuantity)
  const documentDate = String(record.documentDate || record.createdAt || '')
  return {
    ...record,
    key: record.movementId ?? [record.movementType, record.receiptType, record.sourceDocumentId, record.documentNo, record.warehouseId, record.storeId].join('-'),
    date: documentDate.slice(0, 10),
    documentDate: documentDate.slice(0, 10),
    typeLabel: incoming ? '入库' : '出库',
    tone: incoming ? 'movement-in' : 'movement-out',
    delta,
    balanceAfter,
    balanceBefore: balanceAfter === null ? null : balanceAfter - delta,
    purpose: sourceLabels[record.sourceType] || String(record.remark || '').trim(),
    documentRoute: sourceDocumentRoute(record),
    produced: !incoming && produced > 0 ? produced : null
  }
}))

const metrics = computed(() => {
  const summary = props.summary
  const count = value => props.loading || props.error ? '—' : `${value ?? 0} 笔`
  return [
    { key: 'all', label: '当前库存', value: nullableNumber(props.item?.stock), count: `全部 ${count(summary.totalCount)}`, unit: materialUnit.value },
    { key: 'in', label: '累计入库', value: summary.inQuantity ?? 0, count: count(summary.inCount), unit: materialUnit.value, signed: true },
    { key: 'out', label: '累计出库', value: -(summary.outQuantity ?? 0), count: count(summary.outCount), unit: materialUnit.value, signed: true },
    { key: 'produced', label: '关联成品产出', value: summary.producedQuantity ?? 0, count: count(summary.producedCount), unit: '公斤' }
  ].map(metric => ({
    ...metric,
    value: metric.key !== 'all' && (props.loading || props.error) ? null : metric.value
  }))
})

const pageRange = computed(() => {
  if (!props.pagination.total) return '第 0–0 条'
  const start = (props.query.page - 1) * props.query.pageSize + 1
  return `第 ${start}–${start + props.records.length - 1} 条`
})

const filteredTotals = computed(() => filteredRecords.value.reduce((total, row) => ({
  delta: total.delta + row.delta,
  produced: total.produced + (row.produced ?? 0)
}), { delta: 0, produced: 0 }))

function close() {
  emit('close')
}

watch(() => props.item, (item, _, onCleanup) => {
  if (!item) return
  keyword.value = ''
  showWarehouse.value = false
  expandedKey.value = null
  copyFeedback.value = {}
  const previousFocus = document.activeElement
  const previousOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  closeButton.value?.focus({ preventScroll: true })
  onCleanup(() => {
    clearTimeout(copyTimer)
    clearTimeout(searchTimer)
    document.body.style.overflow = previousOverflow
    if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true })
  })
}, { flush: 'post' })

watch(keyword, value => {
  clearTimeout(searchTimer)
  if (!props.item || value.trim() === props.query.keyword) return
  searchTimer = setTimeout(() => changeQuery({ keyword: value.trim() }), 250)
})
watch(() => props.records, () => { expandedKey.value = null })

function changeQuery(patch) {
  clearTimeout(searchTimer)
  expandedKey.value = null
  emit('query-change', { keyword: keyword.value.trim(), ...patch })
}

function trapFocus(event) {
  const focusable = [...dialog.value.querySelectorAll('button:not(:disabled), input:not(:disabled), select:not(:disabled), [tabindex]')]
    .filter(element => element.tabIndex >= 0 && element.getClientRects().length)
  const first = focusable[0]
  const last = focusable.at(-1)
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last?.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first?.focus()
  }
}

function clearSearch() {
  keyword.value = ''
  changeQuery({ keyword: '' })
  searchInput.value?.focus()
}

function resetFilters() {
  keyword.value = ''
  changeQuery({ movementType: 'all', keyword: '' })
  searchInput.value?.focus()
}

function toggleDateSort() {
  changeQuery({ sortDirection: dateSortDirection.value === 'desc' ? 'asc' : 'desc' })
}

function toggleDetails(key) {
  expandedKey.value = expandedKey.value === key ? null : key
}

async function copyDocument(movement) {
  const item = props.item
  const copied = await copyToClipboard(movement.documentNo)
  if (item !== props.item) return
  clearTimeout(copyTimer)
  copyFeedback.value = {
    key: movement.key,
    copied,
    message: copied ? `已复制单据编号 ${movement.documentNo}` : '复制失败，请手动复制单据编号'
  }
  copyTimer = setTimeout(() => { copyFeedback.value = {} }, 2200)
}

function exportCsv() {
  if (!filteredRecords.value.length) return
  const unit = materialUnit.value ? `（${materialUnit.value}）` : ''
  const header = ['单据编号', '日期', '类型', `变动数量${unit}`, `变动后结存${unit}`, '仓库', '用途', props.isFinishedProduct ? '属性/规格' : '商品属性/规格', '成品数量（公斤）']
  const rows = filteredRecords.value.map(row => [
    row.documentNo, row.date, row.typeLabel, row.delta, row.balanceAfter,
    row.warehouseName, row.purpose, row.variantName || '', row.produced
  ])
  const csv = [header, ...rows].map(row => row.map(value => {
    const safeValue = typeof value === 'string' && /^[\s]*[=+@-]/.test(value) ? `'${value}` : value
    return `"${String(safeValue ?? '').replaceAll('"', '""')}"`
  }).join(',')).join('\r\n')
  const url = URL.createObjectURL(new Blob([`\ufeff${csv}`], { type: 'text/csv;charset=utf-8;' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `${props.item.productName}库存明细_第${props.query.page}页_${rows.length}笔.csv`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
</script>

<style scoped>
.inventory-detail-layer {
  --accent: #00895f;
  --accent-soft: #e7f5ee;
  --out: #cb3030;
  --out-soft: #fceeee;
  --surface: #fff;
  --subtle: #f5f6f8;
  --border: #e1e6ef;
  --border-strong: #d8dee8;
  --text: #141b24;
  --secondary: #506078;
  --muted: #667891;
  --number-font: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  position: fixed;
  inset: 0;
  z-index: 2147482000;
  display: grid;
  place-items: center;
  padding: 8px;
  color: var(--text);
  background: rgba(20, 27, 36, 0.36);
  backdrop-filter: blur(2px);
}

.inventory-detail-modal {
  position: relative;
  display: flex;
  flex-direction: column;
  width: min(100%, 1040px);
  max-height: min(88dvh, calc(100dvh - 16px));
  overflow: hidden;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 14px;
  box-shadow: 0 24px 60px -16px #141b243d, 0 0 0 1px #141b240a;
}

.inventory-detail-header {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 24px;
  border-bottom: 1px solid var(--border);
}

.inventory-detail-title {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 12px;
}

.inventory-detail-icon {
  display: grid;
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  place-items: center;
  color: var(--accent);
  background: var(--accent-soft);
  border-radius: 8px;
}

.inventory-detail-title > div { min-width: 0; }
.inventory-detail-title h2,
.inventory-detail-title p {
  overflow: hidden;
  margin: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.inventory-detail-title h2 { font-size: 16px; font-weight: 650; line-height: 22px; }
.inventory-detail-title p { margin-top: 2px; color: var(--muted); font-size: 12px; line-height: 18px; }
.movement-icon-button {
  display: inline-grid;
  flex: 0 0 auto;
  place-items: center;
  padding: 0;
  color: var(--muted);
  background: transparent;
  border: 0;
  border-radius: 6px;
  cursor: pointer;
}

.inventory-detail-close { width: 32px; height: 32px; }
.movement-icon-button:hover { color: var(--accent); background: var(--accent-soft); }
.inventory-detail-modal :is(button, input, select, [tabindex]):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.inventory-detail-body {
  display: flex;
  min-height: 0;
  flex-direction: column;
  padding: 20px 24px 24px;
}

.movement-summary {
  display: grid;
  flex: 0 0 auto;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  overflow: hidden;
  background: var(--subtle);
  border: 1px solid var(--border);
  border-radius: 10px;
}

.movement-metric {
  --metric-color: var(--text);
  position: relative;
  min-width: 0;
  padding: 14px 16px;
  color: var(--text);
  background: transparent;
  border: 0;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.movement-metric + .movement-metric { border-left: 1px solid var(--border); }
.movement-metric:hover, .movement-metric.is-active { background: var(--surface); }
.movement-metric.is-active { box-shadow: inset 0 -2px var(--metric-color); }
.movement-metric:focus-visible { z-index: 1; outline-offset: -2px !important; }
.metric-in { --metric-color: var(--accent); }
.metric-out { --metric-color: var(--out); }
.metric-all.is-active { box-shadow: inset 0 -2px var(--accent); }

.metric-label {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 4px 8px;
  color: var(--secondary);
  font-size: 12px;
  line-height: 18px;
}

.metric-label small,
.metric-value small { color: var(--muted); font-size: 11.5px; font-weight: 400; white-space: nowrap; }
.metric-value {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 6px;
  margin-top: 7px;
}

.metric-value strong {
  color: var(--metric-color);
  font: 650 20px / 1.15 var(--number-font);
  letter-spacing: -0.04em;
  overflow-wrap: anywhere;
}

.movement-pagination { display: flex; flex: 0 0 auto; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; padding-top: 14px; color: var(--secondary); font-size: 12px; }
.movement-page-controls, .movement-page-size { display: flex; align-items: center; gap: 6px; }
.movement-page-controls { min-width: 0; max-width: 100%; flex-wrap: wrap; }
.movement-page-size { margin-right: 6px; white-space: nowrap; }
.movement-page-controls button, .movement-page-size select { height: 30px; color: var(--secondary); background: var(--surface); border: 1px solid var(--border); border-radius: 6px; font: inherit; }
.movement-page-controls button { display: inline-grid; width: 30px; place-items: center; cursor: pointer; }
.movement-page-controls button:hover:not(:disabled) { color: var(--accent); background: var(--accent-soft); }
.movement-page-controls button:disabled { opacity: 0.4; cursor: default; }
.movement-page-size select { padding: 0 6px; }
.movement-page-position { min-width: 72px; text-align: center; white-space: nowrap; }
.movement-toolbar,
.movement-toolbar-group { display: flex; align-items: center; gap: 12px; }
.movement-toolbar { flex: 0 0 auto; justify-content: space-between; flex-wrap: wrap; margin: 16px 0 14px; }
.movement-search-group { flex: 0 1 auto; min-width: 0; }
.movement-search { position: relative; width: 256px; min-width: 0; }
.movement-search input {
  width: 100%;
  height: 32px;
  padding: 0 30px 0 31px;
  color: var(--text);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  font: inherit;
  font-size: 12px;
}

.movement-search input::placeholder { color: var(--muted); }
.movement-search input::-webkit-search-cancel-button { appearance: none; }
.movement-search-icon,
.movement-clear { position: absolute; top: 50%; transform: translateY(-50%); color: var(--muted); }
.movement-search-icon { left: 11px; pointer-events: none; }
.movement-clear { right: 5px; width: 22px; height: 22px; }

.movement-reset { padding: 2px; color: var(--accent); background: none; border: 0; font-size: 12px; white-space: nowrap; cursor: pointer; }
.movement-reset:hover { text-decoration: underline; text-underline-offset: 3px; }

.movement-switch,
.movement-export {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--secondary);
  font: inherit;
  font-size: 12px;
  white-space: nowrap;
  cursor: pointer;
}

.movement-switch { position: relative; }
.movement-switch input {
  position: absolute;
  right: 0;
  width: 30px;
  height: 18px;
  margin: 0;
  opacity: 0;
  cursor: pointer;
}

.movement-switch-track { position: relative; width: 30px; height: 17px; border-radius: 999px; background: var(--border-strong); pointer-events: none; }
.movement-switch-track::before {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 13px;
  height: 13px;
  background: var(--surface);
  border-radius: 50%;
  content: '';
}

.movement-switch input:checked + .movement-switch-track { background: var(--accent); }
.movement-switch input:checked + .movement-switch-track::before { transform: translateX(13px); }
.movement-switch input:focus-visible + .movement-switch-track { outline: 2px solid var(--accent); outline-offset: 2px; }

.movement-export { height: 32px; padding: 0 12px; background: var(--surface); border: 1px solid var(--border); border-radius: 8px; }
.movement-export:hover:not(:disabled) { color: var(--text); background: var(--subtle); border-color: var(--border-strong); }
.movement-export:disabled { opacity: 0.55; cursor: default; }

.movement-table-wrap {
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--border);
  border-radius: 12px;
  scrollbar-width: thin;
  scrollbar-color: var(--border-strong) transparent;
}

.movement-table {
  width: 100%;
  min-width: 790px;
  border-collapse: separate;
  border-spacing: 0;
  table-layout: fixed;
  font-size: 13px;
}

.movement-table.has-warehouse { min-width: 870px; }
.movement-table.has-attribute { min-width: 850px; }
.movement-table.has-warehouse.has-attribute { min-width: 940px; }
.movement-col-document { width: 21%; }
.movement-col-date { width: 11.5%; }
.movement-col-type { width: 8%; }
.movement-col-quantity { width: 15%; }
.movement-col-balance { width: 15%; }
.movement-col-warehouse { width: 10%; }
.movement-col-produced { width: 14%; }
.has-warehouse .movement-col-document { width: 18%; }
.has-warehouse .movement-col-date { width: 10%; }
.has-warehouse .movement-col-type { width: 7%; }
.has-warehouse .movement-col-quantity,
.has-warehouse .movement-col-balance,
.has-warehouse .movement-col-produced { width: 13%; }
.movement-col-attribute { width: 12%; }
.has-attribute .movement-col-document { width: 18%; }
.has-attribute .movement-col-date { width: 10%; }
.has-attribute .movement-col-type { width: 7%; }
.has-attribute .movement-col-quantity,
.has-attribute .movement-col-balance { width: 13%; }
.has-attribute .movement-col-attribute { width: 12%; }
.has-attribute .movement-col-produced { width: 10%; }
.has-warehouse.has-attribute .movement-col-document { width: 16%; }
.has-warehouse.has-attribute .movement-col-date { width: 9%; }
.has-warehouse.has-attribute .movement-col-type { width: 6%; }
.has-warehouse.has-attribute .movement-col-quantity,
.has-warehouse.has-attribute .movement-col-balance,
.has-warehouse.has-attribute .movement-col-produced { width: 12%; }
.has-warehouse.has-attribute .movement-col-attribute { width: 11%; }

.movement-table th,
.movement-table td { padding: 0 14px; vertical-align: middle; }
.movement-table th {
  position: sticky;
  z-index: 2;
  top: 0;
  height: 39px;
  color: var(--muted);
  background: var(--subtle);
  border-bottom: 1px solid var(--border);
  font-size: 12px;
  font-weight: 500;
  text-align: left;
  white-space: nowrap;
}

.movement-date-sort {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin: -4px -2px;
  padding: 4px 2px;
  color: inherit;
  background: transparent;
  border: 0;
  border-radius: 4px;
  font: inherit;
  cursor: pointer;
}

.movement-date-sort:hover,
.movement-table th[aria-sort="ascending"] .movement-date-sort,
.movement-table th[aria-sort="descending"] .movement-date-sort { color: var(--accent); }

.movement-row td { height: 50px; border-bottom: 1px solid var(--border); cursor: pointer; }
.movement-row:hover td,
.movement-row.is-expanded td { background: #f8fafb; }
.movement-row.is-expanded td { border-bottom-color: transparent; }
.movement-row:last-child td { border-bottom: 0; }
.movement-document { display: flex; align-items: center; gap: 4px; min-width: 0; }
.movement-document-number {
  min-width: 0;
  overflow: hidden;
  padding: 0;
  color: var(--accent);
  background: none;
  border: 0;
  font: 500 12px var(--number-font);
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.movement-document-number:hover { text-decoration: underline; text-underline-offset: 3px; }
.movement-copy { width: 24px; height: 24px; opacity: 0; }
.movement-row:hover .movement-copy, .movement-row:focus-within .movement-copy { opacity: 1; }
.movement-date { color: var(--secondary); font: 12px var(--number-font); white-space: nowrap; }
.movement-type { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: 11.5px; line-height: 17px; white-space: nowrap; }
.movement-in { color: var(--accent); }
.movement-out { color: var(--out); }
.movement-type.movement-in { background: var(--accent-soft); }
.movement-type.movement-out { background: var(--out-soft); }
.movement-number { text-align: right !important; white-space: nowrap; }
td.movement-number { font: 500 12px var(--number-font); }
.movement-number small,
.movement-line-detail small { margin-left: 5px; color: var(--muted); font: 400 11.5px / 1.4 system-ui, sans-serif; }
.movement-muted { color: var(--muted); }
.movement-warehouse { color: var(--secondary); }
.movement-warehouse,
.movement-purpose { padding-block: 8px !important; overflow-wrap: anywhere; }
.movement-attribute { overflow: hidden; color: var(--secondary); text-overflow: ellipsis; white-space: nowrap; }
.movement-archived { display: block; color: var(--muted); font-size: 11px; }
.movement-source-link { color: var(--accent); font-weight: 600; text-underline-offset: 3px; }

.movement-detail-row td { padding: 0 14px 12px; background: #f8fafb; border-bottom: 1px solid var(--border); }
.movement-line-detail {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 22px;
  align-items: center;
  padding: 10px 12px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-left: 2px solid var(--accent);
  border-radius: 0 7px 7px 0;
  font-size: 12px;
}

.movement-line-detail span { color: var(--muted); }
.movement-line-detail strong { font-family: var(--number-font); }
.movement-balance-change { display: flex; flex-wrap: wrap; align-items: baseline; gap: 6px; }
.movement-balance-change svg { align-self: center; color: var(--muted); }

.movement-table tfoot td {
  position: sticky;
  z-index: 1;
  bottom: 0;
  height: 43px;
  background: var(--subtle);
  border-top: 1px solid var(--border-strong);
  white-space: nowrap;
}

.movement-table tfoot td:first-child { color: var(--secondary); }
.movement-table tfoot td:first-child strong { color: var(--text); }
.movement-state {
  display: grid;
  min-height: 108px;
  place-items: center;
  padding: 16px;
  color: var(--secondary);
  border: 1px solid var(--border);
  border-radius: 12px;
  font-size: 13px;
  text-align: center;
}

.movement-state.movement-out { color: var(--out); }
.movement-table-empty { border: 0; }
.movement-copy-notice {
  position: absolute;
  z-index: 3;
  right: 24px;
  bottom: 24px;
  padding: 8px 12px;
  color: white;
  background: var(--text);
  border-radius: 8px;
  box-shadow: 0 8px 18px #141b2429;
  font-size: 12px;
  pointer-events: none;
}

@media (max-width: 720px) {
  .inventory-detail-modal { max-height: calc(100dvh - 16px); }
  .inventory-detail-header { padding: 12px 16px; }
  .inventory-detail-body { padding: 14px 16px 16px; }
  .movement-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .movement-metric { padding: 10px 12px; }
  .movement-metric:nth-child(odd) { border-left: 0; }
  .movement-metric:nth-child(n + 3) { border-top: 1px solid var(--border); }
  .metric-value strong { font-size: 18px; }
  .movement-toolbar { gap: 8px; margin: 12px 0 10px; }
  .movement-search-group { flex: 1 1 230px; }
  .movement-search { width: 100%; max-width: 256px; }
  .movement-copy-notice { right: 16px; bottom: 16px; }
}

@media (max-height: 530px) {
  .inventory-detail-body { overflow-y: auto; }
  .movement-table-wrap { flex-shrink: 0; }
}

@media (hover: none) {
  .movement-copy { opacity: 1; }
}
</style>
