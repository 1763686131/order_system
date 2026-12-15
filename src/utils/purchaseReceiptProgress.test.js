import assert from 'node:assert/strict'
import { test } from 'node:test'
import { getReceiptProgress, receiptPercentage, receiptDifferences } from './purchaseReceiptProgress.js'

test('收后余量按订单行汇总同批输入，允许其他行空置和小数数量', () => {
  const rows = receiptDifferences([
    { purchaseOrderItemId: '1', expectedQty: 500, quantity: 200 },
    { purchaseOrderItemId: 1, expectedQty: 500, quantity: 350 },
    { purchaseOrderItemId: 2, expectedQty: 100, quantity: '' },
    { purchaseOrderItemId: 3, expectedQty: 0.3, quantity: 0.1 },
    { purchaseOrderItemId: 3, expectedQty: 0.3, quantity: 0.2 },
    { quantity: 90 }
  ])
  assert.deepEqual(Array.from(rows.values(), line => line.remaining), [-50, 100, 0])
  assert.equal(rows.get('1').quantity, 550)
})

const item = (expectedQty, receivedQty, unit = '件') => ({ expectedQty, receivedQty, unit })

test('receipts progress from waiting to partially received and fully received', () => {
  for (const [received, percent] of [[0, 0], [500, 50], [1000, 100], [1100, 100]]) {
    const result = getReceiptProgress([item(1000, received)])
    assert.equal(result.percent, percent)
    assert.equal(result.byLine, false)
  }
})

test('a receipt without expected quantities has no percentage', () => {
  assert.equal(getReceiptProgress([]), null)
  assert.equal(getReceiptProgress([item(null, 65), item(0, 10)]), null)
})

test('same-unit lines are weighted by expected quantity and overdelivery cannot offset shortages', () => {
  assert.equal(getReceiptProgress([item(80, 40), item(20, 0)]).percent, 40)
  const result = getReceiptProgress([item(50, 75), item(50, 25)])
  assert.equal(result.percent, 75)
  assert.equal(result.completedLines, 1)
})

test('mixed units use completed lines and ignore whitespace around unit names', () => {
  assert.deepEqual(getReceiptProgress([item(1000, 500, '千克'), item(1, 1, '桶')]), {
    percent: 50, byLine: true, completedLines: 1, totalLines: 2
  })
  assert.equal(getReceiptProgress([item(20, 20, ' 件 '), item(80, 0)]).byLine, false)
})

test('progress keeps outstanding fractional quantities visible', () => {
  assert.equal(receiptPercentage(1, 3), 33.33)
  assert.equal(receiptPercentage(9999.9999, 10000), 99.99)
  assert.equal(receiptPercentage(0.3, 0.1 + 0.2), 100)
  assert.equal(receiptPercentage(-1, 10), 0)
})
