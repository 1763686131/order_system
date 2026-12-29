<template>
  <header class="workbench-header">
    <div class="workbench-heading">
      <span class="workbench-heading-icon">
        <PackageMinus v-if="direction === 'outbound'" :size="22" aria-hidden="true" />
        <PackageCheck v-else :size="22" aria-hidden="true" />
      </span>
      <div class="workbench-heading-copy">
        <h1>{{ title }}</h1>
        <p>{{ description }}</p>
      </div>
    </div>
    <div v-if="$slots.actions" class="workbench-heading-actions">
      <slot name="actions" />
    </div>
  </header>
</template>

<script setup>
import { PackageCheck, PackageMinus } from '@lucide/vue'

defineProps({
  title: { type: String, required: true },
  description: { type: String, required: true },
  direction: {
    type: String,
    required: true,
    validator: value => ['inbound', 'outbound'].includes(value)
  }
})
</script>

<style src="@/assets/styles/inventory-workbench.css"></style>
