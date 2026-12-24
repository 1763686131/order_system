export const normalizePrintItemAttributes = (items) => (Array.isArray(items) ? items : []).map(item => {
  const rawVariantName = String(item?.variantName || item?.variant_name || item?.attribute || '').trim()
  const variantId = item?.variantId ?? item?.variant_id ?? 0
  const hasVariantId = Number.isFinite(Number(variantId)) && Number(variantId) > 0
  const variantName = rawVariantName === '无' && !hasVariantId ? '' : rawVariantName
  return {
    ...item,
    variantId,
    variantName,
    attribute: variantName
  }
})

export const normalizePrintTemplateHtml = (html, design) => {
  if (typeof DOMParser === 'undefined') return html

  const document = new DOMParser().parseFromString(
    `<body>${String(html || '')}</body>`,
    'text/html'
  )

  document.body.querySelectorAll('table th, table td').forEach((cell) => {
    cell.style.setProperty('vertical-align', 'middle', 'important')
    cell.style.setProperty('line-height', 'normal', 'important')
  })

  const textElements = (design?.pages || [])
    .flatMap(page => page?.elements || [])
    .filter(element => (
      String(element?.type || '').toLowerCase() === 'text' &&
      String(element?.style?.writingMode || '').startsWith('vertical')
    ))
  const wrappers = Array.from(document.body.querySelectorAll('[data-element-id]'))

  textElements.forEach((element) => {
    const writingMode = element.style.writingMode || 'vertical-rl'
    const textOrientation = element.style.textOrientation || 'mixed'
    const matchingWrappers = wrappers.filter(wrapper => (
      wrapper.getAttribute('data-element-id') === String(element.id)
    ))

    matchingWrappers.forEach((wrapper) => {
      wrapper.dataset.lodopVerticalWrapper = 'true'

      const contentNodes = Array.from(
        wrapper.querySelectorAll('[data-text-content="true"]')
      )
      const fallbackContent = contentNodes.length === 0
        ? Array.from(wrapper.querySelectorAll('div')).find(node => (
            node.children.length === 0 && node.textContent?.trim()
          ))
        : null
      const targets = [wrapper, ...contentNodes]
      const printableContentNodes = contentNodes.length > 0
        ? contentNodes
        : [fallbackContent || wrapper]

      if (fallbackContent) targets.push(fallbackContent)

      targets.forEach((target) => {
        target.style.setProperty('writing-mode', writingMode, 'important')
        target.style.setProperty('-webkit-writing-mode', writingMode, 'important')
        target.style.setProperty('text-orientation', textOrientation, 'important')
      })

      printableContentNodes.forEach((target) => {
        target.dataset.lodopVerticalText = 'true'
        target.dataset.lodopVerticalAlign = element.style.verticalAlign || 'top'
      })
    })
  })

  return document.body.innerHTML
}

export const wrapPrintTemplateThumbnailHtml = html => `<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <style>
      html, body { width: 100%; height: 100%; margin: 0; padding: 0; overflow: hidden; background: transparent; }
      body { display: flex; align-items: flex-start; justify-content: center; }
      #preview-paper-viewport { flex: 0 0 auto; align-self: flex-start; overflow: hidden; }
      #preview-paper-content { width: max-content; transform-origin: top left; }
      * { box-sizing: border-box; }
    </style>
  </head>
  <body><div id="preview-paper-viewport"><div id="preview-paper-content">${html}</div></div></body>
</html>`
