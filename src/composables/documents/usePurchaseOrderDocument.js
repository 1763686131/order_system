import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import request from '@/api/request'
import { loadDocumentPersonnel } from '@/api/documentPersonnel'
import { useUserStore } from '@/stores/user'
import {
  DOCUMENT_TYPES, inboundAmounts, localDate, purchaseApplicationPayload, purchaseOrderPayload,
  validatePurchaseApplication, validatePurchaseOrder
} from './documentModels'
import { useDocumentValidation } from './useDocumentValidation'
import { indexPurchaseProducts, indexPurchaseStock, purchaseVariants, searchPurchaseProducts, selectPurchaseVariant } from './purchaseProductLookup'
import { operationKey } from '@/utils/supplierFinance'
import { sortPartiesBySelectionUsage } from '@/utils/documentPartyUsage'
import { filterActiveStores } from '@/utils/storeHelper'
import { productVariantRequired } from '@/utils/productAttributes'

function dateAfter(dateText, days = 7) {
  const date = new Date(`${dateText}T00:00:00`)
  if (Number.isNaN(date.getTime())) return ''
  date.setDate(date.getDate() + days)
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}

export function usePurchaseOrderDocument(props) {
  const router = useRouter()
  const userStore = useUserStore()
  const applicationMode = computed(() => Boolean(props.applicationMode))
  const warehouseInboundMode = computed(() => props.sourceType === 'warehouse-inbound')
  const validation = useDocumentValidation()
  const loading = ref(true)
  const loadFailed = ref(false)
  const saving = ref(false)
  const allStores = ref([])
  const stores = computed(() => filterActiveStores(allStores.value))
  const suppliers = ref([])
  const warehouses = ref([])
  const rawMaterialProducts = shallowRef([])
  const finishedProducts = shallowRef([])
  const units = shallowRef([])
  const employees = ref([])
  const personnelUnavailable = ref(false)
  const bankAccounts = ref([])
  const stockBalances = shallowRef([])
  const visiblePaymentAccountId = ref(null)
  const savedDocumentId = ref(props.documentId)
  const notice = ref({ visible: false, type: 'success', message: '' })
  const printTemplateDialogOpen = ref(false)
  const printPreviewVisible = ref(false)
  const selectedPrintTemplate = ref(null)
  const selectedPrintPrinter = ref(null)
  const printPreviewAutoPrint = ref(false)
  const focusedRow = ref(-1)
  const productInputRefs = new Map()
  const productDropdownRef = ref(null)
  const productDropdownStyle = ref({})
  const focusedSupplierRow = ref(-1)
  const supplierInputRefs = new Map()
  const supplierDropdownRef = ref(null)
  const supplierDropdownStyle = ref({})
  const supplierSearch = ref('')
  const supplierPage = ref(1)
  const supplierDropdownOpen = ref(false)
  const SUPPLIER_PAGE_SIZE = 15
  let rowKey = 0
  let noticeTimer
  let redirectTimer
  const blankItem = () => ({
    key: ++rowKey, orderItemId: null, inboundItemId: null, productId: '', productCode: '', goodsName: '',
    variantId: '', variantName: '', variantRequired: false, specification: '', unit: '', productType: '', categoryId: '', categoryName: '',
    warehouseId: '', warehouseName: '', quantity: '', actualQuantity: '', supplierId: '', supplierName: '',
    price: '', precisePrice: '', priceBasis: 'exclusive', taxRate: 13, taxAmount: 0, taxIncludedAmount: '', taxIncludedPrice: '', batchNo: '', binCode: '',
    amount: '', remark: ''
  })
  const blankForm = () => {
    const orderDate = localDate()
    return {
      orderNo: '', storeId: '', orderDate, expectedDate: dateAfter(orderDate),
      expectedDateAuto: true, purchaser: '', creator: '', paymentAmount: 0, paymentAmountTouched: false, otherFees: 0,
      settlementAccount: '', invoiceRequired: !applicationMode.value, paymentMethod: '', paymentAccountId: '',
      currentPayment: 0, remark: '', status: 'draft',
      sourceType: warehouseInboundMode.value ? 'warehouse-inbound' : applicationMode.value ? 'inbound-application' : 'purchase-order',
      settlementType: 'pending_supplier', settlementRemark: '',
      items: Array.from({ length: 8 }, blankItem)
    }
  }
  const form = ref(blankForm())
  const currentCreatorName = computed(() =>
    String(userStore.name || userStore.username || '').trim()
  )
  const creatorNameStyle = computed(() => {
    const nameLength = Array.from(currentCreatorName.value).length
    const width = Math.min(220, Math.max(78, nameLength * 16 + 24))
    return { width: `${width}px`, minWidth: `${width}px` }
  })
  const purchasePeople = computed(() => [...employees.value]
    .sort((a, b) => a.displayName.localeCompare(b.displayName, 'zh-CN')))
  const storeBankAccounts = computed(() => bankAccounts.value
    .filter(account => String(account.storeId ?? account.store_id) === String(form.value.storeId))
    .slice()
    .sort((a, b) => Number(Boolean(b.isDefault)) - Number(Boolean(a.isDefault))))
  const selectedPaymentAccount = computed(() =>
    storeBankAccounts.value.find(account => String(account.id) === String(form.value.paymentAccountId)) || null
  )
  const paymentBalanceVisible = computed(() =>
    Boolean(form.value.paymentAccountId) && visiblePaymentAccountId.value === Number(form.value.paymentAccountId)
  )
  const accountBalanceLoading = ref(false)
  watch(currentCreatorName, creator => {
    if (!form.value.creator || form.value.status === 'draft') form.value.creator = creator
  }, { immediate: true })
  const filteredWarehouses = computed(() => warehouses.value.filter(warehouse =>
    String(warehouse.storeId ?? warehouse.store_id) === String(form.value.storeId)))
  const products = computed(() => [
    ...rawMaterialProducts.value.map(product => ({ ...product, productType: 'raw-material' })),
    ...finishedProducts.value.map(product => ({ ...product, productType: 'finished-product' }))
  ])
  const supplierIndex = computed(() => sortPartiesBySelectionUsage(suppliers.value, 'suppliers')
    .map(supplier => ({
      supplier,
      fields: [supplier.supplierName, supplier.name, supplier.supplierCode, supplier.code,
        supplier.contactPerson, supplier.phone].map(value => String(value || '').toLowerCase())
    })))
  const supplierSearchResults = computed(() => {
    const keyword = String(supplierSearch.value || '').trim().toLowerCase()
    return supplierIndex.value
      .filter(entry => !keyword || entry.fields.some(field => field.includes(keyword)))
      .map(entry => entry.supplier)
  })
  const supplierTotalPages = computed(() =>
    Math.max(1, Math.ceil(supplierSearchResults.value.length / SUPPLIER_PAGE_SIZE))
  )
  const paginatedSuppliers = computed(() => {
    const start = (supplierPage.value - 1) * SUPPLIER_PAGE_SIZE
    return supplierSearchResults.value.slice(start, start + SUPPLIER_PAGE_SIZE)
  })
  const warehousesById = computed(() => new Map(warehouses.value.map(warehouse => [String(warehouse.id), warehouse])))
  const categoriesForItem = item => {
    const warehouse = warehousesById.value.get(String(item?.warehouseId))
    return Array.isArray(warehouse?.categories) ? warehouse.categories : []
  }
  const canOpenProductDropdown = item => Boolean(
    form.value.storeId && item?.warehouseId && (!categoriesForItem(item).length || item.categoryId)
  )
  const productMatchesItem = (product, item) => {
    const storeIds = product.storeIds || product.store_ids
    if (Array.isArray(storeIds) && storeIds.length &&
      !storeIds.map(value => String(value)).includes(String(form.value.storeId))) return false
    const warehouseId = String(item.warehouseId)
    const productWarehouseId = product.warehouseId ?? product.warehouse_id
    const warehouseMapping = product.warehouseCategories || product.warehouse_categories
    const hasWarehouseMapping = warehouseMapping && typeof warehouseMapping === 'object' &&
      Object.prototype.hasOwnProperty.call(warehouseMapping, warehouseId)
    if (productWarehouseId != null && String(productWarehouseId) !== warehouseId && !hasWarehouseMapping) return false
    if (item.categoryId) {
      const mappedCategories = hasWarehouseMapping
        ? (Array.isArray(warehouseMapping[warehouseId]) ? warehouseMapping[warehouseId] : []).map(value => String(value))
        : []
      const productCategory = product.categoryId ?? product.category ?? product.category_id
      if (mappedCategories.length
        ? !mappedCategories.includes(String(item.categoryId))
        : String(productCategory ?? '') !== String(item.categoryId)) return false
    }
    return true
  }
  const unitNames = computed(() => new Map(units.value.map(unit => [String(unit.id), unit.name])))
  const getUnitName = unitId => unitNames.value.get(String(unitId)) || ''
  const stockByProduct = computed(() => indexPurchaseStock(stockBalances.value, form.value.storeId))
  const getProductStock = (product, item) => stockByProduct.value(product, item)
  const productIndex = computed(() => indexPurchaseProducts(products.value))
  const selectedProduct = item => {
    if (!item.productId || !canOpenProductDropdown(item)) return null
    const product = productIndex.value.selected(item)
    return product && productMatchesItem(product, item) ? product : null
  }
  const variantsForItem = item => purchaseVariants(productIndex.value.selected(item))
  const onVariantChange = item => {
    selectPurchaseVariant(item, productIndex.value.selected(item), item.variantId)
    calculateRow(item)
  }
  const activeProductRow = computed(() => form.value.items[focusedRow.value] || null)
  // Warehouse/category eligibility does not change while typing the search keyword.
  const eligibleProducts = computed(() => {
    const item = activeProductRow.value
    if (!canOpenProductDropdown(item)) return []
    return productIndex.value.entries.filter(({ product }) => productMatchesItem(product, item))
  })
  const filteredProducts = computed(() => searchPurchaseProducts(eligibleProducts.value, activeProductRow.value?.goodsName))
  const setProductInputRef = (index, element) => {
    if (element) productInputRefs.set(index, element)
    else productInputRefs.delete(index)
  }
  const setProductDropdownRef = element => { productDropdownRef.value = element }
  const updateProductDropdownPosition = () => {
    const input = productInputRefs.get(focusedRow.value)
    if (!input || !activeProductRow.value) return

    const rect = input.getBoundingClientRect()
    const viewportPadding = 12
    const gap = 4
    const dropdownWidth = Math.min(720, Math.max(280, window.innerWidth - viewportPadding * 2))
    const resultsHeight = filteredProducts.value.length * 42 || 58
    const createActionHeight = 40
    const estimatedHeight = Math.min(300, 42 + resultsHeight + createActionHeight)
    const availableBelow = Math.max(120, window.innerHeight - rect.bottom - viewportPadding)
    const availableAbove = Math.max(120, rect.top - viewportPadding)
    const shouldOpenAbove = availableBelow < Math.min(estimatedHeight, 220) && availableAbove > availableBelow
    const maxHeight = Math.min(300, shouldOpenAbove ? availableAbove : availableBelow)
    const top = shouldOpenAbove
      ? Math.max(viewportPadding, rect.top - maxHeight - gap)
      : rect.bottom + gap
    const left = Math.min(
      Math.max(viewportPadding, rect.left),
      Math.max(viewportPadding, window.innerWidth - dropdownWidth - viewportPadding)
    )

    const style = {
      top: `${Math.round(top)}px`,
      left: `${Math.round(left)}px`,
      width: `${Math.round(dropdownWidth)}px`,
      maxHeight: `${Math.round(maxHeight)}px`
    }
    if (Object.keys(style).some(key => style[key] !== productDropdownStyle.value[key])) productDropdownStyle.value = style
  }
  watch([focusedRow, () => Math.min(filteredProducts.value.length, 6)], updateProductDropdownPosition, { flush: 'post' })
  let productBlurTimer
  const showProductDropdown = index => {
    const item = form.value.items[index]
    if (!item || lockRequestedItems.value || !canOpenProductDropdown(item)) return
    window.clearTimeout(productBlurTimer)
    focusedRow.value = index
  }
  const hideProductDropdown = index => {
    if (focusedRow.value === index) productBlurTimer = window.setTimeout(closeProductDropdown, 180)
  }
  const closeProductDropdown = () => {
    window.clearTimeout(productBlurTimer)
    if (focusedRow.value === -1) return
    focusedRow.value = -1
    productDropdownStyle.value = {}
  }
  const setSupplierInputRef = (index, element) => {
    if (element) supplierInputRefs.set(index, element)
    else supplierInputRefs.delete(index)
  }
  const setSupplierDropdownRef = element => { supplierDropdownRef.value = element }
  const updateSupplierDropdownPosition = () => {
    const input = supplierInputRefs.get(focusedSupplierRow.value)
    if (!input || !supplierDropdownOpen.value) return

    const rect = input.getBoundingClientRect()
    const viewportPadding = 12
    const gap = 4
    const dropdownWidth = Math.min(420, Math.max(280, window.innerWidth - viewportPadding * 2))
    const rowHeight = 38
    const paginationHeight = supplierTotalPages.value > 1 ? 44 : 0
    const createActionHeight = 40
    const desiredHeight = Math.min(
      620,
      Math.max(44, paginatedSuppliers.value.length * rowHeight + paginationHeight + createActionHeight)
    )
    const spaceBelow = Math.max(120, window.innerHeight - rect.bottom - viewportPadding)
    const spaceAbove = Math.max(120, rect.top - viewportPadding)
    const shouldOpenAbove = desiredHeight > spaceBelow && spaceAbove > spaceBelow
    const availableHeight = shouldOpenAbove ? spaceAbove : spaceBelow
    const height = Math.min(desiredHeight, availableHeight)
    const top = shouldOpenAbove
      ? Math.max(viewportPadding, rect.top - height - gap)
      : Math.min(window.innerHeight - height - viewportPadding, rect.bottom + gap)
    const left = Math.min(
      Math.max(viewportPadding, rect.left),
      Math.max(viewportPadding, window.innerWidth - dropdownWidth - viewportPadding)
    )

    const style = {
      top: `${Math.round(top)}px`,
      left: `${Math.round(left)}px`,
      width: `${Math.round(dropdownWidth)}px`,
      height: `${Math.round(height)}px`
    }
    if (Object.keys(style).some(key => style[key] !== supplierDropdownStyle.value[key])) supplierDropdownStyle.value = style
  }
  watch([focusedSupplierRow, () => paginatedSuppliers.value.length, () => supplierTotalPages.value > 1],
    updateSupplierDropdownPosition, { flush: 'post' })
  const openSupplierDropdown = index => {
    if (!form.value.items[index]?.productId) return
    focusedSupplierRow.value = index
    supplierDropdownOpen.value = true
    supplierSearch.value = ''
    supplierPage.value = 1
  }
  const hideSupplierDropdown = index => {
    window.setTimeout(() => {
      if (focusedSupplierRow.value === index) closeSupplierDropdown()
    }, 180)
  }
  const closeSupplierDropdown = () => {
    supplierDropdownOpen.value = false
    supplierSearch.value = ''
    supplierPage.value = 1
    focusedSupplierRow.value = -1
    supplierDropdownStyle.value = {}
  }
  const handleSupplierSearchInput = (index, event) => {
    focusedSupplierRow.value = index
    supplierDropdownOpen.value = true
    supplierSearch.value = event.target.value
    supplierPage.value = 1
  }
  const selectSupplier = (index, supplier) => {
    const item = form.value.items[index]
    if (!item || !supplier) return
    item.supplierId = String(supplier.id)
    item.supplierName = supplier.supplierName || supplier.name || ''
    closeSupplierDropdown()
    supplierInputRefs.get(index)?.blur()
    validation.dismissValidationHint(`item-supplier-${index}`)
  }
  const changeSupplierPage = page => {
    supplierPage.value = Math.min(Math.max(1, page), supplierTotalPages.value)
  }
  const clearProductSelection = item => Object.assign(item, {
    productId: '', productCode: '', goodsName: '', variantId: '', variantName: '', variantRequired: false, specification: '', unit: '', productType: '', price: '', precisePrice: '', priceBasis: 'exclusive', amount: '', taxIncludedPrice: ''
  })
  const auditMode = computed(() => props.action === 'audit' && form.value.status === 'pending')
  const lockRequestedItems = computed(() => auditMode.value || warehouseInboundMode.value ||
    Boolean(!applicationMode.value && savedDocumentId.value && form.value.sourceType === 'inbound-application' && form.value.status !== 'draft'))
  const readOnly = computed(() => props.action === 'view' ||
    (props.action === 'audit' && !auditMode.value) ||
    (!applicationMode.value && !auditMode.value && form.value.sourceType === 'inbound-application') ||
    !['draft', 'pending', 'rejected'].includes(form.value.status))
  const config = computed(() => ({
    ...DOCUMENT_TYPES['purchase-order'],
    printType: applicationMode.value ? 'purchase' : undefined,
    title: auditMode.value ? (warehouseInboundMode.value ? '审核独立入库'
      : form.value.sourceType === 'inbound-application' ? '审核采购申请' : '审核采购订单')
      : warehouseInboundMode.value ? '采购审核详情'
        : readOnly.value ? '采购申请详情' : savedDocumentId.value ? '编辑采购申请' : '新增采购申请'
  }))
  const statusLabel = computed(() => ({
    draft: '草稿', pending: '待审核', approved: '已审核', partial: '部分入库',
    rejected: '待修改', completed: '已完成', cancelled: '已取消'
  }[form.value.status] || form.value.status))
  const totalQuantity = computed(() => form.value.items.reduce((sum, item) => sum + (item.productId ? Number(item.quantity) || 0 : 0), 0))
  const totalActualQuantity = computed(() => form.value.items.reduce((sum, item) => sum + (item.productId ? Number(item.actualQuantity) || 0 : 0), 0))
  const totalAmount = computed(() => form.value.items.reduce((sum, item) => sum + (item.productId ? Number(item.amount) || 0 : 0), 0))
  const totalTaxAmount = computed(() => form.value.items.reduce((sum, item) => sum + (item.productId ? Number(item.taxAmount) || 0 : 0), 0))
  const totalTaxIncludedAmount = computed(() => Number((totalAmount.value + totalTaxAmount.value).toFixed(2)))
  const purchaseAmount = totalTaxIncludedAmount
  const invoiceAmountsRequired = computed(() => form.value.invoiceRequired && !applicationMode.value &&
    (!warehouseInboundMode.value || form.value.settlementType !== 'none'))
  const purchaseOrderPayable = computed(() => {
    if (warehouseInboundMode.value && form.value.settlementType === 'none') return 0
    const base = form.value.paymentAmount !== '' && form.value.paymentAmount != null
      ? Number(form.value.paymentAmount) || 0
      : purchaseAmount.value
    return Math.max(0, base + (Number(form.value.otherFees) || 0))
  })
  const currentPayable = computed(() => {
    if (form.value.payableCount) return Number(form.value.unpaidAmount || 0)
    return Math.max(0, purchaseOrderPayable.value - (Number(form.value.currentPayment) || 0))
  })
  const supplierPayable = computed(() => {
    const selectedSupplierIds = new Set(
      form.value.items
        .filter(item => item.productId && item.supplierId)
        .map(item => String(item.supplierId))
    )
    return [...selectedSupplierIds].reduce((sum, supplierId) => {
      const supplier = suppliers.value.find(item => String(item.id) === supplierId)
      return sum + (Number(supplier?.payable ?? supplier?.payableAmount) || 0)
    }, 0)
  })
  const showNotice = (message, type = 'success') => {
    notice.value = { visible: true, type, message }
    window.clearTimeout(noticeTimer)
    noticeTimer = window.setTimeout(() => { notice.value.visible = false }, type === 'error' ? 5000 : 3000)
  }
  const calculateRow = item => {
    const hasValue = value => value !== '' && value != null
    const quantity = hasValue(item.actualQuantity) ? item.actualQuantity : item.quantity
    if (!form.value.invoiceRequired) item.priceBasis = 'exclusive'
    if (item.priceBasis === 'included' && hasValue(item.taxIncludedPrice)) {
      item.precisePrice = Number(item.taxIncludedPrice) * 100 / (100 + (Number(item.taxRate) || 0))
      item.price = Number(item.precisePrice.toFixed(4))
    }
    const price = hasValue(item.precisePrice) ? item.precisePrice : item.price
    const amounts = inboundAmounts({ ...item, price, quantity }, form.value.invoiceRequired)
    item.amount = hasValue(item.price) && hasValue(quantity) ? amounts.amount : ''
    item.taxAmount = amounts.taxAmount
    item.taxIncludedAmount = item.amount === '' ? '' : amounts.taxIncludedAmount
    item.taxIncludedPrice = hasValue(item.price) ? amounts.taxIncludedPrice : ''
  }
  watch(() => form.value.invoiceRequired, () => form.value.items.forEach(calculateRow), { flush: 'sync' })
  watch(purchaseAmount, value => {
    if (form.value.paymentAmount === '' || form.value.paymentAmount == null || !form.value.paymentAmountTouched) {
      form.value.paymentAmount = Number(value.toFixed(2))
    }
  })
  const markPaymentAmountManual = () => { form.value.paymentAmountTouched = true }
  const onPaymentMethodChange = () => {
    visiblePaymentAccountId.value = null
    form.value.paymentAccountId = form.value.paymentMethod === 'bank_transfer' && storeBankAccounts.value.length
      ? String(storeBankAccounts.value[0].id)
      : ''
    if (form.value.paymentMethod !== 'other') form.value.settlementAccount = ''
  }
  const hidePaymentAccountBalance = () => {
    visiblePaymentAccountId.value = null
  }
  const togglePaymentAccountBalance = async () => {
    if (!form.value.paymentAccountId || accountBalanceLoading.value) return
    const accountId = Number(form.value.paymentAccountId)
    if (visiblePaymentAccountId.value === accountId) {
      visiblePaymentAccountId.value = null
      return
    }
    accountBalanceLoading.value = true
    const storeId = form.value.storeId
    try {
      const response = await request({
        url: '/bank-accounts/options', method: 'GET',
        params: { storeId, includeBalance: 1 }
      })
      bankAccounts.value = [
        ...bankAccounts.value.filter(account => String(account.storeId) !== String(storeId)),
        ...response.data
      ]
      if (Number(form.value.paymentAccountId) === accountId && selectedPaymentAccount.value) {
        visiblePaymentAccountId.value = accountId
      }
    } catch (error) {
      showNotice(error?.response?.data?.message || error.message || '获取账户余额失败', 'error')
    } finally {
      accountBalanceLoading.value = false
    }
  }
  const onProductChange = item => {
    const product = selectedProduct(item)
    if (!product) {
      clearProductSelection(item)
      return
    }
    item.productCode = product.code || ''
    item.goodsName = product.name || ''
    item.productType = product.productType
    selectPurchaseVariant(item, product)
    item.unit = getUnitName(product.unitId) || product.unit || ''
    calculateRow(item)
  }
  const onProductInput = index => {
    const item = form.value.items[index]
    if (!item) return
    const searchText = item.goodsName
    if (item.productId) {
      clearProductSelection(item)
      item.goodsName = searchText
    }
    showProductDropdown(index)
  }
  const selectProduct = (index, product) => {
    const item = form.value.items[index]
    if (!item || !product) return
    item.productId = String(product.id)
    item.productType = product.productType || ''
    item.productCode = product.code || ''
    item.goodsName = product.name || ''
    selectPurchaseVariant(item, product)
    item.unit = getUnitName(product.unitId) || product.unit || ''
    calculateRow(item)
    closeProductDropdown()
    closeSupplierDropdown()
  }
  const onCategoryChange = item => {
    const category = categoriesForItem(item).find(candidate => String(candidate.id) === String(item.categoryId))
    item.categoryName = category?.name || ''
    if (item.productId && !selectedProduct(item)) {
      clearProductSelection(item)
    }
  }
  const onItemWarehouseChange = item => {
    closeProductDropdown()
    closeSupplierDropdown()
    const warehouse = warehousesById.value.get(String(item.warehouseId))
    item.warehouseName = warehouse?.name || ''
    if (!categoriesForItem(item).some(category => String(category.id) === String(item.categoryId))) {
      item.categoryId = ''
      item.categoryName = ''
    } else {
      onCategoryChange(item)
    }
    if (item.productId && !selectedProduct(item)) {
      clearProductSelection(item)
    }
  }
  const onStoreChange = () => {
    closeProductDropdown()
    closeSupplierDropdown()
    form.value.paymentAccountId = form.value.paymentMethod === 'bank_transfer' && storeBankAccounts.value.length
      ? String(storeBankAccounts.value[0].id)
      : ''
    visiblePaymentAccountId.value = null
    form.value.items.forEach(item => {
      if (item.warehouseId && !filteredWarehouses.value.some(warehouse => String(warehouse.id) === String(item.warehouseId))) {
        item.warehouseId = ''
        item.warehouseName = ''
        item.categoryId = ''
        item.categoryName = ''
        clearProductSelection(item)
      } else {
        onItemWarehouseChange(item)
      }
    })
    validation.dismissValidationHint()
  }
  const onDateChange = () => {
    if (form.value.expectedDateAuto && form.value.orderDate) form.value.expectedDate = dateAfter(form.value.orderDate)
  }
  const onExpectedDateInput = () => { form.value.expectedDateAuto = false }
  const addRow = index => {
    if (readOnly.value || saving.value || lockRequestedItems.value) return
    closeProductDropdown()
    closeSupplierDropdown()
    form.value.items.splice(index + 1, 0, blankItem())
  }
  const removeRow = index => {
    if (readOnly.value || saving.value || lockRequestedItems.value || form.value.items.length <= 1) return
    closeProductDropdown()
    closeSupplierDropdown()
    form.value.items.splice(index, 1)
  }
  const ensureMinimumRows = () => {
    const minimumRows = readOnly.value ? 1 : 8
    while (form.value.items.length < minimumRows) form.value.items.push(blankItem())
  }
  const normalize = data => {
    const orderDate = data.orderDate || localDate()
    const firstProcurement = props.action === 'audit' && data.status === 'pending' &&
      ['inbound-application', 'warehouse-inbound'].includes(data.sourceType) &&
      (data.items || []).every(item => item.unitPrice === '' || item.unitPrice == null)
    const invoiceRequired = !applicationMode.value && (firstProcurement || Boolean(data.invoiceRequired ?? true))
    form.value = {
      orderNo: data.orderNo || '', version: data.version, orderDate, expectedDate: data.expectedDate || dateAfter(orderDate),
      expectedDateAuto: !data.expectedDate || data.expectedDate === dateAfter(orderDate),
      storeId: data.storeId ? String(data.storeId) : '', purchaser: data.purchaser || '',
      creator: data.creator || currentCreatorName.value,
      paymentAmount: data.paymentAmount ?? '',
      paymentAmountTouched: data.paymentAmount != null && Number(data.paymentAmount) !== Number(data.totalTaxIncludedAmount ?? data.totalAmount),
      otherFees: data.otherFees ?? 0,
      settlementAccount: data.settlementAccount || '',
      invoiceRequired,
      paymentMethod: data.paymentMethod || '',
      paymentAccountId: data.paymentAccountId ? String(data.paymentAccountId) : '',
      currentPayment: data.currentPayment ?? 0,
      paidAmount: data.paidAmount ?? 0, reviewHistory: data.reviewHistory || [],
      remark: data.remark || '', status: data.status || 'draft',
      sourceType: data.sourceType || form.value.sourceType,
      settlementType: data.settlementType || 'pending_supplier',
      settlementRemark: data.settlementRemark || '',
      confirmedPayable: data.confirmedPayable || 0, unpaidAmount: data.unpaidAmount || 0,
      payableCount: data.payableCount || 0,
      billedAmount: data.billedAmount || 0, allocatedAmount: data.allocatedAmount || 0,
      items: (data.items || []).map(item => ({
        ...blankItem(), orderItemId: item.orderItemId || item.id, inboundItemId: item.inboundItemId || null,
        productId: item.productId ? String(item.productId) : '', productCode: item.productCode || '',
        variantId: item.variantId ? String(item.variantId) : '',
        variantName: item.variantName || variantsForItem(item).find(variant => String(variant.id) === String(item.variantId))?.name || '',
        variantRequired: productVariantRequired(productIndex.value.selected(item)),
        goodsName: item.productName || '', specification: item.specification || '', unit: item.unit || '',
        productType: item.productType === 'finished-product' ? 'finished-product' : '',
        categoryId: item.categoryId ? String(item.categoryId) : '', categoryName: item.categoryName || '',
        warehouseId: item.warehouseId ? String(item.warehouseId) : '', warehouseName: item.warehouseName || '',
        quantity: item.orderedQty ?? '',
        actualQuantity: item.actualPurchaseQty ?? (props.action === 'audit' ? item.orderedQty : ''),
        supplierId: item.supplierId ? String(item.supplierId) : '',
        supplierName: item.supplierName || '',
        price: item.unitPrice == null ? '' : Number(Number(item.unitPrice).toFixed(4)),
        precisePrice: item.unitPrice ?? '',
        priceBasis: item.priceBasis === 'included' ? 'included' : 'exclusive',
        taxRate: !firstProcurement && invoiceRequired ? Number(item.taxRate ?? 13) : 13,
        taxAmount: Number(item.taxAmount) || 0,
        taxIncludedAmount: Number(item.totalAmount ?? item.taxIncludedAmount) || 0,
        taxIncludedPrice: Number(item.taxIncludedPrice) || 0,
        batchNo: item.batchNo || '', binCode: item.binCode || '',
        amount: item.amount ?? '', remark: item.remark || ''
      }))
    }
    form.value.items.forEach(calculateRow)
    ensureMinimumRows()
  }
  const restoreDraft = draft => {
    if (props.documentId && String(draft.form?.version) !== String(form.value.version)) return false
    form.value = JSON.parse(JSON.stringify(draft.form))
    form.value.purchaser ??= ''
    form.value.creator ||= currentCreatorName.value
    form.value.paymentAmount ??= ''
    form.value.otherFees ??= 0
    form.value.settlementAccount ??= ''
    form.value.currentPayment ??= 0
    form.value.invoiceRequired = !applicationMode.value && (form.value.invoiceRequired ?? true)
    // Older drafts stored transient dropdown state on each line.
    form.value.items = form.value.items.map(({ showDropdown, filteredProducts, ...item }) => ({
      productType: '', categoryId: '', categoryName: '', warehouseId: '', warehouseName: '', ...item,
      variantRequired: productVariantRequired(productIndex.value.selected(item)),
      precisePrice: item.precisePrice ?? '',
      taxRate: item.taxRate ?? 13
    }))
    form.value.items.forEach(calculateRow)
    rowKey = Math.max(rowKey, ...form.value.items.map(item => Number(item.key) || 0))
    savedDocumentId.value = draft.savedDocumentId ?? props.documentId
    if (!applicationMode.value && !savedDocumentId.value && !personnelUnavailable.value &&
        !purchasePeople.value.some(employee => employee.displayName === form.value.purchaser)) {
      form.value.purchaser = ''
    }
    ensureMinimumRows()
  }
  const validateForm = () => {
    validation.dismissValidationHint()
    if (applicationMode.value) return !validatePurchaseApplication(form.value, validation.showValidationHint)
    if (warehouseInboundMode.value && form.value.settlementType === 'none' && Number(form.value.currentPayment) > 0) {
      validation.showValidationHint('currentPayment', '无需结算的单据不能填写已付金额。')
      return false
    }
    const requireSupplierAndPrice = auditMode.value &&
      (!warehouseInboundMode.value || form.value.settlementType !== 'none')
    return !validatePurchaseOrder(
      { ...form.value, invoiceRequired: invoiceAmountsRequired.value },
      requireSupplierAndPrice, validation.showValidationHint
    )
  }
  const close = () => router.push(applicationMode.value
    ? { name: 'admin-purchase-inbound', query: { view: 'applications' } }
    : { name: 'admin-purchase-orders' })
  const save = async (status = 'pending') => {
    if (!userStore.hasPerm(`admin.purchase.order.${auditMode.value ? 'audit' : savedDocumentId.value ? 'edit' : 'create'}`)) return false
    if (saving.value || readOnly.value || loading.value || loadFailed.value || !validateForm()) return false
    const isAudit = auditMode.value
    saving.value = true
    form.value.creator = currentCreatorName.value
    let savedSuccessfully = false
    try {
      const id = savedDocumentId.value
      const payload = applicationMode.value
        ? purchaseApplicationPayload(form.value, status)
        : purchaseOrderPayload(form.value, isAudit ? 'pending' : status)
      const data = warehouseInboundMode.value ? {
        ...payload,
        version: form.value.version,
        idempotencyKey: operationKey(),
        settlementType: form.value.settlementType,
        settlementRemark: form.value.settlementRemark || '',
        items: form.value.items.filter(item => item.productId).map(item => ({
          inboundItemId: Number(item.inboundItemId),
          orderedQty: Number(item.quantity),
          actualPurchaseQty: Number(item.actualQuantity),
          receivedQty: Number(item.quantity),
          productId: Number(item.productId),
          variantId: item.variantId ? Number(item.variantId) : 0,
          variantName: item.variantName || '',
          productType: item.productType || 'raw-material',
          warehouseId: item.warehouseId ? Number(item.warehouseId) : null,
          batchNo: item.batchNo || '',
          supplierId: item.supplierId ? Number(item.supplierId) : null,
          unitPrice: item.precisePrice === '' || item.precisePrice == null
            ? item.price === '' || item.price == null ? null : Number(item.price)
            : Number(item.precisePrice),
          taxIncludedPrice: form.value.invoiceRequired && item.priceBasis === 'included' && item.taxIncludedPrice !== '' && item.taxIncludedPrice != null
            ? Number(item.taxIncludedPrice) : null,
          taxRate: form.value.invoiceRequired ? Number(item.taxRate) || 0 : 0
        }))
      } : payload
      const response = await request({
        url: isAudit
          ? warehouseInboundMode.value
            ? `/purchase-orders/inbound/${id}/audit`
            : `/purchase-orders/${id}/audit`
          : applicationMode.value
            ? id ? `/purchase-inbound-applications/${id}` : '/purchase-inbound-applications'
            : id ? `/purchase-orders/${id}` : '/purchase-orders',
        method: isAudit ? 'POST' : id ? 'PUT' : 'POST',
        data
      })
      if (!response?.success) throw new Error(response?.message || '保存失败')
      savedSuccessfully = true
      savedDocumentId.value = response.id || response.purchaseOrder?.orderId || response.purchaseOrder?.id || id
      if (response.purchaseOrder) normalize(response.purchaseOrder)
      showNotice(warehouseInboundMode.value
        ? '采购审核通过，已生成采购订单并完成入库'
        : isAudit ? '采购申请已审核通过' : status === 'pending' ? '采购申请已提交审核' : '采购申请草稿已保存')
      redirectTimer = window.setTimeout(close, 500)
      return true
    } catch (error) {
      showNotice(error?.response?.data?.message || error.message || '保存采购申请失败', 'error')
      return false
    } finally {
      if (!savedSuccessfully) saving.value = false
    }
  }
  const clearForm = () => {
    if (readOnly.value || saving.value || lockRequestedItems.value) return
    closeProductDropdown()
    closeSupplierDropdown()
    const { orderNo, status, version, reviewHistory, paidAmount } = form.value
    form.value = { ...blankForm(), orderNo, status, version, reviewHistory, paidAmount }
    validation.dismissValidationHint()
  }
  const openPrint = () => { if (userStore.hasPerm('admin.inventory.stock_inbound.print')) printTemplateDialogOpen.value = true }
  const closePrintTemplateDialog = () => { printTemplateDialogOpen.value = false }
  const openPrintTemplate = (template, printer, autoPrint) => {
    if (!userStore.hasPerm('admin.inventory.stock_inbound.print')) return
    selectedPrintTemplate.value = template
    selectedPrintPrinter.value = printer
    printPreviewAutoPrint.value = autoPrint
    printTemplateDialogOpen.value = false
    printPreviewVisible.value = true
  }
  const closePrintPreview = () => {
    printPreviewVisible.value = false
    selectedPrintTemplate.value = null
    selectedPrintPrinter.value = null
    printPreviewAutoPrint.value = false
  }
  const selectedStoreName = computed(() => allStores.value.find(
    store => String(store.id) === String(form.value.storeId)
  )?.name || '')
  const printVariables = computed(() => {
    const items = form.value.items.filter(item => item.productId).map((item, index) => ({
      ...item,
      index: index + 1,
      name: item.goodsName,
      spec: item.specification,
      quantity: Number(!applicationMode.value && item.actualQuantity !== '' && item.actualQuantity != null
        ? item.actualQuantity : item.quantity) || 0,
      unitPrice: item.price
    }))
    const supplierNames = [...new Set(items.map(item => item.supplierName).filter(Boolean))]
    const warehouseNames = [...new Set(items.map(item => item.warehouseName).filter(Boolean))]
    return {
      ...form.value,
      documentNo: form.value.orderNo,
      documentDate: form.value.orderDate,
      orderNumber: form.value.orderNo,
      purchaseNumber: form.value.orderNo,
      purchaseDate: form.value.orderDate,
      storeName: selectedStoreName.value,
      supplierName: supplierNames.join('、'),
      warehouseName: warehouseNames.join('、'),
      totalQuantity: items.reduce((sum, item) => sum + item.quantity, 0),
      totalAmount: totalTaxIncludedAmount.value,
      totalTaxAmount: totalTaxAmount.value,
      totalTaxIncludedAmount: totalTaxIncludedAmount.value,
      items
    }
  })
  onMounted(async () => {
    window.addEventListener('resize', updateProductDropdownPosition)
    window.addEventListener('scroll', updateProductDropdownPosition, true)
    window.addEventListener('resize', updateSupplierDropdownPosition)
    window.addEventListener('scroll', updateSupplierDropdownPosition, true)
    try {
      const [storeData, supplierData, warehouseData, rawMaterialData, finishedProductData, unitData, stockData] = await Promise.all([
        request({ url: '/stores', method: 'GET' }),
        applicationMode.value ? Promise.resolve([]) : request({ url: '/suppliers', method: 'GET' }),
        request({ url: '/warehouses', method: 'GET' }),
        request({ url: '/raw-material-products', method: 'GET' }),
        request({ url: '/products', method: 'GET' }),
        request({ url: '/products/units/measurements', method: 'GET' }),
        applicationMode.value
          ? Promise.all([
              request({ url: '/stock-balances', method: 'GET', params: { type: 'raw-material' } }),
              request({ url: '/stock-balances', method: 'GET', params: { type: 'finished-product' } })
            ])
          : Promise.resolve([])
      ])
      const [personnelResult, bankAccountResult] = await Promise.allSettled([
        applicationMode.value ? Promise.resolve([]) : loadDocumentPersonnel('purchase'),
        applicationMode.value ? Promise.resolve(null) : request({ url: '/bank-accounts/options', method: 'GET' })
      ])
      const bankAccountData = bankAccountResult.status === 'fulfilled' ? bankAccountResult.value : null
      allStores.value = Array.isArray(storeData) ? storeData : []
      suppliers.value = Array.isArray(supplierData) ? supplierData.filter(item => item.status !== 'inactive') : []
      warehouses.value = Array.isArray(warehouseData) ? warehouseData.filter(item => item.status !== 'inactive') : []
      rawMaterialProducts.value = Array.isArray(rawMaterialData) ? rawMaterialData.filter(item => item.enabled !== false) : []
      finishedProducts.value = Array.isArray(finishedProductData) ? finishedProductData.filter(item => item.enabled !== false) : []
      units.value = Array.isArray(unitData) ? unitData : []
      stockBalances.value = stockData.flatMap(entries => Array.isArray(entries) ? entries : [])
      personnelUnavailable.value = personnelResult.status === 'rejected'
      employees.value = personnelResult.value ?? []
      bankAccounts.value = Array.isArray(bankAccountData?.data)
        ? bankAccountData.data
        : (Array.isArray(bankAccountData?.items) ? bankAccountData.items : [])
      form.value.creator = currentCreatorName.value
      if (props.documentId) {
        const url = warehouseInboundMode.value
          ? `/purchase-orders/inbound/${props.documentId}`
          : `/purchase-orders/${props.documentId}`
        normalize(await request({ url, method: 'GET' }))
      }
    } catch (error) {
      loadFailed.value = true
      showNotice(error?.response?.data?.message || error.message || '加载采购申请资料失败', 'error')
    } finally {
      loading.value = false
    }
  })
  onBeforeUnmount(() => {
    window.clearTimeout(noticeTimer)
    window.clearTimeout(redirectTimer)
    window.clearTimeout(productBlurTimer)
    window.removeEventListener('resize', updateProductDropdownPosition)
    window.removeEventListener('scroll', updateProductDropdownPosition, true)
    window.removeEventListener('resize', updateSupplierDropdownPosition)
    window.removeEventListener('scroll', updateSupplierDropdownPosition, true)
    productInputRefs.clear()
    supplierInputRefs.clear()
  })
  return {
    ...validation, config, form, loading, loadFailed, saving, readOnly, auditMode, applicationMode, warehouseInboundMode, lockRequestedItems, statusLabel,
    stores, selectedStoreName, suppliers, filteredWarehouses, products, savedDocumentId, notice, totalQuantity, totalActualQuantity, totalAmount, totalTaxAmount, totalTaxIncludedAmount,
    currentCreatorName, creatorNameStyle, purchasePeople, personnelUnavailable, storeBankAccounts,
    supplierPayable, purchaseOrderPayable, currentPayable,
    selectedProduct, variantsForItem, onVariantChange, filteredProducts, categoriesForItem, addRow, removeRow, onProductChange, onProductInput, selectProduct,
    showProductDropdown, hideProductDropdown, closeProductDropdown, activeProductRow, focusedRow,
    productDropdownRef, productDropdownStyle, setProductInputRef, setProductDropdownRef,
    getUnitName, getProductStock,
    supplierDropdownOpen, supplierSearch, supplierPage, paginatedSuppliers, supplierTotalPages,
    focusedSupplierRow, supplierDropdownStyle, setSupplierInputRef, setSupplierDropdownRef,
    openSupplierDropdown, hideSupplierDropdown, closeSupplierDropdown,
    handleSupplierSearchInput, selectSupplier, changeSupplierPage,
    onCategoryChange,
    onItemWarehouseChange, onStoreChange, onDateChange, onExpectedDateInput, restoreDraft,
    visiblePaymentAccountId, selectedPaymentAccount, paymentBalanceVisible, accountBalanceLoading,
    markPaymentAmountManual, onPaymentMethodChange, hidePaymentAccountBalance, togglePaymentAccountBalance,
    validateForm, invoiceAmountsRequired, save, clearForm, close,
    printTemplateDialogOpen, printPreviewVisible, selectedPrintTemplate, selectedPrintPrinter, printPreviewAutoPrint,
    openPrint, closePrintTemplateDialog, closePrintPreview, printVariables,
    printNumber: computed(() => form.value.orderNo),
    previewSelectedPrintTemplate: (template, printer) => openPrintTemplate(template, printer, false),
    printSelectedPrintTemplate: (template, printer) => openPrintTemplate(template, printer, true),
    onQuantityInput: index => calculateRow(form.value.items[index]),
    onActualQuantityInput: index => calculateRow(form.value.items[index]),
    onPriceInput: index => {
      const item = form.value.items[index]
      item.precisePrice = ''
      item.priceBasis = 'exclusive'
      calculateRow(item)
    },
    onTaxRateInput: index => calculateRow(form.value.items[index]),
    onIncludedPriceInput: index => {
      const item = form.value.items[index]
      item.priceBasis = 'included'
      if (item.taxIncludedPrice === '' || item.taxIncludedPrice == null) {
        item.price = ''
        item.precisePrice = ''
      } else {
        item.precisePrice = Number(item.taxIncludedPrice) * 100 / (100 + (Number(item.taxRate) || 0))
        item.price = Number(item.precisePrice.toFixed(4))
      }
      calculateRow(item)
    }
  }
}
