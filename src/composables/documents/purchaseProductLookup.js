// Raw materials and finished products use independent ID sequences.
import { attributeStockMerged, productVariants, productVariantRequired } from '../../utils/productAttributes.js'

const productKey = (type, id) => `${type}:${id}`

export function purchaseVariants(product) {
  return productVariants(product)
}

// Variant IDs are local to the product. A new selection must not inherit the old ID.
export function selectPurchaseVariant(item, product, variantId) {
  const variants = purchaseVariants(product)
  const variant = variantId === undefined && variants.length
    ? variants[0]
    : variants.find(candidate => String(candidate.id) === String(variantId))
  item.variantId = variant ? String(variant.id) : ''
  item.variantName = variant?.name || ''
  item.variantRequired = productVariantRequired(product)
  item.specification = product?.specification || ''
}

export function indexPurchaseProducts(products) {
  const byId = new Map()
  const entries = []
  for (const product of products) {
    if (product.enabled === false) continue
    byId.set(productKey(product.productType, product.id), product)
    entries.push({
      product,
      fields: [product.code, product.name, product.specification, ...purchaseVariants(product).map(variant => variant.name)].filter(Boolean)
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
    const variantKey = `${key}:variant:${Number(balance.variantId ?? balance.variant_id) || 0}`
    add(variantKey, quantity)
    add(`${variantKey}:${balance.warehouseId}`, quantity)
  }
  return (product, item = {}) => {
    const variantId = attributeStockMerged(product) || item.productId && (String(product?.id) !== String(item.productId)
      || (item.productType || 'raw-material') !== product?.productType) ? 0 : Number(item.variantId)
    if (!balances.length) {
      const source = variantId
        ? purchaseVariants(product).find(variant => Number(variant.id) === variantId)
        : product
      return Number(source?.currentStock ?? source?.stock ?? 0)
    }
    const key = productKey(product?.productType || '', product?.id)
    const baseKey = variantId ? `${key}:variant:${variantId}` : key
    return quantities.get(item.warehouseId ? `${baseKey}:${item.warehouseId}` : baseKey) ?? 0
  }
}
