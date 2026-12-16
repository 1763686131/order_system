<template>
  <SettingsPanel :section="section" :badge="optionsCount ? optionsCount + ' 项' : '暂无权限'" :tone="tone" :busy="loading || saving">
    <div v-if="optionsCount" class="sc-stack">
      <p v-if="loading" class="sc-empty">正在读取付款规则…</p>
      <div v-if="canReadRule && saved !== null" class="sc-row sc-card">
        <span class="sc-row-icon"><ReceiptText :size="17" aria-hidden="true" /></span>
        <div class="sc-row-copy">
          <div class="sc-row-title">
            <label for="settings-invoice-rule">供应商见票付款</label>
            <span class="sc-chip" :class="{ 'is-ok': enabled }">{{ enabled ? '已开启' : '已关闭' }}</span>
            <span v-if="!canEditRule" class="sc-chip">只读</span>
          </div>
          <p id="settings-invoice-hint" class="sc-hint">开启后，未开票或有开票差异的应付项需先完成开票，或由有权人员豁免后付款。</p>
        </div>
        <input
          id="settings-invoice-rule" v-model="enabled" class="sc-switch" type="checkbox" role="switch"
          aria-describedby="settings-invoice-hint" :disabled="saving || !canEditRule"
        >
      </div>

      <div v-if="canOpenOutbound" class="sc-row sc-card">
        <span class="sc-row-icon"><Warehouse :size="17" aria-hidden="true" /></span>
        <div class="sc-row-copy">
          <div class="sc-row-title">原材料触屏录入</div>
          <p class="sc-hint">设置默认门店与仓库、可操作的原材料及库存提示。</p>
        </div>
        <RouterLink class="sc-button" :to="{ name: 'admin-inventory-material-outbounds', query: { settings: 'touch' } }">
          前往设置 <ArrowUpRight :size="14" aria-hidden="true" />
        </RouterLink>
      </div>

      <div v-if="canOpenStores" class="sc-row sc-card">
        <span class="sc-row-icon"><Store :size="17" aria-hidden="true" /></span>
        <div class="sc-row-copy">
          <div class="sc-row-title">门店配置</div>
          <p class="sc-hint">维护门店编码和各业务单据的门店配色。</p>
        </div>
        <RouterLink class="sc-button" :to="{ name: 'admin-stores' }">
          管理门店 <ArrowUpRight :size="14" aria-hidden="true" />
        </RouterLink>
      </div>
      <p v-if="error" class="sc-notice is-error" role="alert">{{ error }}</p>
    </div>
    <p v-else class="sc-empty">当前账号没有可管理的业务规则。</p>

    <template #status>
      {{ changed ? '有未保存的业务规则' : notice || '此处只列出系统支持的业务规则' }}
    </template>
    <template #actions>
      <button v-if="canReadRule && saved === null && !loading" class="sc-button" type="button" @click="load">重新读取</button>
      <button v-if="canEditRule && saved !== null" class="sc-button is-primary" type="button" :disabled="!changed || saving" @click="save">
        {{ saving ? '保存中…' : '保存业务规则' }}
      </button>
    </template>
  </SettingsPanel>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ArrowUpRight, ReceiptText, Store, Warehouse } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS as ACCESS } from '@/utils/adminAccess'
import SettingsPanel from './SettingsPanel.vue'

const props = defineProps({ section: { type: Object, required: true } })
const emit = defineEmits(['update-badge'])
const user = useUserStore()
const canReadRule = computed(() => user.hasPerm(ACCESS.FINANCE.SUPPLIER_PAYMENTS))
const canEditRule = computed(() => canReadRule.value && user.hasPerm('admin.finance.supplier_payment.rules'))
const canOpenOutbound = computed(() => user.hasPerm(ACCESS.INVENTORY.MATERIAL_OUTBOUNDS))
const canOpenStores = computed(() => user.hasPerm(ACCESS.SYSTEM.STORES))
const optionsCount = computed(() => Number(canReadRule.value) + Number(canOpenOutbound.value) + Number(canOpenStores.value))
const enabled = ref(false)
const saved = ref(null)
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const notice = ref('')
const changed = computed(() => saved.value !== null && enabled.value !== saved.value)
const tone = computed(() => error.value ? 'error' : changed.value ? 'warn' : notice.value ? 'ok' : '')
const endpoint = '/supplier-finance/rules'

function applyResponse(response) {
  if (typeof response?.paymentRequireInvoice !== 'boolean') throw new Error(response?.message || '付款规则响应无效')
  saved.value = enabled.value = response.paymentRequireInvoice
}

async function load() {
  if (!canReadRule.value || loading.value) return
  loading.value = true
  error.value = ''
  try {
    applyResponse(await request.get(endpoint))
  } catch (failure) {
    error.value = failure?.response?.data?.message || '无法读取见票付款规则，请重试。'
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!canEditRule.value || !changed.value || saving.value) return
  saving.value = true
  notice.value = error.value = ''
  try {
    applyResponse(await request.put(endpoint, { paymentRequireInvoice: enabled.value }))
    notice.value = '业务规则已保存'
  } catch (failure) {
    error.value = failure?.response?.data?.message || '保存见票付款规则失败'
  } finally {
    saving.value = false
  }
}

watch(canReadRule, allowed => { if (allowed) load(); else saved.value = null }, { immediate: true })
watch(optionsCount, value => emit('update-badge', props.section.id, value ? value + ' 项' : ''), { immediate: true })
</script>
