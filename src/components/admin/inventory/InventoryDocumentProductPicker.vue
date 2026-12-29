<template>
  <Teleport to="body">
    <section v-if="activeKey" :id="id" ref="panel" :class="['inventory-document-picker', panelClass]" :style="pickerStyle"
      role="dialog" :aria-label="material ? '选择原材料' : '选择入库商品'" :aria-busy="busy" @keydown="handleKeys">
      <div class="picker-toolbar">
        <label class="picker-search">
          <Search :size="15" aria-hidden="true" />
          <input ref="search" v-model="query" type="search" aria-label="搜索商品" placeholder="搜索名称、编码或型号" />
        </label>
        <button type="button" class="btn" :disabled="busy || !canClear" @click="clearSelection">清空已选</button>
        <button type="button" class="btn icon-button" aria-label="关闭商品选择" title="关闭商品选择" @click="close(true)">
          <X :size="17" aria-hidden="true" />
        </button>
      </div>
      <div class="picker-results">
        <p v-if="busy" class="picker-state" role="status">正在加载商品…</p>
        <p v-else-if="!visibleProducts.length" class="picker-state" role="status">{{ query.trim() ? '未找到匹配商品' : '没有可选商品' }}</p>
        <table v-else :aria-label="material ? '原材料选择列表' : '入库商品选择列表'">
          <thead><tr><th scope="col">{{ material ? '原材料名称' : '商品名称' }}</th><th scope="col">商品编码</th><th scope="col">型号编码</th></tr></thead>
          <tbody>
            <tr v-for="(product, index) in visibleProducts" :key="product.id" :class="{ 'picker-active': index === activeIndex }" @click="select(product)">
              <td><button type="button" class="picker-product" data-picker-option :title="product.name" @click.stop="select(product)">{{ product.name }}</button></td>
              <td :title="product.code || product.productCode">{{ product.code || product.productCode || '—' }}</td>
              <td>{{ product.modelCode || product.model_code || product.specification || product.spec || product.model || '—' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="!busy && matchedProducts.length > limit" class="picker-state">仅显示前 {{ limit }} 条；可搜索缩小范围</p>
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
  close()
  emit('select', product, key)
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
</style>
