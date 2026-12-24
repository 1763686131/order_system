<template>
  <main class="stocktake-page">
    <header class="workflow-header">
      <div>
        <p class="eyebrow">库存管理 / 盘点</p>
        <h1>库存盘点</h1>
        <p class="intro">选定门店和仓库后开始盘点，商品库存明细会自动载入。逐行填写实盘数量，保存后核对差异。</p>
      </div>
      <div class="header-actions">
        <button class="btn btn-secondary" type="button" @click="router.push('/admin/inventory')">返回成品库存</button>
        <button class="btn btn-secondary" type="button" :disabled="busy" @click="refreshAll">刷新</button>
      </div>
    </header>

    <ol class="workflow-steps" aria-label="盘点操作步骤">
      <li :class="{ 'is-complete': !!selectedStocktake, 'is-current': !selectedStocktake }"><span>1</span><div><strong>选择盘点范围</strong><small>门店和仓库</small></div></li>
      <li :class="{ 'is-complete': !!selectedStocktake }"><span>2</span><div><strong>载入库存明细</strong><small>系统按商品、规格、批次和库位列出</small></div></li>
      <li :class="{ 'is-current': selectedStocktake?.status === 'draft', 'is-complete': selectedStocktake?.status === 'audited' }"><span>3</span><div><strong>录入实盘数量</strong><small>在明细表“实盘数量”列填写并保存</small></div></li>
      <li :class="{ 'is-current': selectedStocktake?.status === 'audited' }"><span>4</span><div><strong>核对并审核</strong><small>审核后才会调整库存</small></div></li>
    </ol>

    <section class="notice" role="note">
      <strong>过账说明</strong>
      <span>草稿和保存实盘数都不会改库存。审核时会把创建快照至录盘时点的出入库流水计入账面数，只过账实盘差额；录盘之后发生的出入库会保留。</span>
    </section>

    <section class="table-panel create-panel" aria-labelledby="create-stocktake-title">
      <div class="section-heading">
        <div>
          <h2 id="create-stocktake-title">第一步：选择门店和仓库</h2>
          <p>开始后会载入该仓所有在库商品明细，下一步就在明细表中输入每项实盘数量。</p>
        </div>
        <span class="quiet-tag">审核后调整</span>
      </div>

      <div class="create-fields">
        <label>
          <span>门店</span>
          <select v-model.number="form.storeId" :disabled="busy || !storeOptions.length">
            <option v-for="store in storeOptions" :key="store.id" :value="Number(store.id)">{{ store.name }}</option>
          </select>
        </label>
        <label>
          <span>仓库</span>
          <select v-model.number="form.warehouseId" :disabled="busy || !warehouseOptions.length">
            <option v-for="warehouse in warehouseOptions" :key="warehouse.id" :value="Number(warehouse.id)">{{ warehouse.name }}</option>
          </select>
        </label>
        <label>
          <span>单据日期</span>
          <input v-model="form.documentDate" type="date" :disabled="busy" />
        </label>
        <label class="remark-field">
          <span>备注</span>
          <input v-model.trim="form.remark" type="text" maxlength="500" placeholder="可填写盘点批次或说明" :disabled="busy" />
        </label>
      </div>

      <div v-if="existingDraft" class="draft-warning" role="status">
        该门店/仓库已有未完成盘点：{{ existingDraft.documentNo }}。请在下方历史记录中继续，不能重复创建。
        <button class="text-button" type="button" @click="openStocktake(existingDraft.id)">打开草稿</button>
      </div>
      <div v-if="pageError" class="message error" role="alert">{{ pageError }}</div>
      <div v-else-if="successMessage" class="message success" role="status">{{ successMessage }}</div>

      <footer class="create-footer">
        <span v-if="!storeOptions.length">当前账号没有可盘点的门店或仓库范围。</span>
        <span v-else>同一仓库一次只能有一张未审核盘点单。</span>
        <button class="btn btn-primary start-count-button" type="button" :disabled="busy || !canStartStocktake" @click="startOrContinueStocktake">
          {{ creating ? '正在载入商品…' : existingDraft ? '继续录入实盘数量' : '开始盘点并载入商品' }}
        </button>
      </footer>
    </section>

    <section v-if="selectedStocktake" ref="detailSection" class="table-panel detail-panel" aria-labelledby="stocktake-detail-title">
      <div class="detail-heading">
        <div>
          <div class="title-line">
            <h2 id="stocktake-detail-title">{{ selectedStocktake.documentNo }}</h2>
            <span class="status-tag" :class="selectedStocktake.status">{{ statusLabel(selectedStocktake.status) }}</span>
          </div>
          <p>{{ storeName(selectedStocktake.storeId) }} · {{ warehouseName(selectedStocktake.warehouseId) }} · 单据日期 {{ selectedStocktake.documentDate }}</p>
          <p class="snapshot-meta">账面快照：{{ selectedStocktake.snapshotAt || selectedStocktake.createdAt }} · 版本 {{ selectedStocktake.version }}</p>
        </div>
        <button class="text-button" type="button" @click="selectedStocktake = null">收起明细</button>
      </div>

      <div class="detail-actions">
        <div>
          <strong>{{ selectedStocktake.items?.length || 0 }} 条库存明细</strong>
          <span v-if="selectedStocktake.status === 'draft'">请在下方每行的“实盘数量”框中录入现场数量，再点“保存实盘数”。</span>
          <span v-else>该盘点单已审核；实际调整已写入库存流水。</span>
        </div>
        <div class="button-row">
          <button
            v-if="selectedStocktake.status === 'draft'"
            class="button secondary"
            type="button"
            :disabled="busy || !hasUnsavedCounts"
            @click="saveCounts"
          >{{ savingCounts ? '保存中…' : '保存实盘数' }}</button>
          <button
            v-if="selectedStocktake.status === 'draft'"
            class="button primary audit-button"
            type="button"
            :disabled="busy || !canAudit"
            @click="auditStocktake"
          >{{ auditing ? '审核中…' : '审核并调整库存' }}</button>
        </div>
      </div>
      <p v-if="selectedStocktake.status === 'draft' && !userStore.hasPerm('admin.inventory.stock_inbound.audit')" class="permission-note">
        需要“库存入库审核”权限的人员审核后，差异才会调整库存。
      </p>

      <div v-if="selectedStocktake.status === 'draft' && hasUnsavedCounts" class="draft-warning" role="status">
        有未保存的实盘数量；差异为暂估值。保存后会按每条明细的录盘时点流水重新计算，未保存时不能审核。
      </div>
      <div v-if="detailError" class="message error" role="alert">{{ detailError }}</div>

      <div v-if="!selectedStocktake.items?.length" class="empty-state">
        该仓库快照中没有库存明细，无法记录商品盘点。请核实仓库库存数据后再创建。
      </div>
      <div v-else>
        <div class="detail-toolbar">
          <span>当前显示 {{ visibleStocktakeItems.length }} / {{ selectedStocktake.items.length }} 条明细</span>
          <label class="detail-search">
            <span>查找商品</span>
            <input v-model.trim="detailKeyword" type="search" placeholder="商品名、商品编号、批次或库位" aria-label="搜索盘点商品" />
          </label>
        </div>
        <div v-if="!visibleStocktakeItems.length" class="empty-state">没有匹配的盘点商品，请调整搜索条件。</div>
        <div v-else class="table-scroll" :aria-busy="detailLoading || savingCounts || auditing">
        <table class="stocktake-table">
          <thead>
            <tr>
              <th>类型 / 商品</th>
              <th>批次 / 库位</th>
              <th class="number-cell">创建时账面</th>
              <th class="number-cell">录盘时账面</th>
              <th class="number-cell">实盘数量</th>
              <th class="number-cell">差异</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in visibleStocktakeItems" :key="item.id">
              <td>
                <strong>{{ item.productName }}</strong>
                <small>
                  {{ typeLabel(item.productType) }} · {{ item.productCode || `#${item.productId}` }}
                  <template v-if="item.variantName"> · {{ item.variantName }}</template>
                  <template v-else-if="item.variantId"> · 属性 #{{ item.variantId }}</template>
                  <template v-if="item.unit"> · 单位 {{ item.unit }}</template>
                </small>
              </td>
              <td>{{ item.batchNo || '—' }} / {{ item.binCode || '—' }}</td>
              <td class="number-cell">{{ quantity(item.snapshotQuantity) }}</td>
              <td class="number-cell">
                <template v-if="item.expectedAtCount !== null && item.expectedAtCount !== undefined">{{ quantity(item.expectedAtCount) }}</template>
                <span v-else class="muted">保存实盘后计算</span>
              </td>
              <td class="number-cell">
                <input
                  v-if="selectedStocktake.status === 'draft'"
                  class="count-input"
                  type="number"
                  min="0"
                  step="0.0000001"
                  :value="counts[item.id] ?? ''"
                  :disabled="busy"
                  :aria-label="`${item.productName} 实盘数量`"
                  @input="setCount(item.id, $event.target.value)"
                  @blur="restoreSavedCount(item)"
                />
                <span v-else>{{ quantity(item.countedQuantity) }}</span>
              </td>
              <td class="number-cell" :class="differenceClass(item)">
                <template v-if="previewDifference(item) !== null">
                  {{ signedQuantity(previewDifference(item)) }}
                  <small v-if="isItemDirty(item) || item.countedQuantity === null">暂估</small>
                </template>
                <span v-else class="muted">待录入</span>
              </td>
            </tr>
          </tbody>
          <tfoot>
            <tr>
              <td colspan="5">全单差异合计 <small>仅供核对，审核前不会改库存</small></td>
              <td class="number-cell" :class="totalDifference >= 0 ? 'positive' : 'negative'">{{ signedQuantity(totalDifference) }}</td>
            </tr>
          </tfoot>
        </table>
        </div>
      </div>

      <footer v-if="selectedStocktake.status === 'draft'" class="detail-footer">
        <span>审核前库存保持不变；审核会对有差异的库存桶各写一条 stocktake 来源流水。</span>
        <span v-if="selectedStocktake.items?.length">已录入 {{ countedSavedCount }} / {{ selectedStocktake.items.length }} 条</span>
      </footer>
      <footer v-else class="detail-footer audited-footer">
        <span>审核人：{{ selectedStocktake.auditedBy || '—' }} · 审核时间：{{ selectedStocktake.auditedAt || '—' }}</span>
      </footer>
    </section>

    <section class="table-panel history-panel" aria-labelledby="stocktake-history-title">
      <div class="section-heading">
        <div><h2 id="stocktake-history-title">盘点记录</h2><p>打开草稿继续录数，或查看已审核的差异与调整结果。</p></div>
        <span class="quiet-tag">{{ stocktakes.length }} 张</span>
      </div>
      <div v-if="historyError" class="message error" role="alert">{{ historyError }}</div>
      <div v-if="loadingHistory" class="empty-state">正在加载盘点记录…</div>
      <div v-else-if="!stocktakes.length" class="empty-state">暂无盘点记录。</div>
      <div v-else class="table-scroll">
        <table class="history-table">
          <thead><tr><th>单号</th><th>日期</th><th>门店</th><th>仓库</th><th>状态</th><th>创建人</th><th></th></tr></thead>
          <tbody>
            <tr v-for="stocktake in stocktakes" :key="stocktake.id" :class="{ selected: selectedStocktake?.id === stocktake.id }">
              <td><strong>{{ stocktake.documentNo }}</strong></td>
              <td>{{ stocktake.documentDate }}</td>
              <td>{{ storeName(stocktake.storeId) }}</td>
              <td>{{ warehouseName(stocktake.warehouseId) }}</td>
              <td><span class="status-tag" :class="stocktake.status">{{ statusLabel(stocktake.status) }}</span></td>
              <td>{{ stocktake.createdBy || '—' }}</td>
              <td><button class="text-button" type="button" @click="openStocktake(stocktake.id)">{{ selectedStocktake?.id === stocktake.id ? '刷新明细' : '查看 / 继续' }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </main>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { useRoute, useRouter } from 'vue-router'

const userStore = useUserStore()
const route = useRoute()
const router = useRouter()
const stores = ref([])
const warehouses = ref([])
const stocktakes = ref([])
const selectedStocktake = ref(null)
const counts = reactive({})
const loadingReference = ref(false)
const loadingHistory = ref(false)
const detailLoading = ref(false)
const creating = ref(false)
const savingCounts = ref(false)
const auditing = ref(false)
const pageError = ref('')
const historyError = ref('')
const detailError = ref('')
const successMessage = ref('')
const detailSection = ref(null)
const detailKeyword = ref('')
let detailRequestToken = 0

const form = reactive({
  storeId: null,
  warehouseId: null,
  documentDate: localDate(),
  remark: ''
})

const busy = computed(() => loadingReference.value || creating.value || savingCounts.value || auditing.value)
const storeOptions = computed(() => stores.value.filter(store => store.status !== 'inactive' && canAccessStore(store.id)))
const warehouseOptions = computed(() => warehouses.value.filter(warehouse => warehouse.status !== 'inactive' && canAccessWarehouse(warehouse.id) && Number(warehouse.storeId) === Number(form.storeId)))
const existingDraft = computed(() => stocktakes.value.find(item => item.status === 'draft' && Number(item.storeId) === Number(form.storeId) && Number(item.warehouseId) === Number(form.warehouseId)))
const canCreate = computed(() => Number(form.storeId) > 0 && Number(form.warehouseId) > 0 && Boolean(form.documentDate) && !existingDraft.value)
const canStartStocktake = computed(() => Boolean(existingDraft.value) || canCreate.value)
const visibleStocktakeItems = computed(() => {
  const items = selectedStocktake.value?.items || []
  const term = detailKeyword.value.toLocaleLowerCase()
  if (!term) return items
  return items.filter(item => [item.productName, item.productCode, item.productId, item.variantName, item.variantId, item.batchNo, item.binCode]
    .some(value => String(value ?? '').toLocaleLowerCase().includes(term)))
})

const countedSavedCount = computed(() => (selectedStocktake.value?.items || []).filter(item => item.countedQuantity !== null && item.countedQuantity !== undefined).length)
const hasAllCounts = computed(() => {
  const items = selectedStocktake.value?.items || []
  return items.length > 0 && items.every(item => {
    const value = counts[item.id]
    return value !== '' && value !== null && value !== undefined && Number.isFinite(Number(value)) && Number(value) >= 0
  })
})
const hasUnsavedCounts = computed(() => (selectedStocktake.value?.items || []).some(item => isItemDirty(item)))
const canAudit = computed(() => userStore.hasPerm('admin.inventory.stock_inbound.audit')
  && selectedStocktake.value?.status === 'draft' && hasAllCounts.value && !hasUnsavedCounts.value)
const totalDifference = computed(() => (selectedStocktake.value?.items || []).reduce((sum, item) => sum + (previewDifference(item) || 0), 0))

function localDate() {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}
function canAccessStore(id) {
  return userStore.allStores || userStore.isSuperAdmin || userStore.storeIds.map(Number).includes(Number(id))
}
function canAccessWarehouse(id) {
  return userStore.allWarehouses || userStore.isSuperAdmin || userStore.warehouseIds.map(Number).includes(Number(id))
}
function errorMessage(error, fallback) {
  return error?.response?.data?.message || error?.message || fallback
}
function storeName(id) {
  return stores.value.find(item => Number(item.id) === Number(id))?.name || `门店 #${id}`
}
function warehouseName(id) {
  return warehouses.value.find(item => Number(item.id) === Number(id))?.name || `仓库 #${id}`
}
function typeLabel(type) {
  return type === 'raw-material' ? '原材料' : '成品'
}
function statusLabel(status) {
  return status === 'audited' ? '已审核' : '待盘点'
}
function quantity(value) {
  return Number(value || 0).toLocaleString('zh-CN', { maximumFractionDigits: 7 })
}
function signedQuantity(value) {
  const number = Number(value || 0)
  return `${number > 0 ? '+' : ''}${quantity(number)}`
}
function setCount(itemId, value) {
  counts[itemId] = value
}
function restoreSavedCount(item) {
  if (String(counts[item.id] ?? '') === '' && item.countedQuantity !== null && item.countedQuantity !== undefined) {
    counts[item.id] = String(item.countedQuantity)
  }
}
function isItemDirty(item) {
  const value = counts[item.id]
  if (value === '' || value === null || value === undefined) return false
  const saved = item.countedQuantity
  return saved === null || saved === undefined || Math.abs(Number(value) - Number(saved)) > 0.00000005
}
function previewDifference(item) {
  const raw = counts[item.id]
  if (raw === '' || raw === null || raw === undefined || !Number.isFinite(Number(raw))) return null
  const baseline = Number(item.expectedAtCount ?? item.snapshotQuantity ?? 0)
  return Number(raw) - baseline
}
function differenceClass(item) {
  const difference = previewDifference(item)
  if (difference === null || Math.abs(difference) < 0.00000005) return 'neutral'
  return difference > 0 ? 'positive' : 'negative'
}

function hydrateCounts(stocktake) {
  Object.keys(counts).forEach(key => { delete counts[key] })
  for (const item of stocktake?.items || []) {
    counts[item.id] = item.countedQuantity === null || item.countedQuantity === undefined ? '' : String(item.countedQuantity)
  }
}

async function loadReferenceData() {
  loadingReference.value = true
  pageError.value = ''
  try {
    const [storeRows, warehouseRows] = await Promise.all([request.get('/stores'), request.get('/warehouses')])
    stores.value = Array.isArray(storeRows) ? storeRows : []
    warehouses.value = Array.isArray(warehouseRows) ? warehouseRows : []
    if (!storeOptions.value.some(item => Number(item.id) === Number(form.storeId))) {
      form.storeId = Number(storeOptions.value[0]?.id) || null
    }
    if (!warehouseOptions.value.some(item => Number(item.id) === Number(form.warehouseId))) {
      form.warehouseId = Number(warehouseOptions.value[0]?.id) || null
    }
  } catch (error) {
    pageError.value = errorMessage(error, '门店和仓库列表加载失败。')
  } finally {
    loadingReference.value = false
  }
}

async function loadHistory() {
  loadingHistory.value = true
  historyError.value = ''
  try {
    const result = await request.get('/inventory-stocktakes')
    stocktakes.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    historyError.value = errorMessage(error, '盘点记录加载失败。')
  } finally {
    loadingHistory.value = false
  }
}

async function openStocktake(id) {
  const token = ++detailRequestToken
  detailLoading.value = true
  detailError.value = ''
  try {
    const result = await request.get(`/inventory-stocktakes/${id}`)
    if (token !== detailRequestToken) return
    selectedStocktake.value = result?.stocktake || null
    detailKeyword.value = ''
    hydrateCounts(selectedStocktake.value)
  } catch (error) {
    if (token !== detailRequestToken) return
    detailError.value = errorMessage(error, '盘点明细加载失败。')
  } finally {
    if (token === detailRequestToken) detailLoading.value = false
  }
}

async function createStocktake() {
  if (!canCreate.value || creating.value) return
  creating.value = true
  pageError.value = ''
  successMessage.value = ''
  try {
    const result = await request.post('/inventory-stocktakes', { ...form })
    selectedStocktake.value = result?.stocktake || null
    detailKeyword.value = ''
    hydrateCounts(selectedStocktake.value)
    successMessage.value = `盘点草稿 ${result?.stocktake?.documentNo || ''} 已创建。当前库存未发生变化。`
    await loadHistory()
    await nextTick()
    detailSection.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  } catch (error) {
    pageError.value = errorMessage(error, '创建盘点草稿失败，请刷新后重试。')
    if (error?.response?.status === 409) await loadHistory()
  } finally {
    creating.value = false
  }
}

async function startOrContinueStocktake() {
  if (existingDraft.value) {
    await openStocktake(existingDraft.value.id)
    await nextTick()
    detailSection.value?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    return
  }
  await createStocktake()
}

async function saveCounts() {
  if (!selectedStocktake.value || !hasUnsavedCounts.value || savingCounts.value) return
  const updates = selectedStocktake.value.items
    .filter(item => isItemDirty(item))
    .map(item => ({ itemId: item.id, countedQuantity: Number(counts[item.id]) }))
  if (!updates.length) return
  savingCounts.value = true
  detailError.value = ''
  successMessage.value = ''
  try {
    const result = await request.put(`/inventory-stocktakes/${selectedStocktake.value.id}/items`, {
      version: selectedStocktake.value.version,
      items: updates
    })
    selectedStocktake.value = result?.stocktake || selectedStocktake.value
    hydrateCounts(selectedStocktake.value)
    successMessage.value = '实盘数量已保存，库存尚未调整。请核对差异后再审核。'
    await loadHistory()
  } catch (error) {
    detailError.value = errorMessage(error, '保存实盘数量失败，请刷新后核对。')
  } finally {
    savingCounts.value = false
  }
}

async function auditStocktake() {
  if (!canAudit.value || auditing.value) return
  const differenceSummary = selectedStocktake.value.items
    .map(item => previewDifference(item) || 0)
    .filter(value => Math.abs(value) >= 0.00000005)
  const changedLineCount = differenceSummary.length
  const total = differenceSummary.reduce((sum, value) => sum + value, 0)
  const message = changedLineCount
    ? `确认审核 ${selectedStocktake.value.documentNo}？将对 ${changedLineCount} 条库存明细过账差异，差异净额 ${signedQuantity(total)}。审核后库存会变化。`
    : `确认审核 ${selectedStocktake.value.documentNo}？当前无库存差异，审核只会完成盘点记录。`
  if (!window.confirm(message)) return
  auditing.value = true
  detailError.value = ''
  successMessage.value = ''
  try {
    const result = await request.post(`/inventory-stocktakes/${selectedStocktake.value.id}/audit`, {
      version: selectedStocktake.value.version
    })
    selectedStocktake.value = result?.stocktake || selectedStocktake.value
    hydrateCounts(selectedStocktake.value)
    successMessage.value = '盘点审核完成，库存调整流水已写入。'
    await loadHistory()
  } catch (error) {
    detailError.value = errorMessage(error, '审核失败，请刷新并核对库存后重试。')
  } finally {
    auditing.value = false
  }
}

async function refreshAll() {
  await Promise.all([loadHistory(), selectedStocktake.value ? openStocktake(selectedStocktake.value.id) : Promise.resolve()])
}

watch(() => form.storeId, () => {
  if (!warehouseOptions.value.some(item => Number(item.id) === Number(form.warehouseId))) {
    form.warehouseId = Number(warehouseOptions.value[0]?.id) || null
  }
})

onMounted(async () => {
  await loadReferenceData()
  const queryStoreId = Number(route.query.storeId)
  const queryWarehouseId = Number(route.query.warehouseId)
  const hasRequestedStore = queryStoreId > 0 && storeOptions.value.some(item => Number(item.id) === queryStoreId)
  if (hasRequestedStore) {
    form.storeId = queryStoreId
  }
  if (queryWarehouseId > 0) {
    const warehouse = warehouses.value.find(item => Number(item.id) === queryWarehouseId
      && canAccessWarehouse(item.id)
      && (!hasRequestedStore || Number(item.storeId) === queryStoreId)
      && storeOptions.value.some(store => Number(store.id) === Number(item.storeId)))
    if (warehouse) {
      form.storeId = Number(warehouse.storeId)
      form.warehouseId = Number(warehouse.id)
    }
  }
  await loadHistory()
})
</script>

<style scoped>
.stocktake-page {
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
.workflow-header, .section-heading, .detail-heading, .detail-actions, .create-footer, .detail-footer, .header-actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.workflow-header { align-items: flex-start; padding: 3px 2px; }
.workflow-header h1 { margin: 2px 0 5px; font-size: 24px; line-height: 1.25; }
.eyebrow { margin: 0; color: var(--inv-brand); font-size: 12px; font-weight: 700; }
.intro, .section-heading p, .detail-heading p { margin: 4px 0 0; color: var(--inv-muted); font-size: 13px; line-height: 1.55; }
.header-actions { justify-content: flex-end; flex-wrap: wrap; }
.btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 34px; padding: 0 10px; border: 1px solid transparent; border-radius: 7px; font: inherit; font-size: 12px; font-weight: 600; white-space: nowrap; cursor: pointer; }
.btn:disabled { cursor: not-allowed; opacity: .55; }
.btn-secondary { border-color: var(--inv-border-strong); background: var(--inv-surface); color: var(--inv-muted); }
.btn-secondary:hover:not(:disabled) { background: var(--inv-hover); color: var(--inv-text); }
.btn-primary { border-color: var(--inv-brand); background: var(--inv-brand); color: #fff; }
.btn-primary:hover:not(:disabled) { background: #086248; }
.workflow-steps { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; margin: 0; padding: 0; list-style: none; }
.workflow-steps li { display: flex; align-items: center; gap: 9px; min-width: 0; padding: 10px 11px; border: 1px solid var(--inv-border); border-radius: 9px; background: var(--inv-surface); }
.workflow-steps li > span { display: grid; flex: 0 0 27px; place-items: center; height: 27px; border-radius: 50%; background: #edf1f5; color: var(--inv-muted); font-size: 12px; font-weight: 700; }
.workflow-steps li div { display: grid; gap: 2px; min-width: 0; }
.workflow-steps strong { color: #26364c; font-size: 12px; }
.workflow-steps small { overflow: hidden; color: var(--inv-muted); font-size: 10px; text-overflow: ellipsis; white-space: nowrap; }
.workflow-steps li.is-current { border-color: var(--inv-brand-border); background: var(--inv-brand-bg); }
.workflow-steps li.is-current > span, .workflow-steps li.is-complete > span { background: var(--inv-brand); color: #fff; }
.notice { display: flex; align-items: flex-start; gap: 9px; padding: 10px 12px; border: 1px solid #ecd19a; border-radius: 8px; background: #fff9e9; color: #6c572f; font-size: 12px; line-height: 1.55; }
.notice strong { color: #8c5c08; white-space: nowrap; }
.table-panel { min-width: 0; overflow: hidden; padding: 15px; border: 1px solid var(--inv-border); border-radius: 12px; background: var(--inv-surface); box-shadow: 0 2px 5px rgba(16, 34, 56, .04); scroll-margin-top: 14px; }
.section-heading { align-items: flex-start; margin-bottom: 13px; }
.section-heading h2, .detail-heading h2 { margin: 0; font-size: 16px; }
.quiet-tag { display: inline-flex; align-items: center; padding: 5px 9px; border-radius: 999px; background: var(--inv-brand-bg); color: var(--inv-brand); font-size: 11px; font-weight: 650; white-space: nowrap; }
.create-fields { display: grid; grid-template-columns: repeat(4, minmax(145px, 1fr)); gap: 10px; }
.create-fields label { display: grid; gap: 5px; color: var(--inv-muted); font-size: 12px; font-weight: 600; }
.create-fields select, .create-fields input { width: 100%; min-height: 35px; padding: 6px 9px; border: 1px solid var(--inv-border-strong); border-radius: 7px; color: var(--inv-text); background: #fff; font: inherit; font-size: 12px; }
.create-fields select:focus, .create-fields input:focus, .count-input:focus { outline: 2px solid var(--inv-brand-bg); border-color: var(--inv-brand); }
.remark-field { grid-column: span 2; }
.create-footer { align-items: center; margin-top: 12px; color: var(--inv-muted); font-size: 11px; }
.start-count-button { min-height: 36px; }
.draft-warning { margin-top: 10px; padding: 9px 11px; border: 1px solid #ecd19a; border-radius: 7px; background: #fff9e9; color: #78571a; font-size: 12px; line-height: 1.55; }
.text-button { padding: 2px 5px; border: 0; background: transparent; color: var(--inv-brand); font: inherit; font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap; }
.message { margin-top: 10px; padding: 9px 11px; border-radius: 7px; font-size: 12px; }
.message.error { color: #a72e24; background: #fff0ef; }
.message.success { color: #137347; background: #ecfdf3; }
.detail-heading { align-items: flex-start; margin-bottom: 12px; }
.detail-heading p.snapshot-meta { color: #8a96a8; font-size: 11px; }
.title-line { display: flex; align-items: center; gap: 8px; }
.status-tag { display: inline-flex; padding: 4px 8px; border-radius: 999px; background: #fff4dc; color: #955000; font-size: 11px; font-weight: 650; }
.status-tag.audited { background: #e7f7ee; color: #166846; }
.detail-actions { align-items: center; padding: 10px 11px; border: 1px solid var(--inv-border); border-radius: 8px; background: var(--inv-soft); }
.detail-actions > div:first-child { display: grid; gap: 4px; }
.detail-actions strong { font-size: 12px; }
.detail-actions span { color: var(--inv-muted); font-size: 11px; }
.detail-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin: 11px 0 0; color: var(--inv-muted); font-size: 11px; }
.detail-search { display: flex; align-items: center; gap: 7px; color: var(--inv-muted); font-size: 11px; white-space: nowrap; }
.detail-search input { width: min(310px, 42vw); height: 33px; padding: 0 9px; border: 1px solid var(--inv-border-strong); border-radius: 7px; background: var(--inv-surface); color: var(--inv-text); font: inherit; font-size: 12px; }
.detail-search input:focus { outline: 2px solid var(--inv-brand-bg); border-color: var(--inv-brand); }
.permission-note { margin: 9px 0; color: #a25b12; font-size: 11px; }
.button-row { display: flex; gap: 7px; }
.table-scroll { margin-top: 11px; overflow-x: auto; border: 1px solid var(--inv-border); border-radius: 8px; }
table { width: 100%; border-collapse: collapse; font-size: 12px; }
th, td { padding: 9px 10px; border-bottom: 1px solid #edf0f5; text-align: left; white-space: nowrap; }
th { color: #5b6c80; background: var(--inv-soft); font-size: 11px; font-weight: 650; }
tbody tr:hover { background: #f8fafc; }
td strong { color: #26364c; }
td small { display: block; margin-top: 3px; color: #8791a3; font-size: 10px; }
.number-cell { text-align: right; font-variant-numeric: tabular-nums; }
.count-input { width: 118px; min-height: 34px; padding: 5px 8px; border: 1px solid var(--inv-border-strong); border-radius: 7px; text-align: right; font: inherit; font-size: 12px; }
.positive { color: #15803d; font-weight: 700; }
.negative { color: #c24135; font-weight: 700; }
.neutral { color: #64748b; }
.muted { color: #9aa4b3; font-size: 11px; }
tfoot td { padding: 11px; background: var(--inv-soft); border: 0; font-weight: 700; }
tfoot td small { display: inline; margin-left: 8px; font-weight: 400; }
.detail-footer { align-items: flex-start; margin-top: 10px; color: var(--inv-muted); font-size: 11px; }
.audited-footer { justify-content: flex-start; }
.history-panel .section-heading { align-items: center; }
.history-table tr.selected { background: var(--inv-brand-bg); }
.history-table .text-button { font-size: 11px; }
.empty-state { padding: 28px 14px; color: #8791a3; text-align: center; font-size: 12px; }
@media (max-width: 900px) {
  .create-fields { grid-template-columns: repeat(2, minmax(135px, 1fr)); }
  .workflow-steps { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
  .workflow-header, .create-footer, .detail-heading, .detail-actions, .detail-footer { align-items: flex-start; flex-direction: column; }
  .header-actions { justify-content: flex-start; }
  .notice { display: grid; gap: 3px; }
  .create-fields, .workflow-steps { grid-template-columns: 1fr; }
  .remark-field { grid-column: auto; }
  .button-row { width: 100%; flex-wrap: wrap; }
  .button-row .btn { flex: 1; }
  .create-footer .btn { width: 100%; }
  .detail-toolbar { align-items: flex-start; flex-direction: column; }
  .detail-search { width: 100%; }
  .detail-search input { flex: 1; width: auto; min-width: 0; }
  .count-input { width: 100px; }
}
</style>
