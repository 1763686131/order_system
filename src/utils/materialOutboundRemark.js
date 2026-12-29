export const touchProducedQuantityRemark = value => {
  if (typeof value !== 'number' && typeof value !== 'string') return ''
  const quantity = Number(value)
  return Number.isFinite(quantity) && quantity > 0 ? `成品数量：${quantity} kg` : ''
}
