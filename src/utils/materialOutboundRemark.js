export const parseOptionalTouchProducedQuantity = value => {
  if (value == null || (typeof value === 'string' && !value.trim())) return 0
  if (typeof value !== 'number' && typeof value !== 'string') return null
  const raw = String(value).trim()
  if (!/^(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(raw)) return null
  const quantity = Number(raw)
  if (!Number.isFinite(quantity) || (quantity === 0 && /[1-9]/.test(raw.split(/e/i, 1)[0]))) return null
  return quantity
}

export const touchProducedQuantityRemark = value => {
  if (value == null || (typeof value === 'string' && !value.trim())) return ''
  const quantity = parseOptionalTouchProducedQuantity(value)
  return quantity === null ? '' : `预计成品数量：${quantity} kg`
}
