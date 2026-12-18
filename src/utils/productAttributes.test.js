import assert from 'node:assert/strict'
import test from 'node:test'
import { productVariants, productVariantRequired, productAttributesLabel } from './productAttributes.js'
import { getSalesStock } from './salesStock.js'

const product = {
  id: 12, enableAttributes: true,
  attributeCombinations: [
    { id: 1, name: '草莓', stockByWarehouse: [{ storeId: 1, warehouseId: 2, availableQuantity: 15 }] },
    { id: 2, name: '香橙' }, { id: 3, name: '停用', enabled: false }
  ],
  stockByWarehouse: [{ storeId: 1, warehouseId: 2, availableQuantity: 100 }]
}

test('客户常购属性优先，平频保持商品设置顺序并过滤停用属性', () => {
  assert.deepEqual(productVariants(product, { 12: { 2: 4, 1: 1 } }).map(row => row.id), [2, 1])
  assert.deepEqual(productVariants(product, { 12: { 2: 4, 1: 4 } }).map(row => row.id), [1, 2])
  assert.equal(productAttributesLabel(product), '草莓、香橙')
  assert.equal(productAttributesLabel({ ...product, enableAttributes: false }), '无')
})

test('合并时可选无并读取商品共享库存，分开时必选且仅读取所选属性库存', () => {
  assert.equal(productVariantRequired(product), false)
  assert.equal(getSalesStock(product, 1, 2, 1), 100)
  const separate = { ...product, attributeStockMerged: false }
  assert.equal(productVariantRequired(separate), true)
  assert.equal(getSalesStock(separate, 1, 2, 1), 15)
  assert.equal(getSalesStock(separate, 1, 2, 2), 0)
  assert.equal(productVariantRequired({ ...separate, enableAttributes: false }), false)
})
