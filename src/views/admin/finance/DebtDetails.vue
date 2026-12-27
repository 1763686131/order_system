<template>
  <section class="finance-ledger statement-page">
    <header class="statement-header">
      <div class="statement-heading">
        <button class="toolbar-button icon-button" type="button" title="返回欠款列表" aria-label="返回欠款列表" @click="backToList">
          <ArrowLeft :size="16" aria-hidden="true" />
        </button>
        <div>
          <span class="statement-kind">{{ type === 'payable' ? '供应商对账单' : '客户对账单' }}</span>
          <h2>{{ displayName }}</h2>
        </div>
      </div>
      <div v-if="canExport" class="statement-actions">
        <button class="toolbar-button" type="button" :disabled="loading || statementExportBusy" @click="openStatementExport">
          <Download :size="14" aria-hidden="true" />导出
        </button>
        <button class="toolbar-button" type="button" :disabled="loading" @click="printStatement">
          <Printer :size="14" aria-hidden="true" />打印
        </button>
      </div>
    </header>

    <ExportSettingsDialog
      v-if="type === 'receivable'"
      v-model="statementExportDialogVisible"
      scope="reconciliation"
      :columns="reconciliationExportColumns"
      :exporting="statementExportBusy"
      title="客户对账单导出字段设置"
      @export="exportStatement"
    >
      <template #template-selector="{ templateId, templates, disabled, selectTemplate }">
        <div class="statement-template-selector">
          <label for="reconciliation-export-template">Excel 模板</label>
          <select
            id="reconciliation-export-template"
            :value="templateId ?? ''"
            :disabled="disabled"
            @change="selectTemplate($event.target.value)"
          >
            <option value="">系统默认格式</option>
            <option v-for="template in templates" :key="template.id" :value="template.id">
              {{ template.name }} · V{{ template.version }}
            </option>
          </select>
          <small v-if="templates.length">对账数据继续使用当前客户账务明细</small>
        </div>
      </template>
    </ExportSettingsDialog>

    <section class="summary-panel" aria-label="对账单余额">
      <div class="summary-formula" aria-live="polite">
        <div class="summary-item summary-item-result">
          <span>{{ type === 'payable' ? '净结算额' : '应收欠款' }} <small>（{{ type === 'payable' ? '期末' : '当前总余额' }}）</small></span>
          <strong :class="amountTone(summary.balance, 'debt-amount')">{{ statementMoney(summary.balance) }}</strong>
        </div>
        <div v-for="term in summary.terms" :key="term.label" class="summary-term">
          <span class="summary-operator">{{ term.operator }}</span>
          <div class="summary-item">
            <span>{{ term.label }}</span>
            <strong :class="amountTone(term.value, term.tone)">{{ statementMoney(term.value) }}</strong>
          </div>
        </div>
        <div v-if="type === 'receivable'" class="summary-item stored-balance">
          <span>当前储值</span>
          <strong :class="amountTone(summary.storedBalance)">{{ statementMoney(summary.storedBalance) }}</strong>
        </div>
      </div>
      <div v-if="type === 'payable'" class="period-balance" role="group" aria-label="期末应付等于期初应付加期间应付变动">
        <template v-for="term in summary.movement" :key="term.label">
          <span v-if="term.operator" class="summary-operator" aria-hidden="true">{{ term.operator }}</span>
          <span>{{ term.label }} <strong :class="amountTone(term.value)">{{ statementMoney(term.value) }}</strong></span>
        </template>
      </div>
    </section>

    <section class="records-panel statement-records" aria-label="账务明细">
      <header class="statement-toolbar">
        <div v-if="canReconcile" class="segmented-control" role="group" aria-label="供应商对账视图">
          <button class="segment-button" type="button" :aria-pressed="!showingReconciliation" @click="activeTab = 'statement'">
            账务明细
          </button>
          <button class="segment-button" type="button" :aria-pressed="showingReconciliation" @click="activeTab = 'reconciliation'">
            正式对账
          </button>
        </div>

        <form v-if="!showingReconciliation" class="statement-filters" aria-label="账务明细筛选" @submit.prevent="search">
          <div class="statement-filter-fields">
            <label class="toolbar-field">
              <span>业务类型</span>
              <select v-model="filters.businessType">
                <option value="">全部</option>
                <option v-for="(label, key) in typeOptions" :key="key" :value="key">{{ label }}</option>
              </select>
            </label>
            <div class="toolbar-field statement-date-field" role="group" aria-label="业务日期">
              <span>业务日期</span>
              <div class="statement-date-range">
                <input v-model="filters.startDate" type="date" aria-label="开始日期" :max="filters.endDate || undefined" />
                <span aria-hidden="true">至</span>
                <input v-model="filters.endDate" type="date" aria-label="结束日期" :min="filters.startDate || undefined" />
              </div>
            </div>
            <label v-if="type === 'payable'" class="toolbar-field">
              <span>开票状态</span>
              <select v-model="filters.invoiceStatus">
                <option value="">全部</option>
                <option v-for="(label, key) in invoiceLabels" :key="key" :value="key">{{ label }}</option>
              </select>
            </label>
          </div>
          <div class="statement-actions">
            <button class="toolbar-button" type="submit" :disabled="loading">
              <Search :size="14" aria-hidden="true" />查询
            </button>
            <button class="toolbar-button" type="button" @click="resetFilters">重置</button>
            <button
              class="toolbar-button icon-button"
              type="button"
              :title="sortOrder === 'desc' ? '时间从近到远，点击切换' : '时间从远到近，点击切换'"
              aria-label="切换时间排序"
              :disabled="loading"
              @click="toggleSort"
            >
              <ArrowDownUp :size="14" aria-hidden="true" />
            </button>
            <button class="toolbar-button icon-button" type="button" title="刷新" aria-label="刷新" :disabled="loading" @click="load">
              <RefreshCw :size="14" :class="{ spinning: loading }" aria-hidden="true" />
            </button>
          </div>
        </form>
      </header>
      <p v-if="error" class="statement-error" role="alert">{{ error }}</p>

      <SupplierReconciliationPanel
        v-if="showingReconciliation"
        class="statement-reconciliation"
        :supplier-id="targetId"
        :store-id="storeId"
        @updated="load"
      />
      <template v-else>
        <div class="table-scroll" role="region" aria-label="账务明细表格" tabindex="0" :aria-busy="loading">
          <table
            v-table-layout="{
              storageKey: type === 'payable' ? 'finance-debt-details-payable' : 'finance-debt-details-receivable-compact',
              resizeMode: 'fit',
              minWidth: 48
            }"
            class="records-table statement-table"
          >
            <colgroup>
              <col
                v-for="column in columns"
                :key="column.key"
                :data-column-key="column.key"
                :data-min-width="column.minWidth"
                :data-resizable="column.resizable"
                :style="{ width: column.width + 'px' }"
              >
            </colgroup>
            <thead>
              <tr>
                <th
                  v-for="column in columns"
                  :key="column.key"
                  scope="col"
                  :class="{ 'money-column': column.amount, 'balance-cell': column.balance }"
                  :data-column-key="column.key"
                  :data-resizable="column.resizable"
                >{{ column.label }}</th>
              </tr>
            </thead>
            <tbody>
              <template v-if="loading">
                <tr v-for="index in 4" :key="index" class="skeleton-row" aria-hidden="true">
                  <td v-for="column in columns" :key="column.key"><span></span></td>
                </tr>
              </template>
              <tr v-else-if="!visibleRecords.length">
                <td :colspan="columns.length" class="statement-empty">本期暂无账务流水</td>
              </tr>
              <template v-else-if="type === 'payable'">
                <tr v-for="row in visibleRecords" :key="row.id">
                  <td><span class="business-date">{{ date(row.businessDate) }}</span><small>{{ row.createdBy || '—' }}</small></td>
                  <td>
                    <button v-if="canOpenSource(row)" class="statement-link" type="button" @click="openSource(row)">{{ row.documentNo || '—' }}</button>
                    <strong v-else>{{ row.documentNo || '—' }}</strong>
                  </td>
                  <td>{{ supplierBusinessLabels[row.businessType] || row.businessType }}</td>
                  <td>{{ row.productName || row.remark || '—' }}</td>
                  <td class="money-cell" :class="amountTone(row.amountExcludingTax)">{{ statementMoney(row.amountExcludingTax) }}</td>
                  <td class="money-cell" :class="amountTone(row.taxAmount)">{{ statementMoney(row.taxAmount) }}</td>
                  <td class="money-cell" :class="changeTone(row.payableChange)">{{ statementMoney(row.payableChange) }}</td>
                  <td class="money-cell" :class="amountTone(row.prepaymentChange)">{{ statementMoney(row.prepaymentChange) }}</td>
                  <td class="money-cell" :class="amountTone(row.creditChange)">{{ statementMoney(row.creditChange) }}</td>
                  <td class="money-cell balance-cell" :class="amountTone(row.balances?.payable, 'debt-amount')">{{ statementMoney(row.balances?.payable) }}</td>
                  <td>
                    <span class="statement-badge">{{ invoiceLabels[row.invoiceStatus] || '—' }}</span>
                    <small v-if="row.billedAmount != null" :class="amountTone(row.billedAmount)">{{ statementMoney(row.billedAmount) }}</small>
                  </td>
                  <td><span class="statement-badge">{{ transactionLabels[row.status] || row.status }}</span></td>
                  <td>
                    <button
                      v-if="row.status === 'audited' && row.sourceType === 'stock_inbound' && !row.lockedAt && !row.invoiceManaged && user.hasPerm('admin.purchase.invoice_status.edit')"
                      class="statement-link"
                      type="button"
                      @click="invoiceError = ''; invoice = { ...row }"
                    >开票状态</button>
                  </td>
                </tr>
              </template>
              <template v-else>
                <tr
                  v-for="line in customerTableRows"
                  :key="line.key"
                  :class="{ expandable: line.canExpand, 'product-row': line.isProductDetail }"
                  :tabindex="line.canExpand ? 0 : undefined"
                  :aria-expanded="line.canExpand ? line.expanded : undefined"
                  @click="line.canExpand && toggleRow(line.row)"
                  @keydown.enter="line.canExpand && toggleRow(line.row)"
                >
                  <td class="sequence-cell">{{ line.sequence }}</td>
                  <td class="business-date">{{ date(line.row.businessDate) }}</td>
                  <td><strong>{{ line.row.docNumber || '—' }}</strong></td>
                  <td>{{ line.isProductDetail ? '' : customerTypeLabels[line.row.businessType] || line.row.businessType }}</td>
                  <td>{{ receiverName(line.row) }}</td>
                  <td>{{ receiverAddress(line.row) }}</td>
                  <td :title="line.productTitle">
                    {{ line.product?.name || '—' }}
                    <span v-if="line.canExpand" class="statement-badge product-count">+{{ line.row.products.length - 1 }}</span>
                  </td>
                  <td class="money-cell">{{ tableQuantity(line.product?.quantity) }}</td>
                  <td>{{ line.product?.unit || '—' }}</td>
                  <td class="money-cell" :class="amountTone(line.product?.price)">{{ statementMoney(line.product?.price) }}</td>
                  <td class="money-cell" :class="amountTone(line.orderAmount)">{{ statementMoney(line.orderAmount) }}</td>
                  <td class="money-cell" :class="amountTone(line.paidAmount, 'recovered-amount')">{{ line.isProductDetail ? '' : statementMoney(line.paidAmount) }}</td>
                  <td class="money-cell" :class="changeTone(line.debtAmount)">{{ statementMoney(line.debtAmount) }}</td>
                  <td class="money-cell balance-cell" :class="amountTone(line.currentDebt, 'debt-amount')">{{ statementMoney(line.currentDebt) }}</td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>

        <footer class="table-footer">
          <span>共 <strong>{{ recordTotal }}</strong> 条账务明细 <span v-if="!loading && visibleRecords.length" class="page-size-note">（本页 {{ visibleRecords.length }} 条）</span></span>
          <div class="pagination">
            <select v-model.number="pageSize" aria-label="每页显示数量" @change="search">
              <option :value="10">10 条/页</option>
              <option :value="20">20 条/页</option>
              <option :value="50">50 条/页</option>
            </select>
            <button type="button" title="上一页" aria-label="上一页" :disabled="page <= 1 || loading" @click="changePage(-1)">
              <ChevronLeft :size="14" aria-hidden="true" />
            </button>
            <span class="statement-page-number" aria-current="page">{{ page }} / {{ totalPages }}</span>
            <button type="button" title="下一页" aria-label="下一页" :disabled="page >= totalPages || loading" @click="changePage(1)">
              <ChevronRight :size="14" aria-hidden="true" />
            </button>
          </div>
        </footer>
      </template>
    </section>

    <CustomModal :visible="Boolean(invoice)" title="维护基础开票状态" message="" :confirm-disabled="invoiceSaving" @confirm="saveInvoice" @cancel="invoice = null">
      <template #content>
        <div v-if="invoice" class="invoice-form">
          <label>开票状态<select v-model="invoice.invoiceStatus"><option v-for="(label, key) in invoiceLabels" :key="key" :value="key">{{ label }}</option></select></label>
          <label>已开票金额<input v-model.number="invoice.billedAmount" type="number" min="0" step="0.01" /></label>
          <label>开票备注<textarea v-model="invoice.invoiceRemark" maxlength="500" /></label>
          <p v-if="invoiceError" class="statement-error">{{ invoiceError }}</p>
        </div>
      </template>
    </CustomModal>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowDownUp, ArrowLeft, ChevronLeft, ChevronRight, Download, Printer, RefreshCw, Search } from '@lucide/vue'
import * as XLSX from 'xlsx'
import request from '@/api/request'
import CustomModal from '@/components/CustomModal.vue'
import ExportSettingsDialog from '@/components/common/ExportSettingsDialog.vue'
import { useUserStore } from '@/stores/user'
import { businessLabels as supplierBusinessLabels, formatMoney as formatFinanceMoney, formatTableMoney, invoiceLabels } from '@/utils/supplierFinance'
import { DATA_STYLE, TITLE_STYLE, exportToExcel } from '@/utils/excelExport'
import { exportTemplateWorkbook } from '@/utils/exportTemplateWorkbook'
import SupplierReconciliationPanel from '@/components/admin/finance/SupplierReconciliationPanel.vue'

const props = defineProps({
  type: { type: String, required: true, validator: value => ['receivable', 'payable'].includes(value) },
  targetId: { type: [String, Number], required: true },
  targetName: { type: String, default: '' },
  storeId: { type: [String, Number], default: '' }
})
const router = useRouter()
const user = useUserStore()
const records = ref([])
const statement = ref({})
const loading = ref(false)
const error = ref('')
const page = ref(1)
const pageSize = ref(20)
const sortOrder = ref('desc')
const activeTab = ref('statement')
const expandedRows = reactive({})
let loadToken = 0
const invoice = ref(null)
const invoiceSaving = ref(false)
const invoiceError = ref('')
const statementExportDialogVisible = ref(false)
const statementExportBusy = ref(false)
const reconciliationExportColumns = Object.freeze([
  { key: 'serial', label: '序号' },
  { key: 'date', label: '日期' },
  { key: 'orderNumber', label: '单据编号' },
  { key: 'receiver', label: '收货人' },
  { key: 'address', label: '收货地址' },
  { key: 'goods', label: '商品信息' },
  { key: 'unit', label: '商品单位' },
  { key: 'quantity', label: '数量' },
  { key: 'unitPrice', label: '销售单价' },
  { key: 'amount', label: '销售金额' },
  { key: 'totalAmount', label: '合计金额' },
  { key: 'businessType', label: '业务类型' },
  { key: 'debtChange', label: '本单变动' },
  { key: 'currentDebt', label: '当前欠款' }
])
const filters = reactive({ businessType: '', startDate: '', endDate: '', invoiceStatus: '' })
const customerTypeLabels = { ORDER: '销售订单', RETURN: '退货单', PAYMENT: '收款单', INITIAL: '期初欠款', BALANCE: '储值调整' }
const transactionLabels = { audited: '已入账', reversed: '已冲销', reversal: '冲销流水' }
const typeOptions = computed(() => props.type === 'payable' ? supplierBusinessLabels : customerTypeLabels)
const displayName = computed(() => props.targetName || statement.value.supplier?.name || statement.value.customerName || `${props.type === 'payable' ? '供应商' : '客户'}#${props.targetId}`)
const canExport = computed(() => user.hasPerm(props.type === 'receivable' ? 'admin.finance.customer_statement.export' : 'admin.finance.supplier_statement.export'))
defineExpose({ canExport, exportExcel: openStatementExport })
const canReconcile = computed(() => props.type === 'payable' && user.hasPerm('admin.route.finance.supplier_reconciliations'))
const filteredRecords = computed(() => props.type === 'payable' ? records.value : records.value.filter(row => {
  const businessDate = String(row.businessDate || '').slice(0, 10)
  return (!filters.businessType || row.businessType === filters.businessType)
    && (!filters.startDate || businessDate >= filters.startDate)
    && (!filters.endDate || businessDate <= filters.endDate)
}).slice().sort((left, right) => {
  const result = String(left.businessDate || '').localeCompare(String(right.businessDate || ''))
    || (Number(left.transactionId) || 0) - (Number(right.transactionId) || 0)
    || String(left.id).localeCompare(String(right.id))
  return sortOrder.value === 'asc' ? result : -result
}))
const visibleRecords = computed(() => props.type === 'payable' ? records.value : filteredRecords.value.slice((page.value - 1) * pageSize.value, page.value * pageSize.value))
const recordTotal = computed(() => props.type === 'payable' ? Number(statement.value.total || 0) : filteredRecords.value.length)
const totalPages = computed(() => Math.max(1, Math.ceil(recordTotal.value / pageSize.value)))
const columns = computed(() => props.type === 'payable' ? [
  { key: 'business-date', label: '业务日期', width: 96, minWidth: 84 },
  { key: 'document', label: '单号', width: 126, minWidth: 100 },
  { key: 'business-type', label: '业务类型', width: 112, minWidth: 86 },
  { key: 'summary', label: '商品 / 摘要', width: 144, minWidth: 100 },
  { key: 'amount-excluding-tax', label: '未税金额', width: 94, minWidth: 82, amount: true },
  { key: 'tax', label: '税额', width: 74, minWidth: 64, amount: true },
  { key: 'payable-change', label: '应付变动', width: 92, minWidth: 82, amount: true },
  { key: 'prepayment-change', label: '预付款变动', width: 94, minWidth: 88, amount: true },
  { key: 'credit-change', label: '贷项变动', width: 86, minWidth: 80, amount: true },
  { key: 'payable-balance', label: '应付余额', width: 108, minWidth: 96, amount: true, balance: true },
  { key: 'invoice-status', label: '开票状态', width: 86, minWidth: 79 },
  { key: 'transaction-status', label: '账务状态', width: 80, minWidth: 74 },
  { key: 'actions', label: '操作', width: 76, resizable: false }
] : [
  { key: 'sequence', label: '序号', width: 48, minWidth: 48 },
  { key: 'business-date', label: '业务日期', width: 92, minWidth: 82 },
  { key: 'document', label: '单据编号', width: 128, minWidth: 100 },
  { key: 'business-type', label: '业务类型', width: 86, minWidth: 78 },
  { key: 'receiver-name', label: '收货人', width: 80, minWidth: 70 },
  { key: 'receiver-address', label: '收货地址', width: 132, minWidth: 100 },
  { key: 'products', label: '商品详情', width: 138, minWidth: 100 },
  { key: 'quantity', label: '数量', width: 60, minWidth: 48, amount: true },
  { key: 'unit', label: '单位', width: 54, minWidth: 48 },
  { key: 'unit-price', label: '单价', width: 78, minWidth: 70, amount: true },
  { key: 'original-debt', label: '原单欠款', width: 88, minWidth: 82, amount: true },
  { key: 'paid-amount', label: '部分付款', width: 88, minWidth: 82, amount: true },
  { key: 'debt-amount', label: '应收欠款', width: 88, minWidth: 82, amount: true },
  { key: 'current-debt', label: '当前欠款', width: 108, minWidth: 96, amount: true, balance: true }
])
const showingReconciliation = computed(() => canReconcile.value && activeTab.value === 'reconciliation')
const summary = computed(() => {
  const data = statement.value
  if (props.type === 'payable') {
    const closing = data.closing || {}
    const netSettlement = (Math.round(Number(closing.payable || 0) * 100)
      - Math.round(Number(closing.prepayment || 0) * 100)
      - Math.round(Number(closing.credit || 0) * 100)) / 100
    return {
      balance: data.closing ? netSettlement : undefined,
      terms: [
        { label: '期末应付', value: closing.payable, operator: '=' },
        { label: '期末预付款', value: closing.prepayment, operator: '−' },
        { label: '期末退货贷项', value: closing.credit, operator: '−' }
      ],
      movement: [
        { label: '期末应付', value: closing.payable },
        { label: '期初应付', value: data.opening?.payable, operator: '=' },
        { label: '期间应付变动', value: data.changes?.payable, operator: '+' }
      ]
    }
  }

  const balances = data.summary || {}
  return {
    balance: balances.receivable ?? data.totalReceivable,
    storedBalance: balances.storedBalance ?? data.storedBalance,
    terms: [
      { label: '期初欠款', value: balances.initialDebt, operator: '=' },
      { label: '增加应收', value: balances.receivableIncrease, operator: '+' },
      { label: '收回欠款', value: balances.debtRecovered, operator: '−', tone: 'recovered-amount' },
      { label: '优惠', value: balances.discountAmount, operator: '−', tone: 'discount-amount' }
    ]
  }
})

const customerTableRows = computed(() => visibleRecords.value.flatMap((row, index) => {
  const products = displayProducts(row)
  const expanded = products.length > 1 && Boolean(expandedRows[row.id])
  const productTitle = products.map(product => product.name).join('、')
  const hasOrderAmount = row.businessType === 'ORDER' || row.businessType === 'INITIAL'
  const isBalanceAdjustment = row.businessType === 'BALANCE'
  const paidAmount = isBalanceAdjustment ? row.balanceAmount : Number(row.paidAmount) > 0 ? row.paidAmount : undefined
  return (expanded ? products : [products[0]]).map((product, productIndex) => {
    const isProductDetail = productIndex > 0
    return {
      key: isProductDetail ? `${row.id}-product-${productIndex}` : row.id,
      row,
      product,
      productTitle: isProductDetail ? product?.name : productTitle,
      isProductDetail,
      canExpand: !isProductDetail && products.length > 1,
      expanded,
      sequence: isProductDetail ? '' : (page.value - 1) * pageSize.value + index + 1,
      orderAmount: hasOrderAmount ? (expanded ? originalAmount(product) : row.orderAmount) : undefined,
      paidAmount: isProductDetail ? undefined : paidAmount,
      debtAmount: isBalanceAdjustment ? undefined : expanded ? productDebt(row, product) : row.debtAmount,
      currentDebt: expanded ? productCurrentDebt(row, product) : row.currentDebt
    }
  })
}))

const money = value => `¥${formatFinanceMoney(value)}`
const tableMoney = value => formatTableMoney(value, '¥')
const tableQuantity = value => value == null || Number(value) === 0 ? '-' : value
const date = value => value ? String(value).slice(0, 10) : '-'
const statementMoney = value => value == null || value === '' ? '—' : money(value)

function amountTone(value, tone) {
  const cents = Math.round(Number(value ?? 0) * 100)
  return [tone, {
    'zero-amount': cents === 0,
    'negative-amount': tone === 'debt-amount' && cents < 0
  }]
}

const changeTone = value => amountTone(value, Number(value) < 0 ? 'recovered-amount' : undefined)
const apiParams = extra => ({ ...filters, storeId: props.storeId || undefined, page: page.value, pageSize: pageSize.value, sortOrder: sortOrder.value, ...extra })
function backToList() {
  const listPath = `/admin/finance/${props.type === 'payable' ? 'payables' : 'receivables'}`
  const previous = router.options.history.state.back
  if (typeof previous === 'string') {
    const url = new URL(previous, window.location.origin)
    if (url.pathname === listPath && !url.searchParams.has('statementId') && (url.searchParams.get('storeId') || '') === String(props.storeId || '')) {
      router.back()
      return
    }
  }
  router.replace({ path: listPath, query: props.storeId ? { storeId: props.storeId } : {} })
}
function toggleRow(row) { if (row.products?.length > 1) expandedRows[row.id] = !expandedRows[row.id] }
function displayProducts(row) { return sortOrder.value === 'desc' ? (row.products || []).slice().reverse() : row.products || [] }
function displayText(value) {
  const text = String(value ?? '').trim()
  return text || '-'
}
function receiverName(row) { return displayText(row.receiverName) }
function receiverAddress(row) { return displayText(row.receiverAddress) }
function originalAmount(product) { return Number(product?.price || 0) * Number(product?.quantity ?? 1) }
function productDebt(row, product) {
  if (product?.allocatedDebt != null) return Number(product.allocatedDebt)
  const subtotal = item => Number(item.subtotal ?? originalAmount(item))
  const total = (row.products || []).reduce((sum, item) => sum + subtotal(item), 0)
  return total ? Number(row.debtAmount || 0) * subtotal(product) / total : Number(row.debtAmount || 0) / (row.products?.length || 1)
}
function productCurrentDebt(row, product) {
  const index = row.products?.indexOf(product) ?? -1
  return Number(row.currentDebt || 0) - Number(row.debtAmount || 0)
    + (row.products || []).slice(0, index + 1).reduce((sum, item) => sum + productDebt(row, item), 0)
}

async function load() {
  const token = ++loadToken
  loading.value = true
  error.value = ''
  try {
    if (props.type === 'payable') {
      const result = await request.get(`/suppliers/${props.targetId}/debt-details`, { params: apiParams() })
      if (token !== loadToken) return
      statement.value = result
      records.value = statement.value.items || []
    } else {
      const result = await request.get(`/customers/${props.targetId}/debt-details`, { params: { expandProducts: true } })
      if (token !== loadToken) return
      statement.value = result
      records.value = statement.value.records || []
    }
  } catch (err) {
    if (token !== loadToken) return
    error.value = err.response?.data?.error || err.response?.data?.message || err.message || '加载对账单失败'
    records.value = []
  } finally {
    if (token === loadToken) loading.value = false
  }
}
function search() {
  page.value = 1
  if (filters.startDate && filters.endDate && filters.startDate > filters.endDate) { error.value = '开始日期不能晚于结束日期'; return }
  error.value = ''
  if (props.type === 'payable') load()
}
function changePage(delta) { page.value += delta; if (props.type === 'payable') load() }
function toggleSort() { sortOrder.value = sortOrder.value === 'desc' ? 'asc' : 'desc'; search() }
function resetFilters() {
  Object.assign(filters, { businessType: '', startDate: '', endDate: '', invoiceStatus: '' })
  page.value = 1
  load()
}
const sourcePermissions = { stock_inbound: 'admin.route.purchase.inbound', purchase_return: 'admin.route.purchase.returns', supplier_payment: 'admin.route.finance.supplier_payments', supplier_refund: 'admin.route.finance.supplier_refunds', supplier_balance: 'admin.route.finance.payables' }
function canOpenSource(row) { return Boolean(sourcePermissions[row.sourceType] && user.hasPerm(sourcePermissions[row.sourceType])) }
function openSource(row) {
  if (!canOpenSource(row)) return
  const paths = { stock_inbound: `/admin/purchase/inbound/${row.sourceId}`, purchase_return: `/admin/purchase/returns/${row.sourceId}` }
  if (row.sourceType === 'supplier_payment' || row.sourceType === 'supplier_refund') {
    router.push({ name: 'admin-supplier-payments', query: { tab: row.sourceType === 'supplier_refund' ? 'refund' : undefined, documentId: row.sourceId } })
  } else if (row.sourceType === 'supplier_balance') router.push({ name: 'admin-finance-payables', query: { balanceSupplierId: row.supplierId, storeId: row.storeId } })
  else router.push(paths[row.sourceType])
}
function openStatementExport() {
  if (!canExport.value || loading.value) return
  if (props.type === 'receivable') statementExportDialogVisible.value = true
  else exportStatement()
}
async function exportStatement(settings = {}) {
  if (!canExport.value || loading.value) return
  if (filters.startDate && filters.endDate && filters.startDate > filters.endDate) {
    error.value = '开始日期不能晚于结束日期'
    return
  }
  statementExportBusy.value = true
  try {
    const data = props.type === 'payable'
      ? await request.get(`/suppliers/${props.targetId}/debt-details`, { params: { ...apiParams(), export: '1' } })
      : await request.get(`/customers/${props.targetId}/debt-details`, { params: { expandProducts: true, export: '1' } })
    if (props.type === 'payable') {
      const balanceRow = (label, balance) => ({ 单号: label, 应付余额: balance.payable, 预付款余额: balance.prepayment, 贷项余额: balance.credit })
      const rows = [
        balanceRow('期初余额', data.opening),
        ...data.items.map(row => ({ 业务日期: row.businessDate, 审核时间: row.auditedAt, 单号: row.documentNo, 商品: row.productName, 业务类型: supplierBusinessLabels[row.businessType] || row.businessType, 未税金额: row.amountExcludingTax, 税额: row.taxAmount, 应付变动: row.payableChange, 预付款变动: row.prepaymentChange, 贷项变动: row.creditChange, 应付余额: row.balances.payable, 预付款余额: row.balances.prepayment, 贷项余额: row.balances.credit, 开票状态: invoiceLabels[row.invoiceStatus], 已开票金额: row.billedAmount, 状态: transactionLabels[row.status], 操作人: row.createdBy, 备注: row.invoiceRemark || row.remark })),
        balanceRow('期末余额', data.closing)
      ]
      const workbook = XLSX.utils.book_new()
      XLSX.utils.book_append_sheet(workbook, XLSX.utils.json_to_sheet(rows), '供应商对账')
      XLSX.writeFile(workbook, `${displayName.value}-对账单.xlsx`)
      return
    }
    const exportRecords = filteredRecords.value
    if (!exportRecords.length) {
      error.value = '暂无可导出的对账记录'
      return
    }

    const dates = exportRecords.map(row => date(row.businessDate)).filter(value => value !== '-').sort()
    const startDate = filters.startDate || dates[0] || ''
    const endDate = filters.endDate || dates[dates.length - 1] || ''
    const periodText = startDate && endDate ? `${startDate}至${endDate}` : startDate || endDate || '未设置'
    if (settings.templateId && settings.templateLayout) {
      const groups = exportRecords.map((row, index) => {
        const products = displayProducts(row)
        const items = products.length ? products : [null]
        return {
          rows: items.map((product, productIndex) => ({
            serial: productIndex === 0 ? index + 1 : '',
            date: productIndex === 0 ? date(row.businessDate) : '',
            orderNumber: productIndex === 0 ? String(row.docNumber || '') : '',
            receiver: productIndex === 0 ? receiverName(row) : '',
            address: productIndex === 0 ? receiverAddress(row) : '',
            goods: product?.name || '',
            unit: product?.unit || '',
            quantity: product?.quantity ?? '',
            unitPrice: product?.price ?? '',
            amount: product ? originalAmount(product) : row.debtAmount,
            totalAmount: row.orderAmount ?? row.debtAmount,
            businessType: productIndex === 0 ? customerTypeLabels[row.businessType] || row.businessType : '',
            debtChange: product ? productDebt(row, product) : row.debtAmount,
            currentDebt: product ? productCurrentDebt(row, product) : row.currentDebt
          }))
        }
      })
      exportTemplateWorkbook({
        filename: `${displayName.value.replace(/[\\/:*?"<>|]/g, '_')}-对账单`,
        sheetName: '客户对账单',
        layout: settings.templateLayout,
        title: (settings.templateLayout.title || '对账单').replaceAll('浙江华超新材料有限公司', displayName.value),
        fields: reconciliationExportColumns,
        metadataFields: [
          { key: 'customerName', label: '客户名称', prefix: '客户：' },
          { key: 'dateRange', label: '对账期间', prefix: '日期：' }
        ],
        metadataValues: { customerName: displayName.value, dateRange: periodText },
        groups,
        mergeGroupKeys: ['serial', 'date', 'orderNumber', 'receiver', 'address', 'totalAmount', 'businessType'],
        columnOrder: settings.columnOrder,
        hiddenKeys: settings.hiddenKeys
      })
      error.value = ''
      statementExportDialogVisible.value = false
      return
    }
    const headers = ['序号', '业务日期', '单号', '业务类型', '收货人', '收货地址', '商品', '数量', '单位', '单价', '本单变动', '当前欠款']
    const rows = [
      ['对账单'],
      [`客户名字：${displayName.value}`, '', '', '', `时间日期：${periodText}`],
      headers
    ]
    const merges = [
      { s: { r: 0, c: 0 }, e: { r: 0, c: headers.length - 1 } },
      { s: { r: 1, c: 0 }, e: { r: 1, c: 3 } },
      { s: { r: 1, c: 4 }, e: { r: 1, c: headers.length - 1 } }
    ]
    exportRecords.forEach((row, index) => {
      const products = displayProducts(row)
      const items = products.length ? products : [null]
      const startRow = rows.length
      items.forEach((product, productIndex) => {
        rows.push([
          productIndex === 0 ? index + 1 : '',
          productIndex === 0 ? date(row.businessDate) : '',
          productIndex === 0 ? String(row.docNumber || '') : '',
          productIndex === 0 ? customerTypeLabels[row.businessType] || row.businessType : '',
          productIndex === 0 ? receiverName(row) : '',
          productIndex === 0 ? receiverAddress(row) : '',
          product?.name || '',
          product?.quantity ?? '',
          product?.unit || '',
          product?.price ?? '',
          product ? productDebt(row, product) : row.debtAmount,
          product ? productCurrentDebt(row, product) : row.currentDebt
        ])
      })
      // 商品金额沿用对账明细计算，仅合并共用的单据信息。
      if (items.length > 1) {
        for (let column = 0; column < 6; column += 1) {
          merges.push({ s: { r: startRow, c: column }, e: { r: rows.length - 1, c: column } })
        }
      }
    })
    exportToExcel({
      filename: `${displayName.value.replace(/[\\/:*?"<>|]/g, '_')}-对账单`,
      sheetName: '客户对账单',
      data: rows,
      merges,
      colWidths: [8, 14, 24, 16, 16, 42, 36, 12, 10, 14, 16, 16].map(wch => ({ wch })),
      rowHeights: rows.map((row, index) => ({ hpt: index === 0 ? 36 : index <= 2 ? 28 : 32 })),
      styles: {
        defaultStyle: {
          ...DATA_STYLE,
          alignment: { ...DATA_STYLE.alignment, wrapText: true }
        },
        titleRow: 0,
        titleStyle: TITLE_STYLE,
        headerRow: 2,
        headerStyle: {
          font: { bold: true, sz: 11 },
          fill: { patternType: 'solid', fgColor: { rgb: 'E2E8F0' } }
        }
      }
    })
    error.value = ''
    statementExportDialogVisible.value = false
  } catch (err) { error.value = err.response?.data?.message || err.message }
  finally { statementExportBusy.value = false }
}
async function printStatement() {
  if (!canExport.value) return
  const printWindow = window.open('', '_blank', 'width=1200,height=800')
  if (!printWindow) { error.value = '浏览器拦截了打印窗口，请允许弹窗后重试'; return }
  try {
    if (props.type === 'receivable') {
      await request.get(`/customers/${props.targetId}/debt-details`, { params: { expandProducts: true, export: '1' } })
    }
    const data = props.type === 'payable'
      ? await request.get(`/suppliers/${props.targetId}/debt-details`, { params: { ...apiParams(), export: '1' } })
      : null
    const rows = data?.items || filteredRecords.value
    const escape = value => String(value ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;')
    const headers = props.type === 'payable' ? ['业务日期', '单号', '业务类型', '商品', '应付变动', '预付款变动', '贷项变动', '应付余额'] : ['业务日期', '单号', '业务类型', '商品', '数量', '单位', '单价', '本单变动', '当前欠款']
    const body = rows.flatMap(row => props.type === 'payable' ? [[row.businessDate, row.documentNo, supplierBusinessLabels[row.businessType] || row.businessType, row.productName, tableMoney(row.payableChange), tableMoney(row.prepaymentChange), tableMoney(row.creditChange), tableMoney(row.balances.payable)]] : (displayProducts(row).length ? displayProducts(row) : [null]).map(product => [row.businessDate, row.docNumber, customerTypeLabels[row.businessType] || row.businessType, product?.name, tableQuantity(product?.quantity), product?.unit, product ? tableMoney(product.price) : '', tableMoney(product ? productDebt(row, product) : row.debtAmount), tableMoney(product ? productCurrentDebt(row, product) : row.currentDebt)]))
    printWindow.document.write(`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>${escape(displayName.value)}对账单</title><style>body{font:13px Arial,"Microsoft YaHei";padding:24px;color:#172033}h1{font-size:20px}table{width:100%;border-collapse:collapse}th,td{padding:8px;border:1px solid #cbd5e1;text-align:left}</style></head><body><h1>${escape(displayName.value)} · 对账单</h1>${data ? `<p>期初应付 ${money(data.opening.payable)}　期末应付 ${money(data.closing.payable)}　期末预付款 ${money(data.closing.prepayment)}　期末贷项 ${money(data.closing.credit)}</p>` : ''}<table><thead><tr>${headers.map(label => `<th>${label}</th>`).join('')}</tr></thead><tbody>${body.map(row => `<tr>${row.map(value => `<td>${escape(value)}</td>`).join('')}</tr>`).join('')}</tbody></table><script>window.addEventListener('load',()=>window.print())<\/script></body></html>`)
    printWindow.document.close()
  } catch (err) { printWindow.close(); error.value = err.response?.data?.message || err.message }
}
async function saveInvoice() {
  if (!invoice.value || invoiceSaving.value) return
  invoiceSaving.value = true
  invoiceError.value = ''
  try {
    await request.put(`/supplier-payables/${invoice.value.id}/invoice`, invoice.value)
    invoice.value = null
    await load()
  } catch (err) { invoiceError.value = err.response?.data?.message || err.message }
  finally { invoiceSaving.value = false }
}
watch(totalPages, pages => {
  if (page.value <= pages) return
  page.value = pages
  if (props.type === 'payable') load()
})
watch(() => [props.type, props.targetId, props.storeId], () => { page.value = 1; load() })
onBeforeUnmount(() => { ++loadToken })
onMounted(load)
</script>

<style scoped src="@/assets/styles/finance-ledger.css"></style>

<style scoped>
.statement-header,
.statement-heading,
.statement-actions {
  display: flex;
  align-items: center;
}

.statement-template-selector {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 6px 10px;
  padding: 12px 18px 0;
  color: var(--ledger-secondary);
  font-size: 12px;
}

.statement-template-selector label { font-weight: 600; }

.statement-template-selector select {
  min-width: 0;
  height: 34px;
  padding: 0 8px;
  border: 1px solid var(--ledger-line);
  border-radius: 5px;
  background: #fff;
  color: var(--ledger-text);
  font: inherit;
}

.statement-template-selector small {
  grid-column: 2;
  color: var(--ledger-muted);
  font-size: 11px;
}

.statement-header {
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px 12px;
  margin-bottom: 12px;
}

.statement-heading {
  flex: 1 1 220px;
  min-width: 0;
  gap: 9px;
}

.statement-heading > div { min-width: 0; }

.statement-kind {
  color: var(--ledger-muted);
  font-size: 11px;
}

.statement-heading h2 {
  margin: 0;
  color: var(--ledger-text);
  font-size: 17px;
  font-weight: 700;
  line-height: 1.3;
  overflow-wrap: anywhere;
}

.statement-actions {
  flex-wrap: wrap;
  gap: 6px;
  margin-left: auto;
}

.stored-balance {
  margin-left: auto;
  padding-left: 13px;
  border-left: 1px solid var(--ledger-line);
}

.period-balance {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 9px;
  margin-top: 8px;
  padding: 7px 10px;
  color: var(--ledger-secondary);
  background: var(--ledger-soft);
  border-radius: 6px;
  font-size: 11px;
}

.period-balance strong {
  margin-left: 3px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.period-balance .summary-operator {
  flex-basis: 17px;
  width: 17px;
  height: 17px;
  font-size: 10px;
}

.statement-toolbar,
.statement-filters,
.statement-filter-fields {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px 10px;
}

.statement-toolbar {
  padding: 7px 12px;
  border-bottom: 1px solid var(--ledger-line);
}

.statement-filters {
  max-width: 100%;
  flex: 1 1 640px;
  margin: 0;
}

.statement-filter-fields { flex: 1 1 auto; }

.statement-filter-fields select { max-width: 155px; }

.statement-date-field {
  max-width: 100%;
  flex-wrap: wrap;
}

.statement-date-range {
  display: grid;
  max-width: 100%;
  grid-template-columns: minmax(0, 113px) auto minmax(0, 113px);
  align-items: center;
  gap: 4px;
}

.statement-date-range input { width: 100%; }

.statement-records .table-scroll:focus-visible,
.expandable:focus-visible {
  outline: 2px solid var(--ledger-green);
  outline-offset: -2px;
}

.statement-table td { overflow-wrap: anywhere; }

.statement-table td small {
  display: block;
  margin-top: 3px;
  color: var(--ledger-muted);
  font-size: 10px;
}

.statement-table td small.zero-amount { color: var(--ledger-zero); }

.business-date,
.sequence-cell {
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.sequence-cell { color: var(--ledger-muted); }

.statement-table .balance-cell { background: #f5f8fa; }

.statement-badge {
  display: inline-block;
  padding: 2px 5px;
  color: var(--ledger-secondary);
  background: var(--ledger-track);
  border-radius: 4px;
  font-size: 10px;
  white-space: nowrap;
}

.statement-link {
  padding: 0;
  color: var(--ledger-green);
  background: transparent;
  border: 0;
  cursor: pointer;
  font-weight: 650;
  text-align: left;
  overflow-wrap: anywhere;
}

.statement-link:hover { text-decoration: underline; }

.expandable { cursor: pointer; }

.product-row { background: var(--ledger-soft); }

.product-count {
  margin-left: 4px;
  color: var(--ledger-green);
  background: var(--ledger-green-soft);
}

.statement-table .statement-empty {
  height: 200px;
  color: var(--ledger-muted);
  text-align: center;
}

.statement-error {
  margin: 0;
  padding: 9px 12px;
  color: #b4232f;
  overflow-wrap: anywhere;
}

.statement-page-number {
  min-width: 42px;
  padding: 4px 6px;
  color: var(--ledger-green);
  background: var(--ledger-green-soft);
  border-radius: 5px;
  font-variant-numeric: tabular-nums;
  text-align: center;
}

.statement-reconciliation {
  min-height: 0;
  padding: 0;
  background: var(--ledger-surface);
  font-size: 12px;
}

.statement-reconciliation > :deep(.sf-header),
.statement-reconciliation > :deep(.reconciliation-search-panel),
.statement-reconciliation > :deep(.sf-summary) {
  padding: 7px 12px;
}

.statement-reconciliation > :deep(.reconciliation-search-panel) {
  border-top: 0;
  border-color: var(--ledger-line);
}

.statement-reconciliation :deep(.reconciliation-search-grid) {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
}

.statement-reconciliation :deep(.reconciliation-search-grid .sf-field) {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
}

.statement-reconciliation :deep(.reconciliation-search-grid .sf-field > span) {
  font-size: 11px;
  font-weight: 400;
}

.statement-reconciliation :deep(.reconciliation-search-grid input),
.statement-reconciliation :deep(.reconciliation-search-grid select) {
  width: auto;
}

.statement-reconciliation :deep(.reconciliation-date-range) {
  grid-template-columns: minmax(0, 113px) auto minmax(0, 113px);
}

.statement-reconciliation :deep(.sf-button),
.statement-reconciliation :deep(.reconciliation-search-grid input),
.statement-reconciliation :deep(.reconciliation-search-grid select) {
  height: 29px;
  min-height: 0;
  padding: 0 7px;
  border-radius: 6px;
  font-size: 11px;
}

.statement-reconciliation > :deep(.sf-summary) {
  gap: 12px;
  background: var(--ledger-soft);
  border-color: var(--ledger-line);
  font-size: 11px;
}

.statement-reconciliation > :deep(.sf-summary strong) {
  display: inline;
  margin-left: 5px;
  font-size: 12px;
}

.statement-reconciliation :deep(.reconciliation-table th),
.statement-reconciliation :deep(.reconciliation-table td) {
  padding: 6px 10px;
  border: 0;
  border-bottom: 1px solid var(--ledger-row-line);
}

.statement-reconciliation :deep(.reconciliation-table th) {
  height: 33px;
  background: var(--ledger-soft);
  font-size: 11px;
}

.statement-reconciliation :deep(.reconciliation-table .sf-number) { text-align: right; }

.invoice-form {
  display: grid;
  gap: 12px;
  text-align: left;
}

.invoice-form label { display: grid; gap: 6px; }

.invoice-form input,
.invoice-form select,
.invoice-form textarea {
  width: 100%;
  padding: 8px;
  border: 1px solid #cbd5e1;
  border-radius: 5px;
  font: inherit;
}

@container (max-width: 710px) {
  .stored-balance {
    display: flex;
    grid-column: 1 / -1;
    align-items: center;
    justify-content: space-between;
    margin-left: 0;
    padding: 8px 0 0;
    border-top: 1px solid var(--ledger-line);
    border-left: 0;
  }
}

@container (max-width: 540px) {
  .statement-heading h2 { font-size: 15px; }
  .statement-toolbar { padding-inline: 10px; }
  .statement-filter-fields { flex-basis: 100%; }
  .statement-date-field { flex-basis: 100%; }
  .statement-actions .toolbar-button { min-height: 30px; }
  .pagination select, .pagination button { height: 29px; }
}
</style>
