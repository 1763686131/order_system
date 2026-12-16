<template>
  <section class="sc-panel" :aria-labelledby="'settings-title-' + section.id">
    <header class="sc-heading">
      <div class="sc-heading-icon">
        <component :is="section.icon" :size="26" :stroke-width="1.9" aria-hidden="true" />
      </div>
      <div class="sc-heading-copy">
        <h2 :id="'settings-title-' + section.id">{{ section.title }}</h2>
        <p class="sc-hint">{{ section.desc }}</p>
      </div>
      <span v-if="badge || section.badge" class="sc-chip sc-heading-badge" :class="tone && 'is-' + tone">
        {{ badge || section.badge }}
      </span>
    </header>

    <div class="sc-body" :aria-busy="busy">
      <slot />
    </div>

    <footer v-if="$slots.status || $slots.actions" class="sc-footer">
      <span v-if="$slots.status" class="sc-footer-status" :class="tone && 'is-' + tone" role="status">
        <i aria-hidden="true" /><slot name="status" />
      </span>
      <div v-if="$slots.actions" class="sc-actions"><slot name="actions" /></div>
    </footer>
  </section>
</template>

<script setup>
defineProps({
  section: { type: Object, required: true },
  badge: String,
  tone: String,
  busy: Boolean
})
</script>
