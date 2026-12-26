<template>
  <main class="stocktake-entry-page">
    <header class="entry-page-header">
      <div>
        <p class="entry-eyebrow">库存管理 / 盘点单</p>
        <h1>{{ documentId ? '盘点单明细' : '新建库存盘点单' }}</h1>
        <p>{{ documentId ? '待审核单据可继续录入。' : '填写实盘数量后保存，在单据列表点「审核」才调整库存。' }}</p>
      </div>
      <button class="back-button" type="button" :disabled="saving" @click="backToList">返回盘点单据</button>
    </header>

    <p v-if="scopeError" class="entry-message error" role="alert">{{ scopeError }}</p>
    <div v-if="loadingScope" class="entry-state" role="status">正在加载门店和仓库…</div>
    <InventoryStocktakeDialog
      v-else
      :document-id="documentId"
      :recount-item-id="recountItemId"
      :stores="activeStores"
      :warehouses="activeWarehouses"
      :store-id="queryStoreId"
      :warehouse-id="queryWarehouseId"
      :preferred-type="route.query.productType === 'raw-material' ? 'raw-material' : 'finished-product'"
      :store-name="storeName"
      :warehouse-name="warehouseName"
      @close="backToList"
      @saved="handleSaved"
    />
  </main>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import InventoryStocktakeDialog from '@/components/admin/InventoryStocktakeDialog.vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const stores = ref([])
const warehouses = ref([])
const loadingScope = ref(true)
const scopeError = ref('')
const saving = ref(false)

const documentId = computed(() => {
  const value = Number(route.params.id)
  return value > 0 ? value : undefined
})
const recountItemId = computed(() => {
  const value = Number(route.query.recountItemId)
  return Number.isSafeInteger(value) && value > 0 ? value : undefined
})
const queryStoreId = computed(() => {
  const value = Number(route.query.storeId)
  return value > 0 ? value : undefined
})
const queryWarehouseId = computed(() => {
  const value = Number(route.query.warehouseId)
  return value > 0 ? value : undefined
})
const activeStores = computed(() => stores.value.filter(store => store.status !== 'inactive' && canAccessStore(store.id)))
const activeWarehouses = computed(() => warehouses.value.filter(warehouse => warehouse.status !== 'inactive' && canAccessWarehouse(warehouse.id)))

function canAccessStore(id) {
  return userStore.isSuperAdmin || userStore.allStores || userStore.storeIds.map(Number).includes(Number(id))
}
function canAccessWarehouse(id) {
  return userStore.isSuperAdmin || userStore.allWarehouses || userStore.warehouseIds.map(Number).includes(Number(id))
}
function storeName(id) {
  return stores.value.find(store => Number(store.id) === Number(id))?.name || (id ? `门店 #${id}` : '—')
}
function warehouseName(id) {
  return warehouses.value.find(warehouse => Number(warehouse.id) === Number(id))?.name || (id ? `仓库 #${id}` : '—')
}
function backToList() {
  router.push({ name: 'admin-inventory-stocktakes' })
}
function handleSaved(document) {
  router.push({
    name: 'admin-inventory-stocktakes',
    query: { saved: document.documentNo }
  })
}
async function loadScope() {
  loadingScope.value = true
  scopeError.value = ''
  try {
    const [storeRows, warehouseRows] = await Promise.all([request.get('/stores'), request.get('/warehouses')])
    stores.value = Array.isArray(storeRows) ? storeRows : []
    warehouses.value = Array.isArray(warehouseRows) ? warehouseRows : []
  } catch (error) {
    scopeError.value = error?.response?.data?.message || '门店和仓库加载失败，请返回后重试。'
  } finally {
    loadingScope.value = false
  }
}

onMounted(loadScope)
</script>

<style scoped>
.stocktake-entry-page { min-width: 0; color: #17212b; }
.entry-page-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; margin-bottom: 12px; }
.entry-eyebrow { margin: 0 0 3px; color: #08765a; font-size: 12px; font-weight: 650; }
.entry-page-header h1 { margin: 0; font-size: 23px; line-height: 1.35; }
.entry-page-header p:not(.entry-eyebrow) { margin: 5px 0 0; color: #62717f; font-size: 12px; }
.back-button { min-height: 34px; padding: 0 12px; border: 1px solid #d8e1e6; border-radius: 6px; color: #334452; background: #fff; font: inherit; font-size: 12px; cursor: pointer; white-space: nowrap; }
.back-button:hover:not(:disabled) { background: #f3f7f8; }
.back-button:disabled { cursor: not-allowed; opacity: .55; }
.entry-message { margin: 0 0 10px; padding: 9px 11px; border-radius: 6px; font-size: 12px; }
.entry-message.error { color: #a72e24; background: #fff0ef; }
.entry-state { display: grid; min-height: 220px; place-items: center; border: 1px solid #e1e8eb; border-radius: 10px; color: #62717f; background: #fff; font-size: 13px; }
@media (max-width: 620px) {
  .entry-page-header { align-items: stretch; flex-direction: column; }
  .back-button { align-self: flex-start; }
}
</style>
