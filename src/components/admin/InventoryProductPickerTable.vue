<template>
  <div class="inventory-picker-results" :aria-busy="loading">
    <table v-table-layout="tableLayout" :aria-label="label">
      <colgroup>
        <col v-for="column in columns" :key="column.key" :data-column-key="column.key"
          :data-min-width="column.minWidth" :style="{ width: column.width + 'px' }" />
      </colgroup>
      <thead>
        <tr>
          <th v-for="column in columns" :key="column.key" :data-column-key="column.key" scope="col"
            :data-column-hideable="column.key === 'name' ? 'false' : undefined"
            :class="{ numeric: column.key === 'quantity' }">{{ column.label }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="loading || !items.length">
          <td :colspan="columns.length" class="picker-state">{{ loading ? loadingMessage : emptyMessage }}</td>
        </tr>
        <tr v-for="item in loading ? [] : items" :key="itemKey(item)" class="picker-option"
          :class="{ 'is-chosen': itemDisabled(item) }" @click="selectItem(item)">
          <td data-column-key="name">
            <button class="picker-product" type="button" :title="item.productName" :disabled="itemDisabled(item)"
              @click.stop="selectItem(item)">{{ item.productName }}</button>
            <small v-if="itemDisabled(item)" class="already-selected">已录入</small>
          </td>
          <td data-column-key="type"><span class="stock-type" :class="{ raw: item.productType === 'raw-material' }">{{ item.productType === 'raw-material' ? '原材料' : '成品' }}</span></td>
          <td data-column-key="model-code" :title="item.modelCode || item.productCode">{{ item.modelCode || item.productCode || '—' }}</td>
          <td v-if="showAttributes" data-column-key="attributes" :title="attributeLabel(item)">{{ attributeLabel(item) }}</td>
          <td data-column-key="category" :title="item.categoryName">{{ item.categoryName || '—' }}</td>
          <td data-column-key="batch" :title="item.batchNo">{{ item.batchNo || '—' }}</td>
          <td data-column-key="bin" :title="item.binCode">{{ item.binCode || '—' }}</td>
          <td data-column-key="quantity" class="numeric" :title="formatQuantity(item[quantityField])">{{ formatQuantity(item[quantityField]) }}</td>
          <td data-column-key="unit" :title="item.unit">{{ item.unit || '—' }}</td>
        </tr>
      </tbody>
    </table>
    <div v-if="!loading && moreResults" class="picker-state">仅显示前 {{ items.length }} 条，可搜索缩小范围</div>
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  items: { type: Array, required: true },
  itemKey: { type: Function, required: true },
  itemDisabled: { type: Function, required: true },
  storageKey: { type: String, required: true },
  label: { type: String, required: true },
  quantityField: { type: String, required: true },
  quantityLabel: { type: String, required: true },
  showAttributes: { type: Boolean, default: true },
  emptyMessage: { type: String, required: true },
  loading: Boolean,
  loadingMessage: { type: String, default: '正在加载商品…' },
  moreResults: Boolean
})
const emit = defineEmits(['select'])
const tableLayout = computed(() => ({
  storageKey: props.storageKey,
  resizeMode: 'fit',
  minWidth: 50,
  structureKey: JSON.stringify([props.quantityLabel, props.loading, props.showAttributes, ...props.items.map(props.itemKey)])
}))
const columns = computed(() => [
  { key: 'name', label: '商品名称', width: 150, minWidth: 90 },
  { key: 'type', label: '库存类型', width: 76, minWidth: 62 },
  { key: 'model-code', label: '型号编码', width: 92, minWidth: 66 },
  { key: 'attributes', label: '属性规格', width: 102, minWidth: 66 },
  { key: 'category', label: '分类', width: 82, minWidth: 56 },
  { key: 'batch', label: '批次号', width: 72, minWidth: 54 },
  { key: 'bin', label: '库位', width: 66, minWidth: 48 },
  { key: 'quantity', label: props.quantityLabel, width: 92, minWidth: 70 },
  { key: 'unit', label: '单位', width: 54, minWidth: 44 }
].filter(column => props.showAttributes || column.key !== 'attributes'))
const numberFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 7 })
const formatQuantity = value => numberFormat.format(Number(value ?? 0))
function attributeLabel(item) {
  const selected = item.attributeSpecification || item.variantName
  if (selected) return selected
  const available = (item.attributeOptions || []).map(option => option.name).filter(name => name && name !== '请选择属性')
  return available.join('、') || (item.variantId ? '属性 #' + item.variantId : '—')
}

function selectItem(item) {
  if (!props.itemDisabled(item)) emit('select', item)
}
</script>

<style scoped>
.inventory-picker-results { min-height: 0; overflow: auto; }
table { width: 100%; min-width: 800px; table-layout: fixed; border-collapse: collapse; font-size: 12px; }
th, td { height: 35px; padding: 5px 8px; border-bottom: 1px solid #e8edf0; border-right: 1px solid #edf1f3; text-align: left; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
th:last-child, td:last-child { border-right: 0; }
th { position: sticky; top: 0; z-index: 1; color: #526372; background: #f4f7f8; font-weight: 650; }
.numeric { text-align: right; font-variant-numeric: tabular-nums; }
.picker-option { cursor: pointer; }
.picker-option:hover, .picker-option:focus-within { background: #eaf7f2; }
.picker-option.is-chosen { color: #748391; background: #f7f8f8; cursor: default; }
.picker-product { display: block; max-width: 100%; padding: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; border: 0; background: transparent; color: inherit; font: inherit; font-weight: 650; cursor: pointer; }
.picker-product:disabled { cursor: default; }
.picker-product:focus-visible { outline: 2px solid #76cbb4; outline-offset: -1px; }
.already-selected { color: #637580; font-size: 10px; }
.stock-type { display: inline-block; padding: 2px 5px; border-radius: 3px; color: #08765a; background: #e6f6f0; font-size: 11px; }
.stock-type.raw { color: #8b570b; background: #fff2dc; }
.picker-state { padding: 12px 8px; color: #62717f; text-align: center; font-size: 12px; }
.inventory-picker-results > .picker-state { position: sticky; left: 0; }
</style>
