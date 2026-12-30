<template>
  <InventoryDocumentEntryPage
    class="inbound-entry-page"
    label="库存管理 / 产成品入库"
    :title="pageTitle"
    :help="needsCompletion ? '可以先暂存，由有权限的同事继续补齐。提交后请在产成品入库列表审核。' : '提交后请在产成品入库列表审核，审核通过后才增加库存。'"
    back-label="返回产成品入库"
    :loading="loading"
    loading-text="正在加载入库单…"
    :error="loadError"
    :context-before-title="needsCompletion"
    @back="goBack"
  >
    <template v-if="entry?.data.sourceMaterialOutboundId || entry?.data.sourceMaterialOutboundNo" #context>
      <InboundMaterialSource :receipt="entry.data" :default-open="needsCompletion" />
    </template>
    <StockInOrderModal v-if="entry" :key="id" ref="form" @close="goBack" @draft-saved="updateDraft" />
  </InventoryDocumentEntryPage>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter } from 'vue-router'
import InboundMaterialSource from '@/components/admin/inventory/InboundMaterialSource.vue'
import InventoryDocumentEntryPage from '@/components/admin/inventory/InventoryDocumentEntryPage.vue'
import StockInOrderModal from '@/components/common/StockInOrderModal.vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { canAccessScope } from '@/utils/accessControl'

const props = defineProps({
  id: { type: String, required: true }
})

const router = useRouter()
const userStore = useUserStore()
const controller = new AbortController()
const form = ref(null)
const entry = ref(null)
const loading = ref(true)
const loadError = ref('')
const needsCompletion = computed(() => Boolean(entry.value?.data.needsCompletion))
const pageTitle = computed(() => needsCompletion.value ? '补齐成品入库单' : '修改成品入库单')

function goBack() {
  return router.replace({ name: 'admin-inventory-finished-product-inbounds' })
}

function updateDraft(data) {
  const previous = entry.value?.data
  if (previous && Number(previous.id) === Number(data.id)) {
    const keepSourceDetails = previous.sourceMaterialOutbound && previous.sourceMaterialOutboundId === data.sourceMaterialOutboundId
      && !Object.hasOwn(data, 'sourceMaterialOutbound')
    entry.value = { ...entry.value, data: keepSourceDetails ? { ...data, sourceMaterialOutbound: previous.sourceMaterialOutbound } : data }
  }
}

async function loadEntry() {
  try {
    const id = Number(props.id)
    if (!/^[1-9]\d*$/.test(props.id || '') || !Number.isSafeInteger(id)) {
      throw new Error('无效的入库单编号，请返回产成品入库后重试。')
    }
    const data = await request.get(`/stock-inbounds/${id}`, { signal: controller.signal })
    if (controller.signal.aborted) return
    if (!data || Number(data.id) !== id) throw new Error('未找到该入库单。')

    if (!['draft', 'pending', 'reviewing'].includes(data.status)
        || data.type !== 'finished-product' || data.documentSource !== 'production'
        || data.purchaseOrderId || data.procurementAuditedAt || Number(data.payableCount) > 0) {
      throw new Error('只有尚未审核且不关联采购订单的成品生产入库单可以在这里修改。')
    }
    if (data.sourceMaterialOutboundId && data.needsCompletion !== true) {
      // A saved link may have been opened before someone else submitted the shared draft.
      return router.replace({ name: 'admin-inventory-finished-product-inbounds', query: { documentId: String(id) } })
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
