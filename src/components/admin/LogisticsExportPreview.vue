<template>
  <div ref="scrollArea" class="sheet-scroll" tabindex="0" :aria-label="`${layout.title}样例，可滚动查看`">
    <div v-if="binding" class="binding-targets" role="group" aria-label="信息行字段放置位置" @keydown.esc.stop="binding.clear">
      <span>信息行</span>
      <button
        v-for="position in metadataPositions" :key="position.key" type="button"
        :aria-label="`绑定到${position.label}`"
        :class="{ available: binding.field?.type === 'metadata', 'drop-active': binding.isHovered('metadata', position.key) }"
        v-on="binding.target('metadata', position.key)"
      >{{ position.label }}</button>
    </div>
    <div class="sheet-paper" :style="paperStyle">
      <div v-if="showMargins" class="margin-guides" aria-hidden="true"></div>
      <table
        class="example-sheet"
        :style="{ width: `${sheetWidth}px` }"
        aria-label="运费记录单样例"
        @click="selectRegion"
        @keydown.enter="selectRegion"
        @keydown.space="selectRegion"
        @keydown.esc.stop="binding?.clear()"
        @pointermove="trackColumnHover"
        @pointerleave="scheduleColumnExit"
      >
        <colgroup>
          <col v-for="column in columns" :key="column.id" :style="{ width: `${columnWidth(column)}px` }" />
        </colgroup>
        <thead>
          <tr v-bind="regionAttributes('title')" :style="regionStyles.title" :class="borderClass('title')">
            <th :colspan="layout.mergeTitle ? columns.length : 1" scope="colgroup">{{ layout.title.trim() || '运费记录单' }}</th>
            <td v-if="!layout.mergeTitle && columns.length > 1" :colspan="columns.length - 1"></td>
          </tr>
          <tr v-if="metadataSlots.length" v-bind="regionAttributes('info')" :style="regionStyles.info" :class="borderClass('info')">
            <td v-for="(slot, index) in metadataSlots" :key="index" :colspan="slot.span">{{ slot.text }}</td>
          </tr>
          <tr
            v-bind="regionAttributes('header')"
            :style="regionStyles.header"
            :class="[borderClass('header'), { 'column-actions-active': activeColumnId }]"
          >
            <th
              v-for="(column, columnIndex) in columns"
              :key="column.id"
              scope="col"
              :data-preview-column="columnIndex"
              :class="{ 'column-split-edge': activeColumnId === column.id && columnIndex < columns.length - 1 }"
              :tabindex="columnEditing && !binding ? 0 : undefined"
              @focusin="focusColumn($event, column.id)"
              @focusout="clearColumnFocus($event, column.id)"
            >
              <button
                v-if="binding" type="button" class="bind-column" draggable="true"
                :aria-label="column.key ? `绑定或移动${column.label}列` : '绑定或移动空白列'"
                :class="{ empty: !column.key, available: binding.field?.type === 'column', 'drop-active': binding.isHovered('column', column.id) }"
                v-on="headerTarget(column)"
                @dragstart="binding.startDrag('column', column.key, $event, { sourceId: column.id })"
                @dragend="binding.clear"
              >{{ column.label || '\u00a0' }}</button>
              <template v-else>{{ column.label }}</template>
              <span
                v-if="activeColumnId === column.id"
                class="column-adjustment-buttons"
                role="group"
                :aria-label="`${column.label || '空白'}列操作`"
                @pointerenter="cancelColumnExit"
                @pointermove.stop="cancelColumnExit"
              >
                <button
                  type="button"
                  class="column-adjustment-button"
                  :aria-label="`删除${column.label || '空白'}列`"
                  title="删除此列"
                  :disabled="columns.length <= 1 || Boolean(column.key && boundColumnCount <= 1)"
                  @click.stop="emit('remove-column', column.id)"
                ><span aria-hidden="true">−</span></button>
                <button
                  v-if="columns.length < 64"
                  type="button"
                  class="column-adjustment-button"
                  :aria-label="`在${column.label || '空白'}列后添加空白列`"
                  title="在此处添加空白列"
                  @click.stop="emit('add-column-after', column.id)"
                ><span aria-hidden="true">+</span></button>
              </span>
            </th>
          </tr>
        </thead>
        <tbody v-bind="regionAttributes('body')">
          <template v-for="(group, groupIndex) in example.records" :key="groupIndex">
            <tr v-for="(record, index) in group" :key="index" :style="regionStyles.body" :class="borderClass('body')">
              <template v-for="(column, columnIndex) in columns" :key="column.id">
                <td
                  v-if="index === 0 || !mergedFields.has(column.key)"
                  :rowspan="index === 0 && mergedFields.has(column.key) ? group.length : 1"
                  :data-preview-column="columnIndex"
                  :class="{ 'column-split-edge': activeColumnId === column.id && columnIndex < columns.length - 1 }"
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
import { LOGISTICS_EXPORT_COLUMNS, LOGISTICS_EXPORT_METADATA_FIELDS, normalizeLogisticsColumnLayout } from '@/utils/logisticsExport'

const props = defineProps({
  layout: { type: Object, required: true },
  example: { type: Object, required: true },
  scope: { type: String, default: 'logistics' },
  fields: { type: Array, default: () => LOGISTICS_EXPORT_COLUMNS },
  metadataFields: { type: Array, default: () => LOGISTICS_EXPORT_METADATA_FIELDS },
  builtin: { type: Boolean, default: false },
  fit: { type: Boolean, default: true },
  showMargins: { type: Boolean, default: true },
  activeRegion: { type: String, default: '' },
  binding: { type: Object, default: null },
  columnEditing: { type: Boolean, default: false }
})
const emit = defineEmits(['select-region', 'remove-column', 'add-column-after'])

const edges = ['top', 'right', 'bottom', 'left']
const regionLabels = { title: '标题', info: '信息行', header: '表头', body: '明细' }
const metadataPositions = [{ key: 'left', label: '信息行左侧' }, { key: 'right', label: '信息行右侧' }]
const scrollArea = ref(null)
const previewWidth = ref(0)
const hoveredColumnId = ref(null)
const focusedColumnId = ref(null)
let resizeObserver
let resizeFrame
let columnExitTimer = null

const columns = computed(() => normalizeLogisticsColumnLayout(props.layout, props.fields))
const boundColumnCount = computed(() => columns.value.filter(column => column.key).length)
const activeColumnId = computed(() => {
  if (!props.columnEditing || props.binding?.dragging) return null
  return [hoveredColumnId.value, focusedColumnId.value]
    .find(id => columns.value.some(column => column.id === id)) ?? null
})
const mergedFields = computed(() => new Set(props.layout.mergeOrderCells ? props.example.mergedFields : []))
const columnWidth = column => {
  const fieldWidth = props.fields.find(field => field.key === column.key)?.width
  return Math.round((props.layout.widths[column.id] ?? props.layout.widths[column.key] ?? props.example.widths[column.key] ?? fieldWidth ?? 14) * 7 + 5)
}
const sheetWidth = computed(() => columns.value.reduce((sum, column) => sum + columnWidth(column), 0))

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
  if (event.target.closest('button')) return
  const region = event.target.closest('[data-region]')?.dataset.region
  if (!region) return
  event.preventDefault()
  emit('select-region', region)
}

const cancelColumnExit = () => {
  clearTimeout(columnExitTimer)
  columnExitTimer = null
}

const scheduleColumnExit = () => {
  if (columnExitTimer !== null || hoveredColumnId.value === null) return
  columnExitTimer = setTimeout(() => {
    hoveredColumnId.value = null
    columnExitTimer = null
  }, 200)
}

const trackColumnHover = event => {
  if (!props.columnEditing || props.binding?.dragging || event.pointerType === 'touch') return
  const cell = event.target.closest('[data-preview-column]')
  if (!cell) {
    scheduleColumnExit()
    return
  }

  const index = Number(cell.dataset.previewColumn)
  const previousColumn = columns.value[index - 1]
  const edgeWidth = previousColumn?.id === hoveredColumnId.value ? 22 : 8
  const { left, width } = cell.getBoundingClientRect()
  // Keep the open divider selected while the pointer moves toward its + button.
  const nearLeftEdge = index > 0 && event.clientX - left < Math.min(edgeWidth, width / 2)
  cancelColumnExit()
  hoveredColumnId.value = columns.value[index - Number(nearLeftEdge)]?.id ?? null
}

const focusColumn = (event, id) => {
  if (!event.target.matches(':focus-visible')) return
  cancelColumnExit()
  hoveredColumnId.value = null
  focusedColumnId.value = id
}
const clearColumnFocus = (event, id) => {
  if (focusedColumnId.value === id && !event.currentTarget.contains(event.relatedTarget)) focusedColumnId.value = null
}

const headerTarget = column => {
  const at = (event, after) => props.binding.target('column', { columnId: column.id, after }, column.id)
  return {
    click: event => at(event, false).click(event),
    dragover: event => at(event, false).dragover(event),
    dragleave: event => at(event, false).dragleave(event),
    drop: event => {
      const rect = event.currentTarget.getBoundingClientRect()
      at(event, event.clientX >= rect.left + rect.width / 2).drop(event)
    }
  }
}

const metadataSlots = computed(() => {
  const values = props.metadataFields.map(field => {
    const value = props.example.metadataValues?.[field.key]
      ?? (field.key === 'author' ? '示例制单人' : field.key === 'dateRange' ? props.example.dateRange : field.key === 'count' ? String(props.example.records.length) : '')
    return { key: field.key, text: value === '' ? '' : `${field.prefix || `${field.label}：`}${value}${field.suffix || ''}` }
  }).filter(field => field.text && props.layout.metadata[field.key] !== 'hidden')
  const count = columns.value.length
  if (!values.length) return []
  if (props.builtin && props.scope === 'logistics') {
    const byKey = new Map(values.map(field => [field.key, field.text]))
    return [
      { span: 1, text: '' },
      { span: 1, text: byKey.get('author') || '' },
      { span: 4, text: '' },
      { span: count - 6, text: [byKey.get('dateRange'), byKey.get('count')].filter(Boolean).join('    ') }
    ]
  }
  const left = values.filter(({ key }) => props.layout.metadata[key] === 'left').map(({ text }) => text)
  const right = values.filter(({ key }) => props.layout.metadata[key] === 'right').map(({ text }) => text)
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
  cancelColumnExit()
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
.binding-targets {
  display: flex;
  width: max-content;
  max-width: 100%;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0 auto 10px;
  color: #586b80;
  font-size: 12px;
}

.binding-targets button {
  min-height: 27px;
  padding: 2px 7px;
  border: 1px dashed #83b8ab;
  border-radius: 6px;
  background: #fff;
  color: #08745a;
  font: inherit;
  cursor: pointer;
}

.binding-targets button.available, .bind-column.available { background: #e9f8f3; }
.binding-targets button.drop-active, .bind-column.drop-active { outline: 2px solid #08745a; outline-offset: -2px; background: #d5efe4; }
.bind-column {
  display: block;
  width: 100%;
  min-height: 22px;
  border: 0;
  border-radius: 2px;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: inherit;
  overflow-wrap: inherit;
  cursor: grab;
}

.bind-column:focus-visible { outline: 2px solid #08745a; }
.sheet-paper {
  position: relative;
  width: max-content;
  margin-inline: auto;
  padding: var(--paper-margins);
  border-radius: 3px;
  background: #fff;
  box-shadow: 0 2px 4px #25395317, 0 10px 30px #2539531c;
}

.example-sheet .column-actions-active { z-index: 3; }
.example-sheet [data-preview-column] { position: relative; }
.example-sheet .column-split-edge::after {
  position: absolute;
  z-index: 1;
  inset-block: -1px;
  right: -3px;
  width: 6px;
  background: #fff;
  box-shadow: inset 1px 0 #90a0ad, inset -1px 0 #90a0ad;
  pointer-events: none;
  content: '';
}

.column-adjustment-buttons {
  position: absolute;
  z-index: 2;
  top: 0;
  right: 0;
  display: inline-flex;
  gap: 4px;
  padding: 4px;
  transform: translate(50%, -80%);
}

.column-adjustment-button {
  display: inline-grid;
  width: 22px;
  height: 24px;
  place-items: center;
  padding: 0;
  border: 0;
  background: transparent;
  color: #263d54;
  font: 13px/1 system-ui, sans-serif;
  cursor: pointer;
}

.column-adjustment-button span {
  display: grid;
  width: 17px;
  height: 17px;
  place-items: center;
  border: 1px solid #90a0ad;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 2px #15253624;
}

.column-adjustment-button:is(:hover, :focus-visible):not(:disabled) span { border-color: #08745a; background: #e9f8f3; color: #08745a; }
.column-adjustment-button:disabled { opacity: .42; cursor: default; }
.column-adjustment-button:focus-visible { outline: 2px solid #08745a; border-radius: 6px; }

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
.example-sheet [data-region="title"] th { white-space: pre-line; }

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
