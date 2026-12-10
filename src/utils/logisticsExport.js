import { normalizeColumnOrder, normalizeHiddenColumnKeys } from '../composables/useTableColumnOrder.js'

export const LOGISTICS_EXPORT_COLUMNS = Object.freeze([
  { key: 'serial', label: '序号' },
  { key: 'date', label: '发货日期' },
  { key: 'orderDate', label: '订单日期' },
  { key: 'customer', label: '客户名称' },
  { key: 'goods', label: '物品名称' },
  { key: 'quantity', label: '数量（kg）' },
  { key: 'address', label: '收货地址' },
  { key: 'shippingMethod', label: '发货方式' },
  { key: 'vehicle', label: '车牌号/单号' },
  { key: 'price', label: '价格（趟）' },
  { key: 'receipt', label: '回单回传' },
  { key: 'remark', label: '备注' }
])

export const LOGISTICS_EXPORT_METADATA_FIELDS = Object.freeze([
  { key: 'author', label: '制单人' },
  { key: 'dateRange', label: '日期范围' },
  { key: 'count', label: '单据总数' }
])

export const DEFAULT_LOGISTICS_EXPORT_SETTINGS = Object.freeze({
  columnOrder: LOGISTICS_EXPORT_COLUMNS.map(column => column.key),
  hiddenKeys: [],
  goodsNameMode: 'all',
  addressLength: 'all'
})

export function normalizeLogisticsExportSettings(settings = {}) {
  const order = normalizeColumnOrder(LOGISTICS_EXPORT_COLUMNS, settings?.columnOrder)
    .map(column => column.key)
  return {
    columnOrder: order,
    hiddenKeys: normalizeHiddenColumnKeys(LOGISTICS_EXPORT_COLUMNS, settings?.hiddenKeys),
    goodsNameMode: settings?.goodsNameMode === 'first' ? 'first' : 'all',
    addressLength: Number(settings?.addressLength) === 6 ? 6 : 'all'
  }
}

export function normalizeLogisticsColumnLayout(layout = {}, fields = LOGISTICS_EXPORT_COLUMNS) {
  const known = new Map(fields.map(column => [column.key, column]))
  if (Array.isArray(layout?.columnLayout)) {
    const ids = new Set()
    const keys = new Set()
    const columns = layout.columnLayout.slice(0, 64).map((column, index) => {
      const key = known.has(column?.key) && !keys.has(column.key) ? column.key : null
      if (key) keys.add(key)
      let id = typeof column?.id === 'string' && /^[a-z][a-z0-9_-]{0,63}$/i.test(column.id)
        ? column.id
        : key || `blank-${index + 1}`
      const base = id
      let suffix = 1
      while (ids.has(id)) id = `${base.slice(0, 56)}-${suffix++}`
      ids.add(id)
      return { id, key, label: known.get(key)?.label || '' }
    })
    if (columns.length) return columns
  }

  const order = normalizeColumnOrder(fields, layout?.columnOrder).map(column => column.key)
  const hiddenKeys = normalizeHiddenColumnKeys(fields, layout?.hiddenKeys)
  const hidden = new Set(hiddenKeys)
  return order
    .filter(key => !hidden.has(key))
    .map(key => ({ id: key, key, label: known.get(key).label }))
}
