const QUANTITY_EPSILON = 0.0000001

// A legacy draft can contain multiple batches of a single order line.
export function receiptDifferences(items) {
  const lines = new Map()
  for (const item of items) {
    if (!item.purchaseOrderItemId) continue
    const key = String(item.purchaseOrderItemId)
    const line = lines.get(key) || {
      id: key, name: item.goodsName, unit: item.unit, expected: Number(item.expectedQty), quantity: 0
    }
    line.quantity = Number((line.quantity + (Number(item.quantity) || 0)).toFixed(4))
    line.remaining = Number((line.expected - line.quantity).toFixed(4))
    lines.set(key, line)
  }
  return lines
}

export function receiptPercentage(received, expected) {
  if (!(expected > 0)) return 0
  if (expected - received <= QUANTITY_EPSILON) return 100
  // Keep a small outstanding balance visible even when rounding would give 100%.
  return Math.min(99.99, Math.round(Math.max(0, received) / expected * 10000) / 100)
}

export function getReceiptProgress(items) {
  const lines = items.filter(item => Number(item.expectedQty) > 0)
  if (!lines.length) return null

  const units = new Set(lines.map(item => String(item.unit || '').trim()))
  let expected = 0
  let fulfilled = 0
  let completedLines = 0
  for (const item of lines) {
    const planned = Number(item.expectedQty)
    const received = Math.max(0, Number(item.receivedQty) || 0)
    const complete = planned - received <= QUANTITY_EPSILON
    if (complete) completedLines++
    expected += planned
    // Extra units of one material cannot fulfill another material's outstanding quantity.
    fulfilled += complete ? planned : received
  }

  const byLine = units.size > 1
  return {
    percent: byLine
      ? receiptPercentage(completedLines, lines.length)
      : receiptPercentage(fulfilled, expected),
    byLine,
    completedLines,
    totalLines: lines.length
  }
}
