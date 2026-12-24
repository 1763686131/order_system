<template>
  <main class="transfer-page">
    <section v-if="!entryOnly" class="transfer-list" aria-labelledby="transfer-title">
      <header class="list-toolbar">
        <div class="list-title">
          <h1 id="transfer-title">仓库调拨</h1>
          <span>{{ visibleTransfers.length }} 张单据</span>
        </div>
        <div class="list-actions">
          <select v-model.number="storeFilter" aria-label="筛选门店">
            <option :value="null">全部门店</option>
            <option v-for="store in activeStores" :key="store.id" :value="store.id">{{ store.name }}</option>
          </select>
          <label class="search-field">
            <Search :size="15" aria-hidden="true" />
            <input v-model.trim="query" type="search" aria-label="搜索调拨单" placeholder="搜索单号或仓库" />
          </label>
          <button class="sheet-button icon-button" type="button" title="刷新列表" aria-label="刷新列表" :disabled="loadingHistory || loadingReferences" @click="refreshList">
            <RefreshCw :size="16" aria-hidden="true" />
          </button>
          <button class="sheet-button primary-button" type="button" @click="goCreate">
            <Plus :size="16" aria-hidden="true" />新建调拨
          </button>
        </div>
      </header>

      <p v-if="historyError" class="inline-message error" role="alert">{{ historyError }}</p>
      <p v-if="referenceError" class="inline-message error" role="alert">{{ referenceError }}</p>
      <p v-if="successMessage" class="inline-message success" role="status">{{ successMessage }}</p>

      <div class="list-table-wrap" :aria-busy="loadingHistory">
        <table class="list-table">
          <thead>
            <tr><th>单据编号</th><th>单据日期</th><th>门店</th><th>调出仓库</th><th>调入仓库</th><th>制单人</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-if="loadingHistory && !transfers.length"><td colspan="8" class="empty-cell">正在读取调拨单据…</td></tr>
            <tr v-else-if="!visibleTransfers.length"><td colspan="8" class="empty-cell">{{ historyError ? '调拨单据暂不可用' : transfers.length ? '没有符合筛选条件的调拨单' : '暂无调拨单，点击「新建调拨」录入。' }}</td></tr>
            <tr v-for="transfer in visibleTransfers" :key="transfer.id">
              <td><button class="link-button document-no" type="button" @click="goDetail(transfer.id)">{{ transfer.documentNo }}</button></td>
              <td>{{ transfer.documentDate }}</td>
              <td>{{ storeName(transfer.storeId) }}</td>
              <td>{{ warehouseName(transfer.sourceWarehouseId) }}</td>
              <td>{{ warehouseName(transfer.destinationWarehouseId) }}</td>
              <td>{{ transfer.createdBy || '—' }}</td>
              <td><span class="status-label" :class="{ posted: transfer.status === 'posted' }">{{ statusLabel(transfer.status) }}</span></td>
              <td><button class="link-button" type="button" @click="goDetail(transfer.id)">查看明细</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="mode" ref="sheet" class="transfer-sheet transfer-editor" aria-labelledby="transfer-sheet-title">
        <form novalidate class="sheet-form" :aria-busy="saving || loadingDetail" @submit.prevent="submitTransfer">
          <header class="sheet-header">
            <ArrowLeftRight class="sheet-symbol" :size="20" aria-hidden="true" />
            <h2 id="transfer-sheet-title">仓库调拨单</h2>
            <button v-if="editing" ref="chooseButton" class="sheet-button primary-button" type="button" :disabled="!canPick || saving" @click="openPicker()">
              <Plus :size="15" aria-hidden="true" />选择商品
            </button>
            <span v-if="detail" class="status-label" :class="{ posted: detail.status === 'posted' }">{{ statusLabel(detail.status) }}</span>
            <button class="sheet-button icon-button close-button" type="button" title="返回单据列表" aria-label="关闭调拨单" :disabled="saving" @click="closeSheet()">
              <X :size="18" aria-hidden="true" />
            </button>
          </header>

          <p v-if="dialogError" class="inline-message error" role="alert">{{ dialogError }}</p>
          <p v-if="loadingDetail" class="sheet-empty" role="status">正在读取单据明细…</p>
          <template v-else-if="editing || detail">
            <div class="sheet-fields">
              <label class="document-field">
                <span>门店</span>
                <select v-if="editing" :value="form.storeId ?? ''" :disabled="saving || loadingReferences" @change="changeStore">
                  <option value="">请选择</option>
                  <option v-for="store in activeStores" :key="store.id" :value="store.id">{{ store.name }}</option>
                </select>
                <input v-else :value="storeName(detail.storeId)" readonly />
              </label>
              <label class="document-field">
                <span>调出仓库</span>
                <select v-if="editing" :value="form.sourceWarehouseId ?? ''" :disabled="saving || !sourceWarehouses.length" @change="changeSourceWarehouse">
                  <option value="">请选择</option>
                  <option v-for="warehouse in sourceWarehouses" :key="warehouse.id" :value="warehouse.id">{{ warehouse.name }}</option>
                </select>
                <input v-else :value="warehouseName(detail.sourceWarehouseId)" readonly />
              </label>
              <label class="document-field">
                <span>调入仓库</span>
                <select v-if="editing" v-model.number="form.destinationWarehouseId" :disabled="saving || !destinationWarehouses.length">
                  <option :value="null">请选择</option>
                  <option v-for="warehouse in destinationWarehouses" :key="warehouse.id" :value="warehouse.id">{{ warehouse.name }}</option>
                </select>
                <input v-else :value="warehouseName(detail.destinationWarehouseId)" readonly />
              </label>
              <label class="document-field">
                <span>单据日期</span>
                <input v-if="editing" v-model="form.documentDate" type="date" :disabled="saving" />
                <input v-else :value="detail.documentDate" readonly />
              </label>
              <label class="document-field">
                <span>单据编号</span>
                <input :value="detail?.documentNo || '保存时自动生成'" readonly />
              </label>
            </div>

            <p v-if="editing && referenceError" class="inline-message error" role="alert">{{ referenceError }}</p>
            <p v-else-if="editing && !loadingReferences && !canPick" class="sheet-tip">没有可用的调出范围，请先选择有权限的门店和仓库。</p>
            <p v-else-if="editing && form.sourceWarehouseId && !destinationWarehouses.length" class="sheet-tip">当前门店没有其他可访问的启用仓库。</p>

            <section v-if="editing && pickerTarget != null" class="product-picker" :style="pickerStyle" aria-label="选择调拨商品">
              <div class="picker-toolbar">
                <div class="picker-types" role="group" aria-label="库存类型">
                  <button v-for="type in stockTypes" :key="type.value" type="button" :class="{ selected: pickerType === type.value }" :aria-pressed="pickerType === type.value" :disabled="saving" @click="pickerType = type.value">
                    {{ type.label }}
                  </button>
                </div>
                <label class="search-field">
                  <Search :size="15" aria-hidden="true" />
                  <input ref="pickerSearch" v-model.trim="pickerQuery" type="search" aria-label="搜索调出库存" placeholder="搜索名称、编码、规格、批次或库位" :disabled="saving" @keydown.enter.prevent />
                </label>
                <button class="sheet-button icon-button" type="button" aria-label="刷新调出库存" title="刷新调出库存" :disabled="loadingBalances || saving" @click="loadBalances()">
                  <RefreshCw :size="15" aria-hidden="true" />
                </button>
                <button class="sheet-button icon-button" type="button" aria-label="关闭商品选择" title="关闭商品选择" @click="closePicker(true)">
                  <X :size="16" aria-hidden="true" />
                </button>
              </div>
              <p v-if="balancesError" class="inline-message error" role="alert">{{ balancesError }}</p>
              <div class="picker-table-wrap" :aria-busy="loadingBalances">
                <table class="picker-table">
                  <thead><tr><th>商品信息</th><th>库存类型</th><th>规格 / 属性</th><th>批次 / 库位</th><th class="number-cell">在库数量</th><th>操作</th></tr></thead>
                  <tbody>
                    <tr v-if="loadingBalances"><td colspan="6" class="empty-cell">正在读取调出仓库存…</td></tr>
                    <tr v-else-if="!pickerBalances.length"><td colspan="6" class="empty-cell">{{ balancesError ? '调出仓库存暂不可用' : emptyPickerMessage }}</td></tr>
                    <tr v-for="item in loadingBalances ? [] : pickerBalances" :key="item.balanceId">
                      <td><strong>{{ item.productName }}</strong><small v-if="item.productCode" class="product-code">{{ item.productCode }}</small></td>
                      <td>{{ stockTypeLabel(item.productType) }}</td>
                      <td>{{ specificationLabel(item) }}</td>
                      <td>{{ item.batchNo || '—' }} / {{ item.binCode || '—' }}</td>
                      <td class="number-cell">{{ formatQuantity(item.quantity) }} {{ item.unit }}</td>
                      <td><button class="link-button" type="button" :disabled="isSelected(item)" @click="selectProduct(item)">{{ isSelected(item) ? '已添加' : '选用' }}</button></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            <div class="grid-wrap">
              <table class="products-table" aria-label="调拨商品明细">
                <colgroup>
                  <col class="sequence-column" /><col v-if="editing" class="actions-column" /><col class="product-column" />
                  <col class="type-column" /><col class="spec-column" /><col class="unit-column" /><col class="batch-column" /><col class="bin-column" />
                  <col v-if="editing" class="number-column" /><col class="number-column" />
                </colgroup>
                <thead>
                  <tr>
                    <th class="center-cell">序号</th><th v-if="editing" class="center-cell">操作</th><th>商品信息 <b v-if="editing">*</b></th>
                    <th>库存类型</th><th>规格 / 属性</th><th>单位</th><th>批次号</th><th>库位</th>
                    <th v-if="editing" class="number-cell">在库数量</th><th class="number-cell">调拨数量 <b v-if="editing">*</b></th>
                  </tr>
                </thead>
                <tbody v-if="editing">
                  <tr v-for="(line, index) in rows" :key="line.key" :class="{ 'active-row': pickerTarget === line.key }">
                    <td class="center-cell sequence-cell">{{ index + 1 }}</td>
                    <td class="center-cell actions-cell">
                      <button class="row-button" type="button" :aria-label="'在第 ' + (index + 1) + ' 行下方插入一行'" title="在下方插入一行" :disabled="saving || rows.length >= MAX_LINES" @click="addRow(index)"><Plus :size="16" aria-hidden="true" /></button>
                      <button class="row-button remove-button" type="button" :aria-label="'删除第 ' + (index + 1) + ' 行'" title="删除此行" :disabled="saving" @click="removeRow(index)"><Trash2 :size="15" aria-hidden="true" /></button>
                    </td>
                    <td>
                      <button class="product-cell" :class="{ 'selected-product': line.item }" type="button" :disabled="!canPick || saving" :title="line.item?.productName" :aria-label="'为第 ' + (index + 1) + ' 行选择商品' + (line.item ? '，当前为 ' + line.item.productName : '')" @click="openPicker(line, $event.currentTarget)">
                        <span>{{ line.item?.productName || '请选择商品' }}<small v-if="line.item?.productCode">{{ line.item.productCode }}</small></span>
                        <ChevronDown :size="14" aria-hidden="true" />
                      </button>
                    </td>
                    <td>{{ line.item ? stockTypeLabel(line.item.productType) : '' }}</td>
                    <td :title="line.item ? specificationLabel(line.item) : ''">{{ line.item ? specificationLabel(line.item) : '' }}</td>
                    <td>{{ line.item?.unit || '' }}</td>
                    <td>{{ line.item?.batchNo || '' }}</td>
                    <td>{{ line.item?.binCode || '' }}</td>
                    <td class="number-cell" :class="{ 'stale-stock': line.item && !balanceById.has(line.item.balanceId) && !loadingBalances }">{{ line.item ? formatQuantity(currentQuantity(line)) : '' }}</td>
                    <td>
                      <input v-if="line.item" :ref="element => setQuantityRef(line.key, element)" v-model="line.quantity" type="number" min="0.0000001" step="0.0000001" :max="currentQuantity(line)" :disabled="saving" :aria-label="'第 ' + (index + 1) + ' 行调拨数量'" placeholder="填写数量" @wheel="blurOnWheel" />
                    </td>
                  </tr>
                </tbody>
                <tbody v-else>
                  <tr v-for="(line, index) in detail.items" :key="line.id">
                    <td class="center-cell sequence-cell">{{ index + 1 }}</td>
                    <td :title="line.productName"><strong>{{ line.productName }}</strong><small v-if="line.productCode" class="product-code">{{ line.productCode }}</small></td>
                    <td>{{ stockTypeLabel(line.productType) }}</td>
                    <td :title="specificationLabel(line)">{{ specificationLabel(line) }}</td>
                    <td>{{ line.unit || '—' }}</td>
                    <td>{{ line.batchNo || '—' }}</td>
                    <td>{{ line.binCode || '—' }}</td>
                    <td class="number-cell">{{ formatQuantity(line.quantity) }}</td>
                  </tr>
                </tbody>
                <tfoot>
                  <tr><td :colspan="editing ? 9 : 7"><strong>合计</strong><span>已{{ editing ? '选' : '录入' }} {{ itemCount }} 项</span></td><td class="number-cell" :title="quantitySummary">{{ quantitySummary }}</td></tr>
                </tfoot>
              </table>
            </div>

            <footer class="sheet-footer">
              <label class="document-field creator-field">
                <span>制单人</span><input :value="editing ? (userStore.name || userStore.username) : (detail.createdBy || '—')" readonly />
              </label>
              <label class="document-field remark-field">
                <span>备注信息</span>
                <input v-if="editing" v-model.trim="form.remark" maxlength="500" placeholder="请输入调拨备注" :disabled="saving" />
                <input v-else :value="detail.remark" readonly />
              </label>
              <button v-if="editing" class="sheet-button primary-button save-button" type="submit" :disabled="saving || loadingBalances || !itemCount">
                {{ saving ? '正在过账…' : '保存并过账' }}
              </button>
            </footer>
          </template>
        </form>
    </section>
  </main>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { ArrowLeftRight, ChevronDown, Plus, RefreshCw, Search, Trash2, X } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'

const MAX_LINES = 300
const stockTypes = [
  { value: 'all', label: '全部库存' },
  { value: 'finished-product', label: '成品库存' },
  { value: 'raw-material', label: '原材料库存' }
]
const userStore = useUserStore()
const route = useRoute()
const router = useRouter()
const stores = ref([])
const warehouses = ref([])
const transfers = ref([])
const storeFilter = ref(null)
const query = ref('')
const loadingHistory = ref(false)
const loadingReferences = ref(false)
const historyError = ref('')
const referenceError = ref('')
const successMessage = ref('')
const sheet = ref(null)
const chooseButton = ref(null)
const mode = ref('')
const detail = ref(null)
const loadingDetail = ref(false)
const dialogError = ref('')
const saving = ref(false)
const rows = ref([])
const sourceBalances = ref([])
const loadingBalances = ref(false)
const balancesError = ref('')
const pickerTarget = ref(null)
const pickerSearch = ref(null)
const pickerType = ref('all')
const pickerQuery = ref('')
const pickerStyle = ref({})
const quantityRefs = new Map()
const form = reactive({
  storeId: null, sourceWarehouseId: null, destinationWarehouseId: null,
  documentDate: '', remark: '', requestKey: ''
})
let nextRowKey = 0
let balanceRequest = 0
let detailRequest = 0
let pickerOpener = null
let pickerAnchor = null

const entryOnly = computed(() => route.name === 'admin-inventory-transfer-new' || route.name === 'admin-inventory-transfer-detail')
const editing = computed(() => mode.value === 'create')
const activeStores = computed(() => stores.value.filter(store => store.status === 'active' &&
  (userStore.isSuperAdmin || userStore.allStores || userStore.storeIds.map(Number).includes(Number(store.id)))))
const sourceWarehouses = computed(() => warehouses.value.filter(warehouse =>
  warehouse.status === 'active' && Number(warehouse.storeId) === form.storeId &&
  (userStore.isSuperAdmin || userStore.allWarehouses || userStore.warehouseIds.map(Number).includes(Number(warehouse.id)))))
const destinationWarehouses = computed(() => sourceWarehouses.value.filter(warehouse => Number(warehouse.id) !== form.sourceWarehouseId))
const visibleTransfers = computed(() => {
  const keyword = query.value.toLocaleLowerCase()
  return transfers.value.filter(transfer => (!storeFilter.value || Number(transfer.storeId) === storeFilter.value) &&
    (!keyword || [transfer.documentNo, storeName(transfer.storeId), warehouseName(transfer.sourceWarehouseId), warehouseName(transfer.destinationWarehouseId)]
      .some(value => String(value || '').toLocaleLowerCase().includes(keyword))))
})
const canPick = computed(() => Boolean(form.storeId && form.sourceWarehouseId && !loadingReferences.value))
const enteredRows = computed(() => rows.value.filter(line => line.item))
const itemCount = computed(() => editing.value ? enteredRows.value.length : detail.value?.items?.length || 0)
const balanceById = computed(() => new Map(sourceBalances.value.map(item => [item.balanceId, item])))
const pickerTypeBalances = computed(() => sourceBalances.value.filter(item => pickerType.value === 'all' || item.productType === pickerType.value))
const pickerBalances = computed(() => {
  const keyword = pickerQuery.value.toLocaleLowerCase()
  return pickerTypeBalances.value.filter(item => !keyword || [
    item.productName, item.productCode, item.specification, item.variantName, item.batchNo, item.binCode
  ].some(value => String(value || '').toLocaleLowerCase().includes(keyword)))
})
const emptyPickerMessage = computed(() => {
  if (pickerTypeBalances.value.length) return '没有匹配的商品或批次。'
  if (pickerType.value === 'all') return '当前调出仓没有可调拨库存。'
  return '当前调出仓没有可调拨的' + stockTypeLabel(pickerType.value) + '库存。'
})
const quantitySummary = computed(() => {
  const totals = new Map()
  const items = editing.value
    ? enteredRows.value.map(line => ({ quantity: Number(line.quantity), unit: line.item.unit }))
    : detail.value?.items || []
  for (const item of items) {
    const quantity = Number(item.quantity)
    if (!Number.isFinite(quantity) || quantity <= 0) continue
    const unit = item.unit || ''
    totals.set(unit, (totals.get(unit) || 0) + quantity)
  }
  return [...totals].map(([unit, amount]) => [formatQuantity(amount), unit].filter(Boolean).join(' ')).join(' / ') || '—'
})

function formatQuantity(value) {
  return Number(value || 0).toLocaleString('zh-CN', { maximumFractionDigits: 7 })
}
function localDate() {
  const now = new Date()
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, '0'), String(now.getDate()).padStart(2, '0')].join('-')
}
function stockTypeLabel(type) {
  return type === 'raw-material' ? '原材料' : '成品'
}
function specificationLabel(item) {
  return [...new Set([item.specification, item.variantName || (item.variantId ? '属性 #' + item.variantId : '')].filter(Boolean))].join(' / ') || '—'
}
function statusLabel(status) {
  return status === 'posted' ? '已过账' : '已取消'
}
function storeName(id) {
  return stores.value.find(item => Number(item.id) === Number(id))?.name || (id ? '门店 #' + id : '—')
}
function warehouseName(id) {
  return warehouses.value.find(item => Number(item.id) === Number(id))?.name || (id ? '仓库 #' + id : '—')
}
function getErrorMessage(error, fallback) {
  return error?.response?.data?.message || fallback
}
function newRow() {
  return { key: ++nextRowKey, item: null, quantity: '' }
}
function resetRows() {
  rows.value = Array.from({ length: 6 }, newRow)
}
function addRow(index) {
  if (rows.value.length < MAX_LINES) rows.value.splice(index + 1, 0, newRow())
}
function removeRow(index) {
  if (pickerTarget.value === rows.value[index]?.key) closePicker()
  rows.value.splice(index, 1)
  if (!rows.value.length) addRow(-1)
}
function setQuantityRef(key, element) {
  if (element) quantityRefs.set(key, element)
  else quantityRefs.delete(key)
}
function blurOnWheel(event) {
  if (document.activeElement === event.currentTarget) event.currentTarget.blur()
}
function currentQuantity(line) {
  return balanceById.value.get(line.item?.balanceId)?.quantity ?? 0
}
function isSelected(item) {
  return rows.value.some(line => line.key !== pickerTarget.value && line.item?.balanceId === item.balanceId)
}
function resetDestination() {
  form.destinationWarehouseId = destinationWarehouses.value.length === 1 ? Number(destinationWarehouses.value[0].id) : null
}
function initializeScope() {
  const requestedWarehouse = warehouses.value.find(warehouse => Number(warehouse.id) === Number(route.query.warehouseId))
  const requestedStoreId = Number(storeFilter.value || route.query.storeId || requestedWarehouse?.storeId)
  const store = activeStores.value.find(choice => Number(choice.id) === requestedStoreId) || activeStores.value[0]
  form.storeId = store ? Number(store.id) : null
  const source = sourceWarehouses.value.find(choice => Number(choice.id) === Number(requestedWarehouse?.id)) || sourceWarehouses.value[0]
  form.sourceWarehouseId = source ? Number(source.id) : null
  resetDestination()
}
function clearBalanceState() {
  balanceRequest++
  sourceBalances.value = []
  loadingBalances.value = false
  balancesError.value = ''
}
function resetProducts() {
  closePicker()
  resetRows()
  clearBalanceState()
  dialogError.value = ''
}
function confirmScopeChange(event, previous) {
  if (!enteredRows.value.length || window.confirm('更换调出范围会清空已选商品，确定继续吗？')) return true
  event.target.value = previous ?? ''
  return false
}
function changeStore(event) {
  if (!confirmScopeChange(event, form.storeId)) return
  form.storeId = Number(event.target.value) || null
  form.sourceWarehouseId = Number(sourceWarehouses.value[0]?.id) || null
  resetDestination()
  resetProducts()
}
function changeSourceWarehouse(event) {
  if (!confirmScopeChange(event, form.sourceWarehouseId)) return
  form.sourceWarehouseId = Number(event.target.value) || null
  if (!destinationWarehouses.value.some(warehouse => Number(warehouse.id) === form.destinationWarehouseId)) resetDestination()
  resetProducts()
}

async function loadReferences() {
  loadingReferences.value = true
  referenceError.value = ''
  try {
    const [storeResult, warehouseResult] = await Promise.all([request.get('/stores'), request.get('/warehouses')])
    stores.value = Array.isArray(storeResult) ? storeResult : []
    warehouses.value = Array.isArray(warehouseResult) ? warehouseResult : []
    const requested = Number(route.query.storeId)
    if (requested && activeStores.value.some(store => Number(store.id) === requested)) storeFilter.value = requested
    if (editing.value && !form.storeId) initializeScope()
  } catch (error) {
    referenceError.value = getErrorMessage(error, '门店和仓库加载失败，请刷新列表后重试。')
  } finally {
    loadingReferences.value = false
  }
}
async function loadHistory() {
  loadingHistory.value = true
  historyError.value = ''
  try {
    const result = await request.get('/warehouse-transfers')
    transfers.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    historyError.value = getErrorMessage(error, '调拨单据加载失败。')
  } finally {
    loadingHistory.value = false
  }
}
function refreshList() {
  successMessage.value = ''
  if (!loadingReferences.value && (!stores.value.length || referenceError.value)) void loadReferences()
  if (!loadingHistory.value) void loadHistory()
}
function goCreate() {
  router.push({ name: 'admin-inventory-transfer-new', query: {
    storeId: route.query.storeId,
    warehouseId: route.query.warehouseId,
    productType: route.query.productType
  } })
}
function goDetail(id) {
  router.push({ name: 'admin-inventory-transfer-detail', params: { id: String(id) } })
}
async function loadBalances() {
  if (!canPick.value) return
  const currentRequest = ++balanceRequest
  loadingBalances.value = true
  balancesError.value = ''
  try {
    const result = await request.get('/warehouse-transfer-balances', {
      params: { storeId: form.storeId, warehouseId: form.sourceWarehouseId }
    })
    if (currentRequest === balanceRequest) sourceBalances.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    if (currentRequest === balanceRequest) balancesError.value = getErrorMessage(error, '调出仓库存加载失败，请重试。')
  } finally {
    if (currentRequest === balanceRequest) loadingBalances.value = false
  }
}
function updatePickerPosition() {
  if (pickerTarget.value == null || !pickerAnchor?.getBoundingClientRect) return
  const rect = pickerAnchor.getBoundingClientRect()
  const width = Math.min(840, Math.max(420, window.innerWidth - 24))
  const left = Math.max(12, Math.min(rect.left, window.innerWidth - width - 12))
  pickerStyle.value = {
    left: `${left}px`,
    top: `${Math.max(8, rect.bottom + 5)}px`,
    width: `${width}px`
  }
}
async function openPicker(line, trigger = document.activeElement) {
  if (!canPick.value || saving.value) return
  let target = line || rows.value.find(row => !row.item)
  if (!target) {
    if (rows.value.length >= MAX_LINES) return
    addRow(rows.value.length - 1)
    target = rows.value.at(-1)
  }
  pickerOpener = trigger
  pickerAnchor = trigger
  pickerTarget.value = target.key
  pickerType.value = target.item?.productType || pickerType.value
  pickerQuery.value = ''
  window.addEventListener('resize', updatePickerPosition)
  window.addEventListener('scroll', updatePickerPosition, true)
  if (!loadingBalances.value) void loadBalances()
  await nextTick()
  updatePickerPosition()
  pickerSearch.value?.focus()
}
function closePicker(restoreFocus = false) {
  pickerTarget.value = null
  window.removeEventListener('resize', updatePickerPosition)
  window.removeEventListener('scroll', updatePickerPosition, true)
  pickerStyle.value = {}
  if (restoreFocus) {
    if (pickerOpener?.isConnected) pickerOpener.focus()
    else chooseButton.value?.focus()
  }
  pickerOpener = null
  pickerAnchor = null
}
async function selectProduct(item) {
  const line = rows.value.find(row => row.key === pickerTarget.value)
  if (!line || isSelected(item) || saving.value) return
  if (line.item?.balanceId !== item.balanceId) {
    line.item = item
    line.quantity = ''
  }
  closePicker()
  dialogError.value = ''
  await nextTick()
  quantityRefs.get(line.key)?.focus()
}
async function showSheet() {
  await nextTick()
  if (mode.value && sheet.value) sheet.value.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
function openCreate() {
  successMessage.value = ''
  mode.value = 'create'
  detail.value = null
  form.documentDate = localDate()
  form.remark = ''
  form.requestKey = globalThis.crypto?.randomUUID?.() || 'transfer-' + Date.now() + '-' + Math.random().toString(16).slice(2)
  pickerType.value = route.query.productType === 'raw-material' ? 'raw-material' : 'all'
  resetProducts()
  initializeScope()
  void showSheet()
}
async function openDetail(id) {
  const currentRequest = ++detailRequest
  mode.value = 'detail'
  dialogError.value = ''
  detail.value = null
  loadingDetail.value = true
  void showSheet()
  try {
    const result = await request.get('/warehouse-transfers/' + id)
    if (currentRequest === detailRequest) detail.value = result?.transfer || null
  } catch (error) {
    if (currentRequest === detailRequest) dialogError.value = getErrorMessage(error, '调拨明细加载失败。')
  } finally {
    if (currentRequest === detailRequest) loadingDetail.value = false
  }
}
function closeSheet(force = false) {
  if (!force && (saving.value || (editing.value && (enteredRows.value.length || form.remark) &&
    !window.confirm('本次录入尚未保存，确定关闭吗？')))) return
  mode.value = ''
  closePicker()
  clearBalanceState()
  detailRequest++
  loadingDetail.value = false
  if (entryOnly.value) {
    router.push({ name: 'admin-inventory-transfers', query: {
      storeId: form.storeId ? String(form.storeId) : undefined,
      productType: route.query.productType
    } })
  }
}
async function submitTransfer() {
  if (!editing.value || saving.value || loadingBalances.value || !enteredRows.value.length) return
  dialogError.value = ''
  if (!form.storeId || !form.sourceWarehouseId || !form.destinationWarehouseId || !form.documentDate) {
    dialogError.value = '请选择门店、调出仓库、调入仓库和单据日期。'
    return
  }
  const items = []
  for (const [index, line] of rows.value.entries()) {
    if (!line.item) continue
    const quantity = Number(line.quantity)
    const available = currentQuantity(line)
    if (!Number.isFinite(quantity) || quantity < 0.0000001 || quantity > available) {
      dialogError.value = '第 ' + (index + 1) + ' 行请填写大于 0 且不超过在库数量的调拨数量。'
      quantityRefs.get(line.key)?.focus()
      return
    }
    items.push({ balanceId: line.item.balanceId, quantity })
  }
  if (!window.confirm('确认将 ' + items.length + ' 项库存从「' + warehouseName(form.sourceWarehouseId) + '」调拨到「' + warehouseName(form.destinationWarehouseId) + '」并过账吗？')) return
  saving.value = true
  try {
    const result = await request.post('/warehouse-transfers', { ...form, items })
    const transfer = result.transfer
    successMessage.value = '调拨单 ' + transfer.documentNo + ' 已过账。'
    if (storeFilter.value && storeFilter.value !== Number(transfer.storeId)) storeFilter.value = Number(transfer.storeId)
    query.value = ''
    closeSheet(true)
    await loadHistory()
  } catch (error) {
    dialogError.value = getErrorMessage(error, '调拨未能确认，请核对库存后重试。')
    if (error?.response?.status === 400) await loadBalances()
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await loadReferences()
  if (entryOnly.value) {
    if (route.name === 'admin-inventory-transfer-detail') await openDetail(Number(route.params.id))
    else openCreate()
  } else {
    await loadHistory()
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', updatePickerPosition)
  window.removeEventListener('scroll', updatePickerPosition, true)
})

watch(() => route.fullPath, async () => {
  if (route.name === 'admin-inventory-transfers') {
    mode.value = ''
    detail.value = null
    await loadHistory()
    return
  }
  if (!entryOnly.value) return
  if (route.name === 'admin-inventory-transfer-detail') await openDetail(Number(route.params.id))
  else openCreate()
})
</script>

<style scoped>
.transfer-page { display: grid; gap: 14px; min-width: 0; }
.transfer-list, .transfer-sheet {
  --ink: #17212b;
  --muted: #637383;
  --border: #dce6ed;
  --line: #e9eef1;
  --surface: #fff;
  --soft: #f8fafb;
  --accent: #08755e;
  --primary: #0d8b70;
  color: var(--ink);
}
.transfer-list { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; box-shadow: 0 2px 7px #17212b08; }
.list-toolbar, .list-title, .list-actions, .sheet-header, .sheet-footer, .picker-toolbar {
  display: flex; align-items: center; gap: 10px;
}
.list-toolbar { justify-content: space-between; padding: 14px 16px; flex-wrap: wrap; }
.list-title h1, .sheet-header h2 { margin: 0; font-size: 18px; line-height: 1.4; font-weight: 700; white-space: nowrap; }
.list-title > span { color: var(--muted); font-size: 12px; white-space: nowrap; }
.list-actions { flex-wrap: wrap; }
.list-actions select, .search-field, .sheet-button {
  min-height: 34px; border: 1px solid var(--border); border-radius: 5px; background: var(--surface); color: var(--ink); font: inherit; font-size: 13px;
}
.list-actions select { padding: 0 8px; }
.search-field { display: flex; align-items: center; gap: 6px; padding: 0 8px; color: var(--muted); }
.search-field input { width: 176px; min-width: 0; border: 0; background: transparent; color: var(--ink); font: inherit; }
.sheet-button { display: inline-flex; align-items: center; justify-content: center; gap: 5px; padding: 0 10px; cursor: pointer; white-space: nowrap; }
.sheet-button:hover:not(:disabled) { background: #edf8f4; }
.sheet-button.primary-button { background: var(--primary); border-color: var(--primary); color: #fff; font-weight: 600; }
.sheet-button.primary-button:hover:not(:disabled) { background: var(--accent); }
.icon-button { width: 34px; padding: 0; }
.list-table-wrap, .picker-table-wrap, .grid-wrap { overflow: auto; }
.list-table, .picker-table, .products-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.list-table { min-width: 840px; }
.list-table th, .list-table td, .picker-table th, .picker-table td { text-align: left; padding: 8px 12px; border-bottom: 1px solid var(--line); }
.list-table th, .picker-table th, .products-table th { background: var(--soft); color: var(--muted); font-size: 12px; font-weight: 650; white-space: nowrap; }
.list-table tbody tr:last-child td { border-bottom: 0; }
.list-table tbody tr:hover, .picker-table tbody tr:hover { background: #f5faf8; }
.status-label { display: inline-block; padding: 3px 8px; border-radius: 4px; background: #eff2f5; color: var(--muted); font-size: 12px; white-space: nowrap; }
.status-label.posted { background: #e6f6ef; color: var(--accent); }
.link-button { border: 0; padding: 3px 0; background: none; color: var(--accent); font: inherit; cursor: pointer; white-space: nowrap; }
.link-button:hover:not(:disabled) { text-decoration: underline; }
.document-no { font-weight: 650; font-variant-numeric: tabular-nums; }
.list-table .empty-cell, .picker-table .empty-cell { text-align: center; padding: 34px 12px; color: var(--muted); }
.inline-message { border-radius: 4px; padding: 8px 10px; margin: 6px 14px; font-size: 13px; }
.inline-message.error { color: #9b2d37; background: #fff1f2; }
.inline-message.success { color: var(--accent); background: #e6f6ef; }

.transfer-sheet {
  width: 100%; max-width: none; margin: 0; padding: 0; border: 1px solid var(--border); border-radius: 8px;
  background: var(--surface); box-shadow: 0 2px 7px #17212b08; overflow: hidden;
}
.transfer-editor { scroll-margin-top: 14px; }
.sheet-form { margin: 0; }
.sheet-header { padding: 10px 14px; border-bottom: 1px solid var(--line); }
.sheet-symbol { color: var(--accent); }
.close-button { margin-left: auto; }
.sheet-fields { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 12px 14px; }
.document-field { display: flex; align-items: stretch; flex: 0 1 220px; min-width: 0; border: 1px solid var(--border); border-radius: 4px; overflow: hidden; font-size: 13px; }
.document-field > span { display: flex; align-items: center; flex: none; padding: 0 9px; min-height: 35px; color: var(--muted); background: var(--soft); border-right: 1px solid var(--border); white-space: nowrap; }
.document-field input, .document-field select { width: 100%; min-width: 0; padding: 0 8px; border: 0; border-radius: 0; background: var(--surface); color: var(--ink); font: inherit; }
.document-field input[readonly] { color: var(--muted); background: #fcfdfd; }
.sheet-tip, .sheet-empty { margin: 0; padding: 0 14px 10px; font-size: 13px; color: var(--muted); }
.sheet-empty { padding: 28px 14px; text-align: center; }
.grid-wrap { margin: 0 14px; border: 1px solid var(--border); border-radius: 4px; max-height: min(52vh, 480px); }
.products-table { min-width: 1030px; table-layout: fixed; }
.products-table th, .products-table td { height: 40px; border-bottom: 1px solid var(--line); border-right: 1px solid var(--line); padding: 4px 8px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: left; }
.products-table th { position: sticky; top: 0; z-index: 1; }
.products-table th:last-child, .products-table td:last-child { border-right: 0; }
.products-table tfoot td { height: 38px; border-bottom: 0; background: var(--soft); color: var(--accent); font-weight: 700; }
.products-table tfoot td:last-child { white-space: normal; overflow-wrap: anywhere; }
.products-table tfoot span { margin-left: 10px; color: var(--muted); font-weight: 400; }
.products-table b { color: #ba343e; }
.products-table tbody tr:focus-within, .products-table .active-row { background: #f2faf7; }
.sequence-column { width: 45px; }
.actions-column { width: 72px; }
.product-column { width: 24%; }
.type-column { width: 95px; }
.spec-column { width: 15%; }
.unit-column { width: 60px; }
.batch-column, .bin-column { width: 9%; }
.number-column { width: 120px; }
.products-table .center-cell { text-align: center; }
.picker-table .number-cell, .products-table .number-cell { text-align: right; font-variant-numeric: tabular-nums; }
.sequence-cell { color: var(--muted); background: var(--soft); font-variant-numeric: tabular-nums; }
.products-table .actions-cell { padding: 2px; }
.row-button { width: 26px; height: 26px; display: inline-grid; place-items: center; border: 0; border-radius: 4px; background: transparent; color: var(--accent); cursor: pointer; padding: 0; }
.row-button:hover:not(:disabled) { background: #e1f4ec; }
.row-button.remove-button { color: #b5363e; }
.row-button.remove-button:hover:not(:disabled) { background: #fff1f2; }
.product-cell { display: flex; align-items: center; justify-content: space-between; gap: 4px; width: 100%; height: 30px; text-align: left; overflow: hidden; padding: 0; border: 0; background: transparent; color: var(--muted); font: inherit; cursor: pointer; }
.product-cell > span { overflow: hidden; text-overflow: ellipsis; }
.product-cell svg { flex: none; }
.product-cell.selected-product, .product-cell:hover:not(:disabled) { color: var(--accent); }
.product-cell small, .product-code { margin-left: 6px; color: var(--muted); font-size: 11px; font-weight: 400; }
.products-table input[type="number"] { width: 100%; height: 30px; min-width: 0; appearance: textfield; padding: 0 6px; border: 1px solid #cfe6dc; border-radius: 3px; color: var(--ink); background: var(--surface); font: inherit; font-variant-numeric: tabular-nums; text-align: right; }
.products-table input::-webkit-inner-spin-button, .products-table input::-webkit-outer-spin-button { appearance: none; margin: 0; }
.stale-stock { color: #a2313a; }
.sheet-footer { flex-wrap: wrap; padding: 12px 14px; }
.creator-field { flex-basis: 190px; }
.remark-field { flex: 1 1 230px; }
.save-button { min-width: 132px; min-height: 37px; }

.product-picker { position: fixed; z-index: 1000; max-width: calc(100vw - 24px); max-height: min(420px, calc(100vh - 16px)); overflow: hidden; margin: 0; border: 1px solid #cbe5dc; border-radius: 5px; background: #fcfefd; box-shadow: 0 8px 23px #17212b26; }
.picker-toolbar { padding: 6px 8px; flex-wrap: wrap; }
.picker-types { display: inline-flex; gap: 2px; margin-right: auto; padding: 3px; border-radius: 5px; background: #edf4f1; }
.picker-types button { min-height: 26px; border: 0; border-radius: 3px; padding: 0 9px; white-space: nowrap; color: var(--muted); background: transparent; font: inherit; font-size: 12px; cursor: pointer; }
.picker-types .selected { color: var(--accent); background: var(--surface); box-shadow: 0 1px 3px #17212b15; font-weight: 650; }
.picker-toolbar .search-field input { width: 235px; }
.picker-table-wrap { max-height: min(26vh, 230px); }
.picker-table { min-width: 680px; }
.picker-table th { position: sticky; top: 0; }
.picker-table td { padding: 5px 12px; }
button:disabled { opacity: .55; cursor: default; }
button:focus-visible, input:focus-visible, select:focus-visible { outline: 2px solid #76cbb4; outline-offset: -1px; }

@media (max-width: 760px) {
  .list-toolbar, .sheet-header, .sheet-fields, .sheet-footer { padding-inline: 9px; }
  .grid-wrap, .product-picker { margin-inline: 9px; }
  .document-field { flex: 1 1 145px; }
  .sheet-footer .remark-field { flex-basis: 190px; }
  .picker-toolbar .search-field input { width: 170px; }
}
</style>
