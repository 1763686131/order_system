<template>
  <main class="stocktake-page">
    <section class="record-panel" aria-labelledby="stocktake-page-title">
      <header class="record-header">
        <div class="record-title">
          <span class="title-icon"><ClipboardList :size="19" aria-hidden="true" /></span>
          <div>
            <h1 id="stocktake-page-title">库存盘点</h1>
            <p>盘点单据 <span class="record-count">{{ filteredRecords.length }} 张</span></p>
          </div>
        </div>
        <div class="record-actions">
          <button class="list-button" type="button" :disabled="loading || loadingScope || changingRecords" @click="refresh">
            <RefreshCw :size="15" aria-hidden="true" />刷新
          </button>
          <button v-if="selectedRecords.length" class="list-button danger" type="button"
            :disabled="changingRecords || loading || loadingScope" @click="deleteSelected">
            <Trash2 :size="15" aria-hidden="true" />删除（{{ selectedRecords.length }}）
          </button>
          <button v-if="canCreate" class="list-button primary" type="button" :disabled="loadingScope" @click="openNewEntry">
            <Plus :size="16" aria-hidden="true" />新建盘点单
          </button>
        </div>
      </header>

      <div class="filters">
        <label class="search">
          <Search :size="16" aria-hidden="true" />
          <input v-model.trim="filter.keyword" type="search" placeholder="搜索单号、仓库或制单人" aria-label="搜索盘点单" />
        </label>
        <label class="filter-field">
          <span>门店</span>
          <select v-model="filter.storeId">
            <option :value="null">全部门店</option>
            <option v-for="store in stores" :key="store.id" :value="Number(store.id)">{{ store.name }}</option>
          </select>
        </label>
        <label class="filter-field">
          <span>状态</span>
          <select v-model="filter.status">
            <option value="">全部状态</option>
            <option value="draft">未审核</option>
            <option value="audited">已审核</option>
          </select>
        </label>
      </div>

      <p v-if="notice" class="page-message success" role="status">{{ notice }}</p>
      <p v-if="scopeError" class="page-message error" role="alert">{{ scopeError }}</p>
      <div v-if="listError" class="page-message error">
        <span role="alert">{{ listError }}</span>
        <button v-if="recountConflict" class="record-link recount-link" type="button"
          @click="openRecord(recountConflict.documentId, recountConflict.itemId)">打开单据重新盘点</button>
      </div>

      <div class="list-scroll" :aria-busy="loading">
        <table v-table-layout="{ storageKey: 'inventory-stocktakes-list', resizeMode: 'fit', minWidth: 52 }" class="record-table" aria-label="盘点单据">
          <colgroup>
            <col data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" style="width: 48px" />
            <col data-column-key="document-no" style="width: 156px" />
            <col data-column-key="date" style="width: 118px" />
            <col data-column-key="store" style="width: 110px" />
            <col data-column-key="warehouse" style="width: 130px" />
            <col data-column-key="creator" style="width: 105px" />
            <col data-column-key="reviewer" style="width: 105px" />
            <col data-column-key="count-overview" style="width: 122px" />
            <col data-column-key="variance-overview" style="width: 160px" />
            <col data-column-key="status" style="width: 94px" />
            <col data-column-key="remark" style="width: 150px" />
            <col data-column-key="actions" data-column-fixed="end" data-column-hideable="false" data-resizable="false" style="width: 166px" />
          </colgroup>
          <thead>
            <tr>
              <th data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" class="selection-cell" scope="col">
                <input type="checkbox" aria-label="选择全部可删除盘点单" :checked="isAllSelected"
                  :indeterminate="isPartiallySelected" :disabled="changingRecords || !selectableRecords.length" @change="toggleSelectAll" />
              </th>
              <th data-column-key="document-no" scope="col" :aria-sort="sortKey === 'document-no' ? (sortOrder === 'asc' ? 'ascending' : 'descending') : 'none'">
                <button class="sort-button" type="button" :aria-label="sortLabel('document-no')" @click="toggleSort('document-no')">
                  单据编号 <span class="sort-indicator" :class="{ active: sortKey === 'document-no' }">{{ sortKey === 'document-no' ? (sortOrder === 'asc' ? '↑' : '↓') : '↕' }}</span>
                </button>
              </th>
              <th data-column-key="date" scope="col" :aria-sort="sortKey === 'date' ? (sortOrder === 'asc' ? 'ascending' : 'descending') : 'none'">
                <button class="sort-button" type="button" :aria-label="sortLabel('date')" @click="toggleSort('date')">
                  单据日期 <span class="sort-indicator" :class="{ active: sortKey === 'date' }">{{ sortKey === 'date' ? (sortOrder === 'asc' ? '↑' : '↓') : '↕' }}</span>
                </button>
              </th>
              <th data-column-key="store" scope="col">门店</th>
              <th data-column-key="warehouse" scope="col">仓库</th>
              <th data-column-key="creator" scope="col">制单人</th>
              <th data-column-key="reviewer" scope="col">审核人</th>
              <th data-column-key="count-overview" scope="col">盘点项数</th>
              <th data-column-key="variance-overview" scope="col">盈亏概览</th>
              <th data-column-key="status" scope="col">状态</th>
              <th data-column-key="remark" scope="col">备注</th>
              <th data-column-key="actions" data-column-fixed="end" data-column-hideable="false" data-resizable="false" scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading && !records.length"><td class="list-empty" colspan="12">正在加载盘点单据…</td></tr>
            <tr v-else-if="!filteredRecords.length">
              <td class="list-empty" colspan="12">{{ listError ? '盘点单据暂不可用' : records.length ? '没有符合筛选条件的盘点单' : '暂无盘点单据，点击「新建盘点单」开始录入。' }}</td>
            </tr>
            <tr v-for="record in filteredRecords" :key="record.id">
              <td data-column-key="selection" class="selection-cell" @click.stop>
                <input type="checkbox" :checked="isSelected(record.id)" :disabled="changingRecords || !canDelete(record)"
                  :aria-label="'选择盘点单 ' + record.documentNo"
                  :title="record.status === 'audited' ? (canDelete(record) ? '删除时保留库存及流水' : '需要审核权限') : '选择此盘点单'"
                  @change="toggleSelection(record.id)" />
              </td>
              <td data-column-key="document-no"><button class="record-link document-no" type="button" @click="openRecord(record.id)">{{ record.documentNo }}</button></td>
              <td data-column-key="date">{{ record.documentDate }}</td>
              <td data-column-key="store">{{ storeName(record.storeId) }}</td>
              <td data-column-key="warehouse">{{ warehouseName(record.warehouseId) }}</td>
              <td data-column-key="creator">{{ record.createdBy || '—' }}</td>
              <td data-column-key="reviewer">{{ record.status === 'audited' ? (record.auditedBy || '—') : '—' }}</td>
              <td data-column-key="count-overview" class="count-overview">
                {{ record.itemCount || 0 }} 项<span v-if="record.countedItemCount < record.itemCount">（已录 {{ record.countedItemCount || 0 }}）</span>
              </td>
              <td data-column-key="variance-overview" :title="varianceOverview(record)">
                <div class="variance-overview">
                  <span v-for="part in varianceParts(record)" :key="part.key" class="variance-chip" :class="part.kind">{{ part.label }}</span>
                  <span v-if="!varianceParts(record).length">—</span>
                </div>
              </td>
              <td data-column-key="status"><span class="record-status" :class="{ posted: record.status === 'audited' }">{{ statusLabel(record) }}</span></td>
              <td data-column-key="remark"><span class="remark-preview" :title="record.remark">{{ record.remark || '—' }}</span></td>
              <td data-column-key="actions">
                <div class="action-buttons">
                  <button v-if="canAudit(record)" class="record-link audit-link" type="button" :disabled="changingRecords || loading" @click="reviewRecord(record)">
                    {{ auditBusy === record.id ? '审核中…' : '审核' }}
                  </button>
                  <button v-else-if="canReverse && record.status === 'audited'" class="record-link audit-link" type="button" :disabled="changingRecords || loading" @click="reviewRecord(record, true)">
                    {{ auditBusy === record.id ? '反审核中…' : '反审核' }}
                  </button>
                  <button class="record-link" type="button" @click="openRecord(record.id)">{{ record.status === 'audited' ? '查看' : '打开单据' }}</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

  </main>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ClipboardList, Plus, RefreshCw, Search, Trash2 } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const stores = ref([])
const warehouses = ref([])
const records = ref([])
const filter = reactive({ keyword: '', storeId: null, status: '' })
const loading = ref(false)
const loadingScope = ref(false)
const listError = ref('')
const recountConflict = ref(null)
const scopeError = ref('')
const notice = ref('')
const selectedIds = ref([])
const deleting = ref(false)
const auditBusy = ref(null)
const changingRecords = computed(() => deleting.value || auditBusy.value !== null)
const canReview = computed(() => userStore.hasPerm('admin.inventory.stocktake.audit'))
const canReverse = computed(() => userStore.hasPerm('admin.inventory.stocktake.reverse_audit'))
const canCreate = computed(() => userStore.hasPerm('admin.inventory.stocktake.create'))
const canDeletePermission = computed(() => userStore.hasPerm('admin.inventory.stocktake.delete'))
const sortKey = ref('date')
const sortOrder = ref('desc')

const activeStores = computed(() => stores.value.filter(store => store.status !== 'inactive' &&
  (userStore.isSuperAdmin || userStore.allStores || userStore.storeIds.some(id => Number(id) === Number(store.id)))))
const activeWarehouses = computed(() => warehouses.value.filter(warehouse => warehouse.status !== 'inactive' &&
  (userStore.isSuperAdmin || userStore.allWarehouses || userStore.warehouseIds.some(id => Number(id) === Number(warehouse.id)))))
const filteredRecords = computed(() => {
  const keyword = filter.keyword.toLocaleLowerCase()
  const filtered = records.value.filter(record =>
    (filter.storeId === null || filter.storeId === Number(record.storeId)) &&
    (!filter.status || filter.status === record.status) &&
    (!keyword || [record.documentNo, storeName(record.storeId), warehouseName(record.warehouseId), record.createdBy, record.remark]
      .some(value => String(value ?? '').toLocaleLowerCase().includes(keyword))))
  return filtered.sort((left, right) => {
    const a = sortKey.value === 'date' ? String(left.documentDate || '') : String(left.documentNo || '')
    const b = sortKey.value === 'date' ? String(right.documentDate || '') : String(right.documentNo || '')
    const comparison = a.localeCompare(b, 'zh-CN', { numeric: true })
    return sortOrder.value === 'asc' ? comparison : -comparison
  })
})
const selectableRecords = computed(() => filteredRecords.value.filter(canDelete))
const selectedRecords = computed(() => selectableRecords.value.filter(record => isSelected(record.id)))
const isAllSelected = computed(() => selectableRecords.value.length > 0 &&
  selectableRecords.value.every(record => selectedIds.value.includes(record.id)))
const isPartiallySelected = computed(() => {
  const selected = selectedRecords.value.length
  return selected > 0 && selected < selectableRecords.value.length
})

function storeName(id) {
  return stores.value.find(store => Number(store.id) === Number(id))?.name || (id ? `门店 #${id}` : '—')
}
function warehouseName(id) {
  return warehouses.value.find(warehouse => Number(warehouse.id) === Number(id))?.name || (id ? `仓库 #${id}` : '—')
}
function statusLabel(record) {
  if (record.status === 'audited') return '已审核'
  return record.itemCount > 0 && record.countedItemCount === record.itemCount ? '待审核' : '未录完'
}
function varianceOverview(record) {
  return varianceParts(record).map(part => part.label).join(' / ') || '—'
}
function varianceParts(record) {
  const parts = []
  for (const summary of record.varianceByUnit || []) {
    const unit = summary.unit || ''
    if (Number(summary.gain) > 0.0000001) {
      parts.push({ key: `gain-${unit}`, kind: 'gain', label: `盈 +${formatQuantity(summary.gain)}${unit}` })
    }
    if (Number(summary.loss) > 0.0000001) {
      parts.push({ key: `loss-${unit}`, kind: 'loss', label: `亏 -${formatQuantity(summary.loss)}${unit}` })
    }
  }
  if (!parts.length && record.countedItemCount) {
    parts.push({ key: 'neutral', kind: 'neutral', label: '账实相符' })
  }
  return parts
}
function formatQuantity(value) {
  return Number(value || 0).toLocaleString('zh-CN', { maximumFractionDigits: 7 })
}
function canAudit(record) {
  return canReview.value && record.status === 'draft' &&
    record.itemCount > 0 && record.countedItemCount === record.itemCount
}
function canDelete(record) {
  return canDeletePermission.value && (record.status !== 'audited' || canReverse.value)
}
function isSelected(id) {
  return selectedIds.value.includes(id)
}
function toggleSelection(id) {
  selectedIds.value = isSelected(id)
    ? selectedIds.value.filter(item => item !== id)
    : [...selectedIds.value, id]
}
function toggleSelectAll() {
  const ids = selectableRecords.value.map(record => record.id)
  selectedIds.value = isAllSelected.value
    ? selectedIds.value.filter(id => !ids.includes(id))
    : [...new Set([...selectedIds.value, ...ids])]
}
function toggleSort(key) {
  if (sortKey.value === key) sortOrder.value = sortOrder.value === 'asc' ? 'desc' : 'asc'
  else {
    sortKey.value = key
    sortOrder.value = key === 'date' ? 'desc' : 'asc'
  }
}
function sortLabel(key) {
  const label = key === 'date' ? '单据日期' : '单据编号'
  return label + '，当前' + (sortKey.value === key ? (sortOrder.value === 'asc' ? '升序' : '降序') : '未排序') + '，点击切换'
}
async function reviewRecord(record, reverse = false) {
  if (changingRecords.value || loading.value) return
  if (reverse ? !canReverse.value || record.status !== 'audited' : !canAudit(record)) return
  if (reverse && !window.confirm(`反审核盘点单「${record.documentNo}」？本单的库存调整将被冲回，原流水会保留。`)) return
  auditBusy.value = record.id
  listError.value = ''
  recountConflict.value = null
  notice.value = ''
  try {
    const action = reverse ? 'un-audit' : 'audit'
    const result = await request.post(`/inventory-stocktakes/${record.id}/${action}`, {
      version: record.version, attributeStockMerged: record.attributeStockMerged
    })
    const updated = result?.stocktake
    if (updated) {
      const index = records.value.findIndex(item => item.id === record.id)
      if (index >= 0) records.value.splice(index, 1, updated)
    }
    selectedIds.value = selectedIds.value.filter(id => id !== record.id)
    notice.value = `盘点单 ${record.documentNo} ${reverse ? '已反审核，库存调整已冲回' : '已审核，盘点差异已过账'}。`
  } catch (error) {
    const issue = error?.response?.data
    listError.value = issue?.message || `盘点${reverse ? '反审核' : '审核'}失败，请刷新后重试。`
    if (!reverse && issue?.code === 'STOCKTAKE_ALREADY_ADJUSTED' && issue.itemId) {
      recountConflict.value = { documentId: record.id, itemId: issue.itemId }
    }
  } finally {
    auditBusy.value = null
  }
}
async function deleteSelected() {
  const selection = selectedRecords.value
  if (!selection.length || changingRecords.value || loading.value) return
  const audited = selection.filter(record => record.status === 'audited').length
  const warning = audited ? `\n其中 ${audited} 张已审核，删除后保留库存和流水。需要冲回库存时，请先反审核。` : ''
  const ids = selection.map(record => record.id)
  if (!window.confirm(`确定删除选中的 ${ids.length} 张盘点单吗？${warning}`)) return
  deleting.value = true
  listError.value = ''
  recountConflict.value = null
  notice.value = ''
  try {
    const versions = Object.fromEntries(selection.map(record => [record.id, record.version]))
    await request.post('/inventory-stocktakes/bulk-delete', { ids, versions })
    records.value = records.value.filter(record => !ids.includes(record.id))
    selectedIds.value = selectedIds.value.filter(id => !ids.includes(id))
    notice.value = `已删除 ${ids.length} 张盘点单。${audited ? '已审核单据的库存和流水已保留。' : ''}`
  } catch (error) {
    listError.value = error?.response?.data?.message || '删除盘点单失败，请刷新后重试。'
  } finally {
    deleting.value = false
  }
}
async function loadScope() {
  loadingScope.value = true
  scopeError.value = ''
  try {
    const [storeRows, warehouseRows] = await Promise.all([request.get('/stores'), request.get('/warehouses')])
    stores.value = Array.isArray(storeRows) ? storeRows : []
    warehouses.value = Array.isArray(warehouseRows) ? warehouseRows : []
  } catch (error) {
    scopeError.value = error?.response?.data?.message || '门店或仓库加载失败，请刷新。'
  } finally {
    loadingScope.value = false
  }
}
async function loadRecords() {
  if (loading.value) return
  loading.value = true
  listError.value = ''
  recountConflict.value = null
  try {
    const result = await request.get('/inventory-stocktakes')
    records.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    listError.value = error?.response?.data?.message || '盘点单据加载失败，请刷新。'
  } finally {
    loading.value = false
  }
}
function refresh() {
  notice.value = ''
  selectedIds.value = []
  return Promise.all([loadRecords(), loadScope()])
}
function openNewEntry() {
  if (!canCreate.value) return
  router.push({
    name: 'admin-inventory-stocktake-new',
    query: { ...route.query }
  })
}
function openRecord(id, recountItemId) {
  router.push({
    name: 'admin-inventory-stocktake-detail',
    params: { id: String(id) },
    query: recountItemId ? { recountItemId: String(recountItemId) } : {}
  })
}

onMounted(async () => {
  await refresh()
  if (route.query.saved) {
    notice.value = `盘点单 ${route.query.saved} 已保存，待审核。`
  }
})
</script>

<style scoped>
.stocktake-page { min-width: 0; color: #17212b; }
.record-panel { min-width: 0; overflow: hidden; background: #fff; border: 1px solid #e1e8eb; border-radius: 10px; box-shadow: 0 2px 5px #17212b08; }
.record-header, .filters { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 13px 16px; }
.record-header { justify-content: space-between; border-bottom: 1px solid #edf1f3; }
.record-title, .record-actions { display: flex; align-items: center; gap: 9px; }
.title-icon { display: grid; width: 37px; height: 37px; place-items: center; border-radius: 7px; background: #e6f6f0; color: #08765a; }
.record-header h1 { margin: 0; font-size: 17px; line-height: 1.35; }
.record-header p { margin: 3px 0 0; color: #62717f; font-size: 11px; }
.record-count { margin-left: 6px; font-variant-numeric: tabular-nums; }
.list-button, .filter-field select, .search { min-height: 34px; color: #334452; background: #fff; border: 1px solid #d8e1e6; border-radius: 6px; font: inherit; font-size: 12px; }
.list-button { display: inline-flex; justify-content: center; align-items: center; gap: 6px; padding: 0 10px; white-space: nowrap; cursor: pointer; }
.list-button:hover:not(:disabled) { background: #f3f7f8; }
.list-button.primary { color: #fff; background: #08765a; border-color: #08765a; font-weight: 600; }
.list-button.primary:hover:not(:disabled) { background: #07634c; }
.list-button.danger { color: #a72e24; border-color: #efc5c2; background: #fff8f7; }
.list-button.danger:hover:not(:disabled) { color: #8f2720; border-color: #dfaaa5; background: #fff0ef; }
.list-button:disabled { opacity: .55; cursor: not-allowed; }
.filter-field, .search { display: flex; align-items: center; gap: 7px; color: #62717f; font-size: 12px; }
.filter-field select { padding: 0 24px 0 9px; }
.search { width: min(285px, 100%); padding: 0 9px; }
.search input { width: 100%; min-width: 0; border: 0; outline: none; font: inherit; color: #17212b; background: transparent; }
.search:focus-within { border-color: #0f9f78; }
.list-scroll { overflow-x: auto; }
.record-table { width: 100%; min-width: 1077px; table-layout: fixed; border-collapse: collapse; font-size: 12px; white-space: nowrap; }
.record-table th, .record-table td { height: 43px; padding: 7px 10px; overflow: hidden; text-overflow: ellipsis; text-align: left; border-top: 1px solid #edf1f3; }
.record-table th { position: sticky; top: 0; z-index: 1; height: 36px; color: #596a77; background: #f7f9fa; font-weight: 600; }
.record-table tbody tr:hover { background: #f4fbf8; }
.record-table .selection-cell { padding-inline: 5px; text-align: center; }
.record-table .selection-cell input { width: 15px; height: 15px; margin: 0; accent-color: #08765a; vertical-align: middle; }
.sort-button { display: inline-flex; align-items: center; gap: 6px; padding: 0; border: 0; background: transparent; color: inherit; font: inherit; cursor: pointer; }
.sort-button:hover { color: #08765a; }
.sort-indicator { color: #9aa7af; font-size: 13px; line-height: 1; }
.sort-indicator.active { color: #08765a; }
.action-buttons { display: flex; align-items: center; gap: 14px; }
.audit-link { color: #986009; }
.record-table .list-empty { height: 145px; color: #62717f; text-align: center; }
.record-link { padding: 3px 0; color: #08765a; background: none; border: 0; font: inherit; font-weight: 600; cursor: pointer; }
.record-link:hover { text-decoration: underline; }
.record-link:disabled { opacity: .55; cursor: default; text-decoration: none; }
.document-no { font-variant-numeric: tabular-nums; }
.count-overview { color: #344654; font-variant-numeric: tabular-nums; }
.count-overview span { color: #82909a; font-size: 11px; }
.variance-overview { display: flex; align-items: center; gap: 5px; overflow: hidden; }
.variance-chip { display: inline-block; flex: 0 0 auto; padding: 3px 7px; border-radius: 999px; font-size: 11px; font-weight: 600; }
.variance-chip.gain { color: #08765a; background: #e8f7f0; }
.variance-chip.loss { color: #b3312a; background: #fff0ef; }
.variance-chip.neutral { color: #536779; background: #f0f4f7; }
.record-status { display: inline-block; padding: 3px 8px; border-radius: 999px; color: #855407; background: #fff4df; font-size: 11px; font-weight: 600; }
.record-status.posted { color: #16694d; background: #e7f6ee; }
.remark-preview { display: block; max-width: 155px; overflow: hidden; text-overflow: ellipsis; }
.page-message { margin: 0 16px 10px; padding: 8px 10px; border-radius: 5px; font-size: 12px; }
.page-message.success { background: #e8f7f0; color: #16694d; }
.page-message.error { background: #fff0ef; color: #a72e24; }
.recount-link { margin-inline-start: 10px; }
@media (max-width: 560px) {
  .record-header, .filters { padding: 10px 12px; }
  .search { width: 100%; }
}
</style>
