import { printTemplateSampleData } from './printTemplateDefaults.js'

const clone = value => JSON.parse(JSON.stringify(value))
const sampleDate = '2026-12-17'
const store = [['storeId', '门店ID', 'store-001'], ['storeName', '门店名称', '示例门店']]
const customer = [['customerId', '客户ID', 'customer-001'], ['customerName', '客户名称', '示例客户']]
const supplier = [['supplierId', '供应商ID', 'supplier-001'], ['supplierName', '供应商名称', '示例供应商']]
const warehouse = [['warehouseId', '仓库ID', 'warehouse-001'], ['warehouseName', '仓库名称', '默认仓库']]
const personnel = [['creator', '制单人', '示例制单人']]
const product = [
  ['index', '序号', 1], ['productId', '商品ID', 'product-001'],
  ['goodsName', '商品信息', '示例商品'], ['spec', '型号编码', '标准规格'],
  ['variantId', '属性/规格ID', 'variant-001'], ['variantName', '属性/规格', '草莓味'], ['attribute', '属性/规格（兼容别名）', '草莓味'],
  ['unit', '单位', '公斤'], ...warehouse, ['quantity', '数量', 100]
]
const pricedProduct = [
  ...product, ['price', '单价（元）', 12.5], ['amount', '金额（元）', 1250],
  ['taxRate', '税率（%）', 13], ['taxIncludedPrice', '含税单价', 14.125],
  ['remark', '商品备注', '商品备注']
]

const group = (id, label, fields, isArray = false) => ({ id, label, fields, isArray })
const fromSale = fields => fields.map(([id, label]) => [id, label, printTemplateSampleData[id]])
const saleItems = printTemplateSampleData.items[0]
const profiles = {
  sale: [
    group('orderInfo', '订单信息', fromSale([
      ['orderNumber', '单据编号'], ['orderNo', '订单号（兼容别名）'], ['orderDate', '单据日期'],
      ['storeName', '门店名称'], ['customerName', '客户名称'], ['warehouseName', '仓库名称'],
      ['storeId', '门店ID'], ['customerId', '客户ID'], ['warehouseId', '仓库ID']
    ])),
    group('contactInfo', '联系人信息', fromSale([
      ['contactPerson', '联系人'], ['contactPhone', '联系方式'],
      ['contactAddress', '联系地址'], ['projectName', '工程项目']
    ])),
    group('businessInfo', '业务信息', fromSale([
      ['logisticsService', '物流服务'], ['goodsPackaging', '包装方式'], ['packaging', '包装'],
      ['salesPerson', '业务员'], ['creator', '制单人'], ['orderRemark', '订单备注']
    ])),
    group('items', '商品明细（用于表格数据变量）', [
      ['index', '序号'], ['productId', '商品ID'], ['goodsName', '商品信息'], ['spec', '型号编码'],
      ['variantId', '属性/规格ID'], ['variantName', '属性/规格'], ['attribute', '属性/规格（兼容别名）'],
      ['unit', '单位（公斤/吨/件等）'], ['warehouseId', '仓库ID'], ['warehouseName', '所属仓库'],
      ['currentStock', '当前库存'], ['baseUnitId', '基础单位ID'], ['conversionRate', '单位换算比例'],
      ['unitConversions', '单位换算'], ['packages', '件数/包装数'], ['quantity', '数量（可表示公斤数）'],
      ['price', '单价（元）'], ['taxRate', '税率（%）'], ['taxIncludedPrice', '含税单价'],
      ['amount', '金额（元）'], ['totalAmount', '含税金额'], ['remark', '商品备注']
    ].map(([id, label]) => [id, label, saleItems[id]]), true),
    group('summaryInfo', '合计与收款', fromSale([
      ['totalPackages', '合计件数'], ['totalQuantity', '合计数量'], ['totalAmount', '合计金额'],
      ['totalTaxAmount', '合计含税金额'], ['discountAmount', '折扣金额/本单金额'],
      ['otherFees', '其他费用'], ['settlementAccount', '结算账户'], ['customerReceivable', '客户欠款'],
      ['shouldReceive', '本单应收'], ['amountInWords', '金额中文大写'],
      ['currentPayment', '本次收款'], ['currentDebt', '本单欠款']
    ])),
    group('taxInfo', '税务信息', fromSale([['taxEnabled', '是否含税'], ['taxRate', '默认税率（%）']]))
  ],
  purchase: [
    group('purchaseInfo', '采购单信息', [
      ['orderNumber', '采购单号（通用）', 'CG20261217001'], ['orderNo', '采购订单号', 'CG20261217001'],
      ['purchaseNumber', '采购单号', 'CG20261217001'], ['documentNo', '入库单号', 'RK20261217001'],
      ['orderDate', '单据日期', sampleDate], ['purchaseDate', '采购日期', sampleDate],
      ['documentDate', '入库日期', sampleDate], ['expectedDate', '预计到货日期', '2026-12-20'],
      ...store, ...supplier, ...warehouse
    ]),
    group('purchaseBusiness', '采购与入库信息', [
      ['purchaser', '采购员', '示例采购员'], ...personnel, ['inspector', '验收人', '示例验收人'],
      ['qualityNo', '质检单号', 'ZJ20261217001'], ['remark', '采购备注', '采购入库示例'],
      ['taxEnabled', '是否含税', true], ['invoiceRequired', '是否需要发票', true]
    ]),
    group('items', '采购明细（用于表格数据变量）', [
      ...pricedProduct, ['name', '商品名称（兼容别名）', '示例商品'], ['productCode', '商品编号', 'SP001'],
      ['specification', '型号编码（原字段）', '标准规格'], ...supplier,
      ['unitPrice', '单价（兼容别名）', 12.5], ['expectedQty', '应收数量', 100],
      ['receivedQty', '入库数量', 100], ['actualQuantity', '实际数量', 100],
      ['taxAmount', '税额', 162.5], ['taxIncludedAmount', '含税金额', 1412.5],
      ['batchNo', '批次号', 'PC20261217'], ['binCode', '库位', 'A-01']
    ], true),
    group('purchaseSummary', '采购合计与付款', [
      ['totalQuantity', '合计数量', 100], ['totalAmount', '合计金额（含税）', 1412.5],
      ['totalTaxAmount', '合计税额', 162.5], ['totalTaxIncludedAmount', '合计含税金额', 1412.5],
      ['paymentAmount', '折后金额', 1412.5], ['otherFees', '其他费用', 0],
      ['currentPayment', '已付金额', 1000], ['paymentMethod', '付款方式', 'bank_transfer'],
      ['settlementAccount', '结算账户', '采购结算账户']
    ])
  ],
  return: [
    group('returnInfo', '退货单信息', [
      ['returnNumber', '退货单号', 'TH20261217001'], ['returnNo', '退货单号（兼容别名）', 'TH20261217001'],
      ['returnDate', '退货日期', sampleDate], ['originalOrderNumber', '原销售单号', 'ZG20261216001'],
      ['originalOrderNo', '原销售单号（兼容别名）', 'ZG20261216001'], ...store, ...customer, ...warehouse
    ]),
    group('returnBusiness', '退货业务信息', [
      ['salesPerson', '业务员', '示例业务员'], ...personnel, ['packaging', '包装', '袋装'],
      ['goodsPackaging', '包装方式', '袋装'], ['taxEnabled', '是否含税', true],
      ['remark', '退货备注', '退货退款示例']
    ]),
    group('items', '退货明细（用于表格数据变量）', [
      ...pricedProduct, ['productCode', '商品编号', 'SP001'], ['specification', '型号编码（原字段）', '标准规格'],
      ['packages', '退货件数', 2], ['currentStock', '当前库存', 1000], ['conversionRate', '单位换算比例', 50],
      ['unitConversions', '单位换算', [{ unit: '袋', value: 50 }]],
      ['taxAmount', '税额', 162.5], ['taxIncludedAmount', '含税金额', 1412.5]
    ], true),
    group('returnSummary', '退货合计与退款', [
      ['totalPackages', '合计退货件数', 2], ['totalQuantity', '合计退货数量', 100],
      ['totalAmount', '退货金额（未税）', 1250], ['totalTaxAmount', '合计税额', 162.5],
      ['totalTaxIncludedAmount', '合计含税金额', 1412.5], ['returnAmount', '应退金额', 1412.5],
      ['refundAmount', '本次退款', 1000], ['writeoffAmount', '冲抵应收金额', 412.5],
      ['settlementAccount', '退款账户', '退货结算账户']
    ])
  ],
  transfer: [
    group('transferInfo', '调拨单信息', [
      ['transferNumber', '调拨单号', 'DB20261217001'], ['transferDate', '调拨日期', sampleDate],
      ['fromStoreId', '调出门店ID', 'store-001'], ['fromStoreName', '调出门店', '示例调出门店'],
      ['toStoreId', '调入门店ID', 'store-002'], ['toStoreName', '调入门店', '示例调入门店'],
      ['fromWarehouseId', '调出仓库ID', 'warehouse-001'], ['fromWarehouseName', '调出仓库', '原料仓'],
      ['toWarehouseId', '调入仓库ID', 'warehouse-002'], ['toWarehouseName', '调入仓库', '周转仓'],
      ...personnel, ['remark', '调拨备注', '仓库调拨示例']
    ]),
    group('items', '调拨明细（用于表格数据变量）', product, true),
    group('transferSummary', '调拨合计', [['totalQuantity', '合计调拨数量', 100]])
  ],
  inventory: [
    group('inventoryInfo', '盘点单信息', [
      ['inventoryNumber', '盘点单号', 'PD20261217001'], ['inventoryDate', '盘点日期', sampleDate],
      ...store, ...warehouse, ['inventoryPerson', '盘点人', '示例盘点人'], ...personnel,
      ['remark', '盘点备注', '库存盘点示例']
    ]),
    group('items', '盘点明细（用于表格数据变量）', [
      ...product.filter(([id]) => id !== 'quantity'), ['bookQuantity', '账面数量', 100],
      ['actualQuantity', '实盘数量', 98], ['differenceQuantity', '盈亏数量', -2],
      ['remark', '盘点备注', '盘亏2公斤']
    ], true),
    group('inventorySummary', '盘点合计', [
      ['totalBookQuantity', '合计账面数量', 100], ['totalActualQuantity', '合计实盘数量', 98],
      ['totalDifferenceQuantity', '合计盈亏数量', -2]
    ])
  ],
  receipt: [
    group('receiptInfo', '收款单信息', [
      ['documentNo', '收款单号', 'SK20261217001'], ['documentDate', '收款日期', sampleDate],
      ...store, ...customer, ...personnel, ['paymentMethod', '收款方式', '银行转账'],
      ['settlementAccount', '结算账户', '收款结算账户'], ['remark', '收款备注', '客户收款示例']
    ]),
    group('receiptSummary', '收款与核销', [
      ['paymentAmount', '本次实际收款', 1000], ['discountAmount', '优惠金额', 50],
      ['writeoffAmount', '核销金额', 850], ['advanceAmount', '本次预收', 200]
    ])
  ],
  payment: [
    group('paymentInfo', '付款单信息', [
      ['documentNo', '付款单号', 'FK20261217001'], ['documentDate', '付款日期', sampleDate],
      ...store, ...supplier, ...personnel, ['paymentMethod', '付款方式', '银行转账'],
      ['accountName', '付款账户', '采购付款账户'], ['remark', '付款备注', '供应商付款示例']
    ]),
    group('paymentSummary', '付款与抵扣', [
      ['paymentAmount', '付款金额', 1000], ['writeoffAmount', '抵扣应付', 800],
      ['advanceAmount', '新增预付款', 200]
    ])
  ]
}

const resolveType = type => Object.hasOwn(profiles, type) ? type : 'sale'
const fieldsToData = fields => Object.fromEntries(fields.map(([id, , value]) => [id, value]))
const knownFields = new Set(Object.values(profiles).flatMap(groups => groups.flatMap(
  group => group.isArray ? [group.id] : group.fields.map(([id]) => id)
)))
const knownItemFields = new Set(Object.values(profiles).flatMap(groups => groups
  .filter(group => group.isArray).flatMap(group => group.fields.map(([id]) => id))))

export const getPrintTemplateVariables = type => profiles[resolveType(type)].map(group => ({
  id: group.id,
  label: group.label,
  ...(group.isArray ? { isArray: true } : {}),
  children: group.fields.map(([id, label]) => ({ id, label }))
}))

export const getPrintTemplateSampleData = type => clone(Object.assign({}, ...profiles[resolveType(type)]
  .map(group => group.isArray
    ? { [group.id]: [fieldsToData(group.fields)] }
    : fieldsToData(group.fields))))

// Keep custom test values, while discarding fields and legacy sales samples from other document types.
export const getPrintTemplateTestData = (type, design = {}) => {
  const resolvedType = resolveType(type)
  const defaults = getPrintTemplateSampleData(resolvedType)
  const savedType = design.ext?.businessType
  if (savedType && savedType !== resolvedType) return defaults
  const legacySale = !savedType && resolvedType !== 'sale'
  const mergeFields = (base, saved, known, saleDefaults) => {
    const result = { ...base }
    for (const [key, value] of Object.entries(saved || {})) {
      if (known.has(key) && !Object.hasOwn(base, key)) continue
      if (legacySale && Object.hasOwn(saleDefaults, key) &&
        JSON.stringify(value) === JSON.stringify(saleDefaults[key])) continue
      result[key] = clone(value)
    }
    return result
  }
  const saved = design.testData || {}
  const data = mergeFields(defaults, saved, knownFields, printTemplateSampleData)
  if (defaults.items && Array.isArray(saved.items) &&
    !(legacySale && JSON.stringify(saved.items) === JSON.stringify(printTemplateSampleData.items))) {
    data.items = saved.items.map(item => mergeFields(defaults.items[0], item, knownItemFields, saleItems))
  }
  return data
}
