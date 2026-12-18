import assert from 'node:assert/strict'
import test from 'node:test'
import { indexPurchaseProducts, indexPurchaseStock, searchPurchaseProducts, selectPurchaseVariant } from './purchaseProductLookup.js'

const raw = { id: 9, productType: 'raw-material', code: 'RM9', name: '螺丝', specification: 'M8', stock: 18 }
const finished = { id: 9, productType: 'finished-product', name: '套件', currentStock: 6 }

test('采购选品默认第一可用属性，属性与商品规格独立保存', () => {
  const small = { id: 1, name: '3cm' }
  const large = { id: 2, name: '5cm' }
  const disabled = { id: 3, name: '7cm', enabled: false }
  const product = { ...finished, specification: '标准件', enableAttributes: true, attributeCombinations: [small, large, disabled] }
  const item = { variantId: '2', specification: '旧商品规格' }
  selectPurchaseVariant(item, product)
  assert.deepEqual(item, { variantId: '1', variantName: '3cm', specification: '标准件', variantRequired: false })
  selectPurchaseVariant(item, product, '1')
  assert.deepEqual(item, { variantId: '1', variantName: '3cm', specification: '标准件', variantRequired: false })
  selectPurchaseVariant(item, { ...product, attributeStockMerged: false }, '')
  assert.deepEqual(item, { variantId: '', variantName: '', specification: '标准件', variantRequired: true })
  selectPurchaseVariant(item, { ...product, attributeCombinations: [large, disabled] })
  assert.deepEqual(item, { variantId: '2', variantName: '5cm', specification: '标准件', variantRequired: false })
  selectPurchaseVariant(item, { ...product, enableAttributes: false })
  assert.deepEqual(item, { variantId: '', variantName: '', specification: '标准件', variantRequired: false })
  const { entries } = indexPurchaseProducts([product])
  assert.deepEqual(searchPurchaseProducts(entries, '3CM'), [product])
  assert.deepEqual(searchPurchaseProducts(entries, '7cm'), [])
})

test('按规格显示同一仓库库存，其他候选商品仍显示各自总库存', () => {
  const line = { storeId: 1, warehouseId: 2, productId: 9, productType: finished.productType, variantId: '1', quantity: 50 }
  const stock = indexPurchaseStock([
    line, { ...line, variantId: 2, quantity: 30 }, { ...line, warehouseId: 3 },
    { ...line, productType: raw.productType, variantId: 0, quantity: 8 }
  ], 1)
  assert.equal(stock({ ...finished, attributeStockMerged: false }, line), 50)
  assert.equal(stock({ ...finished, attributeStockMerged: false }, { ...line, variantId: '2' }), 30)
  assert.equal(stock(finished, line), 80)
  assert.equal(stock(finished, { ...line, variantId: '' }), 80)
  assert.equal(stock(raw, line), 8)
  assert.equal(indexPurchaseStock([], 1)({ ...finished, attributeStockMerged: false }, line), 0)
})

test('采购筛选匹配编码、名称和规格，区分同号原料与成品，兼容旧申请的空类型', () => {
  const index = indexPurchaseProducts([raw, finished, { ...raw, id: 10, enabled: false }])
  assert.equal(index.selected({ productId: '9', productType: '' }), raw)
  assert.equal(index.selected({ productId: '9', productType: 'finished-product' }), finished)
  assert.equal(index.selected({ productId: '10' }), undefined)
  assert.deepEqual(searchPurchaseProducts(index.entries, ' rm9 '), [raw])
  assert.deepEqual(searchPurchaseProducts(index.entries, '螺'), [raw])
  assert.deepEqual(searchPurchaseProducts(index.entries, 'm8'), [raw])
  assert.deepEqual(searchPurchaseProducts(index.entries, '套件'), [finished])
  assert.deepEqual(searchPurchaseProducts(index.entries, ''), [raw, finished])
  assert.deepEqual(searchPurchaseProducts(index.entries, 'RM9 螺'), [])
})

test('采购候选按原顺序最多显示 80 条，后面的商品仍能按关键词搜到', () => {
  const products = Array.from({ length: 100 }, (_, id) => ({ ...raw, id, code: 'RM-' + id }))
  const { entries } = indexPurchaseProducts(products)
  assert.deepEqual(searchPurchaseProducts(entries, '螺丝'), products.slice(0, 80))
  assert.deepEqual(searchPurchaseProducts(entries, 'rm-99'), [products[99]])
})

test('库存按类型、门店和仓库汇总多批次，库存接口无数据时才使用商品库存', () => {
  const line = { storeId: 1, warehouseId: 2, productId: 9, productType: raw.productType, quantity: 8 }
  const balances = [
    line, { ...line, quantity: '1.5' }, { ...line, quantity: -1 },
    { ...line, warehouseId: 3 }, { ...line, productType: finished.productType },
    { ...line, storeId: 2, quantity: 12 }, { ...line, productId: 10 }
  ]
  const stock = indexPurchaseStock(balances, '1')
  assert.equal(stock(raw, { warehouseId: '2' }), 8.5)
  assert.equal(stock(finished, { warehouseId: 2 }), 8)
  assert.equal(stock(raw), 16.5)
  assert.equal(stock(finished, { warehouseId: 3 }), 0)
  assert.equal(indexPurchaseStock(balances, 2)(raw), 12)
  assert.equal(indexPurchaseStock(balances, '')(raw), 28.5)
  assert.equal(indexPurchaseStock(balances, 3)(raw), 0)
  assert.equal(indexPurchaseStock([], 1)(raw), 18)
  assert.equal(indexPurchaseStock([], 1)(finished), 6)
})
