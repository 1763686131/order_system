<template>
  <SettingsPanel :section="section" :badge="optionsCount ? optionsCount + ' 项' : '暂无权限'" :tone="tone" :busy="loading || saving">
    <div v-if="optionsCount" class="sc-stack">
      <div v-if="canManagePersonnel" class="sc-card">
        <div class="sc-row">
          <span class="sc-row-icon"><Users :size="17" aria-hidden="true" /></span>
          <div class="sc-row-copy">
            <div class="sc-row-title">单据人员部门绑定</div>
            <p id="settings-personnel-hint" class="sc-hint">销售业务员和采购人可分别绑定部门。不绑定时显示全部员工，保存后下次打开单据生效。</p>
          </div>
        </div>
        <div v-if="savedPersonnel" class="sc-grid personnel-fields">
          <div v-for="field in personnelFields" :key="field.key" class="personnel-field">
            <label :id="`${field.id}-label`" :for="field.id" class="sc-field-label">{{ field.label }}</label>
            <DepartmentSelect
              :id="field.id" v-model="personnel[field.key]"
              :label="field.label" :departments="departments" described-by="settings-personnel-hint" :disabled="saving || !canEditPersonnel"
            />
          </div>
        </div>
        <p v-else-if="loadingPersonnel" class="sc-hint personnel-fields">正在读取部门绑定…</p>
      </div>

      <p v-if="loadingInvoice" class="sc-empty">正在读取付款规则…</p>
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
      <p v-if="personnelError" class="sc-notice is-error" role="alert">{{ personnelError }}</p>
      <p v-if="invoiceError" class="sc-notice is-error" role="alert">{{ invoiceError }}</p>
    </div>
    <p v-else class="sc-empty">当前账号没有可管理的业务规则。</p>

    <template #status>
      {{ changed ? '有未保存的业务规则' : notice || '此处只列出系统支持的业务规则' }}
    </template>
    <template #actions>
      <button v-if="retryPersonnel || retryInvoice" class="sc-button" type="button" :disabled="saving" @click="retryLoad">重新读取</button>
      <button v-if="(canEditPersonnel && savedPersonnel) || (canEditRule && saved !== null)" class="sc-button is-primary" type="button" :disabled="!changed || saving" @click="save">
        {{ saving ? '保存中…' : '保存业务规则' }}
      </button>
    </template>
  </SettingsPanel>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ArrowUpRight, ReceiptText, Store, Users, Warehouse } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS as ACCESS } from '@/utils/adminAccess'
import SettingsPanel from './SettingsPanel.vue'
import DepartmentSelect from './DepartmentSelect.vue'

const props = defineProps({ section: { type: Object, required: true } })
const emit = defineEmits(['update-badge'])
const user = useUserStore()
const canManagePersonnel = computed(() => user.hasPerm(ACCESS.SYSTEM.SETTINGS))
const canEditPersonnel = computed(() => canManagePersonnel.value && user.hasPerm('admin.system.settings.personnel.edit'))
const canReadRule = computed(() => user.hasPerm(ACCESS.FINANCE.SUPPLIER_PAYMENTS))
const canEditRule = computed(() => canReadRule.value && user.hasPerm('admin.finance.supplier_payment.rules'))
const canOpenOutbound = computed(() => user.hasPerm(ACCESS.INVENTORY.MATERIAL_OUTBOUNDS))
const canOpenStores = computed(() => user.hasPerm(ACCESS.SYSTEM.STORES))
const optionsCount = computed(() => Number(canManagePersonnel.value) + Number(canReadRule.value) + Number(canOpenOutbound.value) + Number(canOpenStores.value))
const enabled = ref(false)
const saved = ref(null)
const personnelFields = [
  { key: 'salesDepartmentId', id: 'settings-personnel-sales', label: '销售订单业务员' },
  { key: 'purchaseDepartmentId', id: 'settings-personnel-purchase', label: '采购订单采购人' }
]
const personnel = ref({})
const savedPersonnel = ref(null)
const departments = ref([])
const loadingInvoice = ref(false)
const loadingPersonnel = ref(false)
const loading = computed(() => loadingInvoice.value || loadingPersonnel.value)
const saving = ref(false)
const personnelError = ref('')
const invoiceError = ref('')
const notice = ref('')
const invoiceChanged = computed(() => canEditRule.value && saved.value !== null && enabled.value !== saved.value)
const personnelUpdates = computed(() => {
  if (!canEditPersonnel.value || !savedPersonnel.value) return {}
  return Object.fromEntries(personnelFields.map(({ key }) => [key, personnel.value[key]])
    .filter(([key, value]) => value !== savedPersonnel.value[key]))
})
const changed = computed(() => invoiceChanged.value || Object.keys(personnelUpdates.value).length > 0)
const tone = computed(() => personnelError.value || invoiceError.value ? 'error' : changed.value ? 'warn' : notice.value ? 'ok' : '')
const retryPersonnel = computed(() => canManagePersonnel.value && !savedPersonnel.value && !loadingPersonnel.value)
const retryInvoice = computed(() => canReadRule.value && saved.value === null && !loadingInvoice.value)
const invoiceEndpoint = '/supplier-finance/rules'
const personnelEndpoint = '/settings/document-personnel'

function applyInvoice(response) {
  if (typeof response?.paymentRequireInvoice !== 'boolean') throw new Error(response?.message || '付款规则响应无效')
  saved.value = enabled.value = response.paymentRequireInvoice
}

function applyPersonnel(response) {
  const data = response?.data
  if (!response?.success || !Array.isArray(data?.departments)) throw new Error(response?.message || '部门绑定响应无效')
  departments.value = data.departments
  savedPersonnel.value = Object.fromEntries(personnelFields.map(({ key }) => [key, data[key] ?? null]))
  personnel.value = { ...savedPersonnel.value }
}

async function loadInvoice() {
  if (!canReadRule.value || loadingInvoice.value) return
  loadingInvoice.value = true
  invoiceError.value = ''
  try {
    applyInvoice(await request.get(invoiceEndpoint))
  } catch (failure) {
    invoiceError.value = failure?.response?.data?.message || '无法读取见票付款规则，请重试。'
  } finally {
    loadingInvoice.value = false
  }
}

async function loadPersonnel() {
  if (!canManagePersonnel.value || loadingPersonnel.value) return
  loadingPersonnel.value = true
  personnelError.value = ''
  try {
    applyPersonnel(await request.get(personnelEndpoint))
  } catch (failure) {
    personnelError.value = failure?.response?.data?.message || '无法读取部门绑定，请重试。'
  } finally {
    loadingPersonnel.value = false
  }
}

function retryLoad() {
  if (retryInvoice.value) loadInvoice()
  if (retryPersonnel.value) loadPersonnel()
}

async function save() {
  if (!changed.value || saving.value) return
  saving.value = true
  notice.value = ''
  try {
    const updates = personnelUpdates.value
    if (Object.keys(updates).length) {
      personnelError.value = ''
      try {
        const response = await request.put(personnelEndpoint, updates)
        applyPersonnel(response)
        notice.value = response.message || '部门绑定已保存'
      } catch (failure) {
        personnelError.value = failure?.response?.data?.message || failure.message || '保存部门绑定失败'
      }
    }
    if (invoiceChanged.value) {
      invoiceError.value = ''
      try {
        applyInvoice(await request.put(invoiceEndpoint, { paymentRequireInvoice: enabled.value }))
        notice.value = '业务规则已保存'
      } catch (failure) {
        invoiceError.value = failure?.response?.data?.message || '保存见票付款规则失败'
      }
    }
  } finally {
    saving.value = false
  }
}

watch(canManagePersonnel, allowed => { if (allowed) loadPersonnel(); else savedPersonnel.value = null }, { immediate: true })
watch(canReadRule, allowed => { if (allowed) loadInvoice(); else saved.value = null }, { immediate: true })
watch(optionsCount, value => emit('update-badge', props.section.id, value ? value + ' 项' : ''), { immediate: true })
</script>

<style scoped>
.personnel-fields { padding: 0 18px 16px; }
.personnel-field { min-width: 0; }
@container (max-width: 490px) { .personnel-fields { padding: 0 12px 12px; } }
</style>
