<template>
  <main class="transfer-page">
    <section v-if="!entryOnly" class="transfer-list" aria-labelledby="transfer-title">
      <header class="list-toolbar">
        <div class="list-title">
          <h1 id="transfer-title">仓库调拨</h1>
          <span>{{ visibleTransfers.length }} 张单据</span>
        </div>
        <div class="list-actions">
          <select v-model.number="storeFilter" aria-label="筛选门店">
            <option :value="null">全部门店</option>
            <option v-for="store in activeStores" :key="store.id" :value="store.id">{{ store.name }}</option>
          </select>
          <select v-model="statusFilter" aria-label="筛选调拨状态">
            <option value="">全部状态</option>
            <option value="draft">未审核</option>
            <option value="posted">已审核</option>
          </select>
          <label class="search-field">
            <Search :size="15" aria-hidden="true" />
            <input v-model.trim="query" type="search" aria-label="搜索调拨单" placeholder="搜索单号或仓库" />
          </label>
          <button class="sheet-button icon-button" type="button" title="刷新列表" aria-label="刷新列表" :disabled="loadingHistory || loadingReferences || changingRecords" @click="refreshList">
            <RefreshCw :size="16" aria-hidden="true" />
          </button>
          <button v-if="selectedTransfers.length" class="sheet-button delete-button" type="button"
            :disabled="loadingHistory || changingRecords" @click="deleteSelected">
            <Trash2 :size="15" aria-hidden="true" />删除（{{ selectedTransfers.length }}）
          </button>
          <button v-if="canCreate" class="sheet-button primary-button" type="button" @click="goCreate">
            <Plus :size="16" aria-hidden="true" />新建调拨
          </button>
        </div>
      </header>

      <p v-if="historyError" class="inline-message error" role="alert">{{ historyError }}</p>
      <p v-if="referenceError" class="inline-message error" role="alert">{{ referenceError }}</p>
      <p v-if="successMessage" class="inline-message success" role="status">{{ successMessage }}</p>

      <div class="list-table-wrap" :aria-busy="loadingHistory">
        <table v-table-layout="{ storageKey: 'inventory-warehouse-transfers-list', resizeMode: 'fit', minWidth: 52 }" class="list-table" aria-label="仓库调拨单据">
          <colgroup>
            <col data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" style="width: 46px" />
            <col data-column-key="document-no" style="width: 156px" />
            <col data-column-key="date" style="width: 112px" />
            <col data-column-key="store" style="width: 112px" />
            <col data-column-key="source-warehouse" style="width: 130px" />
            <col data-column-key="destination-warehouse" style="width: 130px" />
            <col data-column-key="creator" style="width: 105px" />
            <col data-column-key="reviewer" style="width: 105px" />
            <col data-column-key="item-count" style="width: 100px" />
            <col data-column-key="status" style="width: 94px" />
            <col data-column-key="actions" data-column-fixed="end" data-column-hideable="false" data-resizable="false" style="width: 166px" />
          </colgroup>
          <thead>
            <tr>
              <th data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" class="selection-cell" scope="col">
                <input type="checkbox" aria-label="选择全部可删除调拨单" :checked="allTransfersSelected"
                  :indeterminate="someTransfersSelected" :disabled="changingRecords || !selectableTransfers.length" @change="toggleSelectAll" />
              </th>
              <th data-column-key="document-no" scope="col">单据编号</th><th data-column-key="date" scope="col">单据日期</th><th data-column-key="store" scope="col">门店</th><th data-column-key="source-warehouse" scope="col">调出仓库</th><th data-column-key="destination-warehouse" scope="col">调入仓库</th><th data-column-key="creator" scope="col">制单人</th><th data-column-key="reviewer" scope="col">审核人</th><th data-column-key="item-count" scope="col">调拨项数</th><th data-column-key="status" scope="col">状态</th><th data-column-key="actions" data-column-fixed="end" data-column-hideable="false" data-resizable="false" scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loadingHistory && !transfers.length"><td colspan="11" class="empty-cell">正在读取调拨单据…</td></tr>
            <tr v-else-if="!visibleTransfers.length"><td colspan="11" class="empty-cell">{{ historyError ? '调拨单据暂不可用' : transfers.length ? '没有符合筛选条件的调拨单' : '暂无调拨单，点击「新建调拨」录入。' }}</td></tr>
            <tr v-for="transfer in visibleTransfers" :key="transfer.id">
              <td data-column-key="selection" class="selection-cell">
                <input type="checkbox" :aria-label="'选择调拨单 ' + transfer.documentNo" :checked="selectedIds.includes(transfer.id)"
                  :disabled="changingRecords || !canDelete(transfer)"
                  :title="transfer.status === 'posted' ? (canDelete(transfer) ? '删除时保留库存及流水' : '需要审核权限') : '选择此调拨单'"
                  @change="toggleTransfer(transfer.id)" />
              </td>
              <td data-column-key="document-no"><button class="link-button document-no" type="button" @click="goDetail(transfer.id)">{{ transfer.documentNo }}</button></td>
              <td data-column-key="date">{{ transfer.documentDate }}</td>
              <td data-column-key="store">{{ storeName(transfer.storeId) }}</td>
              <td data-column-key="source-warehouse">{{ warehouseName(transfer.sourceWarehouseId) }}</td>
              <td data-column-key="destination-warehouse">{{ warehouseName(transfer.destinationWarehouseId) }}</td>
              <td data-column-key="creator">{{ transfer.createdBy || '—' }}</td>
              <td data-column-key="reviewer">{{ transfer.status === 'posted' ? (transfer.auditedBy || '—') : '—' }}</td>
              <td data-column-key="item-count" class="transfer-item-count">{{ transfer.itemCount || 0 }} 项</td>
              <td data-column-key="status"><span class="status-label" :class="{ posted: transfer.status === 'posted' }">{{ statusLabel(transfer.status) }}</span></td>
              <td data-column-key="actions">
                <div class="record-actions">
                  <button v-if="canReview && transfer.status === 'draft'" class="link-button review-button" type="button"
                    :disabled="loadingHistory || changingRecords" @click="reviewTransfer(transfer)">
                    {{ auditBusy === transfer.id ? '审核中…' : '审核' }}
                  </button>
                  <button v-else-if="canReverse && transfer.status === 'posted'" class="link-button review-button" type="button"
                    :disabled="loadingHistory || changingRecords" @click="reviewTransfer(transfer, true)">
                    {{ auditBusy === transfer.id ? '反审核中…' : '反审核' }}
                  </button>
                  <button class="link-button" type="button" @click="goDetail(transfer.id)">查看明细</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="mode" ref="sheet" class="transfer-sheet transfer-editor" aria-labelledby="transfer-sheet-title">
        <form novalidate class="sheet-form" :aria-busy="saving || loadingDetail" @submit.prevent="submitTransfer">
          <header class="sheet-header">
            <ArrowLeftRight class="sheet-symbol" :size="20" aria-hidden="true" />
            <h2 id="transfer-sheet-title">仓库调拨单</h2>
            <span v-if="detail" class="status-label" :class="{ posted: detail.status === 'posted' && !detail.isDeleted }">{{ detail.isDeleted ? '已删除' : statusLabel(detail.status) }}</span>
            <button class="sheet-button icon-button close-button" type="button" title="返回单据列表" aria-label="关闭调拨单" :disabled="saving" @click="closeSheet()">
              <X :size="18" aria-hidden="true" />
            </button>
          </header>

          <p v-if="dialogError" class="inline-message error" role="alert">{{ dialogError }}</p>
          <p v-if="detail?.isDeleted" class="sheet-tip">此单据已从列表移除。已有库存流水可继续查询。</p>
          <p v-else-if="detail?.status === 'draft'" class="sheet-tip">此单据当前未过账。请在单据列表点击「审核」。</p>
          <p v-if="loadingDetail" class="sheet-empty" role="status">正在读取单据明细…</p>
          <template v-else-if="editing || detail">
            <div class="sheet-fields">
              <label class="document-field">
                <span>门店</span>
                <select v-if="editing" :value="form.storeId ?? ''" :disabled="saving || loadingReferences" @change="changeStore">
                  <option value="">请选择</option>
                  <option v-for="store in activeStores" :key="store.id" :value="store.id">{{ store.name }}</option>
                </select>
                <input v-else :value="storeName(detail.storeId)" readonly />
              </label>
              <label class="document-field">
                <span>调出仓库</span>
                <select v-if="editing" :value="form.sourceWarehouseId ?? ''" :disabled="saving || !sourceWarehouses.length" @change="changeSourceWarehouse">
                  <option value="">请选择</option>
                  <option v-for="warehouse in sourceWarehouses" :key="warehouse.id" :value="warehouse.id">{{ warehouse.name }}</option>
                </select>
                <input v-else :value="warehouseName(detail.sourceWarehouseId)" readonly />
              </label>
              <label class="document-field">
                <span>调入仓库</span>
                <select v-if="editing" v-model.number="form.destinationWarehouseId" :disabled="saving || !destinationWarehouses.length">
                  <option :value="null">请选择</option>
                  <option v-for="warehouse in destinationWarehouses" :key="warehouse.id" :value="warehouse.id">{{ warehouse.name }}</option>
                </select>
                <input v-else :value="warehouseName(detail.destinationWarehouseId)" readonly />
              </label>
              <label class="document-field">
                <span>单据日期</span>
                <input v-if="editing" v-model="form.documentDate" type="date" :disabled="saving" />
                <input v-else :value="detail.documentDate" readonly />
              </label>
              <label class="document-field">
                <span>单据编号</span>
                <input :value="detail?.documentNo || '保存时自动生成'" readonly />
              </label>
            </div>

            <p v-if="editing && referenceError" class="inline-message error" role="alert">{{ referenceError }}</p>
            <p v-else-if="editing && !loadingReferences && !canPick" class="sheet-tip">没有可用的调出范围，请先选择有权限的门店和仓库。</p>
            <p v-else-if="editing && form.sourceWarehouseId && !destinationWarehouses.length" class="sheet-tip">当前门店没有其他可访问的启用仓库。</p>
            <p v-if="editing && staleModeRows.length" class="inline-message error" role="alert">属性库存合并设置已变更，请重新选择标记行的商品并填写调拨数量。</p>

            <section v-if="editing && pickerTarget != null" class="product-picker" :style="pickerStyle" role="dialog" aria-label="选择调拨商品">
              <div class="picker-toolbar">
                <div class="picker-types" role="group" aria-label="库存类型">
                  <button v-for="type in stockTypes" :key="type.value" type="button" :class="{ selected: pickerType === type.value }" :aria-pressed="pickerType === type.value" :disabled="saving" @click="pickerType = type.value">
                    {{ type.label }}
                  </button>
                </div>
                <label class="search-field">
                  <Search :size="15" aria-hidden="true" />
                  <input ref="pickerSearch" v-model.trim="pickerQuery" type="search" aria-label="搜索调出库存" :placeholder="showAttributeColumn ? '搜索名称、编码、属性、分类或批次' : '搜索名称、编码、分类或批次'" :disabled="saving" @keydown.enter.prevent />
                </label>
                <button class="sheet-button icon-button" type="button" aria-label="刷新调出库存" title="刷新调出库存" :disabled="loadingBalances || saving" @click="loadBalances()">
                  <RefreshCw :size="15" aria-hidden="true" />
                </button>
                <button class="sheet-button icon-button" type="button" aria-label="关闭商品选择" title="关闭商品选择" @click="closePicker(true)">
                  <X :size="16" aria-hidden="true" />
                </button>
              </div>
              <p v-if="balancesError" class="inline-message error" role="alert">{{ balancesError }}</p>
              <InventoryProductPickerTable
                :items="pickerBalances" :item-key="balanceKey" :item-disabled="isSelected"
                :loading="loadingBalances" :show-attributes="showAttributeColumn" loading-message="正在读取调出仓库存…"
                :empty-message="balancesError ? '调出仓库存暂不可用' : emptyPickerMessage"
                label="调拨商品选择列表" storage-key="inventory-transfer-product-picker"
                quantity-field="quantity" quantity-label="在库数量" @select="selectProduct"
              />
            </section>

            <div class="grid-wrap">
              <table v-table-layout="lineTableLayout" class="products-table" aria-label="调拨商品明细">
                <colgroup>
                  <col data-column-key="index" data-min-width="36" class="sequence-column" /><col v-if="editing" data-column-key="actions" data-min-width="60" class="actions-column" /><col data-column-key="product" data-min-width="96" class="product-column" />
                  <col data-column-key="model-code" class="model-column" /><col v-if="showAttributeColumn" data-column-key="specification" class="spec-column" /><col data-column-key="unit" class="unit-column" />
                  <col data-column-key="warehouse" class="warehouse-column" /><col data-column-key="category" class="category-column" /><col data-column-key="type" class="type-column" />
                  <col data-column-key="batch" class="batch-column" /><col data-column-key="bin" class="bin-column" />
                  <col v-if="editing" data-column-key="available" class="number-column" /><col data-column-key="quantity" class="number-column" />
                  <col data-column-key="line-remark" data-min-width="84" class="line-remark-column" />
                </colgroup>
                <thead>
                  <tr>
                    <th data-column-key="index" scope="col" class="center-cell">序号</th><th v-if="editing" data-column-key="actions" scope="col" class="center-cell" data-column-hideable="false">操作</th><th data-column-key="product" scope="col" data-column-hideable="false">商品信息 <b v-if="editing">*</b></th>
                    <th data-column-key="model-code" scope="col">型号编码</th><th v-if="showAttributeColumn" data-column-key="specification" scope="col">属性规格</th><th data-column-key="unit" scope="col">单位</th>
                    <th data-column-key="warehouse" scope="col">调出仓库</th><th data-column-key="category" scope="col">分类</th><th data-column-key="type" scope="col">库存类型</th>
                    <th data-column-key="batch" scope="col">批次号</th><th data-column-key="bin" scope="col">库位</th>
                    <th v-if="editing" data-column-key="available" scope="col" class="number-cell">在库数量</th><th data-column-key="quantity" scope="col" data-min-width="76" :data-column-hideable="editing ? 'false' : undefined" class="number-cell">调拨数量 <b v-if="editing">*</b></th>
                    <th data-column-key="line-remark" scope="col">行内备注</th>
                  </tr>
                </thead>
                <tbody v-if="editing">
                  <tr v-for="(line, index) in rows" :key="line.key" :class="{ 'active-row': pickerTarget === line.key }">
                    <td class="center-cell sequence-cell">{{ index + 1 }}</td>
                    <td class="center-cell actions-cell">
                      <button class="row-button" type="button" :aria-label="'在第 ' + (index + 1) + ' 行下方插入一行'" title="在下方插入一行" :disabled="saving || rows.length >= MAX_LINES" @click="addRow(index)"><Plus :size="16" aria-hidden="true" /></button>
                      <button class="row-button remove-button" type="button" :aria-label="'删除第 ' + (index + 1) + ' 行'" title="删除此行" :disabled="saving" @click="removeRow(index)"><Trash2 :size="15" aria-hidden="true" /></button>
                    </td>
                    <td>
                      <input :id="'transfer-product-' + line.key" class="product-entry" type="text" readonly
                        :value="line.item?.productName || ''" :title="line.item?.productName" :disabled="!canPick || saving"
                        :aria-label="'为第 ' + (index + 1) + ' 行选择商品' + (line.item ? '，当前为 ' + line.item.productName : '')"
                        aria-haspopup="dialog" @click="openPicker(line, $event.currentTarget)"
                        @keydown.enter.prevent="openPicker(line, $event.currentTarget)"
                        @keydown.space.prevent="openPicker(line, $event.currentTarget)"
                        @keydown.down.prevent="openPicker(line, $event.currentTarget)" />
                    </td>
                    <td :title="line.item?.productCode">{{ line.item ? line.item.productCode || '—' : '' }}</td>
                    <td v-if="showAttributeColumn">
                      <select v-if="attributeChoices.get(line.key)?.length"
                        class="attribute-select" :value="line.item.variantId"
                        :disabled="saving || loadingBalances" :aria-label="'第 ' + (index + 1) + ' 行属性规格'"
                        @change="chooseAttribute(line, $event.currentTarget.value)">
                        <option v-for="choice in attributeChoices.get(line.key)" :key="choice.balanceId" :value="choice.variantId">
                          {{ choice.variantId ? attributeLabel(choice) : '无属性库存' }}
                        </option>
                      </select>
                      <span v-else-if="line.item" :title="attributeLabel(line.item)">{{ attributeLabel(line.item) }}</span>
                    </td>
                    <td>{{ line.item?.unit || '' }}</td>
                    <td>{{ line.item ? warehouseName(form.sourceWarehouseId) : '' }}</td>
                    <td :title="line.item?.categoryName">{{ line.item ? line.item.categoryName || '—' : '' }}</td>
                    <td>{{ line.item ? stockTypeLabel(line.item.productType) : '' }}</td>
                    <td>{{ line.item?.batchNo || '' }}</td>
                    <td>{{ line.item?.binCode || '' }}</td>
                    <td class="number-cell" :class="{ 'stale-stock': line.item && !currentBalance(line) && !loadingBalances }">{{ line.item ? (stockModeChanged(line) ? '请重新选择' : formatQuantity(currentQuantity(line))) : '' }}</td>
                    <td>
                      <input v-if="line.item" :ref="element => setQuantityRef(line.key, element)" v-model="line.quantity" type="number" min="0.0000001" step="0.0000001" :max="currentQuantity(line)" :disabled="saving" :aria-label="'第 ' + (index + 1) + ' 行调拨数量'" placeholder="填写数量" @wheel="blurOnWheel" />
                    </td>
                    <td>
                      <input v-if="line.item" v-model.trim="line.remark" class="line-remark-input" type="text"
                        maxlength="200" :disabled="saving" :aria-label="'第 ' + (index + 1) + ' 行内备注'" :title="line.remark" />
                    </td>
                  </tr>
                </tbody>
                <tbody v-else>
                  <tr v-for="(line, index) in detail.items" :key="line.id">
                    <td class="center-cell sequence-cell">{{ index + 1 }}</td>
                    <td :title="line.productName"><strong>{{ line.productName }}</strong></td>
                    <td :title="line.productCode">{{ line.productCode || '—' }}</td>
                    <td v-if="showAttributeColumn" :title="attributeLabel(line)">{{ attributeLabel(line) }}</td>
                    <td>{{ line.unit || '—' }}</td>
                    <td>{{ warehouseName(detail.sourceWarehouseId) }}</td>
                    <td :title="line.categoryName">{{ line.categoryName || '—' }}</td>
                    <td>{{ stockTypeLabel(line.productType) }}</td>
                    <td>{{ line.batchNo || '—' }}</td>
                    <td>{{ line.binCode || '—' }}</td>
                    <td class="number-cell">{{ formatQuantity(line.quantity) }}</td>
                    <td :title="line.remark">{{ line.remark }}</td>
                  </tr>
                </tbody>
                <tfoot>
                  <tr>
                    <td :colspan="(editing ? 11 : 9) + Number(showAttributeColumn)"><strong>合计</strong><span>已{{ editing ? '选' : '录入' }} {{ itemCount }} 项</span></td>
                    <td class="number-cell" :title="quantitySummary">{{ quantitySummary }}</td>
                    <td></td>
                  </tr>
                </tfoot>
              </table>
            </div>

            <footer class="sheet-footer">
              <label class="document-field creator-field">
                <span>制单人</span><input :value="editing ? (userStore.name || userStore.username) : (detail.createdBy || '—')" readonly />
              </label>
              <label class="document-field remark-field">
                <span>备注信息</span>
                <input v-if="editing" v-model.trim="form.remark" maxlength="500" placeholder="请输入调拨备注" :disabled="saving" />
                <input v-else :value="detail.remark" readonly />
              </label>
              <button v-if="editing" class="sheet-button primary-button save-button" type="submit" :disabled="saving || loadingBalances || !itemCount || staleModeRows.length > 0">
                {{ saving ? '正在保存…' : '保存调拨单' }}
              </button>
            </footer>
          </template>
        </form>
    </section>
  </main>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { ArrowLeftRight, Plus, RefreshCw, Search, Trash2, X } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import request from '@/api/request'
import InventoryProductPickerTable from '@/components/admin/InventoryProductPickerTable.vue'
import { useInventoryProductPickerPosition } from '@/composables/useInventoryProductPickerPosition'
import { useUserStore } from '@/stores/user'

const MAX_LINES = 300
const stockTypes = [
  { value: 'all', label: '全部库存' },
  { value: 'finished-product', label: '成品库存' },
  { value: 'raw-material', label: '原材料库存' }
]
const userStore = useUserStore()
const route = useRoute()
const router = useRouter()
const stores = ref([])
const warehouses = ref([])
const transfers = ref([])
const storeFilter = ref(null)
const query = ref('')
const loadingHistory = ref(false)
const loadingReferences = ref(false)
const historyError = ref('')
const referenceError = ref('')
const successMessage = ref('')
const sheet = ref(null)
const mode = ref('')
const detail = ref(null)
const loadingDetail = ref(false)
const dialogError = ref('')
const saving = ref(false)
const statusFilter = ref('')
const selectedIds = ref([])
const deleting = ref(false)
const auditBusy = ref(null)
const rows = ref([])
const sourceBalances = ref([])
const attributeStockMerged = ref(null)
const loadingBalances = ref(false)
const balancesError = ref('')
const pickerTarget = ref(null)
const pickerSearch = ref(null)
const pickerType = ref('all')
const pickerQuery = ref('')
const { pickerStyle, anchorPicker, detachPicker, updatePickerPosition } = useInventoryProductPickerPosition()
const quantityRefs = new Map()
const form = reactive({
  storeId: null, sourceWarehouseId: null, destinationWarehouseId: null,
  documentDate: '', remark: '', requestKey: ''
})
let nextRowKey = 0
let balanceRequest = 0
let detailRequest = 0
let pickerOpener = null
const balanceKey = item => item.balanceId

const entryOnly = computed(() => route.name === 'admin-inventory-transfer-new' || route.name === 'admin-inventory-transfer-detail')
const editing = computed(() => mode.value === 'create')
const showAttributeColumn = computed(() => !editing.value || attributeStockMerged.value === false)
const lineTableLayout = computed(() => ({
  storageKey: editing.value ? 'inventory-transfer-entry-lines' : 'inventory-transfer-detail-lines',
  resizeMode: 'fit',
  minWidth: 48,
  structureKey: JSON.stringify([editing.value, showAttributeColumn.value, editing.value
    ? rows.value.map(line => line.key)
    : detail.value?.items?.map(line => line.id) || []]),
  onResize: updatePickerPosition,
  onReorder: updatePickerPosition
}))
const activeStores = computed(() => stores.value.filter(store => store.status === 'active' &&
  (userStore.isSuperAdmin || userStore.allStores || userStore.storeIds.map(Number).includes(Number(store.id)))))
const sourceWarehouses = computed(() => warehouses.value.filter(warehouse =>
  warehouse.status === 'active' && Number(warehouse.storeId) === form.storeId &&
  (userStore.isSuperAdmin || userStore.allWarehouses || userStore.warehouseIds.map(Number).includes(Number(warehouse.id)))))
const destinationWarehouses = computed(() => sourceWarehouses.value.filter(warehouse => Number(warehouse.id) !== form.sourceWarehouseId))
const visibleTransfers = computed(() => {
  const keyword = query.value.toLocaleLowerCase()
  return transfers.value.filter(transfer => (!storeFilter.value || Number(transfer.storeId) === storeFilter.value) &&
    (!statusFilter.value || transfer.status === statusFilter.value) &&
    (!keyword || [transfer.documentNo, storeName(transfer.storeId), warehouseName(transfer.sourceWarehouseId), warehouseName(transfer.destinationWarehouseId)]
      .some(value => String(value || '').toLocaleLowerCase().includes(keyword))))
})
const canReview = computed(() => userStore.hasPerm('admin.inventory.transfer.audit'))
const canReverse = computed(() => userStore.hasPerm('admin.inventory.transfer.reverse_audit'))
const canCreate = computed(() => userStore.hasPerm('admin.inventory.transfer.create'))
const canDeletePermission = computed(() => userStore.hasPerm('admin.inventory.transfer.delete'))
const changingRecords = computed(() => deleting.value || auditBusy.value !== null)
const selectableTransfers = computed(() => visibleTransfers.value.filter(canDelete))
const selectedTransfers = computed(() => selectableTransfers.value.filter(transfer => selectedIds.value.includes(transfer.id)))
const allTransfersSelected = computed(() => selectableTransfers.value.length > 0 &&
  selectedTransfers.value.length === selectableTransfers.value.length)
const someTransfersSelected = computed(() => selectedTransfers.value.length > 0 && !allTransfersSelected.value)
const canPick = computed(() => Boolean(form.storeId && form.sourceWarehouseId && !loadingReferences.value))
const enteredRows = computed(() => rows.value.filter(line => line.item))
const staleModeRows = computed(() => enteredRows.value.filter(stockModeChanged))
const itemCount = computed(() => editing.value ? enteredRows.value.length : detail.value?.items?.length || 0)
const balanceById = computed(() => new Map(sourceBalances.value.map(item => [item.balanceId, item])))
const balancesByLot = computed(() => {
  const result = new Map()
  for (const balance of sourceBalances.value) {
    const key = lotKey(balance)
    if (!result.has(key)) result.set(key, [])
    result.get(key).push(balance)
  }
  return result
})
const attributeChoices = computed(() => {
  const choicesByLine = new Map()
  if (attributeStockMerged.value !== false) return choicesByLine
  const usedBalances = new Set(enteredRows.value.filter(line => !stockModeChanged(line)).map(line => line.item.balanceId))
  for (const line of enteredRows.value) {
    const balance = currentBalance(line)
    if (!balance) continue
    const balances = (balancesByLot.value.get(lotKey(balance)) || [])
      .filter(item => item.balanceId === balance.balanceId || !usedBalances.has(item.balanceId))
    if (balances.some(item => item.variantId)) choicesByLine.set(line.key, balances)
  }
  return choicesByLine
})
const pickerTypeBalances = computed(() => sourceBalances.value.filter(item => pickerType.value === 'all' || item.productType === pickerType.value))
const pickerBalances = computed(() => {
  const keyword = pickerQuery.value.toLocaleLowerCase()
  return pickerTypeBalances.value.filter(item => !keyword || [
    item.productName, item.productCode, item.modelCode, item.specification,
    item.variantName, item.attributeSpecification,
    item.categoryName, item.batchNo, item.binCode
  ].some(value => String(value || '').toLocaleLowerCase().includes(keyword)))
})
const emptyPickerMessage = computed(() => {
  if (pickerTypeBalances.value.length) return '没有匹配的商品或批次。'
  if (pickerType.value === 'all') return '当前调出仓没有可调拨库存。'
  return '当前调出仓没有可调拨的' + stockTypeLabel(pickerType.value) + '库存。'
})
const quantitySummary = computed(() => {
  const totals = new Map()
  const items = editing.value
    ? enteredRows.value.map(line => ({ quantity: Number(line.quantity), unit: line.item.unit }))
    : detail.value?.items || []
  for (const item of items) {
    const quantity = Number(item.quantity)
    if (!Number.isFinite(quantity) || quantity <= 0) continue
    const unit = item.unit || ''
    totals.set(unit, (totals.get(unit) || 0) + quantity)
  }
  return [...totals].map(([unit, amount]) => [formatQuantity(amount), unit].filter(Boolean).join(' ')).join(' / ') || '—'
})

function formatQuantity(value) {
  return Number(value || 0).toLocaleString('zh-CN', { maximumFractionDigits: 7 })
}
function localDate() {
  const now = new Date()
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, '0'), String(now.getDate()).padStart(2, '0')].join('-')
}
function stockTypeLabel(type) {
  return type === 'raw-material' ? '原材料' : '成品'
}
function attributeLabel(item) {
  const variantId = item.selectedVariantId ?? item.variantId
  return item.attributeSpecification || item.variantName || (variantId ? '属性 #' + variantId : '—')
}
function lotKey(item) {
  return JSON.stringify([item.productType, item.productId, item.batchNo, item.binCode])
}
function statusLabel(status) {
  return { posted: '已审核', draft: '待审核', cancelled: '已取消' }[status] || '—'
}
function canDelete(transfer) {
  return canDeletePermission.value && (transfer.status !== 'posted' || canReverse.value)
}
function toggleTransfer(id) {
  selectedIds.value = selectedIds.value.includes(id)
    ? selectedIds.value.filter(value => value !== id)
    : [...selectedIds.value, id]
}
function toggleSelectAll() {
  const ids = selectableTransfers.value.map(transfer => transfer.id)
  selectedIds.value = allTransfersSelected.value
    ? selectedIds.value.filter(id => !ids.includes(id))
    : [...new Set([...selectedIds.value, ...ids])]
}
function storeName(id) {
  return stores.value.find(item => Number(item.id) === Number(id))?.name || (id ? '门店 #' + id : '—')
}
function warehouseName(id) {
  return warehouses.value.find(item => Number(item.id) === Number(id))?.name || (id ? '仓库 #' + id : '—')
}
function getErrorMessage(error, fallback) {
  return error?.response?.data?.message || fallback
}
function newRow() {
  return { key: ++nextRowKey, item: null, quantity: '', remark: '' }
}
function resetRows() {
  rows.value = Array.from({ length: 6 }, newRow)
}
function addRow(index) {
  if (rows.value.length < MAX_LINES) rows.value.splice(index + 1, 0, newRow())
}
function removeRow(index) {
  if (pickerTarget.value === rows.value[index]?.key) closePicker()
  rows.value.splice(index, 1)
  if (!rows.value.length) addRow(-1)
}
function setQuantityRef(key, element) {
  if (element) quantityRefs.set(key, element)
  else quantityRefs.delete(key)
}
function blurOnWheel(event) {
  if (document.activeElement === event.currentTarget) event.currentTarget.blur()
}
function stockModeChanged(line) {
  return Boolean(line.item && attributeStockMerged.value !== null &&
    line.item.attributeStockMerged !== attributeStockMerged.value)
}
function currentBalance(line) {
  return stockModeChanged(line) ? undefined : balanceById.value.get(line.item?.balanceId)
}
function currentQuantity(line) {
  return currentBalance(line)?.quantity ?? 0
}
function isSelected(item) {
  return enteredRows.value.some(line => line.key !== pickerTarget.value && !stockModeChanged(line) &&
    line.item.balanceId === item.balanceId)
}
function resetDestination() {
  form.destinationWarehouseId = destinationWarehouses.value.length === 1 ? Number(destinationWarehouses.value[0].id) : null
}
function initializeScope() {
  const requestedWarehouse = warehouses.value.find(warehouse => Number(warehouse.id) === Number(route.query.warehouseId))
  const requestedStoreId = Number(storeFilter.value || route.query.storeId || requestedWarehouse?.storeId)
  const store = activeStores.value.find(choice => Number(choice.id) === requestedStoreId) || activeStores.value[0]
  form.storeId = store ? Number(store.id) : null
  const source = sourceWarehouses.value.find(choice => Number(choice.id) === Number(requestedWarehouse?.id)) || sourceWarehouses.value[0]
  form.sourceWarehouseId = source ? Number(source.id) : null
  resetDestination()
  void loadBalances()
}
function clearBalanceState() {
  balanceRequest++
  sourceBalances.value = []
  attributeStockMerged.value = null
  loadingBalances.value = false
  balancesError.value = ''
}
function resetProducts() {
  closePicker()
  resetRows()
  clearBalanceState()
  dialogError.value = ''
}
function confirmScopeChange(event, previous) {
  if (!enteredRows.value.length || window.confirm('更换调出范围会清空已选商品，确定继续吗？')) return true
  event.target.value = previous ?? ''
  return false
}
function changeStore(event) {
  if (!confirmScopeChange(event, form.storeId)) return
  form.storeId = Number(event.target.value) || null
  form.sourceWarehouseId = Number(sourceWarehouses.value[0]?.id) || null
  resetDestination()
  resetProducts()
  void loadBalances()
}
function changeSourceWarehouse(event) {
  if (!confirmScopeChange(event, form.sourceWarehouseId)) return
  form.sourceWarehouseId = Number(event.target.value) || null
  if (!destinationWarehouses.value.some(warehouse => Number(warehouse.id) === form.destinationWarehouseId)) resetDestination()
  resetProducts()
  void loadBalances()
}

async function loadReferences() {
  loadingReferences.value = true
  referenceError.value = ''
  try {
    const [storeResult, warehouseResult] = await Promise.all([request.get('/stores'), request.get('/warehouses')])
    stores.value = Array.isArray(storeResult) ? storeResult : []
    warehouses.value = Array.isArray(warehouseResult) ? warehouseResult : []
    const requested = Number(route.query.storeId)
    if (requested && activeStores.value.some(store => Number(store.id) === requested)) storeFilter.value = requested
    if (editing.value && !form.storeId) initializeScope()
  } catch (error) {
    referenceError.value = getErrorMessage(error, '门店和仓库加载失败，请刷新列表后重试。')
  } finally {
    loadingReferences.value = false
  }
}
async function loadHistory() {
  loadingHistory.value = true
  historyError.value = ''
  try {
    const result = await request.get('/warehouse-transfers')
    transfers.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    historyError.value = getErrorMessage(error, '调拨单据加载失败。')
  } finally {
    loadingHistory.value = false
  }
}
function refreshList() {
  successMessage.value = ''
  selectedIds.value = []
  if (!loadingReferences.value && (!stores.value.length || referenceError.value)) void loadReferences()
  if (!loadingHistory.value) void loadHistory()
}
async function reviewTransfer(transfer, reverse = false) {
  if (!(reverse ? canReverse.value : canReview.value) || loadingHistory.value || changingRecords.value ||
    transfer.status !== (reverse ? 'posted' : 'draft')) return
  if (reverse && !window.confirm(`反审核调拨单「${transfer.documentNo}」？本单的调拨数量将退回调出仓，原流水会保留。`)) return
  auditBusy.value = transfer.id
  historyError.value = ''
  successMessage.value = ''
  const action = reverse ? 'un-audit' : 'audit'
  try {
    const result = await request.post(`/warehouse-transfers/${transfer.id}/${action}`, { version: transfer.version })
    if (result?.transfer) {
      transfers.value = transfers.value.map(item => item.id === transfer.id ? result.transfer : item)
    } else await loadHistory()
    selectedIds.value = selectedIds.value.filter(id => id !== transfer.id)
    successMessage.value = `调拨单 ${transfer.documentNo} ${reverse ? '已反审核，调拨库存已冲回' : '已审核，调拨已过账'}。`
  } catch (error) {
    historyError.value = getErrorMessage(error, `调拨${reverse ? '反审核' : '审核'}失败，请刷新后重试。`)
  } finally {
    auditBusy.value = null
  }
}
async function deleteSelected() {
  const selection = selectedTransfers.value
  if (!selection.length || loadingHistory.value || changingRecords.value) return
  const posted = selection.filter(transfer => transfer.status === 'posted').length
  const warning = posted ? `\n其中 ${posted} 张已审核，删除后保留库存和流水。需要冲回库存时，请先反审核。` : ''
  const ids = selection.map(transfer => transfer.id)
  if (!window.confirm(`确定删除选中的 ${ids.length} 张调拨单吗？${warning}`)) return
  deleting.value = true
  historyError.value = ''
  successMessage.value = ''
  try {
    const versions = Object.fromEntries(selection.map(transfer => [transfer.id, transfer.version]))
    await request.post('/warehouse-transfers/bulk-delete', { ids, versions })
    transfers.value = transfers.value.filter(transfer => !ids.includes(transfer.id))
    selectedIds.value = selectedIds.value.filter(id => !ids.includes(id))
    successMessage.value = `已删除 ${ids.length} 张调拨单。${posted ? '已审核单据的库存和流水已保留。' : ''}`
  } catch (error) {
    historyError.value = getErrorMessage(error, '删除调拨单失败，请刷新后重试。')
  } finally {
    deleting.value = false
  }
}
function goCreate() {
  if (!canCreate.value) return
  router.push({ name: 'admin-inventory-transfer-new', query: {
    storeId: route.query.storeId,
    warehouseId: route.query.warehouseId,
    productType: route.query.productType
  } })
}
function goDetail(id) {
  router.push({ name: 'admin-inventory-transfer-detail', params: { id: String(id) } })
}
async function loadBalances() {
  if (!form.storeId || !form.sourceWarehouseId) return
  const currentRequest = ++balanceRequest
  loadingBalances.value = true
  balancesError.value = ''
  try {
    const result = await request.get('/warehouse-transfer-balances', {
      params: { storeId: form.storeId, warehouseId: form.sourceWarehouseId }
    })
    if (currentRequest !== balanceRequest) return
    if (typeof result?.attributeStockMerged !== 'boolean') {
      balancesError.value = '调出库存未返回属性库存设置，请刷新后重试。'
      return
    }
    attributeStockMerged.value = result.attributeStockMerged
    sourceBalances.value = (Array.isArray(result.items) ? result.items : []).map(item => ({
      ...item, attributeStockMerged: result.attributeStockMerged
    }))
  } catch (error) {
    if (currentRequest === balanceRequest) balancesError.value = getErrorMessage(error, '调出仓库存加载失败，请重试。')
  } finally {
    if (currentRequest === balanceRequest) loadingBalances.value = false
  }
}
async function openPicker(line, trigger) {
  if (!canPick.value || saving.value) return
  pickerOpener = trigger
  pickerTarget.value = line.key
  pickerType.value = line.item?.productType || pickerType.value
  pickerQuery.value = ''
  if (!loadingBalances.value) void loadBalances()
  await nextTick()
  if (pickerTarget.value !== line.key || pickerOpener !== trigger) return
  anchorPicker(trigger)
  pickerSearch.value?.focus({ preventScroll: true })
}
function closePicker(restoreFocus = false) {
  pickerTarget.value = null
  detachPicker()
  if (restoreFocus && pickerOpener?.isConnected) pickerOpener.focus({ preventScroll: true })
  pickerOpener = null
}
async function selectProduct(item) {
  const line = rows.value.find(row => row.key === pickerTarget.value)
  if (!line || isSelected(item) || saving.value) return
  if (line.item?.balanceId !== item.balanceId || stockModeChanged(line)) {
    line.quantity = ''
    line.remark = ''
  }
  line.item = item
  closePicker()
  dialogError.value = ''
  await nextTick()
  quantityRefs.get(line.key)?.focus()
}
function chooseAttribute(line, value) {
  const choice = attributeChoices.value.get(line.key)?.find(item => item.variantId === Number(value))
  if (!choice || choice.balanceId === line.item.balanceId) return
  line.item = choice
  line.quantity = ''
  dialogError.value = ''
}
async function showSheet() {
  await nextTick()
  if (mode.value && sheet.value) sheet.value.scrollIntoView({ behavior: 'smooth', block: 'start' })
}
function openCreate() {
  if (!canCreate.value) return
  successMessage.value = ''
  mode.value = 'create'
  detail.value = null
  form.documentDate = localDate()
  form.remark = ''
  form.requestKey = globalThis.crypto?.randomUUID?.() || 'transfer-' + Date.now() + '-' + Math.random().toString(16).slice(2)
  pickerType.value = route.query.productType === 'raw-material' ? 'raw-material' : 'all'
  resetProducts()
  initializeScope()
  void showSheet()
}
async function openDetail(id) {
  const currentRequest = ++detailRequest
  mode.value = 'detail'
  dialogError.value = ''
  detail.value = null
  loadingDetail.value = true
  void showSheet()
  try {
    const result = await request.get('/warehouse-transfers/' + id)
    if (currentRequest === detailRequest) detail.value = result?.transfer || null
  } catch (error) {
    if (currentRequest === detailRequest) dialogError.value = getErrorMessage(error, '调拨明细加载失败。')
  } finally {
    if (currentRequest === detailRequest) loadingDetail.value = false
  }
}
function closeSheet(force = false, savedDocumentNo) {
  if (!force && (saving.value || (editing.value && (enteredRows.value.length || form.remark) &&
    !window.confirm('本次录入尚未保存，确定关闭吗？')))) return
  mode.value = ''
  closePicker()
  clearBalanceState()
  detailRequest++
  loadingDetail.value = false
  if (entryOnly.value) {
    router.push({ name: 'admin-inventory-transfers', query: {
      storeId: form.storeId ? String(form.storeId) : undefined,
      productType: route.query.productType,
      saved: savedDocumentNo
    } })
  }
}
async function submitTransfer() {
  if (!canCreate.value || !editing.value || saving.value || loadingBalances.value || !enteredRows.value.length ||
    attributeStockMerged.value === null || staleModeRows.value.length) return
  dialogError.value = ''
  if (!form.storeId || !form.sourceWarehouseId || !form.destinationWarehouseId || !form.documentDate) {
    dialogError.value = '请选择门店、调出仓库、调入仓库和单据日期。'
    return
  }
  const items = []
  for (const [index, line] of rows.value.entries()) {
    if (!line.item) continue
    const quantity = Number(line.quantity)
    const available = currentQuantity(line)
    if (!Number.isFinite(quantity) || quantity < 0.0000001 || quantity > available) {
      dialogError.value = '第 ' + (index + 1) + ' 行请填写大于 0 且不超过在库数量的调拨数量。'
      quantityRefs.get(line.key)?.focus()
      return
    }
    items.push({ balanceId: line.item.balanceId, quantity, remark: line.remark })
  }
  saving.value = true
  try {
    const result = await request.post('/warehouse-transfers', { ...form, attributeStockMerged: attributeStockMerged.value, items })
    const transfer = result.transfer
    successMessage.value = '调拨单 ' + transfer.documentNo + ' 已保存，待审核。'
    if (storeFilter.value && storeFilter.value !== Number(transfer.storeId)) storeFilter.value = Number(transfer.storeId)
    query.value = ''
    statusFilter.value = ''
    if (entryOnly.value) closeSheet(true, transfer.documentNo)
    else {
      closeSheet(true)
      await loadHistory()
    }
  } catch (error) {
    dialogError.value = getErrorMessage(error, '调拨未能确认，请核对库存后重试。')
    const issue = error?.response?.data
    if (issue?.code === 'TRANSFER_STOCK_MODE_CHANGED' && typeof issue.attributeStockMerged === 'boolean') {
      attributeStockMerged.value = issue.attributeStockMerged
      sourceBalances.value = []
      dialogError.value = ''
      await loadBalances()
    } else if (error?.response?.status === 400) await loadBalances()
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await loadReferences()
  if (entryOnly.value) {
    if (route.name === 'admin-inventory-transfer-detail') await openDetail(Number(route.params.id))
    else openCreate()
  } else {
    if (route.query.saved) successMessage.value = `调拨单 ${route.query.saved} 已保存，待审核。`
    await loadHistory()
  }
})

watch(() => route.fullPath, async () => {
  if (route.name === 'admin-inventory-transfers') {
    mode.value = ''
    detail.value = null
    if (route.query.saved) successMessage.value = `调拨单 ${route.query.saved} 已保存，待审核。`
    await loadHistory()
    return
  }
  if (!entryOnly.value) return
  if (route.name === 'admin-inventory-transfer-detail') await openDetail(Number(route.params.id))
  else openCreate()
})
</script>

<style scoped>
.transfer-page { display: grid; gap: 14px; min-width: 0; }
.transfer-list, .transfer-sheet {
  --ink: #17212b;
  --muted: #637383;
  --border: #dce6ed;
  --line: #e9eef1;
  --surface: #fff;
  --soft: #f8fafb;
  --accent: #08755e;
  --primary: #0d8b70;
  color: var(--ink);
}
.transfer-list { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; box-shadow: 0 2px 7px #17212b08; }
.list-toolbar, .list-title, .list-actions, .sheet-header, .sheet-footer, .picker-toolbar {
  display: flex; align-items: center; gap: 10px;
}
.list-toolbar { justify-content: space-between; padding: 14px 16px; flex-wrap: wrap; }
.list-title h1, .sheet-header h2 { margin: 0; font-size: 18px; line-height: 1.4; font-weight: 700; white-space: nowrap; }
.list-title > span { color: var(--muted); font-size: 12px; white-space: nowrap; }
.list-actions { flex-wrap: wrap; }
.list-actions select, .search-field, .sheet-button {
  min-height: 34px; border: 1px solid var(--border); border-radius: 5px; background: var(--surface); color: var(--ink); font: inherit; font-size: 13px;
}
.list-actions select { padding: 0 8px; }
.search-field { display: flex; align-items: center; gap: 6px; padding: 0 8px; color: var(--muted); }
.search-field input { width: 176px; min-width: 0; border: 0; background: transparent; color: var(--ink); font: inherit; }
.sheet-button { display: inline-flex; align-items: center; justify-content: center; gap: 5px; padding: 0 10px; cursor: pointer; white-space: nowrap; }
.sheet-button:hover:not(:disabled) { background: #edf8f4; }
.sheet-button.primary-button { background: var(--primary); border-color: var(--primary); color: #fff; font-weight: 600; }
.sheet-button.primary-button:hover:not(:disabled) { background: var(--accent); }
.sheet-button.delete-button { color: #a72e24; border-color: #efc5c2; background: #fff8f7; }
.sheet-button.delete-button:hover:not(:disabled) { background: #fff0ef; }
.list-table .selection-cell { width: 46px; text-align: center; }
.selection-cell input { margin: 0; accent-color: var(--accent); vertical-align: middle; }
.record-actions { display: flex; gap: 12px; }
.record-actions .review-button { color: #986009; }
.record-actions .review-button:disabled { opacity: .55; cursor: not-allowed; }
.icon-button { width: 34px; padding: 0; }
.list-table-wrap, .grid-wrap { overflow: auto; }
.list-table, .products-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.list-table { min-width: 840px; }
.list-table th, .list-table td { text-align: left; padding: 8px 12px; border-bottom: 1px solid var(--line); }
.list-table th, .products-table th { background: var(--soft); color: var(--muted); font-size: 12px; font-weight: 650; white-space: nowrap; }
.list-table tbody tr:last-child td { border-bottom: 0; }
.list-table tbody tr:hover { background: #f5faf8; }
.transfer-item-count { color: #344654; font-variant-numeric: tabular-nums; }
.status-label { display: inline-block; padding: 3px 8px; border-radius: 4px; background: #eff2f5; color: var(--muted); font-size: 12px; white-space: nowrap; }
.status-label.posted { background: #e6f6ef; color: var(--accent); }
.link-button { border: 0; padding: 3px 0; background: none; color: var(--accent); font: inherit; cursor: pointer; white-space: nowrap; }
.link-button:hover:not(:disabled) { text-decoration: underline; }
.document-no { font-weight: 650; font-variant-numeric: tabular-nums; }
.list-table .empty-cell { text-align: center; padding: 34px 12px; color: var(--muted); }
.inline-message { border-radius: 4px; padding: 8px 10px; margin: 6px 14px; font-size: 13px; }
.inline-message.error { color: #9b2d37; background: #fff1f2; }
.inline-message.success { color: var(--accent); background: #e6f6ef; }

.transfer-sheet {
  width: 100%; max-width: none; margin: 0; padding: 0; border: 1px solid var(--border); border-radius: 8px;
  background: var(--surface); box-shadow: 0 2px 7px #17212b08; overflow: hidden;
}
.transfer-editor { scroll-margin-top: 14px; }
.sheet-form { margin: 0; }
.sheet-header { padding: 10px 14px; border-bottom: 1px solid var(--line); }
.sheet-symbol { color: var(--accent); }
.close-button { margin-left: auto; }
.sheet-fields { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 12px 14px; }
.document-field { display: flex; align-items: stretch; flex: 0 1 220px; min-width: 0; border: 1px solid var(--border); border-radius: 4px; overflow: hidden; font-size: 13px; }
.document-field > span { display: flex; align-items: center; flex: none; padding: 0 9px; min-height: 35px; color: var(--muted); background: var(--soft); border-right: 1px solid var(--border); white-space: nowrap; }
.document-field input, .document-field select { width: 100%; min-width: 0; padding: 0 8px; border: 0; border-radius: 0; background: var(--surface); color: var(--ink); font: inherit; }
.document-field input[readonly] { color: var(--muted); background: #fcfdfd; }
.sheet-tip, .sheet-empty { margin: 0; padding: 0 14px 10px; font-size: 13px; color: var(--muted); }
.sheet-empty { padding: 28px 14px; text-align: center; }
.grid-wrap { margin: 0 14px; border: 1px solid var(--border); border-radius: 4px; max-height: min(52vh, 480px); }
.products-table { min-width: 1300px; table-layout: fixed; }
.products-table th, .products-table td { height: 40px; border-bottom: 1px solid var(--line); border-right: 1px solid var(--line); padding: 4px 8px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: left; }
.products-table th { position: sticky; top: 0; z-index: 1; }
.products-table th:last-child, .products-table td:last-child { border-right: 0; }
.products-table tfoot td { height: 38px; border-bottom: 0; background: var(--soft); color: var(--accent); font-weight: 700; }
.products-table tfoot .number-cell { white-space: normal; overflow-wrap: anywhere; }
.products-table tfoot span { margin-left: 10px; color: var(--muted); font-weight: 400; }
.products-table b { color: #ba343e; }
.products-table tbody tr:focus-within, .products-table .active-row { background: #f2faf7; }
.sequence-column { width: 45px; }
.actions-column { width: 72px; }
.product-column { width: 17%; }
.model-column, .warehouse-column { width: 96px; }
.spec-column { width: 14%; }
.unit-column { width: 56px; }
.type-column, .category-column { width: 80px; }
.batch-column, .bin-column { width: 75px; }
.number-column { width: 104px; }
.line-remark-column { width: 160px; }
.products-table .center-cell { text-align: center; }
.products-table .number-cell { text-align: right; font-variant-numeric: tabular-nums; }
.sequence-cell { color: var(--muted); background: var(--soft); font-variant-numeric: tabular-nums; }
.products-table .actions-cell { padding: 2px; }
.row-button { width: 26px; height: 26px; display: inline-grid; place-items: center; border: 0; border-radius: 4px; background: transparent; color: var(--accent); cursor: pointer; padding: 0; }
.row-button:hover:not(:disabled) { background: #e1f4ec; }
.row-button.remove-button { color: #b5363e; }
.row-button.remove-button:hover:not(:disabled) { background: #fff1f2; }
.product-entry { display: block; box-sizing: border-box; width: 100%; min-width: 0; height: 28px; padding: 0 7px; border: 1px solid var(--border); border-radius: 3px; background: var(--surface); color: var(--accent); font: inherit; font-weight: 650; text-overflow: ellipsis; cursor: pointer; }
.product-entry:hover:not(:disabled) { border-color: #8cc5b5; }
.product-entry:disabled { opacity: .55; cursor: not-allowed; }
.attribute-select { width: 100%; min-width: 0; height: 28px; padding: 0 4px; border: 1px solid var(--border); border-radius: 3px; background: var(--surface); color: var(--ink); font: inherit; text-overflow: ellipsis; }
.attribute-select:not(:disabled) { cursor: pointer; }
.products-table input[type="number"], .line-remark-input { width: 100%; height: 30px; min-width: 0; padding: 0 6px; border: 1px solid #cfe6dc; border-radius: 3px; color: var(--ink); background: var(--surface); font: inherit; }
.products-table input[type="number"] { appearance: textfield; font-variant-numeric: tabular-nums; text-align: right; }
.line-remark-input { box-sizing: border-box; text-overflow: ellipsis; }
.products-table input::-webkit-inner-spin-button, .products-table input::-webkit-outer-spin-button { appearance: none; margin: 0; }
.stale-stock { color: #a2313a; }
.sheet-footer { flex-wrap: wrap; padding: 12px 14px; }
.creator-field { flex-basis: 190px; }
.remark-field { flex: 1 1 230px; }
.save-button { min-width: 132px; min-height: 37px; }

.product-picker { position: fixed; z-index: 1000; display: flex; flex-direction: column; box-sizing: border-box; max-width: calc(100vw - 24px); max-height: 360px; overflow: hidden; border: 1px solid #cbe5dc; border-radius: 5px; background: #fff; box-shadow: 0 8px 23px #17212b26; }
.picker-toolbar { padding: 6px 8px; flex-wrap: wrap; flex-shrink: 0; }
.picker-types { display: inline-flex; gap: 2px; margin-right: auto; padding: 3px; border-radius: 5px; background: #edf4f1; }
.picker-types button { min-height: 26px; border: 0; border-radius: 3px; padding: 0 9px; white-space: nowrap; color: var(--muted); background: transparent; font: inherit; font-size: 12px; cursor: pointer; }
.picker-types .selected { color: var(--accent); background: var(--surface); box-shadow: 0 1px 3px #17212b15; font-weight: 650; }
.picker-toolbar .search-field input { width: 235px; }
button:disabled { opacity: .55; cursor: default; }
button:focus-visible, input:focus-visible, select:focus-visible { outline: 2px solid #76cbb4; outline-offset: -1px; }

@media (max-width: 760px) {
  .list-toolbar, .sheet-header, .sheet-fields, .sheet-footer { padding-inline: 9px; }
  .grid-wrap { margin-inline: 9px; }
  .document-field { flex: 1 1 145px; }
  .sheet-footer .remark-field { flex-basis: 190px; }
  .picker-toolbar .search-field input { width: 170px; }
}
</style>
