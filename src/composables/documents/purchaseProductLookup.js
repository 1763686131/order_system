// Raw materials and finished products use independent ID sequences.
const productKey = (type, id) => `${type}:${id}`

export function indexPurchaseProducts(products) {
  const byId = new Map()
  const entries = []
  for (const product of products) {
    if (product.enabled === false) continue
    byId.set(productKey(product.productType, product.id), product)
    entries.push({
      product,
      fields: [product.code, product.name, product.specification].filter(Boolean)
        .map(value => String(value).toLowerCase())
    })
  }
  return {
    entries,
    selected: item => byId.get(productKey(item.productType || 'raw-material', item.productId))
  }
}

export function searchPurchaseProducts(entries, text) {
  const keyword = String(text || '').trim().toLowerCase()
  const results = []
  for (const { product, fields } of entries) {
    if (keyword && !fields.some(field => field.includes(keyword))) continue
    results.push(product)
    if (results.length === 80) break
  }
  return results
}

export function indexPurchaseStock(balances, storeId) {
  const quantities = new Map()
  const add = (key, quantity) => quantities.set(key, (quantities.get(key) || 0) + quantity)
  for (const balance of balances) {
    if (storeId && String(balance.storeId) !== String(storeId)) continue
    const key = productKey(balance.productType || '', balance.productId)
    const quantity = Number(balance.quantity) || 0
    add(key, quantity)
    add(`${key}:${balance.warehouseId}`, quantity)
  }
  return (product, item = {}) => {
    if (!balances.length) return Number(product?.currentStock ?? product?.stock ?? 0)
    const key = productKey(product?.productType || '', product?.id)
    return quantities.get(item.warehouseId ? `${key}:${item.warehouseId}` : key) ?? 0
  }
}
