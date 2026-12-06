<template>
  <div class="receivables-page">
    <nav v-if="payableMode && canReconcile" class="finance-tabs" aria-label="供应商账务视图">
      <button v-if="canReadBalances" :class="{ active: !reconciliationTab }" @click="setTab('')">应付欠款</button>
      <button :class="{ active: reconciliationTab }" @click="setTab('reconciliation')">正式对账</button>
    </nav>
    <SupplierReconciliationPanel v-if="reconciliationTab && canReconcile" />
    <template v-else-if="canReadBalances">
    <section class="summary-panel" :aria-label="`${debtLabel}汇总`">
      <div class="summary-formula" aria-live="polite">
        <div class="summary-item summary-item-result">
          <span>{{ payableMode ? '净结算额' : debtLabel }} <small>（{{ summaryScope === 'global' ? '当前总余额' : '筛选余额' }}）</small></span>
          <strong :class="moneyClasses(summaryBalance, 'debt-amount')">{{ summaryValue(summaryBalance) }}</strong>
        </div>
        <div v-for="term in formulaTerms" :key="term.key" class="summary-term">
          <span class="summary-operator">{{ term.operator }}</span>
          <div class="summary-item" :title="term.title">
            <span>{{ term.label }}</span>
            <strong :class="moneyClasses(summaryTotals?.[term.key], term.tone)">{{ summaryValue(summaryTotals?.[term.key]) }}</strong>
          </div>
        </div>
      </div>
      <div class="segmented-control summary-scope" role="group" aria-label="汇总范围">
        <button
          v-for="scope in summaryScopes"
          :key="scope.value"
          class="segment-button"
          type="button"
          :aria-pressed="summaryScope === scope.value"
          @click="summaryScope = scope.value"
        >{{ scope.label }}</button>
      </div>
    </section>

    <section class="records-panel">
      <header class="records-toolbar">
        <div class="filter-sliders">
          <div class="segmented-control store-filter-slider" role="group" aria-label="门店筛选">
            <button
              v-for="option in storeOptions"
              :key="option.id ?? 'all'"
              class="segment-button"
              type="button"
              :aria-pressed="selectedStoreId === option.id"
              @click="setStore(option.id)"
            >
              {{ option.name }}
              <span class="count-badge">{{ option.count }}</span>
            </button>
          </div>

          <div class="segmented-control" role="group" aria-label="欠款状态筛选">
            <button
              v-for="option in debtStatusOptions"
              :key="option.value"
              class="segment-button"
              type="button"
              :aria-pressed="filters.debtStatus === option.value"
              @click="filters.debtStatus = option.value"
            >
              {{ option.label }}
              <span class="count-badge">{{ option.count }}</span>
            </button>
          </div>
        </div>

        <form class="toolbar-search" role="search" :aria-label="`${debtLabel}搜索`" @submit.prevent>
          <label class="keyword-field">
            <Search :size="14" aria-hidden="true" />
            <input
              v-model.trim="filters.keyword"
              type="search"
              :aria-label="`搜索${partyLabel}ID、名称、联系人或电话`"
              :placeholder="`搜索${partyLabel}ID、名称、联系人或电话`"
            />
          </label>
          <button class="toolbar-button" type="button" @click="handleReset">重置</button>
          <button
            class="toolbar-button icon-button"
            type="button"
            :aria-label="`刷新${debtLabel}`"
            :title="`刷新${debtLabel}`"
            :disabled="loading"
            @click="loadReceivables()"
          >
            <RefreshCw :size="14" :class="{ spinning: loading }" aria-hidden="true" />
          </button>
        </form>
        <div v-if="payableMode" class="payable-filters">
          <label class="toolbar-field">
            <span>截止日期</span>
            <input v-model="filters.asOf" type="date" @change="applyBalanceFilters" />
          </label>
          <label class="toolbar-field">
            <span>账龄</span>
            <select v-model="filters.aging" @change="applyBalanceFilters">
              <option value="">全部</option>
              <option value="0-30">0–30 天</option>
              <option value="31-60">31–60 天</option>
              <option value="61-90">61–90 天</option>
              <option value="90+">90 天以上</option>
            </select>
          </label>
          <button v-if="user.hasPerm('admin.finance.payable.initial')" class="toolbar-button" type="button" @click="openInitial">
            <Plus :size="14" aria-hidden="true" />录入期初
          </button>
        </div>
      </header>
      <p v-if="error" class="finance-error" role="alert">{{ error }}</p>

      <div class="table-scroll" :aria-busy="loading">
        <table
          v-table-layout="{
            storageKey: payableMode ? 'finance-payables-compact' : 'finance-receivables-compact',
            resizeMode: 'fit',
            minWidth: 64
          }"
          class="records-table"
          :class="{ 'is-payable': payableMode }"
        >
          <colgroup>
            <col class="party-column" data-column-key="party-name" data-min-width="125">
            <col class="contact-column" data-column-key="contact" data-min-width="94">
            <col
              v-for="column in amountColumns"
              :key="column.key"
              :data-column-key="column.key"
              :class="{ 'discount-column': column.key === 'discountAmount', 'balance-column': column.tone === 'debt-amount' }"
              :data-min-width="column.key === 'discountAmount' ? 64 : 86"
            >
            <col class="actions-column" data-column-key="actions" data-resizable="false">
          </colgroup>
          <thead>
            <tr>
              <th scope="col" data-column-key="party-name">{{ partyLabel }}</th>
              <th scope="col" data-column-key="contact">联系方式</th>
              <th
                v-for="column in amountColumns"
                :key="column.key"
                scope="col"
                class="money-column"
                :class="{ 'balance-cell': column.tone === 'debt-amount' }"
                :data-column-key="column.key"
              >{{ column.label }}</th>
              <th scope="col" class="operation-column" data-column-key="actions" data-resizable="false">操作</th>
            </tr>
          </thead>
          <tbody>
            <template v-if="loading">
              <tr v-for="index in 5" :key="`loading-${index}`" class="skeleton-row">
                <td v-for="cell in amountColumns.length + 3" :key="cell"><span></span></td>
              </tr>
            </template>

            <tr v-else-if="pagedReceivables.length === 0">
              <td :colspan="amountColumns.length + 3" class="empty-cell">
                <div class="empty-mark" aria-hidden="true">
                  <svg viewBox="0 0 24 24">
                    <path d="M4 6h16v14H4z"></path>
                    <path d="M8 3h8v3H8z"></path>
                    <path d="M8 11h8M8 15h5"></path>
                  </svg>
                </div>
                <strong>没有符合条件的{{ debtLabel }}记录</strong>
                <span>调整筛选条件后重新查询</span>
              </td>
            </tr>

            <template v-else>
              <tr v-for="item in pagedReceivables" :key="item.partyId">
                <td class="party-cell">
                  <strong class="party-name">{{ item.partyName || '—' }}</strong>
                  <div class="party-meta">
                    <span class="party-badge">#{{ item.partyId }}</span>
                    <span v-if="partyStoreName(item)" class="party-badge store-badge">{{ partyStoreName(item) }}</span>
                  </div>
                </td>
                <td class="contact-cell">
                  <span>{{ item.contactPerson || '—' }}</span>
                  <span v-if="item.phone" class="contact-phone">{{ item.phone }}</span>
                </td>
                <td v-for="column in amountColumns" :key="column.key" class="money-cell" :class="moneyClasses(item[column.key], column.tone)">
                  {{ formatMoney(item[column.key]) }}
                </td>
                <td class="operation-column">
                  <div class="row-actions">
                    <button
                      v-if="canPayment"
                      class="action-button action-button-primary"
                      type="button"
                      @click="createPayment(item)"
                    >
                      {{ payableMode ? '付款' : '收款' }}
                    </button>
                    <button
                      v-if="canStatement"
                      class="action-button"
                      type="button"
                      title="欠款详情"
                      @click="viewDebtDetails(item)"
                    >
                      详情
                    </button>
                    <button v-if="payableMode" class="action-button balance-button" type="button" title="预付款、贷项核销及记录" aria-label="预付款、贷项核销及记录" @click="balanceSupplier = item"><WalletCards :size="14" /></button>
                  </div>
                </td>
              </tr>
            </template>
          </tbody>
          <tfoot v-if="!loading && filteredReceivables.length > 0">
            <tr>
              <th colspan="2" scope="row" class="total-label">本页合计</th>
              <td v-for="column in amountColumns" :key="column.key" class="money-cell" :class="moneyClasses(pageTotals[column.key], column.tone)">
                {{ formatMoney(pageTotals[column.key]) }}
              </td>
              <td></td>
            </tr>
          </tfoot>
        </table>
      </div>

      <footer class="table-footer">
        <span>
          共 <strong>{{ filteredReceivables.length }}</strong> 条{{ partyLabel }}{{ debtLabel }}记录
          <span v-if="!loading && filteredReceivables.length" class="page-size-note">（本页 {{ pagedReceivables.length }} 条）</span>
        </span>
        <div class="pagination">
          <select v-model.number="pageSize" aria-label="每页显示数量" @change="currentPage = 1">
            <option :value="10">10 条/页</option>
            <option :value="20">20 条/页</option>
            <option :value="50">50 条/页</option>
          </select>
          <button
            type="button"
            title="上一页"
            :disabled="currentPage <= 1"
            @click="currentPage -= 1"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24">
              <path d="m15 18-6-6 6-6"></path>
            </svg>
          </button>
          <button
            v-for="page in visiblePages"
            :key="page"
            class="page-button"
            type="button"
            :aria-label="`第 ${page} 页`"
            :aria-current="page === currentPage ? 'page' : undefined"
            @click="currentPage = page"
          >{{ page }}</button>
          <button
            type="button"
            title="下一页"
            :disabled="currentPage >= totalPages"
            @click="currentPage += 1"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24">
              <path d="m9 18 6-6-6-6"></path>
            </svg>
          </button>
        </div>
      </footer>
    </section>
    </template>
    <p v-else class="finance-error" role="alert">没有查看应付欠款的权限</p>
    <SupplierBalanceDialog v-if="balanceSupplier" :supplier="balanceSupplier" :stores="stores" :default-store="selectedStoreId || route.query.storeId || ''" @close="closeBalance" @updated="loadReceivables" />
    <Teleport to="body">
      <div v-if="initialOpen" class="sf-modal-layer" @click.self="!saving && (initialOpen = false)">
        <form class="supplier-finance-dialog initial-dialog" role="dialog" aria-modal="true" aria-label="供应商期初余额" @submit.prevent="saveInitial">
          <header class="sf-header"><h2>录入供应商期初余额</h2><button type="button" class="sf-button icon" title="关闭" :disabled="saving" @click="initialOpen = false"><X :size="18" /></button></header>
          <div class="sf-dialog-body">
            <p v-if="initialError" class="sf-error" role="alert">{{ initialError }}</p>
            <div class="sf-form-grid">
              <label class="sf-field">门店<select v-model="initial.storeId" required @change="initial.supplierId = ''"><option value="">请选择</option><option v-for="store in stores" :key="store.id" :value="store.id">{{ store.name }}</option></select></label>
              <label class="sf-field">供应商<select v-model="initial.supplierId" required><option value="">请选择</option><option v-for="row in initialSuppliers" :key="row.id" :value="row.id">{{ row.supplierName }}</option></select></label>
              <label class="sf-field">业务日期<input v-model="initial.businessDate" type="date" required /></label>
              <label v-for="field in initialFields" :key="field.key" class="sf-field">{{ field.label }}<input v-model.number="initial[field.key]" type="number" min="0" step="0.01" required /></label>
              <label class="sf-field wide">备注<textarea v-model="initial.remark" maxlength="500" /></label>
            </div>
          </div>
          <footer class="sf-footer"><span /><button class="sf-button primary" :disabled="saving"><Check :size="16" />{{ saving ? '保存中...' : '确认录入' }}</button></footer>
        </form>
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Check, Plus, RefreshCw, Search, WalletCards, X } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { localDate } from '@/composables/documents/documentModels'
import { operationKey } from '@/utils/supplierFinance'
import SupplierBalanceDialog from '@/components/admin/purchase/SupplierBalanceDialog.vue'
import SupplierReconciliationPanel from '@/components/admin/finance/SupplierReconciliationPanel.vue'
import '@/assets/styles/supplier-finance.css'

const props = defineProps({ mode: { type: String, default: 'receivable', validator: value => ['receivable', 'payable'].includes(value) } })
const router = useRouter()
const route = useRoute()
const user = useUserStore()
const payableMode = computed(() => props.mode === 'payable')
const partyLabel = computed(() => payableMode.value ? '供应商' : '客户')
const debtLabel = computed(() => payableMode.value ? '应付欠款' : '应收欠款')
const canReadBalances = computed(() => !payableMode.value || user.hasPerm('admin.route.finance.payables'))
const canReconcile = computed(() => payableMode.value && user.hasPerm('admin.route.finance.supplier_reconciliations'))
const canStatement = computed(() => !payableMode.value || user.hasPerm('admin.finance.supplier_statement.read'))
const canPayment = computed(() => user.hasPerm(payableMode.value ? 'admin.route.finance.supplier_payments' : 'admin.route.finance.payment_history'))
const reconciliationTab = computed(() => payableMode.value && route.query.tab === 'reconciliation')
const balanceSupplier = ref(null)
const suppliers = ref([])
const error = ref('')
const initialOpen = ref(false)
const initialError = ref('')
const saving = ref(false)
const initial = reactive({})
const initialFields = [{ key: 'payableAmount', label: '期初应付' }, { key: 'prepaymentAmount', label: '期初预付款' }, { key: 'creditAmount', label: '期初贷项' }]
const initialSuppliers = computed(() => suppliers.value.filter(row => !row.storeId || Number(row.storeId) === Number(initial.storeId)))
const amountColumns = computed(() => payableMode.value ? [
  { key: 'confirmedPayable', label: '已确认应付' },
  { key: 'allocatedAmount', label: '已核销', tone: 'recovered-amount' },
  { key: 'prepaymentBalance', label: '预付款' },
  { key: 'creditBalance', label: '退货贷项' },
  { key: 'netSettlement', label: '净结算额' },
  { key: 'payableBalance', label: '应付欠款', tone: 'debt-amount' }
] : [
  { key: 'initialDebt', label: '期初欠款' },
  { key: 'receivableIncrease', label: '增加应收' },
  { key: 'debtRecovered', label: '收回欠款', tone: 'recovered-amount' },
  { key: 'discountAmount', label: '优惠', tone: 'discount-amount' },
  { key: 'receivable', label: '应收欠款', tone: 'debt-amount' }
])

const formulaTerms = computed(() => payableMode.value ? [
  { key: 'payableBeforeAllocation', label: '核销前应付', operator: '=', title: '应付欠款与已核销金额之和' },
  { key: 'allocatedAmount', label: '已核销', operator: '−', tone: 'recovered-amount' },
  { key: 'prepaymentBalance', label: '预付款', operator: '−' },
  { key: 'creditBalance', label: '退货贷项', operator: '−' }
] : [
  { key: 'initialDebt', label: '期初欠款', operator: '=' },
  { key: 'receivableIncrease', label: '增加应收欠款', operator: '+' },
  { key: 'debtRecovered', label: '收回欠款', operator: '−', tone: 'recovered-amount' },
  { key: 'discountAmount', label: '优惠', operator: '−', tone: 'discount-amount' }
])

const summaryScopes = [
  { value: 'global', label: '全局汇总' },
  { value: 'filtered', label: '当前筛选小计' }
]
const summaryScope = ref('global')
const allReceivables = ref(null)
const scopedPayables = ref(null)
const stores = ref([])
const selectedStoreId = ref(null)
const loading = ref(false)
const storesLoaded = ref(false)
let loadRequestToken = 0
const currentPage = ref(1)
const pageSize = ref(20)
const filters = reactive({
  keyword: '',
  debtStatus: '',
  asOf: '',
  aging: ''
})

const storeNames = computed(() => new Map(stores.value.map(store => [Number(store.id), store.name])))
const partyStoreName = item => item.storeName || storeNames.value.get(Number(item.storeId))
const storeOptions = computed(() => {
  const counts = new Map()
  let sharedSupplierCount = 0
  for (const row of allReceivables.value ?? []) {
    if (payableMode.value && row.storeId == null) {
      sharedSupplierCount += 1
      continue
    }
    const id = Number(row.storeId)
    counts.set(id, (counts.get(id) ?? 0) + 1)
  }
  return [
    { id: null, name: '全部门店', count: allReceivables.value?.length ?? '—' },
    ...stores.value.filter(store => store.status !== 'inactive').map(store => ({
      id: Number(store.id),
      name: store.name,
      count: allReceivables.value ? (counts.get(Number(store.id)) ?? 0) + sharedSupplierCount : '—'
    }))
  ]
})

// Shared suppliers can have transactions in different stores, so payables must be scoped on the server.
const usesScopedPayables = computed(() => payableMode.value && Boolean(selectedStoreId.value || filters.asOf || filters.aging))
const currentBalances = computed(() => usesScopedPayables.value ? scopedPayables.value : allReceivables.value)
const storeReceivables = computed(() => {
  const rows = currentBalances.value ?? []
  if (payableMode.value || selectedStoreId.value === null) return rows
  return rows.filter(row => Number(row.storeId) === selectedStoreId.value)
})

const keywordReceivables = computed(() => {
  const keyword = filters.keyword.toLowerCase()
  if (!keyword) return storeReceivables.value
  return storeReceivables.value.filter(item =>
    [item.partyId, item.partyCode, item.partyName, item.contactPerson, item.phone]
      .join(' ').toLowerCase().includes(keyword)
  )
})

const filteredReceivables = computed(() => {
  const rows = keywordReceivables.value
  if (filters.debtStatus === 'outstanding') return rows.filter(item => Number(item.receivable) > 0)
  if (filters.debtStatus === 'settled') return rows.filter(item => Number(item.receivable) <= 0)
  return rows
})

const debtStatusOptions = computed(() => {
  const total = keywordReceivables.value.length
  const outstanding = keywordReceivables.value.filter(item => Number(item.receivable) > 0).length
  const loaded = currentBalances.value !== null
  return [
    { value: '', label: '全部', count: loaded ? total : '—' },
    { value: 'outstanding', label: '有欠款', count: loaded ? outstanding : '—' },
    { value: 'settled', label: '无欠款', count: loaded ? total - outstanding : '—' }
  ]
})

const totalPages = computed(() =>
  Math.max(1, Math.ceil(filteredReceivables.value.length / pageSize.value))
)

const visiblePages = computed(() => {
  const start = Math.max(1, Math.min(currentPage.value - 1, totalPages.value - 2))
  return Array.from({ length: Math.min(3, totalPages.value) }, (_, index) => start + index)
})

const pagedReceivables = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  return filteredReceivables.value.slice(start, start + pageSize.value)
})

const toCents = value => Math.round((Number(value) || 0) * 100)
const sumAmounts = (rows, key) => rows.reduce((sum, row) => sum + toCents(row[key]), 0)
const pageTotals = computed(() => Object.fromEntries(amountColumns.value.map(({ key }) => [
  key, sumAmounts(pagedReceivables.value, key) / 100
])))
const summaryResultKey = computed(() => payableMode.value ? 'netSettlement' : 'receivable')
const summaryTotals = computed(() => {
  const isGlobal = summaryScope.value === 'global'
  if ((isGlobal ? allReceivables.value : currentBalances.value) === null) return null
  const rows = isGlobal ? allReceivables.value : filteredReceivables.value
  const keys = [summaryResultKey.value, ...formulaTerms.value.map(term => term.key)]
  return Object.fromEntries(keys.map(key => {
    const cents = key === 'payableBeforeAllocation'
      ? sumAmounts(rows, 'payableBalance') + sumAmounts(rows, 'allocatedAmount')
      : sumAmounts(rows, key)
    return [key, cents / 100]
  }))
})
const summaryBalance = computed(() => summaryTotals.value?.[summaryResultKey.value])
const moneyFormatter = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const formatMoney = value => `¥${moneyFormatter.format((toCents(value) || 0) / 100)}`
const summaryValue = value => value == null ? '—' : formatMoney(value)
const moneyClasses = (value, tone) => [tone, {
  'zero-amount': toCents(value) === 0,
  'negative-amount': tone === 'debt-amount' && toCents(value) < 0
}]

const requestBalances = async (isPayable, params) => {
  const response = await request({
    url: isPayable ? '/suppliers/payables' : '/customers/receivables',
    method: 'GET',
    params
  })
  const items = isPayable ? response : response?.items
  return (Array.isArray(items) ? items : []).map(row => ({
    ...row,
    partyId: isPayable ? row.supplierId : row.customerId,
    partyCode: isPayable ? row.supplierCode : row.customerCode,
    partyName: isPayable ? row.supplierName : row.customerName,
    receivable: isPayable ? row.payableBalance : row.receivable
  }))
}

let refreshingGlobal = false
const loadReceivables = async ({ refreshGlobal = true } = {}) => {
  const requestToken = ++loadRequestToken
  const isPayable = payableMode.value
  refreshingGlobal = refreshGlobal || refreshingGlobal || allReceivables.value === null
  loading.value = true
  error.value = ''
  try {
    if (!canReadBalances.value) return
    const [globalResult, scopedResult, storeResult] = await Promise.allSettled([
      refreshingGlobal ? requestBalances(isPayable) : null,
      usesScopedPayables.value ? requestBalances(true, {
        storeId: selectedStoreId.value ?? undefined,
        asOf: filters.asOf || undefined,
        aging: filters.aging || undefined
      }) : null,
      storesLoaded.value ? null : request({ url: isPayable ? '/supplier-finance/options' : '/stores', method: 'GET' })
    ])

    if (requestToken !== loadRequestToken) return
    if (storeResult.status === 'fulfilled' && storeResult.value) {
      stores.value = isPayable ? storeResult.value.stores || [] : storeResult.value
      suppliers.value = isPayable ? storeResult.value.suppliers || [] : []
      storesLoaded.value = true
    }
    if (globalResult.status === 'rejected') allReceivables.value = null
    else if (globalResult.value) allReceivables.value = globalResult.value

    scopedPayables.value = scopedResult.status === 'fulfilled' ? scopedResult.value : null
    const failed = [scopedResult, globalResult, storeResult].find(result => result.status === 'rejected')
    if (failed) throw failed.reason
  } catch (err) {
    if (requestToken !== loadRequestToken) return
    showError(err, `加载${debtLabel.value}失败，请稍后重试`)
  } finally {
    if (requestToken === loadRequestToken) {
      loading.value = false
      refreshingGlobal = false
    }
  }
}

const applyBalanceFilters = () => {
  currentPage.value = 1
  scopedPayables.value = null
  loadReceivables({ refreshGlobal: false })
}

const handleReset = () => {
  Object.assign(filters, { keyword: '', debtStatus: '', asOf: '', aging: '' })
  selectedStoreId.value = null
  currentPage.value = 1
  if (payableMode.value || !allReceivables.value) applyBalanceFilters()
}

const setStore = storeId => {
  if (selectedStoreId.value === storeId) return
  selectedStoreId.value = storeId
  currentPage.value = 1
  if (payableMode.value) applyBalanceFilters()
}

const viewDebtDetails = item => router.push({
  name: 'admin-finance-debt-details',
  params: { type: props.mode, targetId: item.partyId },
  query: { name: item.partyName, storeId: selectedStoreId.value ?? undefined }
})
const showError = (err, fallback) => { error.value = err?.response?.data?.error || err?.response?.data?.message || err?.message || fallback }
const createPayment = item => router.push({
  name: payableMode.value ? 'admin-supplier-payments' : 'admin-finance-payment-history',
  query: { create: '1', [payableMode.value ? 'supplierId' : 'customerId']: item.partyId, storeId: selectedStoreId.value || item.storeId || undefined }
})
function clearQuery(keys) {
  const query = { ...route.query }
  keys.forEach(key => delete query[key])
  router.replace({ query })
}
function closeBalance() { balanceSupplier.value = null; if (route.query.balanceSupplierId) clearQuery(['balanceSupplierId']) }
function setTab(tab) { router.replace({ query: { ...route.query, tab: tab || undefined } }) }
function openInitial() {
  Object.assign(initial, { supplierId: '', storeId: selectedStoreId.value || '', businessDate: localDate(), payableAmount: 0, prepaymentAmount: 0, creditAmount: 0, remark: '', idempotencyKey: operationKey() })
  initialError.value = ''
  initialOpen.value = true
}
async function saveInitial() {
  saving.value = true
  initialError.value = ''
  try { await request.post(`/suppliers/${initial.supplierId}/initial-balances`, initial); initialOpen.value = false; await loadReceivables() }
  catch (err) { initialError.value = err?.response?.data?.message || err.message }
  finally { saving.value = false }
}
function openQueryDialog() {
  if (route.query.balanceSupplierId && payableMode.value && canReadBalances.value) {
    balanceSupplier.value = storeReceivables.value.find(row => row.supplierId === Number(route.query.balanceSupplierId)) || null
  }
}

const readStoreQuery = () => {
  const id = Number(route.query.storeId)
  return Number.isSafeInteger(id) && id > 0 ? id : null
}

watch([() => filters.keyword, () => filters.debtStatus], () => { currentPage.value = 1 })
watch(totalPages, pages => {
  if (currentPage.value > pages) currentPage.value = pages
})

watch(() => props.mode, async () => {
  balanceSupplier.value = null
  initialOpen.value = false
  storesLoaded.value = false
  stores.value = []
  suppliers.value = []
  allReceivables.value = null
  scopedPayables.value = null
  summaryScope.value = 'global'
  selectedStoreId.value = readStoreQuery()
  Object.assign(filters, { keyword: '', debtStatus: '', asOf: '', aging: '' })
  currentPage.value = 1
  await loadReceivables()
  openQueryDialog()
})
watch(() => route.query.balanceSupplierId, openQueryDialog)
onMounted(async () => {
  selectedStoreId.value = readStoreQuery()
  await loadReceivables()
  openQueryDialog()
})
onBeforeUnmount(() => { ++loadRequestToken })
</script>

<style scoped>
.receivables-page {
  --ledger-surface: #fff;
  --ledger-line: #dce5ee;
  --ledger-row-line: #e9eef4;
  --ledger-track: #eef2f6;
  --ledger-soft: #f6f8fa;
  --ledger-text: #18263b;
  --ledger-secondary: #52647a;
  --ledger-muted: #708399;
  --ledger-zero: #93a2b5;
  --ledger-green: #08795d;
  --ledger-green-soft: #e7f6f0;
  --ledger-red: #d51c26;
  --ledger-amber: #a65312;
  container-type: inline-size;
  min-width: 0;
  min-height: calc(100vh - 100px);
  color: var(--ledger-text);
  font-family: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
  font-size: 13px;
  line-height: 1.4;
}

* { box-sizing: border-box; }

button, input, select { font: inherit; }

button:focus-visible, input:focus-visible, select:focus-visible {
  outline: 2px solid var(--ledger-green);
  outline-offset: -2px;
}

.finance-tabs {
  display: flex;
  gap: 8px;
  padding-bottom: 12px;
}

.finance-tabs button {
  min-height: 36px;
  padding: 0 16px;
  color: var(--ledger-secondary);
  background: transparent;
  border: 0;
  border-bottom: 2px solid transparent;
  cursor: pointer;
}

.finance-tabs button.active {
  color: var(--ledger-green);
  border-color: currentColor;
  font-weight: 600;
}

.finance-error {
  margin: 0;
  padding: 11px 16px;
  color: #b4232f;
}

.initial-dialog { max-width: 620px; }

.summary-panel,
.records-panel {
  min-width: 0;
  background: var(--ledger-surface);
  border: 1px solid var(--ledger-line);
  border-radius: 10px;
  box-shadow: 0 1px 2px rgba(24, 38, 59, 0.035);
}

.summary-panel {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: 8px 14px;
  padding: 10px 15px;
}

.summary-formula,
.summary-term {
  display: flex;
  min-width: 0;
  align-items: center;
}

.summary-formula {
  flex-wrap: wrap;
  gap: 10px clamp(9px, 1.1vw, 19px);
}

.summary-term { gap: 10px; }

.summary-item {
  display: grid;
  min-width: 0;
  gap: 3px;
  line-height: 1.25;
}

.summary-item > span {
  color: var(--ledger-secondary);
  font-size: 11px;
}

.summary-item small {
  color: var(--ledger-muted);
  font-size: 10px;
  white-space: nowrap;
}

.summary-item strong {
  font-size: 15px;
  font-variant-numeric: tabular-nums;
  font-weight: 650;
  overflow-wrap: anywhere;
}

.summary-item-result {
  min-width: 174px;
  padding: 8px 13px;
  background: #fff6f6;
  border: 1px solid #f7dadd;
  border-left: 2px solid var(--ledger-red);
  border-radius: 7px;
}

.summary-item-result strong {
  font-size: clamp(20px, 1.8vw, 24px);
  font-weight: 720;
}

.summary-operator {
  display: grid;
  flex: 0 0 20px;
  width: 20px;
  height: 20px;
  place-items: center;
  color: var(--ledger-muted);
  background: var(--ledger-track);
  border: 1px solid var(--ledger-line);
  border-radius: 50%;
  font-size: 12px;
  line-height: 1;
}

.segmented-control {
  display: flex;
  max-width: 100%;
  min-width: 0;
  align-items: center;
  gap: 2px;
  padding: 3px;
  background: var(--ledger-track);
  border-radius: 7px;
}

.segment-button {
  display: inline-flex;
  flex: none;
  min-height: 23px;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 0 9px;
  color: var(--ledger-secondary);
  background: transparent;
  border: 0;
  border-radius: 5px;
  cursor: pointer;
  font-size: 11px;
  white-space: nowrap;
}

.segment-button:hover { color: var(--ledger-text); }

.segment-button[aria-pressed="true"] {
  color: var(--ledger-text);
  background: var(--ledger-surface);
  box-shadow: 0 1px 2px rgba(24, 38, 59, 0.08);
  font-weight: 650;
}

.summary-scope { justify-self: end; }

.summary-scope .segment-button {
  min-height: 21px;
  padding-inline: 7px;
}

.count-badge {
  min-width: 19px;
  padding: 0 4px;
  color: var(--ledger-secondary);
  background: #e2e9f1;
  border-radius: 10px;
  font-size: 10px;
  font-variant-numeric: tabular-nums;
  line-height: 15px;
  text-align: center;
}

.segment-button[aria-pressed="true"] .count-badge {
  color: var(--ledger-green);
  background: var(--ledger-green-soft);
}

.records-panel {
  margin-top: 12px;
  overflow: hidden;
}

.filter-sliders,
.payable-filters,
.toolbar-search {
  display: flex;
  min-width: 0;
  align-items: center;
}

.filter-sliders,
.payable-filters {
  flex-wrap: wrap;
}

.records-toolbar {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px 12px;
  padding: 7px 12px;
  border-bottom: 1px solid var(--ledger-line);
}

.filter-sliders { gap: 7px; }

.store-filter-slider {
  max-width: min(100%, 400px);
  overflow-x: auto;
  scrollbar-width: thin;
}

.payable-filters {
  grid-column: 1 / -1;
  justify-content: flex-end;
}

.payable-filters,
.toolbar-search { gap: 6px; }

.toolbar-search { max-width: 100%; }

.keyword-field {
  display: flex;
  width: clamp(182px, 22vw, 244px);
  min-width: 0;
  height: 29px;
  align-items: center;
  gap: 7px;
  padding: 0 9px;
  color: var(--ledger-muted);
  background: var(--ledger-surface);
  border: 1px solid var(--ledger-line);
  border-radius: 6px;
}

.keyword-field svg { flex: none; }

.keyword-field input {
  width: 100%;
  min-width: 0;
  padding: 0;
  color: var(--ledger-text);
  background: transparent;
  border: 0;
  outline: none;
  font-size: 11px;
}

.keyword-field input::placeholder { color: var(--ledger-muted); }

.keyword-field input:focus-visible { outline: none; }

.keyword-field:focus-within {
  border-color: #6ab6a0;
  box-shadow: 0 0 0 2px var(--ledger-green-soft);
}

.toolbar-button,
.toolbar-field input,
.toolbar-field select,
.pagination select,
.pagination button {
  height: 29px;
  padding: 0 9px;
  color: var(--ledger-secondary);
  background: var(--ledger-surface);
  border: 1px solid var(--ledger-line);
  border-radius: 6px;
  font-size: 11px;
}

.toolbar-button {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  gap: 4px;
  cursor: pointer;
  white-space: nowrap;
}

.toolbar-button:hover:not(:disabled),
.pagination button:hover:not(:disabled) {
  color: var(--ledger-green);
  border-color: #b8dbd0;
}

.toolbar-button:disabled,
.pagination button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.icon-button { width: 29px; padding: 0; }

.toolbar-field {
  display: inline-flex;
  min-width: 0;
  align-items: center;
  gap: 5px;
  color: var(--ledger-secondary);
  font-size: 11px;
  white-space: nowrap;
}

.toolbar-field input,
.toolbar-field select {
  min-width: 0;
  padding-inline: 6px;
}

.spinning { animation: finance-spin 0.8s linear infinite; }

@keyframes finance-spin {
  to { transform: rotate(360deg); }
}

.table-scroll { overflow-x: auto; }

.records-table {
  width: 100%;
  min-width: 825px;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: 12px;
}

.records-table.is-payable { min-width: 925px; }

.party-column { width: 20%; }
.contact-column { width: 14%; }
.discount-column { width: 8%; }
.balance-column { width: 14.5%; }
.actions-column { width: 100px; }
.is-payable .actions-column { width: 118px; }

.records-table th,
.records-table td {
  padding: 6px 10px;
  vertical-align: middle;
}

.records-table th:first-child,
.records-table td:first-child { padding-left: 16px; }

.records-table thead th {
  height: 33px;
  color: var(--ledger-secondary);
  background: var(--ledger-soft);
  border-bottom: 1px solid var(--ledger-line);
  font-size: 11px;
  font-weight: 650;
  text-align: left;
  white-space: nowrap;
}

.records-table tbody td {
  height: 48px;
  border-bottom: 1px solid var(--ledger-row-line);
}

.records-table tbody tr:last-child td { border-bottom: 0; }

.records-table tbody tr:hover { background: #f9fbfc; }

.records-table .money-column,
.records-table .money-cell {
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.records-table .money-cell {
  padding-inline: 8px 10px;
  overflow-wrap: anywhere;
}

.records-table .operation-column {
  padding-inline: 6px;
  text-align: center;
}

.party-name {
  display: block;
  color: var(--ledger-text);
  font-size: 12px;
  font-weight: 650;
  overflow-wrap: anywhere;
  white-space: normal;
}

.party-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 3px 5px;
  margin-top: 3px;
}

.party-badge {
  max-width: 100%;
  padding: 0 5px;
  color: var(--ledger-secondary);
  background: var(--ledger-track);
  border-radius: 3px;
  font-size: 10px;
  font-variant-numeric: tabular-nums;
  line-height: 15px;
  overflow-wrap: anywhere;
}

.store-badge {
  color: #406780;
  background: #edf5fb;
}

.contact-cell { overflow-wrap: anywhere; }

.contact-phone {
  display: block;
  margin-top: 2px;
  color: var(--ledger-muted);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.records-table thead .balance-cell,
.records-table .money-cell.debt-amount {
  background: #f5f8fa;
}

.debt-amount {
  color: var(--ledger-red);
  font-weight: 700;
}

.recovered-amount,
.negative-amount { color: var(--ledger-green); }

.discount-amount { color: var(--ledger-amber); }

.zero-amount { color: var(--ledger-zero); }

.records-table .zero-amount { font-weight: 500; }

.row-actions {
  display: flex;
  align-items: center;
  justify-content: center;
}

.action-button {
  display: inline-flex;
  flex: none;
  min-height: 25px;
  align-items: center;
  justify-content: center;
  padding: 0 6px;
  color: var(--ledger-secondary);
  background: transparent;
  border: 0;
  border-radius: 4px;
  cursor: pointer;
  font-size: 11px;
  white-space: nowrap;
}

.action-button + .action-button {
  border-left: 1px solid var(--ledger-line);
  border-top-left-radius: 0;
  border-bottom-left-radius: 0;
}

.action-button-primary { color: var(--ledger-green); font-weight: 650; }

.action-button:hover {
  color: var(--ledger-green);
  background: var(--ledger-green-soft);
}

.records-table tfoot {
  background: var(--ledger-soft);
  border-top: 1px solid var(--ledger-line);
  font-weight: 650;
}

.records-table tfoot th,
.records-table tfoot td { height: 36px; }

.records-table tfoot .debt-amount { background: #eef3f7; }

.total-label {
  color: var(--ledger-text);
  text-align: left;
}

.records-table .empty-cell {
  height: 205px;
  color: var(--ledger-muted);
  text-align: center;
}

.empty-cell strong,
.empty-cell span { display: block; }

.empty-cell strong {
  margin-top: 8px;
  color: var(--ledger-secondary);
  font-size: 13px;
}

.empty-cell span { margin-top: 4px; }

.empty-mark {
  display: inline-flex;
  width: 38px;
  height: 38px;
  align-items: center;
  justify-content: center;
  color: var(--ledger-muted);
  background: var(--ledger-track);
  border-radius: 50%;
}

.empty-mark svg {
  width: 19px;
  height: 19px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.skeleton-row span {
  display: block;
  width: 76%;
  height: 9px;
  background: linear-gradient(90deg, #eef2f5 25%, #e2e8ee 50%, #eef2f5 75%);
  background-size: 200% 100%;
  border-radius: 3px;
  animation: finance-shimmer 1.25s linear infinite;
}

@keyframes finance-shimmer {
  to { background-position: -200% 0; }
}

.table-footer,
.pagination {
  display: flex;
  align-items: center;
}

.table-footer {
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 8px 12px;
  padding: 7px 12px 7px 16px;
  color: var(--ledger-secondary);
  border-top: 1px solid var(--ledger-line);
  font-size: 11px;
}

.table-footer strong { color: var(--ledger-text); }
.page-size-note { color: var(--ledger-muted); }
.pagination { gap: 4px; margin-left: auto; }

.pagination select,
.pagination button { height: 26px; }

.pagination button {
  display: inline-flex;
  min-width: 26px;
  align-items: center;
  justify-content: center;
  padding: 0 4px;
  cursor: pointer;
}

.pagination .page-button {
  border-color: transparent;
  font-variant-numeric: tabular-nums;
}

.pagination .page-button[aria-current="page"] {
  color: var(--ledger-green);
  background: var(--ledger-green-soft);
  font-weight: 700;
}

.pagination svg {
  width: 13px;
  height: 13px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

@container (max-width: 900px) {
  .summary-panel { grid-template-columns: minmax(0, 1fr); }
  .summary-scope { grid-row: 1; }
}

@container (max-width: 710px) {
  .summary-panel { padding: 10px 12px 12px; }

  .summary-formula {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }

  .summary-item-result { grid-column: 1 / -1; min-width: 0; }
  .summary-term { gap: 7px; }
  .summary-item:not(.summary-item-result) strong { font-size: 14px; }
}

@container (max-width: 640px) {
  .records-toolbar { grid-template-columns: minmax(0, 1fr); padding: 8px 10px; }
  .payable-filters { justify-content: flex-start; }
  .keyword-field { flex: 1; width: auto; }
  .segment-button { min-height: 28px; }
  .summary-scope .segment-button { min-height: 25px; }
  .pagination select, .pagination button { height: 29px; }
}

@media (prefers-reduced-motion: reduce) {
  .spinning, .skeleton-row span { animation: none; }
}
</style>
