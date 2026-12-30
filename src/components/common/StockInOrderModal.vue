<template>
  <InventoryDocumentEditor
    v-if="visibleState"
    class="stock-in-sheet"
    :title="isEdit ? '编辑入库单' : '新建入库单'"
    :title-id="modalTitleId"
    :status="completionPending ? 'incomplete' : form.status"
    :status-label="statusLabel"
    :busy="saving || loadingOptions"
    :close-disabled="saving"
    close-label="关闭入库单"
    detail-label="入库明细"
    :detail-min-width="(showAttributeColumn ? 1250 : 1160) + (showLineWarehouseColumn ? 126 : 0)"
    :detail-table-layout="detailTableLayout"
    @close="requestClose"
  >
    <template #fields>
      <div class="field-stack">
        <label class="form-field" :class="{ invalid: errors.storeId }">
          <span>门店 <em>*</em></span>
          <input v-if="isLinkedInbound" :value="selectedStoreName || `门店 ${form.storeId}`" readonly />
          <select v-else v-model="form.storeId" :disabled="saving || loadingOptions || (isEdit && selectedStoreUnavailable)" @change="handleStoreChange">
            <option value="">请选择门店</option>
            <option v-if="isEdit && selectedStoreUnavailable" :value="form.storeId" disabled>{{ selectedStoreName || `门店 ${form.storeId}` }}（当前单据门店）</option>
            <option v-for="store in activeStores" :key="store.id" :value="store.id">{{ store.name }}</option>
          </select>
        </label>
        <small v-if="errors.storeId" class="field-error">{{ errors.storeId }}</small>
      </div>
      <div class="field-stack">
        <label class="form-field" :class="{ invalid: errors.warehouseId }">
          <span>目标仓库 <em>*</em></span>
          <select v-model="form.warehouseId" :disabled="saving || loadingOptions" @change="handleWarehouseChange">
            <option value="">请选择仓库</option>
            <option v-for="warehouse in filteredWarehouses" :key="warehouse.id" :value="warehouse.id">{{ warehouse.name }}</option>
          </select>
        </label>
        <small v-if="errors.warehouseId" class="field-error">{{ errors.warehouseId }}</small>
      </div>
      <div class="field-stack">
        <label class="form-field" :class="{ invalid: errors.documentDate }">
          <span>单据日期 <em>*</em></span>
          <input v-model="form.documentDate" type="date" :disabled="saving" />
        </label>
        <small v-if="errors.documentDate" class="field-error">{{ errors.documentDate }}</small>
      </div>
      <label class="form-field"><span>入库单号</span><input :value="form.documentNo" type="text" placeholder="提交审核时自动生成" readonly /></label>
      <label class="form-field"><span>入库类型</span><input :value="typeLabel" type="text" readonly /></label>
      <div v-if="isRawMaterial" class="field-stack">
        <label class="form-field" :class="{ invalid: errors.supplierId }">
          <span>供应商 <em>*</em></span>
          <select v-model="form.supplierId" :disabled="saving || loadingOptions">
            <option value="">请选择供应商</option>
            <option v-for="supplier in filteredSuppliers" :key="supplier.id" :value="supplier.id">{{ supplier.name || supplier.supplierName }}</option>
          </select>
        </label>
        <small v-if="errors.supplierId" class="field-error">{{ errors.supplierId }}</small>
      </div>
      <label v-if="isLinkedInbound || sourceMaterialOutboundNo" class="form-field">
        <span>原材料出库来源</span><input :value="sourceMaterialOutboundNo || `#${sourceMaterialOutboundId}`" type="text" readonly />
      </label>
    </template>

    <template #notice>
      <p v-if="loadingOptions" class="stock-in-notice" role="status">正在加载入库资料…</p>
      <p v-else-if="isLinkedInbound && !filteredWarehouses.length" class="stock-in-notice notice-error" role="status">
        当前门店没有可选择的入库仓库，请检查仓库状态或权限。
      </p>
      <p v-else-if="completionPending" class="stock-in-notice" role="status">请核对目标仓库和成品明细，补齐后提交审核。</p>
      <p v-if="sourceDeletionPending" class="stock-in-notice stock-in-workflow-warning" role="status">
        原料单正在审批作废。可以暂存和提交，作废审批结束前不能审核入库。
      </p>
      <p v-if="isLinkedInbound && activeInitialData?.returnReason" class="stock-in-notice stock-in-workflow-warning">
        退回原因：{{ activeInitialData.returnReason }}
      </p>
      <p v-if="isLinkedInbound && activeInitialData?.draftSavedAt" class="stock-in-notice stock-in-workflow-meta">
        最近暂存：{{ activeInitialData.draftSavedBy || '—' }} · {{ formatWorkflowTime(activeInitialData.draftSavedAt) }}
      </p>
      <p v-if="completionPending" class="stock-in-notice stock-in-workflow-meta">实收数量须明确填写。实收为 0 的明细无需批次，正数要填写实际批次。</p>
      <p v-if="showLineWarehouseColumn" class="stock-in-notice">单独指定的明细仓库保持不变；其余明细使用单据的目标仓库。</p>
      <p v-if="notice.visible" :class="['stock-in-notice', `notice-${notice.type}`]" :role="notice.type === 'error' ? 'alert' : 'status'">{{ notice.message }}</p>
    </template>

    <template #detail-toolbar>
      <div v-if="selectedRows.length || !form.items.length" class="detail-actions">
        <button v-if="!form.items.length" type="button" class="btn" :disabled="saving" @click="addRow()"><Plus :size="15" aria-hidden="true" />添加明细行</button>
        <button v-if="selectedRows.length" type="button" class="btn danger-outline" :disabled="saving" @click="removeSelectedRows">批量删除（{{ selectedRows.length }}）</button>
      </div>
      <p v-if="errors.items" class="table-error" role="alert" tabindex="-1">{{ errors.items }}</p>
    </template>
    <template #detail>
      <colgroup>
        <col class="check-col" data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" />
        <col class="index-col" data-column-key="index" data-column-fixed="start" data-column-hideable="false" data-resizable="false" />
        <col class="action-col" data-column-key="actions" data-column-fixed="start" data-column-hideable="false" data-resizable="false" />
        <col class="material-col" data-column-key="product" data-column-hideable="false" data-min-width="114" />
        <col class="model-col" data-column-key="model" data-column-hideable="false" data-min-width="68" />
        <col v-if="showAttributeColumn" class="variant-col" data-column-key="attribute" data-column-hideable="false" data-min-width="88" />
        <col class="unit-col" data-column-key="unit" data-column-hideable="false" />
        <col class="number-col" data-column-key="expected-quantity" data-column-hideable="false" data-min-width="70" />
        <col class="number-col" data-column-key="received-quantity" data-column-hideable="false" data-min-width="76" />
        <col v-if="showLineWarehouseColumn" class="line-warehouse-col" data-column-key="line-warehouse" data-column-hideable="false" data-min-width="108" />
        <col class="bin-col" data-column-key="bin" data-column-hideable="false" data-min-width="68" />
        <col class="batch-col" data-column-key="batch" data-column-hideable="false" data-min-width="76" />
        <col class="number-col" data-column-key="unit-price" data-column-hideable="false" data-min-width="62" />
        <col class="tax-col" data-column-key="tax" data-column-hideable="false" data-min-width="58" />
        <col class="money-col" data-column-key="total-amount" data-column-hideable="false" data-min-width="78" />
        <col class="remark-col" data-column-key="remark" data-column-hideable="false" data-min-width="72" />
      </colgroup>
      <thead>
        <tr>
          <th scope="col" class="center"><input type="checkbox" aria-label="选择全部入库行" :disabled="saving || !hasBulkRows" :checked="allRowsSelected" :indeterminate="selectedRows.length > 0 && !allRowsSelected" @change="toggleAllRows" /></th>
          <th scope="col" class="center">序号</th><th scope="col" class="center">操作</th>
          <th scope="col">{{ isRawMaterial ? '物料信息' : '商品信息' }} <em>*</em></th><th scope="col">型号编码</th>
          <th v-if="showAttributeColumn" scope="col">属性规格</th><th scope="col">单位</th>
          <th scope="col" class="numeric">应收数量</th><th scope="col" class="numeric">实收数量 <em>*</em></th>
          <th v-if="showLineWarehouseColumn" scope="col">明细仓库</th><th scope="col">货位编码</th><th scope="col">批次号 <em v-if="!isLinkedInbound">*</em></th><th scope="col" class="numeric">单价</th>
          <th scope="col">税率</th><th scope="col" class="numeric">价税合计</th><th scope="col">行备注</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, index) in form.items" :key="row._key" :class="{ 'row-invalid': rowErrors[index], 'row-pristine': !rowHasContent(row) }" :title="rowErrors[index] || undefined">
          <td class="center"><input v-model="selectedRows" type="checkbox" :value="row._key" :aria-label="`选择第 ${index + 1} 行`" :disabled="saving || !rowHasContent(row)" /></td>
          <td class="center row-index">{{ index + 1 }}</td>
          <td class="center">
            <InventoryDocumentRowActions :index="index" :disabled="saving" @insert="addRow(index)" @remove="removeRow(index)" />
          </td>
          <td>
            <button type="button" class="product-trigger" :class="{ 'has-product': row.productId }" :data-inbound-product-key="row._key"
              :aria-label="`第 ${index + 1} 行选择${isRawMaterial ? '物料' : '商品'}${row.name ? `（${row.name}）` : ''}`"
              :aria-expanded="pickerRowKey === row._key" aria-haspopup="dialog" :aria-controls="pickerRowKey === row._key ? `${modalTitleId}-picker` : undefined"
              :aria-describedby="!row.productId && rowErrors[index] ? `${row._key}-error` : undefined"
              :disabled="saving || loadingOptions" :title="row.name || undefined"
              @click="openPicker(row, $event)" @keydown.down.prevent="openPicker(row, $event)">
              <span class="cell-text">{{ row.name }}</span>
              <Search :size="13" aria-hidden="true" />
            </button>
            <small v-if="row.code" class="row-code cell-text" :title="row.code">{{ row.code }}</small>
            <small v-if="!row.productId && rowErrors[index]" :id="`${row._key}-error`" class="row-error" role="alert">{{ rowErrors[index] }}</small>
          </td>
          <td><span class="cell-text" :title="row.specification">{{ row.specification }}</span></td>
          <td v-if="showAttributeColumn">
            <select v-if="row.productId && variantsForRow(row).length" v-model="row.variantId" :class="{ invalid: rowErrors[index]?.includes('属性') }"
              :disabled="saving" :aria-required="variantRequired(row)" :aria-label="`第 ${index + 1} 行商品属性`" :aria-invalid="Boolean(rowErrors[index]?.includes('属性'))"
              :aria-describedby="rowErrors[index]?.includes('属性') ? `${row._key}-error` : undefined" @change="selectVariant(row, index)">
              <option value="">{{ variantRequired(row) ? '请选择属性' : '无' }}</option>
              <option v-for="variant in variantsForRow(row)" :key="variant.id" :value="String(variant.id)">{{ variant.name }}{{ variant.enabled === false ? '（已停用）' : '' }}</option>
            </select>
            <span v-else-if="row.productId" class="cell-text" :title="row.variantName">{{ row.variantName || '无' }}</span>
            <small v-if="rowErrors[index]?.includes('属性')" :id="`${row._key}-error`" class="row-error" role="alert">{{ rowErrors[index] }}</small>
          </td>
          <td><span class="cell-text" :title="row.unit">{{ row.unit }}</span></td>
          <td class="numeric" :class="{ 'linked-quantity': isLinkedInbound }">{{ row.productId && row.expectedQty != null && row.expectedQty !== '' ? formatQuantity(row.expectedQty) : '' }}</td>
          <td class="numeric quantity-cell">
            <input v-model.number="row.receivedQty" type="number" min="0" :step="isLinkedInbound ? 'any' : '0.01'" inputmode="decimal" :placeholder="row.productId ? '填数量' : ''"
              :data-inbound-quantity-key="row._key" :aria-label="`第 ${index + 1} 行实收数量`" :disabled="saving"
              :aria-invalid="Boolean(rowErrors[index]?.includes('实收'))" :aria-describedby="rowErrors[index]?.includes('实收') ? `${row._key}-error` : undefined"
              :class="{ invalid: rowErrors[index]?.includes('实收') }" @input="normalizeQuantity(row, index)" />
            <small v-if="rowErrors[index]?.includes('实收')" :id="`${row._key}-error`" class="row-error" role="alert">{{ rowErrors[index] }}</small>
          </td>
          <td v-if="showLineWarehouseColumn">
            <select v-if="row.productId" v-model="row.warehouseOverrideId" :aria-label="`第 ${index + 1} 行明细仓库`"
              :disabled="saving || loadingOptions" :class="{ invalid: rowErrors[index]?.includes('仓库') }"
              :aria-invalid="Boolean(rowErrors[index]?.includes('仓库'))" :aria-describedby="rowErrors[index]?.includes('仓库') ? `${row._key}-error` : undefined"
              @change="clearRowWarehouseError(index)">
              <option value="">随目标仓库</option>
              <option v-if="row.warehouseOverrideId && !warehouseAvailable(row.warehouseOverrideId)" :value="row.warehouseOverrideId" disabled>仓库 {{ row.warehouseOverrideId }}（不可用）</option>
              <option v-for="warehouse in filteredWarehouses" :key="warehouse.id" :value="String(warehouse.id)">{{ warehouse.name }}</option>
            </select>
            <small v-if="rowErrors[index]?.includes('仓库')" :id="`${row._key}-error`" class="row-error" role="alert">{{ rowErrors[index] }}</small>
          </td>
          <td><input v-model.trim="row.binCode" type="text" :placeholder="row.productId ? '货位' : ''" :aria-label="`第 ${index + 1} 行货位编码`" :disabled="saving" /></td>
          <td>
            <input v-model.trim="row.batchNo" type="text" :placeholder="row.productId && (!isLinkedInbound || row.receivedQty > 0) ? '必填' : ''" :aria-label="`第 ${index + 1} 行批次号`"
              :disabled="saving" :class="{ invalid: rowErrors[index]?.includes('批次') }" :aria-invalid="Boolean(rowErrors[index]?.includes('批次'))"
              :aria-describedby="rowErrors[index]?.includes('批次') ? `${row._key}-error` : undefined" />
            <small v-if="rowErrors[index]?.includes('批次')" :id="`${row._key}-error`" class="row-error" role="alert">{{ rowErrors[index] }}</small>
          </td>
          <td class="numeric"><input v-model.number="row.unitPrice" type="number" min="0" step="0.0001" inputmode="decimal"
            :aria-label="`第 ${index + 1} 行单价`" :disabled="saving" @input="normalizePrice(row)" /></td>
          <td><select v-model.number="row.taxRate" :aria-label="`第 ${index + 1} 行税率`" :disabled="saving">
            <option v-for="rate in taxRates" :key="rate" :value="rate">{{ rate }}%</option>
          </select></td>
          <td class="numeric">{{ row.productId ? formatMoney(rowTotal(row)) : '' }}</td>
          <td><input v-model.trim="row.remark" type="text" maxlength="500" :aria-label="`第 ${index + 1} 行备注`" :title="row.remark" :disabled="saving" /></td>
        </tr>
        <tr v-if="!form.items.length"><td :colspan="14 + Number(showAttributeColumn) + Number(showLineWarehouseColumn)" class="empty-detail">暂无入库明细，点击「添加明细行」开始录入。</td></tr>
      </tbody>
      <tfoot>
        <tr>
          <th scope="row" :colspan="7 + Number(showAttributeColumn)">合计 <small>已录入 {{ enteredRowCount }} 行</small></th>
          <td class="numeric quantity-total" :class="{ 'linked-quantity': isLinkedInbound }">{{ formatQuantity(summary.totalQuantity) }}</td><td :colspan="3 + Number(showLineWarehouseColumn)"></td>
          <td class="numeric" :aria-label="`总税额 ¥${formatMoney(summary.totalTax)}`"><small class="tax-total-label">总税额</small>¥{{ formatMoney(summary.totalTax) }}</td>
          <td class="numeric">¥{{ formatMoney(summary.totalAmount) }}</td><td></td>
        </tr>
      </tfoot>
    </template>

    <template #extra>
      <div v-if="zeroReceipt" class="zero-receipt-reason field-stack">
        <label class="form-field" :class="{ invalid: errors.zeroReason }">
          <span>零产出原因 <em>*</em></span>
          <input v-model.trim="form.zeroReason" type="text" maxlength="500" :disabled="saving"
            aria-required="true" :aria-invalid="Boolean(errors.zeroReason)"
            :aria-describedby="`${modalTitleId}-zero-hint${errors.zeroReason ? ` ${modalTitleId}-zero-error` : ''}`"
            @input="errors.zeroReason = ''" />
        </label>
        <small v-if="errors.zeroReason" :id="`${modalTitleId}-zero-error`" class="field-error" role="alert">{{ errors.zeroReason }}</small>
        <small :id="`${modalTitleId}-zero-hint`">所有明细实收为 0。审核后保留正式入库单，库存不变。</small>
      </div>
      <div class="stock-in-quality">
        <button type="button" class="btn quality-toggle" :aria-expanded="qualityOpen" :aria-controls="`${modalTitleId}-quality`" @click="qualityOpen = !qualityOpen">
          <ChevronDown :size="15" aria-hidden="true" />质检与附件
          <small v-if="form.attachments.length">{{ form.attachments.length }} 个附件</small>
        </button>
        <div v-show="qualityOpen" :id="`${modalTitleId}-quality`" class="stock-in-quality-body">
          <label class="form-field"><span>检验员</span><input v-model.trim="form.inspector" type="text" placeholder="选填" :disabled="saving" /></label>
          <label class="form-field"><span>质检单号</span><input v-model.trim="form.qualityNo" type="text" placeholder="选填" :disabled="saving" /></label>
          <div class="field-stack">
            <label class="form-field attachment-field"><span>{{ isLinkedInbound ? '添加附件' : '附件' }}</span><input type="file" multiple accept="image/*,.pdf" :disabled="saving" @change="handleFiles" /></label>
            <ul v-if="isLinkedInbound && form.attachments.length" class="attachment-list attachment-items">
              <li v-for="(file, index) in form.attachments" :key="index">
                <span>{{ attachmentName(file) }}</span>
                <button type="button" class="btn attachment-remove" :aria-label="`移除附件 ${attachmentName(file)}`" :disabled="saving" @click="form.attachments.splice(index, 1)">
                  <X :size="12" aria-hidden="true" />
                </button>
              </li>
            </ul>
            <small v-else-if="form.attachments.length" class="attachment-list">{{ form.attachments.map(attachmentName).join('、') }}</small>
          </div>
        </div>
      </div>
    </template>

    <template #footer-fields>
      <label class="form-field clerk-field"><span>制单人</span><input :value="creatorName" type="text" readonly /></label>
      <label class="form-field remark-field"><span>单据备注</span><input v-model.trim="form.remark" type="text" :maxlength="isLinkedInbound ? 500 : 200" placeholder="可选填" :disabled="saving" /></label>
    </template>
    <template #actions>
      <button type="button" class="btn" :disabled="saving || loadingOptions" @click="requestClose">取消 / 关闭</button>
      <button v-if="canSave" type="button" class="btn secondary" :disabled="saving || loadingOptions" @click="saveDraft">
        {{ saving && savingDraft ? '暂存中…' : '暂存草稿' }}
      </button>
      <button v-if="canSave" type="button" class="btn primary" :disabled="saving || loadingOptions" @click="submitReview">
        {{ saving && !savingDraft ? '处理中…' : '提交审核' }}
      </button>
    </template>

    <InventoryDocumentProductPicker
      :id="`${modalTitleId}-picker`"
      ref="picker"
      v-model:active-key="pickerRowKey"
      panel-class="stock-in-picker"
      :products="availableProducts"
      :busy="saving || productsLoading"
      :material="isRawMaterial"
      :can-clear="form.items.some(row => row._key === pickerRowKey && row.productId)"
      @select="selectPickerProduct"
      @clear="clearPickerProduct"
    />

    <Teleport to="body">
      <div v-if="confirmCloseVisible" class="inner-confirm-overlay inventory-editor-confirm" @click.self="cancelDiscard" @keydown.esc.prevent="cancelDiscard">
        <div class="inner-confirm" role="alertdialog" aria-modal="true" :aria-labelledby="`${modalTitleId}-discard`" :aria-describedby="`${modalTitleId}-discard-description`" @keydown.tab.prevent="cycleDiscardFocus">
          <h3 :id="`${modalTitleId}-discard`">确定关闭入库单？</h3>
          <p :id="`${modalTitleId}-discard-description`">当前表单有未保存的修改，关闭后内容将丢失。</p>
          <div class="confirm-actions">
            <button ref="discardCancel" type="button" class="btn" @click="cancelDiscard">继续编辑</button>
            <button type="button" class="btn danger" @click="acceptDiscard">放弃修改</button>
          </div>
        </div>
      </div>
    </Teleport>
  </InventoryDocumentEditor>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ChevronDown, Plus, Search, X } from '@lucide/vue'
import request from '@/api/request'
import InventoryDocumentEditor from '@/components/admin/inventory/InventoryDocumentEditor.vue'
import InventoryDocumentProductPicker from '@/components/admin/inventory/InventoryDocumentProductPicker.vue'
import InventoryDocumentRowActions from '@/components/admin/inventory/InventoryDocumentRowActions.vue'
import { canAccessScope } from '@/utils/accessControl'
import { filterActiveStores } from '@/utils/storeHelper'
import { useStockDraftStore } from '@/stores/stockDraft'
import { useUserStore } from '@/stores/user'
import { formatProductionInboundQuantity, formatWorkflowTime } from '@/utils/productionInboundWorkflow'

const stockDraftStore = useStockDraftStore()
const userStore = useUserStore()
const canEditForm = computed(() => userStore.hasPerm(`admin.inventory.stock_inbound.${isEdit.value ? 'edit' : 'create'}`))
const canSave = computed(() => canEditForm.value && (!isLinkedInbound.value || completionPending.value))

const emit = defineEmits(['close', 'draft-saved'])

const modalTitleId = `stock-in-title-${Math.random().toString(36).slice(2)}`
const visibleState = ref(false)
const activeType = ref('raw-material')
const activeMode = ref('create')
const activeInitialData = ref(null)
const saving = ref(false)
const savingDraft = ref(false)
const loadingOptions = ref(false)
const productsLoading = loadingOptions
const confirmCloseVisible = ref(false)
const discardCancel = ref(null)
const qualityOpen = ref(false)
const selectedRows = ref([])
const snapshot = ref('')
const stores = ref([])
const warehouses = ref([])
const products = ref([])
const rawProducts = ref([])
const suppliers = ref([])
const units = ref([])
const notice = reactive({ visible: false, type: 'success', message: '' })
const completionPending = ref(false)
const reviewSubmitted = ref(false)
const errors = reactive({ storeId: '', documentDate: '', warehouseId: '', supplierId: '', items: '', zeroReason: '' })
const rowErrors = ref([])
const taxRates = [0, 6, 9, 13]
const minimumRows = 6
const defaultTaxRate = 13

const picker = ref(null)
const pickerRowKey = ref('')
let discardIntent = ''
let discardRestoreFocus = null
let routeLeavePromise = null
let resolveRouteLeave = null
let returnTimer
let noticeTimer

const blankRow = () => ({
  _key: `row-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
  productId: '',
  code: '',
  name: '',
  specification: '',
  variantId: '',
  variantName: '',
  unit: '',
  expectedQty: null,
  receivedQty: null,
  warehouseOverrideId: '',
  binCode: '',
  batchNo: '',
  unitPrice: null,
  taxRate: defaultTaxRate,
  currentStock: 0,
  remark: ''
})

const today = () => {
  const date = new Date()
  const offset = date.getTimezoneOffset()
  return new Date(date.getTime() - offset * 60000).toISOString().slice(0, 10)
}

const defaultForm = () => ({
  storeId: '',
  documentNo: '',
  documentDate: today(),
  warehouseId: '',
  supplierId: '',
  workshop: '',
  inspector: '',
  qualityNo: '',
  zeroReason: '',
  remark: '',
  attachments: [],
  status: 'draft',
  items: Array.from({ length: minimumRows }, blankRow)
})

const form = reactive(defaultForm())

const normalizedType = (value) => {
  const text = String(value || '').toLowerCase()
  return text === 'finished' || text === 'finished-product' || text === 'product' || text === 'goods'
    ? 'finished-product'
    : 'raw-material'
}

const isRawMaterial = computed(() => normalizedType(activeType.value) === 'raw-material')
const typeLabel = computed(() => isRawMaterial.value ? '原材料采购入库' : '成品生产完工入库')
const isEdit = computed(() => activeMode.value === 'edit' || Boolean(activeInitialData.value?.id))
const creatorName = computed(() => {
  if (!isEdit.value) return userStore.name || userStore.username || '—'
  const source = activeInitialData.value || {}
  return source.creatorName || source.creator || source.createdBy || source.created_by || (isLinkedInbound.value ? '系统生成' : '—')
})
const draftEntry = computed(() => {
  const entry = isEdit.value ? `edit:${activeInitialData.value?.id}` : `new:${normalizedType(activeType.value)}`
  return JSON.stringify([userStore.id ?? userStore.username, entry])
})
const documentVersion = computed(() => activeInitialData.value?.version ?? activeInitialData.value?.updatedAt ?? null)
const sourceMaterialOutboundId = computed(() => activeInitialData.value?.sourceMaterialOutboundId
  ?? activeInitialData.value?.source_material_outbound_id
  ?? activeInitialData.value?.materialOutboundId
  ?? activeInitialData.value?.material_outbound_id
  ?? null)
const isLinkedInbound = computed(() => Boolean(sourceMaterialOutboundId.value))
const sourceDeletionPending = computed(() => isLinkedInbound.value && activeInitialData.value?.sourceDeletionPending === true)
const sourceStoreId = computed(() => activeInitialData.value?.storeId ?? activeInitialData.value?.store_id ?? '')
const sourceMaterialOutboundNo = computed(() => String(
  activeInitialData.value?.sourceMaterialOutboundNo
  ?? activeInitialData.value?.source_material_outbound_no
  ?? activeInitialData.value?.materialOutboundNo
  ?? activeInitialData.value?.material_outbound_no
  ?? ''
))
const lineWarehouseOverride = (item) => {
  if (!isLinkedInbound.value) return ''
  if (item.warehouseOverrideId != null) return String(item.warehouseOverrideId)
  const itemWarehouse = item.warehouseId ?? item.warehouse_id
  const sourceWarehouse = activeInitialData.value?.warehouseId ?? activeInitialData.value?.warehouse_id
  return itemWarehouse && String(itemWarehouse) !== String(sourceWarehouse) ? String(itemWarehouse) : ''
}
const showLineWarehouseColumn = computed(() => isLinkedInbound.value
  && ((activeInitialData.value?.items || []).some(item => lineWarehouseOverride(item))
    || form.items.some(row => row.warehouseOverrideId)))
const productSource = computed(() => isRawMaterial.value ? rawProducts.value : products.value)
const showAttributeColumn = computed(() => productSource.value.some(item => item.attributeStockMerged === false)
  || form.items.some(row => row.variantId || row.variantName))
const detailTableLayout = computed(() => isLinkedInbound.value ? {
  storageKey: 'inventory-finished-inbound-entry-lines',
  resizeMode: 'fit',
  minWidth: 44,
  structureKey: JSON.stringify([showAttributeColumn.value, showLineWarehouseColumn.value, ...form.items.map(row => row._key)])
} : null)
const activeStores = computed(() => filterActiveStores(stores.value))
const selectedStore = computed(() => stores.value.find(item => String(item.id) === String(form.storeId)))
const selectedStoreName = computed(() => selectedStore.value?.name || '')
const selectedStoreUnavailable = computed(() => Boolean(form.storeId) &&
  !activeStores.value.some(item => String(item.id) === String(form.storeId)))
const belongsToStore = (item, storeId) => {
  if (!storeId) return true
  const itemStoreId = item.storeId ?? item.store_id
  let storeIds = item.storeIds ?? item.store_ids
  if (typeof storeIds === 'string') {
    try { storeIds = JSON.parse(storeIds) } catch { storeIds = storeIds.split(',').map(value => value.trim()).filter(Boolean) }
  }
  if (itemStoreId !== undefined && itemStoreId !== null && itemStoreId !== '') {
    return String(itemStoreId) === String(storeId)
  }
  if (Array.isArray(storeIds)) {
    return storeIds.some(id => String(id) === String(storeId))
  }
  return false
}
const availableProducts = computed(() => productSource.value.filter(item => belongsToStore(item, form.storeId)))
const filteredSuppliers = computed(() => {
  if (!form.storeId) return suppliers.value
  return suppliers.value.filter(item => belongsToStore(item, form.storeId))
})
const filteredWarehouses = computed(() => {
  return warehouses.value.filter(item => {
    if (form.storeId && String(item.storeId ?? item.store_id) !== String(form.storeId)) return false
    return !isLinkedInbound.value || ((item.status || 'active') === 'active' && canAccessScope(userStore, 'warehouse', item.id))
  })
})
const warehouseAvailable = id => filteredWarehouses.value.some(warehouse => String(warehouse.id) === String(id))
const statusLabel = computed(() => completionPending.value ? '待补齐' : reviewSubmitted.value ? '待审核' : ({
  draft: '草稿',
  posted: '已过账',
  cancelled: '已作废'
}[form.status] || '草稿'))
const hasValue = value => value !== undefined && value !== null && String(value).trim() !== ''
const hasQuantity = value => (typeof value === 'number' || (typeof value === 'string' && Boolean(value.trim())))
  && Number.isFinite(Number(value))
const rowHasContent = row => [row.productId, row.code, row.name, row.variantId, row.variantName, row.expectedQty,
  row.receivedQty, row.warehouseOverrideId, row.binCode, row.batchNo, row.unitPrice, row.remark].some(hasValue)
  || Number(row.taxRate) !== defaultTaxRate
const receiptRows = computed(() => form.items.filter(row => row.productId))
const zeroReceipt = computed(() => {
  if (!isLinkedInbound.value) return false
  const rows = receiptRows.value
  return rows.length > 0 && rows.every(row => hasQuantity(row.receivedQty) && Number(row.receivedQty) === 0)
})
const enteredRowCount = computed(() => receiptRows.value.length)
const bulkRows = computed(() => form.items.filter(rowHasContent))
const hasBulkRows = computed(() => bulkRows.value.length > 0)
const allRowsSelected = computed(() => {
  return hasBulkRows.value && bulkRows.value.every(row => selectedRows.value.includes(row._key))
})

const round = (value, digits = 2) => {
  const factor = 10 ** digits
  return Math.round((Number(value) + Number.EPSILON) * factor) / factor
}
const toNumber = value => Number.isFinite(Number(value)) ? Number(value) : 0
const rowTax = row => round(toNumber(row.receivedQty) * toNumber(row.unitPrice) * (toNumber(row.taxRate) / 100), 2)
const rowTotal = row => round(toNumber(row.receivedQty) * toNumber(row.unitPrice) + rowTax(row), 2)
const summary = computed(() => receiptRows.value.reduce((total, row) => {
  const quantity = (total.totalQuantity ?? 0) + toNumber(row.receivedQty)
  return {
    totalQuantity: isLinkedInbound.value
      ? (hasQuantity(row.receivedQty) ? quantity : total.totalQuantity)
      : round(quantity, 2),
    totalTax: round(total.totalTax + rowTax(row), 2),
    totalAmount: round(total.totalAmount + rowTotal(row), 2)
  }
}, { totalQuantity: isLinkedInbound.value ? null : 0, totalTax: 0, totalAmount: 0 }))
const formatMoney = value => toNumber(value).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const formatQuantity = value => isLinkedInbound.value ? formatProductionInboundQuantity(value, '')
  : toNumber(value).toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })

const clearErrors = () => {
  errors.storeId = ''
  errors.documentDate = ''
  errors.warehouseId = ''
  errors.supplierId = ''
  errors.items = ''
  errors.zeroReason = ''
  rowErrors.value = []
}

const fillBlankRows = () => {
  while (form.items.length < minimumRows) form.items.push(blankRow())
}

const attachmentName = file => file?.name || file?.fileName || (typeof file === 'string' ? file : '附件')
const copyAttachment = file => typeof file === 'object' ? { ...file } : file

const setForm = (data = null) => {
  const base = defaultForm()
  const source = data || {}
  Object.assign(form, base, {
    storeId: isLinkedInbound.value ? sourceStoreId.value : (source.storeId ?? source.store_id ?? ''),
    documentNo: source.documentNo || source.document_no || base.documentNo,
    documentDate: String(isLinkedInbound.value ? (source.documentDate ?? source.document_date ?? base.documentDate)
      : (source.documentDate || source.document_date || base.documentDate)).slice(0, 10),
    warehouseId: source.warehouseId ?? source.warehouse_id ?? '',
    supplierId: source.supplierId ?? source.supplier_id ?? '',
    workshop: source.workshop || source.productionWorkshop || '',
    inspector: source.inspector || '',
    qualityNo: source.qualityNo || source.quality_no || '',
    zeroReason: source.zeroReason || '',
    remark: source.remark || '',
    attachments: Array.isArray(source.attachments) ? source.attachments.filter(Boolean).map(copyAttachment) : [],
    status: source.status || 'draft',
    items: Array.isArray(source.items) ? source.items.map(itemValue => normalizeRow(itemValue)) : []
  })
  fillBlankRows()
  qualityOpen.value = Boolean(form.inspector || form.qualityNo || form.attachments.length)
  completionPending.value = isLinkedInbound.value && activeInitialData.value?.needsCompletion === true
  reviewSubmitted.value = isEdit.value && !completionPending.value
    && ['draft', 'pending', 'reviewing'].includes(String(activeInitialData.value?.status || '').toLowerCase())
  selectedRows.value = []
  clearErrors()
  snapshot.value = JSON.stringify(serializableForm())
}

const normalizeRow = (value = {}) => ({
  ...blankRow(),
  _key: value._key || `row-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
  productId: value.productId ?? value.product_id ?? '',
  code: value.code || value.productCode || value.product_code || '',
  name: value.name || value.productName || value.product_name || '',
  specification: value.specification || value.spec || '',
  variantId: (value.variantId ?? value.variant_id) || '',
  variantName: value.variantName || value.variant_name || '',
  unit: value.unit || value.unitName || '',
  expectedQty: value.expectedQty ?? value.expected_qty ?? value.receivableQty ?? null,
  receivedQty: value.receivedQty ?? value.received_qty ?? value.quantity ?? null,
  warehouseOverrideId: lineWarehouseOverride(value),
  binCode: value.binCode || value.bin_code || '',
  batchNo: value.batchNo ?? value.batch_no ?? (!isLinkedInbound.value && (value.productId || value.product_id) ? today() : ''),
  unitPrice: value.unitPrice ?? value.unit_price ?? value.price ?? null,
  taxRate: value.taxRate ?? value.tax_rate ?? defaultTaxRate,
  currentStock: value.currentStock ?? value.current_stock ?? 0,
  remark: value.remark || '',
  _defaultBatchNo: value._defaultBatchNo,
  _defaultUnitPrice: value._defaultUnitPrice
})

const serializableForm = () => ({
  storeId: form.storeId,
  documentNo: form.documentNo,
  documentDate: form.documentDate,
  warehouseId: form.warehouseId,
  supplierId: form.supplierId,
  workshop: form.workshop,
  inspector: form.inspector,
  qualityNo: form.qualityNo,
  zeroReason: form.zeroReason,
  remark: form.remark,
  status: form.status,
  attachments: form.attachments.map(copyAttachment),
  items: form.items.filter(rowHasContent).map(row => ({ ...row, totalAmount: rowTotal(row), taxAmount: rowTax(row) }))
})

const isDirty = computed(() => JSON.stringify(serializableForm()) !== snapshot.value)

const loadData = async () => {
  const calls = [
    request({ url: '/stores', method: 'GET' }),
    request({
      url: '/warehouses',
      method: 'GET',
      params: form.storeId ? { storeId: form.storeId } : undefined
    }),
    request({ url: isRawMaterial.value ? '/raw-material-products' : '/products', method: 'GET' }),
    request({ url: '/products/units/measurements', method: 'GET' }),
    request({
      url: '/suppliers',
      method: 'GET',
      params: form.storeId ? { storeId: form.storeId, status: 'active' } : { status: 'active' }
    })
  ]
  const results = await Promise.allSettled(calls)
  const valueAt = index => results[index].status === 'fulfilled' ? results[index].value : []
  stores.value = Array.isArray(valueAt(0)) ? valueAt(0) : []
  warehouses.value = Array.isArray(valueAt(1)) ? valueAt(1) : []
  if (isRawMaterial.value) rawProducts.value = Array.isArray(valueAt(2)) ? valueAt(2) : []
  else products.value = Array.isArray(valueAt(2)) ? valueAt(2) : []
  units.value = Array.isArray(valueAt(3)) ? valueAt(3) : (valueAt(3)?.measurements || [])
  suppliers.value = Array.isArray(valueAt(4)) ? valueAt(4) : []
  const pristine = !isDirty.value
  if (isLinkedInbound.value && results[1].status === 'fulfilled' && Array.isArray(results[1].value)
    && form.warehouseId && !warehouseAvailable(form.warehouseId)) {
    form.warehouseId = ''
    showNotice('原目标仓库已不可用，请重新选择入库仓库。', 'error')
  }
  hydrateRows()
  if (pristine) snapshot.value = JSON.stringify(serializableForm())
}

const hydrateRows = () => {
  form.items.forEach(row => {
    if (row.productId) handleProductChange(row, false)
  })
}

const handleStoreChange = () => {
  if (isLinkedInbound.value) return
  closePicker()
  const valid = filteredWarehouses.value.some(item => String(item.id) === String(form.warehouseId))
  if (!valid) form.warehouseId = ''
  const supplierValid = filteredSuppliers.value.some(item => String(item.id) === String(form.supplierId))
  if (!supplierValid) form.supplierId = ''
  form.items.forEach(row => {
    if (row.productId && !availableProducts.value.some(item => String(item.id) === String(row.productId))) {
      Object.assign(row, blankRow(), { _key: row._key, _defaultBatchNo: undefined, _defaultUnitPrice: undefined })
    }
  })
  const storeId = form.storeId
  request({
    url: '/warehouses',
    method: 'GET',
    params: storeId ? { storeId } : undefined
  }).then(result => {
    if (String(form.storeId) === String(storeId) && Array.isArray(result)) {
      warehouses.value = result
      if (!filteredWarehouses.value.some(item => String(item.id) === String(form.warehouseId))) form.warehouseId = ''
    }
  }).catch(() => {})
  request({
    url: '/suppliers',
    method: 'GET',
    params: storeId ? { storeId, status: 'active' } : { status: 'active' }
  }).then(result => {
    if (String(form.storeId) === String(storeId) && Array.isArray(result)) suppliers.value = result
  }).catch(() => {})
}
const handleWarehouseChange = () => { if (errors.warehouseId) errors.warehouseId = '' }
const clearRowWarehouseError = index => {
  if (rowErrors.value[index]?.includes('仓库')) rowErrors.value[index] = ''
}

const handleProductChange = (row, resetValues = true) => {
  const product = availableProducts.value.find(item => String(item.id) === String(row.productId))
  if (!product) return
  if (resetValues || !row.code) row.code = product.code || ''
  if (resetValues || !row.name) row.name = product.name || ''
  if (resetValues || !row.specification) row.specification = product.specification || product.spec || product.modelCode || product.model_code || ''
  if (resetValues || !row.unit) row.unit = product.unitName || units.value.find(unit => String(unit.id) === String(product.unitId))?.name || product.unit || ''
  row.currentStock = product.stock || 0
  const variants = (Array.isArray(product.attributeCombinations) ? product.attributeCombinations : [])
    .filter(variant => variant && variant.enabled !== false)
  if (resetValues) {
    const selected = product.attributeStockMerged === false ? variants[0] : null
    row.variantId = selected ? String(selected.id) : ''
    row.variantName = selected?.name || ''
  } else if (!row.variantName) {
    row.variantName = variantsForRow(row).find(variant => String(variant.id) === String(row.variantId))?.name || ''
  }
  if (resetValues && !hasValue(row.unitPrice)) {
    row.unitPrice = product.costPrice ?? product.price ?? null
    row._defaultUnitPrice = row.unitPrice
  }
  if (resetValues && !row.expectedQty && product.expectedQty) row.expectedQty = product.expectedQty
}

const variantsForRow = row => {
  const product = productSource.value.find(item => String(item.id) === String(row?.productId))
  if (!product?.enableAttributes || product.attributeStockMerged !== false) return []
  const variants = Array.isArray(product.attributeCombinations) ? product.attributeCombinations : []
  return variants.filter(variant => variant && (
    variant.enabled !== false || String(variant.id) === String(row.variantId)
  ))
}
const variantRequired = row => productSource.value.find(item => String(item.id) === String(row?.productId))
  ?.attributeStockMerged === false && variantsForRow(row).some(variant => variant.enabled !== false)
const selectVariant = (row, index) => {
  row.variantName = variantsForRow(row).find(variant => String(variant.id) === String(row.variantId))?.name || ''
  if (rowErrors.value[index]?.includes('属性')) rowErrors.value[index] = ''
}

const focusRowControl = (key, control = 'product') => {
  if (!key) return
  void nextTick(() => document.querySelector(`[data-inbound-${control}-key="${CSS.escape(key)}"]`)?.focus())
}

const closePicker = () => picker.value?.close()
const openPicker = (row, event) => picker.value?.open(event.currentTarget, row._key)

const selectPickerProduct = (product, key) => {
  const row = form.items.find(item => item._key === key)
  if (!row || !product) return
  if (String(row.productId) !== String(product.id)) {
    if (!isLinkedInbound.value && !row.productId && !row.batchNo) {
      row.batchNo = today()
      row._defaultBatchNo = row.batchNo
    }
    row.productId = product.id
    handleProductChange(row)
    rowErrors.value[form.items.indexOf(row)] = ''
  }
  focusRowControl(row._key, 'quantity')
}

const clearPickerProduct = key => {
  const row = form.items.find(item => item._key === key)
  if (!row?.productId) return
  if (row.batchNo === row._defaultBatchNo) row.batchNo = ''
  if (row.unitPrice === row._defaultUnitPrice) row.unitPrice = null
  Object.assign(row, {
    productId: '', code: '', name: '', specification: '', variantId: '', variantName: '',
    unit: '', expectedQty: null, currentStock: 0, _defaultBatchNo: undefined, _defaultUnitPrice: undefined
  })
  rowErrors.value[form.items.indexOf(row)] = ''
}

const addRow = (index = form.items.length - 1) => {
  closePicker()
  const row = blankRow()
  form.items.splice(index + 1, 0, row)
  rowErrors.value.splice(index + 1, 0, '')
  focusRowControl(row._key)
}
const removeRow = index => {
  const key = form.items[index]?._key
  if (!key) return
  if (pickerRowKey.value === key) closePicker()
  form.items.splice(index, 1)
  rowErrors.value.splice(index, 1)
  selectedRows.value = selectedRows.value.filter(item => item !== key)
  fillBlankRows()
  focusRowControl(form.items[Math.min(index, form.items.length - 1)]?._key)
}
const toggleAllRows = event => {
  selectedRows.value = event.target.checked ? bulkRows.value.map(row => row._key) : []
}
const removeSelectedRows = () => {
  const selected = new Set(selectedRows.value)
  if (selected.has(pickerRowKey.value)) closePicker()
  rowErrors.value = form.items.flatMap((row, index) => selected.has(row._key) ? [] : [rowErrors.value[index] || ''])
  form.items = form.items.filter(row => !selected.has(row._key))
  selectedRows.value = []
  fillBlankRows()
}
const normalizeQuantity = (row, index) => {
  if (isLinkedInbound.value) {
    if (rowErrors.value[index]?.includes('实收')) rowErrors.value[index] = ''
  } else if (hasValue(row.receivedQty)) {
    row.receivedQty = round(Math.max(0, toNumber(row.receivedQty)), 2)
  }
}
const normalizePrice = row => { if (row.unitPrice !== null && row.unitPrice !== '') row.unitPrice = round(Math.max(0, toNumber(row.unitPrice)), 4) }

const handleFiles = event => {
  const files = Array.from(event.target.files || [])
  const attachments = files.map(file => ({ name: file.name, size: file.size, type: file.type }))
  if (isLinkedInbound.value) {
    form.attachments.push(...attachments)
    event.target.value = ''
  } else {
    form.attachments = attachments
  }
}

const validate = (submit = false) => {
  clearErrors()
  let valid = true
  if (!form.storeId || (!isEdit.value && selectedStoreUnavailable.value)) {
    errors.storeId = '请选择启用的门店'
    valid = false
  }
  if (!form.documentDate) { errors.documentDate = '请选择单据日期'; valid = false }
  if (!form.warehouseId || (isLinkedInbound.value && !warehouseAvailable(form.warehouseId))) {
    errors.warehouseId = '请选择目标仓库'
    valid = false
  }
  if (submit && isRawMaterial.value && !form.supplierId) { errors.supplierId = '请选择供应商'; valid = false }
  const validRows = form.items.filter(row => row.productId && hasQuantity(row.receivedQty)
    && (isLinkedInbound.value ? Number(row.receivedQty) >= 0 : Number(row.receivedQty) > 0))
  if (submit && validRows.length === 0) {
    errors.items = isLinkedInbound.value ? '至少选择一个成品并填写实收数量，为零请明确输入 0。' : '提交审核至少需要 1 条有效物料明细'
    valid = false
  }
  if (submit && zeroReceipt.value && !form.zeroReason.trim()) {
    errors.zeroReason = '请填写零产出原因'
    valid = false
  }
  if (submit) {
    rowErrors.value = form.items.map(row => {
      if (!rowHasContent(row)) return ''
      if (!row.productId) return isLinkedInbound.value ? '请选择成品' : '请选择物料'
      if (isLinkedInbound.value) {
        if (!hasQuantity(row.receivedQty)) return '请填写实收数量，为零请明确输入 0'
        if (Number(row.receivedQty) < 0) return '实收数量不能小于 0'
      } else if (toNumber(row.receivedQty) <= 0) return '实收数量必须大于 0'
      if (variantRequired(row) && !row.variantId) return '请选择商品属性'
      if (row.warehouseOverrideId && !warehouseAvailable(row.warehouseOverrideId)) return '明细仓库不可用，请重新选择'
      if ((!isLinkedInbound.value || Number(row.receivedQty) > 0) && !String(row.batchNo || '').trim()) return '批次号不能为空'
      return ''
    })
    if (rowErrors.value.some(Boolean)) valid = false
  }
  return valid
}

const payload = (status, saveDraft = false) => ({
  id: activeInitialData.value?.id,
  ...(activeInitialData.value?.version != null ? { version: activeInitialData.value.version } : {}),
  storeId: (isLinkedInbound.value ? sourceStoreId.value : form.storeId) || null,
  documentNo: form.documentNo,
  documentDate: form.documentDate,
  type: normalizedType(activeType.value),
  warehouseId: form.warehouseId || null,
  supplierId: isRawMaterial.value ? (form.supplierId || null) : null,
  workshop: isRawMaterial.value ? null : (form.workshop || null),
  inspector: form.inspector,
  qualityNo: form.qualityNo,
  remark: form.remark,
  attachments: form.attachments,
  status,
  ...(isLinkedInbound.value ? { zeroReason: saveDraft || zeroReceipt.value ? form.zeroReason : '', saveDraft } : {}),
  ...(sourceMaterialOutboundId.value ? { sourceMaterialOutboundId: sourceMaterialOutboundId.value } : {}),
  ...(sourceMaterialOutboundNo.value ? { sourceMaterialOutboundNo: sourceMaterialOutboundNo.value } : {}),
  items: form.items.filter(rowHasContent).map(row => ({
    productId: row.productId || null,
    code: row.code,
    name: row.name,
    specification: row.specification,
    variantId: showAttributeColumn.value ? (row.variantId || null) : null,
    variantName: showAttributeColumn.value ? row.variantName : '',
    unit: row.unit,
    expectedQty: row.expectedQty === '' ? null : row.expectedQty,
    receivedQty: row.receivedQty === '' ? null : row.receivedQty,
    ...(isLinkedInbound.value && row.warehouseOverrideId ? { warehouseId: Number(row.warehouseOverrideId) } : {}),
    binCode: row.binCode,
    batchNo: row.batchNo,
    unitPrice: row.unitPrice === '' ? null : row.unitPrice,
    taxRate: row.taxRate,
    taxAmount: rowTax(row),
    totalAmount: rowTotal(row),
    remark: row.remark
  }))
})

const showNotice = (message, type = 'success') => {
  notice.message = message
  notice.type = type
  notice.visible = true
  window.clearTimeout(noticeTimer)
  noticeTimer = window.setTimeout(() => { notice.visible = false }, 3000)
}

const saveDraft = async () => {
  if (!canSave.value || saving.value || loadingOptions.value) return
  clearErrors()
  form.status = 'draft'
  if (isLinkedInbound.value) {
    saving.value = true
    savingDraft.value = true
    closePicker()
    try {
      const response = await request.put(`/stock-inbounds/${activeInitialData.value.id}`, payload('draft', true))
      const saved = response.stockIn
      activeInitialData.value = saved
      setForm(saved)
      stockDraftStore.clearInboundDraft(draftEntry.value)
      emit('draft-saved', saved)
      showNotice('共享草稿已暂存，有权限的同事可以接着补齐。')
    } catch (error) {
      showNotice(error?.response?.data?.message || '暂存失败，当前内容没有丢失。', 'error')
    } finally {
      saving.value = false
      savingDraft.value = false
    }
    return
  }
  const draft = serializableForm()
  stockDraftStore.saveInboundDraft(draftEntry.value, { form: draft, documentVersion: documentVersion.value })
  snapshot.value = JSON.stringify(draft)
  finishAndClose('入库草稿已暂存到当前会话')
}

const submitReview = async () => {
  if (!canSave.value || saving.value || loadingOptions.value) return
  if (!validate(true)) {
    showNotice('请先完善必填信息', 'error')
    if (isLinkedInbound.value) {
      void nextTick(() => {
        const editor = document.getElementById(modalTitleId)?.closest('form')
        const invalid = editor?.querySelector('.form-field.invalid :is(select, input), [aria-invalid="true"], [aria-describedby$="-error"]')
        const target = invalid || editor?.querySelector('.table-error')
        target?.focus()
      })
    }
    return
  }
  saving.value = true
  try {
    const response = await request({
      url: isEdit.value && activeInitialData.value?.id ? `/stock-inbounds/${activeInitialData.value.id}` : '/stock-inbounds',
      method: isEdit.value && activeInitialData.value?.id ? 'PUT' : 'POST',
      // 后端目前以 draft 表示未审核，提交审核不应直接过账。
      data: payload('draft')
    })
    const saved = response?.stockIn || response?.stockInbound || response?.receipt || response
    form.status = 'draft'
    completionPending.value = false
    reviewSubmitted.value = true
    stockDraftStore.clearInboundDraft(draftEntry.value)
    form.documentNo = saved?.documentNo || form.documentNo
    snapshot.value = JSON.stringify(serializableForm())
    finishAndClose('入库单已提交审核，当前为待审核状态')
  } catch (error) {
    console.error('保存入库单失败', error)
    showNotice(error?.response?.data?.message || error?.message || '保存失败，请稍后重试', 'error')
  } finally {
    if (!returnTimer) saving.value = false
  }
}

const finishAndClose = message => {
  saving.value = true
  showNotice(message)
  returnTimer = window.setTimeout(() => {
    returnTimer = undefined
    saving.value = false
    closeWithoutSave()
  }, 400)
}

const requestClose = () => {
  if (saving.value || confirmCloseVisible.value) return
  if (!isDirty.value) return closeWithoutSave()
  showDiscard('close')
}

const confirmLeave = () => {
  if (saving.value) return false
  if (!visibleState.value || !isDirty.value) return true
  showDiscard('navigation')
  routeLeavePromise ||= new Promise(resolve => { resolveRouteLeave = resolve })
  return routeLeavePromise
}

const showDiscard = intent => {
  discardIntent = intent
  if (confirmCloseVisible.value) return
  discardRestoreFocus = picker.value?.getAnchor() || document.activeElement
  closePicker()
  confirmCloseVisible.value = true
  void nextTick(() => discardCancel.value?.focus())
}

const clearDiscard = allow => {
  confirmCloseVisible.value = false
  discardIntent = ''
  resolveRouteLeave?.(allow)
  resolveRouteLeave = null
  routeLeavePromise = null
}
const cancelDiscard = () => {
  const previousFocus = discardRestoreFocus
  discardRestoreFocus = null
  clearDiscard(false)
  if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true })
}
const cycleDiscardFocus = event => {
  const other = event.target === discardCancel.value ? discardCancel.value?.nextElementSibling : discardCancel.value
  other?.focus()
}
const acceptDiscard = () => {
  const shouldClose = discardIntent === 'close'
  discardRestoreFocus = null
  clearDiscard(true)
  if (shouldClose) closeWithoutSave()
}

const closeWithoutSave = () => {
  clearDiscard(false)
  closePicker()
  visibleState.value = false
  emit('close')
}

const open = async ({ type, mode, data = null }) => {
  activeType.value = normalizedType(type)
  activeMode.value = mode
  activeInitialData.value = data
  if (!canEditForm.value || (isLinkedInbound.value && data?.needsCompletion !== true)) return
  const draft = isLinkedInbound.value ? null : stockDraftStore.getInboundDraft(draftEntry.value)
  const outdated = isEdit.value && draft && draft.documentVersion !== documentVersion.value
  setForm((!outdated && draft?.form) || activeInitialData.value)
  loadingOptions.value = true
  visibleState.value = true
  try {
    await loadData()
    if (outdated) showNotice('单据已更新，未恢复之前的暂存草稿', 'error')
  } finally {
    loadingOptions.value = false
  }
}

watch(bulkRows, rows => {
  selectedRows.value = selectedRows.value.filter(key => rows.some(row => row._key === key))
})

onBeforeUnmount(() => {
  clearDiscard(false)
  window.clearTimeout(returnTimer)
  window.clearTimeout(noticeTimer)
})

defineExpose({ open, confirmLeave })
</script>

<style scoped>
.check-col { width: 32px; }
.index-col { width: 38px; }
.action-col { width: 56px; }
.material-col { width: 15%; }
.model-col { width: 88px; }
.variant-col { width: 104px; }
.unit-col { width: 45px; }
.number-col { width: 77px; }
.line-warehouse-col { width: 126px; }
.bin-col { width: 79px; }
.batch-col { width: 95px; }
.tax-col { width: 66px; }
.money-col { width: 86px; }
.linked-quantity { overflow-wrap: anywhere; }
.stock-in-quality { padding: 8px 14px 0; }
.zero-receipt-reason { padding: 9px 14px 0; max-width: 730px; }
.zero-receipt-reason small:not(.field-error) { color: var(--inbound-muted); }
.stock-in-sheet .stock-in-workflow-warning { color: #7a4810; background: #fff5e2; overflow-wrap: anywhere; }
.stock-in-sheet .stock-in-workflow-meta { color: var(--inbound-muted); background: #f3f7f8; }
.stock-in-quality-body { display: grid; align-items: start; gap: 7px; grid-template-columns: repeat(2, minmax(0, 1fr)) minmax(0, 1.5fr); margin-top: 7px; }
.stock-in-quality .quality-toggle { border-color: transparent; padding-inline: 0 5px; font-weight: 650; }
.quality-toggle svg { color: var(--inbound-accent); rotate: -90deg; }
.quality-toggle[aria-expanded="true"] svg { rotate: 0deg; }
.quality-toggle small, .attachment-list { color: var(--inbound-muted); font-size: 11px; }
.attachment-field input[type="file"] { padding: 4px 7px; }
.attachment-list { overflow-wrap: anywhere; }
.attachment-items { display: flex; flex-wrap: wrap; gap: 4px 10px; margin: 0; padding: 0; list-style: none; }
.attachment-items li { display: inline-flex; align-items: center; gap: 4px; }
.attachment-items .attachment-remove { min-height: 22px; padding: 2px 3px; }
.inner-confirm-overlay { position: fixed; z-index: 1080; inset: 0; display: grid; place-items: center; padding: 16px; background: #0f172a73; }
.inner-confirm { box-sizing: border-box; width: min(390px, 100%); padding: 22px; border-radius: 9px; color: #17212b; background: #fff; box-shadow: 0 20px 60px #0f172a4d; text-align: center; }
.inner-confirm h3 { margin: 0 0 8px; font-size: 17px; }
.inner-confirm p { margin: 0 0 17px; color: #526372; font-size: 13px; }
.confirm-actions { display: flex; justify-content: center; gap: 8px; }
.inventory-document-editor .detail-table tfoot .tax-total-label { display: block; margin-left: 0; }
@media (max-width: 760px) {
  .stock-in-quality-body { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 480px) {
  .zero-receipt-reason { padding-inline: 9px; }
  .stock-in-quality { padding-inline: 9px; }
  .stock-in-quality-body { grid-template-columns: minmax(0, 1fr); }
}
</style>
