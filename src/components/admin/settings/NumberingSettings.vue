<template>
  <SettingsPanel :section="section" :badge="rules.length ? rules.length + ' 类单据' : ''" :tone="error ? 'error' : ''" :busy="loading || saving">
    <div class="sc-stack">
      <p v-if="loading" class="sc-empty">正在读取单号规则…</p>
      <p v-if="error" class="sc-notice is-error" role="alert">{{ error }}</p>
      <div v-if="error && !loading"><button class="sc-button" type="button" @click="load">重新读取</button></div>
      <div v-if="rules.length" class="sc-card rules-table-wrap">
        <table class="rules-table">
          <thead>
            <tr><th>编号类型</th><th>编号规则</th><th>编号位数</th><th>排列方式</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="rule in rules" :key="rule.type">
              <th scope="row">{{ rule.label }}</th>
              <td><code class="rule-example">{{ patternFor(rule) }}</code></td>
              <td>{{ rule.digits }} 位</td>
              <td><span class="sc-chip">{{ modeLabel(rule.mode) }}</span></td>
              <td><button v-if="canEdit" class="sc-button" type="button" :disabled="saving" @click="editRule(rule)">编辑</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="!loading && !rules.length && !error" class="sc-empty">暂无可配置的单据编号。</p>
    </div>

    <template #status>保存后的规则用于新建单据</template>

    <dialog
      ref="dialog" class="sc-dialog number-rule-dialog" aria-labelledby="number-rule-title"
      @close="onDialogClose" @cancel="saving && $event.preventDefault()"
    >
      <form v-if="editing" :aria-busy="saving" @submit.prevent="saveRule">
        <header class="sc-heading">
          <div class="sc-heading-icon"><Hash :size="22" aria-hidden="true" /></div>
          <div class="sc-heading-copy">
            <h3 id="number-rule-title">编辑{{ editing.label }}编号</h3>
            <p class="sc-hint">调整编号前缀、日期组成和尾号生成方式</p>
          </div>
          <button class="sc-button is-quiet" type="button" aria-label="关闭编号规则" :disabled="saving" @click="dialog.close()"><X :size="17" /></button>
        </header>
        <fieldset class="sc-body sc-stack number-rule-fields" :disabled="saving">
          <label class="number-field">
            <span class="sc-field-label">编号前缀</span>
            <input v-model.trim="draft.prefix" class="sc-field sc-mono" type="text" maxlength="12" autocomplete="off" placeholder="例如：ZG">
          </label>
          <label class="number-field">
            <span class="sc-field-label">编号位数</span>
            <input v-model.number="draft.digits" class="sc-field" type="number" min="1" max="12" step="1">
            <small class="sc-hint">序号不足设定长度时自动补零，超出时保留完整序号。</small>
          </label>
          <fieldset class="number-field">
            <legend class="sc-field-label">日期组成</legend>
            <div class="option-list" role="group" aria-label="编号日期组成">
              <button
                v-for="part in dateOptions" :key="part.value" class="option-button" type="button"
                :aria-pressed="draft.dateParts.includes(part.value)" :disabled="draft.mode === 'daily'"
                @click="toggleDatePart(part.value)"
              >{{ part.label }}<Check v-if="draft.dateParts.includes(part.value)" :size="14" aria-hidden="true" /></button>
            </div>
            <small v-if="draft.mode === 'daily'" class="sc-hint">当天序号需显示完整年月日，确保跨日单号唯一。</small>
          </fieldset>
          <fieldset class="number-field">
            <legend class="sc-field-label">尾号排列方式</legend>
            <div class="mode-options" role="radiogroup" aria-label="尾号排列方式">
              <button
                v-for="mode in modes" :key="mode.value" class="mode-option" type="button" role="radio"
                :aria-checked="draft.mode === mode.value" :class="{ 'is-selected': draft.mode === mode.value }"
                @click="selectMode(mode.value)"
              >
                <span class="mode-title">{{ mode.label }}</span>
                <span class="sc-hint">{{ mode.hint }}</span>
              </button>
            </div>
          </fieldset>
          <div class="preview-card sc-card">
            <span class="sc-hint">编号样例</span>
            <code>{{ preview }}</code>
          </div>
          <p v-if="draftError" class="sc-notice is-error" role="alert">{{ draftError }}</p>
        </fieldset>
        <footer class="sc-footer">
          <div class="sc-actions">
            <button class="sc-button" type="button" :disabled="saving" @click="dialog.close()">取消</button>
            <button class="sc-button is-primary" type="submit" :disabled="saving">
              {{ saving ? '保存中…' : '保存单号规则' }}
            </button>
          </div>
        </footer>
      </form>
    </dialog>
    <Teleport to="body">
      <Transition name="notice">
        <div v-if="notice" class="page-notice notice-success" role="status">
          <CircleCheck :size="19" :stroke-width="1.8" aria-hidden="true" />
          <span>{{ notice }}</span>
        </div>
      </Transition>
    </Teleport>
  </SettingsPanel>
</template>

<script setup>
import { computed, onBeforeUnmount, onDeactivated, onMounted, reactive, ref } from 'vue'
import { Check, CircleCheck, Hash, X } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import SettingsPanel from './SettingsPanel.vue'

defineProps({ section: { type: Object, required: true } })
const user = useUserStore()
const canEdit = computed(() => user.hasPerm('admin.system.settings.numbering.edit'))

const dateOptions = [
  { value: 'year', label: '年' },
  { value: 'month', label: '月' },
  { value: 'day', label: '日' }
]
const modes = [
  { value: 'random', label: '随机编号', hint: '随机生成尾号，并检查重复' },
  { value: 'total', label: '总序号排列', hint: '同类单据共用一个递增序号' },
  { value: 'daily', label: '当天序号排列', hint: '按单据日期分别从头递增' }
]
const rules = ref([])
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const notice = ref('')
const dialog = ref(null)
const editing = ref(null)
const draftError = ref('')
const draft = reactive({ prefix: '', digits: 3, dateParts: [], mode: 'daily' })
const endpoint = '/settings/document-numbers'
let noticeTimer
const preview = computed(() => {
  const now = new Date()
  const dateCode = draft.dateParts.map(part => ({
    year: String(now.getFullYear()).padStart(4, '0'),
    month: String(now.getMonth() + 1).padStart(2, '0'),
    day: String(now.getDate()).padStart(2, '0')
  })[part]).join('')
  const digits = Number.isInteger(draft.digits) && draft.digits > 0 && draft.digits <= 12 ? draft.digits : 3
  const suffix = draft.mode === 'random' ? '5'.repeat(digits) : '1'.padStart(digits, '0')
  return `${String(draft.prefix || '').toUpperCase()}${dateCode}${editing.value?.suffixSeparator || ''}${suffix}`
})

function applyResponse(response) {
  const received = response?.data?.rules
  if (!response?.success || !Array.isArray(received) || !received.length) throw new Error(response?.message || '单号规则响应无效')
  rules.value = received.map(item => ({
    type: item.type, label: item.label, prefix: item.prefix,
    dateParts: [...item.dateParts], digits: item.digits, mode: item.mode,
    suffixSeparator: item.suffixSeparator || ''
  }))
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    applyResponse(await request.get(endpoint))
  } catch (failure) {
    error.value = failure?.response?.data?.message || failure.message || '无法读取单号规则，请重试。'
  } finally {
    loading.value = false
  }
}

function modeLabel(value) {
  return modes.find(mode => mode.value === value)?.label || value
}

function patternFor(rule) {
  const dateCode = rule.dateParts.map(part => ({ year: '{年}', month: '{月}', day: '{日}' })[part]).join('')
  const tail = rule.mode === 'random' ? `{随机${rule.digits}位}` : '0'.repeat(Math.min(rule.digits, 12))
  return `${rule.prefix}${dateCode}${rule.suffixSeparator}${tail}`
}

function editRule(rule) {
  if (!canEdit.value) return
  editing.value = rule
  draft.prefix = rule.prefix
  draft.digits = rule.digits
  draft.dateParts = [...rule.dateParts]
  draft.mode = rule.mode
  draftError.value = ''
  dialog.value.showModal()
}

function onDialogClose() {
  if (!dialog.value?.open) editing.value = null
}

function toggleDatePart(part) {
  if (draft.mode === 'daily') return
  draft.dateParts = dateOptions.map(option => option.value).filter(value =>
    value === part ? !draft.dateParts.includes(value) : draft.dateParts.includes(value)
  )
}

function selectMode(mode) {
  draft.mode = mode
  if (mode === 'daily') draft.dateParts = dateOptions.map(option => option.value)
}

async function saveRule() {
  if (!canEdit.value) return
  if (!editing.value || saving.value) return
  const prefix = String(draft.prefix || '').trim().toUpperCase()
  const digits = Number(draft.digits)
  if (!/^[A-Z]{1,12}$/.test(prefix)) {
    draftError.value = '编号前缀只能填写 1 至 12 位英文字母。'
    return
  }
  if (!Number.isInteger(digits) || digits < 1 || digits > 12) {
    draftError.value = '编号位数必须是 1 至 12 的整数。'
    return
  }
  const rule = { type: editing.value.type, prefix, digits, dateParts: [...draft.dateParts], mode: draft.mode }
  draftError.value = ''
  saving.value = true
  try {
    const response = await request.put(endpoint, { rules: [rule] })
    applyResponse(response)
    if (dialog.value?.open) {
      dialog.value.close()
      clearNotice()
      notice.value = response.message || '单号规则已保存'
      noticeTimer = window.setTimeout(clearNotice, 3000)
    }
  } catch (failure) {
    draftError.value = failure?.response?.data?.message || failure.message || '单号规则保存失败'
  } finally {
    saving.value = false
  }
}

function clearNotice() {
  window.clearTimeout(noticeTimer)
  notice.value = ''
}

onMounted(load)
onDeactivated(() => {
  if (dialog.value?.open) dialog.value.close()
  clearNotice()
})
onBeforeUnmount(clearNotice)
</script>

<style scoped>
.rules-table-wrap { overflow-x: auto; }
.rules-table { width: 100%; border-collapse: collapse; text-align: left; }
.rules-table th, .rules-table td { padding: 11px 13px; border-bottom: 1px solid var(--sc-line); vertical-align: middle; }
.rules-table thead th { color: var(--sc-muted); background: var(--sc-subtle); font-size: 12px; font-weight: 600; white-space: nowrap; }
.rules-table tbody tr:last-child th, .rules-table tbody tr:last-child td { border-bottom: 0; }
.rules-table tbody th { font-weight: 600; white-space: nowrap; }
.rules-table td { color: var(--sc-muted); white-space: nowrap; }
.rule-example { color: var(--sc-accent-text); font-family: ui-monospace, Consolas, monospace; }
.number-rule-dialog { width: min(560px, calc(100% - 24px)); overflow-y: auto; }
.number-rule-dialog form { display: grid; }
.number-rule-fields { min-width: 0; margin: 0; border: 0; }
.number-field { display: grid; gap: 6px; min-width: 0; margin: 0; padding: 0; border: 0; }
.number-field legend { padding: 0; }
.option-list { display: flex; flex-wrap: wrap; gap: 7px; }
.option-button { display: inline-flex; align-items: center; gap: 5px; min-height: 32px; padding: 0 10px; border: 1px solid var(--sc-field-border); border-radius: 7px; color: var(--sc-muted); background: #fff; font: inherit; cursor: pointer; }
.option-button[aria-pressed="true"] { border-color: var(--sc-accent); color: var(--sc-accent-text); background: var(--sc-mint); }
.option-button:disabled { opacity: .72; cursor: not-allowed; }
.mode-options { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.mode-option { display: grid; align-content: start; gap: 4px; min-height: 74px; padding: 10px; border: 1px solid var(--sc-border); border-radius: 9px; background: #fff; color: var(--sc-ink); font: inherit; text-align: left; cursor: pointer; }
.mode-option.is-selected { border-color: var(--sc-accent); background: var(--sc-mint); box-shadow: 0 0 0 1px var(--sc-accent) inset; }
.mode-title { font-weight: 650; }
.mode-option .sc-hint { font-size: 11px; }
.preview-card { display: grid; gap: 5px; padding: 11px 12px; background: var(--sc-subtle); }
.preview-card code { overflow-wrap: anywhere; color: var(--sc-accent-text); font-family: ui-monospace, Consolas, monospace; font-size: 14px; }
.page-notice {
  position: fixed;
  top: 24px;
  left: 50%;
  z-index: 3000;
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  max-width: min(520px, calc(100vw - 32px));
  min-height: 44px;
  padding: 10px 16px;
  border: 1px solid #dfe5ec;
  border-radius: 6px;
  box-sizing: border-box;
  color: #172033;
  background: #fff;
  box-shadow: 0 10px 30px rgb(15 23 42 / 16%);
  transform: translateX(-50%);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.notice-success svg { flex: 0 0 19px; color: #0f9f78; }
.notice-enter-active, .notice-leave-active { transition: opacity .18s ease, transform .18s ease; }
.notice-enter-from, .notice-leave-to { opacity: 0; transform: translate(-50%, -8px); }
@media (max-width: 780px) {
  .page-notice { top: 12px; }
}
@media (prefers-reduced-motion: reduce) {
  .notice-enter-active, .notice-leave-active { transition: none; }
}
@container (max-width: 620px) {
  .mode-options { grid-template-columns: 1fr; }
  .mode-option { min-height: 0; }
  .rules-table th, .rules-table td { padding-inline: 9px; }
}
</style>
