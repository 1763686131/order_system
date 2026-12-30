<template>
  <div class="table-row-actions" role="group" :aria-label="documentNo ? `单据 ${documentNo} 的操作` : '单据操作'">
    <button ref="viewButton" class="table-action-button" type="button" title="查看明细" aria-label="查看明细" @click.stop="emit('view')">
      <Eye :size="15" aria-hidden="true" />
    </button>
    <button v-if="actions.length" ref="trigger" class="table-action-button" type="button"
      :title="moreLabel" :aria-label="moreLabel" aria-haspopup="menu" :aria-expanded="open"
      :aria-controls="open ? menuId : undefined" :aria-busy="reviewing || undefined" :disabled="disabled"
      @click.stop="open ? closeMenu(true) : openMenu()" @keydown.down.stop.prevent="openMenu()" @keydown.up.stop.prevent="openMenu(-1)">
      <LoaderCircle v-if="reviewing" class="review-spinner" :size="15" aria-hidden="true" />
      <EllipsisVertical v-else :size="15" aria-hidden="true" />
    </button>
  </div>

  <Teleport to="body">
    <div v-if="open" :id="menuId" ref="menu" class="inventory-list-actions-menu" role="menu"
      :aria-label="documentNo ? `单据 ${documentNo} 操作` : '单据操作'" :style="menuStyle"
      @keydown="handleMenuKeydown">
      <button v-for="action in actions" :key="action.id" :class="{ 'is-danger': action.danger }"
        type="button" role="menuitem" tabindex="-1" @click="runAction(action.id)">
        <component :is="action.icon" :size="15" aria-hidden="true" />
        {{ action.label }}
      </button>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, useId, watch } from 'vue'
import { Check, EllipsisVertical, Eye, LoaderCircle, RotateCcw } from '@lucide/vue'

const props = defineProps({
  documentNo: { type: String, default: '' },
  menuActions: { type: Array, default: null },
  menuDisabled: Boolean,
  reviewAction: { type: String, default: '' },
  reviewDisabled: Boolean,
  reviewing: Boolean
})
const emit = defineEmits(['view', 'review', 'action'])

const menuId = useId()
const viewButton = ref(null)
const trigger = ref(null)
const menu = ref(null)
const open = ref(false)
const menuStyle = shallowRef({})
const reviewLabel = computed(() => props.reviewAction === 'reverse' ? '反审核' : '审核')
const moreLabel = computed(() => props.reviewing ? `${reviewLabel.value}中…` : '更多操作')
const actions = computed(() => props.menuActions ?? (props.reviewAction ? [{
  id: props.reviewAction,
  label: reviewLabel.value,
  icon: props.reviewAction === 'reverse' ? RotateCcw : Check
}] : []))
const disabled = computed(() => props.menuDisabled || props.reviewDisabled || props.reviewing)
const viewportMargin = 8
const menuGap = 6

function menuItems() {
  return Array.from(menu.value?.querySelectorAll('[role="menuitem"]') ?? [])
}

function focusMenuItem(index) {
  menuItems().at(index)?.focus()
}

function handleMenuKeydown(event) {
  if (event.key === 'Escape' || event.key === 'Tab') {
    if (event.key === 'Escape') {
      event.preventDefault()
      event.stopPropagation()
    }
    closeMenu(true)
    return
  }

  if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  const items = menuItems()
  if (!items.length) return

  const current = items.indexOf(document.activeElement)
  if (event.key === 'Home') items[0].focus()
  else if (event.key === 'End') items.at(-1).focus()
  else if (event.key === 'ArrowDown') items[(current + 1) % items.length].focus()
  else items.at(current <= 0 ? -1 : current - 1).focus()
}

function closeOnOutside(event) {
  if (!trigger.value?.contains(event.target) && !menu.value?.contains(event.target)) closeMenu()
}

function closeOnScroll(event) {
  if (!menu.value?.contains(event.target)) closeMenu()
}

function closeMenu(restoreFocus = false) {
  if (!open.value) return
  open.value = false
  document.removeEventListener('pointerdown', closeOnOutside, true)
  document.removeEventListener('focusin', closeOnOutside)
  document.removeEventListener('scroll', closeOnScroll, true)
  window.removeEventListener('resize', closeMenu)
  if (restoreFocus === true) trigger.value?.focus({ preventScroll: true })
}

async function openMenu(index = 0) {
  if (!actions.value.length || disabled.value) return
  if (open.value) return focusMenuItem(index)

  menuStyle.value = { visibility: 'hidden' }
  open.value = true
  document.addEventListener('pointerdown', closeOnOutside, true)
  document.addEventListener('focusin', closeOnOutside)
  document.addEventListener('scroll', closeOnScroll, true)
  window.addEventListener('resize', closeMenu)

  await nextTick()
  if (!open.value || !trigger.value || !menu.value) return
  const rect = trigger.value.getBoundingClientRect()
  const { offsetWidth: width, offsetHeight: height } = menu.value
  const availableWidth = document.documentElement.clientWidth
  const below = rect.bottom + menuGap
  const top = below + height <= window.innerHeight - viewportMargin ? below : rect.top - height - menuGap
  menuStyle.value = {
    left: `${Math.max(viewportMargin, Math.min(rect.right - width, availableWidth - width - viewportMargin))}px`,
    top: `${Math.max(viewportMargin, Math.min(top, window.innerHeight - height - viewportMargin))}px`
  }
  await nextTick()
  if (open.value) focusMenuItem(index)
}

function runAction(id) {
  if (disabled.value) return
  closeMenu()
  // The more-actions button may be disabled or removed while the action runs.
  viewButton.value?.focus({ preventScroll: true })
  if (props.menuActions) emit('action', id)
  else emit('review', id === 'reverse')
}

watch([actions, disabled], () => {
  if (!open.value) return
  const focusInMenu = menu.value?.contains(document.activeElement)
  closeMenu()
  if (focusInMenu) viewButton.value?.focus({ preventScroll: true })
})
onBeforeUnmount(closeMenu)
</script>

<style scoped src="@/assets/styles/table-row-actions.css"></style>

<style scoped>
.table-action-button:hover:not(:disabled),
.table-action-button[aria-expanded="true"] { color: var(--inv-accent, #3c5973); background: var(--inv-tint, #eff4f8); }
.table-action-button:focus-visible,
.inventory-list-actions-menu button:focus-visible { outline: 2px solid var(--inv-accent, #3c5973); outline-offset: -2px; }
.table-action-button:disabled { cursor: not-allowed; }
.table-action-button:disabled:not([aria-busy="true"]) { opacity: .5; }
.review-spinner { animation: inventory-review-spin .9s linear infinite; }
@keyframes inventory-review-spin { to { transform: rotate(360deg); } }

.inventory-list-actions-menu {
  position: fixed;
  z-index: 2200;
  box-sizing: border-box;
  width: min(156px, calc(100vw - 16px));
  max-height: calc(100vh - 16px);
  overflow: auto;
  padding: 5px;
  border: 1px solid var(--inv-border, #e2e7ed);
  border-radius: var(--inv-radius, 8px);
  background: var(--inv-surface, #fff);
  box-shadow: 0 8px 24px rgb(32 44 58 / 14%);
}
.inventory-list-actions-menu button {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: 34px;
  padding: 6px 10px;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: var(--inv-text, #202c3a);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.inventory-list-actions-menu button:is(:hover, :focus) { background: var(--inv-tint, #eff4f8); }
.inventory-list-actions-menu button.is-danger { color: var(--inv-danger, #8c3e3a); }
.inventory-list-actions-menu button.is-danger:is(:hover, :focus) { background: var(--inv-danger-bg, #fbf1f0); }

@media (max-width: 600px), (pointer: coarse) {
  .table-row-actions { gap: 8px; }
  .table-action-button { flex-basis: 44px; height: 44px; }
  .inventory-list-actions-menu button { min-height: 44px; }
}
@media (prefers-reduced-motion: reduce) { .review-spinner { animation: none; } }
</style>
