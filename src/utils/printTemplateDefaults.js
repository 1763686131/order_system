import { toChineseMoney } from './chineseMoney.js'

export const printBusinessTypes = [
  { value: 'sale', label: '销售' },
  { value: 'purchase', label: '采购' },
  { value: 'return', label: '退货' },
  { value: 'transfer', label: '调拨' },
  { value: 'inventory', label: '盘点' },
  { value: 'receipt', label: '收款' },
  { value: 'payment', label: '付款' }
]

export const printPaperPresets = [
  { width: 210, height: 140, label: '三联单' },
  { width: 241, height: 140, label: '二等分' },
  { width: 210, height: 93, label: '三等分' },
  { width: 210, height: 297, label: 'A4', rotate: true },
  { width: 297, height: 420, label: 'A3', rotate: true },
  { width: 148, height: 210, label: 'A5', rotate: true }
]

export const printTemplateSampleData = {
  storeId: 'store-001',
  storeName: '示例门店',
  customerId: 'customer-001',
  customerName: '示例客户',
  warehouseId: 'warehouse-001',
  warehouseName: '默认仓库',
  orderDate: '2026-09-13',
  orderNumber: 'ZG20260913001',
  orderNo: 'ZG20260913001',
  contactPerson: '张三',
  contactPhone: '13800000000',
  contactAddress: '浙江省杭州市示例地址',
  projectName: '示例工程项目',
  logisticsService: '送货上门',
  goodsPackaging: '袋装',
  packaging: '袋装',
  salesPerson: '柯晓',
  creator: '下单员',
  orderRemark: '这是订单备注',
  taxEnabled: true,
  taxRate: 13,
  totalPackages: 2,
  totalQuantity: 100,
  totalAmount: '1250.00',
  totalTaxAmount: '1412.50',
  discountAmount: '1250.00',
  otherFees: '0.00',
  settlementAccount: '默认结算账户',
  customerReceivable: '0.00',
  shouldReceive: '1250.00',
  amountInWords: toChineseMoney('1250.00'),
  currentPayment: '1250.00',
  currentDebt: '0.00',
  items: [
    {
      index: 1,
      productId: 'product-001',
      goodsName: '示例商品',
      spec: '标准规格',
      variantId: 'variant-001',
      variantName: '草莓味',
      attribute: '草莓味',
      unit: '公斤',
      warehouseId: 'warehouse-001',
      warehouseName: '默认仓库',
      currentStock: 1000,
      baseUnitId: 'unit-kg',
      conversionRate: 50,
      unitConversions: [{ unit: '袋', value: 50 }],
      packages: 2,
      quantity: 100,
      price: 12.5,
      taxRate: 13,
      taxIncludedPrice: 14.13,
      amount: 1250,
      totalAmount: 1412.5,
      remark: '商品备注'
    }
  ]
}
