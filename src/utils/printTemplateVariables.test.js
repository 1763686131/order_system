import assert from 'node:assert/strict'
import { test } from 'node:test'
import { printBusinessTypes, printTemplateSampleData } from './printTemplateDefaults.js'
import {
  getPrintTemplateSampleData,
  getPrintTemplateTestData,
  getPrintTemplateVariables
} from './printTemplateVariables.js'

test('each document type supplies sample values for every available field', () => {
  for (const { value: type } of printBusinessTypes) {
    const data = getPrintTemplateSampleData(type)
    const groups = getPrintTemplateVariables(type)
    assert.ok(groups.length, type)
    for (const group of groups) {
      const source = group.isArray ? data[group.id][0] : data
      for (const field of group.children) {
        assert.notEqual(source[field.id], undefined, type + '.' + field.id)
      }
    }
  }
  assert.deepEqual(getPrintTemplateSampleData('sale'), printTemplateSampleData)
  assert.deepEqual(getPrintTemplateSampleData('unknown'), printTemplateSampleData)
})

test('purchase and return fields match their actual print data and tax semantics', () => {
  const purchase = getPrintTemplateSampleData('purchase')
  assert.ok(purchase.supplierName)
  assert.ok(purchase.purchaseNumber)
  assert.equal(purchase.customerName, undefined)
  assert.equal(purchase.shouldReceive, undefined)
  assert.equal(purchase.totalTaxAmount, 162.5)
  assert.equal(purchase.totalTaxIncludedAmount, 1412.5)
  assert.equal(purchase.items[0].taxIncludedAmount, 1412.5)
  const returned = getPrintTemplateSampleData('return')
  assert.ok(returned.returnNumber)
  assert.ok(returned.originalOrderNumber)
  assert.equal(returned.orderNumber, undefined)
  assert.equal(returned.refundAmount + returned.writeoffAmount, returned.returnAmount)
})

test('old non-sales templates discard inherited sales samples and irrelevant fields', () => {
  for (const { value: type } of printBusinessTypes.filter(type => type.value !== 'sale')) {
    const legacy = getPrintTemplateTestData(type, { testData: printTemplateSampleData })
    assert.deepEqual(legacy, getPrintTemplateSampleData(type), type)
    assert.equal(legacy.shouldReceive, undefined, type)
    assert.equal(legacy.customerReceivable, undefined, type)
  }
})

test('template-specific test values survive legacy cleanup and repeated loading', () => {
  const custom = {
    ...printTemplateSampleData,
    supplierName: '自定义供应商',
    customTitle: '采购测试',
    totalAmount: 2000,
    items: [{ ...printTemplateSampleData.items[0], goodsName: '自定义采购商品', customColumn: '自定义列' }]
  }
  const cleaned = getPrintTemplateTestData('purchase', { testData: custom })
  assert.equal(cleaned.supplierName, custom.supplierName)
  assert.equal(cleaned.totalAmount, 2000)
  assert.equal(cleaned.customTitle, custom.customTitle)
  assert.equal(cleaned.items[0].goodsName, custom.items[0].goodsName)
  assert.equal(cleaned.items[0].customColumn, '自定义列')
  assert.equal(cleaned.items[0].totalAmount, undefined)
  assert.equal(cleaned.items[0].taxIncludedAmount, 1412.5)
  assert.deepEqual(getPrintTemplateTestData('purchase', {
    testData: cleaned,
    ext: { businessType: 'purchase' }
  }), cleaned)
  const saved = { ...cleaned, currentPayment: 1250, items: [] }
  assert.deepEqual(getPrintTemplateTestData('purchase', {
    testData: saved,
    ext: { businessType: 'purchase' }
  }), saved)
})

test('changing document type replaces the previous test data and returns isolated values', () => {
  const data = getPrintTemplateSampleData('sale')
  const design = { testData: data, ext: { businessType: 'sale' } }
  assert.deepEqual(getPrintTemplateTestData('return', design), getPrintTemplateSampleData('return'))
  const variables = getPrintTemplateVariables('purchase')
  variables[0].children[0].label = 'changed'
  data.items[0].goodsName = 'changed'
  assert.equal(getPrintTemplateSampleData('sale').items[0].goodsName, '示例商品')
  assert.equal(getPrintTemplateVariables('purchase')[0].children[0].label, '采购单号（通用）')
})
