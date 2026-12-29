<template>
  <div class="material-outbound-entry-page" :aria-busy="entryState.kind === 'loading'">
    <header class="entry-hero">
      <div class="entry-hero-heading">
        <span class="entry-hero-icon"><PackageMinus :size="23" aria-hidden="true" /></span>
        <div class="entry-hero-copy">
          <p class="entry-eyebrow">库存管理 / 原材料出库</p>
          <h1 ref="heading" tabindex="-1">{{ isEdit ? '修改原材料出库单' : '新增原材料出库单' }}</h1>
          <p class="entry-hero-help">保存只更新草稿；审核时才扣减原料库存，并可选择生成成品入库单。</p>
        </div>
      </div>
      <div class="entry-hero-actions">
        <span v-if="entryState.kind === 'ready'" class="entry-hero-status">
          <Clock3 :size="14" aria-hidden="true" />{{ isEdit ? '出库草稿 · 待审核' : '待保存' }}
        </span>
        <button type="button" class="entry-back-button" @click="goBack">
          <ArrowLeft :size="16" aria-hidden="true" />返回原材料出库
        </button>
      </div>
    </header>

    <MaterialOutboundEntryForm
      v-if="entryState.kind === 'ready'"
      :key="isEdit ? id : 'create'"
      ref="form"
      :mode="mode"
      :record="record"
      @close="goBack"
      @updated="handleSaved"
    />
    <section v-else class="entry-state" :data-entry-state="entryState.kind" aria-labelledby="outbound-entry-state-title">
      <span class="entry-state-icon">
        <FileClock v-if="entryState.kind === 'loading'" :size="23" aria-hidden="true" />
        <LockKeyhole v-else-if="entryState.kind === 'locked' || entryState.kind === 'unavailable'" :size="23" aria-hidden="true" />
        <TriangleAlert v-else :size="23" aria-hidden="true" />
      </span>
      <div :role="entryState.kind === 'loading' ? 'status' : 'alert'">
        <h2 id="outbound-entry-state-title">{{ entryState.title }}</h2>
        <p>{{ entryState.message }}</p>
        <button v-if="entryState.kind === 'error'" type="button" class="entry-retry-button" @click="retryLoad">
          <RefreshCw :size="15" aria-hidden="true" />重试加载
        </button>
      </div>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowLeft, Clock3, FileClock, LockKeyhole, PackageMinus, RefreshCw, TriangleAlert } from '@lucide/vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRouter } from 'vue-router'
import request from '@/api/request'
import MaterialOutboundEntryForm from '@/components/admin/inventory/MaterialOutboundEntryForm.vue'

const props = defineProps({
  mode: { type: String, default: 'create' },
  id: { type: String, default: '' },
})

const router = useRouter()
const listRouteName = 'admin-inventory-material-outbounds'
const isEdit = computed(() => props.mode === 'edit')
const heading = ref(null)
const record = ref(null)
const form = ref(null)
const entryState = ref({ kind: 'ready' })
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
    } else if (data.status === 'reviewed') {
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

function focusHeading() {
  heading.value?.focus()
}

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
onMounted(focusHeading)
onBeforeUnmount(() => loadController?.abort())
onBeforeRouteLeave(confirmLeave)
onBeforeRouteUpdate((to, from) => to.path === from.path || confirmLeave())
</script>

<style scoped>
.material-outbound-entry-page {
  --entry-ink: #183128;
  --entry-muted: #526578;
  --entry-accent: #0d6954;
  --entry-soft: #e8f5ef;
  --entry-line: #d7e4de;
  display: grid;
  min-width: 0;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
  color: var(--entry-ink);
}

.entry-hero {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px 20px;
  min-height: 88px;
  padding: 12px 16px;
  color: #fff;
  border: 1px solid #185a49;
  border-radius: 12px;
  background: linear-gradient(110deg, #0d4338 0%, #145c49 100%);
}

.entry-hero-heading,
.entry-hero-actions {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 10px;
}

.entry-hero-heading { flex: 1 1 380px; }
.entry-hero-actions { flex-wrap: wrap; }

.entry-hero-icon,
.entry-state-icon {
  display: grid;
  width: 42px;
  height: 42px;
  flex: 0 0 42px;
  place-items: center;
  border-radius: 10px;
}

.entry-hero-icon {
  color: #ddfbef;
  background: #ffffff19;
  border: 1px solid #ffffff3d;
}

.entry-hero-copy { min-width: 0; overflow-wrap: anywhere; }
.entry-hero-copy p { margin: 0; color: #def1e9; }
.entry-eyebrow { font-size: 12px; font-weight: 650; }
.entry-hero-help { font-size: 13px; line-height: 1.45; }

.entry-hero h1 {
  width: fit-content;
  margin: 2px 0 4px;
  font-size: 22px;
  font-weight: 750;
  line-height: 1.2;
}

.entry-hero-status,
.entry-back-button,
.entry-retry-button {
  display: inline-flex;
  max-width: 100%;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 4px 10px;
  border: 1px solid;
  font-size: 13px;
  line-height: 1.3;
  overflow-wrap: anywhere;
}

.entry-hero-status {
  min-height: 28px;
  border-color: #ffffff3d;
  border-radius: 999px;
  background: #ffffff1a;
}

.entry-back-button,
.entry-retry-button {
  min-height: 36px;
  border-radius: 8px;
  cursor: pointer;
  font-family: inherit;
  font-weight: 650;
  transition: background-color .15s, border-color .15s;
}

.entry-back-button {
  color: #fff;
  background: transparent;
  border-color: #ffffff75;
}

.entry-back-button:hover { background: #ffffff24; border-color: #ffffffb3; }

.entry-back-button:focus-visible,
.entry-hero h1:focus-visible {
  outline: 2px solid #aff1d4;
  outline-offset: 3px;
}

.entry-state {
  display: grid;
  min-width: 0;
  min-height: 188px;
  justify-items: center;
  align-content: center;
  gap: 8px;
  padding: 18px 16px;
  border: 1px solid var(--entry-line);
  border-radius: 12px;
  background: #fff;
  text-align: center;
  overflow-wrap: anywhere;
}

.entry-state-icon { color: var(--entry-accent); background: var(--entry-soft); }
.entry-state:not([data-entry-state='loading']) .entry-state-icon { color: #8d4521; background: #faeee2; }
.entry-state h2 { margin: 0; font-size: 16px; }
.entry-state p { margin: 5px 0 0; color: var(--entry-muted); font-size: 13px; line-height: 1.5; }

.entry-retry-button {
  color: var(--entry-accent);
  background: #fff;
  border-color: #b6d2c4;
}

.entry-retry-button:hover { background: var(--entry-soft); border-color: var(--entry-accent); }
.entry-retry-button:focus-visible { outline: 2px solid var(--entry-accent); outline-offset: 2px; }

.entry-hero-actions svg,
.entry-retry-button svg { flex: 0 0 auto; }

@media (max-width: 620px) {
  .material-outbound-entry-page { gap: 10px; }
  .entry-hero { padding: 11px 12px; }
  .entry-hero-heading { align-items: flex-start; }
  .entry-hero h1 { font-size: 19px; }
  .entry-hero-actions { width: 100%; }
  .entry-back-button { margin-inline-start: auto; }
}

@media (pointer: coarse) {
  .entry-back-button,
  .entry-retry-button { min-height: 44px; }
}

@media (prefers-reduced-motion: reduce) {
  .entry-back-button,
  .entry-retry-button { transition: none; }
}
</style>
