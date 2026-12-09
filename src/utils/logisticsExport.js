import { normalizeColumnOrder, normalizeHiddenColumnKeys } from '@/composables/useTableColumnOrder'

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
