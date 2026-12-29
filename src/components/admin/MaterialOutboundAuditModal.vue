<template>
  <teleport to="body">
    <div
      v-if="visible"
      class="material-edit-overlay"
      role="presentation"
      @click.self="requestClose"
    >
      <section
        class="material-edit-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="materialEditTitle"
        @click.stop
      >
        <form class="material-edit-form" @submit.prevent="submitChanges">
          <div class="top-info-bar">
            <div class="document-title">
              <span class="document-eyebrow">原材料出库</span>
              <h2 id="materialEditTitle">{{ isCreateMode ? '新增录入' : '修改' }}</h2>
            </div>

            <div class="header-fields">
              <label class="info-group source-field">
                <span>单据来源</span>
                <input :value="sourceLabel" type="text" readonly />
              </label>
              <label class="info-group">
                <span>门店</span>
                <select
                  v-model="form.storeId"
                  :disabled="!editing || saving || selectedStoreUnavailable || storeLocked"
                  aria-label="门店"
                  :title="storeLocked ? '已生成过关联成品单，不能变更来源门店' : undefined"
                  @change="syncStore"
                >
                  <option value="">请选择门店</option>
                  <option v-if="selectedStoreUnavailable" :value="form.storeId" disabled>
                    {{ currentStoreName }}（当前单据门店）
                  </option>
                  <option v-for="store in availableStores" :key="store.id" :value="String(store.id)">
                    {{ store.name }}
                  </option>
                </select>
              </label>
              <label class="info-group">
                <span>出库仓库</span>
                <select
                  v-model="form.warehouseId"
                  :disabled="!editing || saving"
                  aria-label="出库仓库"
                  @change="syncWarehouse"
                >
                  <option value="">请选择仓库</option>
                  <option
                    v-for="warehouse in availableWarehouses"
                    :key="warehouse.id"
                    :value="String(warehouse.id)"
                  >
                    {{ warehouse.name }}
                  </option>
                </select>
              </label>
              <label v-if="!isCreateMode" class="info-group material-source-field">
                <span>触屏原材料</span>
                <div class="product-picker">
                  <input
                    v-model="rawProductQuery"
                    :readonly="!editing || saving"
                    type="text"
                    autocomplete="off"
                    aria-label="触屏原材料"
                    @focus="openPicker('raw-top')"
                    @input="openPicker('raw-top')"
                  />
                  <div v-if="activePicker === 'raw-top' && editing" class="picker-options">
                    <button
                      v-for="product in filteredRawProducts(rawProductQuery)"
                      :key="product.id"
                      type="button"
                      @mousedown.prevent="selectRawProduct(product, 0)"
                    >
                      <strong>{{ product.name }}</strong>
                      <small>{{ product.code || '无编码' }} · {{ product.specification || '无型号编码' }}</small>
                    </button>
                    <span v-if="filteredRawProducts(rawProductQuery).length === 0" class="picker-empty">
                      没有匹配的原材料
                    </span>
                  </div>
                </div>
              </label>
              <label class="info-group date-field">
                <span>单据日期</span>
                <input
                  v-model="form.documentDate"
                  :class="{ invalid: errors.documentDate }"
                  :disabled="!editing || saving"
                  type="date"
                  aria-label="单据日期"
                />
                <small v-if="errors.documentDate" class="top-error">{{ errors.documentDate }}</small>
              </label>
              <label class="info-group document-no-field">
                <span>单据编号</span>
                <input :value="record?.documentNo || (isCreateMode ? '保存后生成' : '-')" type="text" readonly />
              </label>
            </div>

            <div class="toolbar-actions">
              <span class="document-status">草稿</span>
              <button
                type="button"
                class="close-button"
                aria-label="关闭"
                title="关闭"
                :disabled="saving"
                @click="requestClose"
              >
                ×
              </button>
            </div>
          </div>

          <div class="table-state" :class="{ error: optionsError }">
            <span v-if="optionsLoading">正在加载门店、仓库、商品和库存资料...</span>
            <template v-else-if="optionsError">
              <span>{{ optionsError }}</span>
              <button type="button" class="inline-button" @click="loadOptions">重新加载</button>
            </template>
          </div>
          <p v-if="!optionsLoading && !optionsError" class="table-state">
            出库审核时选择是否生成成品单；成品资料统一在入库记录中填写。
          </p>

          <div v-if="!optionsLoading && !optionsError" class="products-table-wrapper">
            <table class="products-table">
              <colgroup>
                <col style="width: 6%" />
                <col style="width: 5%" />
                <col :style="{ width: showAttributeColumn ? '18%' : '20%' }" />
                <col :style="{ width: showAttributeColumn ? '9%' : '10%' }" />
                <col :style="{ width: showAttributeColumn ? '12%' : '15%' }" />
                <col v-if="showAttributeColumn" style="width: 8%" />
                <col :style="{ width: showAttributeColumn ? '11%' : '12%' }" />
                <col style="width: 10%" />
                <col :style="{ width: showAttributeColumn ? '9%' : '10%' }" />
                <col style="width: 12%" />
              </colgroup>
              <thead>
                <tr>
                  <th>操作</th>
                  <th>序号</th>
                  <th>原材料</th>
                  <th>编码</th>
                  <th>型号编码 / 单位</th>
                  <th v-if="showAttributeColumn">属性/规格</th>
                  <th>出库仓库</th>
                  <th>仓库原材料数量</th>
                  <th>出库数量</th>
                  <th>行备注</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, index) in rows" :key="row.id" class="data-row">
                  <td class="row-actions-cell">
                    <button
                      type="button"
                      class="row-action add"
                      title="增加栏目"
                      :disabled="!editing || saving"
                      @click="addRow"
                    >
                      +
                    </button>
                    <button
                      type="button"
                      class="row-action delete"
                      title="删除栏目"
                      :disabled="!editing || saving || rows.length <= 1"
                      @click="removeRow(index)"
                    >
                      ×
                    </button>
                  </td>
                  <td class="center">{{ index + 1 }}</td>
                  <td>
                    <div class="product-picker">
                      <input
                        v-model="row.productQuery"
                        class="table-input"
                        :class="{ invalid: rowErrors[index]?.productId }"
                        :readonly="!editing || saving"
                        type="text"
                        autocomplete="off"
                        aria-label="原材料商品"
                        @focus="openPicker(`raw-${index}`)"
                        @input="openPicker(`raw-${index}`)"
                      />
                      <div v-if="activePicker === `raw-${index}` && editing" class="picker-options">
                        <button
                          v-for="product in filteredRawProducts(row.productQuery)"
                          :key="product.id"
                          type="button"
                          @mousedown.prevent="selectRawProduct(product, index)"
                        >
                          <strong>{{ product.name }}</strong>
                          <small>{{ product.code || '无编码' }} · {{ product.specification || '无型号编码' }}</small>
                        </button>
                        <span v-if="filteredRawProducts(row.productQuery).length === 0" class="picker-empty">
                          没有匹配的原材料
                        </span>
                      </div>
                    </div>
                    <small v-if="rowErrors[index]?.productId" class="cell-error">
                      {{ rowErrors[index].productId }}
                    </small>
                  </td>
                  <td>
                    <span v-if="hasMaterial(row)" class="table-cell-value">
                      {{ row.productCode || '-' }}
                    </span>
                  </td>
                  <td>
                    <template v-if="hasMaterial(row)">
                      <div class="combined-spec">{{ row.specification || '-' }}</div>
                      <small class="cell-subtext">{{ row.unit || '-' }}</small>
                    </template>
                  </td>
                  <td v-if="showAttributeColumn">
                    <select
                      v-if="rawVariantsFor(row.productId, row.variantId).length"
                      v-model="row.variantId"
                      class="table-input"
                      :class="{ invalid: rowErrors[index]?.variantId }"
                      :disabled="!editing || saving"
                      :required="rawVariantRequired(row)"
                      aria-label="原材料属性"
                      @change="selectRawVariant(row)"
                    >
                      <option value="">{{ rawVariantRequired(row) ? '请选择属性' : '无' }}</option>
                      <option
                        v-for="variant in rawVariantsFor(row.productId, row.variantId)"
                        :key="variant.id"
                        :value="String(variant.id)"
                      >{{ variant.name }}{{ variant.enabled === false ? '（已停用）' : '' }}</option>
                    </select>
                    <span v-else-if="hasMaterial(row)" class="table-cell-value">无</span>
                    <small v-if="rowErrors[index]?.variantId" class="cell-error">
                      {{ rowErrors[index].variantId }}
                    </small>
                  </td>
                  <td>
                    <template v-if="hasMaterial(row)">
                      <select
                        v-model="form.warehouseId"
                        class="table-input"
                        :disabled="!editing || saving"
                        aria-label="出库仓库"
                        @change="syncWarehouse"
                      >
                        <option value="">请选择仓库</option>
                        <option
                          v-for="warehouse in availableWarehouses"
                          :key="warehouse.id"
                          :value="String(warehouse.id)"
                        >
                          {{ warehouse.name }}
                        </option>
                      </select>
                      <small v-if="rowErrors[index]?.warehouseId" class="cell-error">
                        {{ rowErrors[index].warehouseId }}
                      </small>
                    </template>
                  </td>
                  <td class="right">
                    <span v-if="hasMaterial(row)" class="table-cell-value">
                      {{ formatNumber(row.currentStock) }}
                    </span>
                  </td>
                  <td class="right">
                    <template v-if="hasMaterial(row)">
                      <input
                        v-model="row.quantity"
                        class="table-input number-input"
                        :class="{ invalid: rowErrors[index]?.quantity }"
                        :readonly="!editing || saving"
                        type="number"
                        min="0"
                        step="0.0001"
                        placeholder="出库数量"
                        aria-label="出库数量"
                      />
                      <small v-if="rowErrors[index]?.quantity" class="cell-error">
                        {{ rowErrors[index].quantity }}
                      </small>
                    </template>
                  </td>
                  <td>
                    <input
                      v-if="hasMaterial(row)"
                      v-model.trim="row.remark"
                      class="table-input"
                      :readonly="!editing || saving"
                      type="text"
                      maxlength="200"
                      placeholder="选填"
                      aria-label="原材料行备注"
                    />
                  </td>
                </tr>
                <tr class="total-row">
                  <td :colspan="showAttributeColumn ? 6 : 5" class="center">合计</td>
                  <td></td>
                  <td class="right">
                    <span v-if="hasActiveProducts">-</span>
                  </td>
                  <td class="right">
                    <span v-if="hasActiveProducts">{{ formatNumber(totalQuantity) }}</span>
                  </td>
                  <td></td>
                </tr>
              </tbody>
            </table>
          </div>

          <div v-if="formError" class="form-error" role="alert">{{ formError }}</div>

          <div class="bottom-info-bar">
            <div class="finance-row-full">
              <label class="info-group">
                <span>制单人</span>
                <input :value="createdByDisplay" type="text" readonly />
              </label>
              <label class="info-group">
                <span>制单时间</span>
                <input :value="createdAtDisplay" type="text" readonly />
              </label>
              <label class="info-group wide remark-field">
                <span>单据备注</span>
                <input
                  v-model.trim="form.remark"
                  type="text"
                  maxlength="200"
                  placeholder="请输入单据备注"
                  :readonly="!editing || saving"
                />
              </label>
              <label v-if="isTouchDraft" class="info-group">
                <span>成品数量（kg）</span>
                <input
                  v-model="form.producedQuantity"
                  type="number"
                  step="any"
                  inputmode="decimal"
                  placeholder="必填"
                  :class="{ invalid: errors.producedQuantity }"
                  aria-label="成品数量（kg）"
                  aria-required="true"
                  :aria-invalid="Boolean(errors.producedQuantity)"
                  :readonly="!editing || saving"
                />
              </label>
              <label class="info-group">
                <span>修改人</span>
                <input :value="currentUserName" type="text" readonly />
              </label>
              <label class="info-group">
                <span>单据状态</span>
                <input value="草稿，待审核" type="text" readonly />
              </label>
            </div>
            <div class="finance-row">
              <button
                v-if="editing"
                type="button"
                class="edit-button secondary"
                :disabled="saving"
                @click="cancelEditing"
              >
                {{ isCreateMode ? '取消录入' : '取消修改' }}
              </button>
              <button
                v-if="canSave"
                type="submit"
                class="edit-button primary bottom-edit-button"
                :disabled="saving || optionsLoading || Boolean(optionsError)"
              >
                {{ saving ? '保存中...' : (isCreateMode ? '保存出库草稿' : (editing ? '保存修改' : '修改')) }}
              </button>
            </div>
          </div>
        </form>
      </section>
    </div>
  </teleport>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { filterActiveStores } from '@/utils/storeHelper'

const props = defineProps({
  visible: { type: Boolean, default: false },
  record: { type: Object, default: null },
  mode: { type: String, default: 'edit' }
})

const emit = defineEmits(['close', 'updated'])
const userStore = useUserStore()
const minVisibleRows = 5

const stores = ref([])
const warehouses = ref([])
const rawProducts = ref([])
const stockBalances = ref([])
const units = ref([])
const rows = ref([])
const activePicker = ref('')
const rawProductQuery = ref('')
const optionsLoading = ref(false)
const optionsError = ref('')
const optionsLoaded = ref(false)
const saving = ref(false)
const editing = ref(false)
const formError = ref('')
const initializedRecordId = ref(null)

const form = reactive({
  storeId: '',
  warehouseId: '',
  warehouseName: '',
  documentDate: '',
  remark: '',
  producedQuantity: ''
})

const errors = reactive({
  documentDate: '',
  producedQuantity: ''
})
const rowErrors = ref([])

const currentUserName = computed(() => userStore.name || userStore.username || '当前操作员')
const showAttributeColumn = computed(() => rawProducts.value.some(product => product?.attributeStockMerged === false))
const isCreateMode = computed(() => props.mode === 'create')
const isTouchDraft = computed(() => (
  !isCreateMode.value && props.record?.source === 'touch' && props.record?.status === 'draft'
))
const storeLocked = computed(() => !isCreateMode.value && Boolean(props.record?.hasFinishedInbound || props.record?.finishedInboundId))
const canSave = computed(() => userStore.hasPerm(`admin.inventory.material_outbound.${isCreateMode.value ? 'create' : 'edit'}`))
const sourceLabel = computed(() => {
  if (isCreateMode.value) return '后台录入'
  return props.record?.source === 'touch'
    ? '触屏端辅助输入'
    : (props.record?.source || '-')
})
const createdByDisplay = computed(() => (
  isCreateMode.value ? currentUserName.value : (props.record?.createdBy || '-')
))
const createdAtDisplay = computed(() => (
  isCreateMode.value ? '-' : (props.record?.createdAt || '-')
))
const filledRows = computed(() => rows.value.filter(row => (
  row.productId
  || row.productQuery
  || row.quantity !== ''
  || row.remark
)))
const hasMaterial = row => Boolean(
  row.productId || String(row.productQuery || '').trim()
)
const hasActiveProducts = computed(() => rows.value.some(hasMaterial))
const totalQuantity = computed(() => rows.value.reduce(
  (sum, row) => sum + Number(row.quantity || 0),
  0
))
const availableStores = computed(() => filterActiveStores(stores.value))
const selectedStoreUnavailable = computed(() => Boolean(form.storeId) &&
  !availableStores.value.some(item => String(item.id) === String(form.storeId)))
const currentStoreName = computed(() => stores.value.find(
  item => String(item.id) === String(form.storeId)
)?.name || props.record?.storeName || `门店 ${form.storeId}`)
const availableWarehouses = computed(() => warehouses.value.filter(item => {
  if (item.status === 'inactive') return false
  return !form.storeId
    || !item.storeId
    || String(item.storeId) === String(form.storeId)
}))
const formatNumber = value => Number(value || 0).toLocaleString('zh-CN', {
  maximumFractionDigits: 3
})

const parseIds = value => {
  if (Array.isArray(value)) return value
  if (!value) return []
  try {
    const parsed = JSON.parse(value)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return String(value).split(',').map(item => item.trim()).filter(Boolean)
  }
}

const productUnit = product => product?.unit
  || product?.unitName
  || units.value.find(unit => String(unit.id) === String(product?.unitId ?? product?.unit_id))?.name
  || ''

const makeRow = item => ({
  id: `row-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
  existingItemId: item?.id,
  productId: item?.productId ? String(item.productId) : '',
  productQuery: item?.productName || '',
  productCode: item?.productCode || '',
  productName: item?.productName || '',
  specification: item?.specification || '',
  unit: item?.unit || '',
  variantId: item?.variantId ? String(item.variantId) : item?.variant_id ? String(item.variant_id) : '',
  variantName: item?.variantName || item?.variant_name || '',
  warehouseId: form.warehouseId,
  quantity: item?.quantity != null ? String(item.quantity) : '',
  currentStock: 0,
  remark: item?.remark || ''
})

const ensureMinimumRows = () => {
  while (rows.value.length < minVisibleRows) {
    rows.value.push(makeRow())
  }
}

const clearErrors = () => {
  errors.documentDate = ''
  errors.producedQuantity = ''
  rowErrors.value = []
  formError.value = ''
}

const localDate = () => {
  const date = new Date()
  const offset = date.getTimezoneOffset()
  return new Date(date.getTime() - offset * 60000).toISOString().slice(0, 10)
}

const resetForm = ({ editable = isCreateMode.value } = {}) => {
  clearErrors()
  if (isCreateMode.value) {
    editing.value = canSave.value
    form.storeId = ''
    form.warehouseId = ''
    form.warehouseName = ''
    form.documentDate = localDate()
    form.remark = ''
    form.producedQuantity = ''
    rows.value = [makeRow()]
    ensureMinimumRows()
    rawProductQuery.value = ''
    return
  }

  editing.value = editable && canSave.value
  form.storeId = props.record?.storeId ? String(props.record.storeId) : ''
  form.warehouseId = props.record?.warehouseId ? String(props.record.warehouseId) : ''
  form.warehouseName = props.record?.warehouseName || ''
  form.documentDate = props.record?.documentDate || ''
  form.remark = props.record?.remark || ''
  form.producedQuantity = isTouchDraft.value ? (props.record.touchProducedQuantity ?? '') : ''
  const sourceRows = Array.isArray(props.record?.items) && props.record.items.length
    ? props.record.items
    : [props.record?.primaryItem]
  rows.value = sourceRows.filter(Boolean).map(makeRow)
  if (rows.value.length === 0) rows.value = [makeRow()]
  ensureMinimumRows()
  rawProductQuery.value = rows.value[0]?.productQuery || ''
}

const filteredRawProducts = query => {
  const text = String(query || '').trim().toLowerCase()
  return rawProducts.value.filter(product => {
    if (product.enabled === false) return false
    const storeIds = parseIds(product.storeIds ?? product.store_ids)
    if (storeIds.length && form.storeId && !storeIds.some(id => String(id) === String(form.storeId))) {
      return false
    }
    if (!text) return true
    return [product.name, product.code, product.specification]
      .some(value => String(value || '').toLowerCase().includes(text))
  })
}

const rawVariantsFor = (productId, selectedVariantId = '') => {
  const product = rawProducts.value.find(item => String(item.id) === String(productId))
  if (!product?.enableAttributes) return []
  const variants = Array.isArray(product.attributeCombinations) ? product.attributeCombinations : []
  return variants.filter(variant => (
    variant.enabled !== false || String(variant.id) === String(selectedVariantId)
  ))
}

const rawVariantRequired = row => {
  const product = rawProducts.value.find(item => String(item.id) === String(row?.productId))
  return Boolean(product?.attributeStockMerged === false && rawVariantsFor(row?.productId, row?.variantId)
    .some(variant => variant.enabled !== false))
}

const stockFor = (productId, warehouseId, storeId, variantId = '') => {
  const product = rawProducts.value.find(item => String(item.id) === String(productId))
  const merged = product?.attributeStockMerged !== false
  const splitStockRequired = !merged && rawVariantsFor(productId, variantId)
    .some(variant => variant.enabled !== false)
  if (splitStockRequired && !variantId) return 0
  return stockBalances.value
  .filter(item => (
    String(item.productId) === String(productId)
    && (merged || String(item.variantId || item.variant_id || 0) === String(variantId || 0))
    && String(item.warehouseId) === String(warehouseId)
    && String(item.storeId) === String(storeId)
  ))
  .reduce((sum, item) => sum + Number(item.quantity || 0), 0)
}

const refreshRowStock = row => {
  row.currentStock = row.productId
    ? stockFor(row.productId, form.warehouseId, form.storeId, row.variantId)
    : 0
  row.warehouseId = form.warehouseId
}

const refreshAllStock = () => rows.value.forEach(refreshRowStock)

const loadOptions = async () => {
  optionsLoading.value = true
  optionsError.value = ''
  optionsLoaded.value = false
  try {
    const results = await Promise.all([
      request({ url: '/stores', method: 'GET' }),
      request({ url: '/warehouses', method: 'GET' }),
      request({ url: '/material-outbound-settings', method: 'GET' }),
      request({ url: '/stock-balances', method: 'GET', params: { type: 'raw-material' } }),
      request({ url: '/products/units/measurements', method: 'GET' })
    ])
    stores.value = Array.isArray(results[0]) ? results[0] : []
    warehouses.value = Array.isArray(results[1]) ? results[1] : []
    const settings = results[2] || {}
    rawProducts.value = Array.isArray(settings.products)
      ? settings.products
      : (Array.isArray(settings.allowedProducts) ? settings.allowedProducts : [])
    stockBalances.value = Array.isArray(results[3]) ? results[3] : []
    units.value = Array.isArray(results[4]) ? results[4] : (results[4]?.measurements || [])
    const currentRaw = props.record?.primaryItem
    if (
      currentRaw?.productId
      && !rawProducts.value.some(item => String(item.id) === String(currentRaw.productId))
    ) {
      rawProducts.value.push({
        id: currentRaw.productId,
        code: currentRaw.productCode || '',
        name: currentRaw.productName || '',
        specification: currentRaw.specification || '',
        unit: currentRaw.unit || '',
        enabled: true
      })
    }
    optionsLoaded.value = true
    rows.value.forEach(row => {
      const product = rawProducts.value.find(item => String(item.id) === String(row.productId))
      if (product) {
        row.productName = product.name || ''
        row.productQuery = product.name || ''
        row.productCode = product.code || ''
        row.specification = product.specification || ''
        row.unit = productUnit(product)
      }
    })
    refreshAllStock()
  } catch (error) {
    optionsError.value = error?.response?.data?.message || '基础资料和库存加载失败。'
  } finally {
    optionsLoading.value = false
  }
}

const initialize = async () => {
  const initializationKey = isCreateMode.value
    ? 'create'
    : (props.record?.id || null)
  if (!isCreateMode.value && !props.record) return
  if (initializedRecordId.value !== initializationKey) {
    initializedRecordId.value = initializationKey
    resetForm({ editable: true })
  }
  if (!optionsLoaded.value) {
    await loadOptions()
  } else {
    refreshAllStock()
  }
}

const openPicker = key => {
  if (editing.value) activePicker.value = key
}

const selectRawProduct = (product, index) => {
  const row = rows.value[index] || rows.value[0]
  if (!row) return
  row.productId = String(product.id)
  row.productQuery = product.name || ''
  row.productName = product.name || ''
  row.productCode = product.code || ''
  row.specification = product.specification || ''
  row.unit = productUnit(product)
  if (product.attributeStockMerged === false) {
    const variants = rawVariantsFor(product.id)
    const selected = variants.find(variant => variant.enabled !== false) || variants[0]
    row.variantId = selected ? String(selected.id) : ''
    row.variantName = selected?.name || ''
  } else {
    row.variantId = ''
    row.variantName = ''
  }
  refreshRowStock(row)
  if (index === 0) rawProductQuery.value = row.productQuery
  activePicker.value = ''
}

const selectRawVariant = row => {
  const variant = rawVariantsFor(row.productId, row.variantId)
    .find(item => String(item.id) === String(row.variantId))
  row.variantName = variant?.name || ''
  refreshRowStock(row)
  const index = rows.value.indexOf(row)
  if (rowErrors.value[index]) rowErrors.value[index].variantId = ''
}

const syncStore = () => {
  const warehouseValid = availableWarehouses.value.some(
    item => String(item.id) === String(form.warehouseId)
  )
  if (!warehouseValid) {
    form.warehouseId = ''
    form.warehouseName = ''
  }
  refreshAllStock()
}

const syncWarehouse = () => {
  const warehouse = availableWarehouses.value.find(
    item => String(item.id) === String(form.warehouseId)
  )
  form.warehouseName = warehouse?.name || ''
  refreshAllStock()
}

const addRow = () => {
  rows.value.push(makeRow())
}

const removeRow = index => {
  if (rows.value.length <= 1) return
  rows.value.splice(index, 1)
  ensureMinimumRows()
  if (index === 0) {
    rawProductQuery.value = rows.value[0]?.productQuery || ''
  }
  refreshAllStock()
}

const cancelEditing = () => {
  if (saving.value) return
  if (isCreateMode.value) {
    emit('close')
    return
  }
  resetForm()
}

const startEditing = () => {
  if (!canSave.value) return
  clearErrors()
  editing.value = true
}

const validate = () => {
  clearErrors()
  let valid = true
  const activeRows = filledRows.value
  if (!form.storeId) {
    formError.value = '请选择门店。'
    valid = false
  }
  if (!form.documentDate || !/^\d{4}-\d{2}-\d{2}$/.test(form.documentDate)) {
    errors.documentDate = '请选择有效的单据日期。'
    valid = false
  }
  if (!form.warehouseId) {
    formError.value = formError.value || '请选择出库仓库。'
    valid = false
  }
  if (isTouchDraft.value) {
    const quantity = Number(form.producedQuantity)
    if (!Number.isFinite(quantity) || quantity <= 0) {
      errors.producedQuantity = '请填写大于 0 的成品数量（kg）。'
      formError.value = formError.value || errors.producedQuantity
      valid = false
    }
  }
  if (!activeRows.length) {
    formError.value = formError.value || '至少保留一条原材料明细。'
    valid = false
  }
  rowErrors.value = rows.value.map(() => ({}))
  activeRows.forEach(row => {
    const index = rows.value.indexOf(row)
    const rowError = {}
    if (!row.productId) {
      rowError.productId = '请选择原材料'
      valid = false
    }
    if (!form.warehouseId) {
      rowError.warehouseId = '请选择仓库'
      valid = false
    }
    if (rawVariantRequired(row) && !row.variantId) {
      rowError.variantId = '请选择原材料属性'
      valid = false
    }
    const quantity = Number(row.quantity)
    if (!Number.isFinite(quantity) || quantity <= 0) {
      rowError.quantity = '数量必须大于 0'
      valid = false
    }
    rowErrors.value[index] = rowError
  })
  return valid
}

const requestClose = () => {
  if (!saving.value) emit('close')
}

const submitChanges = async () => {
  if (!canSave.value) return
  if (saving.value || (!props.record && !isCreateMode.value)) return
  if (!editing.value) {
    startEditing()
    return
  }
  if (!validate()) return
  saving.value = true
  try {
    const activeRows = filledRows.value
    const firstRow = activeRows[0]
    const payload = {
      documentDate: form.documentDate,
      storeId: Number(form.storeId),
      warehouseId: Number(form.warehouseId),
      quantity: Number(firstRow?.quantity || 0),
      productId: Number(firstRow?.productId || 0),
      remark: form.remark,
      ...(isTouchDraft.value ? { producedQuantity: Number(form.producedQuantity) } : {}),
      items: activeRows.map(row => ({
        ...(row.existingItemId != null ? { id: row.existingItemId } : {}),
        productId: Number(row.productId),
        variantId: Number(row.variantId || 0),
        variantName: row.variantName || '',
        quantity: Number(row.quantity),
        remark: row.remark
      }))
    }
    const response = await request({
      url: isCreateMode.value
        ? '/material-outbounds/admin'
        : `/material-outbounds/${props.record.id}`,
      method: isCreateMode.value ? 'POST' : 'PUT',
      data: isCreateMode.value ? { ...payload, source: 'admin' } : payload
    })
    emit('updated', response)
  } catch (error) {
    formError.value = error?.response?.data?.message || (
      isCreateMode.value
        ? '保存出库草稿失败，请检查表单后重试。'
        : '保存修改失败，请检查表单后重试。'
    )
  } finally {
    saving.value = false
  }
}

watch(
  () => props.visible,
  visible => {
    if (visible) initialize()
    else {
      initializedRecordId.value = null
      editing.value = false
      activePicker.value = ''
    }
  }
)

watch(
  () => props.record?.id,
  () => {
    if (props.visible) initialize()
  }
)

watch(
  () => props.mode,
  () => {
    if (props.visible) initialize()
  }
)
</script>

<style scoped>
.material-edit-overlay {
  --accent: #159a7c;
  --accent-dark: #08755e;
  --border: #e3e8ec;
  --border-strong: #d4dde3;
  --muted: #6c7a85;
  --text: #17212b;
  position: fixed;
  inset: 0;
  z-index: 2147483100;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 12px;
  color: var(--text);
  background: rgba(15, 23, 42, .52);
  font-size: 13px;
}

.material-edit-modal,
.material-edit-modal * {
  box-sizing: border-box;
  letter-spacing: 0;
}

.material-edit-modal {
  display: flex;
  width: min(1780px, calc(100vw - 24px));
  max-height: calc(100vh - 24px);
  flex-direction: column;
  overflow: hidden;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 5px;
  box-shadow: 0 18px 54px rgba(23, 33, 43, .24);
}

.material-edit-form {
  display: flex;
  min-height: 0;
  flex-direction: column;
  overflow: auto;
  background: #fff;
}

.top-info-bar,
.finance-row-full,
.finance-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--border);
}

.top-info-bar {
  min-height: 62px;
}

.document-title {
  display: flex;
  flex: 0 0 auto;
  align-items: baseline;
  gap: 8px;
  min-width: 126px;
}

.document-eyebrow {
  color: var(--text);
  font-size: 16px;
  font-weight: 700;
  white-space: nowrap;
}

.document-title h2 {
  margin: 0;
  color: var(--accent-dark);
  font-size: 16px;
  font-weight: 600;
  white-space: nowrap;
}

.header-fields {
  display: flex;
  flex: 1 1 980px;
  flex-wrap: wrap;
  align-items: center;
  gap: 9px 12px;
  min-width: 0;
}

.info-group {
  position: relative;
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 7px;
}

.info-group > span {
  flex: none;
  color: #46535f;
  font-weight: 600;
  white-space: nowrap;
}

input,
select,
button {
  font: inherit;
}

.info-group input,
.info-group select {
  width: 148px;
  min-width: 0;
  height: 36px;
  padding: 0 9px;
  color: var(--text);
  background: #fff;
  border: 1px solid var(--border-strong);
  border-radius: 4px;
  outline: none;
}

.info-group input[readonly],
.info-group input:disabled {
  color: #64717c;
  background: #f8fafb;
}

.info-group input:focus,
.info-group select:focus,
.table-input:focus,
.product-picker input:focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px rgba(21, 154, 124, .12);
}

.info-group input.invalid,
.table-input.invalid {
  border-color: #d64550;
  background: #fff6f6;
}

.source-field input {
  width: 150px;
}

.material-source-field {
  flex: 1 1 230px;
}

.material-source-field .product-picker {
  width: 190px;
}

.date-field input {
  width: 132px;
}

.document-no-field input {
  width: 154px;
}

.top-error {
  position: absolute;
  top: calc(100% + 1px);
  left: 58px;
  color: #b5363e;
  font-size: 11px;
  white-space: nowrap;
}

.toolbar-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 9px;
  margin-left: auto;
}

.document-status {
  display: inline-flex;
  min-height: 30px;
  align-items: center;
  padding: 0 9px;
  color: #a15c00;
  background: #fff7e7;
  border: 1px solid #f1d9a7;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
}

.close-button {
  width: 38px;
  height: 38px;
  padding: 0;
  color: #687580;
  background: #fff;
  border: 1px solid var(--border-strong);
  border-radius: 4px;
  cursor: pointer;
  font-size: 20px;
  line-height: 1;
}

.close-button:disabled,
.edit-button:disabled,
.row-action:disabled,
button:disabled {
  cursor: default;
  opacity: .55;
}

.table-state {
  display: flex;
  min-height: 44px;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: var(--muted);
  border-bottom: 1px solid var(--border);
}

.table-state:empty {
  display: none;
}

.table-state.error,
.form-error {
  color: #b5363e;
  background: #fff6f6;
}

.table-state.error {
  justify-content: flex-start;
  padding: 8px 14px;
}

.inline-button {
  min-height: 28px;
  padding: 0 9px;
  color: var(--accent-dark);
  background: #fff;
  border: 1px solid #b5e5d8;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
}

.products-table-wrapper {
  overflow: visible;
}

.products-table {
  width: 100%;
  min-width: 780px;
  table-layout: fixed;
  border-collapse: collapse;
}

.products-table th,
.products-table td {
  height: 40px;
  padding: 3px 4px;
  overflow: visible;
  border-right: 1px solid #eef1f3;
  border-bottom: 1px solid #e9eef1;
}

.products-table th {
  height: 42px;
  padding: 5px 4px;
  line-height: 1.2;
}

.products-table tbody tr.data-row td {
  height: 56px;
  padding: 6px 4px;
  vertical-align: middle;
}

.products-table tbody tr.data-row td input,
.products-table tbody tr.data-row td select {
  height: 34px;
}

.products-table tbody tr.data-row .row-action {
  width: 26px;
  height: 26px;
}

.products-table th {
  color: var(--muted);
  background: #f8fafb;
  font-size: 11px;
  font-weight: 600;
  text-align: left;
  white-space: normal;
}

.products-table td {
  color: var(--text);
  background: #fff;
}

.products-table td:last-child,
.products-table th:last-child {
  border-right: 0;
}

.products-table td input,
.products-table td select {
  width: 100%;
  height: 30px;
  min-width: 0;
  padding: 0 4px;
  color: inherit;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 3px;
  outline: none;
}

.products-table td input[readonly],
.products-table td input:disabled {
  color: #46535f;
  background: #f8fafb;
}

.table-cell-value {
  display: block;
  min-height: 30px;
  padding: 7px 4px;
  color: #46535f;
  background: #f8fafb;
  border-radius: 3px;
  font-variant-numeric: tabular-nums;
}

.table-input {
  background: #fff !important;
  border-color: var(--border-strong) !important;
}

.table-input:disabled {
  color: #87939b;
  background: #f8fafb !important;
}

.product-picker {
  position: relative;
  min-width: 0;
}

.product-picker > input {
  width: 100%;
}

.picker-options {
  position: absolute;
  top: calc(100% + 3px);
  left: 0;
  z-index: 20;
  width: min(290px, 32vw);
  max-height: 230px;
  overflow-y: auto;
  padding: 4px;
  background: #fff;
  border: 1px solid #cbd8d5;
  border-radius: 4px;
  box-shadow: 0 12px 26px rgba(23, 33, 43, .17);
}

.picker-options button {
  display: flex;
  width: 100%;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  padding: 8px;
  color: var(--text);
  background: #fff;
  border: 0;
  border-radius: 3px;
  cursor: pointer;
  text-align: left;
}

.picker-options button:hover {
  background: #eef8f5;
}

.picker-options button small,
.picker-empty {
  color: #7b8892;
  font-size: 11px;
}

.picker-empty {
  display: block;
  padding: 10px 8px;
}

.row-actions-cell {
  text-align: center;
  white-space: nowrap;
}

.row-action {
  display: inline-flex;
  width: 24px;
  height: 24px;
  align-items: center;
  justify-content: center;
  padding: 0;
  background: transparent;
  border: 0;
  cursor: pointer;
  font-size: 18px;
  line-height: 1;
}

.row-action.add {
  color: #08755e;
}

.row-action.delete {
  color: #d64550;
}

.combined-spec {
  display: inline-block;
  max-width: 58%;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: middle;
  white-space: nowrap;
}

.cell-subtext,
.cell-error {
  display: block;
  overflow: hidden;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cell-subtext {
  display: inline-block;
  max-width: 42%;
  padding: 0;
  margin-left: 3px;
  color: #7b8892;
  font-size: 11px;
  vertical-align: middle;
}

.cell-subtext::before {
  content: '/ ';
}

.cell-error {
  padding: 0 5px;
  color: #b5363e;
  font-size: 11px;
  white-space: normal;
}

.right {
  text-align: right !important;
  font-variant-numeric: tabular-nums;
}

.center {
  text-align: center !important;
}

.total-row td {
  height: 43px;
  color: #17212b;
  background: #f8fafb;
  font-weight: 600;
}

.total-row td.right {
  color: var(--accent-dark);
}

.form-error {
  margin: 0;
  padding: 9px 14px;
  border-bottom: 1px solid #f1cbd0;
  font-size: 12px;
}

.bottom-info-bar {
  background: #fff;
}

.finance-row-full {
  border-bottom: 0;
}

.finance-row-full .info-group input {
  width: 142px;
}

.finance-row-full .info-group.wide {
  flex: 1 1 260px;
}

.finance-row-full .info-group.wide input {
  width: 100%;
}

.finance-row {
  justify-content: flex-end;
  gap: 9px;
  background: #fbfcfc;
}

.edit-button {
  min-height: 38px;
  padding: 0 15px;
  border: 1px solid transparent;
  border-radius: 4px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 600;
}

.edit-button.primary {
  color: #fff;
  background: var(--accent);
  border-color: var(--accent);
}

.edit-button.primary:hover:not(:disabled) {
  background: var(--accent-dark);
  border-color: var(--accent-dark);
}

.edit-button.secondary {
  color: #52616c;
  background: #fff;
  border-color: var(--border-strong);
}

@media (max-width: 1180px) {
  .top-info-bar {
    align-items: flex-start;
  }

  .toolbar-actions {
    margin-left: 0;
  }

  .header-fields {
    flex-basis: 100%;
    order: 3;
  }
}

@media (max-width: 720px) {
  .material-edit-overlay {
    padding: 5px;
  }

  .material-edit-modal {
    width: calc(100vw - 10px);
    max-height: calc(100vh - 10px);
  }

  .top-info-bar,
  .finance-row-full,
  .finance-row {
    gap: 9px;
    padding: 9px;
  }

  .document-title {
    width: 100%;
  }

  .header-fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .header-fields .info-group,
  .finance-row-full .info-group {
    width: 100%;
  }

  .info-group input,
  .info-group select,
  .material-source-field .product-picker,
  .date-field input,
  .document-no-field input,
  .finance-row-full .info-group input {
    flex: 1;
    width: 0;
  }

  .toolbar-actions {
    width: 100%;
    margin-left: 0;
  }

  .finance-row {
    align-items: stretch;
    flex-direction: column;
  }

  .finance-row .edit-button {
    width: 100%;
  }
}
</style>
