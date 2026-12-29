<template>
  <div class="material-outbound-entry-page" :aria-busy="entryState.kind === 'loading'">
    <div class="entry-layout">
      <aside class="entry-rail" aria-label="原材料出库单录入概况">
        <header class="rail-header">
          <span class="entry-rail-mark"><PackageMinus :size="24" aria-hidden="true" /></span>
          <div class="rail-title">
            <p class="entry-eyebrow">库存 / 原材料出库</p>
            <h1 ref="heading" tabindex="-1"><span>{{ isEdit ? '修改原材料' : '新增原材料' }}</span><span>出库单</span></h1>
          </div>
          <div class="entry-rail-status" :class="`is-${status.kind}`" role="status">
            <component :is="status.icon" :size="14" aria-hidden="true" />
            <span>{{ status.label }}</span>
          </div>
        </header>

        <ol v-if="entryState.kind === 'ready' && !workflow.readOnly" class="entry-steps" aria-label="草稿录入流程">
          <li v-for="(step, index) in entrySteps" :key="step.title"
            :class="{ 'is-current': workflow.stage === index + 1, 'is-done': workflow.stage > index + 1 }"
            :aria-current="workflow.stage === index + 1 ? 'step' : undefined">
            <span class="step-marker" aria-hidden="true"><Check v-if="workflow.stage > index + 1" :size="14" />{{ workflow.stage > index + 1 ? '' : '0' + (index + 1) }}</span>
            <div><strong>{{ step.title }}</strong><small>{{ step.description }}</small></div>
          </li>
        </ol>

        <div v-if="entryState.kind === 'ready'" class="rail-note">
          <ShieldCheck :size="17" aria-hidden="true" />
          <p><strong>审核通过后才扣库存</strong><span>可在审核时选择生成产成品入库单。</span></p>
        </div>

        <button type="button" class="entry-back-button" aria-label="返回列表（原材料出库）" :disabled="workflow.saving" @click="goBack">
          <ArrowLeft :size="16" aria-hidden="true" />返回列表
        </button>
      </aside>

      <div class="entry-workspace">
        <MaterialOutboundEntryForm
          v-if="entryState.kind === 'ready'"
          :key="isEdit ? id : 'create'"
          ref="form"
          :mode="mode"
          :record="record"
          @close="goBack"
          @updated="handleSaved"
          @workflow-change="workflow = $event"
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
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowLeft, Check, Clock3, FileClock, LockKeyhole, PackageMinus, RefreshCw, ShieldCheck, TriangleAlert } from '@lucide/vue'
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
const idleWorkflow = { stage: 0, availability: 'loading', saving: false, saved: false, readOnly: false }
const workflow = ref(idleWorkflow)
const entrySteps = [
  { title: '出库信息', description: '门店、仓库与日期' },
  { title: '原材料明细', description: '选料并填写数量' },
  { title: '保存草稿', description: '保存后交给审核' },
]
const status = computed(() => {
  const { kind, title } = entryState.value
  if (kind === 'loading') return { kind, label: '正在读取单据', icon: FileClock }
  if (kind === 'locked' || kind === 'unavailable') return { kind, label: '不可编辑', icon: LockKeyhole }
  if (kind !== 'ready') return { kind, label: kind === 'error' ? '读取失败' : title, icon: TriangleAlert }
  const { availability, saving, saved, readOnly } = workflow.value
  if (readOnly) return { kind: 'locked', label: '仅查看', icon: LockKeyhole }
  if (availability === 'loading') return { kind: 'loading', label: '正在准备资料', icon: FileClock }
  if (availability === 'error') return { kind: 'error', label: '基础资料加载失败', icon: TriangleAlert }
  if (saving) return { kind: 'loading', label: '正在保存', icon: FileClock }
  if (saved) return { kind: 'saved', label: '草稿已保存', icon: Check }
  return { kind: 'ready', label: isEdit.value ? '草稿 · 待审核' : '新单 · 待保存', icon: Clock3 }
})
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
  workflow.value = idleWorkflow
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
  --entry-ink: #222421;
  --entry-muted: #5d6059;
  --entry-accent: #89410c;
  --entry-line: #dcd7cc;
  --entry-paper: #fffefa;
  container: outbound-entry / inline-size;
  min-width: 0;
  color: var(--entry-ink);
}

.entry-layout {
  display: grid;
  grid-template-columns: 238px minmax(0, 1fr);
  align-items: start;
  gap: 14px;
}

.entry-rail {
  --rail-text: #faf8ef;
  --rail-muted: #c9c9bd;
  --rail-line: #f2e9d733;
  --rail-accent: #ffd38e;
  --rail-focus: var(--rail-accent);
  position: sticky;
  top: 14px;
  display: grid;
  align-content: start;
  gap: 21px;
  min-width: 0;
  padding: 20px;
  border: 1px solid #33362d;
  border-radius: 12px;
  color: var(--rail-text);
  background: #242620;
  box-shadow: 0 3px 9px #22241914;
}

.rail-header {
  display: grid;
  justify-items: start;
  min-width: 0;
  gap: 14px;
}

.entry-rail-mark {
  display: grid;
  width: 44px;
  height: 44px;
  place-items: center;
  border: 1px solid #ffc86e;
  border-radius: 8px;
  color: #3b280b;
  background: #ffcb76;
  box-shadow: 3px 3px 0 #ffc86e28;
}

.entry-eyebrow {
  margin: 2px 0 6px;
  color: var(--rail-muted);
  font-size: 12px;
  font-weight: 650;
}

.entry-rail h1 {
  margin: 0;
  font-size: 30px;
  font-weight: 780;
  letter-spacing: -.045em;
  line-height: 1.16;
  overflow-wrap: anywhere;
}

.entry-rail h1 span { display: block; }
.entry-rail :is(h1, button):focus-visible { outline: 2px solid var(--rail-focus); outline-offset: 4px; }

.entry-rail-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  max-width: 100%;
  min-height: 27px;
  padding: 3px 8px;
  border: 1px solid var(--rail-line);
  border-radius: 5px;
  color: var(--rail-accent);
  background: #ffffff08;
  font-size: 12px;
  font-weight: 650;
  line-height: 1.35;
  overflow-wrap: anywhere;
}
.entry-rail-status svg { flex: 0 0 auto; }
.entry-rail-status.is-loading { color: #cce5f7; }
.entry-rail-status:is(.is-error, .is-invalid, .is-missing) { color: #ffc8c0; }
.entry-rail-status.is-saved { color: #c5e9d3; }

.entry-steps {
  display: grid;
  gap: 2px;
  margin: 0;
  padding: 14px 0 0;
  border-top: 1px solid var(--rail-line);
  list-style: none;
}

.entry-steps li {
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr);
  align-items: center;
  gap: 9px;
  min-height: 46px;
  padding: 5px 8px;
  border-inline-start: 2px solid transparent;
  border-radius: 0 6px 6px 0;
  color: var(--rail-muted);
}

.step-marker {
  display: grid;
  width: 27px;
  height: 27px;
  place-items: center;
  border: 1px solid var(--rail-line);
  border-radius: 50%;
  font: 700 11px/1 ui-monospace, Consolas, monospace;
}

.entry-steps li > div { display: grid; gap: 1px; min-width: 0; }
.entry-steps strong { font-size: 13px; line-height: 1.3; overflow-wrap: anywhere; }
.entry-steps small { color: var(--rail-muted); font-size: 11px; line-height: 1.35; }
.entry-steps li.is-current { border-inline-start-color: var(--rail-accent); color: var(--rail-text); background: #ffffff0c; }
.entry-steps li.is-current .step-marker { border-color: #ffcb76; color: #32200b; background: #ffcb76; }
.entry-steps li.is-done .step-marker { color: var(--rail-accent); }

.rail-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding-top: 14px;
  border-top: 1px dashed var(--rail-line);
  color: var(--rail-muted);
  line-height: 1.45;
}
.rail-note > svg { flex: 0 0 auto; color: var(--rail-accent); }
.rail-note p { display: grid; gap: 4px; margin: 0; font-size: 12px; }
.rail-note strong { color: var(--rail-text); font-weight: 650; }

.entry-back-button,
.entry-retry-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-height: 39px;
  padding: 5px 10px;
  border: 1px solid;
  border-radius: 7px;
  cursor: pointer;
  font: inherit;
  font-size: 13px;
  font-weight: 700;
  line-height: 1.35;
  transition: background-color .15s, border-color .15s;
}
.entry-back-button {
  justify-self: start;
  border-color: var(--rail-line);
  color: var(--rail-text);
  background: transparent;
}
.entry-back-button:hover:not(:disabled) { border-color: var(--rail-accent); background: #ffffff0c; }
.entry-back-button:disabled { opacity: .55; cursor: not-allowed; }
.entry-back-button svg, .entry-retry-button svg { flex: 0 0 auto; }
.entry-workspace { min-width: 0; }

.entry-state {
  display: grid;
  min-width: 0;
  min-height: 320px;
  align-content: center;
  justify-items: center;
  gap: 12px;
  padding: 26px 20px;
  border: 1px solid var(--entry-line);
  border-radius: 12px;
  background: var(--entry-paper);
  box-shadow: 0 2px 3px #28221806;
  text-align: center;
  overflow-wrap: anywhere;
}

.entry-state-icon {
  display: grid;
  width: 52px;
  height: 52px;
  place-items: center;
  border: 1px solid #ddc8a2;
  border-radius: 9px;
  color: var(--entry-accent);
  background: #fff0d2;
}
.entry-state[data-entry-state='loading'] .entry-state-icon { border-color: #c3d8e5; color: #31546f; background: #edf4f9; }
.entry-state:is([data-entry-state='error'], [data-entry-state='invalid'], [data-entry-state='missing']) .entry-state-icon {
  border-color: #e7bfb8;
  color: #942e27;
  background: #fff4f0;
}
.entry-state h2 { margin: 0; color: var(--entry-ink); font-size: 19px; }
.entry-state p { max-width: 420px; margin: 5px 0 0; color: var(--entry-muted); font-size: 14px; line-height: 1.6; }
.entry-retry-button { margin-top: 16px; border-color: var(--entry-ink); color: #fff; background: var(--entry-ink); }
.entry-retry-button:hover { background: #3d4037; }
.entry-retry-button:focus-visible { outline: 2px solid var(--entry-accent); outline-offset: 2px; }

@container outbound-entry (max-width: 1080px) {
  .entry-layout { grid-template-columns: minmax(0, 1fr); gap: 10px; }
  .entry-rail {
    --rail-text: var(--entry-ink);
    --rail-muted: var(--entry-muted);
    --rail-line: var(--entry-line);
    --rail-accent: var(--entry-accent);
    --rail-focus: var(--entry-accent);
    position: relative;
    top: auto;
    grid-template-columns: minmax(0, 1fr) auto;
    grid-template-areas: "header back" "steps steps" "note note";
    align-items: center;
    gap: 10px;
    padding: 14px;
    border-color: var(--entry-line);
    background: var(--entry-paper);
    box-shadow: 0 2px 3px #28221806;
  }
  .rail-header { grid-area: header; grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 8px 10px; }
  .entry-rail-mark { width: 37px; height: 37px; }
  .entry-rail-mark svg { width: 20px; height: 20px; }
  .entry-eyebrow { margin: 0 0 2px; }
  .entry-rail h1 { font-size: clamp(21px, 2.4vw, 27px); line-height: 1.2; }
  .entry-rail h1 span { display: inline; }
  .entry-rail-status { justify-self: end; background: #fbf2df; }
  .entry-rail-status.is-loading { color: #31546f; background: #edf4f9; }
  .entry-rail-status:is(.is-error, .is-invalid, .is-missing) { color: #942e27; background: #fff4f0; }
  .entry-rail-status.is-saved { color: #235d41; background: #eaf7ef; }
  .entry-steps { grid-area: steps; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 5px; padding-top: 9px; }
  .entry-steps li { min-height: 36px; padding: 4px 6px; }
  .entry-steps li.is-current { background: #fcf2e0; }
  .entry-steps small { display: none; }
  .rail-note { grid-area: note; padding-top: 0; border: 0; align-items: center; }
  .rail-note p { display: flex; flex-wrap: wrap; column-gap: 8px; }
  .entry-back-button { grid-area: back; }
  .entry-back-button:hover:not(:disabled) { background: #fbf2df; }
}

@container outbound-entry (max-width: 570px) {
  .entry-rail {
    grid-template-areas: "mark title title" "status status back" "steps steps steps";
    grid-template-columns: 37px minmax(0, 1fr) auto;
    gap: 7px 8px;
  }
  .rail-header { display: contents; }
  .entry-rail-mark { grid-area: mark; }
  .rail-title { grid-area: title; min-width: 0; }
  .entry-rail-status { grid-area: status; justify-self: start; }
  .entry-back-button { justify-self: end; min-height: 32px; }
  .entry-steps li { grid-template-columns: 24px minmax(0, 1fr); gap: 4px; padding-inline: 3px; }
  .step-marker { width: 23px; height: 23px; }
  .entry-steps strong { font-size: 12px; }
  .rail-note { display: none; }
}

@media (pointer: coarse) {
  .entry-back-button, .entry-retry-button { min-height: 44px; }
}

@media (prefers-reduced-motion: reduce) {
  .entry-back-button, .entry-retry-button { transition: none; }
}
</style>
