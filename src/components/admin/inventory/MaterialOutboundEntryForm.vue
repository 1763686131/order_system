<template>
  <form ref="editor" class="inventory-document-editor material-outbound-editor" aria-label="原材料出库单"
    :aria-busy="saving || optionsLoading" @submit.prevent="submitChanges">
    <div v-if="optionsLoading || optionsError || !canSave || validationErrors.length || formError" class="outbound-feedback">
      <div v-if="optionsLoading" class="outbound-state-banner is-loading" role="status">
        <LoaderCircle :size="17" class="button-spinner" aria-hidden="true" />
        <div><strong>正在准备出库单</strong><p>正在加载门店、仓库、原材料和库存…</p></div>
      </div>
      <div v-else-if="optionsError" class="outbound-state-banner is-error" role="alert">
        <AlertTriangle :size="17" aria-hidden="true" />
        <div><strong>基础资料加载失败</strong><p>{{ optionsError }}</p></div>
        <button type="button" class="outbound-button" @click="loadOptions">重新加载</button>
      </div>
      <div v-if="!canSave" class="outbound-state-banner is-warning" role="status">
        <LockKeyhole :size="17" aria-hidden="true" />
        <div><strong>当前账号没有编辑权限</strong><p>可以查看已加载的内容。需要录入或修改时，请联系管理员。</p></div>
      </div>
      <div v-if="validationErrors.length" ref="validationSummaryRef" class="outbound-state-banner outbound-validation is-error"
        role="alert" tabindex="-1" aria-labelledby="outbound-validation-title">
        <AlertTriangle :size="17" aria-hidden="true" />
        <div>
          <strong id="outbound-validation-title">请检查以下 {{ validationErrors.length }} 项</strong>
          <ul>
            <li v-for="item in validationErrors" :key="item.id">
              <a :href="'#' + item.target" @click.prevent="focusValidationTarget(item.target)">{{ item.label }}：{{ item.message }}</a>
            </li>
          </ul>
        </div>
      </div>
      <div v-if="formError" ref="saveErrorBanner" class="outbound-state-banner is-error is-submit-error" role="alert" tabindex="-1">
        <AlertTriangle :size="17" aria-hidden="true" />
        <div><strong>未能保存草稿，已填写的内容仍在</strong><p>{{ formError }}</p></div>
      </div>
    </div>

    <section class="outbound-panel outbound-location" aria-labelledby="outbound-location-heading">
      <header class="outbound-section-heading">
        <span class="section-index" aria-hidden="true">01</span>
        <div><h2 id="outbound-location-heading">出库信息</h2><p>门店和仓库决定本单可查看的库存。</p></div>
        <span v-if="record?.documentNo" class="outbound-file-number"><span>单号</span> {{ record.documentNo }}</span>
      </header>
      <div class="outbound-fields">
        <div class="outbound-field">
          <label for="outbound-store-input">门店 <span aria-hidden="true">*</span></label>
          <div class="outbound-control">
            <Store :size="17" aria-hidden="true" />
            <select id="outbound-store-input" v-model="form.storeId" aria-label="门店" aria-required="true" :aria-invalid="Boolean(errors.storeId)"
              :aria-describedby="errors.storeId ? 'outbound-store-error' : storeLocked || selectedStoreUnavailable ? 'outbound-store-note' : undefined"
              :disabled="optionsDisabled || storeLocked || selectedStoreUnavailable" @change="syncStore">
              <option value="">请选择门店</option>
              <option v-if="selectedStoreUnavailable" :value="form.storeId" disabled>{{ storeName }}（当前单据门店）</option>
              <option v-for="store in availableStores" :key="store.id" :value="String(store.id)">{{ store.name }}</option>
            </select>
            <ChevronDown :size="15" class="select-indicator" aria-hidden="true" />
          </div>
          <small v-if="errors.storeId" id="outbound-store-error" class="field-error">{{ errors.storeId }}</small>
          <small v-else-if="storeLocked || selectedStoreUnavailable" id="outbound-store-note">
            {{ storeLocked ? '已有成品关联单，来源门店不可修改。' : '当前单据门店不可选。' }}
          </small>
        </div>
        <div class="outbound-field">
          <label for="outbound-warehouse-input">出库仓库 <span aria-hidden="true">*</span></label>
          <div class="outbound-control">
            <Warehouse :size="17" aria-hidden="true" />
            <select id="outbound-warehouse-input" v-model="form.warehouseId" aria-label="出库仓库" aria-required="true" :aria-invalid="Boolean(errors.warehouseId)"
              :aria-describedby="errors.warehouseId ? 'outbound-warehouse-error' : undefined"
              :disabled="optionsDisabled" @change="errors.warehouseId = ''">
              <option value="">请选择仓库</option>
              <option v-if="selectedWarehouseUnavailable" :value="form.warehouseId" disabled>{{ warehouseName }}（当前单据仓库）</option>
              <option v-for="warehouse in availableWarehouses" :key="warehouse.id" :value="String(warehouse.id)">{{ warehouse.name }}</option>
            </select>
            <ChevronDown :size="15" class="select-indicator" aria-hidden="true" />
          </div>
          <small v-if="errors.warehouseId" id="outbound-warehouse-error" class="field-error">{{ errors.warehouseId }}</small>
        </div>
        <div class="outbound-field">
          <label for="outbound-date-input">单据日期 <span aria-hidden="true">*</span></label>
          <div class="outbound-control">
            <input id="outbound-date-input" v-model="form.documentDate" type="date" aria-label="单据日期" aria-required="true"
              :aria-invalid="Boolean(errors.documentDate)" :aria-describedby="errors.documentDate ? 'outbound-date-error' : undefined"
              :disabled="fieldsDisabled" @input="errors.documentDate = ''" />
          </div>
          <small v-if="errors.documentDate" id="outbound-date-error" class="field-error">{{ errors.documentDate }}</small>
        </div>
      </div>
      <dl class="outbound-meta">
        <div v-if="!record?.documentNo"><dt>出库单号</dt><dd>保存后自动生成</dd></div>
        <div><dt>单据来源</dt><dd>{{ sourceLabel }}</dd></div>
        <div><dt>制单人</dt><dd>{{ createdBy }}</dd></div>
        <div v-if="!isCreate"><dt>制单时间</dt><dd>{{ record?.createdAt || '—' }}</dd></div>
        <div v-if="!isCreate"><dt>修改人</dt><dd>{{ operatorName }}</dd></div>
      </dl>
      <div v-if="isTouchDraft" class="outbound-fields outbound-touch-fields">
        <div class="outbound-field">
          <span class="outbound-label">触屏原材料</span>
          <button type="button" class="outbound-product-trigger"
            :aria-label="rows[0]?.productName ? '触屏原材料：' + rows[0].productName : '触屏原材料'"
            :aria-expanded="activePickerKey === sourcePickerKey" aria-haspopup="dialog"
            :aria-controls="activePickerKey === sourcePickerKey ? pickerId : undefined" :disabled="optionsDisabled"
            @click="openTouchPicker($event)" @keydown.down.prevent="openTouchPicker($event)">
            <span>{{ rows[0]?.productName || '选择原材料' }}</span><Search :size="16" aria-hidden="true" />
          </button>
        </div>
        <div class="outbound-field">
          <label for="outbound-produced-input">触屏成品数量（kg） <span aria-hidden="true">*</span></label>
          <div class="outbound-control">
            <input id="outbound-produced-input" v-model="form.producedQuantity" type="number" step="any" inputmode="decimal" placeholder="必填"
              aria-label="成品数量（kg）" aria-required="true" :aria-invalid="Boolean(errors.producedQuantity)"
              :aria-describedby="errors.producedQuantity ? 'outbound-produced-error' : undefined" :disabled="fieldsDisabled"
              @input="errors.producedQuantity = ''" />
          </div>
          <small v-if="errors.producedQuantity" id="outbound-produced-error" class="field-error">{{ errors.producedQuantity }}</small>
        </div>
      </div>
    </section>

    <section class="outbound-panel outbound-detail" aria-labelledby="outbound-detail-heading">
      <header class="outbound-section-heading">
        <span class="section-index" aria-hidden="true">02</span>
        <div>
          <h2 id="outbound-detail-heading">原材料明细</h2>
          <p>{{ rows.length ? '可用库存按所选门店和仓库显示。' : '添加本单要出库的材料和数量。' }}</p>
        </div>
        <button v-if="rows.length" type="button" class="outbound-button is-add add-material-button"
          :disabled="!canAddRow" :title="addRowHint" @click="addMaterial">
          <Plus :size="18" aria-hidden="true" /> 添加原材料
        </button>
      </header>
      <div v-if="!rows.length" id="outbound-detail-empty" class="outbound-detail-empty" tabindex="-1">
        <div class="empty-blueprint" aria-hidden="true">
          <svg viewBox="0 0 184 120" fill="none">
            <path class="blueprint-guide" d="M20 26h140M20 96h140M46 12v96M130 12v96M30 34v54m-6-50 6-6 6 6m-12 46 6 6 6-6M142 61h22m-7-7 7 7-7 7" />
            <path class="blueprint-box" d="m50 42 38-19 38 19-38 19-38-19Zm0 0v40l38 19 38-19V42M88 61v40m19-48v14l-12 6" />
            <path class="blueprint-tape" d="m69 33 10-5 38 19-10 5-38-19Z" />
          </svg>
        </div>
        <div class="empty-copy">
          <h3>{{ detailEmptyTitle }}</h3>
          <p>{{ detailEmptyDescription }}</p>
          <button v-if="canAddRow" type="button" class="outbound-button is-add add-material-button" @click="addMaterial">
            <Plus :size="18" aria-hidden="true" /> 添加原材料
          </button>
          <button v-else-if="!optionsDisabled && pendingLocation" type="button" class="outbound-jump"
            @click="focusValidationTarget(pendingLocation.id)">
            {{ pendingLocation.action }} <ArrowUpRight :size="16" aria-hidden="true" />
          </button>
        </div>
      </div>
      <div v-else class="detail-table-wrap outbound-table-scroll" role="region" aria-label="原材料明细" tabindex="0">
        <table class="outbound-table" role="table" aria-label="原材料出库明细">
          <thead role="rowgroup">
            <tr role="row">
              <th scope="col" role="columnheader" class="line-number">行</th>
              <th scope="col" role="columnheader">原材料 / 型号</th>
              <th v-if="showAttributeColumn" scope="col" role="columnheader" class="line-variant">属性规格</th>
              <th scope="col" role="columnheader" class="line-stock">可用库存</th>
              <th scope="col" role="columnheader" class="line-quantity">出库数量</th>
              <th scope="col" role="columnheader" class="line-remark">行备注</th>
              <th scope="col" role="columnheader" class="line-actions">操作</th>
            </tr>
          </thead>
          <tbody role="rowgroup">
            <tr v-for="(row, index) in rows" :key="row.key" role="row" :class="{ 'row-invalid': rowErrors[row.key] }">
              <td role="cell" class="line-number"><span aria-hidden="true" class="narrow-label">明细</span>{{ String(index + 1).padStart(2, '0') }}</td>
              <td role="cell" class="line-product">
                <button :id="row.key + '-product-input'" type="button" class="outbound-product-trigger" :class="{ 'has-product': row.productId }"
                  :data-outbound-product-key="row.key" :aria-label="'第 ' + (index + 1) + ' 行选择原材料' + (row.productName ? '（' + row.productName + '）' : '')"
                  :aria-expanded="activePickerKey === row.key" aria-haspopup="dialog" :aria-invalid="Boolean(rowErrors[row.key]?.productId)"
                  :aria-controls="activePickerKey === row.key ? pickerId : undefined"
                  :aria-describedby="rowErrors[row.key]?.productId ? row.key + '-product-error' : undefined"
                  :disabled="optionsDisabled" @click="openPicker(row, $event)" @keydown.down.prevent="openPicker(row, $event)">
                  <span>{{ row.productName || '选择原材料' }}</span><Search :size="15" aria-hidden="true" />
                </button>
                <div v-if="row.productCode || row.specification" class="material-codes">
                  <span v-if="row.productCode">编码 {{ row.productCode }}</span><span v-if="row.specification">型号 {{ row.specification }}</span>
                </div>
                <small v-if="rowErrors[row.key]?.productId" :id="row.key + '-product-error'" class="row-error">{{ rowErrors[row.key].productId }}</small>
              </td>
              <td v-if="showAttributeColumn" role="cell" class="line-variant">
                <span class="narrow-label" aria-hidden="true">属性规格</span>
                <select v-if="variantsForRow(row).length" :id="row.key + '-variant-input'" v-model="row.variantId" :disabled="optionsDisabled"
                  :aria-label="'第 ' + (index + 1) + ' 行原材料属性'" :aria-required="variantRequired(row)"
                  :aria-invalid="Boolean(rowErrors[row.key]?.variantId)"
                  :aria-describedby="rowErrors[row.key]?.variantId ? row.key + '-variant-error' : undefined" @change="selectVariant(row)">
                  <option value="">{{ variantRequired(row) ? '请选择属性' : '无' }}</option>
                  <option v-for="variant in variantsForRow(row)" :key="variant.id" :value="String(variant.id)">
                    {{ variant.name }}{{ variant.enabled === false ? '（已停用）' : '' }}
                  </option>
                </select>
                <span v-else>{{ row.variantName || '—' }}</span>
                <small v-if="rowErrors[row.key]?.variantId" :id="row.key + '-variant-error'" class="row-error">{{ rowErrors[row.key].variantId }}</small>
              </td>
              <td role="cell" class="numeric line-stock">
                <span class="narrow-label" aria-hidden="true">可用库存</span>
                <strong class="stock-value">{{ stockShown(row) ? formatQuantity(stockFor(row)) : '—' }}</strong>
                <small v-if="row.productId && form.warehouseId">{{ warehouseName }}</small>
                <span v-if="stockWarning(row)" :id="row.key + '-stock-warning'" class="stock-warning">库存不足</span>
              </td>
              <td role="cell" class="numeric line-quantity">
                <span class="narrow-label" aria-hidden="true">出库数量</span>
                <div class="outbound-control quantity-control">
                  <input :id="row.key + '-quantity-input'" v-model="row.quantity" type="number" min="0" step="0.0001" inputmode="decimal"
                    placeholder="0" :data-outbound-quantity-key="row.key"
                    :aria-label="'第 ' + (index + 1) + ' 行出库数量'" :aria-required="Boolean(row.productId)" :aria-invalid="Boolean(rowErrors[row.key]?.quantity)"
                    :aria-describedby="rowErrors[row.key]?.quantity ? row.key + '-quantity-error' : stockWarning(row) ? row.key + '-stock-warning' : undefined"
                    :disabled="optionsDisabled" @input="clearRowError(row, 'quantity')" />
                  <span v-if="row.unit" class="quantity-unit">{{ row.unit }}</span>
                </div>
                <small v-if="rowErrors[row.key]?.quantity" :id="row.key + '-quantity-error'" class="row-error">{{ rowErrors[row.key].quantity }}</small>
              </td>
              <td role="cell" class="line-remark">
                <span class="narrow-label" aria-hidden="true">行备注</span>
                <input v-model.trim="row.remark" type="text" maxlength="200" :aria-label="'第 ' + (index + 1) + ' 行原材料行备注'"
                  :title="row.remark" placeholder="选填" :disabled="optionsDisabled" />
              </td>
              <td role="cell" class="line-actions">
                <InventoryDocumentRowActions :index="index" :disabled="!canEditRows" @insert="addRow(index)" @remove="removeRow(index)" />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="rows.length" class="outbound-totals">
        <span>已选 <strong>{{ enteredRowCount }}</strong> 行原材料</span>
        <div v-if="quantityByUnit.length" aria-label="按单位汇总">
          <span>合计</span>
          <strong v-for="[unit, quantity] in quantityByUnit" :key="unit">{{ formatQuantity(quantity) }} {{ unit }}</strong>
        </div>
      </div>
    </section>

    <section class="outbound-panel outbound-footer" aria-labelledby="outbound-footer-heading">
      <header class="outbound-section-heading">
        <span class="section-index" aria-hidden="true">03</span>
        <div><h2 id="outbound-footer-heading">保存草稿</h2><p>保存草稿不扣减库存。</p></div>
      </header>
      <div class="outbound-field outbound-remark">
        <label for="outbound-remark-input">单据备注 <small>选填</small></label>
        <div class="outbound-control">
          <input id="outbound-remark-input" v-model.trim="form.remark" type="text" maxlength="200" placeholder="可选填" :disabled="fieldsDisabled" />
        </div>
      </div>
      <div class="outbound-actions">
        <button type="button" class="outbound-button" :disabled="saving" @click="requestClose">{{ isCreate ? '取消录入' : '取消修改' }}</button>
        <button v-if="canSave" type="submit" class="outbound-button is-save" :disabled="optionsDisabled">
          <LoaderCircle v-if="saving" :size="17" class="button-spinner" aria-hidden="true" />
          <Save v-else :size="17" aria-hidden="true" />
          {{ saving ? '正在保存…' : (isCreate ? '保存出库草稿' : '保存修改') }}
        </button>
      </div>
    </section>

    <InventoryDocumentProductPicker ref="picker" v-model:active-key="activePickerKey" :id="pickerId"
      :products="eligibleProducts" :busy="optionsLoading" material :can-clear="Boolean(activeRow?.productId)"
      panel-class="material-outbound-picker" :selected-id="activeRow?.productId || ''"
      @select="selectProduct" @clear="clearProduct" />

    <dialog ref="discardDialog" class="outbound-discard" role="alertdialog" aria-labelledby="outbound-discard-title"
      aria-describedby="outbound-discard-message" @cancel.prevent="settleDiscard(false)">
      <h3 id="outbound-discard-title">放弃未保存的修改？</h3>
      <p id="outbound-discard-message">离开后，本次录入的内容将丢失。</p>
      <div class="discard-actions">
        <button type="button" class="outbound-button" autofocus @click="settleDiscard(false)">继续编辑</button>
        <button type="button" class="outbound-button is-danger" @click="settleDiscard(true)">放弃修改</button>
      </div>
    </dialog>
  </form>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { AlertTriangle, ArrowUpRight, ChevronDown, LoaderCircle, LockKeyhole, Plus, Save, Search, Store, Warehouse } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { filterActiveStores } from '@/utils/storeHelper'
import InventoryDocumentProductPicker from './InventoryDocumentProductPicker.vue'
import InventoryDocumentRowActions from './InventoryDocumentRowActions.vue'

const props = defineProps({
  mode: { type: String, required: true, validator: value => ['create', 'edit'].includes(value) },
  record: { type: Object, default: null }
})
const emit = defineEmits(['close', 'updated', 'workflow-change'])
const userStore = useUserStore()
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
const editor = ref(null)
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
  if (!form.storeId) return { id: 'outbound-store-input', action: '去选择门店', title: '先选择门店' }
  if (!form.warehouseId) return { id: 'outbound-warehouse-input', action: '去选择仓库', title: '再选择出库仓库' }
  return null
})
const canEditRows = computed(() => !optionsDisabled.value)
const canAddRow = computed(() => canEditRows.value && !pendingLocation.value && eligibleProducts.value.length > 0)
const addRowHint = computed(() => {
  if (!canSave.value) return '当前账号没有录入权限。'
  if (optionsLoading.value) return '基础资料加载完成后才能添加原材料。'
  if (optionsError.value) return '请先重新加载基础资料。'
  if (pendingLocation.value) return '选定门店与仓库后，就可以添加原材料并查看库存。'
  if (!eligibleProducts.value.length) return '请检查原材料目录，确认材料已启用并关联当前门店。'
  return '添加一行原材料明细。'
})
const detailEmptyTitle = computed(() => {
  if (optionsLoading.value) return '正在准备原材料目录'
  if (optionsError.value) return '暂时无法添加明细'
  if (!canSave.value) return '暂无原材料明细'
  if (pendingLocation.value) return pendingLocation.value.title
  return eligibleProducts.value.length ? '还没有添加原材料' : '当前门店没有可选原材料'
})
const detailEmptyDescription = computed(() => canAddRow.value
  ? '从原材料目录选料后，填写出库数量。' : addRowHint.value)
const validationErrors = computed(() => {
  const items = []
  if (errors.storeId) items.push({ id: 'store', target: 'outbound-store-input', label: '门店', message: errors.storeId })
  if (errors.warehouseId) items.push({ id: 'warehouse', target: 'outbound-warehouse-input', label: '出库仓库', message: errors.warehouseId })
  if (errors.documentDate) items.push({ id: 'date', target: 'outbound-date-input', label: '单据日期', message: errors.documentDate })
  if (errors.producedQuantity) items.push({ id: 'produced', target: 'outbound-produced-input', label: '成品数量', message: errors.producedQuantity })
  if (detailRequired.value && !filledRows.value.length) {
    const key = rows.value[0]?.key
    items.push({ id: 'detail-empty', target: key ? key + '-product-input' : 'outbound-detail-empty', label: '原材料明细', message: '请添加至少一条原材料。' })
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
const workflow = computed(() => {
  const inactive = !canSave.value || optionsLoading.value || Boolean(optionsError.value)
  const locationComplete = !pendingLocation.value && /^\d{4}-\d{2}-\d{2}$/.test(form.documentDate)
    && (!isTouchDraft.value || isPositive(form.producedQuantity))
  const linesComplete = filledRows.value.length > 0 && filledRows.value.every(row =>
    row.productId && (!variantRequired(row) || row.variantId) && isPositive(row.quantity))
  return {
    stage: inactive ? 0 : !locationComplete ? 1 : linesComplete ? 3 : 2,
    availability: optionsLoading.value ? 'loading' : optionsError.value ? 'error' : 'ready',
    saving: saving.value,
    saved: saved.value,
    readOnly: !canSave.value,
  }
})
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
  const element = document.getElementById(target)
  if (!element) return
  const control = target === 'outbound-detail-empty' ? element.querySelector('button') || element : element
  control.focus({ preventScroll: false })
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
  snapshot.value = formValues()
  void loadOptions()
}

const focusRow = (row, field = 'product') => {
  if (row) void nextTick(() => editor.value?.querySelector(`[data-outbound-${field}-key="${row.key}"]`)?.focus())
}
const openPicker = (row, event, key = row?.key) => {
  if (row && !optionsDisabled.value) picker.value?.open(event.currentTarget, key)
}
const openTouchPicker = event => {
  if (optionsDisabled.value) return
  if (!rows.value.length) rows.value.push(makeRow())
  openPicker(rows.value[0], event, sourcePickerKey)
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
  const nextRow = rows.value[Math.min(index, rows.value.length - 1)]
  if (nextRow) focusRow(nextRow)
  else void nextTick(() => {
    const button = editor.value?.querySelector('.add-material-button')
    if (button && !button.disabled) button.focus()
    else focusValidationTarget('outbound-detail-empty')
  })
}

const validate = () => {
  clearErrors()
  if (!form.storeId) errors.storeId = '请选择门店。'
  if (!form.warehouseId) errors.warehouseId = '请选择出库仓库。'
  if (!/^\d{4}-\d{2}-\d{2}$/.test(form.documentDate)) errors.documentDate = '请选择有效的单据日期。'
  if (isTouchDraft.value && !isPositive(form.producedQuantity)) {
    errors.producedQuantity = '请填写大于 0 的成品数量（kg）。'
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
watch(workflow, value => emit('workflow-change', value), { immediate: true })
onBeforeUnmount(() => {
  optionsController?.abort()
  settleDiscard(false)
})
defineExpose({ confirmLeave })
</script>

<style scoped>
.material-outbound-editor {
  --form-ink: #222421;
  --form-muted: #5d6059;
  --form-line: #dcd7cc;
  --form-control: #a8a297;
  --form-paper: #fffefa;
  --form-accent: #89410c;
  --form-accent-soft: #fff0d2;
  --form-danger: #9c2b26;
  --form-pad: clamp(16px, 1.6vw, 24px);
  container-type: inline-size;
  display: grid;
  min-width: 0;
  gap: 12px;
  border: 0;
  border-radius: 0;
  color: var(--form-ink);
  background: transparent;
  box-shadow: none;
  font-size: 14px;
  line-height: 1.5;
}

.outbound-panel {
  min-width: 0;
  padding: var(--form-pad);
  border: 1px solid var(--form-line);
  border-radius: 12px;
  background: var(--form-paper);
  box-shadow: 0 2px 3px #28221806;
}

.outbound-section-heading {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}

.outbound-section-heading > div { min-width: 0; }
.outbound-section-heading h2 { margin: 0; font-size: 19px; font-weight: 750; line-height: 1.25; }
.outbound-section-heading p { margin: 4px 0 0; color: var(--form-muted); font-size: 13px; }
.section-index {
  display: grid;
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  place-items: center;
  border: 1px solid #e3cfa8;
  border-radius: 6px;
  color: var(--form-accent);
  background: #fbf2df;
  font: 700 13px/1 ui-monospace, Consolas, monospace;
}

.outbound-file-number {
  min-width: 0;
  margin-inline-start: auto;
  padding: 4px 8px;
  border: 1px dashed var(--form-control);
  border-radius: 4px;
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.outbound-file-number span { color: var(--form-muted); }

.outbound-fields { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px 16px; }
.outbound-touch-fields { grid-template-columns: repeat(2, minmax(0, 1fr)); margin-block-start: 14px; }
.outbound-field { display: grid; align-content: start; gap: 5px; min-width: 0; }
.outbound-field :is(label, .outbound-label) { color: var(--form-ink); font-size: 13px; font-weight: 650; }
.outbound-field label span { color: var(--form-danger); }
.outbound-field small { color: var(--form-muted); font-size: 12px; }
.outbound-control { position: relative; display: flex; align-items: center; min-width: 0; }
.outbound-control > svg { position: absolute; left: 12px; color: var(--form-muted); pointer-events: none; }
.outbound-control > .select-indicator { right: 10px; left: auto; }

.material-outbound-editor :is(input, select, .outbound-product-trigger) {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  min-height: 42px;
  padding: 6px 10px;
  border: 1px solid var(--form-control);
  border-radius: 7px;
  color: var(--form-ink);
  background: #fff;
  font: inherit;
}
.outbound-control > select {
  padding-inline: 38px 32px;
  appearance: none;
  cursor: pointer;
}
.material-outbound-editor input::placeholder { color: var(--form-muted); }
.material-outbound-editor :is(input, select, .outbound-product-trigger):disabled { color: var(--form-muted); background: #f0eee8; cursor: not-allowed; }
.material-outbound-editor [aria-invalid="true"] { border-color: var(--form-danger); }
.material-outbound-editor :is(.field-error, .row-error) { display: block; color: var(--form-danger); font-size: 12px; overflow-wrap: anywhere; }

.outbound-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 20px;
  margin: 13px 0 0;
  padding-top: 11px;
  border-top: 1px solid #e8e4da;
  font-size: 12px;
}
.outbound-meta > div { display: flex; min-width: 0; gap: 6px; }
.outbound-meta dt { flex: 0 0 auto; color: var(--form-muted); }
.outbound-meta dd { min-width: 0; margin: 0; font-weight: 650; overflow-wrap: anywhere; }

.outbound-feedback { display: grid; min-width: 0; gap: 8px; }
.outbound-state-banner {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  flex-wrap: wrap;
  gap: 8px 12px;
  padding: 12px 14px;
  border: 1px solid #d6dee7;
  border-inline-start: 4px solid #52718c;
  border-radius: 8px;
  color: #314c62;
  background: #f2f6fa;
  font-size: 13px;
}
.outbound-state-banner > svg { flex-shrink: 0; margin-top: 2px; }
.outbound-state-banner > div { min-width: 0; flex: 1 1 180px; overflow-wrap: anywhere; }
.outbound-state-banner p { margin: 3px 0 0; }
.outbound-state-banner.is-error { border-color: #e7bfb8; border-inline-start-color: #ad352d; color: #852d27; background: #fff4f0; }
.outbound-state-banner.is-warning { border-color: #e7d4a6; border-inline-start-color: #a7630d; color: #714511; background: #fff7e7; }
.outbound-validation ul { margin: 4px 0 0; padding-inline-start: 18px; }
.outbound-validation a { color: inherit; text-decoration: underline; text-underline-offset: 3px; }

.outbound-detail .outbound-section-heading { flex-wrap: wrap; }
.outbound-detail .outbound-section-heading > div { flex: 1 1 190px; }
.outbound-detail .outbound-section-heading .is-add { margin-inline-start: auto; }

.outbound-detail-empty {
  display: flex;
  min-width: 0;
  min-height: 218px;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: clamp(16px, 3vw, 44px);
  padding: 20px clamp(12px, 2vw, 32px);
  border: 1px dashed #c3bbaa;
  border-radius: 9px;
  background: #f8f5ed;
}

.empty-blueprint {
  display: grid;
  width: clamp(136px, 20vw, 208px);
  min-width: 0;
  place-items: center;
  padding: 8px;
  color: var(--form-ink);
  background: radial-gradient(#d9cbb3 1px, transparent 1px) 2px 2px / 9px 9px;
}
.empty-blueprint svg { display: block; width: 100%; max-width: 184px; }
.blueprint-guide { stroke: #9b825c; stroke-width: 1; stroke-dasharray: 3 4; }
.blueprint-box { fill: #fff9e9; stroke: #40372a; stroke-width: 2; stroke-linejoin: round; }
.blueprint-tape { fill: #ffc86e; stroke: #805126; stroke-width: 1.2; stroke-linejoin: round; }
.empty-copy { min-width: 0; max-width: 360px; }
.empty-copy h3 { margin: 0; font-size: clamp(19px, 1.6vw, 25px); line-height: 1.25; }
.empty-copy p { margin: 6px 0 0; color: var(--form-muted); font-size: 14px; }
.empty-copy :is(.outbound-button, .outbound-jump) { margin-top: 12px; }

.outbound-button,
.outbound-jump {
  display: inline-flex;
  min-width: 0;
  min-height: 40px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 6px 12px;
  border: 1px solid var(--form-control);
  border-radius: 7px;
  color: var(--form-ink);
  background: var(--form-paper);
  cursor: pointer;
  font: inherit;
  font-size: 13px;
  font-weight: 700;
  line-height: 1.35;
  text-align: center;
  transition: background-color .15s, border-color .15s;
}
.outbound-button svg, .outbound-jump svg { flex-shrink: 0; }
.outbound-button:hover:not(:disabled) { background: #f0ede4; }
.outbound-button.is-add { border-color: #a66316; color: #291b0b; background: #ffcb76; }
.outbound-button.is-add:hover:not(:disabled) { background: #f8b956; }
.outbound-button.is-save { min-height: 42px; padding-inline: 16px; border-color: var(--form-ink); color: #fff; background: var(--form-ink); }
.outbound-button.is-save svg { color: #ffd189; }
.outbound-button.is-save:hover:not(:disabled) { background: #3d4037; }
.outbound-button.is-danger { border-color: var(--form-danger); color: #fff; background: var(--form-danger); }
.outbound-button.is-danger:hover:not(:disabled) { background: #7e201d; }
.outbound-button:disabled { opacity: .57; cursor: not-allowed; }
.outbound-jump { padding-inline: 0; border-color: transparent; color: var(--form-accent); background: transparent; }
.outbound-jump:hover { text-decoration: underline; text-underline-offset: 4px; }

.material-outbound-editor .outbound-table-scroll {
  position: relative;
  min-width: 0;
  max-block-size: clamp(200px, calc(100dvh - 476px), 460px);
  overflow: auto;
  scroll-padding-block-start: 47px;
  border: 1px solid var(--form-line);
  border-radius: 8px;
}
.outbound-table { width: 100%; table-layout: fixed; border-spacing: 0; font-size: 13px; }
.outbound-table :is(th, td) { min-width: 0; padding: 9px 10px; border-bottom: 1px solid #ebe7de; text-align: left; vertical-align: middle; overflow-wrap: anywhere; }
.outbound-table th { position: sticky; z-index: 1; top: 0; height: 40px; color: #454942; background: #f3efe6; font-weight: 700; }
.outbound-table tr:last-child td { border-bottom: 0; }
.outbound-table tbody tr:nth-child(even) { background: #fbfaf5; }
.outbound-table tbody tr:focus-within { background: #fff7e8; }
.outbound-table tbody tr.row-invalid { background: #fff3ee; }
.outbound-table .line-number { width: 44px; text-align: center; font-variant-numeric: tabular-nums; }
.outbound-table td.line-number { color: var(--form-muted); font-family: ui-monospace, Consolas, monospace; }
.outbound-table .line-variant, .outbound-table .line-stock { width: 13%; }
.outbound-table .line-quantity { width: 16%; }
.outbound-table .line-remark { width: 20%; }
.outbound-table .line-actions { width: 92px; text-align: right; }

.material-outbound-editor .outbound-product-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  color: var(--form-muted);
  text-align: left;
  cursor: pointer;
}
.material-outbound-editor .outbound-product-trigger.has-product { color: var(--form-ink); font-weight: 700; }
.outbound-product-trigger svg { flex-shrink: 0; }
.outbound-product-trigger:hover:not(:disabled) { border-color: var(--form-accent); background: #fffaf1; }
.material-codes { display: flex; flex-wrap: wrap; gap: 0 10px; margin-top: 3px; }
.material-codes, .line-stock small { color: var(--form-muted); font-size: 12px; }
.line-stock strong { font-size: 15px; font-variant-numeric: tabular-nums; }
.line-stock small { display: block; }
.stock-warning { display: inline-block; margin-top: 3px; padding: 1px 6px; border-radius: 4px; color: #7b350c; background: #fff0d5; font-size: 12px; font-weight: 650; }
.material-outbound-editor .quantity-control input { padding-inline-end: 8px; background: #fffaf1; font-weight: 700; font-variant-numeric: tabular-nums; }
.material-outbound-editor .quantity-control input:disabled { background: #f0eee8; }
.quantity-unit { margin-inline-start: 5px; color: var(--form-muted); font-size: 12px; white-space: nowrap; }
.outbound-table .row-error { margin-top: 3px; }

.material-outbound-editor :deep(.row-actions) { display: flex; justify-content: flex-end; gap: 4px; }
.material-outbound-editor :deep(.row-button) {
  display: inline-grid;
  width: 32px;
  height: 34px;
  flex: 0 0 auto;
  place-items: center;
  padding: 0;
  border: 1px solid var(--form-line);
  border-radius: 6px;
  color: var(--form-accent);
  background: #fff;
  cursor: pointer;
}
.material-outbound-editor :deep(.row-button:not(:disabled):hover) { border-color: var(--form-accent); background: var(--form-accent-soft); }
.material-outbound-editor :deep(.row-button.remove) { color: var(--form-danger); }
.material-outbound-editor :deep(.row-button.remove:not(:disabled):hover) { border-color: var(--form-danger); background: #fff2ee; }
.material-outbound-editor :deep(.row-button:disabled) { opacity: .5; cursor: not-allowed; }

.narrow-label { display: none; }
.outbound-totals, .outbound-totals > div { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; }
.outbound-totals { justify-content: space-between; padding-top: 12px; color: var(--form-muted); font-size: 13px; }
.outbound-totals strong { color: var(--form-ink); font-variant-numeric: tabular-nums; }
.outbound-totals > div strong { padding: 2px 7px; border-radius: 4px; background: #f3efe6; }

.outbound-footer { display: grid; grid-template-columns: auto minmax(120px, 1fr) auto; align-items: end; gap: 12px 20px; }
.outbound-footer .outbound-section-heading { align-self: center; margin-bottom: 0; }
.outbound-remark label small { margin-inline-start: 4px; font-weight: 400; }
.outbound-actions, .discard-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }

.material-outbound-editor :is(button, input, select, a, [tabindex]):focus-visible {
  outline: 2px solid var(--form-accent);
  outline-offset: 2px;
}
.material-outbound-editor :is(.outbound-table-scroll, .outbound-detail-empty):focus-visible { outline-offset: -3px; }
.material-outbound-editor :deep(.row-button:focus-visible) { outline: 2px solid var(--form-accent); outline-offset: 2px; }
.outbound-discard {
  box-sizing: border-box;
  width: min(420px, calc(100% - 24px));
  margin: auto;
  padding: 22px;
  border: 1px solid var(--form-line);
  border-radius: 12px;
  color: var(--form-ink);
  background: var(--form-paper);
  box-shadow: 0 18px 50px #1d1d1a3a;
}
.outbound-discard::backdrop { background: #16181380; }
.outbound-discard h3 { margin: 0; font-size: 18px; }
.outbound-discard p { margin: 8px 0 18px; color: var(--form-muted); }
.button-spinner { animation: outbound-spin .9s linear infinite; }
@keyframes outbound-spin { to { transform: rotate(360deg); } }

@container (max-width: 800px) {
  .material-outbound-editor .outbound-table-scroll { max-block-size: none; overflow: visible; border: 0; }
  .outbound-table, .outbound-table tbody { display: grid; gap: 10px; }
  .outbound-table thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .outbound-table tbody tr {
    display: grid;
    min-width: 0;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px 12px;
    padding: 12px;
    border: 1px solid var(--form-line);
    border-radius: 8px;
  }
  .outbound-table tbody :is(td, td.line-number, td.line-actions) { min-width: 0; width: auto; padding: 0; border-bottom: 0; text-align: left; }
  .outbound-table .line-number, .line-product, .line-variant { grid-column: 1 / -1; }
  .outbound-table td.line-number { display: flex; align-items: baseline; gap: 6px; font-weight: 700; }
  .outbound-table .line-actions { align-self: end; }
  .narrow-label { display: block; margin-bottom: 4px; color: var(--form-muted); font-size: 12px; font-weight: 650; }
  .line-number .narrow-label { margin: 0; font-family: system-ui, sans-serif; }
  .outbound-footer { grid-template-columns: auto minmax(0, 1fr); }
  .outbound-actions { grid-column: 1 / -1; }
}

@container (max-width: 540px) {
  .outbound-fields, .outbound-footer { grid-template-columns: minmax(0, 1fr); }
  .outbound-location .outbound-section-heading { flex-wrap: wrap; }
  .outbound-file-number { margin-inline-start: 0; }
  .outbound-detail-empty { min-height: 168px; justify-content: flex-start; gap: 8px 12px; padding-block: 16px; }
  .empty-blueprint { width: 84px; padding: 0; }
  .empty-copy { flex: 1 1 155px; }
  .outbound-detail .outbound-section-heading > div { flex-basis: 150px; }
  .outbound-detail .outbound-section-heading .is-add { margin-inline-start: 46px; }
  .outbound-actions .is-save { flex: 1 1 auto; }
  .material-outbound-editor :is(input, select) { font-size: 16px; }
}

@media (pointer: coarse) {
  .material-outbound-editor :is(input, select, .outbound-product-trigger, .outbound-button, .outbound-jump) { min-height: 44px; }
  .material-outbound-editor :deep(.row-button) { width: 44px; height: 44px; }
  .material-outbound-editor :deep(.row-actions) { gap: 8px; }
  .outbound-table .line-actions { width: 116px; }
}

@media (prefers-reduced-motion: reduce) {
  .button-spinner { animation: none; }
  .outbound-button, .outbound-jump { transition: none; }
}
</style>
