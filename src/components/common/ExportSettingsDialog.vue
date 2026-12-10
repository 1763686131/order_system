<template>
  <TableColumnOrderDialog
    :visible="dialogVisible"
    :columns="orderedColumns"
    :default-columns="columns"
    :hidden-keys="draftSettings.hiddenKeys"
    :title="title"
    @update:visible="handleDialogVisibility"
  >
    <template v-if="$slots['template-selector']" #before-list>
      <slot
        name="template-selector"
        :template-id="draftSettings.templateId"
        :templates="availableTemplates"
        :disabled="isBusy"
        :select-template="selectTemplate"
      />
    </template>

    <template #after-list>
      <p v-if="errorMessage" class="export-settings-error" role="alert">{{ errorMessage }}</p>
      <slot name="options" :settings="draftSettings" />
    </template>

    <template #footer="{ columns: draftColumns, hiddenKeys, close, resetDraft }">
      <button
        class="column-order-button column-order-reset"
        type="button"
        :disabled="isBusy"
        @click="resetSettings(resetDraft)"
      >
        <RotateCcw aria-hidden="true" />
        恢复默认
      </button>
      <span class="export-settings-note" role="status">配置按当前账号保存，可在其它设备使用</span>
      <button class="column-order-button" type="button" :disabled="isBusy" @click="close">取消</button>
      <button
        class="column-order-button export-settings-run"
        type="button"
        :disabled="isBusy"
        @click="emitExport(draftColumns, hiddenKeys)"
      >
        <Download aria-hidden="true" />
        {{ exporting ? '正在导出…' : '立即导出' }}
      </button>
      <button
        class="column-order-button column-order-apply"
        type="button"
        :disabled="isBusy"
        @click="saveSettings(draftColumns, hiddenKeys)"
      >
        {{ saving ? '正在保存…' : '保存设置' }}
      </button>
    </template>
  </TableColumnOrderDialog>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { Download, RotateCcw } from '@lucide/vue'
import request from '@/api/request'
import { normalizeColumnOrder, normalizeHiddenColumnKeys } from '@/composables/useTableColumnOrder'
import TableColumnOrderDialog from '@/components/common/TableColumnOrderDialog.vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  scope: { type: String, required: true },
  settingsUrl: { type: String, default: '' },
  title: { type: String, default: '导出字段设置' },
  columns: { type: Array, required: true },
  defaultSettings: { type: Object, default: () => ({}) },
  exporting: { type: Boolean, default: false }
})
const emit = defineEmits(['update:modelValue', 'export', 'saved'])

const dialogVisible = ref(false)
const loadingSettings = ref(false)
const saving = ref(false)
const errorMessage = ref('')
const draftSettings = ref({ columnOrder: [], hiddenKeys: [] })
const availableTemplates = ref([])
let loadToken = 0

const endpoint = computed(() => props.settingsUrl || `/export-settings/${props.scope}`)
const isBusy = computed(() => loadingSettings.value || saving.value || props.exporting)
const orderedColumns = computed(() => normalizeColumnOrder(props.columns, draftSettings.value.columnOrder))

const normalizeSettings = settings => {
  const source = settings && typeof settings === 'object' ? settings : {}
  const columns = normalizeColumnOrder(props.columns, source.columnOrder)
  return {
    ...props.defaultSettings,
    ...source,
    columnOrder: columns.map(column => column.key),
    hiddenKeys: normalizeHiddenColumnKeys(columns, source.hiddenKeys)
  }
}

const settingsFor = (columns, hiddenKeys) => normalizeSettings({
  ...draftSettings.value,
  columnOrder: columns.map(column => column.key),
  hiddenKeys
})

const handleDialogVisibility = visible => {
  dialogVisible.value = visible
  if (!visible) emit('update:modelValue', false)
}

const open = async () => {
  const token = ++loadToken
  loadingSettings.value = true
  errorMessage.value = ''
  availableTemplates.value = []
  draftSettings.value = normalizeSettings(props.defaultSettings)
  try {
    const response = await request.get(endpoint.value)
    if (token === loadToken) {
      availableTemplates.value = Array.isArray(response?.templates) ? response.templates : []
      draftSettings.value = normalizeSettings(response?.settings)
    }
  } catch (error) {
    if (token === loadToken) {
      errorMessage.value = error?.response?.data?.error || error?.response?.data?.message || '读取导出设置失败，当前使用默认设置'
    }
  } finally {
    if (token === loadToken && props.modelValue) {
      loadingSettings.value = false
      dialogVisible.value = true
    }
  }
}

const selectTemplate = templateId => {
  if (isBusy.value) return
  const selectedId = templateId === '' ? null : Number(templateId)
  const template = availableTemplates.value.find(entry => entry.id === selectedId)
  const columns = template || props.defaultSettings
  const fallbackOrder = Array.isArray(columns.columnOrder)
    ? columns.columnOrder
    : props.columns.map(column => column.key)
  draftSettings.value = normalizeSettings({
    ...draftSettings.value,
    templateId: template?.id ?? null,
    templateLayout: template?.layout ?? null,
    columnOrder: fallbackOrder,
    hiddenKeys: columns.hiddenKeys || []
  })
}

const saveSettings = async (columns, hiddenKeys) => {
  if (isBusy.value) return
  saving.value = true
  errorMessage.value = ''
  const settings = settingsFor(columns, hiddenKeys)
  try {
    const response = await request.put(endpoint.value, { settings })
    draftSettings.value = normalizeSettings(response?.settings || settings)
    emit('saved', draftSettings.value)
    dialogVisible.value = false
    emit('update:modelValue', false)
  } catch (error) {
    errorMessage.value = error?.response?.data?.error || error?.response?.data?.message || '保存导出设置失败'
  } finally {
    saving.value = false
  }
}

const emitExport = (columns, hiddenKeys) => {
  if (isBusy.value) return
  emit('export', settingsFor(columns, hiddenKeys))
}

const resetSettings = resetDraft => {
  if (isBusy.value) return
  resetDraft()
  draftSettings.value = normalizeSettings(props.defaultSettings)
  errorMessage.value = ''
}

watch(() => props.modelValue, visible => {
  if (visible) open()
  else {
    loadToken += 1
    dialogVisible.value = false
    loadingSettings.value = false
  }
})
</script>

<style scoped>
.export-settings-error {
  margin: 0 18px 10px;
  padding: 8px 10px;
  color: #9a3412;
  background: #fff7ed;
  border: 1px solid #fed7aa;
  border-radius: 4px;
  line-height: 1.4;
}

.export-settings-note {
  align-self: center;
  margin-right: auto;
  color: #8792a2;
  font-size: 11px;
}

.export-settings-run {
  color: #08745a !important;
  border-color: #a9e5d2 !important;
}

.export-settings-run:hover:not(:disabled) {
  background: #e9f8f3 !important;
}

.export-settings-run svg {
  width: 16px;
  height: 16px;
}

@media (max-width: 560px) {
  .export-settings-note {
    order: 5;
    flex: 1 0 100%;
  }
}
</style>
