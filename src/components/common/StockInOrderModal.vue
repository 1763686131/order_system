<template>
  <section v-if="visibleState" class="stock-in-sheet" :aria-labelledby="modalTitleId" :aria-busy="saving || loadingOptions">
    <header class="stock-in-header">
      <div class="stock-in-heading">
        <PackagePlus :size="19" aria-hidden="true" />
        <h2 :id="modalTitleId">{{ isEdit ? '编辑入库单' : '新建入库单' }}</h2>
        <span :class="['status-pill', `status-${completionPending ? 'incomplete' : form.status}`]">{{ statusLabel }}</span>
      </div>
      <button class="btn icon-button" type="button" aria-label="关闭入库单" title="关闭入库单" :disabled="saving" @click="requestClose">
        <X :size="18" aria-hidden="true" />
      </button>
    </header>

    <div class="stock-in-fields">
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
        <label class="form-field" :class="{ invalid: errors.warehouseId }" :data-tutorial-target="!isEdit ? 'stock-in-warehouse' : undefined">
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
      <label v-else class="form-field">
        <span>生产车间 / 班组</span>
        <select v-model="form.workshop" :disabled="saving">
          <option value="">请选择车间（选填）</option>
          <option v-for="workshop in workshops" :key="workshop" :value="workshop">{{ workshop }}</option>
        </select>
      </label>
      <label v-if="isLinkedInbound || sourceMaterialOutboundNo" class="form-field">
        <span>原材料出库来源</span><input :value="sourceMaterialOutboundNo || `#${sourceMaterialOutboundId}`" type="text" readonly />
      </label>
    </div>

    <p v-if="loadingOptions" class="stock-in-notice" role="status">正在加载入库资料…</p>
    <p v-else-if="isLinkedInbound && !filteredWarehouses.length" class="stock-in-notice notice-error" role="status">
      当前门店没有可选择的入库仓库，请检查仓库状态或权限。
    </p>
    <p v-else-if="completionPending" class="stock-in-notice" role="status">请核对目标仓库和成品明细，补齐后提交审核。</p>
    <p v-if="showLineWarehouseColumn" class="stock-in-notice">单独指定的明细仓库保持不变；其余明细使用单据的目标仓库。</p>
    <p v-if="notice.visible" :class="['stock-in-notice', `notice-${notice.type}`]" :role="notice.type === 'error' ? 'alert' : 'status'">{{ notice.message }}</p>

    <div class="stock-in-detail">
      <div v-if="selectedRows.length || !form.items.length" class="detail-actions">
        <button v-if="!form.items.length" type="button" class="btn" :disabled="saving" @click="addRow()"><Plus :size="15" aria-hidden="true" />添加明细行</button>
        <button v-if="selectedRows.length" type="button" class="btn danger-outline" :disabled="saving" @click="removeSelectedRows">批量删除（{{ selectedRows.length }}）</button>
      </div>
      <p v-if="errors.items" class="table-error" role="alert">{{ errors.items }}</p>
      <div class="detail-table-wrap" role="region" aria-label="可滚动的入库明细" tabindex="0">
        <table class="detail-table" aria-label="入库明细">
          <colgroup>
            <col class="check-col" /><col class="index-col" /><col class="action-col" /><col class="material-col" /><col class="model-col" />
            <col v-if="showAttributeColumn" class="variant-col" /><col class="unit-col" /><col class="number-col" /><col class="number-col" />
            <col v-if="showLineWarehouseColumn" class="line-warehouse-col" /><col class="bin-col" /><col class="batch-col" /><col class="number-col" /><col class="tax-col" /><col class="money-col" /><col class="remark-col" />
          </colgroup>
          <thead>
            <tr>
              <th scope="col" class="center"><input type="checkbox" aria-label="选择全部入库行" :disabled="saving || !hasBulkRows" :checked="allRowsSelected" :indeterminate="selectedRows.length > 0 && !allRowsSelected" @change="toggleAllRows" /></th>
              <th scope="col" class="center">序号</th><th scope="col" class="center">操作</th>
              <th scope="col">{{ isRawMaterial ? '物料信息' : '商品信息' }} <em>*</em></th><th scope="col">型号编码</th>
              <th v-if="showAttributeColumn" scope="col">属性规格</th><th scope="col">单位</th>
              <th scope="col" class="numeric">应收数量</th><th scope="col" class="numeric">实收数量 <em>*</em></th>
              <th v-if="showLineWarehouseColumn" scope="col">明细仓库</th><th scope="col">货位编码</th><th scope="col">批次号 <em>*</em></th><th scope="col" class="numeric">单价</th>
              <th scope="col">税率</th><th scope="col" class="numeric">价税合计</th><th scope="col">行备注</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, index) in form.items" :key="row._key" :class="{ 'row-invalid': rowErrors[index], 'row-pristine': !rowHasContent(row) }" :title="rowErrors[index] || undefined">
              <td class="center"><input v-model="selectedRows" type="checkbox" :value="row._key" :aria-label="`选择第 ${index + 1} 行`" :disabled="saving || !rowHasContent(row)" /></td>
              <td class="center row-index">{{ index + 1 }}</td>
              <td class="center">
                <div class="row-actions">
                  <button type="button" class="row-button" :aria-label="`在第 ${index + 1} 行下方插入`" title="在下方插入一行" :disabled="saving" @click="addRow(index)"><Plus :size="15" aria-hidden="true" /></button>
                  <button type="button" class="row-button remove" :aria-label="`删除第 ${index + 1} 行`" title="删除此行" :disabled="saving" @click="removeRow(index)"><Trash2 :size="14" aria-hidden="true" /></button>
                </div>
              </td>
              <td :data-tutorial-target="!isEdit && index === 0 ? 'stock-in-product' : undefined">
                <button type="button" class="product-trigger" :class="{ 'has-product': row.productId }" :data-inbound-product-key="row._key"
                  :aria-label="`第 ${index + 1} 行选择${isRawMaterial ? '物料' : '商品'}${row.name ? `（${row.name}）` : ''}`"
                  :aria-expanded="pickerRowKey === row._key" aria-haspopup="dialog" :aria-controls="pickerRowKey === row._key ? `${modalTitleId}-picker` : undefined"
                  :aria-describedby="!row.productId && rowErrors[index] ? `${row._key}-error` : undefined"
                  :disabled="saving || loadingOptions" :title="row.name || undefined"
                  @click="openPicker(row, $event)" @keydown.down.prevent="openPicker(row, $event)">
                  <span class="cell-text">{{ row.name || (isRawMaterial ? '选择物料' : '选择商品') }}</span>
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
              <td class="numeric">{{ row.productId && row.expectedQty != null && row.expectedQty !== '' ? formatQuantity(row.expectedQty) : '' }}</td>
              <td class="numeric quantity-cell">
                <input v-model.number="row.receivedQty" type="number" min="0" step="0.01" inputmode="decimal" :placeholder="row.productId ? '填数量' : ''"
                  :data-inbound-quantity-key="row._key" :aria-label="`第 ${index + 1} 行实收数量`" :disabled="saving"
                  :aria-invalid="Boolean(rowErrors[index]?.includes('实收'))" :aria-describedby="rowErrors[index]?.includes('实收') ? `${row._key}-error` : undefined"
                  :class="{ invalid: rowErrors[index]?.includes('实收') }" @input="normalizeQuantity(row)" />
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
                <input v-model.trim="row.batchNo" type="text" :placeholder="row.productId ? '必填' : ''" :aria-label="`第 ${index + 1} 行批次号`"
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
              <td class="numeric">{{ formatQuantity(summary.totalQuantity) }}</td><td :colspan="3 + Number(showLineWarehouseColumn)"></td>
              <td class="numeric" :aria-label="`总税额 ¥${formatMoney(summary.totalTax)}`"><small class="tax-total-label">总税额</small>¥{{ formatMoney(summary.totalTax) }}</td>
              <td class="numeric">¥{{ formatMoney(summary.totalAmount) }}</td><td></td>
            </tr>
          </tfoot>
        </table>
      </div>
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

    <footer class="stock-in-footer">
      <label class="form-field clerk-field"><span>制单人</span><input :value="creatorName" type="text" readonly /></label>
      <label class="form-field remark-field"><span>单据备注</span><input v-model.trim="form.remark" type="text" :maxlength="isLinkedInbound ? 500 : 200" placeholder="可选填" :disabled="saving" /></label>
      <div class="footer-actions">
        <button type="button" class="btn" :disabled="saving || loadingOptions" @click="requestClose">取消 / 关闭</button>
        <button v-if="canSave" type="button" class="btn secondary" :disabled="saving || loadingOptions" @click="saveDraftLocal">暂存草稿</button>
        <button v-if="canSave" type="button" class="btn primary" :disabled="saving || loadingOptions" :data-tutorial-target="!isEdit ? 'stock-in-submit' : undefined" @click="submitReview">
          {{ saving ? '处理中…' : '提交审核' }}
        </button>
      </div>
    </footer>

    <Teleport to="body">
      <section v-if="pickerRowKey" :id="`${modalTitleId}-picker`" ref="pickerPanel" class="stock-in-picker" :style="pickerStyle" role="dialog"
        aria-label="选择入库商品" :aria-busy="productsLoading" @keydown="handlePickerKeys">
        <div class="picker-toolbar">
          <label class="picker-search"><Search :size="15" aria-hidden="true" />
            <input ref="pickerSearch" v-model.trim="pickerQuery" type="search" aria-label="搜索商品" placeholder="搜索名称、编码或型号" />
          </label>
          <button type="button" class="btn" :disabled="saving || productsLoading || !form.items.some(row => row._key === pickerRowKey && row.productId)" @click="clearPickerProduct">清空已选</button>
          <button type="button" class="btn icon-button" aria-label="关闭商品选择" title="关闭商品选择" @click="closePicker(true)"><X :size="17" aria-hidden="true" /></button>
        </div>
        <div class="picker-results">
          <p v-if="productsLoading" class="picker-state" role="status">正在加载商品…</p>
          <p v-else-if="!pickerProducts.length" class="picker-state" role="status">{{ pickerQuery ? '未找到匹配商品' : '没有可选商品' }}</p>
          <table v-else aria-label="入库商品选择列表">
            <thead><tr><th scope="col">商品名称</th><th scope="col">商品编码</th><th scope="col">型号编码</th></tr></thead>
            <tbody>
              <tr v-for="(product, index) in pickerProducts" :key="product.id" :class="{ 'picker-active': index === pickerActiveIndex }" @click="selectPickerProduct(product)">
                <td><button type="button" class="picker-product" data-picker-option :title="product.name" :disabled="saving || productsLoading" @click.stop="selectPickerProduct(product)">{{ product.name }}</button></td>
                <td :title="product.code">{{ product.code || '—' }}</td>
                <td>{{ product.modelCode || product.model_code || product.specification || product.spec || product.model || '—' }}</td>
              </tr>
            </tbody>
          </table>
          <p v-if="pickerMoreResults" class="picker-state">仅显示前 100 条；可搜索缩小范围</p>
        </div>
      </section>

      <div v-if="confirmCloseVisible" class="inner-confirm-overlay" @click.self="cancelDiscard" @keydown.esc.prevent="cancelDiscard">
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
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { ChevronDown, PackagePlus, Plus, Search, Trash2, X } from '@lucide/vue'
import request from '@/api/request'
import { useInventoryProductPickerPosition } from '@/composables/useInventoryProductPickerPosition'
import { canAccessScope } from '@/utils/accessControl'
import { filterActiveStores } from '@/utils/storeHelper'
import { useStockDraftStore } from '@/stores/stockDraft'
import { useUserStore } from '@/stores/user'

const stockDraftStore = useStockDraftStore()
const userStore = useUserStore()
const canSave = computed(() => userStore.hasPerm(`admin.inventory.stock_inbound.${isEdit.value ? 'edit' : 'create'}`))

const emit = defineEmits(['close'])

const modalTitleId = `stock-in-title-${Math.random().toString(36).slice(2)}`
const visibleState = ref(false)
const activeType = ref('raw-material')
const activeMode = ref('create')
const activeInitialData = ref(null)
const saving = ref(false)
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
const errors = reactive({ storeId: '', documentDate: '', warehouseId: '', supplierId: '', items: '' })
const rowErrors = ref([])
const workshops = ['大车间', '小车间']
const taxRates = [0, 6, 9, 13]
const minimumRows = 6
const defaultTaxRate = 13

const pickerPanel = ref(null)
const pickerSearch = ref(null)
const pickerRowKey = ref('')
const pickerQuery = ref('')
const pickerActiveIndex = ref(0)
const { pickerStyle, anchorPicker, detachPicker } = useInventoryProductPickerPosition()
let pickerAnchor = null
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
const matchedPickerProducts = computed(() => {
  const terms = pickerQuery.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean)
  return availableProducts.value.filter(product => {
    const description = [product.code, product.productCode, product.name, product.modelCode, product.model_code,
      product.specification, product.spec, product.model].join(' ').toLocaleLowerCase()
    return terms.every(term => description.includes(term))
  })
})
const pickerProducts = computed(() => matchedPickerProducts.value.slice(0, 100))
const pickerMoreResults = computed(() => matchedPickerProducts.value.length > pickerProducts.value.length)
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
const rowHasContent = row => [row.productId, row.code, row.name, row.variantId, row.variantName, row.expectedQty,
  row.receivedQty, row.binCode, row.batchNo, row.unitPrice, row.remark].some(hasValue)
  || Number(row.taxRate) !== defaultTaxRate
const enteredRowCount = computed(() => form.items.filter(row => row.productId).length)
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
const summary = computed(() => form.items.filter(row => row.productId).reduce((total, row) => ({
  totalQuantity: round(total.totalQuantity + toNumber(row.receivedQty), 2),
  totalTax: round(total.totalTax + rowTax(row), 2),
  totalAmount: round(total.totalAmount + rowTotal(row), 2)
}), { totalQuantity: 0, totalTax: 0, totalAmount: 0 }))
const formatMoney = value => toNumber(value).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const formatQuantity = value => toNumber(value).toLocaleString('zh-CN', { minimumFractionDigits: 0, maximumFractionDigits: 2 })

const clearErrors = () => {
  errors.storeId = ''
  errors.documentDate = ''
  errors.warehouseId = ''
  errors.supplierId = ''
  errors.items = ''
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
    documentDate: String(source.documentDate || source.document_date || base.documentDate).slice(0, 10),
    warehouseId: source.warehouseId ?? source.warehouse_id ?? '',
    supplierId: source.supplierId ?? source.supplier_id ?? '',
    workshop: source.workshop || source.productionWorkshop || '',
    inspector: source.inspector || '',
    qualityNo: source.qualityNo || source.quality_no || '',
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
  variantId: value.variantId ?? value.variant_id ?? '',
  variantName: value.variantName || value.variant_name || '',
  unit: value.unit || value.unitName || '',
  expectedQty: value.expectedQty ?? value.expected_qty ?? value.receivableQty ?? null,
  receivedQty: value.receivedQty ?? value.received_qty ?? value.quantity ?? null,
  warehouseOverrideId: lineWarehouseOverride(value),
  binCode: value.binCode || value.bin_code || '',
  batchNo: value.batchNo ?? value.batch_no ?? (value.productId || value.product_id ? today() : ''),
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

const closePicker = (restoreFocus = false) => {
  const anchor = pickerAnchor
  pickerRowKey.value = ''
  pickerAnchor = null
  detachPicker()
  document.removeEventListener('pointerdown', closePickerOutside, true)
  if (restoreFocus && anchor?.isConnected) anchor.focus({ preventScroll: true })
}

function closePickerOutside(event) {
  if (!pickerPanel.value?.contains(event.target) && !pickerAnchor?.contains(event.target)) closePicker()
}

const openPicker = (row, event) => {
  if (saving.value || productsLoading.value) return
  const anchor = event.currentTarget
  if (pickerRowKey.value === row._key) {
    pickerSearch.value?.focus()
    return
  }
  closePicker()
  pickerAnchor = anchor
  pickerQuery.value = ''
  pickerActiveIndex.value = 0
  pickerRowKey.value = row._key
  anchorPicker(anchor)
  document.addEventListener('pointerdown', closePickerOutside, true)
  void nextTick(() => pickerSearch.value?.focus())
}

const selectPickerProduct = product => {
  const row = form.items.find(item => item._key === pickerRowKey.value)
  if (!row || !product) return
  if (String(row.productId) !== String(product.id)) {
    if (!row.productId && !row.batchNo) {
      row.batchNo = today()
      row._defaultBatchNo = row.batchNo
    }
    row.productId = product.id
    handleProductChange(row)
    rowErrors.value[form.items.indexOf(row)] = ''
  }
  closePicker()
  focusRowControl(row._key, 'quantity')
}

const clearPickerProduct = () => {
  const row = form.items.find(item => item._key === pickerRowKey.value)
  if (!row?.productId) return
  if (row.batchNo === row._defaultBatchNo) row.batchNo = ''
  if (row.unitPrice === row._defaultUnitPrice) row.unitPrice = null
  Object.assign(row, {
    productId: '', code: '', name: '', specification: '', variantId: '', variantName: '',
    unit: '', expectedQty: null, currentStock: 0, _defaultBatchNo: undefined, _defaultUnitPrice: undefined
  })
  rowErrors.value[form.items.indexOf(row)] = ''
  closePicker(true)
}

const handlePickerKeys = event => {
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    closePicker(true)
    return
  }
  const last = pickerProducts.value.length - 1
  if (last < 0 || event.isComposing) return
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    const direction = event.key === 'ArrowDown' ? 1 : -1
    pickerActiveIndex.value = Math.max(0, Math.min(last, pickerActiveIndex.value + direction))
    pickerSearch.value?.focus({ preventScroll: true })
    void nextTick(() => pickerPanel.value?.querySelectorAll('[data-picker-option]')[pickerActiveIndex.value]
      ?.scrollIntoView({ block: 'nearest' }))
  } else if (event.key === 'Enter' && event.target === pickerSearch.value) {
    event.preventDefault()
    selectPickerProduct(pickerProducts.value[pickerActiveIndex.value])
  }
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
const normalizeQuantity = row => { if (row.receivedQty !== null && row.receivedQty !== '') row.receivedQty = round(Math.max(0, toNumber(row.receivedQty)), 2) }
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
  const validRows = form.items.filter(row => row.productId && toNumber(row.receivedQty) > 0)
  if (submit && validRows.length === 0) { errors.items = '提交审核至少需要 1 条有效物料明细'; valid = false }
  if (submit) {
    rowErrors.value = form.items.map(row => {
      if (!rowHasContent(row)) return ''
      if (!row.productId) return '请选择物料'
      if (toNumber(row.receivedQty) <= 0) return '实收数量必须大于 0'
      if (variantRequired(row) && !row.variantId) return '请选择商品属性'
      if (row.warehouseOverrideId && !warehouseAvailable(row.warehouseOverrideId)) return '明细仓库不可用，请重新选择'
      if (!String(row.batchNo || '').trim()) return '批次号不能为空'
      return ''
    })
    if (rowErrors.value.some(Boolean)) valid = false
  }
  return valid
}

const payload = status => ({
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

const saveDraftLocal = () => {
  if (!canSave.value || saving.value || loadingOptions.value) return
  clearErrors()
  form.status = 'draft'
  const draft = serializableForm()
  stockDraftStore.saveInboundDraft(draftEntry.value, { form: draft, documentVersion: documentVersion.value })
  snapshot.value = JSON.stringify(draft)
  finishAndClose('入库草稿已暂存到当前会话')
}

const submitReview = async () => {
  if (!canSave.value || saving.value || loadingOptions.value) return
  if (!validate(true)) { showNotice('请先完善必填信息', 'error'); return }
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
  discardRestoreFocus = pickerAnchor || document.activeElement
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
  if (!canSave.value) return
  const draft = stockDraftStore.getInboundDraft(draftEntry.value)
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

watch(pickerQuery, () => { pickerActiveIndex.value = 0 })
watch(bulkRows, rows => {
  selectedRows.value = selectedRows.value.filter(key => rows.some(row => row._key === key))
})

onBeforeUnmount(() => {
  clearDiscard(false)
  closePicker()
  window.clearTimeout(returnTimer)
  window.clearTimeout(noticeTimer)
})

defineExpose({ open, confirmLeave })
</script>

<style scoped>
.stock-in-sheet {
  --inbound-ink: #17212b;
  --inbound-muted: #526372;
  --inbound-accent: #08765a;
  --inbound-line: #dce5e8;
  display: flex;
  flex-direction: column;
  min-width: 0;
  color: var(--inbound-ink);
  background: #fff;
  border: 1px solid var(--inbound-line);
  border-radius: 9px;
  box-shadow: 0 2px 8px #17212b12;
}
.stock-in-header, .stock-in-heading, .stock-in-footer, .footer-actions, .detail-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.stock-in-header { justify-content: space-between; padding: 9px 14px; border-bottom: 1px solid #e9eef1; }
.stock-in-heading { flex-wrap: wrap; color: var(--inbound-accent); }
.stock-in-heading h2 { margin: 0; color: var(--inbound-ink); font-size: 17px; }
.status-pill { padding: 3px 8px; border-radius: 20px; color: #526372; background: #eff2f5; font-size: 11px; font-weight: 650; }
.status-draft { color: #8b570b; background: #fff2dc; }
.status-incomplete { color: #735400; background: #fff1b7; }
.status-posted { color: #16694d; background: #e7f6ee; }
.status-cancelled { color: #a72e24; background: #fff0ef; }
.stock-in-fields, .stock-in-quality-body {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  align-items: start;
  gap: 7px;
}
.stock-in-fields { padding: 12px 14px; }
.field-stack { display: grid; min-width: 0; gap: 3px; }
.form-field {
  display: flex;
  align-items: stretch;
  min-width: 0;
  min-height: 34px;
  border: 1px solid #dce4e8;
  border-radius: 4px;
  font-size: 12px;
}
.form-field > span {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 3px;
  min-width: 71px;
  padding: 0 7px;
  border-right: 1px solid #e7edf0;
  color: var(--inbound-muted);
  background: #f8fafb;
  white-space: nowrap;
}
.form-field input, .form-field select {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  padding: 0 7px;
  border: 0;
  border-radius: 3px;
  color: var(--inbound-ink);
  background: #fff;
  font: inherit;
}
.form-field input[readonly] { color: var(--inbound-muted); }
.form-field:focus-within { border-color: #0f9f78; }
.form-field input:focus, .form-field select:focus { outline: none; }
.stock-in-sheet em { color: #b42f37; font-style: normal; }
.form-field.invalid, .detail-table :is(input, select).invalid { border-color: #c4444d; }
.field-error, .row-error, .table-error { color: #a72e24; font-size: 12px; }
.field-error { padding-inline: 2px; }
.stock-in-notice, .table-error { margin: 0 14px 8px; padding: 7px 9px; border-radius: 5px; font-size: 12px; }
.stock-in-notice { color: #16694d; background: #eaf7f1; }
.notice-error, .table-error { color: #a72e24; background: #fff0ef; }
.stock-in-detail { min-width: 0; margin: 0 14px; }
.stock-in-detail .table-error { margin-inline: 0; }
.detail-actions { justify-content: flex-end; margin-bottom: 7px; }
.detail-table-wrap {
  box-sizing: border-box;
  min-width: 0;
  max-height: min(65vh, 480px);
  overflow: auto;
  border: 1px solid var(--inbound-line);
  border-radius: 4px;
}
.detail-table {
  --detail-min-width: 1160px;
  --detail-warehouse-width: 0px;
  width: 100%;
  min-width: calc(var(--detail-min-width) + var(--detail-warehouse-width));
  table-layout: fixed;
  border-spacing: 0;
  font-size: 12px;
}
.detail-table:has(.variant-col) { --detail-min-width: 1250px; }
.detail-table:has(.line-warehouse-col) { --detail-warehouse-width: 126px; }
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
.detail-table th, .detail-table td {
  box-sizing: border-box;
  padding: 4px 7px;
  border-right: 1px solid #e8edf0;
  border-bottom: 1px solid #e8edf0;
  text-align: left;
  vertical-align: middle;
}
.detail-table th:last-child, .detail-table td:last-child { border-right: 0; }
.detail-table thead th {
  position: sticky;
  z-index: 1;
  top: 0;
  height: 35px;
  color: var(--inbound-muted);
  background: #f4f7f8;
  font-weight: 650;
  white-space: nowrap;
}
.detail-table tbody td { height: 41px; }
.detail-table tbody tr:hover, .detail-table tbody tr:focus-within { background: #f4fbf8; }
.detail-table tbody tr.row-invalid { background: #fff0ef; }
.detail-table .center { padding-inline: 2px; text-align: center; }
.detail-table .numeric { text-align: right; font-variant-numeric: tabular-nums; }
.row-index { color: #748391; background: #f8fafb; font-variant-numeric: tabular-nums; }
.row-actions { display: flex; justify-content: center; align-items: center; gap: 2px; }
.row-button {
  display: inline-grid;
  place-items: center;
  width: 23px;
  height: 25px;
  padding: 0;
  border: 0;
  border-radius: 4px;
  color: var(--inbound-accent);
  background: transparent;
  cursor: pointer;
}
.row-button.remove { color: #bc4851; }
.row-button:hover:not(:disabled) { background: #e6f3ed; }
.row-button.remove:hover:not(:disabled) { background: #fce7e8; }
.row-button:disabled, .product-trigger:disabled { opacity: .5; cursor: not-allowed; }
.cell-text { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.product-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 3px;
  width: 100%;
  min-width: 0;
  min-height: 27px;
  padding: 0 5px;
  border: 1px solid #d7e1e6;
  border-radius: 3px;
  color: var(--inbound-muted);
  background: #fff;
  text-align: left;
  font: inherit;
  cursor: pointer;
}
.product-trigger svg { flex-shrink: 0; }
.product-trigger.has-product { color: var(--inbound-accent); font-weight: 650; }
.product-trigger:hover:not(:disabled) { border-color: #8cc5b5; }
.row-code { margin-top: 2px; color: var(--inbound-muted); font-size: 10px; }
.detail-table input:not([type="checkbox"]), .detail-table select {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  height: 27px;
  padding: 0 4px;
  border: 1px solid transparent;
  border-radius: 3px;
  color: inherit;
  background: transparent;
  font: inherit;
}
.detail-table input:not([type="checkbox"]):hover:not(:disabled), .detail-table select:hover:not(:disabled) { border-color: #d7e1e6; }
.detail-table input:not([type="checkbox"]):focus, .detail-table select:focus {
  outline: 0;
  border-color: #0f9f78;
  background: #fff;
  box-shadow: 0 0 0 1px #c6e9dc;
}
.detail-table input[type="checkbox"] { accent-color: var(--inbound-accent); }
.detail-table .numeric input { text-align: right; font-variant-numeric: tabular-nums; }
.detail-table .quantity-cell input { color: var(--inbound-accent); font-weight: 650; }
.detail-table tr:not(.row-pristine) .quantity-cell input:not(.invalid, :focus) { border-color: #c9e1d9; }
.detail-table input::placeholder { color: #748391; font-weight: 400; }
.detail-table .row-pristine :is(input:not([type="checkbox"]), select):not(:focus, :hover) { color: transparent; }
.detail-table .row-pristine input:not(:focus, :hover)::placeholder { color: transparent; }
.detail-table input[type="number"] { appearance: textfield; }
.detail-table input[type="number"]::-webkit-inner-spin-button { appearance: none; }
.row-error { display: block; margin-top: 3px; }
.detail-table .empty-detail { text-align: center; color: var(--inbound-muted); }
.detail-table tfoot :is(th, td) {
  position: sticky;
  z-index: 1;
  bottom: 0;
  height: 36px;
  border-bottom: 0;
  color: var(--inbound-accent);
  background: #eaf7f2;
  font-weight: 650;
}
.detail-table tfoot small { margin-left: 5px; color: #53716b; font-weight: 400; }
.detail-table tfoot .tax-total-label { display: block; margin-left: 0; }
.stock-in-quality { padding: 8px 14px 0; }
.stock-in-quality-body { grid-template-columns: repeat(2, minmax(0, 1fr)) minmax(0, 1.5fr); margin-top: 7px; }
.stock-in-quality .quality-toggle { border-color: transparent; padding-inline: 0 5px; font-weight: 650; }
.quality-toggle svg { color: var(--inbound-accent); rotate: -90deg; }
.quality-toggle[aria-expanded="true"] svg { rotate: 0deg; }
.quality-toggle small, .attachment-list { color: var(--inbound-muted); font-size: 11px; }
.attachment-field input[type="file"] { padding: 4px 7px; }
.attachment-list { overflow-wrap: anywhere; }
.attachment-items { display: flex; flex-wrap: wrap; gap: 4px 10px; margin: 0; padding: 0; list-style: none; }
.attachment-items li { display: inline-flex; align-items: center; gap: 4px; }
.attachment-items .attachment-remove { min-height: 22px; padding: 2px 3px; }
.stock-in-footer { flex-wrap: wrap; padding: 10px 14px 12px; }
.clerk-field { flex: 0 1 200px; }
.remark-field { flex: 1 1 210px; }
.footer-actions { justify-content: flex-end; margin-left: auto; }
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-height: 31px;
  padding: 0 10px;
  border: 1px solid #d8e1e6;
  border-radius: 5px;
  color: #334452;
  background: #fff;
  font: inherit;
  font-size: 12px;
  white-space: nowrap;
  cursor: pointer;
}
.btn:hover:not(:disabled) { background: #f0f4f6; }
.btn:disabled { opacity: .55; cursor: not-allowed; }
.btn.primary { min-width: 104px; border-color: #08765a; color: #fff; background: #08765a; font-weight: 650; }
.btn.primary:hover:not(:disabled) { background: #08634b; }
.btn.secondary { border-color: #c7e1d8; color: #08765a; }
.btn.secondary:hover:not(:disabled) { background: #edf7f3; }
.btn.danger-outline { border-color: #f4ccd0; color: #a72e24; }
.btn.danger-outline:hover:not(:disabled) { background: #fff0ef; }
.btn.danger { border-color: #b42f37; color: #fff; background: #b42f37; }
.btn.danger:hover:not(:disabled) { background: #96313a; }
.btn.icon-button { flex: 0 0 auto; width: 31px; padding: 0; color: #62717f; }
.btn:focus-visible, .row-button:focus-visible, .product-trigger:focus-visible, .detail-table-wrap:focus-visible, .picker-product:focus-visible {
  outline: 2px solid #0f9f78;
  outline-offset: 1px;
}
.stock-in-picker {
  position: fixed;
  z-index: 1060;
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  max-width: calc(100vw - 24px);
  max-height: 360px;
  overflow: hidden;
  border: 1px solid #d4e2e6;
  border-radius: 6px;
  color: #17212b;
  background: #fff;
  box-shadow: 0 8px 23px #17212b26;
  font-size: 12px;
}
.picker-toolbar { display: flex; align-items: center; flex-shrink: 0; gap: 6px; padding: 7px; border-bottom: 1px solid #e7edf0; }
.picker-search { display: flex; flex: 1 1 auto; align-items: center; gap: 5px; min-width: 0; min-height: 31px; padding: 0 6px; border: 1px solid #dce5e8; border-radius: 4px; color: #637580; }
.picker-search:focus-within { border-color: #0f9f78; }
.picker-search svg { flex-shrink: 0; }
.picker-search input { width: 100%; min-width: 0; padding: 0; border: 0; outline: 0; color: #17212b; background: none; font: inherit; }
.picker-results { min-height: 0; overflow: auto; }
.picker-results table { width: 100%; table-layout: fixed; border-spacing: 0; }
.picker-results :is(th, td) { height: 34px; padding: 4px 7px; overflow: hidden; border-bottom: 1px solid #e8edf0; text-align: left; text-overflow: ellipsis; white-space: nowrap; }
.picker-results th { position: sticky; z-index: 1; top: 0; color: #526372; background: #f4f7f8; font-weight: 650; }
.picker-results th:first-child { width: 43%; }
.picker-results tbody tr { cursor: pointer; }
.picker-results tbody tr:is(:hover, :focus-within, .picker-active) { background: #eaf7f2; }
.picker-product { display: block; max-width: 100%; padding: 0; overflow: hidden; border: 0; color: #08765a; background: none; text-overflow: ellipsis; white-space: nowrap; font: inherit; font-weight: 650; cursor: pointer; }
.picker-state { margin: 0; padding: 10px 8px; color: #526372; text-align: center; }
.inner-confirm-overlay { position: fixed; z-index: 1080; inset: 0; display: grid; place-items: center; padding: 16px; background: #0f172a73; }
.inner-confirm { box-sizing: border-box; width: min(390px, 100%); padding: 22px; border-radius: 9px; color: #17212b; background: #fff; box-shadow: 0 20px 60px #0f172a4d; text-align: center; }
.inner-confirm h3 { margin: 0 0 8px; font-size: 17px; }
.inner-confirm p { margin: 0 0 17px; color: #526372; font-size: 13px; }
.confirm-actions { display: flex; justify-content: center; gap: 8px; }
@media (max-width: 1120px) {
  .stock-in-fields { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 760px) {
  .stock-in-fields, .stock-in-quality-body { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .clerk-field { flex-basis: 150px; }
}
@media (max-width: 480px) {
  .stock-in-header, .stock-in-fields, .stock-in-quality, .stock-in-footer { padding-inline: 9px; }
  .stock-in-detail, .stock-in-notice { margin-inline: 9px; }
  .stock-in-fields, .stock-in-quality-body { grid-template-columns: minmax(0, 1fr); }
  .form-field > span { min-width: 62px; padding-inline: 4px; }
  .stock-in-heading h2 { font-size: 15px; }
  .clerk-field, .remark-field { flex: 1 1 100%; }
  .footer-actions { flex-wrap: wrap; }
}
</style>
