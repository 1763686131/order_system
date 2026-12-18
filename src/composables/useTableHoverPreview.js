import { onBeforeUnmount, shallowRef, useId } from 'vue'

// Allow room for the header, column headings, and the remaining-rows notice.
// These heights match GoodsHoverTable's compact rows.
const ROW_HEIGHT = 25
const MAX_ROWS = 6
const CHROME_HEIGHT = 76
const TOTAL_ROW_HEIGHT = 25

export function useTableHoverPreview({ width, hasTotals = false }) {
  const preview = shallowRef(null)
  const previewId = useId()
  const chromeHeight = CHROME_HEIGHT + (hasTotals ? TOTAL_ROW_HEIGHT : 0)
  let listeners

  function closePreview() {
    listeners?.abort()
    listeners = null
    preview.value = null
  }

  function openPreview(data, event, { rowCount }) {
    const anchor = event.currentTarget
    const document = anchor.ownerDocument
    const view = document.defaultView
    const fromFocus = event.type === 'focus'
    if (event.pointerType === 'touch' || (fromFocus
      ? !anchor.matches(':focus-visible')
      : !anchor.contains(document.elementFromPoint(event.clientX, event.clientY)))) return

    const rect = anchor.getBoundingClientRect()
    const { clientWidth, clientHeight } = document.documentElement
    const edge = 8
    const gap = 6
    const panelWidth = Math.min(width, clientWidth - edge * 2)
    const below = clientHeight - rect.bottom - gap - edge
    const above = rect.top - gap - edge
    const preferredHeight = chromeHeight + ROW_HEIGHT * Math.max(1, Math.min(rowCount, MAX_ROWS))
    const openBelow = below >= preferredHeight || below >= above
    const availableHeight = openBelow ? below : above
    if (panelWidth <= 0 || availableHeight <= 0) return

    closePreview()
    preview.value = {
      data,
      limit: Math.max(1, Math.min(MAX_ROWS, Math.floor((availableHeight - chromeHeight) / ROW_HEIGHT))),
      position: {
        left: `${Math.max(edge, Math.min(rect.left, clientWidth - panelWidth - edge))}px`,
        width: `${panelWidth}px`,
        maxHeight: `${availableHeight}px`,
        ...(openBelow ? { top: `${rect.bottom + gap}px` } : { bottom: `${clientHeight - rect.top + gap}px` })
      }
    }

    listeners = new AbortController()
    const { signal } = listeners
    // A column reorder can move an anchor without reliably firing its pointerleave.
    if (!fromFocus) {
      document.addEventListener('pointermove', move => {
        if (!anchor.contains(move.target)) closePreview()
      }, { capture: true, signal })
      document.documentElement.addEventListener('pointerleave', closePreview, { signal })
    }
    document.addEventListener('pointerdown', closePreview, { capture: true, signal })
    document.addEventListener('keydown', key => {
      if (key.key === 'Escape') closePreview()
    }, { signal })
    view.addEventListener('scroll', closePreview, { capture: true, passive: true, signal })
    view.addEventListener('resize', closePreview, { signal })
    view.addEventListener('blur', closePreview, { signal })
  }

  onBeforeUnmount(closePreview)
  return { preview, previewId, openPreview, closePreview }
}
