<template>
  <InventoryDocumentEditor
    kind="outbound"
    :title="isCreate ? '新建出库单' : '编辑出库单'"
    :title-id="titleId"
    status="draft"
    status-label="草稿 · 待审核"
    :busy="saving || optionsLoading"
    :close-disabled="saving"
    close-label="关闭出库单"
    detail-label="原材料出库明细"
    :detail-min-width="showAttributeColumn ? 1020 : 900"
    @close="requestClose"
    @submit="submitChanges"
  >
    <template #fields>
      <div class="field-stack">
        <label class="form-field" :class="{ invalid: errors.storeId }">
          <span>门店 <em>*</em></span>
          <select v-model="form.storeId" aria-label="门店" :aria-invalid="Boolean(errors.storeId)"
            :aria-describedby="errors.storeId ? 'outbound-store-error' : undefined"
            :disabled="optionsDisabled || storeLocked || selectedStoreUnavailable"
            :title="storeLocked ? '已生成过关联成品单，不能变更来源门店' : undefined" @change="syncStore">
            <option value="">请选择门店</option>
            <option v-if="selectedStoreUnavailable" :value="form.storeId" disabled>{{ storeName }}（当前单据门店）</option>
            <option v-for="store in availableStores" :key="store.id" :value="String(store.id)">{{ store.name }}</option>
          </select>
        </label>
        <small v-if="errors.storeId" id="outbound-store-error" class="field-error">{{ errors.storeId }}</small>
      </div>
      <div class="field-stack">
        <label class="form-field" :class="{ invalid: errors.warehouseId }">
          <span>出库仓库 <em>*</em></span>
          <select v-model="form.warehouseId" aria-label="出库仓库" :aria-invalid="Boolean(errors.warehouseId)"
            :aria-describedby="errors.warehouseId ? 'outbound-warehouse-error' : undefined"
            :disabled="optionsDisabled" @change="errors.warehouseId = ''">
            <option value="">请选择仓库</option>
            <option v-if="selectedWarehouseUnavailable" :value="form.warehouseId" disabled>{{ warehouseName }}（当前单据仓库）</option>
            <option v-for="warehouse in availableWarehouses" :key="warehouse.id" :value="String(warehouse.id)">{{ warehouse.name }}</option>
          </select>
        </label>
        <small v-if="errors.warehouseId" id="outbound-warehouse-error" class="field-error">{{ errors.warehouseId }}</small>
      </div>
      <div class="field-stack">
        <label class="form-field" :class="{ invalid: errors.documentDate }">
          <span>单据日期 <em>*</em></span>
          <input v-model="form.documentDate" type="date" aria-label="单据日期" :aria-invalid="Boolean(errors.documentDate)"
            :aria-describedby="errors.documentDate ? 'outbound-date-error' : undefined" :disabled="fieldsDisabled"
            @input="errors.documentDate = ''" />
        </label>
        <small v-if="errors.documentDate" id="outbound-date-error" class="field-error">{{ errors.documentDate }}</small>
      </div>
      <label class="form-field"><span>出库单号</span><input :value="record?.documentNo || ''" placeholder="保存后自动生成" readonly /></label>
      <label class="form-field"><span>单据来源</span><input :value="sourceLabel" readonly /></label>
      <div v-if="isTouchDraft" class="form-field">
        <span>触屏原材料</span>
        <button type="button" class="product-trigger" :class="{ 'has-product': rows[0]?.productId }" aria-label="触屏原材料"
          :aria-expanded="activePickerKey === sourcePickerKey" aria-haspopup="dialog"
          :aria-controls="activePickerKey === sourcePickerKey ? pickerId : undefined" :disabled="optionsDisabled"
          @click="openPicker(rows[0], $event, sourcePickerKey)" @keydown.down.prevent="openPicker(rows[0], $event, sourcePickerKey)">
          <span class="cell-text">{{ rows[0]?.productName || '选择原材料' }}</span>
          <Search :size="13" aria-hidden="true" />
        </button>
      </div>
    </template>

    <template #notice>
      <p v-if="optionsLoading" class="stock-in-notice" role="status">正在加载门店、仓库、原材料和库存…</p>
      <p v-else-if="optionsError" class="stock-in-notice notice-error" role="alert">
        {{ optionsError }} <button type="button" class="btn retry-options" @click="loadOptions">重新加载</button>
      </p>
      <p v-else class="stock-in-notice">审核通过后才扣减库存；是否生成成品单由审核时选择。</p>
      <p v-if="formError" class="stock-in-notice notice-error" role="alert">{{ formError }}</p>
    </template>

    <template #detail>
      <colgroup>
        <col style="width: 46px" /><col style="width: 72px" /><col style="width: 17%" /><col style="width: 11%" />
        <col v-if="showAttributeColumn" style="width: 10%" /><col style="width: 64px" /><col style="width: 11%" />
        <col style="width: 105px" /><col style="width: 110px" /><col />
      </colgroup>
      <thead>
        <tr>
          <th scope="col" class="center">序号</th><th scope="col" class="center">操作</th>
          <th scope="col">原材料信息 <em>*</em></th><th scope="col">型号编码</th>
          <th v-if="showAttributeColumn" scope="col">属性规格</th><th scope="col">单位</th><th scope="col">出库仓库</th>
          <th scope="col" class="numeric">仓库原料库存</th><th scope="col" class="numeric">出库数量 <em>*</em></th>
          <th scope="col">行备注</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, index) in rows" :key="row.key"
          :class="{ 'row-invalid': rowErrors[row.key], 'row-pristine': !rowHasContent(row) }">
          <td class="center row-index">{{ index + 1 }}</td>
          <td class="center">
            <InventoryDocumentRowActions :index="index" :disabled="optionsDisabled" @insert="addRow(index)" @remove="removeRow(index)" />
          </td>
          <td>
            <button type="button" class="product-trigger" :class="{ 'has-product': row.productId }"
              :data-outbound-product-key="row.key" :title="row.productName || undefined"
              :aria-label="`第 ${index + 1} 行选择原材料${row.productName ? `（${row.productName}）` : ''}`"
              :aria-expanded="activePickerKey === row.key" aria-haspopup="dialog"
              :aria-controls="activePickerKey === row.key ? pickerId : undefined"
              :aria-describedby="rowErrors[row.key]?.productId ? `${row.key}-product-error` : undefined"
              :disabled="optionsDisabled" @click="openPicker(row, $event)" @keydown.down.prevent="openPicker(row, $event)">
              <span class="cell-text">{{ row.productName || '选择原材料' }}</span>
              <Search :size="13" aria-hidden="true" />
            </button>
            <small v-if="row.productCode" class="row-code cell-text" :title="row.productCode">{{ row.productCode }}</small>
            <small v-if="rowErrors[row.key]?.productId" :id="`${row.key}-product-error`" class="row-error" role="alert">{{ rowErrors[row.key].productId }}</small>
          </td>
          <td><span class="cell-text" :title="row.specification">{{ row.specification }}</span></td>
          <td v-if="showAttributeColumn">
            <select v-if="variantsForRow(row).length" v-model="row.variantId" :disabled="optionsDisabled"
              :aria-label="`第 ${index + 1} 行原材料属性`" :aria-required="variantRequired(row)"
              :aria-invalid="Boolean(rowErrors[row.key]?.variantId)" :class="{ invalid: rowErrors[row.key]?.variantId }"
              :aria-describedby="rowErrors[row.key]?.variantId ? `${row.key}-variant-error` : undefined" @change="selectVariant(row)">
              <option value="">{{ variantRequired(row) ? '请选择属性' : '无' }}</option>
              <option v-for="variant in variantsForRow(row)" :key="variant.id" :value="String(variant.id)">
                {{ variant.name }}{{ variant.enabled === false ? '（已停用）' : '' }}
              </option>
            </select>
            <span v-else-if="row.productId" class="cell-text" :title="row.variantName">{{ row.variantName || '无' }}</span>
            <small v-if="rowErrors[row.key]?.variantId" :id="`${row.key}-variant-error`" class="row-error" role="alert">{{ rowErrors[row.key].variantId }}</small>
          </td>
          <td><span class="cell-text" :title="row.unit">{{ row.unit }}</span></td>
          <td><span v-if="row.productId && form.warehouseId" class="cell-text" :title="warehouseName">{{ warehouseName }}</span></td>
          <td class="numeric">{{ row.productId ? (optionsLoading || optionsError || !form.warehouseId || !form.storeId ? '—' : formatQuantity(stockFor(row))) : '' }}</td>
          <td class="numeric quantity-cell">
            <input v-model="row.quantity" type="number" min="0" step="0.0001" inputmode="decimal"
              :placeholder="row.productId ? '填数量' : ''" :data-outbound-quantity-key="row.key"
              :aria-label="`第 ${index + 1} 行出库数量`" :aria-invalid="Boolean(rowErrors[row.key]?.quantity)"
              :aria-describedby="rowErrors[row.key]?.quantity ? `${row.key}-quantity-error` : undefined"
              :class="{ invalid: rowErrors[row.key]?.quantity }" :disabled="optionsDisabled" @input="clearRowError(row, 'quantity')" />
            <small v-if="rowErrors[row.key]?.quantity" :id="`${row.key}-quantity-error`" class="row-error" role="alert">{{ rowErrors[row.key].quantity }}</small>
          </td>
          <td><input v-model.trim="row.remark" type="text" maxlength="200" :aria-label="`第 ${index + 1} 行原材料行备注`"
            :title="row.remark" :placeholder="row.productId ? '选填' : ''" :disabled="optionsDisabled" /></td>
        </tr>
      </tbody>
      <tfoot>
        <tr>
          <th scope="row" :colspan="7 + Number(showAttributeColumn)">合计 <small>已录入 {{ enteredRowCount }} 行</small></th>
          <td class="numeric">{{ formatQuantity(totalQuantity) }}</td><td></td>
        </tr>
      </tfoot>
    </template>

    <template #footer-fields>
      <label class="form-field clerk-field"><span>制单人</span><input :value="createdBy" readonly /></label>
      <label v-if="!isCreate" class="form-field"><span>制单时间</span><input :value="record?.createdAt || '—'" readonly /></label>
      <label v-if="!isCreate" class="form-field"><span>修改人</span><input :value="operatorName" readonly /></label>
      <div v-if="isTouchDraft" class="field-stack">
        <label class="form-field" :class="{ invalid: errors.producedQuantity }">
          <span>触屏成品数量（kg） <em>*</em></span>
          <input v-model="form.producedQuantity" type="number" step="any" inputmode="decimal" placeholder="必填"
            aria-label="成品数量（kg）" aria-required="true" :aria-invalid="Boolean(errors.producedQuantity)"
            :aria-describedby="errors.producedQuantity ? 'outbound-produced-error' : undefined" :disabled="fieldsDisabled"
            @input="errors.producedQuantity = ''" />
        </label>
        <small v-if="errors.producedQuantity" id="outbound-produced-error" class="field-error">{{ errors.producedQuantity }}</small>
      </div>
      <label class="form-field remark-field"><span>单据备注</span><input v-model.trim="form.remark" type="text" maxlength="200"
        placeholder="可选填" :disabled="fieldsDisabled" /></label>
    </template>

    <template #actions>
      <button type="button" class="btn" :disabled="saving" @click="requestClose">{{ isCreate ? '取消录入' : '取消修改' }}</button>
      <button v-if="canSave" type="submit" class="btn primary" :disabled="optionsDisabled">
        {{ saving ? '保存中…' : (isCreate ? '保存出库草稿' : '保存修改') }}
      </button>
    </template>

    <InventoryDocumentProductPicker ref="picker" v-model:active-key="activePickerKey" :id="pickerId"
      :products="eligibleProducts" :busy="optionsLoading" material :can-clear="Boolean(activeRow?.productId)"
      @select="selectProduct" @clear="clearProduct" />

    <dialog ref="discardDialog" class="inventory-editor-confirm outbound-discard" role="alertdialog" aria-labelledby="outbound-discard-title"
      aria-describedby="outbound-discard-message" @cancel.prevent="settleDiscard(false)">
      <h3 id="outbound-discard-title">确定离开出库单？</h3>
      <p id="outbound-discard-message">当前表单有未保存的修改，离开后内容将丢失。</p>
      <div class="discard-actions">
        <button type="button" class="btn" autofocus @click="settleDiscard(false)">继续编辑</button>
        <button type="button" class="btn danger" @click="settleDiscard(true)">放弃修改</button>
      </div>
    </dialog>
  </InventoryDocumentEditor>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { Search } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { filterActiveStores } from '@/utils/storeHelper'
import InventoryDocumentEditor from './InventoryDocumentEditor.vue'
import InventoryDocumentProductPicker from './InventoryDocumentProductPicker.vue'
import InventoryDocumentRowActions from './InventoryDocumentRowActions.vue'

const props = defineProps({
  mode: { type: String, required: true, validator: value => ['create', 'edit'].includes(value) },
  record: { type: Object, default: null }
})
const emit = defineEmits(['close', 'updated'])
const userStore = useUserStore()
const titleId = 'material-outbound-document-title'
const pickerId = 'material-outbound-product-picker'
const sourcePickerKey = 'touch-source-product'
const minimumRows = 6
const formatQuantity = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 4 }).format

const stores = ref([])
const warehouses = ref([])
const products = ref([])
const stockBalances = ref([])
const units = ref([])
const rows = ref([])
const form = reactive({ storeId: '', warehouseId: '', documentDate: '', remark: '', producedQuantity: '' })
const errors = reactive({ storeId: '', warehouseId: '', documentDate: '', producedQuantity: '' })
const rowErrors = ref({})
const formError = ref('')
const optionsError = ref('')
const optionsLoading = ref(true)
const saving = ref(false)
const saved = ref(false)
const snapshot = ref('')
const picker = ref(null)
const activePickerKey = ref('')
const discardDialog = ref(null)
let optionsController
let leavePrompt
let resolveLeave
let discardRestoreFocus
let lastRowId = 0

const isCreate = computed(() => props.mode === 'create')
const isTouchDraft = computed(() => !isCreate.value && props.record?.source === 'touch' && props.record?.status === 'draft')
const canSave = computed(() => userStore.hasPerm(`admin.inventory.material_outbound.${props.mode}`))
const fieldsDisabled = computed(() => !canSave.value || saving.value || saved.value)
const optionsDisabled = computed(() => fieldsDisabled.value || optionsLoading.value || Boolean(optionsError.value))
const operatorName = computed(() => userStore.name || userStore.username || '当前操作员')
const createdBy = computed(() => isCreate.value ? operatorName.value : (props.record?.createdBy || '—'))
const sourceLabel = computed(() => {
  if (isCreate.value || props.record?.source === 'admin') return '后台录入'
  return isTouchDraft.value ? '触屏端辅助输入' : (props.record?.source || '—')
})
const storeLocked = computed(() => !isCreate.value && Boolean(props.record?.hasFinishedInbound || props.record?.finishedInboundId))
const availableStores = computed(() => filterActiveStores(stores.value))
const selectedStoreUnavailable = computed(() => Boolean(form.storeId) && !availableStores.value.some(store => String(store.id) === form.storeId))
const storeName = computed(() => stores.value.find(store => String(store.id) === form.storeId)?.name
  || props.record?.storeName || `门店 ${form.storeId}`)
const availableWarehouses = computed(() => warehouses.value.filter(warehouse => warehouse.status !== 'inactive'
  && (!form.storeId || !warehouse.storeId || String(warehouse.storeId) === form.storeId)))
const selectedWarehouse = computed(() => availableWarehouses.value.find(warehouse => String(warehouse.id) === form.warehouseId))
const selectedWarehouseUnavailable = computed(() => Boolean(form.warehouseId) && !selectedWarehouse.value)
const warehouseName = computed(() => selectedWarehouse.value?.name || props.record?.warehouseName || `仓库 ${form.warehouseId}`)
const rowForPickerKey = key => key === sourcePickerKey ? rows.value[0] : rows.value.find(row => row.key === key)
const activeRow = computed(() => rowForPickerKey(activePickerKey.value))
const productMap = computed(() => new Map(products.value.map(product => [String(product.id), product])))
const showAttributeColumn = computed(() => products.value.some(product => product.attributeStockMerged === false)
  || rows.value.some(row => row.variantId))

const parseIds = value => {
  if (Array.isArray(value)) return value
  if (!value) return []
  try {
    const ids = JSON.parse(value)
    return Array.isArray(ids) ? ids : []
  } catch {
    return String(value).split(',').map(id => id.trim()).filter(Boolean)
  }
}
const eligibleProducts = computed(() => products.value.filter(product => {
  if (product.enabled === false) return false
  const storeIds = parseIds(product.storeIds ?? product.store_ids)
  return !form.storeId || !storeIds.length || storeIds.some(id => String(id) === form.storeId)
}))

const rowHasContent = row => Boolean(row.productId || row.quantity !== '' || row.remark)
const filledRows = computed(() => rows.value.filter(rowHasContent))
const enteredRowCount = computed(() => rows.value.filter(row => row.productId).length)
const totalQuantity = computed(() => rows.value.reduce((sum, row) => sum + (Number(row.quantity) || 0), 0))
const variantsForRow = row => {
  const product = productMap.value.get(row.productId)
  const variants = product?.enableAttributes && Array.isArray(product.attributeCombinations) ? product.attributeCombinations : []
  return variants.filter(variant => variant && (variant.enabled !== false || String(variant.id) === row.variantId))
}
const variantRequired = row => productMap.value.get(row.productId)?.attributeStockMerged === false
  && variantsForRow(row).some(variant => variant.enabled !== false)
const stockKey = (productId, variantId) => `${productId}/${productMap.value.get(String(productId))?.attributeStockMerged === false ? (variantId || 0) : 0}`
const scopedStock = computed(() => {
  const values = new Map()
  for (const balance of stockBalances.value) {
    if (String(balance.warehouseId) !== form.warehouseId || String(balance.storeId) !== form.storeId) continue
    const key = stockKey(balance.productId, balance.variantId ?? balance.variant_id)
    values.set(key, (values.get(key) || 0) + Number(balance.quantity || 0))
  }
  return values
})
const stockFor = row => (variantRequired(row) && !row.variantId ? 0 : scopedStock.value.get(stockKey(row.productId, row.variantId)) || 0)

const makeRow = (item = {}) => ({
  key: `outbound-row-${++lastRowId}`,
  existingItemId: item.id,
  productId: item.productId ? String(item.productId) : '',
  productName: item.productName || '',
  productCode: item.productCode || '',
  specification: item.specification || '',
  unit: item.unit || '',
  variantId: (item.variantId || item.variant_id) ? String(item.variantId || item.variant_id) : '',
  variantName: item.variantName || item.variant_name || '',
  quantity: item.quantity ?? '',
  remark: item.remark || ''
})
const fillRows = () => { while (rows.value.length < minimumRows) rows.value.push(makeRow()) }
const localDate = () => {
  const now = new Date()
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}
const formValues = () => JSON.stringify({
  ...form,
  producedQuantity: String(form.producedQuantity),
  items: filledRows.value.map(({ existingItemId, productId, variantId, quantity, remark }) => ({
    existingItemId, productId, variantId, quantity: String(quantity), remark
  }))
})
const isDirty = computed(() => formValues() !== snapshot.value)
const clearErrors = () => {
  Object.keys(errors).forEach(key => { errors[key] = '' })
  rowErrors.value = {}
  formError.value = ''
}

const loadOptions = async () => {
  optionsController?.abort()
  const controller = new AbortController()
  optionsController = controller
  const { signal } = controller
  optionsLoading.value = true
  optionsError.value = ''
  try {
    const [storeData, warehouseData, catalog, balances, measurements] = await Promise.all([
      request.get('/stores', { signal }),
      request.get('/warehouses', { signal }),
      request.get('/raw-material-products', { signal }),
      request.get('/stock-balances', { signal, params: { type: 'raw-material' } }),
      request.get('/products/units/measurements', { signal })
    ])
    if (signal.aborted) return
    stores.value = Array.isArray(storeData) ? storeData : []
    warehouses.value = Array.isArray(warehouseData) ? warehouseData : []
    products.value = Array.isArray(catalog) ? catalog : []
    stockBalances.value = Array.isArray(balances) ? balances : []
    units.value = Array.isArray(measurements) ? measurements : (measurements?.measurements || [])
    for (const row of rows.value) {
      const product = productMap.value.get(row.productId)
      if (!product) continue
      row.productName ||= product.name || ''
      row.productCode ||= product.code || ''
      row.specification ||= product.specification || ''
      row.unit ||= productUnit(product)
      row.variantName ||= variantsForRow(row).find(variant => String(variant.id) === row.variantId)?.name || ''
    }
  } catch (error) {
    if (!signal.aborted) optionsError.value = error?.response?.data?.message || '基础资料和库存加载失败。'
  } finally {
    if (!signal.aborted) optionsLoading.value = false
  }
}

const productUnit = product => product.unit || product.unitName
  || units.value.find(unit => String(unit.id) === String(product.unitId ?? product.unit_id))?.name || ''

const initialize = () => {
  picker.value?.close()
  clearErrors()
  saved.value = false
  const record = isCreate.value ? null : props.record
  Object.assign(form, {
    storeId: record?.storeId ? String(record.storeId) : '',
    warehouseId: record?.warehouseId ? String(record.warehouseId) : '',
    documentDate: record?.documentDate || (isCreate.value ? localDate() : ''),
    remark: record?.remark || '',
    producedQuantity: isTouchDraft.value ? (record.touchProducedQuantity ?? '') : ''
  })
  const items = Array.isArray(record?.items) && record.items.length ? record.items : [record?.primaryItem]
  rows.value = items.filter(Boolean).map(makeRow)
  fillRows()
  snapshot.value = formValues()
  void loadOptions()
}

const focusRow = (row, field = 'product') => {
  if (row) void nextTick(() => document.querySelector(`[data-outbound-${field}-key="${row.key}"]`)?.focus())
}
const openPicker = (row, event, key = row?.key) => {
  if (row && !optionsDisabled.value) picker.value?.open(event.currentTarget, key)
}
const clearRowError = (row, field) => {
  if (!rowErrors.value[row.key]) return
  if (field) delete rowErrors.value[row.key][field]
  if (!field || !Object.keys(rowErrors.value[row.key]).length) delete rowErrors.value[row.key]
}
const selectProduct = (product, key) => {
  const row = rowForPickerKey(key)
  if (!row || !product || optionsDisabled.value) return
  if (String(product.id) !== row.productId) {
    const variant = product.attributeStockMerged === false && product.enableAttributes && Array.isArray(product.attributeCombinations)
      ? product.attributeCombinations.find(item => item && item.enabled !== false) : null
    Object.assign(row, {
      productId: String(product.id), productName: product.name || '', productCode: product.code || '',
      specification: product.specification || '', unit: productUnit(product),
      variantId: variant ? String(variant.id) : '', variantName: variant?.name || ''
    })
    clearRowError(row, 'productId')
    clearRowError(row, 'variantId')
  }
  focusRow(row, 'quantity')
}
const clearProduct = key => {
  const row = rowForPickerKey(key)
  if (!row || optionsDisabled.value) return
  Object.assign(row, { productId: '', productName: '', productCode: '', specification: '', unit: '', variantId: '', variantName: '' })
  clearRowError(row, 'variantId')
}
const selectVariant = row => {
  row.variantName = variantsForRow(row).find(variant => String(variant.id) === row.variantId)?.name || ''
  clearRowError(row, 'variantId')
}
const syncStore = () => {
  picker.value?.close()
  errors.storeId = ''
  if (!selectedWarehouse.value) form.warehouseId = ''
}
const addRow = index => {
  picker.value?.close()
  const row = makeRow()
  rows.value.splice(index + 1, 0, row)
  focusRow(row)
}
const removeRow = index => {
  const row = rows.value[index]
  if (!row) return
  if (row === activeRow.value) picker.value?.close()
  rows.value.splice(index, 1)
  clearRowError(row)
  fillRows()
  focusRow(rows.value[Math.min(index, rows.value.length - 1)])
}

const validate = () => {
  clearErrors()
  if (!form.storeId) errors.storeId = '请选择门店。'
  if (!form.warehouseId) errors.warehouseId = '请选择出库仓库。'
  if (!/^\d{4}-\d{2}-\d{2}$/.test(form.documentDate)) errors.documentDate = '请选择有效的单据日期。'
  if (isTouchDraft.value && (!Number.isFinite(Number(form.producedQuantity)) || Number(form.producedQuantity) <= 0)) {
    errors.producedQuantity = '请填写大于 0 的成品数量（kg）。'
  }
  if (!filledRows.value.length) formError.value = '至少保留一条原材料明细。'
  for (const row of filledRows.value) {
    const error = {}
    if (!row.productId) error.productId = '请选择原材料'
    if (variantRequired(row) && !row.variantId) error.variantId = '请选择原材料属性'
    if (!Number.isFinite(Number(row.quantity)) || Number(row.quantity) <= 0) error.quantity = '数量必须大于 0'
    if (Object.keys(error).length) rowErrors.value[row.key] = error
  }
  return !formError.value && !Object.values(errors).some(Boolean) && !Object.keys(rowErrors.value).length
}

const submitChanges = async () => {
  if (optionsDisabled.value || (!isCreate.value && !props.record?.id) || !validate()) return
  picker.value?.close()
  saving.value = true
  const firstRow = filledRows.value[0]
  const payload = {
    documentDate: form.documentDate,
    storeId: Number(form.storeId),
    warehouseId: Number(form.warehouseId),
    productId: Number(firstRow.productId),
    quantity: Number(firstRow.quantity),
    remark: form.remark,
    ...(isTouchDraft.value ? { producedQuantity: Number(form.producedQuantity) } : {}),
    items: filledRows.value.map(row => ({
      ...(row.existingItemId != null ? { id: row.existingItemId } : {}),
      productId: Number(row.productId),
      variantId: Number(row.variantId || 0),
      variantName: row.variantName,
      quantity: Number(row.quantity),
      remark: row.remark
    }))
  }
  try {
    const response = await request({
      url: isCreate.value ? '/material-outbounds/admin' : `/material-outbounds/${props.record.id}`,
      method: isCreate.value ? 'POST' : 'PUT',
      data: isCreate.value ? { ...payload, source: 'admin' } : payload
    })
    snapshot.value = formValues()
    saved.value = true
    saving.value = false
    emit('updated', response)
  } catch (error) {
    formError.value = error?.response?.data?.message || (isCreate.value
      ? '保存出库草稿失败，请检查表单后重试。' : '保存修改失败，请检查表单后重试。')
  } finally {
    saving.value = false
  }
}

const confirmLeave = () => {
  if (saving.value) return false
  if (!isDirty.value) return true
  if (!leavePrompt) {
    const dialog = discardDialog.value
    if (!dialog) return false
    discardRestoreFocus = picker.value?.getAnchor() || document.activeElement
    picker.value?.close()
    leavePrompt = new Promise(resolve => { resolveLeave = resolve })
    dialog.showModal()
  }
  return leavePrompt
}
const settleDiscard = allow => {
  discardDialog.value?.close()
  if (!allow && discardRestoreFocus?.isConnected) discardRestoreFocus.focus({ preventScroll: true })
  discardRestoreFocus = null
  resolveLeave?.(allow)
  resolveLeave = null
  leavePrompt = null
}
const requestClose = async () => {
  if (leavePrompt || !await confirmLeave()) return
  snapshot.value = formValues()
  emit('close')
}

watch([() => props.mode, () => props.record?.id], initialize, { immediate: true })
onBeforeUnmount(() => {
  optionsController?.abort()
  settleDiscard(false)
})
defineExpose({ confirmLeave })
</script>

<style scoped>
.form-field > .product-trigger { border: 0; }
.retry-options { margin-inline-start: 6px; }
.outbound-discard {
  box-sizing: border-box;
  width: min(380px, calc(100% - 28px));
  padding: 16px;
  color: #17212b;
  background: #fff;
  border: 1px solid #dce5ea;
  border-radius: 7px;
  box-shadow: 0 18px 50px #17212b38;
}
.outbound-discard::backdrop { background: #0f172a66; }
.outbound-discard h3 { margin: 0; font-size: 16px; }
.outbound-discard p { margin: 9px 0 16px; color: #52616c; }
.discard-actions { display: flex; justify-content: flex-end; gap: 8px; }
</style>
