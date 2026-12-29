<template>
  <div class="inventory-document-entry-page">
    <slot v-if="contextBeforeTitle && !loading && !error" name="context" />
    <header class="entry-page-header">
      <div>
        <p class="entry-eyebrow">{{ label }}</p>
        <h1>{{ title }}</h1>
        <p>{{ help }}</p>
      </div>
      <button class="back-button" type="button" @click="$emit('back')">{{ backLabel }}</button>
    </header>

    <div v-if="loading" class="entry-state" role="status">{{ loadingText }}</div>
    <div v-else-if="error" class="entry-state entry-error" role="alert">{{ error }}</div>
    <div v-else class="entry-content">
      <slot v-if="!contextBeforeTitle" name="context" />
      <slot />
    </div>
  </div>
</template>

<script setup>
defineProps({
  label: { type: String, required: true },
  title: { type: String, required: true },
  help: { type: String, required: true },
  backLabel: { type: String, required: true },
  loading: Boolean,
  loadingText: { type: String, default: '正在加载单据…' },
  error: { type: String, default: '' },
  contextBeforeTitle: Boolean,
})

defineEmits(['back'])
</script>

<style scoped>
.inventory-document-entry-page { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; min-width: 0; color: #17212b; }
.entry-page-header { display: flex; align-items: flex-start; justify-content: space-between; gap: 14px; }
.entry-eyebrow { margin: 0 0 3px; color: #08765a; font-size: 12px; font-weight: 650; }
.entry-page-header h1 { margin: 0; font-size: 23px; line-height: 1.35; }
.entry-page-header p:not(.entry-eyebrow) { margin: 5px 0 0; color: #62717f; font-size: 12px; }
.back-button { min-height: 34px; padding: 0 12px; border: 1px solid #d8e1e6; border-radius: 5px; color: #334452; background: #fff; font: inherit; font-weight: 600; cursor: pointer; white-space: nowrap; }
.back-button:hover { background: #f0f5f6; }
.entry-state { display: grid; min-height: 140px; place-items: center; padding: 15px; border: 1px solid #dce5e8; border-radius: 6px; color: #526372; background: #fff; }
.entry-error { min-height: 90px; border-color: #f4ccd0; color: #a72e24; background: #fff0ef; }
.entry-content { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
@media (max-width: 620px) {
  .entry-page-header { align-items: stretch; flex-direction: column; }
  .back-button { align-self: flex-start; }
}
</style>
