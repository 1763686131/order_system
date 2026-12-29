<template>
  <InventoryDocumentEditor
    class="material-outbound-editor"
    kind="outbound"
    :title="isCreate ? '新建出库单' : '编辑出库单'"
    :title-id="titleId"
    status="draft"
    :status-label="editorStatusLabel"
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
          <select id="outbound-store-input" v-model="form.storeId" aria-label="门店" :aria-invalid="Boolean(errors.storeId)"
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
          <select id="outbound-warehouse-input" v-model="form.warehouseId" aria-label="出库仓库" :aria-invalid="Boolean(errors.warehouseId)"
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
          <input id="outbound-date-input" v-model="form.documentDate" type="date" aria-label="单据日期" :aria-invalid="Boolean(errors.documentDate)"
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
      <div v-if="optionsLoading" class="outbound-state-banner is-loading" role="status" aria-live="polite">
        <span class="state-icon" aria-hidden="true"><LoaderCircle :size="16" /></span>
        <span><strong>正在准备出库单</strong><small>正在加载门店、仓库、原材料和库存…</small></span>
      </div>
      <div v-else-if="optionsError" class="outbound-state-banner is-error" role="alert">
        <span class="state-icon" aria-hidden="true"><AlertTriangle :size="16" /></span>
        <span><strong>基础资料加载失败</strong><small>{{ optionsError }}</small></span>
        <button type="button" class="btn retry-options" @click="loadOptions">重新加载</button>
      </div>
      <div v-else class="outbound-state-banner is-info">
        <span class="state-icon" aria-hidden="true"><ShieldCheck :size="16" /></span>
        <span><strong>草稿安全保存</strong><small>审核通过后才扣减库存；是否生成成品单由审核时选择。</small></span>
      </div>
      <div v-if="!canSave" class="outbound-state-banner is-warning" role="status">
        <span class="state-icon" aria-hidden="true"><LockKeyhole :size="16" /></span>
        <span><strong>当前账号没有编辑权限</strong><small>你可以查看已加载内容，请联系管理员完成录入或修改。</small></span>
      </div>
      <div v-if="submitAttempted && validationErrors.length" ref="validationSummaryRef" class="outbound-validation" role="alert" tabindex="-1" aria-labelledby="outbound-validation-title">
        <div class="validation-heading"><AlertTriangle :size="16" aria-hidden="true" /><strong id="outbound-validation-title">请先完成 {{ validationErrors.length }} 项必填信息</strong></div>
        <ul>
          <li v-for="item in validationErrors" :key="item.id"><a :href="`#${item.target}`" @click.prevent="focusValidationTarget(item.target)">{{ item.label }}：{{ item.message }}</a></li>
        </ul>
      </div>
      <div v-if="formError" class="outbound-state-banner is-error is-submit-error" role="alert" aria-live="assertive">
        <span class="state-icon" aria-hidden="true"><AlertTriangle :size="16" /></span>
        <span><strong>保存没有完成</strong><small>{{ formError }} 请确认后再次点击保存。</small></span>
      </div>
    </template>

    <template #detail-toolbar>
      <div class="outbound-detail-heading">
        <div>
          <h3>原材料明细 <span>{{ enteredRowCount }} 项</span></h3>
          <p v-if="!rows.length">先选门店和出库仓库，再添加要出库的原材料。</p>
          <p v-else>每行填写出库数量；库存只作为当前仓库的可用量参考。</p>
        </div>
        <button type="button" class="btn secondary add-material-button" :disabled="!canAddRow" :title="addRowHint" @click="addMaterial">
          <Plus :size="15" aria-hidden="true" /> 添加原材料
        </button>
      </div>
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
      <tbody v-if="rows.length">
        <tr v-for="(row, index) in rows" :key="row.key"
          :class="{ 'row-invalid': rowErrors[row.key], 'row-pristine': !rowHasContent(row) }">
          <td class="center row-index">{{ index + 1 }}</td>
          <td class="center">
            <InventoryDocumentRowActions :index="index" :disabled="!canEditRows" @insert="addRow(index)" @remove="removeRow(index)" />
          </td>
          <td>
            <button :id="`${row.key}-product-input`" type="button" class="product-trigger" :class="{ 'has-product': row.productId }"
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
            <select v-if="variantsForRow(row).length" :id="`${row.key}-variant-input`" v-model="row.variantId" :disabled="optionsDisabled"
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
          <td class="numeric" :class="{ 'stock-warning-cell': stockWarning(row) }">
            <span>{{ row.productId ? (optionsLoading || optionsError || !form.warehouseId || !form.storeId ? '—' : formatQuantity(stockFor(row))) : '' }}</span>
            <small v-if="stockWarning(row)" class="stock-warning">库存不足</small>
          </td>
          <td class="numeric quantity-cell">
            <input :id="`${row.key}-quantity-input`" v-model="row.quantity" type="number" min="0" step="0.0001" inputmode="decimal"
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
      <tbody v-else>
        <tr>
          <td :colspan="9 + Number(showAttributeColumn)" class="empty-detail-cell">
            <div id="outbound-detail-empty" class="outbound-detail-empty">
              <span class="empty-detail-icon" aria-hidden="true"><PackageOpen :size="24" /></span>
              <strong>{{ detailEmptyTitle }}</strong>
              <p>{{ detailEmptyDescription }}</p>
              <button v-if="canAddRow" type="button" class="btn secondary" @click="addMaterial"><Plus :size="14" aria-hidden="true" /> 添加第一条明细</button>
            </div>
          </td>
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
          <input id="outbound-produced-input" v-model="form.producedQuantity" type="number" step="any" inputmode="decimal" placeholder="必填"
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
import { AlertTriangle, LoaderCircle, LockKeyhole, PackageOpen, Plus, Search, ShieldCheck } from '@lucide/vue'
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
const validationSummaryRef = ref(null)
const submitAttempted = ref(false)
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
const editorStatusLabel = computed(() => {
  if (saving.value) return '正在保存'
  if (saved.value) return '已保存'
  return isCreate.value ? '待保存 · 草稿' : '草稿 · 待审核'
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
const canEditRows = computed(() => canSave.value && !saving.value && !saved.value && !optionsLoading.value && !optionsError.value)
const canAddRow = computed(() => canEditRows.value && Boolean(form.storeId) && Boolean(form.warehouseId)
  && (eligibleProducts.value.length > 0 || rows.value.some(row => row.productId)))
const addRowHint = computed(() => {
  if (!canSave.value) return '当前账号没有录入权限。'
  if (optionsLoading.value) return '基础资料加载完成后才能添加原材料。'
  if (optionsError.value) return '请先重新加载基础资料。'
  if (!form.storeId || !form.warehouseId) return '请先选择门店和出库仓库。'
  if (!eligibleProducts.value.length && !rows.value.some(row => row.productId)) return '当前门店暂无可用原材料，请检查原材料目录或门店绑定。'
  return '添加一行原材料明细。'
})
const detailEmptyTitle = computed(() => {
  if (canAddRow.value) return '还没有添加原材料'
  if (form.storeId && form.warehouseId && !eligibleProducts.value.length) return '当前没有可用原材料'
  return '先完成出库位置'
})
const detailEmptyDescription = computed(() => canAddRow.value
  ? '点击右上角「添加原材料」，开始录入第一条明细。' : addRowHint.value)
const validationErrors = computed(() => {
  const items = []
  if (errors.storeId) items.push({ id: 'store', target: 'outbound-store-input', label: '门店', message: errors.storeId })
  if (errors.warehouseId) items.push({ id: 'warehouse', target: 'outbound-warehouse-input', label: '出库仓库', message: errors.warehouseId })
  if (errors.documentDate) items.push({ id: 'date', target: 'outbound-date-input', label: '单据日期', message: errors.documentDate })
  if (errors.producedQuantity) items.push({ id: 'produced', target: 'outbound-produced-input', label: '成品数量', message: errors.producedQuantity })
  if (formError.value && !filledRows.value.length) items.push({ id: 'detail-empty', target: 'outbound-detail-empty', label: '原材料明细', message: formError.value })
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
const stockWarning = row => Boolean(row.productId && form.warehouseId && form.storeId && !optionsLoading.value && !optionsError.value
  && Number(row.quantity) > 0 && Number(row.quantity) > stockFor(row))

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
const fillRows = () => {}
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

const focusValidationTarget = target => {
  const element = document.getElementById(target)
  if (!element) return
  element.focus({ preventScroll: false })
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
  submitAttempted.value = false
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
const addMaterial = () => {
  if (!canAddRow.value) return
  picker.value?.close()
  const row = makeRow()
  rows.value.push(row)
  void nextTick(() => {
    const trigger = document.getElementById(`${row.key}-product-input`)
    if (!trigger) return
    trigger.focus()
    picker.value?.open(trigger, row.key)
  })
}
const removeRow = index => {
  const row = rows.value[index]
  if (!row) return
  if (row === activeRow.value) picker.value?.close()
  rows.value.splice(index, 1)
  clearRowError(row)
  fillRows()
  const nextRow = rows.value[Math.min(index, rows.value.length - 1)]
  if (nextRow) focusRow(nextRow)
  else void nextTick(() => document.querySelector('.add-material-button')?.focus())
}

const validate = () => {
  submitAttempted.value = true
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
  const valid = !formError.value && !Object.values(errors).some(Boolean) && !Object.keys(rowErrors.value).length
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
.material-outbound-editor :deep(.inventory-editor-header) {
  padding-block: 11px;
  color: #fff;
  border-bottom-color: #1b6954;
  background: linear-gradient(105deg, #0e473b, #14624d);
}
.material-outbound-editor :deep(.inventory-editor-heading) { color: #d9f7eb; }
.material-outbound-editor :deep(.inventory-editor-heading h2) { color: #fff; }
.material-outbound-editor :deep(.inventory-editor-heading .status-pill) {
  color: #d9f7eb;
  background: #ffffff1c;
  border: 1px solid #ffffff38;
}
.material-outbound-editor :deep(.inventory-editor-heading .status-draft) { color: #fff3ca; background: #8c681c55; }
.material-outbound-editor :deep(.inventory-editor-header .icon-button) { color: #e3f7ef; border-color: #ffffff52; background: #ffffff12; }
.material-outbound-editor :deep(.inventory-editor-header .icon-button:hover:not(:disabled)) { background: #ffffff24; }
.material-outbound-editor :deep(.inventory-editor-fields) {
  padding-block: 14px 10px;
  background: linear-gradient(180deg, #fbfdfc, #fff);
}
.material-outbound-editor :deep(.inventory-editor-fields > .field-stack:nth-child(-n+2) .form-field) {
  border-color: #b9d9cb;
  box-shadow: 0 0 0 2px #eaf7f1;
}
.material-outbound-editor :deep(.inventory-editor-fields > .field-stack:nth-child(-n+2) .form-field > span) {
  color: #0d6954;
  background: #eff9f4;
  font-weight: 650;
}
.outbound-state-banner {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  gap: 9px;
  margin: 0 14px 8px;
  padding: 9px 11px;
  border: 1px solid #d6e8df;
  border-radius: 7px;
  color: #275447;
  background: #f2faf6;
  font-size: 12px;
  line-height: 1.4;
}
.outbound-state-banner .state-icon { display: inline-grid; flex: 0 0 auto; place-items: center; margin-top: 1px; }
.outbound-state-banner > span:nth-child(2) { display: grid; min-width: 0; gap: 1px; }
.outbound-state-banner strong { color: #184638; font-weight: 700; }
.outbound-state-banner small { color: #527168; font-size: inherit; overflow-wrap: anywhere; }
.outbound-state-banner.is-loading { color: #3e6270; background: #f1f8fa; border-color: #d6e7ec; }
.outbound-state-banner.is-loading .state-icon { animation: outbound-spin .9s linear infinite; }
.outbound-state-banner.is-error,
.outbound-state-banner.is-submit-error { color: #963932; background: #fff3f1; border-color: #f0c7c2; }
.outbound-state-banner.is-error strong,
.outbound-state-banner.is-submit-error strong { color: #852c27; }
.outbound-state-banner.is-warning { color: #7d5a1d; background: #fff8e6; border-color: #ecd99d; }
.outbound-state-banner.is-warning strong { color: #704d13; }
.outbound-state-banner .retry-options { flex: 0 0 auto; margin: 0 0 0 auto; min-height: 30px; }
.outbound-validation {
  margin: 0 14px 8px;
  padding: 10px 12px;
  border: 1px solid #efc0bc;
  border-radius: 7px;
  color: #8e312c;
  background: #fff4f2;
}
.outbound-validation:focus-visible { outline: 2px solid #0f9f78; outline-offset: 2px; }
.validation-heading { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.outbound-validation ul { display: grid; gap: 3px; margin: 6px 0 0; padding-inline-start: 22px; }
.outbound-validation a { color: #9b3029; text-decoration: underline; text-underline-offset: 2px; }
.outbound-detail-heading {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 7px;
  padding: 10px 12px;
  border: 1px solid #d9e8e1;
  border-radius: 7px;
  background: #f7fbf9;
}
.outbound-detail-heading h3 { margin: 0; color: #173c31; font-size: 14px; }
.outbound-detail-heading h3 span { margin-inline-start: 6px; color: #0d6954; font-size: 12px; font-weight: 500; }
.outbound-detail-heading p { margin: 3px 0 0; color: #627871; font-size: 12px; }
.add-material-button { flex: 0 0 auto; min-height: 34px; }
.outbound-detail-empty { display: grid; justify-items: center; gap: 6px; padding: 32px 16px; color: #526578; }
.empty-detail-icon { display: grid; width: 46px; height: 46px; place-items: center; border-radius: 12px; color: #0d6954; background: #e7f5ef; }
.outbound-detail-empty strong { color: #183128; font-size: 14px; }
.outbound-detail-empty p { margin: 0; max-width: 420px; color: #687c77; font-size: 12px; text-align: center; }
.empty-detail-cell { padding: 0 !important; }
.button-spinner { animation: outbound-spin .9s linear infinite; }
.material-outbound-editor :deep(.detail-table tbody tr.row-invalid) { background: #fff8f7; }
.material-outbound-editor :deep(.detail-table .quantity-cell input:not(:placeholder-shown)) { background: #f8fcfa; }
.material-outbound-editor :deep(.detail-table tfoot) { font-variant-numeric: tabular-nums; }
.material-outbound-editor :deep(.stock-warning-cell) { color: #99442b; }
.material-outbound-editor :deep(.stock-warning) { display: block; margin-top: 2px; color: #a0442e; font-size: 10px; font-weight: 650; white-space: nowrap; }
@keyframes outbound-spin { to { transform: rotate(360deg); } }

@media (max-width: 620px) {
  .outbound-state-banner,
  .outbound-validation { margin-inline: 9px; }
  .outbound-state-banner { flex-wrap: wrap; }
  .outbound-state-banner .retry-options { width: 100%; margin-inline-start: 25px; }
  .outbound-detail-heading { align-items: stretch; flex-direction: column; padding: 9px; }
  .add-material-button { width: 100%; min-height: 40px; }
  .outbound-detail-empty { min-height: 150px; padding-inline: 9px; }
}
@media (pointer: coarse) {
  .material-outbound-editor :deep(.inventory-editor-header .icon-button),
  .material-outbound-editor :deep(.row-button) { min-width: 40px; min-height: 40px; }
  .material-outbound-editor :deep(.inventory-editor-footer .btn) { min-height: 42px; }
}
@media (prefers-reduced-motion: reduce) {
  .outbound-state-banner.is-loading .state-icon,
  .button-spinner { animation: none; }
}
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
