export const getSalesStock = (product, storeId, warehouseId) => {
  if (!storeId || !warehouseId) return 0
  const balance = product?.stockByWarehouse?.find(row =>
    String(row.storeId) === String(storeId) && String(row.warehouseId) === String(warehouseId)
  )
  return Number(balance?.availableQuantity) || 0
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
