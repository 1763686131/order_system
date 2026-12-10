import { LOGISTICS_EXPORT_COLUMNS, LOGISTICS_EXPORT_METADATA_FIELDS } from './logisticsExport.js'

export const WORKSHEET_PREVIEW_ROWS = 80
export const WORKSHEET_PREVIEW_COLUMNS = 40
const MAX_FILE_BYTES = 10 * 1024 * 1024
const MAX_UNCOMPRESSED_BYTES = 64 * 1024 * 1024

const aliases = {
  serial: ['编号', '序列号', '行号', 'NO'],
  date: ['发货时间', '发货日', '发运日期', '出库日期', '送货日期', '运输日期', '业务日期', '销售日期'],
  orderDate: ['下单日期', '下单时间', '订单时间', '销售日期'],
  orderNumber: ['单据编号', '订单号', '单号', '订单号码'],
  customer: ['客户', '客户单位', '收货单位', '收货客户', '客户简称'],
  receiver: ['收件人', '收货人姓名'],
  phone: ['联系电话', '手机', '手机号码', '收货电话'],
  goods: ['品名', '物品', '货物', '货物名称', '商品', '商品信息', '商品名称', '产品名称', '货品名称'],
  quantity: ['数量', '重量', '重量kg', '件数', '总重量', '总重量kg'],
  unit: ['商品单位', '计量单位'],
  address: ['地址', '送货地址', '目的地', '收件地址', '到货地址', '收货地址'],
  shippingMethod: ['配送方式', '运输方式', '物流方式', '发运方式', '承运方式', '物流类型'],
  vehicle: ['车牌号', '车牌', '车号', '单号', '物流单号', '运单号', '快递单号', '追踪单号', '车牌或单号'],
  price: ['价格', '运费', '运费金额', '运费元', '物流费用', '运输费用', '实付运费', '每趟运费'],
  unitPrice: ['销售单价', '单价（元）', '商品单价'],
  amount: ['销售金额', '金额（元）', '本单金额'],
  totalAmount: ['合计金额', '总金额', '累计金额'],
  receipt: ['回单', '签收回单', '回执', '回单状态', '是否回单', '回单情况', '回单是否回传'],
  remark: ['备注信息', '说明', '附注']
}

const normalizeLabel = text => text.normalize('NFKC').toLowerCase().replace(/[\p{P}\p{Z}\s]/gu, '')
const fieldLabelCache = new WeakMap()
const fieldByLabel = fields => {
  let lookup = fieldLabelCache.get(fields)
  if (!lookup) {
    lookup = new Map(fields.flatMap(({ key, label }) =>
      [label, ...(aliases[key] || [])].map(value => [normalizeLabel(value), key])))
    fieldLabelCache.set(fields, lookup)
  }
  return lookup
}

const metadataPatterns = {
  author: /(?:制单(?:人|员)|填表人|编制人|经办人|制表人)/,
  dateRange: /(?:日期范围|对账(?:期间|日期|时间)|统计(?:日期|期间|区间)|起止日期|导出日期|日期\s*[:：]|\d{4}[年./-]\d{1,2}[月./-]\d{1,2}.*(?:至|~|～|\s-\s))/,
  count: /(?:单据总数|单据数量|订单总数|订单数量|总单数|单据数|共\s*\d*\s*单)/,
  customerName: /(?:客户|对账客户|往来单位)/
}

const DEFAULT_METADATA_FIELDS = LOGISTICS_EXPORT_METADATA_FIELDS

// Preflight the ZIP directory before handing the file to the workbook reader.
function validateArchive(buffer) {
  const view = new DataView(buffer)
  const invalid = () => new Error('无法读取此 Excel。请选择有效的 .xlsx 文件。')
  let end = view.byteLength - 22
  const earliest = Math.max(0, end - 65535)
  for (; end >= earliest; end -= 1) {
    if (view.getUint32(end, true) === 0x06054b50 && end + 22 + view.getUint16(end + 20, true) === view.byteLength) break
  }
  if (end < earliest || view.getUint16(end + 4, true) || view.getUint16(end + 6, true)) throw invalid()

  const entries = view.getUint16(end + 10, true)
  const directoryEnd = view.getUint32(end + 12, true) + view.getUint32(end + 16, true)
  let offset = view.getUint32(end + 16, true)
  let unpacked = 0
  if (!entries || entries > 4096 || view.getUint16(end + 8, true) !== entries || directoryEnd > end) throw invalid()
  let hasSheet = false
  for (let index = 0; index < entries; index += 1) {
    if (offset + 46 > directoryEnd || view.getUint32(offset, true) !== 0x02014b50) throw invalid()
    const nameLength = view.getUint16(offset + 28, true)
    const nameEnd = offset + 46 + nameLength
    if (nameEnd > directoryEnd || (view.getUint16(offset + 8, true) & 1)) throw invalid()
    const part = new Uint8Array(buffer, offset + 46, nameLength)
    if (part.length === 15 && new TextDecoder().decode(part) === 'xl/workbook.xml') hasSheet = true
    unpacked += view.getUint32(offset + 24, true)
    offset = nameEnd + view.getUint16(offset + 30, true) + view.getUint16(offset + 32, true)
    if (unpacked > MAX_UNCOMPRESSED_BYTES) throw new Error('工作簿内容过大，请另存一份只包含模板排版的 .xlsx。')
  }
  if (offset !== directoryEnd || !hasSheet) throw invalid()
}

export async function readLogisticsTemplateFile(file) {
  if (!/\.xlsx$/i.test(file.name)) throw new Error('请选择 .xlsx 工作簿。')
  if (file.size > MAX_FILE_BYTES) throw new Error('文件超过 10 MB，请另存一份只包含模板排版的 .xlsx。')
  const buffer = await file.arrayBuffer()
  validateArchive(buffer)
  const reader = await import('xlsx')
  const options = { type: 'array', cellHTML: false, cellFormula: false, cellStyles: true, sheetRows: WORKSHEET_PREVIEW_ROWS }
  let book
  try {
    book = reader.read(buffer, options)
  } catch {
    throw new Error('无法读取此 Excel。请检查文件是否损坏或受密码保护。')
  }
  if (book.bookType !== 'xlsx' || !book.SheetNames.length) throw new Error('工作簿中没有可读取的 .xlsx 工作表。')
  return { reader, book }
}

function cellText(cell) {
  return String(cell?.w ?? cell?.v ?? '').trim().slice(0, 160)
}

function bounded(value, min, max) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value < min || value > max) return undefined
  return Number(value.toFixed(2))
}

export function readLogisticsWorksheet({ book, reader }, name) {
  const worksheet = book.Sheets[name]
  if (!worksheet?.['!ref']) return { rows: [], columns: [], merges: [], margins: {}, truncated: false }

  const range = reader.utils.decode_range(worksheet['!ref'])
  const fullRange = reader.utils.decode_range(worksheet['!fullref'] || worksheet['!ref'])
  const columnEnd = Math.min(range.e.c, range.s.c + WORKSHEET_PREVIEW_COLUMNS - 1)
  const rowEnd = Math.min(range.e.r, range.s.r + WORKSHEET_PREVIEW_ROWS - 1)
  const columns = []
  for (let index = range.s.c; index <= columnEnd; index += 1) {
    const col = worksheet['!cols']?.[index]
    if (col?.hidden) continue
    columns.push({ index, label: reader.utils.encode_col(index), width: bounded(col?.width ?? col?.wch, 5, 100) })
  }
  const rows = []
  for (let index = range.s.r; index <= rowEnd; index += 1) {
    const row = worksheet['!rows']?.[index]
    if (row?.hidden) continue
    rows.push({
      index,
      height: bounded(row?.hpt, 12, 120),
      cells: columns.map(column => cellText(worksheet[reader.utils.encode_cell({ r: index, c: column.index })]))
    })
  }
  const margins = {}
  for (const edge of ['top', 'right', 'bottom', 'left']) {
    const margin = bounded(worksheet['!margins']?.[edge] * 25.4, 0, 55)
    if (margin !== undefined) margins[edge] = margin
  }
  const span = worksheet['!merges'] || []
  const merges = span.filter(({ s, e }) => s.r <= rowEnd && e.r >= range.s.r && s.c <= columnEnd && e.c >= range.s.c)
    .slice(0, WORKSHEET_PREVIEW_ROWS * WORKSHEET_PREVIEW_COLUMNS)
  return {
    rows, columns, margins,
    merges,
    truncated: fullRange.e.r > rowEnd || fullRange.e.c > columnEnd
  }
}

function recognizeHeaderField(text, fields) {
  const label = normalizeLabel(text)
  const withoutUnits = label.replace(/(?:千克|公斤|kg|元趟|元|吨)$/u, '')
  const byLabel = fieldByLabel(fields)
  return byLabel.get(label) || byLabel.get(withoutUnits)
}

export function suggestColumnBindings(sheet, headerIndex, fields = LOGISTICS_EXPORT_COLUMNS) {
  const row = sheet.rows.find(row => row.index === headerIndex)
  const usedKeys = new Set()
  return row?.cells.map(label => {
    const key = recognizeHeaderField(label, fields)
    if (!key || usedKeys.has(key)) return ''
    usedKeys.add(key)
    return key
  }) || []
}

export function suggestMetadataBindings(sheet, infoIndex, metadataFields = DEFAULT_METADATA_FIELDS) {
  const row = sheet.rows.find(row => row.index === infoIndex)
  const positions = {}
  if (!row) return positions
  const middle = Math.floor(sheet.columns.length / 2)
  for (const field of metadataFields) {
    const pattern = metadataPatterns[field.key]
    const label = normalizeLabel(field.label)
    const index = row.cells.findIndex(text => (pattern && pattern.test(text)) || normalizeLabel(text).includes(label))
    if (index >= 0) positions[field.key] = index < Math.max(1, middle) ? 'left' : 'right'
  }
  return positions
}

export function recognizeLogisticsLayout(sheet, fields = LOGISTICS_EXPORT_COLUMNS, metadataFields = DEFAULT_METADATA_FIELDS) {
  // Prefer the row with the most distinct logistics fields. Ties keep the first row.
  let best = { index: -1, matches: 0 }
  let fallback = { index: -1, score: 0 }
  for (const row of sheet.rows) {
    const keys = new Set(row.cells.map(text => recognizeHeaderField(text, fields)).filter(Boolean))
    if (keys.size > best.matches) best = { index: row.index, matches: keys.size }
    const occupied = row.cells.map(value => value.trim()).filter(Boolean)
    const textual = occupied.filter(value => !/^(?:[+-]?(?:\d+(?:[.,]\d+)?|\d{1,2}[/.年-]\d{1,2}日?))$/u.test(value)).length
    const score = occupied.length >= 2 && textual === occupied.length
      ? occupied.length * 2 + new Set(occupied.map(normalizeLabel)).size
      : 0
    if (score > fallback.score) fallback = { index: row.index, score }
  }
  return suggestWorksheetRegions(sheet, best.matches ? best.index : fallback.index, metadataFields)
}

export function suggestWorksheetRegions(sheet, header, metadataFields = DEFAULT_METADATA_FIELDS) {
  if (header < 0) return { title: -1, info: -1, header, body: -1 }
  const above = sheet.rows.filter(row => row.index < header)
  const info = above.find(row => Object.keys(suggestMetadataBindings(sheet, row.index, metadataFields)).length)?.index ?? -1
  const titleCandidates = above.filter(row => row.index !== info && row.cells.filter(Boolean).length === 1)
  const mergedTitle = titleCandidates.find(row => sheet.merges.some(({ s, e }) => s.r === row.index && e.c > s.c))
  const title = mergedTitle?.index ?? titleCandidates[0]?.index ?? -1
  const below = sheet.rows.filter(row => row.index > header)
  const body = below.find(row => row.cells.some(Boolean))?.index ?? below[0]?.index ?? -1
  return { title, info, header, body }
}

export function setImportedColumnBinding(bindings, index, key) {
  const next = bindings.slice()
  const previousIndex = key ? next.indexOf(key) : -1
  if (previousIndex !== -1) next[previousIndex] = next[index]
  next[index] = key
  return next
}

export function createImportedLogisticsLayout(sheet, regions, bindings, metadata, fields = LOGISTICS_EXPORT_COLUMNS, metadataFields = DEFAULT_METADATA_FIELDS) {
  const columnKeys = fields.map(field => field.key)
  const visible = bindings.filter(key => columnKeys.includes(key))
  const hiddenKeys = columnKeys.filter(key => !visible.includes(key))
  const widths = {}
  const columnLayout = bindings.map((key, index) => {
    const id = key || `blank-${index + 1}`
    if (sheet.columns[index].width !== undefined) widths[id] = sheet.columns[index].width
    return { id, key: key || null }
  })
  const heights = {}
  for (const [region, index] of Object.entries(regions)) {
    const height = sheet.rows.find(row => row.index === index)?.height
    if (height !== undefined) heights[region] = height
  }
  const titleRow = sheet.rows.find(row => row.index === regions.title)
  const title = titleRow?.cells.find(Boolean)?.replace(/\s+/g, ' ').slice(0, 100)
  const titleColumn = sheet.columns[titleRow?.cells.findIndex(Boolean)]?.index
  const mergeTitle = titleRow ? sheet.merges.some(({ s, e }) =>
    s.r === regions.title && s.c === titleColumn && e.c > s.c) : true
  const positions = Object.fromEntries(metadataFields.map(field => [field.key, metadata[field.key] || 'hidden']))
  const layout = { columnLayout, columnOrder: [...visible, ...hiddenKeys], hiddenKeys, widths, heights, metadata: positions, margins: sheet.margins, mergeTitle }
  if (title) layout.title = title
  return layout
}
