<template>
  <InventoryDocumentEntryPage
    class="material-outbound-entry-page"
    label="库存管理 / 原材料出库"
    :title="isEdit ? '修改原材料出库单' : '新增原材料出库单'"
    help="保存出库草稿后，请在原材料出库列表审核。需要生成成品入库单时，在审核时选择。"
    back-label="返回原材料出库"
    :loading="loading"
    loading-text="正在加载原材料出库单…"
    :error="loadError"
    @back="goBack"
  >
    <MaterialOutboundEntryForm ref="form" :mode="mode" :record="record" @close="goBack" @updated="handleSaved" />
  </InventoryDocumentEntryPage>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter } from 'vue-router'
import request from '@/api/request'
import InventoryDocumentEntryPage from '@/components/admin/inventory/InventoryDocumentEntryPage.vue'
import MaterialOutboundEntryForm from '@/components/admin/inventory/MaterialOutboundEntryForm.vue'

const props = defineProps({
  mode: { type: String, default: 'create' },
  id: { type: String, default: '' },
})

const router = useRouter()
const isEdit = computed(() => props.mode === 'edit')
const controller = new AbortController()
const loading = ref(isEdit.value)
const loadError = ref('')
const record = ref(null)
const form = ref(null)

function goBack() {
  return router.replace({ name: 'admin-inventory-material-outbounds' })
}

function handleSaved(response) {
  const documentId = String(response?.materialOutbound?.id ?? record.value?.id ?? '')
  window.dispatchEvent(new CustomEvent('refresh-material-outbounds'))
  return router.replace({
    name: 'admin-inventory-material-outbounds',
    query: /^[1-9]\d*$/.test(documentId) ? { documentId } : {},
  })
}

async function loadRecord() {
  if (!isEdit.value) return
  try {
    const id = Number(props.id)
    if (!/^[1-9]\d*$/.test(props.id) || !Number.isSafeInteger(id)) {
      throw new Error('无效的原材料出库单编号，请返回列表后重试。')
    }
    const data = await request.get(`/material-outbounds/${id}`, { params: { view: 'admin' }, signal: controller.signal })
    if (controller.signal.aborted) return
    if (Number(data?.id) !== id) throw new Error('未找到该原材料出库单。')
    if (data.status !== 'draft' || data.deleteRequestedAt) {
      throw new Error('只有未申请删除的出库草稿可以修改。')
    }
    record.value = data
  } catch (error) {
    if (!controller.signal.aborted) {
      loadError.value = error?.response?.data?.message || error?.message || '加载出库单失败，请返回后重试。'
    }
  } finally {
    if (!controller.signal.aborted) loading.value = false
  }
}

function confirmLeave() {
  return form.value?.confirmLeave() ?? true
}

onMounted(loadRecord)
onBeforeUnmount(() => controller.abort())
onBeforeRouteLeave(confirmLeave)
onBeforeRouteUpdate((to, from) => to.path === from.path || confirmLeave())
</script>
