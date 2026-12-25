import { onBeforeUnmount, shallowRef } from 'vue'

const MARGIN = 12
const GAP = 5
const MAX_WIDTH = 840
const MAX_HEIGHT = 360
const COMFORTABLE_HEIGHT = 176

// Keep the picker outside the table's scroll clipping and on one side of the input.
export function useInventoryProductPickerPosition() {
  const pickerStyle = shallowRef({})
  let anchor = null

  function updatePickerPosition() {
    if (!anchor?.isConnected) return
    const rect = anchor.getBoundingClientRect()
    const width = Math.max(0, Math.min(MAX_WIDTH, window.innerWidth - 2 * MARGIN))
    const left = Math.max(MARGIN, Math.min(rect.left, window.innerWidth - width - MARGIN))
    const top = Math.max(MARGIN, rect.bottom + GAP)
    const bottom = Math.max(MARGIN, window.innerHeight - rect.top + GAP)
    const below = window.innerHeight - top - MARGIN
    const above = window.innerHeight - bottom - MARGIN
    const placeBelow = below >= COMFORTABLE_HEIGHT || below >= above
    const style = {
      left: left + 'px',
      width: width + 'px',
      top: placeBelow ? top + 'px' : '',
      bottom: placeBelow ? '' : bottom + 'px',
      maxHeight: Math.max(0, Math.min(MAX_HEIGHT, placeBelow ? below : above)) + 'px'
    }
    if (Object.keys(style).some(key => pickerStyle.value[key] !== style[key])) pickerStyle.value = style
  }

  function anchorPicker(element) {
    anchor = element
    updatePickerPosition()
    window.addEventListener('resize', updatePickerPosition)
    window.addEventListener('scroll', updatePickerPosition, true)
  }

  function detachPicker() {
    if (!anchor) return
    anchor = null
    window.removeEventListener('resize', updatePickerPosition)
    window.removeEventListener('scroll', updatePickerPosition, true)
    pickerStyle.value = {}
  }

  onBeforeUnmount(detachPicker)
  return { pickerStyle, anchorPicker, detachPicker, updatePickerPosition }
}
