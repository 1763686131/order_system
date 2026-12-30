const actionLabels = {
  submitted: '提交审核',
  reviewed: '审核入库',
  returned: '退回补齐',
  'submission-withdrawn': '撤回提交',
  reversed: '反审核',
  'source-audited': '原料审核，进入待补齐',
  'source-withdrawn': '原料反审核，撤回入库单',
  'source-voided': '原料作废，撤回入库单',
}

export const productionInboundEventLabel = action => actionLabels[action] || '更新单据'

export const formatWorkflowTime = value => {
  if (!value) return '—'
  return String(value).replace('T', ' ').slice(0, 16)
}

const quantityFormat = new Intl.NumberFormat('zh-CN', { maximumSignificantDigits: 15 })
const scientificQuantityFormat = new Intl.NumberFormat('zh-CN', { notation: 'scientific', maximumSignificantDigits: 15 })

export const formatProductionInboundQuantity = (value, blank = '—') => {
  if ((typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) || !Number.isFinite(Number(value))) return blank
  const quantity = Number(value)
  if (quantity === 0) return '0'
  const magnitude = Math.abs(quantity)
  return (magnitude < 1e-6 || magnitude >= 1e15 ? scientificQuantityFormat : quantityFormat).format(quantity)
}
