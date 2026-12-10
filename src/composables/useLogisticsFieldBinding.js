import { reactive } from 'vue'

export function useLogisticsFieldBinding(apply) {
  const binding = reactive({
    field: null,
    dragging: false,
    hovered: null,
    select(type, key) {
      binding.field = binding.field?.type === type && binding.field.key === key ? null : { type, key }
    },
    startDrag(type, key, event, options = {}) {
      if (!event.dataTransfer) return
      event.dataTransfer.setData('text/plain', key ?? '')
      event.dataTransfer.effectAllowed = 'move'
      binding.field = { type, key, sourceId: options.sourceId }
      binding.dragging = true
    },
    clear() {
      binding.field = null
      binding.dragging = false
      binding.hovered = null
    },
    isHovered(type, target) {
      return binding.hovered?.type === type && binding.hovered.target === target
    },
    target(type, target, hoverKey = target) {
      const assign = event => {
        event.preventDefault()
        event.stopPropagation()
        const field = binding.field
        binding.clear()
        apply(type, field.key, target, field)
      }
      return {
        click(event) {
          if (!binding.dragging && binding.field?.type === type) assign(event)
        },
        dragover(event) {
          if (!binding.dragging || binding.field?.type !== type) return
          event.preventDefault()
          if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
          if (!binding.isHovered(type, hoverKey)) binding.hovered = { type, target: hoverKey }
        },
        dragleave(event) {
          if (!event.currentTarget.contains(event.relatedTarget) && binding.isHovered(type, hoverKey)) binding.hovered = null
        },
        drop(event) {
          if (binding.dragging && binding.field?.type === type) assign(event)
        }
      }
    }
  })
  return binding
}
