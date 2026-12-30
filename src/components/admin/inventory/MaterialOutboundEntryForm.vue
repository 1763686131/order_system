<template>
  <InventoryDocumentEditor
    class="material-outbound-editor"
    kind="outbound"
    :title="isCreate ? '新建出库单' : '修改出库单'"
    title-id="outbound-entry-title"
    heading-tag="h1"
    :status="editorStatus.kind"
    :status-label="editorStatus.label"
    :busy="saving || optionsLoading"
    :close-disabled="saving"
    close-label="关闭出库单"
    detail-label="原材料出库明细"
    :detail-min-width="showAttributeColumn ? 1020 : 900"
    :detail-table-layout="detailTableLayout"
    @close="requestClose"
    @submit="submitChanges"
  >
    <template #fields>
      <div class="field-stack">
        <label class="form-field" :class="{ invalid: errors.storeId }">
          <span>门店 <em aria-hidden="true">*</em></span>
          <select id="outbound-store-input" v-model="form.storeId" aria-label="门店" aria-required="true" :aria-invalid="Boolean(errors.storeId)"
            :aria-describedby="errors.storeId ? 'outbound-store-error' : storeLocked || selectedStoreUnavailable ? 'outbound-store-note' : undefined"
            :disabled="optionsDisabled || storeLocked || selectedStoreUnavailable" @change="syncStore">
            <option value="">请选择门店</option>
            <option v-if="selectedStoreUnavailable" :value="form.storeId" disabled>{{ storeName }}（当前单据门店）</option>
            <option v-for="store in availableStores" :key="store.id" :value="String(store.id)">{{ store.name }}</option>
          </select>
        </label>
        <small v-if="errors.storeId" id="outbound-store-error" class="field-error">{{ errors.storeId }}</small>
        <small v-else-if="storeLocked || selectedStoreUnavailable" id="outbound-store-note" class="outbound-field-note">
          {{ storeLocked ? '已有成品关联单，来源门店不可修改。' : '当前单据门店不可选。' }}
        </small>
      </div>
      <div class="field-stack">
        <label class="form-field" :class="{ invalid: errors.warehouseId }">
          <span>出库仓库 <em aria-hidden="true">*</em></span>
          <select id="outbound-warehouse-input" v-model="form.warehouseId" aria-label="出库仓库" aria-required="true" :aria-invalid="Boolean(errors.warehouseId)"
            :aria-describedby="errors.warehouseId ? 'outbound-warehouse-error' : undefined" :disabled="optionsDisabled" @change="errors.warehouseId = ''">
            <option value="">请选择仓库</option>
            <option v-if="selectedWarehouseUnavailable" :value="form.warehouseId" disabled>{{ warehouseName }}（当前单据仓库）</option>
            <option v-for="warehouse in availableWarehouses" :key="warehouse.id" :value="String(warehouse.id)">{{ warehouse.name }}</option>
          </select>
        </label>
        <small v-if="errors.warehouseId" id="outbound-warehouse-error" class="field-error">{{ errors.warehouseId }}</small>
      </div>
      <div class="field-stack">
        <label class="form-field" :class="{ invalid: errors.documentDate }">
          <span>单据日期 <em aria-hidden="true">*</em></span>
          <input id="outbound-date-input" v-model="form.documentDate" type="date" aria-label="单据日期" aria-required="true"
            :aria-invalid="Boolean(errors.documentDate)" :aria-describedby="errors.documentDate ? 'outbound-date-error' : undefined"
            :disabled="fieldsDisabled" @input="errors.documentDate = ''" />
        </label>
        <small v-if="errors.documentDate" id="outbound-date-error" class="field-error">{{ errors.documentDate }}</small>
      </div>
      <label class="form-field">
        <span>出库单号</span><input :value="record?.documentNo || (isCreate ? '保存后自动生成' : '—')" type="text" readonly />
      </label>
      <div v-if="!isTouchDraft" class="field-stack">
        <label class="form-field" :class="{ invalid: errors.purpose }">
          <span>出库用途 <em aria-hidden="true">*</em></span>
          <select id="outbound-purpose-input" v-model="form.purpose" aria-label="出库用途" aria-required="true"
            :aria-invalid="Boolean(errors.purpose)" :aria-describedby="errors.purpose ? 'outbound-purpose-error' : undefined"
            :disabled="fieldsDisabled" @change="errors.purpose = ''">
            <option value="" disabled>请选择用途</option>
            <option v-for="purpose in outboundPurposes" :key="purpose.value" :value="purpose.value">{{ purpose.label }}</option>
          </select>
        </label>
        <small v-if="errors.purpose" id="outbound-purpose-error" class="field-error">{{ errors.purpose }}</small>
      </div>
      <label v-else class="form-field"><span>出库用途</span><input value="由审核人选择" type="text" readonly /></label>
      <label class="form-field"><span>单据来源</span><input :value="sourceLabel" type="text" readonly /></label>
      <label v-if="!isCreate" class="form-field"><span>制单时间</span><input :value="record?.createdAt || '—'" :title="record?.createdAt || undefined" type="text" readonly /></label>
      <label v-if="!isCreate" class="form-field"><span>修改人</span><input :value="operatorName" type="text" readonly /></label>
      <div v-if="isTouchDraft" class="form-field touch-material-field">
        <span>触屏原材料</span>
        <button type="button" class="product-trigger" :class="{ 'has-product': rows[0]?.productId }"
          :aria-label="rows[0]?.productName ? '触屏原材料：' + rows[0].productName : '触屏原材料'"
          :aria-expanded="activePickerKey === sourcePickerKey" aria-haspopup="dialog"
          :aria-controls="activePickerKey === sourcePickerKey ? pickerId : undefined" :disabled="optionsDisabled"
          @click="openTouchPicker($event)" @keydown.down.prevent="openTouchPicker($event)">
          <span class="cell-text">{{ rows[0]?.productName || '' }}</span><Search :size="13" aria-hidden="true" />
        </button>
      </div>
      <div v-if="isTouchDraft" class="field-stack">
        <label class="form-field" :class="{ invalid: errors.producedQuantity }">
          <span>预计产量 (kg)</span>
          <input id="outbound-produced-input" v-model="form.producedQuantity" type="text" inputmode="decimal" placeholder="留空按 0"
            aria-label="预计成品数量（kg）" :aria-invalid="Boolean(errors.producedQuantity)"
            :aria-describedby="errors.producedQuantity ? 'outbound-produced-error' : undefined" :disabled="fieldsDisabled"
            @input="errors.producedQuantity = ''" />
        </label>
        <small v-if="errors.producedQuantity" id="outbound-produced-error" class="field-error">{{ errors.producedQuantity }}</small>
      </div>
    </template>

    <template #notice>
      <p v-if="optionsLoading" class="stock-in-notice outbound-notice" role="status">
        <LoaderCircle :size="14" class="button-spinner" aria-hidden="true" />正在加载门店、仓库、原材料和库存…
      </p>
      <div v-else-if="optionsError" class="stock-in-notice outbound-notice notice-error" role="alert">
        <AlertTriangle :size="15" aria-hidden="true" /><span>{{ optionsError }}</span>
        <button type="button" class="btn" @click="loadOptions">重新加载</button>
      </div>
      <p v-else-if="!canSave" class="stock-in-notice outbound-notice" role="status">
        <LockKeyhole :size="15" aria-hidden="true" />当前账号仅可查看；如需修改，请联系管理员。
      </p>
      <p v-else class="stock-in-notice" role="status">{{ entryHint }}</p>
      <div v-if="validationErrors.length" ref="validationSummaryRef" class="stock-in-notice outbound-notice notice-error"
        role="alert" tabindex="-1" aria-labelledby="outbound-validation-title">
        <AlertTriangle :size="15" aria-hidden="true" />
        <div>
          <strong id="outbound-validation-title">请检查以下 {{ validationErrors.length }} 项</strong>
          <ul class="outbound-validation-list">
            <li v-for="item in validationErrors" :key="item.id">
              <a :href="'#' + item.target" @click.prevent="focusValidationTarget(item.target)">{{ item.label }}：{{ item.message }}</a>
            </li>
          </ul>
        </div>
      </div>
      <div v-if="formError" ref="saveErrorBanner" class="stock-in-notice outbound-notice notice-error" role="alert" tabindex="-1">
        <AlertTriangle :size="15" aria-hidden="true" />
        <div><strong>未能保存草稿，已填写的内容仍在</strong><p>{{ formError }}</p></div>
      </div>
    </template>

    <template #detail-toolbar>
      <div v-if="selectedRows.length" class="detail-actions">
        <button type="button" class="btn danger-outline" :disabled="!canEditRows" @click="removeSelectedRows">
          批量删除（{{ selectedRows.length }}）
        </button>
      </div>
    </template>
    <template #detail>
      <colgroup>
        <col class="check-col" data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" />
        <col class="index-col" data-column-key="index" data-column-fixed="start" data-column-hideable="false" data-resizable="false" />
        <col class="action-col" data-column-key="actions" data-column-fixed="start" data-column-hideable="false" data-resizable="false" />
        <col class="material-col" data-column-key="material" data-column-hideable="false" data-min-width="114" />
        <col class="model-col" data-column-key="model" data-column-hideable="false" data-min-width="68" />
        <col v-if="showAttributeColumn" class="variant-col" data-column-key="attribute" data-column-hideable="false" data-min-width="88" />
        <col class="unit-col" data-column-key="unit" data-column-hideable="false" />
        <col class="stock-col" data-column-key="stock" data-column-hideable="false" data-min-width="78" />
        <col class="quantity-col" data-column-key="quantity" data-column-hideable="false" data-min-width="88" />
        <col data-column-key="remark" data-column-hideable="false" data-min-width="68" />
      </colgroup>
      <thead>
        <tr>
          <th scope="col" class="center">
            <label class="detail-checkbox">
              <input type="checkbox" aria-label="选择全部出库行" :disabled="!canEditRows || !filledRows.length" :checked="allRowsSelected"
                :indeterminate="selectedRows.length > 0 && !allRowsSelected" @change="toggleAllRows" />
            </label>
          </th>
          <th scope="col" class="center">序号</th><th scope="col" class="center">操作</th>
          <th scope="col">原材料信息 <em aria-hidden="true">*</em></th><th scope="col">型号编码</th>
          <th v-if="showAttributeColumn" scope="col">属性规格</th><th scope="col">单位</th>
          <th scope="col" class="numeric">可用库存</th><th scope="col" class="numeric">出库数量 <em aria-hidden="true">*</em></th><th scope="col">行备注</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, index) in rows" :key="row.key" :class="{ 'row-invalid': rowErrors[row.key], 'row-pristine': !rowHasContent(row) }">
          <td class="center">
            <label class="detail-checkbox">
              <input v-model="selectedRows" type="checkbox" :value="row.key" :aria-label="'选择第 ' + (index + 1) + ' 行'"
                :disabled="!canEditRows || !rowHasContent(row)" />
            </label>
          </td>
          <td class="center row-index">{{ index + 1 }}</td>
          <td class="center">
            <InventoryDocumentRowActions :index="index" :disabled="!canEditRows" @insert="addRow(index)" @remove="removeRow(index)" />
          </td>
          <td>
            <button :id="row.key + '-product-input'" type="button" class="product-trigger" :class="{ 'has-product': row.productId }"
              :data-outbound-product-key="row.key" :aria-label="'第 ' + (index + 1) + ' 行选择原材料' + (row.productName ? '（' + row.productName + '）' : '')"
              :aria-expanded="activePickerKey === row.key" aria-haspopup="dialog" :aria-invalid="Boolean(rowErrors[row.key]?.productId)"
              :aria-controls="activePickerKey === row.key ? pickerId : undefined"
              :aria-describedby="rowErrors[row.key]?.productId ? row.key + '-product-error' : undefined"
              :disabled="!canEditRows" :title="row.productName || undefined"
              @click="openPicker(row, $event)" @keydown.down.prevent="openPicker(row, $event)">
              <span class="cell-text">{{ row.productName }}</span><Search :size="13" aria-hidden="true" />
            </button>
            <small v-if="row.productCode" class="row-code cell-text" :title="row.productCode">{{ row.productCode }}</small>
            <small v-if="rowErrors[row.key]?.productId" :id="row.key + '-product-error'" class="row-error">{{ rowErrors[row.key].productId }}</small>
          </td>
          <td><span class="cell-text" :title="row.specification">{{ row.specification }}</span></td>
          <td v-if="showAttributeColumn">
            <select v-if="variantsForRow(row).length" :id="row.key + '-variant-input'" v-model="row.variantId" :disabled="!canEditRows"
              :class="{ invalid: rowErrors[row.key]?.variantId }" :aria-label="'第 ' + (index + 1) + ' 行原材料属性'" :aria-required="variantRequired(row)"
              :aria-invalid="Boolean(rowErrors[row.key]?.variantId)"
              :aria-describedby="rowErrors[row.key]?.variantId ? row.key + '-variant-error' : undefined" @change="selectVariant(row)">
              <option value="">{{ variantRequired(row) ? '请选择属性' : '无' }}</option>
              <option v-for="variant in variantsForRow(row)" :key="variant.id" :value="String(variant.id)">
                {{ variant.name }}{{ variant.enabled === false ? '（已停用）' : '' }}
              </option>
            </select>
            <span v-else-if="row.productId" class="cell-text" :title="row.variantName">{{ row.variantName || '—' }}</span>
            <small v-if="rowErrors[row.key]?.variantId" :id="row.key + '-variant-error'" class="row-error">{{ rowErrors[row.key].variantId }}</small>
          </td>
          <td><span class="cell-text" :title="row.unit">{{ row.unit }}</span></td>
          <td class="numeric">
            <strong v-if="row.productId" class="stock-value">{{ stockShown(row) ? formatQuantity(stockFor(row)) : '—' }}</strong>
            <small v-if="row.productId && form.warehouseId" class="row-code cell-text" :title="warehouseName">{{ warehouseName }}</small>
            <small v-if="stockWarning(row)" :id="row.key + '-stock-warning'" class="stock-warning">库存不足</small>
          </td>
          <td class="numeric quantity-cell">
            <input :id="row.key + '-quantity-input'" v-model="row.quantity" type="number" min="0" step="0.0001" inputmode="decimal"
              :placeholder="row.productId ? '填数量' : ''" :data-outbound-quantity-key="row.key"
              :class="{ invalid: rowErrors[row.key]?.quantity }" :aria-label="'第 ' + (index + 1) + ' 行出库数量'"
              :aria-required="Boolean(row.productId)" :aria-invalid="Boolean(rowErrors[row.key]?.quantity)"
              :aria-describedby="rowErrors[row.key]?.quantity ? row.key + '-quantity-error' : stockWarning(row) ? row.key + '-stock-warning' : undefined"
              :disabled="!canEditRows" @input="clearRowError(row, 'quantity')" />
            <small v-if="rowErrors[row.key]?.quantity" :id="row.key + '-quantity-error'" class="row-error">{{ rowErrors[row.key].quantity }}</small>
          </td>
          <td>
            <input v-model.trim="row.remark" type="text" maxlength="200" :aria-label="'第 ' + (index + 1) + ' 行原材料行备注'"
              :title="row.remark" :disabled="!canEditRows" />
          </td>
        </tr>
      </tbody>
      <tfoot>
        <tr>
          <th scope="row" :colspan="7 + Number(showAttributeColumn)">合计 <small>已录入 {{ enteredRowCount }} 行</small></th>
          <td class="numeric quantity-total">
            <template v-if="quantityByUnit.length">
              <span v-for="[unit, quantity] in quantityByUnit" :key="unit">{{ formatQuantity(quantity) }} {{ unit }}</span>
            </template>
            <span v-else>0</span>
          </td>
          <td></td>
        </tr>
      </tfoot>
    </template>

    <template #footer-fields>
      <label class="form-field clerk-field"><span>制单人</span><input :value="createdBy" type="text" readonly /></label>
      <label class="form-field remark-field">
        <span>单据备注</span><input v-model.trim="form.remark" type="text" maxlength="200" placeholder="可选填" :disabled="fieldsDisabled" />
      </label>
    </template>
    <template #actions>
      <button type="button" class="btn" :disabled="saving" @click="requestClose">{{ isCreate ? '取消录入' : '取消修改' }}</button>
      <button v-if="canSave" type="submit" class="btn primary" :disabled="optionsDisabled">
        <LoaderCircle v-if="saving" :size="14" class="button-spinner" aria-hidden="true" />
        {{ saving ? '正在保存…' : (isCreate ? '保存出库草稿' : '保存修改') }}
      </button>
    </template>

    <InventoryDocumentProductPicker ref="picker" v-model:active-key="activePickerKey" :id="pickerId"
      :products="eligibleProducts" :busy="optionsLoading" material :can-clear="Boolean(activeRow?.productId)"
      panel-class="material-outbound-picker" :selected-id="activeRow?.productId || ''"
      @select="selectProduct" @clear="clearProduct" />

    <dialog ref="discardDialog" class="inventory-editor-confirm outbound-discard" role="alertdialog" aria-labelledby="outbound-discard-title"
      aria-describedby="outbound-discard-message" @cancel.prevent="settleDiscard(false)">
      <h3 id="outbound-discard-title">放弃未保存的修改？</h3>
      <p id="outbound-discard-message">离开后，本次录入的内容将丢失。</p>
      <div class="discard-actions">
        <button type="button" class="btn" autofocus @click="settleDiscard(false)">继续编辑</button>
        <button type="button" class="btn danger" @click="settleDiscard(true)">放弃修改</button>
      </div>
    </dialog>
  </InventoryDocumentEditor>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { AlertTriangle, LoaderCircle, LockKeyhole, Search } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { filterActiveStores } from '@/utils/storeHelper'
import { parseOptionalTouchProducedQuantity } from '@/utils/materialOutboundRemark'
import { isOutboundPurpose, outboundPurposes } from '@/utils/materialOutboundStatus'
import InventoryDocumentEditor from './InventoryDocumentEditor.vue'
import InventoryDocumentProductPicker from './InventoryDocumentProductPicker.vue'
import InventoryDocumentRowActions from './InventoryDocumentRowActions.vue'

const props = defineProps({
  mode: { type: String, required: true, validator: value => ['create', 'edit'].includes(value) },
  record: { type: Object, default: null }
})
const emit = defineEmits(['close', 'updated'])
const userStore = useUserStore()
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
const selectedRows = ref([])
const form = reactive({ storeId: '', warehouseId: '', documentDate: '', purpose: '', remark: '', producedQuantity: '' })
const errors = reactive({ storeId: '', warehouseId: '', documentDate: '', purpose: '', producedQuantity: '' })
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
const validationSummaryRef = ref(null)
const saveErrorBanner = ref(null)
const detailRequired = ref(false)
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
const editorStatus = computed(() => {
  if (!canSave.value) return { kind: 'neutral', label: '仅查看' }
  if (optionsLoading.value) return { kind: 'neutral', label: '正在准备资料' }
  if (optionsError.value) return { kind: 'error', label: '资料加载失败' }
  if (saving.value) return { kind: 'neutral', label: '正在保存' }
  if (saved.value) return { kind: 'posted', label: '草稿已保存' }
  return { kind: 'draft', label: isCreate.value ? '待保存' : '草稿 · 待审核' }
})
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
const detailTableLayout = computed(() => ({
  storageKey: 'inventory-material-outbound-entry-lines',
  resizeMode: 'fit',
  minWidth: 46,
  structureKey: JSON.stringify([showAttributeColumn.value, ...rows.value.map(row => row.key)])
}))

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
const allRowsSelected = computed(() => filledRows.value.length > 0 && selectedRows.value.length === filledRows.value.length)
const enteredRowCount = computed(() => rows.value.filter(row => row.productId).length)
const isPositive = value => Number.isFinite(Number(value)) && Number(value) > 0
const quantityByUnit = computed(() => {
  const totals = new Map()
  for (const row of rows.value) {
    if (row.productId && isPositive(row.quantity)) {
      totals.set(row.unit, (totals.get(row.unit) || 0) + Number(row.quantity))
    }
  }
  return [...totals]
})
const pendingLocation = computed(() => {
  if (!form.storeId) return 'outbound-store-input'
  if (!form.warehouseId) return 'outbound-warehouse-input'
  return ''
})
const canEditRows = computed(() => !optionsDisabled.value && (!isCreate.value || !pendingLocation.value))
const entryHint = computed(() => {
  if (pendingLocation.value) return '请先选择门店和出库仓库，再录入原材料明细。'
  if (!eligibleProducts.value.length) return '请检查原材料目录，确认材料已启用并关联当前门店。'
  if (isTouchDraft.value) return '审核人选择出库用途；预计成品数量仅作备注参考，不会计入实际入库。'
  return '请确认出库用途和原材料明细。审核通过后才扣减库存。'
})
const validationErrors = computed(() => {
  const items = []
  if (errors.storeId) items.push({ id: 'store', target: 'outbound-store-input', label: '门店', message: errors.storeId })
  if (errors.warehouseId) items.push({ id: 'warehouse', target: 'outbound-warehouse-input', label: '出库仓库', message: errors.warehouseId })
  if (errors.documentDate) items.push({ id: 'date', target: 'outbound-date-input', label: '单据日期', message: errors.documentDate })
  if (errors.purpose) items.push({ id: 'purpose', target: 'outbound-purpose-input', label: '出库用途', message: errors.purpose })
  if (errors.producedQuantity) items.push({ id: 'produced', target: 'outbound-produced-input', label: '预计成品数量', message: errors.producedQuantity })
  if (detailRequired.value && !filledRows.value.length) {
    const target = pendingLocation.value || rows.value[0].key + '-product-input'
    items.push({ id: 'detail-empty', target, label: '原材料明细', message: '请添加至少一条原材料。' })
  }
  rows.value.forEach((row, index) => {
    const rowError = rowErrors.value[row.key]
    if (!rowError) return
    if (rowError.productId) items.push({ id: `${row.key}-product`, target: `${row.key}-product-input`, label: `第 ${index + 1} 行原材料`, message: rowError.productId })
    if (rowError.variantId) items.push({ id: `${row.key}-variant`, target: `${row.key}-variant-input`, label: `第 ${index + 1} 行属性`, message: rowError.variantId })
    if (rowError.quantity) items.push({ id: `${row.key}-quantity`, target: `${row.key}-quantity-input`, label: `第 ${index + 1} 行数量`, message: rowError.quantity })
  })
  return items
})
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
const stockShown = row => Boolean(row.productId && !pendingLocation.value && !optionsLoading.value && !optionsError.value
  && (!variantRequired(row) || row.variantId))
const stockWarning = row => stockShown(row) && isPositive(row.quantity) && Number(row.quantity) > stockFor(row) + 1e-7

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
const fillBlankRows = () => {
  while (rows.value.length < minimumRows) rows.value.push(makeRow())
}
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
  detailRequired.value = false
}

const focusValidationTarget = target => {
  document.getElementById(target)?.focus()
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
    purpose: !isTouchDraft.value && isOutboundPurpose(record?.purpose) ? record.purpose : '',
    remark: record?.remark || '',
    producedQuantity: isTouchDraft.value ? (record.touchProducedQuantity ?? '') : ''
  })
  const items = Array.isArray(record?.items) && record.items.length ? record.items : [record?.primaryItem]
  rows.value = items.filter(Boolean).map(makeRow)
  selectedRows.value = []
  fillBlankRows()
  snapshot.value = formValues()
  void loadOptions()
}

const focusRow = (row, field = 'product') => {
  if (row) void nextTick(() => focusValidationTarget(`${row.key}-${field}-input`))
}
const openPicker = (row, event, key = row?.key) => {
  if (row && canEditRows.value) picker.value?.open(event.currentTarget, key)
}
const openTouchPicker = event => {
  openPicker(rows.value[0], event, sourcePickerKey)
}
const clearRowError = (row, field) => {
  if (!rowErrors.value[row.key]) return
  if (field) delete rowErrors.value[row.key][field]
  if (!field || !Object.keys(rowErrors.value[row.key]).length) delete rowErrors.value[row.key]
}
const selectProduct = (product, key) => {
  const row = rowForPickerKey(key)
  if (!row || !product || !canEditRows.value) return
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
  if (!row || !canEditRows.value) return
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
  if (!canEditRows.value) return
  picker.value?.close()
  const row = makeRow()
  rows.value.splice(index + 1, 0, row)
  focusRow(row)
}
const toggleAllRows = event => {
  selectedRows.value = event.target.checked ? filledRows.value.map(row => row.key) : []
}
const removeRows = (keys, index) => {
  if (!canEditRows.value) return
  if (keys.has(activeRow.value?.key)) picker.value?.close()
  for (const key of keys) delete rowErrors.value[key]
  rows.value = rows.value.filter(row => !keys.has(row.key))
  fillBlankRows()
  focusRow(rows.value[Math.min(index, rows.value.length - 1)])
}
const removeRow = index => {
  const row = rows.value[index]
  if (row) removeRows(new Set([row.key]), index)
}
const removeSelectedRows = () => {
  const keys = new Set(selectedRows.value)
  const index = rows.value.findIndex(row => keys.has(row.key))
  if (index !== -1) removeRows(keys, index)
}

const validate = () => {
  clearErrors()
  if (!form.storeId) errors.storeId = '请选择门店。'
  if (!form.warehouseId) errors.warehouseId = '请选择出库仓库。'
  if (!/^\d{4}-\d{2}-\d{2}$/.test(form.documentDate)) errors.documentDate = '请选择有效的单据日期。'
  if (!isTouchDraft.value && !isOutboundPurpose(form.purpose)) errors.purpose = '请选择出库用途。'
  if (isTouchDraft.value && parseOptionalTouchProducedQuantity(form.producedQuantity) === null) {
    errors.producedQuantity = '请填写不小于 0 的预计成品数量（kg），也可留空。'
  }
  detailRequired.value = !filledRows.value.length
  for (const row of filledRows.value) {
    const error = {}
    if (!row.productId) error.productId = '请选择原材料'
    if (variantRequired(row) && !row.variantId) error.variantId = '请选择原材料属性'
    if (!isPositive(row.quantity)) error.quantity = '数量必须大于 0'
    if (Object.keys(error).length) rowErrors.value[row.key] = error
  }
  const valid = validationErrors.value.length === 0
  if (!valid) void nextTick(() => validationSummaryRef.value?.focus())
  return valid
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
    ...(isTouchDraft.value ? { producedQuantity: parseOptionalTouchProducedQuantity(form.producedQuantity) } : { purpose: form.purpose }),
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
    void nextTick(() => saveErrorBanner.value?.focus())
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
watch(filledRows, items => {
  if (!selectedRows.value.length) return
  const availableKeys = new Set(items.map(row => row.key))
  selectedRows.value = selectedRows.value.filter(key => availableKeys.has(key))
})
onBeforeUnmount(() => {
  optionsController?.abort()
  settleDiscard(false)
})
defineExpose({ confirmLeave })
</script>

<style scoped>
.outbound-notice { display: flex; align-items: flex-start; gap: 7px; }
.outbound-notice > svg { flex: 0 0 auto; margin-top: 2px; }
.outbound-notice > span, .outbound-notice > div { min-width: 0; overflow-wrap: anywhere; }
.outbound-notice > .btn { flex: 0 0 auto; margin-inline-start: auto; }
.outbound-notice p { margin: 2px 0 0; }
.outbound-notice:focus-visible { outline: 2px solid var(--inbound-accent); outline-offset: 1px; }
.outbound-validation-list { margin: 3px 0 0; padding-inline-start: 17px; }
.outbound-validation-list a { color: inherit; text-decoration: underline; text-underline-offset: 2px; }
.outbound-validation-list a:focus-visible { outline: 2px solid var(--inbound-accent); outline-offset: 1px; }
.outbound-field-note { padding-inline: 2px; color: var(--inbound-muted); font-size: 12px; }

.touch-material-field .product-trigger { padding-inline: 7px; border: 0; }
.touch-material-field .product-trigger:focus-visible { outline-offset: -2px; }
.form-field:focus-within { box-shadow: 0 0 0 1px var(--inbound-accent); }
.form-field :is(input, select):disabled { color: var(--inbound-muted); background: #f8fafb; cursor: not-allowed; }

.check-col { width: 32px; }
.index-col { width: 38px; }
.action-col { width: 58px; }
.material-col { width: 250px; }
.model-col { width: 96px; }
.variant-col { width: 120px; }
.unit-col { width: 52px; }
.stock-col { width: 116px; }
.quantity-col { width: 116px; }
.material-outbound-editor :deep(.detail-table-wrap) { scroll-padding: 36px 4px 40px; }
.material-outbound-editor :deep(.row-button) { width: 24px; }
.detail-checkbox { display: grid; width: 100%; min-height: 24px; place-items: center; }
.detail-checkbox:has(input:enabled), .detail-checkbox input:enabled { cursor: pointer; }
.detail-checkbox:has(input:focus-visible) { outline: 2px solid var(--inbound-accent); outline-offset: -1px; border-radius: 3px; }
.product-trigger[aria-invalid="true"] { border-color: #c4444d; }
.quantity-total span { display: block; overflow-wrap: anywhere; }
.stock-warning { display: block; color: #8b570b; font-size: 11px; }

.outbound-discard {
  box-sizing: border-box;
  width: min(420px, calc(100% - 24px));
  margin: auto;
  padding: 20px;
  border: 1px solid var(--inbound-line);
  border-radius: 9px;
  color: var(--inbound-ink);
  background: #fff;
  box-shadow: 0 16px 44px #17212b33;
}
.outbound-discard::backdrop { background: #17212b70; }
.outbound-discard h3 { margin: 0; font-size: 17px; }
.outbound-discard p { margin: 8px 0 16px; color: var(--inbound-muted); }
.discard-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
.button-spinner { animation: outbound-spin .9s linear infinite; }
@keyframes outbound-spin { to { transform: rotate(360deg); } }

@media (pointer: coarse) {
  .material-outbound-editor :deep(.btn),
  .material-outbound-editor :deep(.form-field),
  .material-outbound-editor :is(.detail-checkbox, .product-trigger, td input:not([type="checkbox"]), td select) { min-height: 44px; }
  .material-outbound-editor :deep(.btn.icon-button),
  .material-outbound-editor :deep(.row-button) { width: 44px; height: 44px; }
  .material-outbound-editor :deep(.row-actions) { gap: 8px; }
  .check-col { width: 48px; }
  .action-col { width: 100px; }
  .material-outbound-editor :deep(.detail-table) { min-width: calc(var(--detail-min-width) + 58px); }
  .material-outbound-editor :is(.form-field, td) :is(input:not([type="checkbox"]), select) { font-size: 16px; }
}

@media (max-width: 480px) {
  .material-col { width: 146px; }
}

@media (prefers-reduced-motion: reduce) {
  .button-spinner { animation: none; }
}
</style>
