<template>
  <div class="row-actions">
    <button type="button" class="row-button" :aria-label="`在第 ${index + 1} 行下方插入`" title="在下方插入一行" :disabled="disabled" @click="$emit('insert')">
      <Plus :size="14" aria-hidden="true" />
    </button>
    <button type="button" class="row-button remove" :aria-label="`删除第 ${index + 1} 行`" title="删除此行" :disabled="disabled" @click="$emit('remove')">
      <Trash2 :size="14" aria-hidden="true" />
    </button>
  </div>
</template>

<script setup>
import { Plus, Trash2 } from '@lucide/vue'

defineProps({ index: { type: Number, required: true }, disabled: Boolean })
defineEmits(['insert', 'remove'])
</script>
