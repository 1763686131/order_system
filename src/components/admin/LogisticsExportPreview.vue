<template>
  <div ref="scrollArea" class="sheet-scroll" tabindex="0" aria-label="运费记录单样例，可滚动查看">
    <div class="sheet-paper" :style="paperStyle">
      <div v-if="showMargins" class="margin-guides" aria-hidden="true"></div>
      <table
        class="example-sheet"
        :style="{ width: `${sheetWidth}px` }"
        aria-label="运费记录单样例"
        @click="selectRegion"
        @keydown.enter="selectRegion"
        @keydown.space="selectRegion"
      >
        <colgroup>
          <col v-for="column in columns" :key="column.key" :style="{ width: `${columnWidth(column.key)}px` }" />
        </colgroup>
        <thead>
          <tr v-bind="regionAttributes('title')" :style="regionStyles.title" :class="borderClass('title')">
            <th :colspan="layout.mergeTitle ? columns.length : 1" scope="colgroup">{{ layout.title.trim() || '运费记录单' }}</th>
            <td v-if="!layout.mergeTitle && columns.length > 1" :colspan="columns.length - 1"></td>
          </tr>
          <tr v-bind="regionAttributes('info')" :style="regionStyles.info" :class="borderClass('info')">
            <td v-for="(slot, index) in metadataSlots" :key="index" :colspan="slot.span">{{ slot.text }}</td>
          </tr>
          <tr v-bind="regionAttributes('header')" :style="regionStyles.header" :class="borderClass('header')">
            <th v-for="column in columns" :key="column.key" scope="col">{{ column.label }}</th>
          </tr>
        </thead>
        <tbody v-bind="regionAttributes('body')">
          <template v-for="(group, groupIndex) in example.records" :key="groupIndex">
            <tr v-for="(record, index) in group" :key="index" :style="regionStyles.body" :class="borderClass('body')">
              <template v-for="column in columns" :key="column.key">
                <td
                  v-if="index === 0 || !mergedFields.has(column.key)"
                  :rowspan="index === 0 && mergedFields.has(column.key) ? group.length : 1"
                >{{ cellText(column.key, record[column.key]) }}</td>
              </template>
            </tr>
          </template>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { LOGISTICS_EXPORT_COLUMNS } from '@/utils/logisticsExport'
import { normalizeColumnOrder } from '@/composables/useTableColumnOrder'

const props = defineProps({
  layout: { type: Object, required: true },
  example: { type: Object, required: true },
  builtin: { type: Boolean, default: false },
  fit: { type: Boolean, default: true },
  showMargins: { type: Boolean, default: true },
  activeRegion: { type: String, default: '' }
})
const emit = defineEmits(['select-region'])

const edges = ['top', 'right', 'bottom', 'left']
const regionLabels = { title: '标题', info: '信息行', header: '表头', body: '明细' }
const scrollArea = ref(null)
const previewWidth = ref(0)
let resizeObserver
let resizeFrame

const columns = computed(() => normalizeColumnOrder(LOGISTICS_EXPORT_COLUMNS, props.layout.columnOrder)
  .filter(column => !props.layout.hiddenKeys.includes(column.key)))
const mergedFields = computed(() => new Set(props.layout.mergeOrderCells ? props.example.mergedFields : []))
const columnWidth = key => Math.round((props.layout.widths[key] ?? props.example.widths[key]) * 7 + 5)
const sheetWidth = computed(() => columns.value.reduce((sum, column) => sum + columnWidth(column.key), 0))

const paperStyle = computed(() => {
  const margins = edges.map(edge => props.layout.margins[edge] ?? props.example.margins[edge])
  const paperWidth = sheetWidth.value + (margins[1] + margins[3]) * 96 / 25.4
  const fitWidth = Math.max(1, Math.floor(previewWidth.value) - 1)
  return {
    '--paper-margins': margins.map(value => `${value}mm`).join(' '),
    zoom: props.fit && previewWidth.value ? Math.min(1, fitWidth / paperWidth) : 1
  }
})

const regionAttributes = region => ({
  'data-region': region,
  'data-region-label': regionLabels[region],
  'aria-label': `查看${regionLabels[region]}样式`,
  class: { 'sheet-region': true, 'selected-region': props.activeRegion === region },
  tabindex: 0
})

const selectRegion = event => {
  const region = event.target.closest('[data-region]')?.dataset.region
  if (!region) return
  event.preventDefault()
  emit('select-region', region)
}

const metadataSlots = computed(() => {
  const values = {
    author: '制单人：示例制单人',
    dateRange: `日期：${props.example.dateRange}`,
    count: `共 ${props.example.records.length} 单`
  }
  const count = columns.value.length
  if (props.builtin) {
    return [
      { span: 1, text: '' },
      { span: 1, text: values.author },
      { span: 4, text: '' },
      { span: count - 6, text: `${values.dateRange}    ${values.count}` }
    ]
  }
  const groupParts = side => Object.entries(values)
    .filter(([key]) => props.layout.metadata[key] === side)
    .map(([, value]) => value)
  const left = groupParts('left')
  const right = groupParts('right')
  if (count < 4) return [{ span: count, text: [...left, ...right].join('\n') }]
  const split = Math.floor(count / 2)
  if (left.length && right.length) {
    return [{ span: split, text: left.join('    ') }, { span: count - split, text: right.join('    ') }]
  }
  return [{ span: count, text: [...left, ...right].join('    ') }]
})

const regionStyles = computed(() => Object.fromEntries(Object.keys(regionLabels).map(region => {
  const style = props.layout.styles[region]
  const size = style.size ?? (region === 'title' ? 22 : 11)
  const height = props.layout.heights[region] ?? (
    region === 'info' && columns.value.length < 4
      ? 22 + 17 * Object.values(props.layout.metadata).filter(value => value !== 'hidden').length
      : props.example.heights[region]
  )
  return [region, {
    height: `${height}pt`,
    fontFamily: `"${style.font || 'Microsoft YaHei'}", sans-serif`,
    fontSize: `${size}pt`,
    fontWeight: (style.bold ?? ['title', 'header'].includes(region)) ? 700 : 400,
    textAlign: style.align || 'center'
  }]
})))

const borderClass = region => {
  const border = props.layout.styles[region].border
  if (border) return `border-${border}`
  return region === 'title' || region === 'info' ? 'border-none' : 'border-thin'
}

const currency = new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' })
const cellText = (key, value) => {
  if (value == null) return ''
  if (key === 'date' || key === 'orderDate') {
    const [, month, day] = value.split('-')
    return `${Number(month)}月${Number(day)}日`
  }
  if (key === 'price') return currency.format(Number(value))
  return value
}

onMounted(() => {
  resizeObserver = new ResizeObserver(([entry]) => {
    cancelAnimationFrame(resizeFrame)
    resizeFrame = requestAnimationFrame(() => { previewWidth.value = entry.contentRect.width })
  })
  resizeObserver.observe(scrollArea.value)
})
onBeforeUnmount(() => {
  resizeObserver?.disconnect()
  cancelAnimationFrame(resizeFrame)
})
</script>

<style scoped>
.sheet-scroll {
  flex: 1;
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
  touch-action: pan-x pan-y;
  padding: 18px 16px 72px;
  scrollbar-width: thin;
  scrollbar-color: #b6c5d2 transparent;
}

.sheet-scroll:focus-visible { outline-offset: -2px; }
.sheet-paper {
  position: relative;
  width: max-content;
  margin-inline: auto;
  padding: var(--paper-margins);
  border-radius: 3px;
  background: #fff;
  box-shadow: 0 2px 4px #25395317, 0 10px 30px #2539531c;
}

.margin-guides {
  position: absolute;
  z-index: 1;
  inset: var(--paper-margins);
  border: 1px dashed #5794e8;
  pointer-events: none;
}

.example-sheet {
  table-layout: fixed;
  border-collapse: collapse;
  color: #182335;
  font-variant-numeric: tabular-nums;
}

.example-sheet td,
.example-sheet th {
  padding: 3px 5px;
  font-weight: inherit;
  text-align: inherit;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  vertical-align: middle;
}

.border-thin > * {
  border: 1px solid #485161;
}

.border-none > * {
  border: 0;
}

.sheet-region { position: relative; cursor: pointer; }
.sheet-region::after {
  position: absolute;
  z-index: 2;
  bottom: 100%;
  left: 0;
  padding: 3px 6px;
  border-radius: 4px 4px 0 0;
  background: #08745a;
  color: #fff;
  font: 600 13px/1 system-ui, sans-serif;
  opacity: 0;
  pointer-events: none;
  content: attr(data-region-label);
}

.sheet-region:is(:hover, :focus-visible, .selected-region) {
  z-index: 2;
  outline: 2px solid #0e9f76;
  outline-offset: -1px;
}

.sheet-region:is(:hover, :focus-visible, .selected-region)::after { opacity: 1; }
</style>
