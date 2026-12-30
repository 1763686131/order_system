<template>
  <dialog ref="panel" class="production-action-dialog" :aria-labelledby="`${id}-title`" :aria-describedby="`${id}-description`"
    @cancel.prevent="close" @keydown.esc.stop>
    <form class="action-form" @submit.prevent="submit">
      <header class="action-header">
        <h2 :id="`${id}-title`" ref="heading" tabindex="-1">{{ headingText }}</h2>
        <p>{{ documentNo }}</p>
      </header>
      <div class="action-body">
        <p :id="`${id}-description`">{{ description }}</p>
        <div v-if="stage === 'force'" class="shortage-region" role="region" aria-label="冲销后出现负数的批次" tabindex="0">
          <table>
            <thead><tr><th scope="col">商品 / 原批次</th><th scope="col">当前余额</th><th scope="col">冲销后</th></tr></thead>
            <tbody>
              <tr v-for="(item, index) in shortages" :key="index">
                <td>
                  <strong>{{ item.productName || `商品 ${item.productId}` }}</strong>
                  <span>{{ item.warehouseName || `仓库 ${item.warehouseId}` }} · 批次 {{ item.batchNo || '—' }}</span>
                  <span v-if="item.binCode || item.variantId">{{ [item.binCode && `货位 ${item.binCode}`, item.variantId && (item.variantName || `属性 ${item.variantId}`)].filter(Boolean).join(' · ') }}</span>
                </td>
                <td>{{ formatProductionInboundQuantity(item.availableQuantity) }}</td>
                <td class="negative-quantity">{{ formatProductionInboundQuantity(item.resultingQuantity) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <label v-if="needsReason" class="reason-field">
          <span>{{ stage === 'return' ? '退回原因' : '冲销原因' }} <em>*</em></span>
          <textarea ref="reasonInput" v-model="reason" rows="3" maxlength="500" required :disabled="busy"
            :aria-invalid="Boolean(reasonError)" :aria-describedby="reasonError ? `${id}-reason-error` : undefined" @input="reasonError = ''" />
          <small v-if="reasonError" :id="`${id}-reason-error`" class="action-error" role="alert">{{ reasonError }}</small>
        </label>
        <label v-if="stage === 'force'" class="acknowledgement">
          <input v-model="acknowledged" type="checkbox" required :disabled="busy" />
          <span>我已核对以上仓库、批次和预计余额，确认继续冲销。</span>
        </label>
        <p v-if="error" class="action-error" role="alert">{{ error }}</p>
      </div>
      <footer class="action-footer">
        <button ref="cancelButton" type="button" class="action-button" :disabled="busy" @click="close">取消</button>
        <button type="submit" class="action-button" :class="stage === 'reverse' || stage === 'force' ? 'action-danger' : 'action-primary'"
          :disabled="busy">{{ busy ? '处理中…' : confirmText }}</button>
      </footer>
    </form>
  </dialog>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { formatProductionInboundQuantity } from '@/utils/productionInboundWorkflow'

const props = defineProps({
  documentNo: { type: String, required: true },
  stage: { type: String, required: true },
  zeroProduction: Boolean,
  shortages: { type: Array, default: () => [] },
  busy: Boolean,
  error: { type: String, default: '' },
})
const emit = defineEmits(['cancel', 'confirm'])
const id = `production-action-${Math.random().toString(36).slice(2)}`
const panel = ref(null)
const heading = ref(null)
const cancelButton = ref(null)
const reasonInput = ref(null)
const reason = ref('')
const acknowledged = ref(false)
const reasonError = ref('')
const needsReason = computed(() => props.stage === 'return' || props.stage === 'force')
const headingText = computed(() => ({
  return: '退回补齐',
  withdraw: '撤回审核提交',
  reverse: '反审核成品入库单',
  force: '确认负库存冲销',
})[props.stage])
const description = computed(() => ({
  return: '退回后保留本单已填内容，由有权限的同事继续补齐。不影响库存。',
  withdraw: '撤回后恢复为待补齐，保留已填内容。不影响库存。',
  reverse: props.zeroProduction
    ? '撤回零入库的审核结论，不改变库存。原单恢复为待补齐。'
    : '系统将冲回本单增加的成品库存，保留原流水。原单恢复为待补齐，原料出库不变。',
  force: '以下批次的库存冲销后将为负数。销售预占不会被挪用。请核对并填写原因。',
})[props.stage])
const confirmText = computed(() => ({
  return: '确认退回', withdraw: '确认撤回', reverse: '确认反审核', force: '确认强制冲销',
})[props.stage])
function close() {
  if (!props.busy) emit('cancel')
}

function submit() {
  if (props.busy) return
  if (needsReason.value && !reason.value.trim()) {
    reasonError.value = '请填写原因'
    reasonInput.value?.focus()
    return
  }
  if (props.stage === 'force' && !acknowledged.value) return
  emit('confirm', reason.value.trim())
}

watch([() => props.stage, () => props.shortages], () => {
  if (props.stage !== 'force') return
  acknowledged.value = false
  void nextTick(() => heading.value?.focus())
})

onMounted(() => {
  panel.value.showModal()
  if (props.stage === 'return') reasonInput.value?.focus()
  else cancelButton.value?.focus()
})
onBeforeUnmount(() => panel.value?.close())
</script>

<style scoped>
.production-action-dialog {
  width: min(560px, calc(100% - 28px)); max-height: calc(100dvh - 28px); box-sizing: border-box;
  margin: auto; padding: 0; border: 1px solid #dce6e8; border-radius: 9px; color: #172a38; background: #fff;
  box-shadow: 0 16px 50px #13223338;
}
.production-action-dialog::backdrop { background: #13223373; }
.action-form { display: flex; max-height: calc(100dvh - 30px); flex-direction: column; }
.action-header { padding: 12px 16px 9px; border-bottom: 1px solid #e2ebee; }
.action-header h2 { margin: 0 0 4px; font-size: 16px; }
.action-header p { margin: 0; color: #526372; font-size: 13px; overflow-wrap: anywhere; }
.action-body { display: grid; min-height: 0; gap: 12px; overflow-y: auto; padding: 14px 16px; font-size: 14px; }
.action-body p { margin: 0; line-height: 1.55; }
.action-footer { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; padding: 10px 16px; border-top: 1px solid #e2ebee; }
.action-button { min-height: 36px; padding: 0 12px; border: 1px solid #cbd9dd; border-radius: 5px; color: #283e49; background: #fff; cursor: pointer; font: inherit; font-size: 13px; font-weight: 600; }
.action-button:hover:not(:disabled) { background: #f3f7f8; }
.action-button:disabled { opacity: .5; cursor: wait; }
.action-primary, .action-primary:hover:not(:disabled) { border-color: #086c54; color: #fff; background: #086c54; }
.action-danger, .action-danger:hover:not(:disabled) { border-color: #a92f25; color: #fff; background: #a92f25; }
.action-primary:hover:not(:disabled), .action-danger:hover:not(:disabled) { filter: brightness(.92); }
.action-form :is(button, textarea, input, .shortage-region):focus-visible { outline: 2px solid #08765a; outline-offset: 2px; }
.reason-field { display: grid; gap: 5px; font-weight: 600; }
.reason-field em, .action-error, .negative-quantity { color: #a72e24; font-style: normal; }
.reason-field textarea { width: 100%; min-height: 70px; box-sizing: border-box; padding: 7px; border: 1px solid #cbd9dd; border-radius: 5px; font: inherit; font-weight: 400; resize: vertical; }
.acknowledgement { display: flex; gap: 8px; align-items: flex-start; cursor: pointer; }
.acknowledgement input { margin-top: 4px; accent-color: #08765a; }
.shortage-region { overflow: auto; border: 1px solid #e2ebee; border-radius: 5px; }
.shortage-region table { width: 100%; border-collapse: collapse; font-size: 13px; }
.shortage-region :is(th, td) { padding: 6px 9px; border-bottom: 1px solid #e2ebee; text-align: right; font-variant-numeric: tabular-nums; }
.shortage-region :is(th, td):first-child { text-align: left; overflow-wrap: anywhere; }
.shortage-region th { color: #314855; background: #f2f6f7; }
.shortage-region span { display: block; color: #526372; font-size: 12px; }
.shortage-region tbody tr:last-child td { border-bottom: 0; }
.negative-quantity { font-weight: 700; }
@media (pointer: coarse) {
  .action-button { min-height: 44px; }
  .reason-field textarea { font-size: 16px; }
}
</style>
