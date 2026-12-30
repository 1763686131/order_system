export const outboundPurposes = [
  { value: 'production', label: '生产领料', description: '扣减原料库存，同时生成成品待补齐单。' },
  { value: 'material-only', label: '仅原材料出库', description: '只扣减原料库存，不生成成品入库单。' }
]

export const isOutboundPurpose = value => outboundPurposes.some(option => option.value === value)
export const isPostedOutbound = record => ['reviewed', 'posted'].includes(record?.status)

export function outboundPurposeLabel(record) {
  const purpose = outboundPurposes.find(option => option.value === record?.purpose)
  if (purpose) return purpose.label
  if (record?.status === 'draft') return '待审核人确认'
  if (record && Object.hasOwn(record, 'purpose')) return '未确认'
  if (record?.finishedLinked === false) return '仅原材料出库'
  return record?.finishedInboundId ? '生产领料' : '—'
}

// Finished figures belong to inbound records; this is only the issue's handoff state.
export function finishedInboundProgress(record) {
  if (!record) return ''
  const status = record.finishedInboundStatus
  if (record.finishedLinked === false && isPostedOutbound(record)) return '仅原料出库'
  if (status === 'cancelled') return '成品单已撤回'
  if (['reviewed', 'posted'].includes(status)) return record.finishedInboundZeroProduction ? '已审核 · 零入库' : '成品入库已审核'
  if (['draft', 'pending', 'reviewing'].includes(status)) {
    if (record.finishedInboundNeedsCompletion) return '成品单待补齐'
    return record.deleteRequestedAt ? '成品待审核 · 暂停入库' : '成品单待审核'
  }
  if (record.status === 'draft') return '待出库审核'
  if (record.finishedInboundNo || record.finishedInboundId) return '已关联成品单'
  return '无关联成品单'
}

export function relatedFinishedInboundNo(record) {
  return record?.finishedInboundNo || ''
}
