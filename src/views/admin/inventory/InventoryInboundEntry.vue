<template>
  <div class="inbound-entry-page">
    <header class="entry-page-header">
      <div>
        <p class="entry-eyebrow">库存管理 / 入库单</p>
        <h1>{{ pageTitle }}</h1>
        <p>提交审核后，可在入库列表审核，审核通过后才增加库存。</p>
      </div>
      <button class="back-button" type="button" @click="goBack">返回入库单据</button>
    </header>

    <div v-if="loading" class="entry-state" role="status">正在加载入库单…</div>
    <div v-else-if="loadError" class="entry-state entry-error" role="alert">{{ loadError }}</div>
    <StockInOrderModal v-else-if="entry" :key="entryKey" ref="form" @close="goBack" />
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter } from 'vue-router'
import StockInOrderModal from '@/components/common/StockInOrderModal.vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { canAccessScope } from '@/utils/accessControl'

const props = defineProps({
  mode: { type: String, required: true },
  type: String,
  id: String
})

const labels = new Map([['raw-material', '原材料'], ['finished-product', '成品']])
const router = useRouter()
const userStore = useUserStore()
const controller = new AbortController()
const form = ref(null)
const entry = ref(null)
const loading = ref(props.mode === 'edit')
const loadError = ref('')
const pageTitle = computed(() => props.mode === 'edit'
  ? (entry.value?.data.needsCompletion ? '补齐成品入库单' : '修改成品入库单')
  : `新建${labels.get(props.type) || ''}入库单`)
const entryKey = computed(() => props.mode === 'edit' ? `edit:${props.id}` : `new:${props.type}`)

function goBack() {
  return router.replace({ name: 'admin-stock-in' })
}

async function loadEntry() {
  try {
    if (props.mode === 'create') {
      if (!labels.has(props.type)) throw new Error('无效的入库类型，请返回入库单据后重试。')
      entry.value = { type: props.type, mode: 'create' }
    } else {
      const id = Number(props.id)
      if (!/^[1-9]\d*$/.test(props.id || '') || !Number.isSafeInteger(id)) {
        throw new Error('无效的入库单编号，请返回入库单据后重试。')
      }
      const data = await request.get(`/stock-inbounds/${id}`, { signal: controller.signal })
      if (controller.signal.aborted) return
      if (!data || Number(data.id) !== id) throw new Error('未找到该入库单。')

      if (!['draft', 'pending', 'reviewing'].includes(data.status)
          || data.type !== 'finished-product' || data.documentSource !== 'production'
          || data.purchaseOrderId || data.procurementAuditedAt || Number(data.payableCount) > 0) {
        throw new Error('只有尚未审核且不关联采购订单的成品生产入库单可以在这里修改。')
      }

      const itemWarehouses = (Array.isArray(data.items) ? data.items : [])
        .map(item => item.warehouseId || data.warehouseId)
      const unassigned = data.needsCompletion === true && data.sourceMaterialOutboundId && !data.warehouseId
      const warehouseIds = data.sourceMaterialOutboundId
        ? [data.warehouseId, ...itemWarehouses].filter(Boolean)
        : (itemWarehouses.length ? itemWarehouses : [data.warehouseId])
      if (!canAccessScope(userStore, 'store', data.storeId)
          || (!unassigned && !warehouseIds.length)
          || warehouseIds.some(warehouseId => !canAccessScope(userStore, 'warehouse', warehouseId))) {
        throw new Error('无权访问该入库单所属门店或仓库。')
      }
      entry.value = { type: data.type, mode: 'edit', data }
    }
    loading.value = false
    await nextTick()
    if (!controller.signal.aborted) await form.value?.open(entry.value)
  } catch (error) {
    if (!controller.signal.aborted) {
      entry.value = null
      loadError.value = error?.response?.data?.message || error?.message || '加载入库单失败，请返回后重试。'
    }
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}

function confirmLeave() {
  return form.value?.confirmLeave() ?? true
}

onMounted(loadEntry)
onBeforeUnmount(() => controller.abort())
onBeforeRouteLeave(confirmLeave)
onBeforeRouteUpdate((to, from) => to.path === from.path || confirmLeave())
</script>

<style scoped>
.inbound-entry-page { min-width: 0; color: #17212b; }
.entry-page-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; margin-bottom: 12px; }
.entry-eyebrow { margin: 0 0 3px; color: #08765a; font-size: 12px; font-weight: 650; }
.entry-page-header h1 { margin: 0; font-size: 23px; line-height: 1.35; }
.entry-page-header p:not(.entry-eyebrow) { margin: 5px 0 0; color: #62717f; font-size: 12px; }
.back-button { min-height: 34px; padding: 0 12px; border: 1px solid #d8e1e6; border-radius: 6px; color: #334452; background: #fff; font: inherit; font-size: 12px; cursor: pointer; white-space: nowrap; }
.back-button:hover { background: #f3f7f8; }
.entry-state { display: grid; min-height: 180px; padding: 14px; place-items: center; border: 1px solid #e1e8eb; border-radius: 10px; color: #62717f; background: #fff; font-size: 13px; text-align: center; }
.entry-error { color: #a72e24; }
@media (max-width: 620px) {
  .entry-page-header { align-items: stretch; flex-direction: column; }
  .back-button { align-self: flex-start; }
}
</style>
