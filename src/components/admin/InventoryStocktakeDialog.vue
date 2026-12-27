<template>
  <section
    ref="dialog"
    class="stocktake-dialog"
    role="region"
    aria-labelledby="stocktake-dialog-title"
    :aria-busy="busy || loadingDocument"
    @keydown.ctrl.q.prevent="save"
  >
      <form class="sheet" novalidate @submit.prevent="save">
        <header class="sheet-heading">
          <div class="sheet-title">
            <ClipboardList :size="19" aria-hidden="true" />
            <h2 id="stocktake-dialog-title">{{ title }}</h2>
            <span v-if="document?.isDeleted" class="archived-tag">已删除</span>
            <span v-else-if="readOnly" class="posted-tag">已审核</span>
          </div>
          <button class="close-button" type="button" aria-label="关闭盘点单" title="关闭" :disabled="busy" @click="requestClose">
            <X :size="20" aria-hidden="true" />
          </button>
        </header>

        <div v-if="loadingDocument" class="sheet-state" role="status">正在加载盘点单…</div>
        <div v-else-if="loadError" class="sheet-state" role="alert">
          <span>{{ loadError }}</span><button class="sheet-button" type="button" @click="loadDocument">重试</button>
        </div>
        <template v-else>
          <div class="sheet-fields">
            <label class="info-group">
              <span>门店</span>
              <select v-if="isNew" :value="form.storeId ?? ''" :disabled="busy" required @change="changeStore">
                <option value="">请选择门店</option>
                <option v-for="store in stores" :key="store.id" :value="Number(store.id)">{{ store.name }}</option>
              </select>
              <input v-else type="text" :value="storeName(form.storeId)" readonly />
            </label>
            <label class="info-group">
              <span>仓库 <b v-if="isNew">*</b></span>
              <select v-if="isNew" :value="form.warehouseId ?? ''" :disabled="busy || !form.storeId" required @change="changeWarehouse">
                <option value="">请选择仓库</option>
                <option v-for="warehouse in warehouseOptions" :key="warehouse.id" :value="Number(warehouse.id)">{{ warehouse.name }}</option>
              </select>
              <input v-else type="text" :value="warehouseName(form.warehouseId)" readonly />
            </label>
            <label class="info-group">
              <span>单据日期</span>
              <input ref="dateInput" v-model="form.documentDate" type="date" :readonly="!isNew" :disabled="busy" required />
            </label>
            <label class="info-group">
              <span>单据编号</span>
              <input type="text" :value="document?.documentNo ?? ''" readonly placeholder="保存时自动生成" />
            </label>
          </div>

          <p v-if="isNew && !warehouseOptions.length" class="scope-note">当前门店没有可盘点的仓库，请选择有权限的门店或联系管理员。</p>
          <p v-if="document?.isDeleted" class="scope-note">此单据已从列表移除。已有库存流水可继续查询。</p>
          <div v-if="draftModeMismatch" class="sheet-feedback error" role="alert">属性库存合并设置与该草稿的盘点口径不同。请恢复原设置后继续录入，或按当前设置新建盘点单。</div>
          <div v-else-if="staleModeRows.length" class="sheet-feedback error" role="alert">属性库存合并设置已变更，请重新选择标记行的商品并填写实盘数量。</div>
          <div v-if="feedback" class="sheet-feedback" :class="{ error: feedback.error }" :role="feedback.error ? 'alert' : 'status'">
            <span>{{ feedback.message }}</span>
            <button v-if="stockConflict && !draftModeMismatch" class="sheet-button" type="button" :disabled="busy" @click="refreshBookQuantities">{{ stockConflict.recount ? '重新盘这行' : '刷新账面数量' }}</button>
          </div>

          <div class="sheet-body">
            <div v-if="picker.open" class="stocktake-picker" :style="pickerStyle" role="region" aria-label="选择盘点商品">
              <div class="picker-toolbar">
                <div class="picker-types" role="group" aria-label="库存类型">
                  <button v-for="type in productTypes" :key="type.value" class="type-tab" type="button" :aria-pressed="picker.type === type.value" @click="setPickerType(type.value)">{{ type.label }}</button>
                </div>
                <label class="picker-search"><Search :size="15" aria-hidden="true" /><input
                  ref="pickerSearch" v-model.trim="picker.keyword" type="search" aria-label="搜索盘点商品" placeholder="搜索名称、编号、型号或批次" @keydown.enter.prevent="pickFirstResult"
                /></label>
                <button class="close-button picker-close" type="button" aria-label="关闭商品选择" @click="closePicker(true)"><X :size="17" aria-hidden="true" /></button>
              </div>
              <div v-if="optionsError" class="picker-state picker-error" role="alert">
                {{ optionsError }} <button class="sheet-button" type="button" @click="loadOptions">重试</button>
              </div>
              <InventoryProductPickerTable v-else
                :items="pickerItems" :item-key="optionKey" :item-disabled="chosenInAnotherRow"
                :loading="optionsLoading" :show-attributes="showAttributeColumn" :more-results="filteredOptions.length > pickerItems.length"
                :empty-message="picker.keyword ? '未找到匹配商品' : '该仓库没有可选的此类商品'"
                label="盘点商品选择列表" storage-key="inventory-stocktake-product-picker"
                quantity-field="bookQuantity" quantity-label="账面数量" @select="chooseOption"
              />
            </div>

            <div class="products-table-wrapper">
              <table v-table-layout="lineTableLayout" class="products-table" aria-label="盘点商品明细">
                <colgroup>
                  <col data-column-key="index" data-min-width="36" class="index-col" /><col data-column-key="actions" data-min-width="59" class="action-col" /><col data-column-key="product" data-min-width="96" class="product-col" /><col data-column-key="attribute" class="attribute-col" />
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
                        aria-haspopup="dialog" @click="openPicker(row, $event.currentTarget)"
                        @keydown.enter.prevent="openPicker(row, $event.currentTarget)"
                        @keydown.space.prevent="openPicker(row, $event.currentTarget)"
                        @keydown.down.prevent="openPicker(row, $event.currentTarget)"
                      />
                      <strong v-else class="product-name" :title="row.product?.productName">{{ row.product?.productName }}</strong>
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
            <label class="info-group clerk-field"><span>制单人</span><input type="text" :value="document?.createdBy || userStore.name || userStore.username || '—'" readonly /></label>
            <label class="info-group remark-field"><span>单据备注</span><input v-model.trim="form.remark" maxlength="500" type="text" :readonly="!editable" :disabled="busy" placeholder="可选填" /></label>
            <div class="footer-actions">
              <span v-if="document?.status === 'audited' && document.auditedBy" class="audit-note">{{ document.auditedBy }}已审核</span>
              <button v-if="editable" class="sheet-button primary save-button" type="submit" :disabled="busy || picker.open || Boolean(stockConflict) || !selectedRows.length || staleModeRows.length > 0">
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
import { ClipboardList, Plus, Search, Trash2, X } from '@lucide/vue'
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
const title = computed(() => isNew.value ? '新建盘点单' : readOnly.value ? '库存盘点单' : '录入盘点单')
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

onMounted(() => {
  if (isNew.value) {
    setInitialScope()
    void loadOptions()
  } else void loadDocument()
  nextTick(() => dialog.value?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
})
onBeforeUnmount(() => {
  optionController?.abort()
})
</script>

<style scoped>
.stocktake-dialog {
  width: 100%; max-width: none; min-height: 0; margin-top: 14px; overflow: visible;
  border: 1px solid #dce5e8; border-radius: 9px; color: #17212b; background: #fff;
  font: inherit; box-shadow: 0 2px 8px #17212b12;
}
.sheet { display: flex; flex-direction: column; min-height: 0; }
.sheet-heading, .sheet-title, .sheet-footer, .footer-actions { display: flex; align-items: center; gap: 9px; }
.sheet-heading { justify-content: space-between; gap: 8px; padding: 10px 14px; border-bottom: 1px solid #e9eef1; }
.sheet-title { flex-wrap: wrap; color: #08765a; }
.sheet-heading h2 { margin: 0 8px 0 0; color: #17212b; font-size: 17px; }
.sheet-button, .close-button { display: inline-flex; align-items: center; justify-content: center; gap: 5px; border: 1px solid #d8e1e6; border-radius: 5px; background: #fff; color: #334452; font: inherit; font-size: 12px; cursor: pointer; }
.sheet-button { padding: 0 11px; min-height: 31px; white-space: nowrap; }
.sheet-button.primary { border-color: #08765a; background: #08765a; color: #fff; font-weight: 650; }
.sheet-button.primary:hover:not(:disabled) { border-color: #08634b; background: #08634b; }
.sheet-button:disabled, .close-button:disabled { opacity: .5; cursor: not-allowed; }
.close-button { width: 31px; height: 31px; flex: 0 0 auto; color: #62717f; }
.close-button:hover:not(:disabled) { background: #f0f4f6; }
.posted-tag, .archived-tag { padding: 3px 8px; border-radius: 20px; font-size: 11px; font-weight: 600; }
.posted-tag { background: #e7f6ee; color: #16694d; }
.archived-tag { background: #eff2f5; color: #62717f; }
.sheet-fields { display: grid; grid-template-columns: repeat(4, minmax(0, 260px)); gap: 7px; padding: 12px 14px; }
.info-group { display: flex; align-items: stretch; min-width: 0; min-height: 34px; border: 1px solid #dce4e8; border-radius: 4px; font-size: 12px; }
.info-group > span { display: flex; align-items: center; justify-content: center; gap: 3px; min-width: 71px; padding: 0 8px; background: #f8fafb; color: #526372; border-right: 1px solid #e7edf0; white-space: nowrap; }
.info-group input, .info-group select { width: 100%; min-width: 0; padding: 0 8px; color: #17212b; background: #fff; border: 0; border-radius: 3px; font: inherit; }
.info-group input[readonly] { color: #526372; }
.info-group:focus-within { border-color: #0f9f78; }
.info-group input:focus, .info-group select:focus { outline: none; }
.info-group b, .products-table th b { color: #b42f37; }
.scope-note, .sheet-feedback { margin: 0 14px 8px; color: #526372; font-size: 12px; }
.sheet-feedback { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 8px 10px; color: #16694d; border-radius: 5px; background: #eaf7f1; }
.sheet-feedback.error { background: #fff0ef; color: #a72e24; }
.sheet-body { position: relative; margin: 0 14px; min-height: 0; display: flex; }
.products-table-wrapper { overflow: auto; width: 100%; border: 1px solid #dce5e8; border-radius: 4px; }
.products-table { width: 100%; min-width: 1100px; table-layout: fixed; border-spacing: 0; font-size: 12px; }
.index-col { width: 42px; }
.action-col { width: 61px; }
.product-col { width: 17%; }
.attribute-col { width: 8%; }
.spec-col { width: 9%; }
.unit-col { width: 52px; }
.warehouse-col, .category-col, .batch-col { width: 8%; }
.book-col, .count-col, .diff-col { width: 7%; }
.result-col { width: 65px; }
.products-table th, .products-table td { height: 43px; padding: 4px 8px; border-right: 1px solid #e8edf0; border-bottom: 1px solid #e8edf0; text-align: left; }
.products-table th:last-child, .products-table td:last-child { border-right: 0; }
.products-table thead th { position: sticky; top: 0; z-index: 1; height: 35px; background: #f4f7f8; color: #526372; font-weight: 650; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.products-table tbody tr:hover, .products-table tbody tr:focus-within { background: #f4fbf8; }
.products-table tbody tr.needs-selection { background: #fff0ef; }
.products-table .center { text-align: center; padding-inline: 3px; }
.products-table .numeric { text-align: right; font-variant-numeric: tabular-nums; }
.products-table .row-index { background: #f8fafb; color: #748391; font-variant-numeric: tabular-nums; }
.row-actions { display: flex; justify-content: center; align-items: center; gap: 3px; }
.row-button { display: inline-grid; place-items: center; width: 23px; height: 25px; padding: 0; color: #088361; background: transparent; border: 0; border-radius: 4px; cursor: pointer; }
.row-button.remove { color: #bc4851; }
.row-button:hover:not(:disabled) { background: #e6f3ed; }
.row-button.remove:hover:not(:disabled) { background: #fce7e8; }
.row-button:disabled { opacity: .45; cursor: not-allowed; }
.product-name, .cell-text { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.products-table .product-entry { padding-inline: 7px; border-color: #d7e1e6; background: #fff; color: #08765a; font-weight: 650; text-overflow: ellipsis; cursor: pointer; }
.products-table .product-entry:hover:not(:disabled) { border-color: #8cc5b5; }
.products-table .product-entry:disabled { opacity: .55; cursor: not-allowed; }
.batch-cell small { color: #62717f; }
.products-table td input, .products-table td select { width: 100%; height: 28px; min-width: 0; padding: 0 4px; border: 1px solid transparent; border-radius: 3px; outline: none; color: #17212b; background: transparent; font: inherit; }
.products-table td input:hover { border-color: #d7e1e6; }
.products-table td input:focus, .products-table td select:focus { border-color: #0f9f78; background: #fff; box-shadow: 0 0 0 1px #c6e9dc; }
.products-table td select.variant-entry { color: #17212b; cursor: pointer; }
.products-table .actual-cell input { border-color: #c9e1d9; color: #08765a; text-align: right; font-weight: 650; font-variant-numeric: tabular-nums; }
.products-table td input::placeholder { color: #85929c; font-weight: 400; }
.products-table td input[type="number"] { appearance: textfield; }
.products-table td input[type="number"]::-webkit-inner-spin-button { appearance: none; }
.gain { color: #08765a; font-weight: 650; }
.loss { color: #b42f37; font-weight: 650; }
.neutral { color: #657483; }
.products-table tfoot td, .products-table tfoot th { position: sticky; bottom: 0; z-index: 1; height: 36px; color: #08765a; background: #eaf7f2; border-bottom: 0; font-weight: 650; }
.products-table tfoot small { margin-left: 7px; color: #53716b; font-weight: 400; }
.products-table .empty-cell { height: 90px; text-align: center; color: #657483; }
.sheet-footer { padding: 12px 14px; }
.clerk-field { flex: 0 1 195px; }
.remark-field { flex: 1 1 auto; }
.footer-actions { justify-content: flex-end; }
.save-button { min-width: 126px; min-height: 34px; }
.audit-note { color: #526372; font-size: 12px; }
.sheet-state { display: flex; justify-content: center; align-items: center; gap: 8px; min-height: 160px; padding: 14px; color: #526372; font-size: 13px; }
.stocktake-picker { position: fixed; z-index: 1000; display: flex; flex-direction: column; box-sizing: border-box; max-width: calc(100vw - 24px); max-height: 360px; overflow: hidden; background: #fff; border: 1px solid #d4e2e6; border-radius: 6px; box-shadow: 0 8px 23px #17212b26; }
.picker-toolbar { display: flex; align-items: center; flex-wrap: wrap; flex-shrink: 0; gap: 7px; padding: 8px; border-bottom: 1px solid #e7edf0; }
.picker-types { display: flex; gap: 2px; padding: 2px; border: 1px solid #e3e9ec; background: #f5f8f9; border-radius: 5px; }
.type-tab { padding: 4px 9px; color: #526372; background: transparent; border: 1px solid transparent; border-radius: 4px; font: inherit; font-size: 12px; cursor: pointer; }
.type-tab[aria-pressed="true"] { color: #08765a; background: #fff; border-color: #d1e9e0; font-weight: 650; }
.picker-search { display: flex; flex: 1 1 140px; align-items: center; gap: 6px; min-height: 31px; padding: 0 7px; color: #637580; border: 1px solid #dce5e8; border-radius: 4px; }
.picker-search:focus-within { border-color: #0f9f78; }
.picker-search input { width: 100%; min-width: 0; border: 0; outline: none; color: #17212b; background: transparent; font: inherit; font-size: 12px; }
.picker-close { margin-left: auto; }
.picker-state { padding: 12px 8px; color: #62717f; text-align: center; font-size: 12px; }
.picker-error { color: #a72e24; }
@media (max-width: 760px) {
  .sheet-fields { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sheet-footer { flex-wrap: wrap; }
  .clerk-field { flex-basis: 150px; }
  .footer-actions { margin-left: auto; }
}
@media (max-width: 380px) {
  .info-group > span { min-width: 58px; padding-inline: 3px; }
  .sheet-heading h2 { margin-right: 0; font-size: 15px; }
}
</style>
