<template>
  <main class="transfer-page">
    <header class="workflow-header">
      <div>
        <p class="eyebrow">库存管理 / 调拨</p>
        <h1>仓库调拨</h1>
        <p class="intro">同一门店内选择调出仓和调入仓，在库存表的“调拨数量”列填写本次要移动的数量。</p>
      </div>
      <div class="header-actions">
        <button class="btn btn-secondary" type="button" @click="router.push('/admin/inventory')">返回成品库存</button>
        <button class="btn btn-secondary" type="button" :disabled="loading" @click="refreshAll">刷新</button>
      </div>
    </header>

    <ol class="workflow-steps" aria-label="调拨操作步骤">
      <li class="is-current"><span>1</span><div><strong>选择门店和仓库</strong><small>先选调出仓，再选同门店调入仓</small></div></li>
      <li><span>2</span><div><strong>录入调拨数量</strong><small>在调出库存表中按商品填写</small></div></li>
      <li><span>3</span><div><strong>确认并过账</strong><small>提交后立即更新两边库存</small></div></li>
    </ol>

    <section class="table-panel transfer-card" aria-labelledby="create-transfer-title">
      <div class="section-heading">
        <div>
          <h2 id="create-transfer-title">第一步：设置调拨范围</h2>
          <p>目标仓只能选同一门店下的其他仓库；数量填在下方商品列表最后一列。</p>
        </div>
        <span class="status-pill">确认后立即过账</span>
      </div>

      <div class="transfer-fields">
        <label>
          <span>门店</span>
          <select v-model.number="form.storeId" :disabled="busy || !storeOptions.length">
            <option v-for="store in storeOptions" :key="store.id" :value="store.id">{{ store.name }}</option>
          </select>
        </label>
        <label>
          <span>调出仓库</span>
          <select v-model.number="form.sourceWarehouseId" :disabled="busy || !sourceWarehouses.length">
            <option v-for="warehouse in sourceWarehouses" :key="warehouse.id" :value="warehouse.id">{{ warehouse.name }}</option>
          </select>
        </label>
        <label>
          <span>调入仓库</span>
          <select v-model.number="form.destinationWarehouseId" :disabled="busy || !destinationWarehouses.length">
            <option v-for="warehouse in destinationWarehouses" :key="warehouse.id" :value="warehouse.id">{{ warehouse.name }}</option>
          </select>
        </label>
        <label>
          <span>单据日期</span>
          <input v-model="form.documentDate" type="date" :disabled="busy" />
        </label>
        <label class="remark-field">
          <span>备注</span>
          <input v-model.trim="form.remark" type="text" maxlength="500" placeholder="可填写调拨原因" :disabled="busy" />
        </label>
      </div>

      <div class="inventory-toolbar">
        <div>
          <h3>第二步：填写要调拨的商品</h3>
          <p v-if="form.sourceWarehouseId">调出仓：{{ sourceWarehouseName }} · 共 {{ sourceBalances.length }} 条商品 / 批次库存</p>
        </div>
        <input v-model.trim="keyword" type="search" placeholder="搜索商品、编号、批次或库位" aria-label="搜索调拨库存" />
      </div>

      <div v-if="pageError" class="inline-message error" role="alert">{{ pageError }}</div>
      <div v-else-if="successMessage" class="inline-message success" role="status">{{ successMessage }}</div>
      <div v-if="loadingBalances" class="empty-state">正在读取调出仓库存…</div>
      <div v-else-if="!visibleBalances.length" class="empty-state">当前调出仓没有可调拨库存。</div>
      <div v-else class="table-scroll">
        <table class="inventory-table">
          <thead>
            <tr>
              <th>类型</th><th>商品 / 规格</th><th>批次</th><th>库位</th><th class="number-cell">在库数量</th><th class="number-cell">调拨数量（填写）</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in visibleBalances" :key="item.balanceId">
              <td><span class="type-tag" :class="item.productType">{{ typeLabel(item.productType) }}</span></td>
              <td><strong>{{ item.productName }}</strong><small v-if="item.productCode">{{ item.productCode }}</small><small v-if="item.variantId">属性 #{{ item.variantId }}</small></td>
              <td>{{ item.batchNo || '—' }}</td>
              <td>{{ item.binCode || '—' }}</td>
              <td class="number-cell">{{ formatQuantity(item.quantity) }}</td>
              <td class="number-cell">
                <input
                  class="quantity-input"
                  type="number"
                  min="0"
                  :max="item.quantity"
                  step="0.0000001"
                  :aria-label="`${item.productName} 调拨数量`"
                  :value="quantities[item.balanceId] || ''"
                  :disabled="busy"
                  @input="handleQuantityInput(item, $event)"
                />
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <footer class="form-footer">
        <span>已填 {{ selectedLines.length }} 行 · 合计 {{ formatQuantity(selectedQuantity) }} 件/个 · 未填写数量的商品不会移动</span>
        <button class="btn btn-primary" type="button" :disabled="busy || !selectedLines.length || !canSubmit" @click="submitTransfer">
          {{ saving ? '正在调拨…' : '第三步：确认调拨并立即过账' }}
        </button>
      </footer>
    </section>

    <section class="table-panel transfer-card history-card" aria-labelledby="transfer-history-title">
      <div class="section-heading">
        <div><h2 id="transfer-history-title">调拨记录</h2><p>每张单据都能追溯调出仓、调入仓和对应库存明细。</p></div>
        <span class="history-count">{{ transfers.length }} 张</span>
      </div>
      <div v-if="historyError" class="inline-message error" role="alert">{{ historyError }}</div>
      <div v-if="loadingHistory" class="empty-state">正在加载调拨记录…</div>
      <div v-else-if="!transfers.length" class="empty-state">暂无调拨记录。</div>
      <div v-else class="table-scroll">
        <table class="history-table">
          <thead><tr><th>单号</th><th>日期</th><th>门店</th><th>调出仓</th><th>调入仓</th><th>状态</th><th></th></tr></thead>
          <tbody>
            <tr v-for="transfer in transfers" :key="transfer.id" :class="{ selected: selectedTransfer?.id === transfer.id }">
              <td><strong>{{ transfer.documentNo }}</strong></td>
              <td>{{ transfer.documentDate }}</td>
              <td>{{ storeName(transfer.storeId) }}</td>
              <td>{{ warehouseName(transfer.sourceWarehouseId) }}</td>
              <td>{{ warehouseName(transfer.destinationWarehouseId) }}</td>
              <td><span class="status-pill">{{ transfer.status === 'posted' ? '已过账' : '已取消' }}</span></td>
              <td><button class="text-button" type="button" @click="openTransfer(transfer.id)">查看明细</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="selectedTransfer" class="detail-panel">
        <div class="detail-heading">
          <div><h3>{{ selectedTransfer.documentNo }}</h3><p>{{ warehouseName(selectedTransfer.sourceWarehouseId) }} → {{ warehouseName(selectedTransfer.destinationWarehouseId) }} · {{ selectedTransfer.documentDate }}</p></div>
          <button class="text-button" type="button" @click="selectedTransfer = null">收起</button>
        </div>
        <table class="history-table"><thead><tr><th>商品</th><th>类型</th><th>批次/库位</th><th class="number-cell">调拨数量</th></tr></thead>
          <tbody><tr v-for="line in selectedTransfer.items" :key="line.id"><td>{{ line.productName }}</td><td>{{ typeLabel(line.productType) }}</td><td>{{ line.batchNo || '—' }} / {{ line.binCode || '—' }}</td><td class="number-cell">{{ formatQuantity(line.quantity) }}</td></tr></tbody>
        </table>
        <p v-if="selectedTransfer.remark" class="detail-remark">备注：{{ selectedTransfer.remark }}</p>
      </div>
    </section>
  </main>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { useRoute, useRouter } from 'vue-router'

const userStore = useUserStore()
const route = useRoute()
const router = useRouter()
const stores = ref([])
const warehouses = ref([])
const sourceBalances = ref([])
const transfers = ref([])
const quantities = reactive({})
const keyword = ref('')
const loading = ref(false)
const loadingBalances = ref(false)
const loadingHistory = ref(false)
const saving = ref(false)
const pageError = ref('')
const historyError = ref('')
const successMessage = ref('')
const selectedTransfer = ref(null)
const requestKey = ref(makeRequestKey())

const form = reactive({
  storeId: null,
  sourceWarehouseId: null,
  destinationWarehouseId: null,
  documentDate: localDate(),
  remark: ''
})

const canSubmit = computed(() => {
  const hasStore = storeOptions.value.some(item => Number(item.id) === Number(form.storeId))
  return hasStore && Number(form.sourceWarehouseId) > 0 && Number(form.destinationWarehouseId) > 0
    && Number(form.sourceWarehouseId) !== Number(form.destinationWarehouseId) && Boolean(form.documentDate)
})
const storeOptions = computed(() => stores.value.filter(store => store.status === 'active' && canAccessStore(store.id)))
const warehouseOptions = computed(() => warehouses.value.filter(warehouse => warehouse.status === 'active' && canAccessWarehouse(warehouse.id)))
const sourceWarehouses = computed(() => warehouseOptions.value.filter(item => Number(item.storeId) === Number(form.storeId)))
const destinationWarehouses = computed(() => sourceWarehouses.value.filter(item => Number(item.id) !== Number(form.sourceWarehouseId)))
const sourceWarehouseName = computed(() => warehouseName(form.sourceWarehouseId))
const visibleBalances = computed(() => {
  const term = keyword.value.toLocaleLowerCase()
  if (!term) return sourceBalances.value
  return sourceBalances.value.filter(item => [item.productName, item.productCode, item.batchNo, item.binCode]
    .some(value => String(value || '').toLocaleLowerCase().includes(term)))
})
const selectedLines = computed(() => sourceBalances.value
  .filter(item => Number(quantities[item.balanceId]) > 0)
  .map(item => ({ balanceId: Number(item.balanceId), quantity: Number(quantities[item.balanceId]) })))
const selectedQuantity = computed(() => selectedLines.value.reduce((sum, item) => sum + item.quantity, 0))

function canAccessStore(id) {
  return userStore.allStores || userStore.isSuperAdmin || userStore.storeIds.map(Number).includes(Number(id))
}
function canAccessWarehouse(id) {
  return userStore.allWarehouses || userStore.isSuperAdmin || userStore.warehouseIds.map(Number).includes(Number(id))
}
function localDate() {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}
function makeRequestKey() {
  return globalThis.crypto?.randomUUID?.() || `transfer-${Date.now()}-${Math.random().toString(16).slice(2)}`
}
function formatQuantity(value) {
  return Number(value || 0).toLocaleString('zh-CN', { maximumFractionDigits: 7 })
}
function typeLabel(type) {
  return type === 'raw-material' ? '原材料' : '成品'
}
function storeName(id) {
  return stores.value.find(item => Number(item.id) === Number(id))?.name || `门店 #${id}`
}
function warehouseName(id) {
  return warehouses.value.find(item => Number(item.id) === Number(id))?.name || `仓库 #${id || '—'}`
}
function errorMessage(error, fallback) {
  return error?.response?.data?.message || error?.message || fallback
}
function setQuantity(id, raw, max) {
  const parsed = Number(raw)
  if (!raw || !Number.isFinite(parsed) || parsed <= 0) {
    delete quantities[id]
    return
  }
  quantities[id] = Math.min(parsed, Number(max) || parsed)
}
function handleQuantityInput(item, event) {
  setQuantity(item.balanceId, event.target.value, item.quantity)
  event.target.value = quantities[item.balanceId] ?? ''
}

async function loadReferenceData() {
  loading.value = true
  pageError.value = ''
  try {
    const [storeResult, warehouseResult] = await Promise.all([
      request.get('/stores'), request.get('/warehouses')
    ])
    stores.value = Array.isArray(storeResult) ? storeResult : []
    warehouses.value = Array.isArray(warehouseResult) ? warehouseResult : []
    if (!storeOptions.value.some(item => Number(item.id) === Number(form.storeId))) {
      form.storeId = storeOptions.value[0]?.id ?? null
    }
    const requestedWarehouseId = Number(route.query.warehouseId)
    const sources = sourceWarehouses.value
    form.sourceWarehouseId = sources.some(item => Number(item.id) === requestedWarehouseId)
      ? requestedWarehouseId
      : (sources[0]?.id ?? null)
    const destinations = destinationWarehouses.value
    if (!destinations.some(item => Number(item.id) === Number(form.destinationWarehouseId))) {
      form.destinationWarehouseId = destinations[0]?.id ?? null
    }
  } catch (error) {
    pageError.value = errorMessage(error, '门店和仓库列表加载失败。')
  } finally {
    loading.value = false
  }
}

async function loadSourceBalances() {
  sourceBalances.value = []
  for (const key of Object.keys(quantities)) delete quantities[key]
  if (!form.storeId || !form.sourceWarehouseId) return
  loadingBalances.value = true
  pageError.value = ''
  try {
    const result = await request.get('/warehouse-transfer-balances', {
      params: { storeId: form.storeId, warehouseId: form.sourceWarehouseId }
    })
    sourceBalances.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    pageError.value = errorMessage(error, '调出仓库存加载失败。')
  } finally {
    loadingBalances.value = false
  }
}

async function loadHistory() {
  loadingHistory.value = true
  historyError.value = ''
  try {
    const result = await request.get('/warehouse-transfers')
    transfers.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    historyError.value = errorMessage(error, '调拨记录加载失败。')
  } finally {
    loadingHistory.value = false
  }
}

async function openTransfer(id) {
  try {
    const result = await request.get(`/warehouse-transfers/${id}`)
    selectedTransfer.value = result?.transfer || null
  } catch (error) {
    historyError.value = errorMessage(error, '调拨明细加载失败。')
  }
}

async function submitTransfer() {
  if (!canSubmit.value || !selectedLines.value.length || saving.value) return
  if (!window.confirm(`确认将 ${selectedLines.value.length} 项库存从“${sourceWarehouseName.value}”调拨到“${warehouseName(form.destinationWarehouseId)}”并立即过账吗？`)) return
  saving.value = true
  pageError.value = ''
  successMessage.value = ''
  try {
    const result = await request.post('/warehouse-transfers', {
      ...form,
      requestKey: requestKey.value,
      items: selectedLines.value
    })
    successMessage.value = `调拨单 ${result?.transfer?.documentNo || ''} 已过账。`
    requestKey.value = makeRequestKey()
    selectedTransfer.value = result?.transfer || null
    await Promise.all([loadSourceBalances(), loadHistory()])
  } catch (error) {
    pageError.value = errorMessage(error, '调拨失败，请刷新后核对库存再试。')
  } finally {
    saving.value = false
  }
}

function refreshAll() {
  void Promise.all([loadSourceBalances(), loadHistory()])
}

watch(() => form.storeId, () => {
  const choices = sourceWarehouses.value
  if (!choices.some(item => Number(item.id) === Number(form.sourceWarehouseId))) {
    form.sourceWarehouseId = choices[0]?.id ?? null
  }
  const destinations = destinationWarehouses.value
  if (!destinations.some(item => Number(item.id) === Number(form.destinationWarehouseId))) {
    form.destinationWarehouseId = destinations[0]?.id ?? null
  }
})
watch(() => form.sourceWarehouseId, () => {
  if (Number(form.sourceWarehouseId) === Number(form.destinationWarehouseId)) {
    form.destinationWarehouseId = destinationWarehouses.value[0]?.id ?? null
  }
  void loadSourceBalances()
})
onMounted(async () => {
  const queryStoreId = Number(route.query.storeId)
  if (queryStoreId > 0) form.storeId = queryStoreId
  await loadReferenceData()
  await loadHistory()
})
</script>

<style scoped>
.transfer-page {
  --inv-brand: #08765a;
  --inv-brand-bg: #e9f7f1;
  --inv-brand-border: #a8dcca;
  --inv-text: #172033;
  --inv-muted: #5b6c80;
  --inv-surface: #fff;
  --inv-soft: #f7f9fc;
  --inv-hover: #f1f5f9;
  --inv-border: #e1e8ef;
  --inv-border-strong: #cbd7e2;
  display: grid;
  gap: 14px;
  min-width: 0;
  width: 100%;
  color: var(--inv-text);
}
.workflow-header, .section-heading, .inventory-toolbar, .form-footer, .detail-heading, .header-actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.workflow-header { align-items: flex-start; padding: 3px 2px; }
.workflow-header h1 { margin: 2px 0 5px; font-size: 24px; line-height: 1.25; }
.eyebrow { margin: 0; color: var(--inv-brand); font-size: 12px; font-weight: 700; }
.intro, .section-heading p, .inventory-toolbar p, .detail-heading p { margin: 4px 0 0; color: var(--inv-muted); font-size: 13px; line-height: 1.55; }
.header-actions { justify-content: flex-end; flex-wrap: wrap; }
.btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 34px; padding: 0 10px; border: 1px solid transparent; border-radius: 7px; font: inherit; font-size: 12px; font-weight: 600; white-space: nowrap; cursor: pointer; }
.btn:disabled { cursor: not-allowed; opacity: .55; }
.btn-secondary { border-color: var(--inv-border-strong); background: var(--inv-surface); color: var(--inv-muted); }
.btn-secondary:hover:not(:disabled) { background: var(--inv-hover); color: var(--inv-text); }
.btn-primary { border-color: var(--inv-brand); background: var(--inv-brand); color: #fff; }
.btn-primary:hover:not(:disabled) { background: #086248; }
.workflow-steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin: 0; padding: 0; list-style: none; }
.workflow-steps li { display: flex; align-items: center; gap: 9px; min-width: 0; padding: 10px 11px; border: 1px solid var(--inv-border); border-radius: 9px; background: var(--inv-surface); }
.workflow-steps li > span { display: grid; flex: 0 0 27px; place-items: center; height: 27px; border-radius: 50%; background: #edf1f5; color: var(--inv-muted); font-size: 12px; font-weight: 700; }
.workflow-steps li div { display: grid; gap: 2px; min-width: 0; }
.workflow-steps strong { color: #26364c; font-size: 12px; }
.workflow-steps small { overflow: hidden; color: var(--inv-muted); font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }
.workflow-steps li.is-current { border-color: var(--inv-brand-border); background: var(--inv-brand-bg); }
.workflow-steps li.is-current > span { background: var(--inv-brand); color: #fff; }
.table-panel { min-width: 0; overflow: hidden; padding: 15px; border: 1px solid var(--inv-border); border-radius: 12px; background: var(--inv-surface); box-shadow: 0 2px 5px rgba(16, 34, 56, .04); }
.section-heading { align-items: flex-start; margin-bottom: 12px; }
.section-heading h2, .inventory-toolbar h3, .detail-heading h3 { margin: 0; font-size: 16px; }
.status-pill, .history-count { display: inline-flex; align-items: center; padding: 5px 9px; border-radius: 999px; background: var(--inv-brand-bg); color: var(--inv-brand); font-size: 11px; font-weight: 650; white-space: nowrap; }
.transfer-fields { display: grid; grid-template-columns: repeat(6, minmax(110px, 1fr)); gap: 10px; margin-bottom: 14px; }
.transfer-fields label { display: grid; gap: 5px; color: var(--inv-muted); font-size: 12px; font-weight: 600; }
.transfer-fields select, .transfer-fields input, .inventory-toolbar input, .quantity-input { width: 100%; min-height: 35px; padding: 6px 9px; border: 1px solid var(--inv-border-strong); border-radius: 7px; color: var(--inv-text); background: #fff; font: inherit; font-size: 12px; }
.transfer-fields select:focus, .transfer-fields input:focus, .inventory-toolbar input:focus, .quantity-input:focus { outline: 2px solid var(--inv-brand-bg); border-color: var(--inv-brand); }
.remark-field { grid-column: span 2; }
.inventory-toolbar { margin: 0 0 10px; padding: 9px 10px; border: 1px solid var(--inv-border); border-radius: 8px; background: var(--inv-soft); }
.inventory-toolbar input { width: min(330px, 42%); }
.table-scroll { overflow-x: auto; border: 1px solid var(--inv-border); border-radius: 8px; }
table { width: 100%; border-collapse: collapse; font-size: 12px; }
th, td { padding: 9px 10px; border-bottom: 1px solid #edf0f5; text-align: left; white-space: nowrap; }
th { background: var(--inv-soft); color: var(--inv-muted); font-size: 11px; font-weight: 650; }
tbody tr:hover { background: #f8fafc; }
td strong { color: #26364c; }
td small { display: block; margin-top: 3px; color: #8791a3; font-size: 10px; }
.number-cell { text-align: right; font-variant-numeric: tabular-nums; }
.quantity-input { width: 122px; min-height: 34px; text-align: right; font-weight: 600; }
.type-tag { display: inline-flex; padding: 4px 7px; border-radius: 6px; background: #eaf2fd; color: #215e9e; font-size: 10px; }
.type-tag.raw-material { background: #fff4dc; color: #955000; }
.form-footer { align-items: center; margin-top: 11px; padding: 10px 11px; border: 1px solid var(--inv-brand-border); border-radius: 8px; background: var(--inv-brand-bg); color: #385e50; font-size: 11px; }
.empty-state { padding: 26px 14px; color: #8791a3; text-align: center; font-size: 12px; }
.inline-message { margin: 9px 0; padding: 9px 11px; border-radius: 7px; font-size: 12px; }
.inline-message.error { background: #fff0ef; color: #a72e24; }
.inline-message.success { background: #ecfdf3; color: #137347; }
.history-table tr.selected { background: var(--inv-brand-bg); }
.text-button { padding: 2px 5px; border: 0; background: transparent; color: var(--inv-brand); font: inherit; font-size: 11px; font-weight: 600; cursor: pointer; }
.detail-panel { margin-top: 12px; padding: 12px; border: 1px solid var(--inv-border); border-radius: 8px; background: var(--inv-soft); }
.detail-heading { margin-bottom: 9px; }
.detail-remark { margin: 10px 0 0; color: var(--inv-muted); font-size: 12px; }
@media (max-width: 900px) { .transfer-fields { grid-template-columns: repeat(2, minmax(130px, 1fr)); } }
@media (max-width: 640px) {
  .workflow-header, .form-footer { align-items: flex-start; flex-direction: column; }
  .header-actions { justify-content: flex-start; }
  .workflow-steps { grid-template-columns: 1fr; }
  .transfer-fields { grid-template-columns: 1fr; }
  .remark-field { grid-column: auto; }
  .inventory-toolbar { align-items: stretch; flex-direction: column; }
  .inventory-toolbar input { width: 100%; }
  .quantity-input { width: 110px; }
  .form-footer .btn { width: 100%; }
}
</style>
