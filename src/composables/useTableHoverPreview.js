import { onBeforeUnmount, shallowRef, useId } from 'vue'

// Allow room for the header, column headings, and pagination.
// These heights match GoodsHoverTable's compact rows.
const ROW_HEIGHT = 25
const MAX_ROWS = 6
const CHROME_HEIGHT = 85
const TOTAL_ROW_HEIGHT = 25
const CLOSE_DELAY = 160

const contains = (element, target) => Boolean(target?.nodeType && element?.contains(target))

export function useTableHoverPreview({ width, hasTotals = false }) {
  const preview = shallowRef(null)
  const previewId = useId()
  const chromeHeight = CHROME_HEIGHT + (hasTotals ? TOTAL_ROW_HEIGHT : 0)
  let listeners
  let closeTimer

  function cancelScheduledClose() {
    clearTimeout(closeTimer)
    closeTimer = undefined
  }

  function closePreview() {
    cancelScheduledClose()
    listeners?.abort()
    listeners = null
    preview.value = null
  }

  function getPanel() {
    return preview.value?.anchor.ownerDocument.getElementById(previewId)
  }

  function isInsidePreview(target) {
    return contains(preview.value?.anchor, target) || contains(getPanel(), target)
  }

  function scheduleClosePreview(event) {
    if (!preview.value || event?.pointerType === 'touch') return
    if (isInsidePreview(event?.relatedTarget)) {
      cancelScheduledClose()
      return
    }
    // The floating table is teleported and there is a small gap below/above the trigger.
    if (closeTimer === undefined) closeTimer = setTimeout(closePreview, CLOSE_DELAY)
  }

  function openPreview(data, event, { rowCount }) {
    const anchor = event.currentTarget
    const document = anchor.ownerDocument
    const view = document.defaultView
    const fromFocus = event.type === 'focus'
    if (event.pointerType === 'touch' || (fromFocus
      ? !anchor.matches(':focus-visible')
      : !anchor.contains(document.elementFromPoint(event.clientX, event.clientY)))) return

    if (preview.value?.anchor === anchor) {
      cancelScheduledClose()
      return
    }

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
      anchor,
      data,
      pageSize: Math.max(1, Math.min(MAX_ROWS, Math.floor((availableHeight - chromeHeight) / ROW_HEIGHT))),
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
    document.addEventListener('pointermove', move => {
      if (move.pointerType === 'touch') return
      if (isInsidePreview(move.target)) cancelScheduledClose()
      else scheduleClosePreview()
    }, { capture: true, signal })
    document.documentElement.addEventListener('pointerleave', closePreview, { signal })
    document.addEventListener('pointerdown', down => {
      if (contains(getPanel(), down.target)) cancelScheduledClose()
      else closePreview()
    }, { capture: true, signal })
    document.addEventListener('focusout', focus => {
      if (contains(getPanel(), focus.target) && focus.relatedTarget && !isInsidePreview(focus.relatedTarget)) {
        closePreview()
      }
    }, { signal })
    document.addEventListener('keydown', key => {
      const panel = getPanel()
      if (key.key === 'Escape') {
        if (contains(panel, key.target)) anchor.focus({ preventScroll: true })
        closePreview()
      } else if (key.key === 'Tab') {
        // The pager is teleported to body, outside the trigger's normal tab order.
        const buttons = panel?.querySelectorAll('button:not(:disabled)')
        if (!buttons?.length) return
        if (key.target === anchor && !key.shiftKey) {
          key.preventDefault()
          buttons[0].focus()
        } else if (key.shiftKey && key.target === buttons[0]) {
          key.preventDefault()
          anchor.focus({ preventScroll: true })
        } else if (!key.shiftKey && key.target === buttons[buttons.length - 1]) {
          anchor.focus({ preventScroll: true })
          closePreview()
        }
      }
    }, { signal })
    view.addEventListener('scroll', scroll => {
      if (!contains(getPanel(), scroll.target)) closePreview()
    }, { capture: true, passive: true, signal })
    view.addEventListener('resize', closePreview, { signal })
    view.addEventListener('blur', closePreview, { signal })
  }

  onBeforeUnmount(closePreview)
  return { preview, previewId, openPreview, closePreview, scheduleClosePreview }
}
