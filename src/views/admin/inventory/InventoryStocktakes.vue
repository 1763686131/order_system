<template>
  <div class="stocktake-page inventory-document-page">
    <header class="inventory-document-heading">
      <div class="inventory-document-intro">
        <h1 id="stocktake-page-title">库存盘点</h1>
        <p>核对账面库存与实盘数量，审核后调整库存。</p>
      </div>
      <div v-if="canCreate" class="inventory-document-heading-actions">
        <button class="inventory-document-button is-primary" type="button" :disabled="loadingScope" @click="openNewEntry">
          <Plus :size="16" aria-hidden="true" />新建盘点单
        </button>
      </div>
    </header>

    <section class="inventory-document-panel" aria-labelledby="stocktake-page-title">
      <div class="inventory-document-filters">
        <div class="inventory-document-filter-fields">
          <label class="inventory-document-search">
            <Search :size="16" aria-hidden="true" />
            <input ref="listSearch" v-model.trim="filter.keyword" type="search" placeholder="搜索单号、仓库或制单人" aria-label="搜索盘点单" />
          </label>
          <label class="inventory-document-filter">
            <span>门店</span>
            <select v-model="filter.storeId">
              <option :value="null">全部门店</option>
              <option v-for="store in stores" :key="store.id" :value="Number(store.id)">{{ store.name }}</option>
            </select>
          </label>
          <label class="inventory-document-filter">
            <span>状态</span>
            <select v-model="filter.status">
              <option value="">全部状态</option>
              <option value="draft">未审核</option>
              <option value="audited">已审核</option>
            </select>
          </label>
        </div>
        <div class="inventory-document-filter-actions">
          <button v-if="hasFilters && (filteredRecords.length || !records.length)" class="inventory-document-button is-quiet" type="button" @click="clearFilters">
            重置筛选
          </button>
          <button class="inventory-document-button" type="button" aria-label="刷新列表" :disabled="loading || loadingScope || changingRecords" @click="refresh">
            <RefreshCw :size="16" aria-hidden="true" />刷新
          </button>
          <button v-if="selectedRecords.length" class="inventory-document-button is-danger" type="button"
            :disabled="changingRecords || loading || loadingScope" @click="deleteSelected">
            <Trash2 :size="15" aria-hidden="true" />删除（{{ selectedRecords.length }}）
          </button>
        </div>
      </div>

      <p v-if="notice" class="inventory-document-alert is-success" role="status">{{ notice }}</p>
      <p v-if="scopeError" class="inventory-document-alert is-error" role="alert">{{ scopeError }}</p>
      <div v-if="listError || loadError" class="inventory-document-alert is-error stocktake-list-error">
        <span role="alert">{{ listError || loadError }}</span>
        <button v-if="recountConflict" class="inventory-document-button" type="button"
          @click="openRecord(recountConflict.documentId, recountConflict.itemId)">打开单据重新盘点</button>
      </div>

      <div class="inventory-document-table-scroll" tabindex="0" role="region" aria-label="盘点单据表格" :aria-busy="loading || loadingScope">
        <table v-table-layout="{ storageKey: 'inventory-stocktakes-list', resizeMode: 'fit', minWidth: 52 }" class="inventory-document-table" aria-label="盘点单据">
          <colgroup>
            <col data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" style="width: 48px" />
            <col data-column-key="document-no" style="width: 156px" />
            <col data-column-key="date" style="width: 112px" />
            <col data-column-key="store" style="width: 104px" />
            <col data-column-key="warehouse" style="width: 116px" />
            <col data-column-key="creator" style="width: 88px" />
            <col data-column-key="reviewer" style="width: 88px" />
            <col data-column-key="count-overview" style="width: 108px" />
            <col data-column-key="variance-overview" style="width: 136px" />
            <col data-column-key="status" style="width: 88px" />
            <col data-column-key="remark" style="width: 124px" />
            <col data-column-key="actions" data-column-fixed="end" data-column-hideable="false" data-resizable="false" style="width: 166px" />
          </colgroup>
          <thead>
            <tr>
              <th data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" class="inventory-document-selection-cell" scope="col">
                <label class="inventory-document-check">
                  <input type="checkbox" aria-label="选择全部可删除盘点单" :checked="isAllSelected"
                    :indeterminate="isPartiallySelected" :disabled="changingRecords || !selectableRecords.length" @change="toggleSelectAll" />
                </label>
              </th>
              <th data-column-key="document-no" scope="col" :aria-sort="sortKey === 'document-no' ? (sortOrder === 'asc' ? 'ascending' : 'descending') : 'none'">
                <button class="inventory-document-link sort-button" type="button" :aria-label="sortLabel('document-no')" @click="toggleSort('document-no')">
                  单据编号 <component :is="sortIcon('document-no')" :size="13" aria-hidden="true" />
                </button>
              </th>
              <th data-column-key="date" scope="col" :aria-sort="sortKey === 'date' ? (sortOrder === 'asc' ? 'ascending' : 'descending') : 'none'">
                <button class="inventory-document-link sort-button" type="button" :aria-label="sortLabel('date')" @click="toggleSort('date')">
                  单据日期 <component :is="sortIcon('date')" :size="13" aria-hidden="true" />
                </button>
              </th>
              <th data-column-key="store" scope="col">门店</th>
              <th data-column-key="warehouse" scope="col">仓库</th>
              <th data-column-key="creator" scope="col">制单人</th>
              <th data-column-key="reviewer" scope="col">审核人</th>
              <th data-column-key="count-overview" class="inventory-document-qty" scope="col">盘点项数</th>
              <th data-column-key="variance-overview" scope="col">盈亏概览</th>
              <th data-column-key="status" scope="col">状态</th>
              <th data-column-key="remark" scope="col">备注</th>
              <th data-column-key="actions" data-column-fixed="end" data-column-hideable="false" data-resizable="false" scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="{ record, status, variance } in recordRows" :key="record.id">
              <td data-column-key="selection" class="inventory-document-selection-cell">
                <label class="inventory-document-check">
                  <input type="checkbox" :checked="isSelected(record.id)" :disabled="changingRecords || !canDelete(record)"
                    :aria-label="'选择盘点单 ' + record.documentNo"
                    :title="record.status === 'audited' ? (canDelete(record) ? '删除时保留库存及流水' : '需要审核权限') : '选择此盘点单'"
                    @change="toggleSelection(record.id)" />
                </label>
              </td>
              <td data-column-key="document-no"><button class="inventory-document-link inventory-document-number" type="button" :title="record.documentNo" @click="openRecord(record.id)">{{ record.documentNo }}</button></td>
              <td data-column-key="date" class="stocktake-date">{{ record.documentDate }}</td>
              <td data-column-key="store" :title="storeName(record.storeId)">{{ storeName(record.storeId) }}</td>
              <td data-column-key="warehouse" :title="warehouseName(record.warehouseId)">{{ warehouseName(record.warehouseId) }}</td>
              <td data-column-key="creator" :title="record.createdBy">{{ record.createdBy || '—' }}</td>
              <td data-column-key="reviewer" :title="record.status === 'audited' ? record.auditedBy : undefined">{{ record.status === 'audited' ? (record.auditedBy || '—') : '—' }}</td>
              <td data-column-key="count-overview" class="inventory-document-qty count-overview">
                {{ record.itemCount || 0 }} 项<span v-if="record.countedItemCount < record.itemCount">已录 {{ record.countedItemCount || 0 }} 项</span>
              </td>
              <td data-column-key="variance-overview" :title="variance.map(part => part.label).join(' / ')">
                <div class="variance-overview">
                  <span v-for="part in variance" :key="part.key" class="variance-chip" :class="part.kind">{{ part.label }}</span>
                  <span v-if="!variance.length">—</span>
                </div>
              </td>
              <td data-column-key="status"><span class="inventory-document-status" :class="status.className">{{ status.label }}</span></td>
              <td data-column-key="remark" :title="record.remark">{{ record.remark || '—' }}</td>
              <td data-column-key="actions">
                <div class="inventory-document-row-actions">
                  <button v-if="canAudit(record)" class="inventory-document-link is-emphasized" type="button" :disabled="changingRecords || loading" @click="reviewRecord(record)">
                    {{ auditBusy === record.id ? '审核中…' : '审核' }}
                  </button>
                  <button v-else-if="canReverse && record.status === 'audited'" class="inventory-document-link is-emphasized" type="button" :disabled="changingRecords || loading" @click="reviewRecord(record, true)">
                    {{ auditBusy === record.id ? '反审核中…' : '反审核' }}
                  </button>
                  <button class="inventory-document-link" type="button" @click="openRecord(record.id)">{{ record.status === 'audited' ? '查看' : '打开单据' }}</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="!filteredRecords.length" class="inventory-document-empty">
        <p v-if="loading || loadingScope" role="status">正在加载盘点单据…</p>
        <template v-else-if="loadError">
          <strong>盘点单据暂不可用</strong>
          <p>点击「刷新」重新加载。</p>
        </template>
        <template v-else>
          <ClipboardList :size="22" aria-hidden="true" />
          <strong>{{ records.length ? '没有符合筛选条件的盘点单' : '暂无盘点单据' }}</strong>
          <template v-if="records.length">
            <p>试试其他关键词，或清除当前筛选条件。</p>
            <button class="inventory-document-button" type="button" @click="clearFilters">清除筛选</button>
          </template>
          <p v-else-if="canCreate">点击「新建盘点单」录入第一张单据。</p>
        </template>
      </div>
      <footer class="inventory-document-list-footer">
        <span role="status" aria-atomic="true">
          <template v-if="!loading && !loadingScope && !loadError">
            <template v-if="hasFilters"><strong>{{ filteredRecords.length }}</strong> / {{ records.length }} 张单据</template>
            <template v-else>共 <strong>{{ filteredRecords.length }}</strong> 张单据</template>
          </template>
        </span>
        <span v-if="filteredRecords.length" class="inventory-document-scroll-hint">可横向滚动查看全部列</span>
      </footer>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { ArrowDown, ArrowDownUp, ArrowUp, ClipboardList, Plus, RefreshCw, Search, Trash2 } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import './inventory-document-ui.css'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const stores = ref([])
const warehouses = ref([])
const records = ref([])
const filter = reactive({ keyword: '', storeId: null, status: '' })
const listSearch = ref(null)
const hasFilters = computed(() => Boolean(filter.keyword || filter.storeId !== null || filter.status))
const loading = ref(false)
const loadingScope = ref(false)
const listError = ref('')
const loadError = ref('')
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
const quantityFormatter = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 7 })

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
const recordRows = computed(() => filteredRecords.value.map(record => ({ record, status: statusDisplay(record), variance: varianceParts(record) })))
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
function isFullyCounted(record) {
  return record.itemCount > 0 && record.countedItemCount === record.itemCount
}
function statusDisplay(record) {
  if (record.status === 'audited') return { label: '已审核', className: 'is-approved' }
  if (isFullyCounted(record)) return { label: '待审核' }
  return { label: '未录完', className: 'is-incomplete' }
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
  return quantityFormatter.format(Number(value || 0))
}
function canAudit(record) {
  return canReview.value && record.status === 'draft' && isFullyCounted(record)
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
function sortIcon(key) {
  return sortKey.value === key ? (sortOrder.value === 'asc' ? ArrowUp : ArrowDown) : ArrowDownUp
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
  loadError.value = ''
  recountConflict.value = null
  try {
    const result = await request.get('/inventory-stocktakes')
    records.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    loadError.value = error?.response?.data?.message || '盘点单据加载失败，请刷新。'
  } finally {
    loading.value = false
  }
}
async function clearFilters() {
  Object.assign(filter, { keyword: '', storeId: null, status: '' })
  await nextTick()
  listSearch.value?.focus()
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
.stocktake-list-error { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; }
.sort-button { display: inline-flex; align-items: center; gap: 4px; padding-inline: 0; color: inherit; font-weight: inherit; }
.sort-button svg { flex: none; }
.stocktake-date { font-variant-numeric: tabular-nums; }
.count-overview span { display: block; color: var(--inv-muted); font-size: 12px; }
.variance-overview { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 8px; color: var(--inv-muted); }
.variance-chip { max-width: 100%; overflow-wrap: anywhere; white-space: normal; font-size: 12px; font-variant-numeric: tabular-nums; }
.variance-chip.gain { color: var(--inv-success); }
.variance-chip.loss { color: var(--inv-danger); }
</style>
