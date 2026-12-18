import DecimalJs from 'decimal.js'

const Decimal = DecimalJs.clone({ precision: 28, rounding: DecimalJs.ROUND_HALF_UP })

export const DOCUMENT_TYPES = Object.freeze({
  sale: { title: '销售订单', partyLabel: '客户', partyField: 'customerId', dateField: 'orderDate', numberField: 'orderNumber', remarkField: 'orderRemark', specField: 'spec', includedField: 'totalAmount', printType: 'sale', showPackages: true },
  'sale-return': { title: '销售退货单', partyLabel: '客户', partyField: 'customerId', dateField: 'returnDate', numberField: 'returnNumber', remarkField: 'remark', specField: 'specification', includedField: 'taxIncludedAmount', printType: 'return', showPackages: true },
  purchase: { title: '进货单', partyLabel: '供应商', partyField: 'supplierId', dateField: 'documentDate', numberField: 'documentNo', remarkField: 'remark', specField: 'specification', includedField: 'taxIncludedAmount', printType: 'purchase', showPackages: false },
  'purchase-order': { title: '采购申请', dateLabel: '申请日期', dateField: 'orderDate', numberField: 'orderNo', remarkField: 'remark', specField: 'specification', showPackages: false },
  'purchase-return': { title: '采购退货单', partyLabel: '供应商', partyField: 'supplierId', dateLabel: '退货日期', dateField: 'businessDate', numberField: 'documentNo', remarkField: 'remark', showPackages: false }
})

export const DOCUMENT_ACTIONS = ['create', 'edit', 'copy', 'view', 'audit']
export const localDate = () => {
  const now = new Date()
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
}
export const money = value => Number(value || 0).toFixed(2)
export const isLockedInbound = status => ['reviewed', 'posted', 'cancelled', 'red-flushed'].includes(status)
// Keep inbound wire fields separate from sales/return fields, even where labels match.
export function purchasePayload(form) {
  const type = form.type === 'finished-product' ? 'finished-product' : 'raw-material'
  return {
    documentNo: form.documentNo,
    documentDate: form.documentDate,
    type,
    documentSource: form.purchaseOrderId ? 'purchase-order' : 'other',
    settlementType: form.purchaseOrderId ? 'none' : 'pending_supplier',
    settlementRemark: form.settlementRemark || '',
    ...(form.version ? { version: form.version } : {}),
    storeId: Number(form.storeId),
    supplierId: form.purchaseOrderId && type === 'raw-material' && form.supplierId ? Number(form.supplierId) : null,
    purchaseOrderId: form.purchaseOrderId ? Number(form.purchaseOrderId) : null,
    ...(form.purchaseOrderId && form.purchaseOrderVersion != null ? { purchaseOrderVersion: form.purchaseOrderVersion } : {}),
    warehouseId: Number(form.warehouseId),
    inspector: form.inspector,
    qualityNo: form.qualityNo,
    remark: form.remark,
    attachments: form.attachments || [],
    status: 'draft',
    items: form.items.filter(item => item.productId && (!form.purchaseOrderId || Number(item.quantity) > 0)).map(item => ({
      productId: Number(item.productId),
      variantId: item.variantId ? Number(item.variantId) : 0,
      variantName: item.variantName || '',
      productType: item.productType || type,
      purchaseOrderItemId: item.purchaseOrderItemId ? Number(item.purchaseOrderItemId) : null,
      warehouseId: Number(item.warehouseId || form.warehouseId),
      code: item.productCode,
      name: item.goodsName,
      specification: item.specification,
      unit: item.unit,
      ...(form.purchaseOrderId ? { expectedQty: Number(item.expectedQty) } : {}),
      receivedQty: Number(item.quantity),
      unitPrice: item.precisePrice !== '' && item.precisePrice != null
        ? Number(item.precisePrice)
        : item.price === '' || item.price == null ? null : Number(item.price),
      taxIncludedPrice: form.taxEnabled && item.priceBasis === 'included' && item.taxIncludedPrice !== '' && item.taxIncludedPrice != null
        ? Number(item.taxIncludedPrice) : null,
      taxRate: form.taxEnabled ? Number(item.taxRate) || 0 : 0,
      batchNo: item.batchNo,
      binCode: item.binCode,
      remark: item.remark
    }))
  }
}

export function validatePurchase(form, onInvalid = () => {}) {
  const invalid = (key, message) => { onInvalid(key, message); return message }
  const isRawMaterial = form.type !== 'finished-product'
  const itemLabel = isRawMaterial ? '物料' : '商品'
  if (!form.storeId) return invalid('storeId', '请选择门店。')
  if (!form.warehouseId) return invalid('warehouseId', '请选择仓库。')
  if (!form.documentDate) return invalid('documentDate', '请选择单据日期。')
  const items = form.items.filter(item => item.productId)
  if (!items.length) return invalid('item-product-0', `请至少选择一条${itemLabel}。`)
  const linked = Boolean(form.purchaseOrderId)
  for (const [index, item] of form.items.entries()) {
    if (!item.productId) continue
    const quantity = Number(item.quantity)
    if (!Number.isFinite(quantity) || quantity < 0 || (!linked && quantity === 0)) {
      return invalid(`item-quantity-${index}`, '请填写有效的实收数量。')
    }
    if (linked && quantity === 0) continue
    if (item.variantRequired && !item.variantId) return invalid(`item-spec-${index}`, '请选择商品属性。')
    if (!item.batchNo?.trim()) return invalid(`item-batch-${index}`, `请填写${itemLabel}的批次号。`)
    if (form.purchaseOrderId && (!Number.isFinite(Number(item.price)) || Number(item.price) < 0)) return invalid(`item-price-${index}`, '单价必须为非负数。')
    if (form.taxEnabled && (!Number.isFinite(Number(item.taxRate)) || Number(item.taxRate) < 0 || Number(item.taxRate) > 100)) return invalid(`item-tax-${index}`, '税率必须在 0 到 100 之间。')
  }
  if (linked && !items.some(item => Number(item.quantity) > 0)) return invalid('item-quantity-0', '请至少填写一项本次实收数量。')
  const unmatchedIndex = form.items.findIndex(item => item.goodsName && !item.productId)
  if (unmatchedIndex !== -1) return invalid(`item-product-${unmatchedIndex}`, `请从${itemLabel}列表选择有效${itemLabel}。`)
  return ''
}

function applicationHeader(form, status) {
  return {
    ...(form.version != null ? { version: form.version } : {}),
    orderDate: form.orderDate,
    expectedDate: form.expectedDate,
    storeId: Number(form.storeId),
    creator: form.creator || '',
    remark: form.remark,
    status
  }
}

function applicationLine(item) {
  return {
    productType: item.productType || 'raw-material',
    productId: Number(item.productId),
    variantId: item.variantId ? Number(item.variantId) : 0,
    variantName: item.variantName || '',
    productCode: item.productCode,
    productName: item.goodsName,
    categoryId: item.categoryId ? Number(item.categoryId) : null,
    categoryName: item.categoryName || '',
    warehouseId: item.warehouseId ? Number(item.warehouseId) : null,
    specification: item.specification,
    unit: item.unit,
    orderedQty: Number(item.quantity),
    remark: item.remark
  }
}

export function purchaseApplicationPayload(form, status = 'pending') {
  return {
    ...applicationHeader(form, status),
    items: form.items.filter(item => item.productId).map(applicationLine)
  }
}

export function purchaseOrderPayload(form, status = 'pending') {
  const hasValue = value => value !== '' && value != null
  return {
    ...applicationHeader(form, status),
    orderNo: form.orderNo,
    supplierId: null,
    purchaser: form.purchaser || '',
    paymentAmount: hasValue(form.paymentAmount) ? Number(form.paymentAmount) : null,
    otherFees: hasValue(form.otherFees) ? Number(form.otherFees) : 0,
    settlementAccount: form.settlementAccount || '',
    invoiceRequired: Boolean(form.invoiceRequired),
    paymentMethod: form.paymentMethod || '',
    paymentAccountId: form.paymentAccountId ? Number(form.paymentAccountId) : null,
    currentPayment: hasValue(form.currentPayment) ? Number(form.currentPayment) : 0,
    items: form.items.filter(item => item.productId).map(item => ({
      ...applicationLine(item),
      orderItemId: item.orderItemId,
      actualPurchaseQty: hasValue(item.actualQuantity) ? Number(item.actualQuantity) : null,
      supplierId: item.supplierId ? Number(item.supplierId) : null,
      unitPrice: hasValue(item.precisePrice) ? Number(item.precisePrice) : hasValue(item.price) ? Number(item.price) : null,
      taxIncludedPrice: form.invoiceRequired && item.priceBasis === 'included' && hasValue(item.taxIncludedPrice)
        ? Number(item.taxIncludedPrice) : null,
      taxRate: form.invoiceRequired ? Number(item.taxRate) || 0 : 0,
      amount: hasValue(item.amount) ? Number(item.amount) : null
    }))
  }
}

export function validatePurchaseApplication(form, onInvalid = () => {}) {
  const invalid = (key, message) => { onInvalid(key, message); return message }
  if (!form.storeId) return invalid('storeId', '请选择申请门店。')
  if (!form.orderDate) return invalid('documentDate', '请填写申请日期。')
  if (!form.items.some(item => item.productId)) return invalid('item-product-0', '请至少选择一条商品。')
  for (const [index, item] of form.items.entries()) {
    if (!item.productId) continue
    if (item.variantRequired && !item.variantId) return invalid(`item-spec-${index}`, '请选择商品属性。')
    if (!Number.isFinite(Number(item.quantity)) || Number(item.quantity) <= 0) return invalid(`item-quantity-${index}`, '申请数量必须大于 0。')
  }
  return ''
}

export function validatePurchaseOrder(form, audit = false, onInvalid = () => {}) {
  const applicationError = validatePurchaseApplication(form, onInvalid)
  if (applicationError) return applicationError
  const invalid = (key, message) => { onInvalid(key, message); return message }
  const hasValue = value => value !== '' && value != null
  if (hasValue(form.paymentAmount) && (!Number.isFinite(Number(form.paymentAmount)) || Number(form.paymentAmount) < 0)) {
    return invalid('paymentAmount', '折后金额必须为非负数。')
  }
  if (hasValue(form.otherFees) && (!Number.isFinite(Number(form.otherFees)) || Number(form.otherFees) < 0)) {
    return invalid('otherFees', '其它费用必须为非负数。')
  }
  if (hasValue(form.currentPayment) && (!Number.isFinite(Number(form.currentPayment)) || Number(form.currentPayment) < 0)) {
    return invalid('currentPayment', '已付金额必须为非负数。')
  }
  if (Number(form.currentPayment || 0) > 0 && !form.paymentMethod) return invalid('paymentMethod', '填写已付金额时请选择付款方式。')
  if (Number(form.currentPayment || 0) > 0 && form.paymentMethod === 'bank_transfer' && !form.paymentAccountId) {
    return invalid('paymentAccountId', '请选择对公付款账户。')
  }
  if (Number(form.currentPayment || 0) > 0 && form.paymentMethod === 'other' && !String(form.settlementAccount || '').trim()) {
    return invalid('settlementAccount', '请填写其它付款方式说明。')
  }
  for (const [index, item] of form.items.entries()) {
    if (!item.productId) continue
    if (audit && !hasValue(item.actualQuantity)) return invalid(`item-actual-quantity-${index}`, '审核前请为每项物料补充实际采购数量。')
    if (hasValue(item.actualQuantity) && (!Number.isFinite(Number(item.actualQuantity)) || Number(item.actualQuantity) <= 0)) {
      return invalid(`item-actual-quantity-${index}`, '实际采购数量必须大于 0。')
    }
    if (audit && !item.supplierId) return invalid(`item-supplier-${index}`, '审核前请为每项物料补充采购供应商。')
    if (audit && !hasValue(item.price)) return invalid(`item-price-${index}`, '审核前请为每项物料补充采购单价。')
    if (hasValue(item.price) && (!Number.isFinite(Number(item.price)) || Number(item.price) < 0)) return invalid(`item-price-${index}`, '采购单价必须为非负数。')
    if (form.invoiceRequired && (!Number.isFinite(Number(item.taxRate)) || Number(item.taxRate) < 0 || Number(item.taxRate) > 100)) return invalid(`item-tax-${index}`, '税点必须在 0 到 100 之间。')
    if (form.invoiceRequired) {
      if (!hasValue(item.taxIncludedPrice)) return invalid(`item-included-price-${index}`, '需要发票时请填写含税单价。')
      if (!Number.isFinite(Number(item.taxIncludedPrice)) || Number(item.taxIncludedPrice) < 0) {
        return invalid(`item-included-price-${index}`, '含税单价必须为非负数。')
      }
      if (!hasValue(item.taxIncludedAmount)) return invalid(`item-included-amount-${index}`, '需要发票时请填写含税单价和数量，以计算含税金额。')
      if (!Number.isFinite(Number(item.taxIncludedAmount)) || Number(item.taxIncludedAmount) < 0) {
        return invalid(`item-included-amount-${index}`, '含税金额必须为非负数。')
      }
    }
    if (hasValue(item.amount) && (!Number.isFinite(Number(item.amount)) || Number(item.amount) < 0)) return invalid(`item-amount-${index}`, '金额必须为非负数。')
  }
  return ''
}

export function inboundAmounts(item, taxEnabled) {
  const decimal = value => {
    if (value === '' || value == null) return new Decimal(0)
    const number = Number(value)
    return Number.isFinite(number) ? new Decimal(String(value)) : new Decimal(0)
  }
  if (taxEnabled && item.priceBasis === 'included' && item.taxIncludedPrice !== '' && item.taxIncludedPrice != null) {
    const includedAmount = decimal(item.quantity).times(decimal(item.taxIncludedPrice))
    const taxRate = decimal(item.taxRate)
    const amount = includedAmount.times(100).div(Decimal(100).plus(taxRate))
      .toDecimalPlaces(2, Decimal.ROUND_HALF_UP).toNumber()
    const taxIncludedAmount = includedAmount.toDecimalPlaces(2, Decimal.ROUND_HALF_UP).toNumber()
    const taxAmount = decimal(taxIncludedAmount).minus(decimal(amount))
      .toDecimalPlaces(2, Decimal.ROUND_HALF_UP).toNumber()
    return { amount, taxAmount, taxIncludedAmount, taxIncludedPrice: decimal(item.taxIncludedPrice).toNumber() }
  }
  const base = decimal(item.quantity).times(decimal(item.price))
  const amount = base.toDecimalPlaces(2, Decimal.ROUND_HALF_UP).toNumber()
  const taxRate = taxEnabled ? decimal(item.taxRate) : Decimal(0)
  const taxAmount = base.times(taxRate).div(100)
    .toDecimalPlaces(2, Decimal.ROUND_HALF_UP).toNumber()
  const taxIncludedAmount = decimal(amount).plus(decimal(taxAmount))
    .toDecimalPlaces(2, Decimal.ROUND_HALF_UP).toNumber()
  const taxIncludedPrice = decimal(item.price).times(Decimal(1).plus(taxRate.div(100))).toDecimalPlaces(4).toNumber()
  return { amount, taxAmount, taxIncludedAmount, taxIncludedPrice }
}

export const purchaseReturnStatusLabels = {
  draft: '草稿', audited: '已审核', reversed: '已反审核', cancelled: '已取消'
}

export function purchaseReturnOriginalCost(item) {
  const unitPriceCents = Math.round(Number(item.originalUnitPrice || 0) * 100)
  return Math.round(unitPriceCents * Number(item.quantity || 0)) / 100
}

export function purchaseReturnPayload(form) {
  return {
    supplierId: Number(form.supplierId),
    storeId: Number(form.storeId),
    businessDate: form.businessDate,
    remark: form.remark || '',
    ...(form.version ? { version: form.version } : {}),
    items: form.items.filter(item => item.inboundItemId).map(item => ({
      inboundItemId: Number(item.inboundItemId),
      quantity: Number(item.quantity),
      returnAmount: Number(item.returnAmount),
      differenceReason: item.differenceReason?.trim() || ''
    }))
  }
}

export function validatePurchaseReturn(form, sources, onInvalid = () => {}) {
  const invalid = (key, message) => { onInvalid(key, message); return message }
  const hasValue = value => value !== '' && value != null
  if (!form.storeId) return invalid('storeId', '请选择门店。')
  if (!form.supplierId) return invalid('supplierId', '请选择供应商。')
  if (!form.businessDate) return invalid('documentDate', '请选择退货日期。')
  const items = form.items.filter(item => item.inboundItemId)
  if (!items.length) return invalid('item-source-0', '请至少选择一条来源入库明细。')
  if (items.length > 300) return invalid('item-source-0', '退货明细不能超过 300 项。')
  const seen = new Set()
  for (const [index, item] of form.items.entries()) {
    if (!item.inboundItemId) {
      if (hasValue(item.quantity) || hasValue(item.returnAmount) || item.differenceReason?.trim()) {
        return invalid(`item-source-${index}`, '请先选择来源入库明细。')
      }
      continue
    }
    const source = sources.find(row => Number(row.inboundItemId) === Number(item.inboundItemId))
    if (!source) return invalid(`item-source-${index}`, '来源入库明细已不可退，请刷新批次后重新选择。')
    if (seen.has(Number(item.inboundItemId))) return invalid(`item-source-${index}`, '同一入库明细不能重复选择。')
    seen.add(Number(item.inboundItemId))
    if (!hasValue(item.quantity) || !Number.isFinite(Number(item.quantity)) || Number(item.quantity) <= 0) {
      return invalid(`item-quantity-${index}`, '退货数量必须大于 0。')
    }
    if (Number(item.quantity) > Number(source.availableQuantity)) {
      return invalid(`item-quantity-${index}`, '退货数量不能超过该批次可退数量或当前库存。')
    }
    if (!hasValue(item.returnAmount) || !Number.isFinite(Number(item.returnAmount)) || Number(item.returnAmount) < 0) {
      return invalid(`item-return-amount-${index}`, '确认退货金额必须为非负数。')
    }
    if (Math.round(purchaseReturnOriginalCost({ originalUnitPrice: source.originalUnitPrice, quantity: item.quantity }) * 100) !== Math.round(Number(item.returnAmount) * 100)
      && !item.differenceReason?.trim()) {
      return invalid(`item-difference-${index}`, '退货金额与原成本不一致时必须填写差异原因。')
    }
  }
  return ''
}
