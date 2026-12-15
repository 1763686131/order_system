<template>
  <CustomModal
    :visible="Boolean(action)"
    :title="title"
    message=""
    :z-index="2147482100"
    :confirm-text="busy ? '处理中…' : title"
    :confirm-disabled="busy || (action !== 'approve' && !reason.trim())"
    @cancel="emit('cancel')"
    @confirm="emit('confirm', { reason: reason.trim(), itemId })"
  >
    <template #content>
      <div v-if="action" class="workflow-form">
        <strong>{{ recordNo }}</strong>
        <select v-if="action === 'reject'" v-model="itemId" aria-label="退回明细">
          <option value="">整张单据</option>
          <option v-for="(item, index) in items" :key="index" :value="item.orderItemId || item.inboundItemId">
            第 {{ index + 1 }} 行 · {{ item.goodsName }} {{ item.batchNo }}
          </option>
        </select>
        <template v-else>
          <p v-for="item in outstandingItems" :key="item.orderItemId">
            {{ item.goodsName }} · 应收 {{ item.expectedQty }} · 实收 {{ item.receivedQty }} · 差 {{ item.remaining }}{{ item.unit }}
          </p>
          <p>{{ action === 'request' ? '申请后将暂停补收，等待采购确认。' : action === 'approve' ? '结案后不能再补收。库存与应付按实际收货保留。' : '退回申请后，仓库可继续补充收货。' }}</p>
        </template>
        <textarea v-if="action !== 'approve'" v-model="reason" rows="3" maxlength="300" aria-label="操作原因" placeholder="请填写原因（必填）" />
        <p v-if="error" class="workflow-warning" role="alert">{{ error }}</p>
      </div>
    </template>
  </CustomModal>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import CustomModal from '@/components/CustomModal.vue'

const props = defineProps({
  action: { type: String, required: true },
  recordNo: String,
  items: { type: Array, required: true },
  busy: Boolean,
  error: String
})
const emit = defineEmits(['cancel', 'confirm'])
const titles = { reject: '退回修改', request: '申请短收结案', approve: '确认短收结案', decline: '退回并继续收货' }
const title = computed(() => titles[props.action] || '')
const quantity = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 4 })
const outstandingItems = computed(() => props.items
  .filter(item => item.remainingQty > 0.0000001)
  .map(item => ({ ...item, remaining: quantity.format(item.remainingQty) })))
const reason = ref('')
const itemId = ref('')
watch(() => props.action, () => {
  reason.value = ''
  itemId.value = ''
})
</script>

<style scoped>
.workflow-form { display: grid; gap: 8px; max-height: 54vh; overflow-y: auto; text-align: left; }
.workflow-form p { margin: 4px 0; line-height: 1.6; overflow-wrap: anywhere; }
.workflow-form textarea, .workflow-form select { box-sizing: border-box; width: 100%; min-width: 0; padding: 8px; border: 1px solid #d4dde3; border-radius: 6px; font: inherit; }
.workflow-warning { color: #b94020; }
</style>
