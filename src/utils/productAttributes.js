export const attributeStockMerged = product => product?.attributeStockMerged !== false

export function productVariants(product, usage = {}) {
  if (!product?.enableAttributes || !Array.isArray(product.attributeCombinations)) return []
  const counts = usage?.[String(product.id)] || {}
  return product.attributeCombinations
    .filter(variant => variant && variant.enabled !== false)
    .map((variant, index) => ({ variant, index }))
    .sort((a, b) => (Number(counts[b.variant.id]) || 0) - (Number(counts[a.variant.id]) || 0) || a.index - b.index)
    .map(entry => entry.variant)
}

export const productVariantRequired = product => !attributeStockMerged(product) && productVariants(product).length > 0

export const productAttributesLabel = product => productVariants(product).map(variant => variant.name).filter(Boolean).join('、') || '无'
