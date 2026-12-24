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
          <button class="list-button" type="button" :disabled="loading || loadingScope" @click="refresh">
            <RefreshCw :size="15" aria-hidden="true" />刷新
          </button>
          <button class="list-button primary" type="button" :disabled="loadingScope" @click="openNewEntry">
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
            <option value="draft">未过账</option>
            <option value="audited">已过账</option>
          </select>
        </label>
      </div>

      <p v-if="notice" class="page-message success" role="status">{{ notice }}</p>
      <p v-if="scopeError" class="page-message error" role="alert">{{ scopeError }}</p>
      <p v-if="listError" class="page-message error" role="alert">{{ listError }}</p>

      <div class="list-scroll" :aria-busy="loading">
        <table class="record-table" aria-label="盘点单据">
          <thead>
            <tr><th scope="col">单据编号</th><th scope="col">单据日期</th><th scope="col">门店</th><th scope="col">仓库</th><th scope="col">状态</th><th scope="col">制单人</th><th scope="col">备注</th><th scope="col">操作</th></tr>
          </thead>
          <tbody>
            <tr v-if="loading && !records.length"><td class="list-empty" colspan="8">正在加载盘点单据…</td></tr>
            <tr v-else-if="!filteredRecords.length">
              <td class="list-empty" colspan="8">{{ listError ? '盘点单据暂不可用' : records.length ? '没有符合筛选条件的盘点单据' : '暂无盘点单据，点击「新建盘点单」开始录入。' }}</td>
            </tr>
            <tr v-for="record in filteredRecords" :key="record.id">
              <td><button class="record-link document-no" type="button" @click="openRecord(record.id)">{{ record.documentNo }}</button></td>
              <td>{{ record.documentDate }}</td>
              <td>{{ storeName(record.storeId) }}</td>
              <td>{{ warehouseName(record.warehouseId) }}</td>
              <td><span class="record-status" :class="{ posted: record.status === 'audited' }">{{ statusLabel(record) }}</span></td>
              <td>{{ record.createdBy || '—' }}</td>
              <td><span class="remark-preview" :title="record.remark">{{ record.remark || '—' }}</span></td>
              <td><button class="record-link" type="button" @click="openRecord(record.id)">{{ record.status === 'audited' ? '查看' : '打开单据' }}</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

  </main>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ClipboardList, Plus, RefreshCw, Search } from '@lucide/vue'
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
const scopeError = ref('')
const notice = ref('')

const activeStores = computed(() => stores.value.filter(store => store.status !== 'inactive' &&
  (userStore.isSuperAdmin || userStore.allStores || userStore.storeIds.some(id => Number(id) === Number(store.id)))))
const activeWarehouses = computed(() => warehouses.value.filter(warehouse => warehouse.status !== 'inactive' &&
  (userStore.isSuperAdmin || userStore.allWarehouses || userStore.warehouseIds.some(id => Number(id) === Number(warehouse.id)))))
const filteredRecords = computed(() => {
  const keyword = filter.keyword.toLocaleLowerCase()
  return records.value.filter(record =>
    (filter.storeId === null || filter.storeId === Number(record.storeId)) &&
    (!filter.status || filter.status === record.status) &&
    (!keyword || [record.documentNo, storeName(record.storeId), warehouseName(record.warehouseId), record.createdBy, record.remark]
      .some(value => String(value ?? '').toLocaleLowerCase().includes(keyword))))
})

function storeName(id) {
  return stores.value.find(store => Number(store.id) === Number(id))?.name || (id ? `门店 #${id}` : '—')
}
function warehouseName(id) {
  return warehouses.value.find(warehouse => Number(warehouse.id) === Number(id))?.name || (id ? `仓库 #${id}` : '—')
}
function statusLabel(record) {
  if (record.status === 'audited') return '已过账'
  return record.itemCount > 0 && record.countedItemCount === record.itemCount ? '待审核' : '未过账'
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
  return Promise.all([loadRecords(), loadScope()])
}
function openNewEntry() {
  router.push({
    name: 'admin-inventory-stocktake-new',
    query: { ...route.query }
  })
}
function openRecord(id) {
  router.push({
    name: 'admin-inventory-stocktake-detail',
    params: { id: String(id) }
  })
}

onMounted(async () => {
  await refresh()
  if (route.query.saved) {
    notice.value = route.query.status === 'audited'
      ? `盘点单 ${route.query.saved} 已过账。`
      : `盘点单 ${route.query.saved} 已保存。`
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
.list-button:disabled { opacity: .55; cursor: not-allowed; }
.filter-field, .search { display: flex; align-items: center; gap: 7px; color: #62717f; font-size: 12px; }
.filter-field select { padding: 0 24px 0 9px; }
.search { width: min(285px, 100%); padding: 0 9px; }
.search input { width: 100%; min-width: 0; border: 0; outline: none; font: inherit; color: #17212b; background: transparent; }
.search:focus-within { border-color: #0f9f78; }
.list-scroll { overflow-x: auto; }
.record-table { width: 100%; min-width: 750px; border-collapse: collapse; font-size: 12px; white-space: nowrap; }
.record-table th, .record-table td { height: 43px; padding: 7px 13px; text-align: left; border-top: 1px solid #edf1f3; }
.record-table th { height: 36px; color: #596a77; background: #f7f9fa; font-weight: 600; }
.record-table tbody tr:hover { background: #f4fbf8; }
.record-table .list-empty { height: 145px; color: #62717f; text-align: center; }
.record-link { padding: 3px 0; color: #08765a; background: none; border: 0; font: inherit; font-weight: 600; cursor: pointer; }
.record-link:hover { text-decoration: underline; }
.document-no { font-variant-numeric: tabular-nums; }
.record-status { display: inline-block; padding: 3px 8px; border-radius: 999px; color: #855407; background: #fff4df; font-size: 11px; font-weight: 600; }
.record-status.posted { color: #16694d; background: #e7f6ee; }
.remark-preview { display: block; max-width: 155px; overflow: hidden; text-overflow: ellipsis; }
.page-message { margin: 0 16px 10px; padding: 8px 10px; border-radius: 5px; font-size: 12px; }
.page-message.success { background: #e8f7f0; color: #16694d; }
.page-message.error { background: #fff0ef; color: #a72e24; }
@media (max-width: 560px) {
  .record-header, .filters { padding: 10px 12px; }
  .search { width: 100%; }
}
</style>
