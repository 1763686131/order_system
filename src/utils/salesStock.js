export const getSalesStock = (product, storeId, warehouseId, variantId = null) => {
  if (!storeId || !warehouseId) return 0
  const activeVariants = Array.isArray(product?.attributeCombinations)
    ? product.attributeCombinations.filter(item => item && item.enabled !== false)
    : []
  const splitStockRequired = product?.attributeStockMerged === false && activeVariants.length > 0
  const hasSelectedVariant = splitStockRequired && variantId !== null && variantId !== undefined && variantId !== ''
  if (splitStockRequired && !hasSelectedVariant) return 0
  const variant = hasSelectedVariant
    ? product?.attributeCombinations?.find(item => String(item.id) === String(variantId))
    : null
  const balances = hasSelectedVariant ? (variant?.stockByWarehouse || []) : (product?.stockByWarehouse || [])
  return balances.reduce((total, row) => {
    if (
      String(row.storeId) !== String(storeId) ||
      String(row.warehouseId) !== String(warehouseId)
    ) return total
    return total + (Number(row.availableQuantity) || 0)
  }, 0)
}

export const salesProductMatchesLocation = (product, storeId, warehouseId) => {
  const assignedStore = !storeId || product.storeIds?.some(id => String(id) === String(storeId))
  const defaultWarehouse = !warehouseId || !product.warehouseId || String(product.warehouseId) === String(warehouseId)
  const hasWarehouseStock = product.stockByWarehouse?.some(row =>
    String(row.storeId) === String(storeId) && (!warehouseId || String(row.warehouseId) === String(warehouseId))
  )
  return (assignedStore && defaultWarehouse) || Boolean(hasWarehouseStock)
}

export const createSalesSubmitKey = () => {
  let lastPayload
  let key
  return (payload) => {
    const serialized = JSON.stringify(payload)
    if (serialized !== lastPayload) {
      lastPayload = serialized
      key = globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`
    }
    return key
  }
}
