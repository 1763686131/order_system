<template>
  <div class="inventory-document-page stocktake-entry-page">
    <header class="inventory-document-heading">
      <div class="inventory-document-intro">
        <h1 ref="entryTitle" tabindex="-1">{{ documentId ? '盘点单明细' : '新建库存盘点单' }}</h1>
        <p>{{ documentId ? '查看实盘数量和盘点差异。' : '保存只记录盘点结果，审核后才调整库存。' }}</p>
      </div>
      <div class="inventory-document-heading-actions">
        <button class="inventory-document-button" type="button" :disabled="editor?.busy" @click="requestBack">
          <ArrowLeft :size="16" aria-hidden="true" />返回盘点单据
        </button>
      </div>
    </header>

    <p v-if="scopeError" class="inventory-document-alert is-error entry-message" role="alert">{{ scopeError }}</p>
    <div v-if="loadingScope" class="inventory-document-panel entry-state" role="status">正在加载门店和仓库…</div>
    <InventoryStocktakeDialog
      v-else
      ref="editor"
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
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft } from '@lucide/vue'
import InventoryStocktakeDialog from '@/components/admin/InventoryStocktakeDialog.vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import './inventory-document-ui.css'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const stores = ref([])
const warehouses = ref([])
const loadingScope = ref(true)
const scopeError = ref('')
const entryTitle = ref(null)
const editor = ref(null)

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
function requestBack() {
  if (editor.value) editor.value.requestClose()
  else backToList()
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

onMounted(() => {
  entryTitle.value?.focus()
  void loadScope()
})
</script>

<style scoped>
.entry-message { margin: 0 0 12px; }
.entry-state { display: grid; min-height: 176px; padding: 16px; place-items: center; color: var(--inv-muted); font-size: 13px; }
</style>
