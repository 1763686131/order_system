import XLSX from 'xlsx-js-style'
import { normalizeLogisticsColumnLayout } from './logisticsExport.js'

const DEFAULT_BORDER = {
  top: { style: 'thin', color: { rgb: '334155' } },
  bottom: { style: 'thin', color: { rgb: '334155' } },
  left: { style: 'thin', color: { rgb: '334155' } },
  right: { style: 'thin', color: { rgb: '334155' } }
}

const regionStyle = (region, settings = {}) => {
  const border = settings.border === 'none' || (!settings.border && ['title', 'info'].includes(region))
    ? {}
    : DEFAULT_BORDER
  return {
    font: {
      name: settings.font || 'Microsoft YaHei',
      sz: settings.size ?? (region === 'title' ? 22 : 11),
      bold: settings.bold ?? ['title', 'header'].includes(region)
    },
    alignment: { horizontal: settings.align || 'center', vertical: 'center', wrapText: true },
    border
  }
}

/** Export existing business rows through a published template layout. */
export function exportTemplateWorkbook({
  filename,
  sheetName = '导出',
  layout,
  fields,
  metadataFields = [],
  metadataValues = {},
  groups = [],
  title,
  mergeGroupKeys = [],
  columnOrder,
  hiddenKeys
}) {
  let columns = normalizeLogisticsColumnLayout(layout, fields)
  if (Array.isArray(columnOrder)) {
    const known = new Map(fields.map(field => [field.key, field]))
    const hidden = new Set(Array.isArray(hiddenKeys) ? hiddenKeys : [])
    const ordered = [...new Set(columnOrder)].filter(key => known.has(key) && !hidden.has(key))
    const blankSlots = []
    let boundBeforeBlank = 0
    columns.forEach(column => {
      if (column.key) boundBeforeBlank += 1
      else blankSlots.push({ index: Math.max(0, boundBeforeBlank), column })
    })
    const blanksBySlot = new Map()
    blankSlots.forEach(({ index, column }) => {
      if (!blanksBySlot.has(index)) blanksBySlot.set(index, [])
      blanksBySlot.get(index).push(column)
    })
    columns = []
    for (let index = 0; index <= ordered.length; index += 1) {
      columns.push(...(blanksBySlot.get(index) || []))
      if (index < ordered.length) columns.push({ id: ordered[index], key: ordered[index], label: known.get(ordered[index]).label })
    }
    blankSlots.forEach(({ column }) => {
      if (!columns.some(entry => entry.id === column.id)) columns.push(column)
    })
  }
  if (!columns.length) throw new Error('模板没有可导出的列')

  const visibleMetadata = metadataFields
    .filter(field => layout.metadata?.[field.key] && layout.metadata[field.key] !== 'hidden')
    .map(field => {
      const value = metadataValues[field.key]
      return {
        ...field,
        side: layout.metadata[field.key],
        text: value == null || value === ''
          ? ''
          : `${field.prefix || `${field.label}：`}${value}${field.suffix || ''}`
      }
    })
    .filter(field => field.text)
  const hasInfo = visibleMetadata.length > 0
  const data = [[title ?? layout.title ?? '']]
  const titleRow = 0
  const infoRow = hasInfo ? data.push(Array(columns.length).fill('')) - 1 : -1
  const headerRow = data.length
  data.push(columns.map(column => column.label || ''))
  const merges = []
  if (layout.mergeTitle !== false && columns.length > 1) {
    merges.push({ s: { r: titleRow, c: 0 }, e: { r: titleRow, c: columns.length - 1 } })
  }

  if (hasInfo && columns.length > 1) {
    const leftText = visibleMetadata.filter(field => field.side === 'left').map(field => field.text).join('    ')
    const rightText = visibleMetadata.filter(field => field.side === 'right').map(field => field.text).join('    ')
    if (leftText && rightText && columns.length >= 4) {
      const split = Math.floor(columns.length / 2)
      data[infoRow][0] = leftText
      data[infoRow][split] = rightText
      merges.push({ s: { r: infoRow, c: 0 }, e: { r: infoRow, c: split - 1 } })
      merges.push({ s: { r: infoRow, c: split }, e: { r: infoRow, c: columns.length - 1 } })
    } else {
      data[infoRow][0] = [leftText, rightText].filter(Boolean).join('    ')
      merges.push({ s: { r: infoRow, c: 0 }, e: { r: infoRow, c: columns.length - 1 } })
    }
  }

  groups.forEach(group => {
    const rows = (Array.isArray(group?.rows) && group.rows.length ? group.rows : [{}])
      .map(row => ({ ...row }))
    const startRow = data.length
    if (!layout.mergeOrderCells && rows.length > 1) {
      rows.slice(1).forEach(row => mergeGroupKeys.forEach(key => {
        if (row[key] === '' || row[key] == null) row[key] = rows[0][key] ?? ''
      }))
    }
    rows.forEach(values => {
      data.push(columns.map(column => column.key ? (values?.[column.key] ?? '') : ''))
    })
    if (layout.mergeOrderCells && rows.length > 1) {
      columns.forEach((column, index) => {
        if (column.key && mergeGroupKeys.includes(column.key)) {
          merges.push({
            s: { r: startRow, c: index },
            e: { r: data.length - 1, c: index }
          })
        }
      })
    }
  })
  if (groups.length === 0) data.push(Array(columns.length).fill(''))

  const worksheet = XLSX.utils.aoa_to_sheet(data)
  worksheet['!cols'] = columns.map(column => ({
    wch: layout.widths?.[column.id] ?? layout.widths?.[column.key] ?? 14
  }))
  worksheet['!rows'] = data.map((_row, index) => {
    const region = index === titleRow ? 'title' : index === infoRow ? 'info' : index === headerRow ? 'header' : 'body'
    const height = layout.heights?.[region]
    return height ? { hpt: height } : {}
  })
  worksheet['!margins'] = Object.fromEntries(['left', 'right', 'top', 'bottom'].map(edge => [
    edge,
    (layout.margins?.[edge] ?? 10) / 25.4
  ]))
  worksheet['!merges'] = merges

  const styles = layout.styles || {}
  const range = XLSX.utils.decode_range(worksheet['!ref'])
  for (let row = range.s.r; row <= range.e.r; row += 1) {
    const region = row === titleRow ? 'title' : row === infoRow ? 'info' : row === headerRow ? 'header' : 'body'
    const style = regionStyle(region, styles[region] || {})
    for (let column = range.s.c; column <= range.e.c; column += 1) {
      const address = XLSX.utils.encode_cell({ r: row, c: column })
      if (!worksheet[address]) worksheet[address] = { t: 's', v: '' }
      worksheet[address].s = style
    }
  }

  const workbook = XLSX.utils.book_new()
  XLSX.utils.book_append_sheet(workbook, worksheet, sheetName)
  XLSX.writeFile(workbook, `${filename}.xlsx`, { bookType: 'xlsx', type: 'binary', cellStyles: true })
}
