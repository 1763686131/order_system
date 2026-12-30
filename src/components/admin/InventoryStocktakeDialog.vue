<template>
  <section
    ref="dialog"
    class="stocktake-dialog inventory-document-panel"
    aria-labelledby="stocktake-dialog-title"
    :aria-busy="busy || loadingDocument"
    @keydown.ctrl.q.prevent="save"
  >
      <form class="sheet" novalidate @submit.prevent="save">
        <header class="sheet-heading">
          <h2 id="stocktake-dialog-title">基本信息</h2>
          <span v-if="document" class="inventory-document-status" :class="{ 'is-approved': !document.isDeleted && readOnly }">
            {{ document.isDeleted ? '已删除' : readOnly ? '已审核' : '待审核' }}
          </span>
        </header>

        <div v-if="loadingDocument" class="sheet-state" role="status">正在加载盘点单…</div>
        <div v-else-if="loadError" class="sheet-state" role="alert">
          <span>{{ loadError }}</span><button class="inventory-document-button" type="button" @click="loadDocument">重试</button>
        </div>
        <template v-else>
          <div class="sheet-fields">
            <label class="info-group">
              <span>门店 <b v-if="isNew" aria-hidden="true">*</b></span>
              <select v-if="isNew" :value="form.storeId ?? ''" :disabled="busy" required @change="changeStore">
                <option value="">请选择门店</option>
                <option v-for="store in stores" :key="store.id" :value="Number(store.id)">{{ store.name }}</option>
              </select>
              <input v-else type="text" :value="storeName(form.storeId)" readonly />
            </label>
            <label class="info-group">
              <span>仓库 <b v-if="isNew" aria-hidden="true">*</b></span>
              <select v-if="isNew" :value="form.warehouseId ?? ''" :disabled="busy || !form.storeId" required @change="changeWarehouse">
                <option value="">请选择仓库</option>
                <option v-for="warehouse in warehouseOptions" :key="warehouse.id" :value="Number(warehouse.id)">{{ warehouse.name }}</option>
              </select>
              <input v-else type="text" :value="warehouseName(form.warehouseId)" readonly />
            </label>
            <label class="info-group">
              <span>单据日期 <b v-if="isNew" aria-hidden="true">*</b></span>
              <input ref="dateInput" v-model="form.documentDate" type="date" :readonly="!isNew" :disabled="busy" :required="isNew" />
            </label>
            <label class="info-group">
              <span>单据编号</span>
              <input type="text" :value="document?.documentNo ?? ''" readonly placeholder="保存时自动生成" />
            </label>
          </div>

          <p v-if="isNew && !warehouseOptions.length" class="scope-note">当前门店没有可盘点的仓库，请选择有权限的门店或联系管理员。</p>
          <p v-if="document?.isDeleted" class="scope-note">此单据已从列表移除。已有库存流水可继续查询。</p>
          <div v-if="draftModeMismatch" class="inventory-document-alert is-error sheet-feedback" role="alert">属性库存合并设置与该草稿的盘点口径不同。请恢复原设置后继续录入，或按当前设置新建盘点单。</div>
          <div v-else-if="staleModeRows.length" class="inventory-document-alert is-error sheet-feedback" role="alert">属性库存合并设置已变更，请重新选择标记行的商品并填写实盘数量。</div>
          <div v-if="feedback" class="inventory-document-alert sheet-feedback" :class="feedback.error ? 'is-error' : 'is-success'">
            <span :role="feedback.error ? 'alert' : 'status'">{{ feedback.message }}</span>
            <button v-if="stockConflict && !draftModeMismatch" class="inventory-document-button" type="button" :disabled="busy" @click="refreshBookQuantities">{{ stockConflict.recount ? '重新盘这行' : '刷新账面数量' }}</button>
          </div>

          <div class="detail-heading">
            <div>
              <h2>商品明细</h2>
              <p v-if="editable">选择商品后填写实际数量，数量为 0 时也需录入。</p>
            </div>
            <button v-if="editable" class="inventory-document-button" type="button" :disabled="!canPick"
              aria-haspopup="dialog" :aria-expanded="picker.open" @click="openPicker(null, $event.currentTarget)">
              <Plus :size="16" aria-hidden="true" />选择商品
            </button>
          </div>

          <div class="sheet-body">
            <div v-if="picker.open" id="stocktake-product-picker" class="stocktake-picker" :style="pickerStyle" role="dialog" aria-label="选择盘点商品" @keydown.esc.stop.prevent="closePicker(true)">
              <div class="picker-toolbar">
                <div class="picker-types" role="group" aria-label="库存类型">
                  <button v-for="type in productTypes" :key="type.value" class="type-tab" type="button" :aria-pressed="picker.type === type.value" @click="setPickerType(type.value)">{{ type.label }}</button>
                </div>
                <label class="picker-search"><Search :size="15" aria-hidden="true" /><input
                  ref="pickerSearch" v-model.trim="picker.keyword" type="search" aria-label="搜索盘点商品" placeholder="搜索名称、编号、型号或批次" @keydown.enter.prevent="pickFirstResult"
                /></label>
                <button class="inventory-document-button picker-close" type="button" aria-label="关闭商品选择" @click="closePicker(true)"><X :size="17" aria-hidden="true" /></button>
              </div>
              <div v-if="optionsError" class="picker-state picker-error" role="alert">
                {{ optionsError }} <button class="inventory-document-button" type="button" @click="loadOptions">重试</button>
              </div>
              <InventoryProductPickerTable v-else
                :items="pickerItems" :item-key="optionKey" :item-disabled="chosenInAnotherRow"
                :loading="optionsLoading" :show-attributes="showAttributeColumn" :more-results="filteredOptions.length > pickerItems.length"
                :empty-message="picker.keyword ? '未找到匹配商品' : '该仓库没有可选的此类商品'"
                label="盘点商品选择列表" storage-key="inventory-stocktake-product-picker"
                quantity-field="bookQuantity" quantity-label="账面数量" @select="chooseOption"
              />
            </div>

            <div class="products-table-wrapper" tabindex="0" role="region" aria-label="盘点明细表格，可横向滚动">
              <table v-table-layout="lineTableLayout" class="products-table" aria-label="盘点商品明细">
                <colgroup>
                  <col data-column-key="index" data-min-width="36" class="index-col" /><col data-column-key="actions" data-min-width="60" class="action-col" /><col data-column-key="product" data-min-width="96" class="product-col" /><col data-column-key="attribute" class="attribute-col" />
                  <col v-if="showAttributeColumn" data-column-key="specification" class="spec-col" /><col data-column-key="unit" class="unit-col" /><col data-column-key="warehouse" class="warehouse-col" /><col data-column-key="category" class="category-col" /><col data-column-key="batch-location" class="batch-col" />
                  <col data-column-key="book" class="book-col" /><col data-column-key="counted" class="count-col" /><col data-column-key="result" class="result-col" /><col data-column-key="difference" class="diff-col" /><col data-column-key="remark" class="remark-col" />
                </colgroup>
                <thead>
                  <tr>
                    <th data-column-key="index" scope="col" class="center">序号</th><th data-column-key="actions" scope="col" class="center" :data-column-hideable="editable ? 'false' : undefined">操作</th><th data-column-key="product" scope="col" data-column-hideable="false">商品信息 <b v-if="editable">*</b></th>
                    <th data-column-key="attribute" scope="col">型号编码</th><th v-if="showAttributeColumn" data-column-key="specification" scope="col">属性规格</th><th data-column-key="unit" scope="col">单位</th><th data-column-key="warehouse" scope="col">所属仓库</th><th data-column-key="category" scope="col">分类</th><th data-column-key="batch-location" scope="col">批次 / 库位</th>
                    <th data-column-key="book" scope="col" class="numeric">账面数量</th><th data-column-key="counted" scope="col" class="numeric" data-min-width="76" :data-column-hideable="editable ? 'false' : undefined">实际数量 <b v-if="editable">*</b></th><th data-column-key="result" scope="col">盈亏类型</th>
                    <th data-column-key="difference" scope="col" class="numeric">盈亏数量</th><th data-column-key="remark" scope="col">行备注</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="(row, index) in rows" :key="row.key" :class="{ 'needs-selection': row.unavailable || stockModeChanged(row) }">
                    <td class="center row-index">{{ index + 1 }}</td>
                    <td class="center">
                      <div v-if="editable" class="row-actions">
                        <button class="row-button add" type="button" :aria-label="`在第 ${index + 1} 行下方插入`" title="插入一行" :disabled="!canPick" @click="addRow(index)"><Plus :size="15" aria-hidden="true" /></button>
                        <button v-if="!row.itemId" class="row-button remove" type="button" :aria-label="`删除第 ${index + 1} 行`" title="删除此行" :disabled="busy" @click="removeRow(row)"><Trash2 :size="14" aria-hidden="true" /></button>
                      </div>
                    </td>
                    <td class="product-cell">
                      <input
                        v-if="editable && !row.itemId" :id="`stocktake-product-${row.key}`" type="text" class="product-entry"
                        readonly :value="row.product?.productName || ''" :title="row.product?.productName"
                        :disabled="!canPick" :aria-label="`第 ${index + 1} 行商品：${row.product?.productName || '选择商品'}`"
                        aria-haspopup="dialog" :aria-controls="picker.open && picker.rowKey === row.key ? 'stocktake-product-picker' : undefined"
                        :aria-invalid="row.unavailable || stockModeChanged(row) || undefined"
                        @click="openPicker(row, $event.currentTarget)"
                        @keydown.enter.prevent="openPicker(row, $event.currentTarget)"
                        @keydown.space.prevent="openPicker(row, $event.currentTarget)"
                        @keydown.down.prevent="openPicker(row, $event.currentTarget)"
                      />
                      <strong v-else class="product-name" :title="row.product?.productName">{{ row.product?.productName }}</strong>
                      <small v-if="row.unavailable || stockModeChanged(row)" class="row-notice">{{ row.itemId ? '库存不可用' : '需重新选择' }}</small>
                    </td>
                    <td :title="row.product?.modelCode || row.product?.productCode"><span class="cell-text">{{ row.product?.modelCode || row.product?.productCode || (row.product ? '—' : '') }}</span></td>
                    <td v-if="showAttributeColumn" :title="row.product && attributeLabel(row.product)">
                      <select v-if="editable && !row.itemId && variantOptions(row).length"
                        class="variant-entry" :value="row.product.variantId" :disabled="busy || optionsLoading"
                        :aria-label="`第 ${index + 1} 行属性规格`" @change="changeVariant(row, $event.target.value)">
                        <option v-for="variant in variantOptions(row)" :key="variant.variantId" :value="variant.variantId">
                          {{ variant.variantId ? attributeLabel(variant) : '无属性库存' }}
                        </option>
                      </select>
                      <span v-else class="cell-text">{{ row.product ? attributeLabel(row.product) : '' }}</span>
                    </td>
                    <td>{{ row.product?.unit || (row.product ? '—' : '') }}</td>
                    <td><span class="cell-text" :title="row.product ? warehouseName(form.warehouseId) : ''">{{ row.product ? warehouseName(form.warehouseId) : '' }}</span></td>
                    <td><span class="cell-text" :title="row.product?.categoryName">{{ row.product?.categoryName || (row.product ? '—' : '') }}</span></td>
                    <td class="batch-cell">
                      <span class="cell-text" :title="row.product?.batchNo">{{ row.product?.batchNo || (row.product && !row.product.binCode ? '—' : '') }}</span>
                      <small v-if="row.product?.binCode" class="cell-text" :title="row.product.binCode">{{ row.product.binCode }}</small>
                    </td>
                    <td class="numeric">{{ row.product ? quantity(row.product.bookQuantity) : '' }}</td>
                    <td class="numeric actual-cell">
                      <input v-if="editable && row.product" :id="`stocktake-count-${row.key}`" v-model.number="row.countedQuantity" type="number" min="0" step="0.0000001" inputmode="decimal" :disabled="busy" :aria-label="`第 ${index + 1} 行实际数量`" placeholder="填数量" @keydown.enter.prevent="focusNextCount(index)" />
                      <span v-else>{{ row.product && validCount(row) ? quantity(row.countedQuantity) : '' }}</span>
                    </td>
                    <td :class="resultClass(difference(row))">{{ resultLabel(difference(row)) }}</td>
                    <td class="numeric" :class="resultClass(difference(row))">{{ difference(row) === null ? '' : signedQuantity(difference(row)) }}</td>
                    <td>
                      <input v-if="editable && row.product" v-model.trim="row.remark" type="text" maxlength="200" :disabled="busy" :aria-label="`第 ${index + 1} 行备注`" :title="row.remark" @keydown.enter.prevent="focusNextCount(index)" />
                      <span v-else class="cell-text" :title="row.remark">{{ row.remark }}</span>
                    </td>
                  </tr>
                  <tr v-if="readOnly && !rows.length"><td class="empty-cell" :colspan="13 + Number(showAttributeColumn)">这张盘点单没有商品明细。</td></tr>
                </tbody>
                <tfoot>
                  <tr>
                    <th scope="row" :colspan="8 + Number(showAttributeColumn)">合计 <small>{{ countedRows.length }} / {{ selectedRows.length }} 行已录入</small></th>
                    <td class="numeric" :title="bookTotals.title">{{ bookTotals.label }}</td>
                    <td class="numeric" :title="countTotals.title">{{ countTotals.label }}</td>
                    <td></td><td class="numeric" :title="diffTotals.title">{{ diffTotals.label }}</td><td></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>

          <footer class="sheet-footer">
            <div class="sheet-meta">
              <label class="info-group clerk-field"><span>制单人</span><input type="text" :value="document?.createdBy || userStore.name || userStore.username || '—'" readonly /></label>
              <label class="info-group remark-field"><span>单据备注</span><input v-model.trim="form.remark" maxlength="500" type="text" :readonly="!editable" :disabled="busy" placeholder="选填" /></label>
            </div>
            <div class="footer-actions">
              <span v-if="document?.status === 'audited' && document.auditedBy" class="audit-note">审核人：{{ document.auditedBy }}</span>
              <button class="inventory-document-button" type="button" :disabled="busy" @click="requestClose">{{ editable ? '取消' : '关闭盘点单' }}</button>
              <button v-if="editable" class="inventory-document-button is-primary save-button" type="submit" :disabled="busy || picker.open || Boolean(stockConflict) || !selectedRows.length || staleModeRows.length > 0">
                {{ busy ? '正在保存…' : '保存盘点单' }}
              </button>
            </div>
          </footer>
        </template>
      </form>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { Plus, Search, Trash2, X } from '@lucide/vue'
import request from '@/api/request'
import InventoryProductPickerTable from '@/components/admin/InventoryProductPickerTable.vue'
import { useInventoryProductPickerPosition } from '@/composables/useInventoryProductPickerPosition'
import { useUserStore } from '@/stores/user'

const props = defineProps({
  documentId: Number,
  recountItemId: Number,
  stores: { type: Array, required: true },
  warehouses: { type: Array, required: true },
  storeId: Number,
  warehouseId: Number,
  preferredType: { type: String, default: 'finished-product' },
  storeName: { type: Function, required: true },
  warehouseName: { type: Function, required: true }
})
const emit = defineEmits(['close', 'saved'])
const userStore = useUserStore()
const productTypes = [
  { value: 'finished-product', label: '成品库存' },
  { value: 'raw-material', label: '原材料库存' }
]
const dialog = ref(null)
const pickerSearch = ref(null)
const dateInput = ref(null)
const document = ref(null)
const loadingDocument = ref(false)
const loadError = ref('')
const busy = ref(false)
const feedback = ref(null)
const stockConflict = ref(null)
const rows = ref([])
const options = ref([])
const attributeStockMerged = ref(null)
const optionsLoading = ref(false)
const optionsError = ref('')
const picker = reactive({ open: false, rowKey: '', type: props.preferredType, keyword: '' })
const { pickerStyle, anchorPicker, detachPicker, updatePickerPosition } = useInventoryProductPickerPosition()
const form = reactive({ storeId: null, warehouseId: null, documentDate: localDate(), remark: '' })
const isNew = computed(() => !props.documentId)
const readOnly = computed(() => document.value?.status === 'audited' || Boolean(document.value?.isDeleted))
const draftModeMismatch = computed(() => !readOnly.value && attributeStockMerged.value !== null &&
  typeof document.value?.documentAttributeStockMerged === 'boolean' &&
  document.value.documentAttributeStockMerged !== attributeStockMerged.value)
const editable = computed(() => !loadingDocument.value && !loadError.value && !readOnly.value &&
  !draftModeMismatch.value && (isNew.value || Boolean(document.value)) &&
  userStore.hasPerm(isNew.value ? 'admin.inventory.stocktake.create' : 'admin.inventory.stocktake.edit'))
const showAttributeColumn = computed(() => readOnly.value || attributeStockMerged.value === false)
const warehouseOptions = computed(() => props.warehouses.filter(warehouse => Number(warehouse.storeId) === form.storeId))
const canPick = computed(() => editable.value && !busy.value && Boolean(form.storeId && form.warehouseId))
const selectedRows = computed(() => rows.value.filter(row => row.product))
const staleModeRows = computed(() => selectedRows.value.filter(stockModeChanged))
const countedRows = computed(() => selectedRows.value.filter(validCount))
const filteredOptions = computed(() => {
  const terms = picker.keyword.toLocaleLowerCase().split(/\s+/).filter(Boolean)
  return options.value.filter(option => option.productType === picker.type && terms.every(term =>
    [option.productName, option.productCode, option.modelCode,
      option.attributeSpecification || option.variantName, option.categoryName, option.batchNo, option.binCode]
      .some(value => String(value ?? '').toLocaleLowerCase().includes(term))))
})
const pickerItems = computed(() => filteredOptions.value.slice(0, 100))
const lineTableLayout = computed(() => ({
  storageKey: readOnly.value ? 'inventory-stocktake-detail-lines' : 'inventory-stocktake-entry-lines',
  resizeMode: 'fit',
  minWidth: 48,
  structureKey: JSON.stringify([editable.value, readOnly.value, showAttributeColumn.value, ...rows.value.map(row => row.key)]),
  onResize: updatePickerPosition,
  onReorder: updatePickerPosition
}))
const bookTotals = computed(() => summarize(selectedRows.value, row => Number(row.product.bookQuantity)))
const countTotals = computed(() => summarize(countedRows.value, row => Number(row.countedQuantity)))
const diffTotals = computed(() => summarize(countedRows.value, difference, signedQuantity))
const dirty = computed(() => form.remark !== (document.value?.remark ?? '') ||
  selectedRows.value.some(row => !row.itemId || rowChanged(row)))
const requestKey = globalThis.crypto?.randomUUID?.() ?? `stocktake-${Date.now()}-${Math.random().toString(36).slice(2)}`
let optionController
let pickerTrigger
let rowSequence = 0

function localDate() {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}
function newRow() {
  return { key: String(++rowSequence), product: null, countedQuantity: '', remark: '', unavailable: false }
}
function fillBlankRows() {
  while (rows.value.length < 6) rows.value.push(newRow())
}
function setInitialScope() {
  const requestedWarehouse = props.warehouses.find(warehouse => Number(warehouse.id) === props.warehouseId)
  const preferredStore = props.storeId || Number(requestedWarehouse?.storeId)
  form.storeId = Number(props.stores.find(store => Number(store.id) === preferredStore)?.id || props.stores[0]?.id) || null
  form.warehouseId = Number(warehouseOptions.value.find(warehouse => Number(warehouse.id) === props.warehouseId)?.id ||
    warehouseOptions.value[0]?.id) || null
  fillBlankRows()
}
function resetOptions() {
  optionController?.abort()
  optionController = null
  options.value = []
  attributeStockMerged.value = null
  optionsLoading.value = false
  optionsError.value = ''
  closePicker(false)
}
function resetScopeRows() {
  rows.value = []
  fillBlankRows()
  resetOptions()
  stockConflict.value = null
  feedback.value = null
  void loadOptions()
}
function canChangeScope() {
  return !selectedRows.value.length || window.confirm('更换仓库会清空已选商品和实盘数量，是否继续？')
}
function changeStore(event) {
  const id = Number(event.target.value) || null
  if (id === form.storeId) return
  if (!canChangeScope()) {
    event.target.value = form.storeId ?? ''
    return
  }
  form.storeId = id
  form.warehouseId = Number(warehouseOptions.value[0]?.id) || null
  resetScopeRows()
}
function changeWarehouse(event) {
  const id = Number(event.target.value) || null
  if (id === form.warehouseId) return
  if (!canChangeScope()) {
    event.target.value = form.warehouseId ?? ''
    return
  }
  form.warehouseId = id
  resetScopeRows()
}
function hydrate(result) {
  document.value = result
  attributeStockMerged.value = result.attributeStockMerged
  form.storeId = Number(result.storeId)
  form.warehouseId = Number(result.warehouseId)
  form.documentDate = result.documentDate
  form.remark = result.remark || ''
  rows.value = (result.items || []).map(item => ({
    key: String(++rowSequence),
    itemId: item.id,
    product: { ...item, bookQuantity: item.expectedAtCount ?? item.snapshotQuantity },
    countedQuantity: item.countedQuantity ?? '',
    savedQuantity: item.countedQuantity ?? '',
    remark: item.remark || '',
    savedRemark: item.remark || '',
    recount: false,
    unavailable: false
  }))
  if (!readOnly.value) fillBlankRows()
}
async function loadDocument() {
  loadingDocument.value = true
  loadError.value = ''
  try {
    const result = await request.get(`/inventory-stocktakes/${props.documentId}`)
    if (!result?.stocktake) throw new Error('盘点单不存在')
    hydrate(result.stocktake)
    const recountRow = selectedRows.value.find(row => row.itemId === props.recountItemId)
    if (recountRow && !readOnly.value && !draftModeMismatch.value) {
      stockConflict.value = { ...recountRow.product, recount: true }
      fail('该行库存已由另一张盘点单调整，请更新账面数量，再填写实盘数量。')
    }
  } catch (error) {
    loadError.value = errorMessage(error, '加载盘点单失败。')
  } finally {
    loadingDocument.value = false
  }
}
function addRow(index) {
  const row = newRow()
  rows.value.splice(index + 1, 0, row)
  nextTick(() => focusProduct(row))
}
function removeRow(row) {
  if (picker.rowKey === row.key) closePicker(false)
  rows.value = rows.value.filter(item => item.key !== row.key)
  fillBlankRows()
}
function focusProduct(row) {
  dialog.value?.querySelector(`#stocktake-product-${row.key}`)?.focus()
}
function focusCount(row) {
  dialog.value?.querySelector(`#stocktake-count-${row.key}`)?.focus()
}
function focusNextCount(index) {
  if (rows.value[index + 1]) {
    const next = rows.value[index + 1]
    if (next.product) focusCount(next)
    else focusProduct(next)
  } else if (canPick.value) addRow(index)
}
function optionKey(option) {
  return JSON.stringify([option.productType, Number(option.productId), Number(option.stockVariantId ?? option.variantId) || 0, option.batchNo || '', option.binCode || ''])
}
function stockModeChanged(row) {
  return Boolean(row.product && !row.itemId && attributeStockMerged.value != null &&
    row.product.attributeStockMerged !== attributeStockMerged.value)
}
function attributeLabel(product) {
  const variantId = product.selectedVariantId || product.variantId
  return product.attributeSpecification || product.variantName || (variantId ? `属性 #${variantId}` : '—')
}
function variantOptions(row) {
  if (!row.product || attributeStockMerged.value !== false || stockModeChanged(row)) return []
  const { productType, productId, batchNo, binCode } = row.product
  const variants = options.value.filter(option => option.productType === productType &&
    Number(option.productId) === Number(productId) && option.batchNo === batchNo &&
    option.binCode === binCode && !isUsedByAnotherRow(option, row.key))
  return variants.some(option => option.variantId) ? variants : []
}
function changeVariant(row, value) {
  const option = variantOptions(row).find(item => item.variantId === Number(value))
  if (!option || optionKey(option) === optionKey(row.product)) return
  row.product = option
  row.countedQuantity = ''
  row.unavailable = false
}
async function loadOptions() {
  if (!form.storeId || !form.warehouseId) return false
  optionController?.abort()
  const controller = new AbortController()
  optionController = controller
  optionsLoading.value = true
  optionsError.value = ''
  try {
    const result = await request.get('/inventory-stocktakes/options', {
      params: { storeId: form.storeId, warehouseId: form.warehouseId },
      signal: controller.signal
    })
    if (controller.signal.aborted) return false
    if (typeof result?.attributeStockMerged !== 'boolean') {
      optionsError.value = '盘点库存未返回属性库存设置，请刷新后重试。'
      return false
    }
    attributeStockMerged.value = result.attributeStockMerged
    options.value = (Array.isArray(result.data) ? result.data : []).map(option => ({
      ...option, attributeStockMerged: result.attributeStockMerged
    }))
    if (draftModeMismatch.value) closePicker(false)
    return true
  } catch (error) {
    if (!controller.signal.aborted) optionsError.value = errorMessage(error, '无法读取商品，请重试。')
    return false
  } finally {
    if (optionController === controller) optionsLoading.value = false
  }
}
async function openPicker(row, trigger) {
  if (!canPick.value) return
  let target = row || rows.value.find(item => !item.product)
  if (!target) {
    target = newRow()
    rows.value.push(target)
  }
  pickerTrigger = trigger
  picker.rowKey = target.key
  picker.type = target.product?.productType || picker.type
  picker.keyword = ''
  picker.open = true
  if (!optionsLoading.value) void loadOptions()
  await nextTick()
  if (!picker.open || picker.rowKey !== target.key || pickerTrigger !== trigger) return
  const input = globalThis.document.getElementById(`stocktake-product-${target.key}`)
  if (!row) input?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  anchorPicker(input || trigger)
  pickerSearch.value?.focus({ preventScroll: true })
}
function closePicker(restoreFocus) {
  picker.open = false
  detachPicker()
  if (restoreFocus) pickerTrigger?.focus({ preventScroll: true })
  pickerTrigger = null
}
function setPickerType(type) {
  picker.type = type
  pickerSearch.value?.focus()
}
function chosenInAnotherRow(option) {
  return isUsedByAnotherRow(option, picker.rowKey)
}
function isUsedByAnotherRow(option, rowKey) {
  const key = optionKey(option)
  return selectedRows.value.some(row => row.key !== rowKey && !stockModeChanged(row) && optionKey(row.product) === key)
}
function chooseOption(option) {
  const row = rows.value.find(row => row.key === picker.rowKey)
  if (!canPick.value || !row || row.itemId || chosenInAnotherRow(option)) return
  const same = row.product && !row.unavailable && !stockModeChanged(row) && optionKey(row.product) === optionKey(option)
  row.product = option
  row.unavailable = false
  if (!same) {
    row.countedQuantity = ''
    row.remark = ''
  }
  closePicker(false)
  nextTick(() => focusCount(row))
}
function pickFirstResult() {
  if (optionsLoading.value || optionsError.value) return
  const first = filteredOptions.value.find(option => !chosenInAnotherRow(option))
  if (first) chooseOption(first)
}
function validCount(row) {
  return row.countedQuantity !== '' && row.countedQuantity !== null && row.countedQuantity !== undefined
    && Number.isFinite(Number(row.countedQuantity)) && Number(row.countedQuantity) >= 0
}
function rowChanged(row) {
  return row.recount || row.countedQuantity !== row.savedQuantity || row.remark !== row.savedRemark
}
function difference(row) {
  if (!row.product || !validCount(row)) return null
  const raw = Number(row.countedQuantity) - Number(row.product.bookQuantity)
  return Math.abs(raw) < 0.00000005 ? 0 : raw
}
function resultClass(value) {
  return value > 0 ? 'gain' : value < 0 ? 'loss' : 'neutral'
}
function resultLabel(value) {
  return value === null ? '' : value > 0 ? '盘盈' : value < 0 ? '盘亏' : '无盈亏'
}
const quantityFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 7 })
function quantity(value) {
  return quantityFormat.format(Number(value) || 0)
}
function signedQuantity(value) {
  return `${value > 0 ? '+' : ''}${quantity(value)}`
}
function summarize(entries, field, format = quantity) {
  const totals = new Map()
  for (const row of entries) {
    const unit = row.product.unit || ''
    totals.set(unit, (totals.get(unit) || 0) + field(row))
  }
  const labels = [...totals.entries()].map(([unit, total]) => `${format(total)}${unit ? ` ${unit}` : ''}`)
  return { label: labels.length <= 1 ? labels[0] || '—' : '分单位', title: labels.join(' / ') }
}
function errorMessage(error, fallback) {
  return error?.response?.data?.message || fallback
}
function fail(message) {
  feedback.value = { error: true, message }
}
async function refreshBookQuantities() {
  busy.value = true
  let recountRow
  try {
    if (!(await loadOptions())) {
      fail(optionsError.value || '无法刷新账面数量，请重试。')
      return
    }
    if (draftModeMismatch.value || staleModeRows.value.length) {
      stockConflict.value = null
      feedback.value = null
      return
    }
    const latestOptions = new Map(options.value.map(option => [optionKey(option), option]))
    let missing = false
    const recountKey = stockConflict.value?.recount && optionKey(stockConflict.value)
    for (const row of selectedRows.value) {
      const isRecount = row.itemId && optionKey(row.product) === recountKey
      if (row.itemId && !isRecount && !row.recount) continue
      const latest = latestOptions.get(optionKey(row.product))
      row.unavailable = !latest
      if (latest) row.product = latest
      else missing = true
      if (isRecount && latest) {
        row.countedQuantity = ''
        row.recount = true
        recountRow = row
      }
    }
    if (recountKey && !recountRow) {
      fail('该行已由另一张盘点单调整，且当前库存明细无法重新选择。请核对该商品后新建盘点单。')
      return
    }
    stockConflict.value = null
    if (recountRow) {
      feedback.value = { message: '该行账面数量已更新，请重新填写实盘数量。' }
    } else if (missing) fail('有商品或批次已不可选，请在标记的行重新选商品。')
    else feedback.value = { message: '账面数量已更新，已保留你录入的实际数量。请核对差异后保存。' }
  } finally {
    busy.value = false
  }
  if (recountRow) nextTick(() => focusCount(recountRow))
}
function newItem(row) {
  const { balanceId, productType, productId, variantId, stockVariantId, batchNo, binCode, bookQuantity } = row.product
  const effectiveVariantId = attributeStockMerged.value ? 0 : Number(stockVariantId ?? variantId) || 0
  return {
    balanceId, productType, productId,
    variantId: effectiveVariantId, stockVariantId: effectiveVariantId,
    batchNo, binCode, bookQuantity,
    countedQuantity: row.countedQuantity,
    remark: row.remark
  }
}
async function save() {
  if (!editable.value || busy.value || picker.open || stockConflict.value || staleModeRows.value.length) return
  if (!form.storeId || !form.warehouseId) return fail('请选择盘点仓库。')
  if (typeof attributeStockMerged.value !== 'boolean') return fail('请先加载盘点库存。')
  if (!form.documentDate) {
    dateInput.value?.focus()
    return fail('请填写单据日期。')
  }
  if (!selectedRows.value.length) return fail('请至少选择一行商品。')
  const unavailableRow = selectedRows.value.find(row => row.unavailable)
  if (unavailableRow) {
    focusProduct(unavailableRow)
    return fail(`请重新选择第 ${rows.value.indexOf(unavailableRow) + 1} 行商品。`)
  }
  const invalidRow = selectedRows.value.find(row => !validCount(row) && (isNew.value || !row.itemId || row.recount || row.countedQuantity !== row.savedQuantity))
  if (invalidRow) {
    focusCount(invalidRow)
    return fail(`请填写第 ${rows.value.indexOf(invalidRow) + 1} 行实际数量，可填写 0。`)
  }
  busy.value = true
  feedback.value = null
  try {
    let result
    if (isNew.value) {
      result = await request.post('/inventory-stocktakes', {
        ...form, attributeStockMerged: attributeStockMerged.value, items: selectedRows.value.map(newItem), requestKey
      })
    } else {
      const updatedRows = selectedRows.value.filter(row => row.itemId && rowChanged(row))
      const addedRows = selectedRows.value.filter(row => !row.itemId)
      if (dirty.value) {
        result = await request.put(`/inventory-stocktakes/${props.documentId}/items`, {
          version: document.value.version,
          attributeStockMerged: attributeStockMerged.value,
          remark: form.remark,
          items: updatedRows.map(row => ({
            itemId: row.itemId,
            ...(row.recount || row.countedQuantity !== row.savedQuantity ? { countedQuantity: row.countedQuantity } : {}),
            ...(row.recount ? { recount: true, bookQuantity: row.product.bookQuantity } : {}),
            remark: row.remark
          })),
          newItems: addedRows.map(newItem)
        })
      }
    }
    const savedDocument = result?.stocktake || document.value
    if (!savedDocument) throw new Error('未收到保存结果')
    emit('saved', savedDocument)
  } catch (error) {
    const issue = error?.response?.data
    if (issue?.code === 'STOCKTAKE_MODE_CHANGED') {
      if (typeof issue.attributeStockMerged === 'boolean') attributeStockMerged.value = issue.attributeStockMerged
      if (document.value && typeof issue.documentAttributeStockMerged === 'boolean') {
        document.value.documentAttributeStockMerged = issue.documentAttributeStockMerged
      }
      stockConflict.value = null
      if (!draftModeMismatch.value) await loadOptions()
      if (draftModeMismatch.value || staleModeRows.value.length) return
    }
    if (issue?.code === 'STOCKTAKE_ALREADY_ADJUSTED' || issue?.code === 'STOCKTAKE_BOOK_CHANGED') {
      const previousRecount = selectedRows.value.some(row => row.recount && optionKey(row.product) === optionKey(issue))
      stockConflict.value = { ...issue, recount: !isNew.value && (issue.code === 'STOCKTAKE_ALREADY_ADJUSTED' || previousRecount) }
    }
    fail(errorMessage(error, '保存失败，请重试。'))
  } finally {
    busy.value = false
  }
}
function requestClose() {
  if (busy.value || (!readOnly.value && dirty.value && !window.confirm('有尚未保存的内容，确定关闭盘点单吗？'))) return
  emit('close')
}

defineExpose({ busy, requestClose })

onMounted(() => {
  if (isNew.value) {
    setInitialScope()
    void loadOptions()
  } else void loadDocument()
})
onBeforeUnmount(() => {
  optionController?.abort()
})
</script>

<style scoped>
.stocktake-dialog {
  min-width: 0;
  overflow: visible;
}

.sheet-heading, .detail-heading, .sheet-footer, .sheet-meta, .footer-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.sheet-heading, .detail-heading {
  justify-content: space-between;
  flex-wrap: wrap;
  padding: 14px 16px 0;
}

.sheet-heading h2, .detail-heading h2 {
  margin: 0;
  color: var(--inv-text);
  font-size: 15px;
  line-height: 1.4;
}

.sheet-fields {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  padding: 12px 16px 16px;
}

.info-group {
  display: grid;
  min-width: 0;
  gap: 5px;
  color: var(--inv-muted);
  font-size: 13px;
  font-weight: 500;
}

.info-group :is(input, select) {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  min-height: 36px;
  padding: 4px 10px;
  border: 1px solid var(--inv-entry-border);
  border-radius: 6px;
  color: var(--inv-text);
  background: var(--inv-surface);
  font: inherit;
  font-weight: 400;
}

.info-group select:not(:disabled) { cursor: pointer; }
.info-group input[readonly] { border-color: var(--inv-border); background: var(--inv-subtle); }
.info-group :is(input, select):disabled { opacity: .55; cursor: not-allowed; }
.info-group b, .products-table th b { margin-left: 2px; color: var(--inv-danger); }

.scope-note, .sheet-feedback { margin: 0 16px 12px; }
.scope-note, .detail-heading p { color: var(--inv-muted); font-size: 13px; line-height: 1.5; }
.detail-heading { padding-bottom: 12px; border-top: 1px solid var(--inv-line); }
.detail-heading p { margin: 4px 0 0; }
.sheet-body { position: relative; margin: 0 16px; min-width: 0; }
.products-table-wrapper {
  width: 100%;
  min-width: 0;
  overflow-x: auto;
  border: 1px solid var(--inv-border);
  border-radius: 6px;
  scroll-padding-inline: 8px;
}

.products-table { width: 100%; table-layout: fixed; border-spacing: 0; font-size: 13px; }
.index-col { width: 42px; }
.action-col { width: 64px; }
.product-col { width: 174px; }
.attribute-col, .spec-col { width: 104px; }
.unit-col { width: 48px; }
.warehouse-col, .batch-col { width: 96px; }
.category-col { width: 80px; }
.book-col, .diff-col { width: 86px; }
.count-col { width: 96px; }
.result-col { width: 76px; }
.remark-col { width: 120px; }

.products-table :is(th, td) {
  box-sizing: border-box;
  height: 42px;
  padding: 4px 8px;
  border-bottom: 1px solid var(--inv-line);
  text-align: left;
}

.products-table thead th {
  height: 38px;
  background: var(--inv-subtle);
  color: var(--inv-muted);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.products-table tbody tr:is(:hover, :focus-within) { background: var(--inv-tint); }
.products-table tbody tr.needs-selection { background: var(--inv-danger-bg); }
.products-table .center { text-align: center; padding-inline: 3px; }
.products-table .numeric { text-align: right; font-variant-numeric: tabular-nums; }
.products-table .row-index { color: var(--inv-muted); font-variant-numeric: tabular-nums; }
.row-actions { display: flex; justify-content: center; align-items: center; gap: 3px; }
.row-button {
  display: inline-grid;
  place-items: center;
  width: 26px;
  height: 28px;
  padding: 0;
  color: var(--inv-muted);
  background: transparent;
  border: 0;
  border-radius: 4px;
  cursor: pointer;
}

.row-button:hover:not(:disabled) { background: var(--inv-tint); color: var(--inv-accent); }
.row-button.remove:is(:hover, :focus-visible):not(:disabled) { background: var(--inv-danger-bg); color: var(--inv-danger); }
.row-button:disabled { opacity: .5; cursor: not-allowed; }
.product-name, .cell-text { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.row-notice { display: block; margin-top: 2px; color: var(--inv-danger); font-size: 12px; }
.batch-cell small { color: var(--inv-muted); }

.products-table td :is(input, select) {
  box-sizing: border-box;
  width: 100%;
  height: 30px;
  min-width: 0;
  padding: 0 5px;
  border: 1px solid var(--inv-border);
  border-radius: 4px;
  color: var(--inv-text);
  background: var(--inv-surface);
  font: inherit;
}

.products-table td :is(input, select):hover:not(:disabled) { border-color: var(--inv-entry-border); }
.products-table td input::placeholder { color: var(--inv-muted); font-weight: 400; }
.products-table td input.product-entry {
  padding-inline: 7px;
  border-color: var(--inv-entry-border);
  color: var(--inv-accent);
  font-weight: 600;
  text-overflow: ellipsis;
  cursor: pointer;
}

.products-table td input.product-entry:disabled { opacity: .55; cursor: not-allowed; }
.products-table td select.variant-entry { cursor: pointer; }
.products-table .actual-cell input {
  border-color: var(--inv-entry-border);
  text-align: right;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.products-table td input[type="number"] { appearance: textfield; }
.products-table td input[type="number"]::-webkit-inner-spin-button { appearance: none; }
.gain { color: var(--inv-success); font-weight: 600; }
.loss { color: var(--inv-danger); font-weight: 600; }
.neutral { color: var(--inv-muted); }
.products-table tfoot :is(td, th) {
  height: 36px;
  color: var(--inv-text);
  background: var(--inv-subtle);
  border-bottom: 0;
  font-weight: 600;
}

.products-table tfoot small { margin-left: 8px; color: var(--inv-muted); font-size: 12px; font-weight: 400; }
.products-table .empty-cell { height: 96px; text-align: center; color: var(--inv-muted); }
.sheet-footer { align-items: flex-end; flex-wrap: wrap; padding: 14px 16px 16px; }
.sheet-meta { flex: 1 1 340px; min-width: 0; }
.clerk-field { flex: 0 1 150px; }
.remark-field { flex: 1 1 auto; }
.footer-actions { flex-wrap: wrap; justify-content: flex-end; margin-left: auto; }
.save-button { min-width: 116px; }
.audit-note { min-width: 0; color: var(--inv-muted); font-size: 13px; overflow-wrap: anywhere; }

.sheet-state {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  align-items: center;
  gap: 8px;
  min-height: 160px;
  padding: 16px;
  color: var(--inv-muted);
  font-size: 13px;
}

.stocktake-picker {
  position: fixed;
  z-index: 1000;
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  max-width: calc(100vw - 24px);
  max-height: 360px;
  overflow: hidden;
  background: var(--inv-surface);
  border: 1px solid var(--inv-border);
  border-radius: var(--inv-radius);
  box-shadow: 0 8px 24px rgb(32 44 58 / 13%);
}

.picker-toolbar, .picker-types, .picker-search {
  display: flex;
  align-items: center;
  min-width: 0;
}

.picker-toolbar { flex-wrap: wrap; flex-shrink: 0; gap: 8px; padding: 8px; border-bottom: 1px solid var(--inv-border); }
.picker-types { gap: 2px; padding: 2px; border: 1px solid var(--inv-border); background: var(--inv-subtle); border-radius: 6px; }
.type-tab {
  min-height: 28px;
  padding: 3px 8px;
  color: var(--inv-muted);
  background: transparent;
  border: 1px solid transparent;
  border-radius: 4px;
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}

.type-tab[aria-pressed="true"] {
  color: var(--inv-accent);
  background: var(--inv-surface);
  border-color: var(--inv-border);
  font-weight: 600;
}

.type-tab:hover:not([aria-pressed="true"]) { background: var(--inv-tint); }
.picker-search {
  flex: 1 1 150px;
  gap: 8px;
  min-height: 34px;
  padding: 0 8px;
  color: var(--inv-muted);
  border: 1px solid var(--inv-entry-border);
  border-radius: 6px;
}

.picker-search svg { flex: 0 0 auto; }
.picker-search input { width: 100%; min-width: 0; border: 0; color: var(--inv-text); background: transparent; font: inherit; font-size: 13px; }
.picker-search input:focus { outline: none; }
.picker-close { width: 36px; padding-inline: 0; margin-left: auto; }
.picker-state { padding: 12px 8px; color: var(--inv-muted); text-align: center; font-size: 13px; }
.picker-error { color: var(--inv-danger); }

.stocktake-dialog :is(input, select, button, .products-table-wrapper):focus-visible, .picker-search:focus-within {
  outline: 2px solid var(--inv-accent);
  outline-offset: 2px;
}

.stocktake-dialog .picker-search input:focus-visible { outline: none; }

@media (max-width: 760px) {
  .sheet-fields { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sheet-heading, .detail-heading, .sheet-fields, .sheet-footer { padding-inline: 12px; }
  .sheet-body, .scope-note, .sheet-feedback { margin-inline: 12px; }
}

@media (max-width: 460px) {
  .sheet-meta { flex-basis: 100%; display: grid; }
  .footer-actions { width: 100%; }
  .picker-types { order: -2; }
  .picker-close { order: -1; }
  .picker-search { flex-basis: 100%; }
}

@media (pointer: coarse) {
  .info-group :is(input, select), .picker-search, .type-tab { min-height: 44px; }
  .info-group :is(input, select), .picker-search input { font-size: 16px; }
  .products-table td :is(input, select) { height: 38px; font-size: 16px; }
  .row-button { height: 36px; }
}
</style>
