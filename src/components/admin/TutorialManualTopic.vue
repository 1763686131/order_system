<template>
  <button
    type="button"
    class="manual-topic"
    :class="{ 'is-current': current, 'is-tile': tile, 'is-starting': starting }"
    :aria-current="current ? 'location' : undefined"
    :disabled="disabled"
  >
    <span v-if="icon" class="topic-icon" :class="{ 'is-completed': completed }" aria-hidden="true">
      <Check v-if="completed" :size="16" />
      <component :is="icon" v-else :size="17" :stroke-width="1.7" />
    </span>
    <span class="topic-copy">
      <span class="topic-heading">
        <strong>{{ tile ? topic.shortTitle : topic.title }}</strong>
        <span v-if="current" class="topic-current">当前页面</span>
      </span>
      <small>{{ topic.location.replaceAll(' → ', ' / ') }}</small>
      <span v-if="completed" class="topic-sr-only">已完成</span>
    </span>
    <span class="topic-affordance" aria-hidden="true">
      <ChevronRight class="topic-chevron" :size="14" />
      <span class="topic-action">{{ starting ? '打开中…' : '开始引导' }}<ArrowRight v-if="!starting" :size="13" /></span>
    </span>
  </button>
</template>

<script setup>
import { ArrowRight, Check, ChevronRight } from '@lucide/vue'

defineProps({
  topic: { type: Object, required: true },
  icon: [Object, Function],
  current: Boolean,
  completed: Boolean,
  starting: Boolean,
  disabled: Boolean,
  tile: Boolean
})
</script>

<style scoped>
.manual-topic {
  display: flex;
  align-items: center;
  gap: 10px;
  box-sizing: border-box;
  min-width: 0;
  width: 100%;
  min-height: 62px;
  padding: 9px 13px;
  color: inherit;
  text-align: left;
  font: inherit;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 8px;
  cursor: pointer;
  transition: background-color .15s, border-color .15s;
}

.manual-topic.is-tile {
  min-height: 62px;
  padding-inline: 11px;
  gap: 6px;
  background: var(--manual-control);
  border-color: var(--manual-border);
}

.manual-topic:is(:hover, :focus-visible):not(:disabled) {
  background: var(--manual-hover);
  border-color: var(--manual-border);
}

.manual-topic.is-current {
  background: var(--manual-accent-soft);
  border-color: var(--manual-accent-border);
}

.manual-topic.is-current:is(:hover, :focus-visible):not(:disabled) {
  background: var(--manual-accent-hover);
  border-color: var(--manual-accent-border);
}

.manual-topic:focus-visible {
  outline: 2px solid var(--manual-accent);
  outline-offset: 2px;
}

.manual-topic:disabled { cursor: wait; }
.manual-topic:disabled:not(.is-starting) { opacity: .6; }

.topic-icon {
  display: grid;
  flex: none;
  place-items: center;
  box-sizing: border-box;
  width: 32px;
  height: 32px;
  color: var(--manual-muted);
  background: var(--manual-bg);
  border: 1px solid var(--manual-border);
  border-radius: 8px;
}

.topic-icon.is-completed {
  color: var(--manual-accent);
  background: var(--manual-accent-soft);
  border-color: var(--manual-accent-border);
}

.topic-copy {
  display: grid;
  flex: 1;
  min-width: 0;
  gap: 3px;
  overflow-wrap: anywhere;
}

.topic-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 7px;
}

.topic-heading strong { font-size: 13px; font-weight: 650; }
.topic-copy small { color: var(--manual-muted); font-size: 12px; }

.topic-current {
  padding: 1px 5px;
  color: #fff;
  background: var(--manual-accent-solid);
  border-radius: 4px;
  font-size: 10px;
  font-weight: 600;
  white-space: nowrap;
}

.topic-affordance {
  display: grid;
  flex: none;
  justify-items: end;
  align-items: center;
}

.topic-affordance > * { grid-area: 1 / 1; }
.topic-chevron { margin-inline-end: 4px; color: var(--manual-chevron); }

.topic-action {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 24px;
  padding: 0 8px;
  border-radius: 6px;
  color: var(--manual-accent);
  background: var(--manual-accent-soft);
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
  visibility: hidden;
}

.is-tile .topic-action { padding-inline: 5px; background: transparent; }
.is-current .topic-action { color: #fff; background: var(--manual-accent-solid); }

.manual-topic:is(:hover, :focus-visible, .is-starting) .topic-action { visibility: visible; }
.manual-topic:is(:hover, :focus-visible, .is-starting) .topic-chevron { visibility: hidden; }

.topic-sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

@media (prefers-reduced-motion: reduce) {
  .manual-topic { transition: none; }
}
</style>
