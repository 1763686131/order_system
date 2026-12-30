<template>
  <div ref="page" class="material-outbound-entry-page">
    <MaterialOutboundEntryForm
      v-if="entryState.kind === 'ready'"
      :key="isEdit ? id : 'create'"
      ref="form"
      :mode="mode"
      :record="record"
      @close="goBack"
      @updated="handleSaved"
    />
    <InventoryDocumentEditor
      v-else
      kind="outbound"
      :title="isEdit ? '修改出库单' : '新建出库单'"
      title-id="outbound-entry-title"
      heading-tag="h1"
      :status="['invalid', 'missing', 'error'].includes(entryState.kind) ? 'error' : 'neutral'"
      :status-label="entryStatusLabel"
      :busy="entryState.kind === 'loading'"
      close-label="关闭出库单"
      @close="goBack"
    >
      <template #notice>
        <section class="entry-state" :data-entry-state="entryState.kind" aria-labelledby="outbound-entry-state-title">
          <FileClock v-if="entryState.kind === 'loading'" :size="21" aria-hidden="true" />
          <LockKeyhole v-else-if="entryState.kind === 'locked' || entryState.kind === 'unavailable'" :size="21" aria-hidden="true" />
          <TriangleAlert v-else :size="21" aria-hidden="true" />
          <div :role="entryState.kind === 'loading' ? 'status' : 'alert'">
            <h2 id="outbound-entry-state-title">{{ entryState.title }}</h2>
            <p>{{ entryState.message }}</p>
            <button v-if="entryState.kind === 'error'" type="button" class="btn secondary" @click="retryLoad">
              <RefreshCw :size="14" aria-hidden="true" />重试加载
            </button>
          </div>
        </section>
      </template>
    </InventoryDocumentEditor>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { FileClock, LockKeyhole, RefreshCw, TriangleAlert } from '@lucide/vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter } from 'vue-router'
import request from '@/api/request'
import InventoryDocumentEditor from '@/components/admin/inventory/InventoryDocumentEditor.vue'
import MaterialOutboundEntryForm from '@/components/admin/inventory/MaterialOutboundEntryForm.vue'
import { isPostedOutbound } from '@/utils/materialOutboundStatus'

const props = defineProps({
  mode: { type: String, default: 'create' },
  id: { type: String, default: '' },
})

const router = useRouter()
const listRouteName = 'admin-inventory-material-outbounds'
const isEdit = computed(() => props.mode === 'edit')
const page = ref(null)
const record = ref(null)
const form = ref(null)
const entryState = ref({ kind: 'ready' })
const entryStatusLabel = computed(() => ({
  loading: '正在读取单据',
  locked: '不可编辑',
  unavailable: '不可编辑',
  invalid: '编号无效',
  missing: '未找到单据',
  error: '读取失败',
})[entryState.value.kind])
let loadController

const isDocumentId = value => {
  const numericId = Number(value)
  return Number.isSafeInteger(numericId) && numericId > 0 && String(numericId) === value
}

function goBack() {
  return router.replace({ name: listRouteName })
}

function handleSaved(response) {
  const documentId = String(response?.materialOutbound?.id ?? record.value?.id ?? '')
  window.dispatchEvent(new CustomEvent('refresh-material-outbounds'))
  return router.replace({
    name: listRouteName,
    ...(isDocumentId(documentId) ? {
      query: { documentId },
      state: { materialOutboundSaved: isEdit.value ? 'updated' : 'created', materialOutboundSavedId: documentId },
    } : {}),
  })
}

function showState(kind, title, message) {
  entryState.value = { kind, title, message }
}

function handleLoadFailure(error) {
  const status = error?.response?.status
  const apiMessage = typeof error?.response?.data?.message === 'string' ? error.response.data.message.trim() : ''
  if (!status || [408, 429].includes(status) || status >= 500) {
    showState('error', '暂时无法加载出库单', status === 429 ? '请求过于频繁，请稍后重试。' : '请检查网络连接，或稍后重试。')
  } else if ([404, 410].includes(status)) {
    showState('missing', '未找到原材料出库单', apiMessage || '单据可能已被移除，请返回列表确认。')
  } else if ([409, 423].includes(status)) {
    showState('locked', '出库单暂不可编辑', apiMessage || '单据状态已变化，请返回列表查看。')
  } else {
    const defaultMessage = status === 401 ? '登录已失效，请重新登录后再打开单据。' : '请返回列表确认该单据仍可访问。'
    showState('unavailable', status === 403 ? '无权访问该出库单' : '无法打开出库单', apiMessage || defaultMessage)
  }
}

async function loadRecord() {
  loadController?.abort()
  loadController = undefined
  record.value = null
  if (!isEdit.value) {
    showState('ready')
    return
  }

  const routeId = props.id
  if (!isDocumentId(routeId)) {
    showState('invalid', '无效的原材料出库单编号', '请返回列表，重新打开需要修改的出库草稿。')
    return
  }

  const controller = new AbortController()
  loadController = controller
  const isCurrent = () => !controller.signal.aborted && isEdit.value && props.id === routeId
  showState('loading', '正在加载原材料出库单…', '正在读取出库单和当前审核状态。')

  try {
    const data = await request.get(`/material-outbounds/${routeId}`, { params: { view: 'admin' }, signal: controller.signal })
    if (!isCurrent()) return

    if (Number(data?.id) !== Number(routeId)) {
      showState('missing', '未找到原材料出库单', '请返回列表，重新打开需要修改的出库草稿。')
    } else if (data.deleteRequestedAt) {
      showState('locked', '出库单正在等待删除审批', '删除审批期间不能修改，请返回列表查看单据状态。')
    } else if (isPostedOutbound(data)) {
      showState('locked', '出库单已审核', '已审核单据不能直接修改，请返回列表查看单据。')
    } else if (data.status !== 'draft') {
      const title = data.status === 'cancelled' ? '出库单已作废' : '这张出库单不能修改'
      showState('locked', title, '只有未申请删除的出库草稿可以修改。')
    } else {
      record.value = data
      showState('ready')
    }
  } catch (error) {
    if (isCurrent()) handleLoadFailure(error)
  } finally {
    if (loadController === controller) loadController = undefined
  }
}

const headingElement = () => page.value?.querySelector('#outbound-entry-title')
const focusHeading = () => headingElement()?.focus()

function retryLoad() {
  focusHeading()
  return loadRecord()
}

function confirmLeave() {
  return form.value?.confirmLeave() ?? true
}

watch([() => props.mode, () => props.id], (_, previous) => {
  if (previous?.length) nextTick(focusHeading)
  loadRecord()
}, { immediate: true })
watch(() => entryState.value.kind, () => {
  if (document.activeElement === headingElement()) nextTick(focusHeading)
})
onMounted(focusHeading)
onBeforeUnmount(() => loadController?.abort())
onBeforeRouteLeave(confirmLeave)
onBeforeRouteUpdate((to, from) => to.path === from.path || confirmLeave())
</script>

<style scoped>
.material-outbound-entry-page { min-width: 0; }
.entry-state {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 16px 14px;
  color: var(--inbound-muted);
  font-size: 13px;
}
.entry-state > svg { flex: 0 0 auto; margin-top: 1px; color: var(--inbound-accent); }
.entry-state > div { min-width: 0; overflow-wrap: anywhere; }
.entry-state h2 { margin: 0; color: var(--inbound-ink); font-size: 15px; }
.entry-state p { margin: 4px 0 0; }
.entry-state .btn { margin-top: 8px; }
</style>
