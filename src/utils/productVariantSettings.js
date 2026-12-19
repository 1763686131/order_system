const owns = (value, key) => Object.prototype.hasOwnProperty.call(value, key)
const copyConversions = value => Array.isArray(value) ? value.map(row => ({ ...row })) : []
const barcodeText = value => String(value ?? '')

export const hasVariantUnitConversionConfig = combo => Boolean(combo && (
  combo.unitConversionsEnabled === true
  || (Array.isArray(combo.unitConversions) && combo.unitConversions.length > 0)
  || owns(combo, 'unitConversionsDraft')
))

export const hasVariantBarcodeConfig = combo => Boolean(combo && (
  combo.barcodeEnabled === true
  || barcodeText(combo.barcode).trim()
  || owns(combo, 'barcodeDraft')
))

// 旧档案没有启用标记：有数据即启用。明确关闭的配置只回填编辑器，不提供给单据使用。
export function restoreProductVariantSettings(value) {
  const source = Array.isArray(value) ? value : []
  return {
    unitConversionEnabled: source.some(combo => combo.unitConversionsEnabled === true
      || (combo.unitConversionsEnabled !== false && Array.isArray(combo.unitConversions) && combo.unitConversions.length > 0)),
    barcodeEnabled: source.some(combo => combo.barcodeEnabled === true
      || (combo.barcodeEnabled !== false && barcodeText(combo.barcode).trim())),
    unitCombinationIds: source.filter(hasVariantUnitConversionConfig).map(combo => combo.id),
    barcodeCombinationIds: source.filter(hasVariantBarcodeConfig).map(combo => combo.id),
    combinations: source.map(combo => ({
      ...combo,
      unitConversions: copyConversions(combo.unitConversionsEnabled === false && owns(combo, 'unitConversionsDraft')
        ? combo.unitConversionsDraft : combo.unitConversions),
      barcode: barcodeText(combo.barcodeEnabled === false && owns(combo, 'barcodeDraft')
        ? combo.barcodeDraft : combo.barcode)
    }))
  }
}

// 单据继续仅读取原有字段；关闭时把配置移入草稿字段，避免规则仍生效或重新开启时丢失。
export function serializeProductVariantSettings(combinations, settings) {
  const unitIds = new Set(settings.unitCombinationIds.map(String))
  const barcodeIds = new Set(settings.barcodeCombinationIds.map(String))
  return combinations.map(combo => {
    const copy = { ...combo }
    const hasUnits = unitIds.has(String(combo.id))
    const hasBarcode = barcodeIds.has(String(combo.id))
    copy.unitConversionsEnabled = hasUnits && settings.unitConversionEnabled
    copy.barcodeEnabled = hasBarcode && settings.barcodeEnabled
    copy.unitConversions = copy.unitConversionsEnabled ? copyConversions(combo.unitConversions) : []
    copy.barcode = copy.barcodeEnabled ? barcodeText(combo.barcode) : ''
    delete copy.unitConversionsDraft
    delete copy.barcodeDraft
    if (hasUnits && !copy.unitConversionsEnabled) copy.unitConversionsDraft = copyConversions(combo.unitConversions)
    if (hasBarcode && !copy.barcodeEnabled) copy.barcodeDraft = barcodeText(combo.barcode)
    return copy
  })
}
