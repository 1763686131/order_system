<template>
  <form class="inventory-document-editor" :aria-labelledby="titleId" :aria-busy="busy" @submit.prevent="$emit('submit')">
    <header class="inventory-editor-header">
      <div class="inventory-editor-heading">
        <component :is="kind === 'outbound' ? PackageMinus : PackagePlus" :size="19" aria-hidden="true" />
        <component :is="headingTag" :id="titleId" class="inventory-editor-title" :tabindex="headingTag === 'h1' ? -1 : undefined">
          {{ title }}
        </component>
        <span v-if="statusLabel" :class="['status-pill', `status-${status}`]">{{ statusLabel }}</span>
      </div>
      <button
        class="btn icon-button"
        type="button"
        :aria-label="closeLabel"
        :title="closeLabel"
        :disabled="closeDisabled"
        @click="$emit('close')"
      >
        <X :size="18" aria-hidden="true" />
      </button>
    </header>

    <div v-if="$slots.fields" class="inventory-editor-fields"><slot name="fields" /></div>
    <slot name="notice" />

    <div v-if="$slots.detail || $slots['detail-toolbar']" class="inventory-editor-detail">
      <slot name="detail-toolbar" />
      <div v-if="$slots.detail" class="detail-table-wrap" role="region" :aria-label="`可滚动的${detailLabel}`" tabindex="0">
        <table v-table-layout="detailTableLayout || false" class="detail-table"
          :style="{ '--detail-min-width': `${detailMinWidth}px` }" :aria-label="detailLabel">
          <slot name="detail" />
        </table>
      </div>
    </div>

    <slot name="extra" />
    <footer v-if="$slots['footer-fields'] || $slots.actions" class="inventory-editor-footer">
      <slot name="footer-fields" />
      <div class="footer-actions"><slot name="actions" /></div>
    </footer>
    <slot />
  </form>
</template>

<script setup>
import { PackageMinus, PackagePlus, X } from '@lucide/vue'
import vTableLayout from '@/directives/tableLayout'

defineProps({
  kind: { type: String, default: 'inbound' },
  title: { type: String, required: true },
  titleId: { type: String, required: true },
  headingTag: { type: String, default: 'h2', validator: value => ['h1', 'h2'].includes(value) },
  status: { type: String, default: 'draft' },
  statusLabel: { type: String, default: '' },
  busy: Boolean,
  closeDisabled: Boolean,
  closeLabel: { type: String, default: '关闭单据' },
  detailLabel: { type: String, default: '单据明细' },
  detailMinWidth: { type: Number, default: 960 },
  detailTableLayout: { type: Object, default: null },
})

defineEmits(['close', 'submit'])
</script>

<style src="./inventoryDocumentEditor.css"></style>
