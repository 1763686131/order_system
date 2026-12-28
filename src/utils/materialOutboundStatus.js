// Finished figures belong to inbound records; this is only the issue's handoff state.
export function finishedInboundProgress(record) {
  if (!record) return ''
  const status = record.finishedInboundStatus
  if (record.finishedLinked === false && ['reviewed', 'posted'].includes(record.status)) return '仅原料出库'
  if (status === 'cancelled') return '成品单已撤回'
  if (['reviewed', 'posted'].includes(status)) return '成品入库已审核'
  if (['draft', 'pending', 'reviewing'].includes(status)) {
    return record.finishedInboundNeedsCompletion ? '成品单待补齐' : '成品单待审核'
  }
  if (record.status === 'draft') return '待出库审核'
  if (record.finishedInboundNo || record.finishedInboundId) return '已关联成品单'
  return '无关联成品单'
}

export function relatedFinishedInboundNo(record) {
  if (record?.finishedLinked === false && ['reviewed', 'posted'].includes(record.status)) return ''
  return record?.finishedInboundNo || ''
}
