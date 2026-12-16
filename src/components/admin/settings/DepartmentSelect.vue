<template>
  <div ref="root" class="department-picker" :class="{ 'is-open': open }" @focusout="onFocusOut" @keydown.tab="close" @keydown.esc="onEscape">
    <div class="department-picker-control" :class="{ 'has-binding': modelValue !== null, 'is-disabled': disabled }">
      <button
        :id="id" ref="trigger" class="department-picker-trigger" type="button" role="combobox"
        :aria-labelledby="`${id}-label ${id}-value`" :aria-describedby="describedBy" aria-haspopup="listbox"
        :aria-expanded="open" :aria-controls="open ? menuId : undefined"
        :aria-activedescendant="open ? optionId(activeIndex) : undefined"
        :disabled="disabled" @click="toggle" @keydown="onTriggerKeydown"
      >
        <Building2 class="department-picker-building" :size="15" aria-hidden="true" />
        <span :id="`${id}-value`" class="department-picker-value" :title="selectedOption.name">{{ selectedOption.name }}</span>
        <ChevronDown class="department-picker-chevron" :size="14" aria-hidden="true" />
      </button>
      <button
        v-if="modelValue !== null" class="department-picker-clear" type="button"
        :aria-label="`清除${label}部门绑定`" title="清除部门绑定" :disabled="disabled" @click="choose(defaultOption)"
      >
        <X :size="14" aria-hidden="true" />
      </button>
    </div>

    <div
      v-if="open" :id="menuId" class="department-picker-menu" :class="{ 'opens-up': menuPlacement.above }"
      :style="{ '--available-height': `${menuPlacement.height}px` }" role="listbox" :aria-labelledby="`${id}-label`"
    >
      <div
        :id="optionId(0)" class="department-picker-option department-picker-unbound"
        :class="optionClasses(defaultOption, 0)" role="option" :aria-selected="modelValue === null"
        @mousedown.prevent @click="choose(defaultOption)"
      >
        <span>{{ defaultOption.name }}</span>
        <span class="department-picker-default">默认</span>
        <Check v-if="modelValue === null" class="department-picker-check" :size="14" aria-hidden="true" />
      </div>

      <div v-if="departmentOptions.length" ref="optionList" class="department-picker-options" role="presentation">
        <div
          v-for="(option, index) in departmentOptions" :id="optionId(index + 1)" :key="option.id"
          class="department-picker-option" :class="optionClasses(option, index + 1)"
          role="option" :aria-selected="option.id === modelValue" :aria-disabled="option.disabled || undefined"
          @mousedown.prevent @click="choose(option)"
        >
          <span :title="option.name">{{ option.name }}</span>
          <Check v-if="option.id === modelValue && !option.disabled" class="department-picker-check" :size="14" aria-hidden="true" />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onDeactivated, ref, watch } from 'vue'
import { Building2, Check, ChevronDown, X } from '@lucide/vue'

const props = defineProps({
  modelValue: { type: Number, default: null },
  departments: { type: Array, default: () => [] },
  disabled: Boolean,
  id: { type: String, required: true },
  label: { type: String, required: true },
  describedBy: String
})
const emit = defineEmits(['update:modelValue'])
const root = ref(null)
const trigger = ref(null)
const optionList = ref(null)
const open = ref(false)
const activeIndex = ref(0)
const menuPlacement = ref({ above: false, height: 312 })
const defaultOption = { id: null, name: '全部员工（不绑定）' }
const menuId = computed(() => `${props.id}-options`)
const optionId = index => `${menuId.value}-${index}`
const departmentOptions = computed(() => {
  if (props.modelValue === null || props.departments.some(department => department.id === props.modelValue)) return props.departments
  return [{ id: props.modelValue, name: '原部门已停用或删除', disabled: true }, ...props.departments]
})
const options = computed(() => [defaultOption, ...departmentOptions.value])
const selectedIndex = computed(() => options.value.findIndex(option => option.id === props.modelValue))
const selectedOption = computed(() => options.value[selectedIndex.value] || defaultOption)
let typeahead = ''
let lastKeyTime = 0

function optionClasses(option, index) {
  return { 'is-selected': option.id === props.modelValue, 'is-active': index === activeIndex.value && option.id !== props.modelValue, 'is-unavailable': option.disabled }
}

function activate(index) {
  activeIndex.value = index
  if (index === 0) return
  nextTick(() => {
    const list = optionList.value
    const row = list?.children[index - 1]
    if (!row || activeIndex.value !== index) return
    const top = row.offsetTop
    const bottom = top + row.offsetHeight
    if (top < list.scrollTop) list.scrollTop = top
    else if (bottom > list.scrollTop + list.clientHeight) list.scrollTop = bottom - list.clientHeight
  })
}

function close() {
  open.value = false
  typeahead = ''
}

function openPicker() {
  if (props.disabled || open.value) return
  open.value = true
  activate(selectedOption.value.disabled ? 0 : selectedIndex.value)
  trigger.value?.focus()
}

function toggle() {
  if (open.value) close()
  else openPicker()
}

function choose(option) {
  if (props.disabled || !option || option.disabled) return
  emit('update:modelValue', option.id)
  close()
  trigger.value?.focus()
}

function onFocusOut(event) {
  if (event.relatedTarget && !root.value?.contains(event.relatedTarget)) close()
}

function onEscape(event) {
  if (!open.value) return
  event.preventDefault()
  event.stopPropagation()
  close()
  trigger.value?.focus()
}

function onTriggerKeydown(event) {
  if (event.isComposing) return
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    if (!open.value) {
      openPicker()
      return
    }
    const step = event.key === 'ArrowDown' ? 1 : -1
    for (let index = activeIndex.value + step; index >= 0 && index < options.value.length; index += step) {
      if (!options.value[index].disabled) {
        activate(index)
        break
      }
    }
  } else if (open.value && (event.key === 'Home' || event.key === 'End')) {
    event.preventDefault()
    activate(event.key === 'Home' ? 0 : options.value.findLastIndex(option => !option.disabled))
  } else if (open.value && (event.key === 'Enter' || event.key === ' ')) {
    event.preventDefault()
    choose(options.value[activeIndex.value])
  } else if (event.key.length === 1 && event.key !== ' ' && !event.ctrlKey && !event.metaKey && !event.altKey) {
    event.preventDefault()
    openPicker()
    const now = Date.now()
    typeahead = (now - lastKeyTime < 800 ? typeahead : '') + event.key.toLowerCase()
    lastKeyTime = now
    const matchingIndex = options.value.findIndex(option => !option.disabled && option.name.toLowerCase().includes(typeahead))
    if (matchingIndex >= 0) activate(matchingIndex)
  }
}

function positionMenu(scrollContainer) {
  const field = root.value?.getBoundingClientRect()
  if (!field) return
  const viewport = scrollContainer?.getBoundingClientRect()
  const top = Math.max(viewport?.top ?? 0, 0)
  const bottom = Math.min(viewport?.bottom ?? window.innerHeight, window.innerHeight)
  if (field.bottom <= top || field.top >= bottom) {
    close()
    return
  }
  const above = field.top - top - 12
  const below = bottom - field.bottom - 12
  const opensUp = below < Math.min(312, 56 + 36 * departmentOptions.value.length) && above > below
  menuPlacement.value = { above: opensUp, height: Math.max(0, opensUp ? above : below) }
}

watch(() => props.disabled, value => { if (value) close() })
watch(open, (visible, _, onCleanup) => {
  if (!visible) return
  const scrollContainer = root.value?.closest('.main-content')
  const updateMenuPosition = () => positionMenu(scrollContainer)
  const dismissOnOutside = event => { if (!root.value?.contains(event.target)) close() }
  document.addEventListener('pointerdown', dismissOnOutside, true)
  scrollContainer?.addEventListener('scroll', updateMenuPosition, { passive: true })
  window.addEventListener('resize', updateMenuPosition)
  onCleanup(() => {
    document.removeEventListener('pointerdown', dismissOnOutside, true)
    scrollContainer?.removeEventListener('scroll', updateMenuPosition)
    window.removeEventListener('resize', updateMenuPosition)
  })
  updateMenuPosition()
})
onDeactivated(close)
</script>

<style scoped>
.department-picker { position: relative; width: 100%; min-width: 0; }
.department-picker-control {
  position: relative;
  display: flex;
  min-height: 42px;
  border: 1px solid var(--sc-field-border, #c8d4e4);
  border-radius: 11px;
  background: #fff;
  transition: border-color .14s ease, box-shadow .14s ease;
}
.department-picker.is-open .department-picker-control,
.department-picker-control:focus-within {
  border-color: #10a77e;
  box-shadow: 0 0 0 3px rgb(16 167 126 / 12%);
}
.department-picker-trigger {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 10px;
  min-width: 0;
  padding: 0 34px 0 14px;
  border: 0;
  border-radius: inherit;
  color: var(--sc-ink);
  background: transparent;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.department-picker-control.has-binding .department-picker-trigger { padding-right: 58px; }
.department-picker-building { flex: none; color: var(--sc-accent); }
.department-picker-value { flex: 1; min-width: 0; overflow: hidden; font-size: 13px; text-overflow: ellipsis; white-space: nowrap; }
.department-picker-chevron { position: absolute; right: 13px; color: var(--sc-muted); pointer-events: none; }
.department-picker.is-open .department-picker-chevron { color: var(--sc-accent); transform: rotate(180deg); }
.department-picker-clear {
  position: absolute;
  top: 50%;
  right: 31px;
  display: grid;
  width: 24px;
  height: 24px;
  place-items: center;
  padding: 0;
  border: 0;
  border-radius: 5px;
  color: #8b9ab0;
  background: transparent;
  transform: translateY(-50%);
  cursor: pointer;
}
.department-picker-clear:hover { color: #41536d; background: #f1f5f9; }
.department-picker-menu {
  position: absolute;
  z-index: 60;
  top: calc(100% + 6px);
  right: 0;
  left: 0;
  display: flex;
  max-height: min(312px, var(--available-height));
  flex-direction: column;
  padding: 6px;
  overflow: hidden;
  border: 1px solid #dbe4ef;
  border-radius: 14px;
  background: #fff;
  box-shadow: 0 10px 24px rgb(21 43 73 / 12%);
}
.department-picker-menu.opens-up { top: auto; bottom: calc(100% + 6px); }
.department-picker-options {
  position: relative;
  min-height: 0;
  margin-top: 4px;
  padding-top: 5px;
  overflow-y: auto;
  border-top: 1px solid var(--sc-line);
  overscroll-behavior: contain;
  scrollbar-color: var(--sc-border) transparent;
  scrollbar-width: thin;
}
.department-picker-option {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: 36px;
  padding: 0 11px;
  border: 0;
  border-radius: 8px;
  color: var(--sc-ink);
  background: transparent;
  font: inherit;
  font-size: 13px;
  text-align: left;
  cursor: pointer;
}
.department-picker-option > span:first-child { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.department-picker-option:hover:not(.is-unavailable), .department-picker-option.is-active { background: #f0f5f9; }
.department-picker-option.is-selected { color: #087b5c; background: #e0f7ed; font-weight: 650; }
.department-picker-option.is-unavailable { color: var(--sc-muted); background: transparent; font-weight: 400; cursor: not-allowed; }
.department-picker-default { flex: none; margin-left: auto; padding: 2px 8px; border-radius: 999px; color: var(--sc-muted); background: var(--sc-chip); font-size: 11px; }
.department-picker-check { flex: 0 0 15px; margin-left: auto; }
.department-picker-option .department-picker-default + .department-picker-check { margin-left: 0; }
.department-picker-control.is-disabled { background: var(--sc-subtle); opacity: .65; }
.department-picker-trigger:disabled, .department-picker-clear:disabled { cursor: not-allowed; }
@media (prefers-reduced-motion: reduce) { .department-picker-control { transition: none; } }
</style>
