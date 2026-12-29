<template>
  <Teleport to="body">
    <section
      v-if="activeKey"
      :id="id"
      ref="panel"
      :class="['inventory-document-picker', panelClass, { 'is-material-outbound': isMaterialOutbound, 'picker-viewport-fit': fitViewport }]"
      :style="fitViewport ? undefined : pickerStyle"
      role="dialog"
      :aria-label="material ? '选择原材料' : '选择入库商品'"
      :aria-labelledby="isMaterialOutbound ? `${id}-title` : undefined"
      :aria-describedby="isMaterialOutbound ? `${id}-description` : undefined"
      :aria-busy="busy"
      @keydown="handleKeys"
    >
      <div v-if="isMaterialOutbound" class="picker-heading">
        <div>
          <strong :id="`${id}-title`">选择原材料</strong>
          <span :id="`${id}-description`">选择后继续填写这行的出库数量</span>
        </div>
        <span v-if="!busy" class="picker-heading-hint">{{ matchedProducts.length }} 项结果</span>
      </div>
      <div class="picker-toolbar">
        <label class="picker-search">
          <Search :size="15" aria-hidden="true" />
          <input ref="search" v-model="query" type="search" aria-label="搜索商品" placeholder="搜索名称、编码或型号" />
        </label>
        <button
          v-if="isMaterialOutbound && query"
          type="button"
          class="btn picker-reset"
          aria-label="清除商品搜索"
          @click="resetSearch"
        >
          清除搜索
        </button>
        <button type="button" class="btn picker-clear-selection" :disabled="busy || !canClear" @click="clearSelection">清空已选</button>
        <button type="button" class="btn icon-button" aria-label="关闭商品选择" title="关闭商品选择" @click="close(true)">
          <X :size="17" aria-hidden="true" />
        </button>
      </div>
      <p v-if="isMaterialOutbound" class="picker-current" :class="{ 'has-selection': selectedProduct }" role="status" aria-live="polite" aria-atomic="true">
        <template v-if="selectedProduct">
          当前已选：<strong>{{ selectedProduct.name }}</strong>
          <span v-if="selectedProduct.code">（{{ selectedProduct.code }}）</span>
          <span v-else-if="selectedProduct.unavailable">（当前目录暂不可选）</span>
        </template>
        <template v-else>尚未选择原材料</template>
      </p>
      <div class="picker-results">
        <p v-if="busy" class="picker-state" role="status">{{ isMaterialOutbound ? '正在加载原材料…' : '正在加载商品…' }}</p>
        <template v-else-if="!visibleProducts.length">
          <p v-if="isMaterialOutbound && !props.products.length" class="picker-state" role="status">暂无可用原材料目录</p>
          <p v-else class="picker-state" role="status">{{ query.trim() ? (isMaterialOutbound ? '未找到匹配的原材料' : '未找到匹配商品') : (isMaterialOutbound ? '没有可选原材料' : '没有可选商品') }}</p>
          <button v-if="isMaterialOutbound && query.trim()" type="button" class="picker-empty-action" @click="resetSearch">清除搜索</button>
        </template>
        <table v-else :aria-label="material ? '原材料选择列表' : '入库商品选择列表'">
          <thead><tr><th scope="col">{{ material ? '原材料名称' : '商品名称' }}</th><th scope="col">商品编码</th><th scope="col">型号编码</th></tr></thead>
          <tbody>
            <tr v-for="(product, index) in visibleProducts" :key="product.id" :class="{ 'picker-active': index === activeIndex, 'picker-selected': isSelected(product) }" @click="select(product)">
              <td>
                <button
                  type="button"
                  class="picker-product"
                  data-picker-option
                  :title="product.name"
                  :aria-label="`选择 ${product.name}${isSelected(product) ? '，当前已选' : ''}`"
                  :aria-pressed="isMaterialOutbound ? isSelected(product) : undefined"
                  @click.stop="select(product)"
                >
                  <span class="picker-option-name">{{ product.name }}</span>
                  <small v-if="isMaterialOutbound && isSelected(product)" class="picker-selected-label" aria-hidden="true">已选</small>
                </button>
              </td>
              <td :title="product.code || product.productCode">{{ product.code || product.productCode || '—' }}</td>
              <td>{{ product.modelCode || product.model_code || product.specification || product.spec || product.model || '—' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="!busy && matchedProducts.length > limit" class="picker-state picker-result-limit">仅显示前 {{ limit }} 条；可搜索缩小范围</p>
      </div>
    </section>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { Search, X } from '@lucide/vue'
import { useInventoryProductPickerPosition } from '@/composables/useInventoryProductPickerPosition'

const props = defineProps({
  id: { type: String, required: true },
  activeKey: { type: String, default: '' },
  products: { type: Array, default: () => [] },
  busy: Boolean,
  material: Boolean,
  canClear: Boolean,
  selectedId: { type: [String, Number], default: '' },
  panelClass: { type: String, default: '' },
})
const emit = defineEmits(['update:activeKey', 'select', 'clear'])
const panel = ref(null)
const search = ref(null)
const query = ref('')
const activeIndex = ref(0)
const limit = 100
const { pickerStyle, anchorPicker, detachPicker } = useInventoryProductPickerPosition()
let anchor = null

const isMaterialOutbound = computed(() => Boolean(props.material && props.panelClass.split(/\s+/).includes('material-outbound-picker')))
// The anchored picker can be shorter than the search controls plus one result.
const fitViewport = computed(() => isMaterialOutbound.value && Number.parseFloat(pickerStyle.value.maxHeight) < 240)
const selectedProduct = computed(() => {
  if (props.selectedId === '' || props.selectedId === null || props.selectedId === undefined) return null
  const selected = String(props.selectedId)
  return props.products.find(product => String(product.id) === selected)
    || { id: props.selectedId, name: '当前明细中的原材料', unavailable: true }
})
const isSelected = product => isMaterialOutbound.value && props.selectedId !== '' && props.selectedId !== null
  && props.selectedId !== undefined && String(product?.id) === String(props.selectedId)

const matchedProducts = computed(() => {
  const terms = query.value.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean)
  if (!terms.length) return props.products
  return props.products.filter(product => {
    const description = [product.code, product.productCode, product.name, product.modelCode, product.model_code,
      product.specification, product.spec, product.model].join(' ').toLocaleLowerCase()
    return terms.every(term => description.includes(term))
  })
})
const visibleProducts = computed(() => matchedProducts.value.slice(0, limit))

function detach() {
  anchor = null
  detachPicker()
  document.removeEventListener('pointerdown', closeOutside, true)
}

function close(restoreFocus = false) {
  const previousAnchor = anchor
  detach()
  emit('update:activeKey', '')
  if (restoreFocus && previousAnchor?.isConnected) previousAnchor.focus({ preventScroll: true })
}

function closeOutside(event) {
  if (!panel.value?.contains(event.target) && !anchor?.contains(event.target)) close()
}

function open(trigger, key) {
  if (props.busy || !trigger?.isConnected || !key) return
  const activeKey = String(key)
  if (anchor === trigger && props.activeKey === activeKey) {
    search.value?.focus()
    return
  }
  detach()
  anchor = trigger
  query.value = ''
  activeIndex.value = 0
  emit('update:activeKey', activeKey)
  anchorPicker(trigger)
  document.addEventListener('pointerdown', closeOutside, true)
  void nextTick(() => search.value?.focus())
}

function select(product) {
  const key = props.activeKey
  if (!key || props.busy || !product) return
  if (isMaterialOutbound.value && isSelected(product)) {
    activeIndex.value = visibleProducts.value.findIndex(item => String(item.id) === String(product.id))
    return
  }
  close()
  emit('select', product, key)
}

function resetSearch() {
  query.value = ''
  activeIndex.value = 0
  void nextTick(() => search.value?.focus())
}

function clearSelection() {
  const key = props.activeKey
  if (!key || props.busy || !props.canClear) return
  close(true)
  emit('clear', key)
}

function handleKeys(event) {
  if (event.isComposing) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    close(true)
    return
  }
  const last = visibleProducts.value.length - 1
  if (props.busy || last < 0) return
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    const direction = event.key === 'ArrowDown' ? 1 : -1
    activeIndex.value = Math.max(0, Math.min(last, activeIndex.value + direction))
    search.value?.focus({ preventScroll: true })
    void nextTick(() => panel.value?.querySelectorAll('[data-picker-option]')[activeIndex.value]?.scrollIntoView({ block: 'nearest' }))
  } else if (event.key === 'Enter' && event.target === search.value) {
    event.preventDefault()
    select(visibleProducts.value[activeIndex.value])
  }
}

watch(query, () => { activeIndex.value = 0 })
watch(visibleProducts, products => { activeIndex.value = Math.min(activeIndex.value, Math.max(0, products.length - 1)) })
watch(() => props.activeKey, key => { if (!key && anchor) detach() })
onBeforeUnmount(detach)
defineExpose({ open, close, getAnchor: () => anchor })
</script>

<style scoped>
.inventory-document-picker {
  position: fixed;
  z-index: 1060;
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  max-width: calc(100vw - 24px);
  max-height: 360px;
  overflow: hidden;
  border: 1px solid #d4e2e6;
  border-radius: 6px;
  color: #17212b;
  background: #fff;
  box-shadow: 0 8px 23px #17212b26;
  font-size: 12px;
}
.picker-toolbar { display: flex; align-items: center; flex-shrink: 0; gap: 6px; padding: 7px; border-bottom: 1px solid #e7edf0; }
.picker-search { display: flex; flex: 1 1 auto; align-items: center; gap: 5px; min-width: 0; min-height: 31px; padding: 0 6px; border: 1px solid #dce5e8; border-radius: 4px; color: #637580; }
.picker-search:focus-within { border-color: #0f9f78; }
.picker-search svg { flex-shrink: 0; }
.picker-search input { width: 100%; min-width: 0; padding: 0; border: 0; outline: 0; color: #17212b; background: none; font: inherit; }
.picker-results { min-height: 0; overflow: auto; }
.picker-results table { width: 100%; table-layout: fixed; border-spacing: 0; }
.picker-results :is(th, td) { height: 34px; padding: 4px 7px; overflow: hidden; border-bottom: 1px solid #e8edf0; text-align: left; text-overflow: ellipsis; white-space: nowrap; }
.picker-results th { position: sticky; z-index: 1; top: 0; color: #526372; background: #f4f7f8; font-weight: 650; }
.picker-results th:first-child { width: 43%; }
.picker-results tbody tr { cursor: pointer; }
.picker-results tbody tr:is(:hover, :focus-within, .picker-active) { background: #eaf7f2; }
.picker-product { display: block; max-width: 100%; padding: 0; overflow: hidden; border: 0; color: #08765a; background: none; text-overflow: ellipsis; white-space: nowrap; font: inherit; font-weight: 650; cursor: pointer; }
.picker-state { margin: 0; padding: 10px 8px; color: #526372; text-align: center; }

.picker-heading,
.picker-current,
.picker-empty-action {
  display: none;
}

.picker-product {
  align-items: center;
  gap: 6px;
}

.picker-option-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

@media (prefers-reduced-motion: reduce) {
  .inventory-document-picker * { scroll-behavior: auto !important; }
}

/* The outbound editor opts into this denser, more explicit catalog treatment. */
.inventory-document-picker.is-material-outbound {
  --picker-ink: #17212b;
  --picker-muted: #526372;
  --picker-surface: #f8fafb;
  --picker-line: #dce5e8;
  --picker-accent: #08765a;
  --picker-focus: #0f9f78;
  --picker-selection: #eaf7f2;
  --picker-selection-line: #c7e1d8;
  border-color: var(--picker-line);
  border-radius: 10px;
  color: var(--picker-ink);
  background: var(--picker-surface);
  box-shadow: 0 14px 36px #17212b33;
}

.inventory-document-picker.picker-viewport-fit {
  inset: 12px;
  width: calc(100% - 24px);
  max-width: 840px;
  margin: auto;
}

.is-material-outbound .picker-heading {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px 8px;
  border-bottom: 1px solid var(--picker-line);
}

.is-material-outbound .picker-heading > div {
  display: grid;
  min-width: 0;
  gap: 2px;
}

.is-material-outbound .picker-heading strong {
  color: var(--picker-ink);
  font-size: 15px;
  font-weight: 750;
  line-height: 1.35;
}

.is-material-outbound .picker-heading span {
  color: var(--picker-muted);
  font-size: 12px;
  line-height: 1.4;
}

.is-material-outbound .picker-heading-hint {
  flex: 0 0 auto;
  padding: 3px 7px;
  border: 1px solid var(--picker-line);
  border-radius: 4px;
  background: #fff;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.is-material-outbound .picker-toolbar {
  gap: 7px;
  padding: 9px 10px 7px;
  border-bottom: 0;
}

.is-material-outbound .picker-search {
  min-height: 38px;
  padding-inline: 9px;
  border-color: #7d8e99;
  border-radius: 7px;
  color: var(--picker-muted);
  background: #fff;
}

.is-material-outbound .picker-search:focus-within {
  border-color: var(--picker-focus);
  box-shadow: 0 0 0 2px var(--picker-focus);
}

.is-material-outbound .picker-search input {
  min-height: 36px;
  color: var(--picker-ink);
  font-size: 14px;
}

.is-material-outbound .picker-toolbar .btn {
  min-height: 38px;
  padding: 0 9px;
  border: 1px solid var(--picker-line);
  border-radius: 7px;
  color: var(--picker-ink);
  background: #fff;
  cursor: pointer;
  font-size: 12px;
  white-space: nowrap;
}

.is-material-outbound .picker-toolbar .btn:hover:not(:disabled),
.is-material-outbound .picker-toolbar .btn:focus-visible {
  color: var(--picker-accent);
  border-color: var(--picker-focus);
  background: var(--picker-selection);
}

.is-material-outbound .picker-toolbar .picker-clear-selection:not(:disabled) {
  color: #8b3b32;
  border-color: #e9c4bf;
  background: #fffaf9;
}

.is-material-outbound .picker-toolbar .picker-clear-selection:hover:not(:disabled),
.is-material-outbound .picker-toolbar .picker-clear-selection:focus-visible {
  color: #7d2922;
  border-color: #d9958e;
  background: #fff2f0;
}

.is-material-outbound .picker-toolbar .icon-button {
  display: inline-flex;
  width: 38px;
  flex: 0 0 38px;
  align-items: center;
  justify-content: center;
  padding: 0;
}

.is-material-outbound .picker-current {
  display: block;
  margin: 0 10px 7px;
  padding: 7px 9px;
  border: 1px solid var(--picker-line);
  border-radius: 7px;
  color: var(--picker-muted);
  background: #fff;
  font-size: 12px;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.is-material-outbound .picker-current.has-selection {
  border-color: var(--picker-selection-line);
  border-inline-start: 3px solid var(--picker-focus);
  color: var(--picker-accent);
  background: var(--picker-selection);
}

.is-material-outbound .picker-results {
  min-height: 0;
  border-top: 1px solid var(--picker-line);
  background: #fff;
  overscroll-behavior: contain;
  scroll-padding-block-start: 36px;
}

.is-material-outbound .picker-results :is(th, td) {
  height: 42px;
  padding: 4px 10px;
  border-color: #e8edf0;
  font-size: 12px;
}

.is-material-outbound .picker-results th {
  height: 36px;
  color: var(--picker-muted);
  background: #f4f7f8;
}

.is-material-outbound .picker-results th:first-child { width: 42%; }
.is-material-outbound .picker-results tbody tr:is(:hover, :focus-within, .picker-active) { background: #f4fbf8; }
.is-material-outbound .picker-results tbody tr.picker-selected { background: var(--picker-selection); }
.is-material-outbound .picker-results tbody tr.picker-active td:first-child { box-shadow: inset 3px 0 0 var(--picker-focus); }

.is-material-outbound .picker-product {
  display: flex;
  width: 100%;
  min-height: 30px;
  align-items: center;
  padding: 0;
  color: var(--picker-ink);
  font-size: 13px;
  font-weight: 700;
  text-align: left;
}

.is-material-outbound .picker-product:focus-visible {
  position: relative;
  z-index: 1;
  outline: 2px solid var(--picker-focus);
  outline-offset: -2px;
}

.is-material-outbound .picker-selected-label {
  flex: 0 0 auto;
  padding: 2px 5px;
  border-radius: 999px;
  color: var(--picker-accent);
  background: #d8eee5;
  font-size: 11px;
  font-weight: 700;
  line-height: 1.2;
}

.is-material-outbound .picker-state {
  padding: 20px 12px;
  color: var(--picker-muted);
  line-height: 1.5;
}

.is-material-outbound .picker-result-limit { padding: 9px 12px; }

.is-material-outbound .picker-empty-action {
  display: flex;
  width: fit-content;
  min-height: 34px;
  align-items: center;
  justify-content: center;
  margin: 0 auto 12px;
  padding: 0 10px;
  border: 1px solid var(--picker-selection-line);
  border-radius: 7px;
  color: var(--picker-accent);
  background: var(--picker-selection);
  cursor: pointer;
  font-size: 12px;
}

.is-material-outbound :is(.picker-empty-action, .picker-toolbar .btn):focus-visible {
  outline: 2px solid var(--picker-focus);
  outline-offset: 2px;
}

@media (max-width: 640px) {
  .inventory-document-picker.is-material-outbound {
    inset-inline: 12px !important;
    top: max(12px, env(safe-area-inset-top)) !important;
    bottom: max(12px, env(safe-area-inset-bottom)) !important;
    width: auto !important;
    max-width: none;
    max-height: calc(100vh - 24px) !important;
    max-height: calc(100dvh - 24px) !important;
    margin: 0;
    border-radius: 12px;
  }

  .is-material-outbound .picker-heading { padding: 12px 12px 9px; }
  .is-material-outbound .picker-heading-hint { display: none; }
  .is-material-outbound .picker-toolbar { flex-wrap: wrap; padding: 10px 10px 8px; }
  .is-material-outbound .picker-search { order: 1; flex-basis: 100%; min-height: 44px; }
  .is-material-outbound .picker-search input { min-height: 42px; font-size: 16px; }
  .is-material-outbound .picker-reset,
  .is-material-outbound .picker-clear-selection { order: 2; flex: 1 1 auto; min-height: 44px !important; }
  .is-material-outbound .picker-toolbar .icon-button { order: 2; width: 44px; flex-basis: 44px; min-height: 44px; }
  .is-material-outbound .picker-current { margin: 0 10px 8px; }
  .is-material-outbound .picker-results { flex: 1 1 auto; min-height: 0; overflow-x: hidden; }
  .is-material-outbound .picker-results :is(th, td) {
    height: 44px;
    padding-inline: 8px;
    white-space: normal;
  }
  .is-material-outbound .picker-results th:first-child { width: 45%; }
  .is-material-outbound .picker-results td:nth-child(2),
  .is-material-outbound .picker-results td:nth-child(3) { overflow-wrap: anywhere; }
  .is-material-outbound .picker-option-name { overflow-wrap: anywhere; }
  .is-material-outbound .picker-product { font-size: 14px; }
}

@media (max-width: 640px), (pointer: coarse) {
  .is-material-outbound .picker-product,
  .is-material-outbound .picker-empty-action { min-height: 44px; }
}

@media (max-height: 460px) {
  .is-material-outbound .picker-heading { padding-block: 6px; }
  .is-material-outbound .picker-toolbar { padding-block: 6px; }
  .is-material-outbound .picker-current { margin-block-end: 5px; padding-block: 5px; }
}
</style>
