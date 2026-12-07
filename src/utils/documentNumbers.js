import request from '@/api/request'

const businessDateFormat = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' })

export const currentBusinessDate = () => businessDateFormat.format(new Date())

export const previewSalesOrderNumber = async date => {
  const result = await request.get('/orders/next-number', { params: { date } })
  return result?.number || ''
}

export const documentNumberProblem = error => {
  const detail = error.response?.data
  if (!['invalid_document_number', 'duplicate_document_number', 'document_numbers_exhausted'].includes(detail?.code)) {
    return null
  }
  const suggestedNumber = detail.suggestedNumber
  return {
    suggestedNumber,
    message: suggestedNumber
      ? `${detail.message} 已填入建议编号，请确认后再次保存。`
      : detail.message
  }
}
