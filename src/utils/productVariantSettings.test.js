import assert from 'node:assert/strict'
import test from 'node:test'
import {
  hasVariantUnitConversionConfig,
  hasVariantBarcodeConfig,
  restoreProductVariantSettings,
  serializeProductVariantSettings
} from './productVariantSettings.js'

const legacy = () => [
  {
    id: 101, name: '30kg/组 / 黑色', purchasePrice: 5, wholesalePrice: 10, retailPrice: 15,
    barcode: '69201827401', unitConversions: [{ fromUnitId: 2, value: 15 }], enabled: true
  },
  { id: 102, name: '40kg/组 / 白色', retailPrice: 20, barcode: '', unitConversions: [], enabled: false }
]
const serialize = (state, overrides = {}) => serializeProductVariantSettings(state.combinations, {
  unitConversionEnabled: state.unitConversionEnabled,
  barcodeEnabled: state.barcodeEnabled,
  unitCombinationIds: state.unitCombinationIds,
  barcodeCombinationIds: state.barcodeCombinationIds,
  ...overrides
})

test('旧价格、条码及换算自动回填，未配置属性不会产生行', () => {
  const original = legacy()
  const state = restoreProductVariantSettings(original)
  assert.equal(state.unitConversionEnabled, true)
  assert.equal(state.barcodeEnabled, true)
  assert.deepEqual(state.unitCombinationIds, [101])
  assert.deepEqual(state.barcodeCombinationIds, [101])
  assert.equal(state.combinations[0].retailPrice, 15)
  assert.equal(state.combinations[1].enabled, false)
  state.combinations[0].unitConversions[0].value = 30
  assert.equal(original[0].unitConversions[0].value, 15)
})

test('关闭后原字段停用，保存重开仍能恢复之前配置且不影响价格/属性ID', () => {
  const state = restoreProductVariantSettings(legacy())
  const payload = serialize(state, { unitConversionEnabled: false, barcodeEnabled: false })
  assert.deepEqual(payload[0].unitConversions, [])
  assert.equal(payload[0].barcode, '')
  assert.equal(payload[0].unitConversionsEnabled, false)
  assert.equal(payload[0].barcodeEnabled, false)
  assert.deepEqual(payload[0].unitConversionsDraft, [{ fromUnitId: 2, value: 15 }])
  assert.equal(payload[0].barcodeDraft, '69201827401')
  assert.equal(payload[0].id, 101)
  assert.equal(payload[0].retailPrice, 15)

  const reopened = restoreProductVariantSettings(JSON.parse(JSON.stringify(payload)))
  assert.equal(reopened.unitConversionEnabled, false)
  assert.equal(reopened.barcodeEnabled, false)
  assert.deepEqual(reopened.unitCombinationIds, [101])
  assert.deepEqual(reopened.combinations[0].unitConversions, state.combinations[0].unitConversions)
  assert.equal(reopened.combinations[0].barcode, '69201827401')
  assert.deepEqual(serialize(reopened), payload)

  const enabled = serialize(reopened, { unitConversionEnabled: true, barcodeEnabled: true })
  assert.deepEqual(enabled[0].unitConversions, [{ fromUnitId: 2, value: 15 }])
  assert.equal(enabled[0].barcode, '69201827401')
  assert.equal(enabled[0].unitConversionsEnabled, true)
  assert.equal(enabled[0].barcodeEnabled, true)
  assert.equal('unitConversionsDraft' in enabled[0], false)
  assert.equal('barcodeDraft' in enabled[0], false)
})

test('换算和条码独立开启，可绑定不同属性', () => {
  const state = restoreProductVariantSettings(legacy())
  state.combinations[1].barcode = '69201827402'
  const payload = serialize(state, { unitCombinationIds: [101], barcodeCombinationIds: [102] })
  assert.deepEqual(payload[0].unitConversions, [{ fromUnitId: 2, value: 15 }])
  assert.equal(payload[0].barcode, '')
  assert.deepEqual(payload[1].unitConversions, [])
  assert.equal(payload[1].barcode, '69201827402')
  assert.equal(payload[1].retailPrice, 20)
})

test('删除行清理活动字段和停用草稿，不会自动重新出现', () => {
  const state = restoreProductVariantSettings(serialize(restoreProductVariantSettings(legacy()), {
    unitConversionEnabled: false, barcodeEnabled: false
  }))
  const payload = serialize(state, { unitCombinationIds: [], barcodeCombinationIds: [] })
  assert.deepEqual(payload[0].unitConversions, [])
  assert.equal(payload[0].barcode, '')
  assert.equal('unitConversionsDraft' in payload[0], false)
  assert.equal('barcodeDraft' in payload[0], false)
  assert.equal(hasVariantUnitConversionConfig(payload[0]), false)
  assert.equal(hasVariantBarcodeConfig(payload[0]), false)
  const reopened = restoreProductVariantSettings(payload)
  assert.deepEqual(reopened.unitCombinationIds, [])
  assert.deepEqual(reopened.barcodeCombinationIds, [])
})

test('有明确停用标记的旧数据不能自行开启，新属性无配置不受其它属性影响', () => {
  const source = legacy()
  source[0].unitConversionsEnabled = false
  source[0].barcodeEnabled = false
  const state = restoreProductVariantSettings(source)
  assert.equal(state.unitConversionEnabled, false)
  assert.equal(state.barcodeEnabled, false)
  assert.equal(hasVariantUnitConversionConfig(state.combinations[1]), false)
  assert.equal(hasVariantBarcodeConfig(state.combinations[1]), false)
  const payload = serialize(state)
  assert.deepEqual(payload[0].unitConversions, [])
  assert.equal(payload[0].barcode, '')
  assert.deepEqual(payload[0].unitConversionsDraft, [{ fromUnitId: 2, value: 15 }])
})

test('空数据可正常恢复，序列化不修改源对象', () => {
  assert.deepEqual(restoreProductVariantSettings(null).combinations, [])
  const state = restoreProductVariantSettings(legacy())
  const snapshot = JSON.stringify(state)
  const payload = serialize(state)
  payload[0].unitConversions[0].value = 100
  assert.equal(JSON.stringify(state), snapshot)
})
