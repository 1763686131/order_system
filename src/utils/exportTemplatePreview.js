import { normalizeLogisticsColumnLayout } from './logisticsExport.js'

const EXCEL_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
const BASE_BORDER = Object.freeze({
  top: { style: 'thin', color: { rgb: '334155' } },
  bottom: { style: 'thin', color: { rgb: '334155' } },
  left: { style: 'thin', color: { rgb: '334155' } },
  right: { style: 'thin', color: { rgb: '334155' } }
})

const metadataText = (field, value) => {
  if (value == null || value === '') return ''
  return `${field.prefix || `${field.label}：`}${value}${field.suffix || ''}`
}

const metadataValue = (field, example) => example.metadataValues?.[field.key]
  ?? (field.key === 'author' ? '示例制单人' : field.key === 'dateRange' ? example.dateRange : field.key === 'count' ? String(example.records?.length || 0) : '')

export async function createExportTemplatePreview({ layout, fields, metadataFields, example }) {
  const XLSX = (await import('xlsx-js-style')).default
  const columns = normalizeLogisticsColumnLayout(layout, fields)
  const metadata = metadataFields
    .filter(field => layout.metadata?.[field.key] && layout.metadata[field.key] !== 'hidden')
    .map(field => ({
      ...field,
      side: layout.metadata[field.key],
      text: metadataText(field, metadataValue(field, example))
    }))
    .filter(field => field.text)
  const hasInfo = metadata.length > 0
  const groupedRecords = Array.isArray(example.records) ? example.records : []
  const records = groupedRecords.flatMap(group => Array.isArray(group) ? group : [group])
  const data = [Array(columns.length).fill('')]
  const titleRow = 0
  let infoRow = -1
  if (layout.mergeTitle && columns.length > 1) {
    data[titleRow][0] = layout.title
  } else {
    data[titleRow][0] = layout.title
  }
  if (hasInfo) {
    infoRow = data.length
    data.push(Array(columns.length).fill(''))
  }
  const headerRow = data.length
  data.push(columns.map(column => column.label || ''))
  const bodyStart = data.length
  for (const record of records) {
    data.push(columns.map(column => column.key ? String(record?.[column.key] ?? '') : ''))
  }
  if (records.length === 0) data.push(Array(columns.length).fill(''))

  const worksheet = XLSX.utils.aoa_to_sheet(data)
  worksheet['!cols'] = columns.map(column => ({
    wch: layout.widths?.[column.id] ?? layout.widths?.[column.key] ?? example.widths?.[column.key] ?? 14
  }))
  worksheet['!rows'] = data.map((_row, index) => {
    const region = index === titleRow ? 'title' : index === infoRow ? 'info' : index === headerRow ? 'header' : 'body'
    const height = layout.heights?.[region] ?? example.heights?.[region]
    return height ? { hpt: height } : {}
  })
  worksheet['!margins'] = Object.fromEntries(['left', 'right', 'top', 'bottom'].map(edge => [
    edge, (layout.margins?.[edge] ?? example.margins?.[edge] ?? 10) / 25.4
  ]))
  worksheet['!merges'] = []
  if (layout.mergeTitle && columns.length > 1) {
    worksheet['!merges'].push({ s: { r: titleRow, c: 0 }, e: { r: titleRow, c: columns.length - 1 } })
  }
  if (hasInfo && columns.length > 1) {
    const left = metadata.filter(field => field.side === 'left').map(field => field.text).join('    ')
    const right = metadata.filter(field => field.side === 'right').map(field => field.text).join('    ')
    if (left && right && columns.length >= 4) {
      const split = Math.floor(columns.length / 2)
      data[infoRow][0] = left
      data[infoRow][split] = right
      worksheet[XLSX.utils.encode_cell({ r: infoRow, c: 0 })] = { t: 's', v: left }
      worksheet[XLSX.utils.encode_cell({ r: infoRow, c: split })] = { t: 's', v: right }
      worksheet['!merges'].push({ s: { r: infoRow, c: 0 }, e: { r: infoRow, c: split - 1 } })
      worksheet['!merges'].push({ s: { r: infoRow, c: split }, e: { r: infoRow, c: columns.length - 1 } })
    } else {
      const text = [left, right].filter(Boolean).join('    ')
      data[infoRow][0] = text
      worksheet[XLSX.utils.encode_cell({ r: infoRow, c: 0 })] = { t: 's', v: text }
      worksheet['!merges'].push({ s: { r: infoRow, c: 0 }, e: { r: infoRow, c: columns.length - 1 } })
    }
  }

  const regionForRow = row => row === titleRow ? 'title' : row === infoRow ? 'info' : row === headerRow ? 'header' : 'body'
  const range = XLSX.utils.decode_range(worksheet['!ref'])
  for (let row = range.s.r; row <= range.e.r; row += 1) {
    const region = regionForRow(row)
    const options = layout.styles?.[region] || {}
    const border = options.border === 'none' || (!options.border && ['title', 'info'].includes(region)) ? {} : BASE_BORDER
    const style = {
      font: {
        name: options.font || 'Microsoft YaHei',
        sz: options.size ?? (region === 'title' ? 22 : 11),
        bold: options.bold ?? ['title', 'header'].includes(region)
      },
      alignment: { horizontal: options.align || 'center', vertical: 'center', wrapText: true },
      border
    }
    for (let column = range.s.c; column <= range.e.c; column += 1) {
      const address = XLSX.utils.encode_cell({ r: row, c: column })
      if (!worksheet[address]) worksheet[address] = { t: 's', v: '' }
      worksheet[address].s = style
    }
  }

  if (infoRow >= 0 && data[infoRow].every(value => !value)) {
    worksheet['!rows'][infoRow] = { hpt: layout.heights?.info ?? 20 }
  }
  if (bodyStart >= data.length) worksheet['!rows'][bodyStart] = { hpt: layout.heights?.body ?? 24 }

  const workbook = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(workbook, worksheet, '模板预览')
  return new Blob([XLSX.write(workbook, { bookType: 'xlsx', type: 'array', cellStyles: true })], { type: EXCEL_MIME })
}
