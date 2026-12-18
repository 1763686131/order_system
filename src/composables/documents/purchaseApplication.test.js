import assert from 'node:assert/strict'
import test from 'node:test'
import {
  purchaseApplicationPayload, purchaseOrderPayload, purchasePayload, validatePurchase, validatePurchaseApplication, validatePurchaseOrder
} from './documentModels.js'

const request = {
  storeId: '1', orderDate: '2026-12-15', expectedDate: '2026-12-22', creator: '仓库',
  items: [{ productId: '9', goodsName: '物料', warehouseId: '1', quantity: 800, remark: '改数量' }]
}

test('采购和收货按行保留规格，漏选规格定位到该行的规格栏', () => {
  const item = { ...request.items[0], productType: 'finished-product', variantRequired: true, batchNo: 'A', price: 1 }
  const form = { ...request, documentDate: request.orderDate, warehouseId: 1, items: [item] }
  for (const validate of [validatePurchaseApplication, validatePurchase]) {
    let field = ''
    assert.match(validate(form, key => { field = key }), /规格/)
    assert.equal(field, 'item-spec-0')
  }
  form.items = [{ ...item, variantId: '8', specification: '3cm' }, { ...item, variantId: '9', specification: '5cm' }]
  for (const payload of [purchaseApplicationPayload, purchaseOrderPayload, purchasePayload]) {
    assert.deepEqual(payload(form).items.map(row => [row.variantId, row.specification]), [[8, '3cm'], [9, '5cm']])
  }
  const partial = { ...form, purchaseOrderId: 1, items: [form.items[0], { ...item, quantity: '' }] }
  assert.equal(validatePurchase(partial), '')
  assert.deepEqual(purchasePayload(partial).items.map(row => row.variantId), [8])
})

test('退回重提和新建采购申请使用相同字段，忽略旧审核数据', () => {
  const edited = {
    ...request, version: 4, orderNo: 'CG001', status: 'rejected', invoiceRequired: true,
    currentPayment: 100, paymentMethod: 'bank_transfer', paymentAccountId: '',
    items: [{ ...request.items[0], orderItemId: 2, actualQuantity: 950, supplierId: '1',
      price: 10, taxRate: 13, taxIncludedPrice: '', taxIncludedAmount: '' }, { productId: '' }]
  }
  assert.equal(validatePurchaseApplication(edited), '')
  const payload = purchaseApplicationPayload(edited)
  assert.deepEqual(payload, { ...purchaseApplicationPayload(request), version: 4 })
  assert.equal(payload.status, 'pending')
  assert.equal(payload.items[0].orderedQty, 800)
  for (const key of ['invoiceRequired', 'paymentAccountId', 'currentPayment', 'paymentMethod']) {
    assert.ok(!(key in payload))
  }
  for (const key of ['actualPurchaseQty', 'supplierId', 'unitPrice', 'taxIncludedPrice', 'taxRate']) {
    assert.ok(!(key in payload.items[0]))
  }
  assert.equal(purchaseApplicationPayload(edited, 'draft').status, 'draft')
  assert.match(validatePurchaseApplication({ ...edited, items: [{ productId: '9', quantity: 0 }] }), /申请数量/)
})

test('采购审核保留实际采购数量、供应商和发票校验', () => {
  const item = { ...request.items[0], orderItemId: 3, actualQuantity: 750, supplierId: '1',
    price: 10, priceBasis: 'included', taxRate: 13 }
  const audit = { ...request, invoiceRequired: true, items: [item] }
  assert.match(validatePurchaseOrder(audit, true), /含税单价/)
  Object.assign(item, { taxIncludedPrice: 11.3, taxIncludedAmount: 8475 })
  assert.equal(validatePurchaseOrder(audit, true), '')
  const payload = purchaseOrderPayload(audit)
  assert.equal(payload.invoiceRequired, true)
  const [line] = payload.items
  assert.deepEqual([line.orderItemId, line.orderedQty, line.actualPurchaseQty, line.supplierId, line.taxIncludedPrice],
    [3, 800, 750, 1, 11.3])
})
