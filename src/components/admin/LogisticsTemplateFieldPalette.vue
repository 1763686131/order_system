<template>
  <div class="field-palette" role="group" :aria-label="label">
    <button
      v-for="field in fields"
      :key="field.key"
      type="button"
      :draggable="!disabled"
      :disabled="disabled"
      :aria-pressed="selected === field.key"
      :class="{ placed: boundKeys.includes(field.key) }"
      @click="$emit('select', field.key)"
      @dragstart="$emit('drag-field', field.key, $event)"
      @dragend="$emit('end-drag')"
    >
      <GripVertical aria-hidden="true" />
      {{ field.label }}
      <Check v-if="boundKeys.includes(field.key)" class="placed-icon" aria-hidden="true" />
      <span v-if="boundKeys.includes(field.key)" class="sr-only">已绑定</span>
    </button>
  </div>
</template>

<script setup>
import { Check, GripVertical } from '@lucide/vue'

defineProps({
  fields: { type: Array, required: true },
  label: { type: String, required: true },
  boundKeys: { type: Array, default: () => [] },
  selected: { type: String, default: '' },
  disabled: { type: Boolean, default: false }
})
defineEmits(['select', 'drag-field', 'end-drag'])
</script>

<style scoped>
.field-palette { display: flex; flex-wrap: wrap; gap: 6px; }
.field-palette button {
  display: inline-flex;
  min-height: 30px;
  align-items: center;
  gap: 3px;
  padding: 3px 6px 3px 4px;
  border: 1px solid #cad8e3;
  border-radius: 6px;
  background: #fff;
  color: #314961;
  font: inherit;
  font-size: 12px;
  white-space: nowrap;
  cursor: grab;
}

.field-palette button.placed { border-color: #c9e7db; color: #08745a; }
.field-palette button:hover:not(:disabled), .field-palette button[aria-pressed="true"] { border-color: #75baa4; background: #e9f8f3; }
.field-palette button[aria-pressed="true"] { box-shadow: inset 0 0 0 1px #75baa4; }
.field-palette button:disabled { opacity: .5; cursor: default; }
.field-palette svg { flex: none; width: 13px; height: 13px; pointer-events: none; }
.field-palette .placed-icon { width: 12px; height: 12px; }
.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
</style>
