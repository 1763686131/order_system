<template>
  <dialog ref="dialog" class="template-dialog" :class="{ reviewing: sheet }" aria-labelledby="new-export-template-title" @close="reset">
    <header class="dialog-header">
      <h2 id="new-export-template-title">{{ importing ? '从 Excel 导入' : '新建导出模板' }}</h2>
      <button type="button" class="dialog-button icon-button" aria-label="关闭" @click="dialog.close()"><X aria-hidden="true" /></button>
    </header>

    <div v-if="!importing" class="creation-options">
      <button type="button" class="creation-option" autofocus @click="startDesign">
        <Table2 aria-hidden="true" />
        <span><strong>直接设计</strong><small>从系统版式开始，在工作台拖拽绑定字段。</small></span>
        <ChevronRight class="option-arrow" aria-hidden="true" />
      </button>
      <button type="button" class="creation-option" @click="openImport">
        <Upload aria-hidden="true" />
        <span><strong>从 Excel 导入</strong><small>读取本地样表的排版，校对后生成草稿。</small></span>
        <ChevronRight class="option-arrow" aria-hidden="true" />
      </button>
    </div>

    <template v-else>
      <div class="file-controls">
        <label class="file-field">
          <span>本地 Excel</span>
          <input ref="fileInput" type="file" accept=".xlsx" :disabled="reading" @change="chooseFile" />
        </label>
        <button type="button" class="dialog-button primary" :disabled="!file || reading" @click="recognize">
          {{ reading ? '正在识别…' : '识别排版' }}
        </button>
        <label v-if="workbook" class="sheet-picker">
          <span>工作表</span>
          <select :value="sheetName" :disabled="reading" @change="selectSheet($event.target.value)">
            <option v-for="name in sheetNames" :key="name" :value="name">{{ name }}</option>
          </select>
        </label>
      </div>
      <p v-if="error" class="import-alert" role="alert">{{ error }}</p>
      <p v-else-if="!sheet" class="file-hint">支持 .xlsx，文件在当前浏览器读取。</p>

      <div v-if="sheet" class="import-workspace" @keydown.esc="cancelSelection">
        <section class="source-pane" aria-labelledby="import-source-title">
          <div class="source-caption">
            <h3 id="import-source-title">样表预览</h3>
            <span v-if="sheet.truncated">显示前 {{ WORKSHEET_PREVIEW_ROWS }} 行、{{ WORKSHEET_PREVIEW_COLUMNS }} 列</span>
          </div>
          <div class="source-scroll" tabindex="0" aria-label="样表单元格，可滚动查看">
            <table v-if="previewRows.length && sheet.columns.length" class="source-sheet" aria-label="导入的 Excel 样表">
              <colgroup>
                <col class="row-number-column" />
                <col v-for="column in sheet.columns" :key="column.index" :style="{ width: `${Math.min(205, Math.max(94, (column.width || 14) * 7))}px` }" />
              </colgroup>
              <thead><tr><th scope="col">行</th><th v-for="column in sheet.columns" :key="column.index" scope="col">{{ column.label }}</th></tr></thead>
              <tbody>
                <tr v-for="row in previewRows" :key="row.index" :class="row.region" :data-source-row="row.index + 1">
                  <th scope="row" class="source-row-label">{{ row.index + 1 }}<small v-if="row.region">{{ regionLabels[row.region] }}</small></th>
                  <td v-for="cell in row.cells" :key="cell.column" :colspan="cell.span" :rowspan="cell.rowspan">
                    <button
                      v-if="row.region === 'header'"
                      type="button"
                      class="source-binding"
                      :class="{ unresolved: !columnBindings[cell.column] && cell.text, 'drop-active': binding.isHovered('column', cell.column) }"
                      :aria-label="`${sheet.columns[cell.column].label} 列 ${cell.text || '空表头'}，${fieldLabels[columnBindings[cell.column]] || '待绑定'}`"
                      :draggable="Boolean(columnBindings[cell.column])"
                      v-on="binding.target('column', cell.column)"
                      @dragstart="binding.startDrag('column', columnBindings[cell.column], $event)"
                      @dragend="binding.clear"
                    >
                      <span>{{ cell.text || '—' }}</span>
                      <small>{{ fieldLabels[columnBindings[cell.column]] || '待绑定' }}</small>
                    </button>
                    <button
                      v-else-if="row.region === 'info'"
                      type="button"
                      class="source-info"
                      :class="{ 'drop-active': binding.isHovered('metadata', cell.side) }"
                      :aria-label="`绑定到信息行${cell.side === 'left' ? '左侧' : '右侧'}`"
                      v-on="binding.target('metadata', cell.side)"
                    >{{ cell.text }}</button>
                    <span v-else class="source-value" :title="cell.text">{{ cell.text }}</span>
                  </td>
                </tr>
              </tbody>
            </table>
            <p v-else class="empty-sheet">预览范围内没有可识别的单元格，请切换工作表。</p>
          </div>
        </section>

        <aside class="import-inspector" aria-label="导入配置">
          <section class="import-section">
            <h3>识别区域</h3>
            <div class="region-selects">
              <label v-for="(label, key) in regionLabels" :key="key">
                {{ label }}
                <select :value="regions[key]" @change="setRegion(key, Number($event.target.value))">
                  <option :value="-1">{{ key === 'header' ? '请选择' : '沿用默认' }}</option>
                  <option v-for="row in eligibleRows(key)" :key="row.index" :value="row.index">
                    第 {{ row.index + 1 }} 行 {{ row.cells.find(Boolean)?.slice(0, 18) || '' }}
                  </option>
                </select>
              </label>
            </div>
          </section>

          <section v-if="regions.header >= 0" class="import-section">
            <div class="import-section-heading"><h3>明细字段</h3><span aria-live="polite">已绑定 {{ boundColumns.length }} 列</span></div>
            <p>拖到样表的表头，或先选择字段再点击对应列。</p>
            <LogisticsTemplateFieldPalette
              :fields="props.fields" label="可绑定的明细字段" :bound-keys="boundColumns" :selected="selectedColumn"
              @select="binding.select('column', $event)" @drag-field="startColumnDrag" @end-drag="binding.clear"
            />
            <div class="column-mappings">
              <label v-for="column in mappingColumns" :key="column.index">
                <span :title="column.text"><b>{{ column.label }}</b> {{ column.text || '空表头' }}</span>
                <select :aria-label="`${column.label} 列字段`" :value="columnBindings[column.index]" @change="applyBinding('column', $event.target.value, column.index)">
                  <option value="">不导出</option>
                  <option v-for="field in props.fields" :key="field.key" :value="field.key">{{ field.label }}</option>
                </select>
              </label>
            </div>
            <p v-if="unmappedCount" class="mapping-warning">{{ unmappedCount }} 个表头待确认，可手动绑定。留空的列会跳过。</p>
          </section>

          <section class="import-section">
            <h3>信息行字段</h3>
            <LogisticsTemplateFieldPalette
              :fields="props.metadataFields" label="可绑定的信息字段" :bound-keys="boundMetadata" :selected="selectedMetadata"
              @select="binding.select('metadata', $event)" @drag-field="startMetadataDrag" @end-drag="binding.clear"
            />
            <div class="info-targets" role="group" aria-label="信息行放置位置">
              <button
                v-for="position in metadataPositions" :key="position.key" type="button" class="dialog-button info-target"
                :class="{ 'drop-active': binding.isHovered('metadata', position.key) }"
                v-on="binding.target('metadata', position.key)"
              >{{ position.label }}</button>
            </div>
            <label v-for="field in props.metadataFields" :key="field.key" class="metadata-mapping">
              {{ field.label }}
              <select :value="metadata[field.key] || 'hidden'" @change="applyBinding('metadata', field.key, $event.target.value)">
                <option v-for="position in metadataPositions" :key="position.key" :value="position.key">{{ position.label }}</option>
              </select>
            </label>
          </section>
        </aside>
      </div>

      <footer class="dialog-footer">
        <button type="button" class="dialog-button" @click="backToOptions">返回</button>
        <p v-if="sheet && !boundColumns.length">请先绑定至少一个明细字段。</p>
        <button type="button" class="dialog-button primary" :disabled="reading || !boundColumns.length" @click="applyImport">应用并创建设计草稿</button>
      </footer>
    </template>
  </dialog>
</template>

<script setup>
import { computed, nextTick, ref, shallowRef } from 'vue'
import { ChevronRight, Table2, Upload, X } from '@lucide/vue'
import LogisticsTemplateFieldPalette from './LogisticsTemplateFieldPalette.vue'
import { useLogisticsFieldBinding } from '@/composables/useLogisticsFieldBinding'
import { LOGISTICS_EXPORT_COLUMNS, LOGISTICS_EXPORT_METADATA_FIELDS } from '@/utils/logisticsExport'
import {
  WORKSHEET_PREVIEW_COLUMNS, WORKSHEET_PREVIEW_ROWS, createImportedLogisticsLayout, readLogisticsTemplateFile, readLogisticsWorksheet,
  recognizeLogisticsLayout, setImportedColumnBinding, suggestColumnBindings, suggestMetadataBindings, suggestWorksheetRegions
} from '@/utils/logisticsTemplateImport'

const emit = defineEmits(['direct', 'import-layout'])
const props = defineProps({
  fields: { type: Array, default: () => LOGISTICS_EXPORT_COLUMNS },
  metadataFields: { type: Array, default: () => LOGISTICS_EXPORT_METADATA_FIELDS }
})
const regionLabels = { title: '标题', info: '信息行', header: '表头', body: '明细起始行' }
const metadataPositions = [
  { key: 'left', label: '信息行左侧' }, { key: 'right', label: '信息行右侧' }, { key: 'hidden', label: '隐藏' }
]
const fieldLabels = computed(() => Object.fromEntries(props.fields.map(({ key, label }) => [key, label])))

const dialog = ref(null)
const fileInput = ref(null)
const importing = ref(false)
const file = shallowRef(null)
const workbook = shallowRef(null)
const sheetName = ref('')
const sheet = shallowRef(null)
const reading = ref(false)
const error = ref('')
const regions = ref({})
const columnBindings = ref([])
const metadata = ref({})
const binding = useLogisticsFieldBinding(applyBinding)
let readRequest = 0

const sheetNames = computed(() => workbook.value?.book.SheetNames.filter((_name, index) => !workbook.value.book.Workbook?.Sheets?.[index]?.Hidden) || [])
const selectedColumn = computed(() => binding.field?.type === 'column' ? binding.field.key : '')
const selectedMetadata = computed(() => binding.field?.type === 'metadata' ? binding.field.key : '')
const boundColumns = computed(() => columnBindings.value.filter(Boolean))
const boundMetadata = computed(() => Object.keys(metadata.value).filter(key => metadata.value[key] !== 'hidden'))
const mappingColumns = computed(() => {
  const header = sheet.value?.rows.find(row => row.index === regions.value.header)
  return header?.cells.map((text, index) => ({ index, text, label: sheet.value.columns[index].label }))
    .filter(({ index, text }) => text || columnBindings.value[index]) || []
})
const unmappedCount = computed(() => mappingColumns.value.filter(column => !columnBindings.value[column.index]).length)

const previewRows = computed(() => {
  if (!sheet.value) return []
  const { rows, columns, merges } = sheet.value
  const regionByRow = new Map(Object.entries(regions.value).map(([region, row]) => [row, region]))
  const grid = rows.map(row => row.cells.map((text, column) => ({
    text, column, side: column < Math.max(1, Math.floor(columns.length / 2)) ? 'left' : 'right', span: 1, rowspan: 1
  })))
  for (const { s, e } of merges) {
    if (s.r <= regions.value.header && e.r >= regions.value.header) continue
    const rowStart = rows.findIndex(row => row.index === s.r)
    const colStart = columns.findIndex(column => column.index === s.c)
    if (rowStart < 0 || colStart < 0) continue
    const rowEnd = rows.findLastIndex(row => row.index <= e.r)
    const colEnd = columns.findLastIndex(column => column.index <= e.c)
    const start = grid[rowStart][colStart]
    if (!start) continue
    start.span = colEnd - colStart + 1
    start.rowspan = rowEnd - rowStart + 1
    for (let row = rowStart; row <= rowEnd; row += 1) {
      for (let column = colStart; column <= colEnd; column += 1) {
        if (row !== rowStart || column !== colStart) grid[row][column] = null
      }
    }
  }
  return rows.map((row, index) => ({ index: row.index, region: regionByRow.get(row.index), cells: grid[index].filter(Boolean) }))
})

function reset() {
  readRequest += 1
  importing.value = false
  file.value = null
  workbook.value = null
  sheet.value = null
  sheetName.value = ''
  regions.value = {}
  columnBindings.value = []
  metadata.value = {}
  reading.value = false
  error.value = ''
  binding.clear()
}

function open() {
  reset()
  dialog.value.showModal()
}

async function backToOptions() {
  reset()
  await nextTick()
  dialog.value?.querySelector('.creation-option')?.focus()
}

function cancelSelection(event) {
  if (!binding.field) return
  event.preventDefault()
  binding.clear()
}

async function openImport() {
  importing.value = true
  await nextTick()
  fileInput.value?.focus()
}

function startDesign() {
  dialog.value.close()
  emit('direct')
}

function chooseFile(event) {
  file.value = event.target.files[0] || null
  workbook.value = null
  sheet.value = null
  columnBindings.value = []
  error.value = ''
  binding.clear()
}

async function recognize() {
  const request = ++readRequest
  reading.value = true
  error.value = ''
  try {
    const result = await readLogisticsTemplateFile(file.value)
    if (request !== readRequest) return
    workbook.value = result
    if (!sheetNames.value.length) throw new Error('此工作簿没有可导入的可见工作表。')
    selectSheet(sheetNames.value[0])
  } catch (failure) {
    if (request === readRequest) error.value = failure.message || '识别排版失败，请重新选择 Excel 文件。'
  } finally {
    if (request === readRequest) reading.value = false
  }
}

function selectSheet(name) {
  binding.clear()
  sheetName.value = name
  sheet.value = readLogisticsWorksheet(workbook.value, name)
  applyRegions(recognizeLogisticsLayout(sheet.value, props.fields, props.metadataFields))
  nextTick(() => dialog.value?.querySelector('.source-scroll')?.scrollTo(0, 0))
}

function eligibleRows(key) {
  return sheet.value.rows.filter(row => {
    if (key === 'header' || regions.value.header < 0) return true
    if (key === 'body') return row.index > regions.value.header
    const otherRegion = key === 'title' ? 'info' : 'title'
    return row.index < regions.value.header && row.index !== regions.value[otherRegion]
  })
}

function applyRegions(next) {
  regions.value = next
  columnBindings.value = suggestColumnBindings(sheet.value, next.header, props.fields)
  metadata.value = suggestMetadataBindings(sheet.value, next.info, props.metadataFields)
}

function setRegion(key, row) {
  binding.clear()
  if (key === 'header') {
    applyRegions(suggestWorksheetRegions(sheet.value, row, props.metadataFields))
    nextTick(() => dialog.value?.querySelector(`tr[data-source-row="${row + 1}"]`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' }))
  } else {
    regions.value[key] = row
    if (key === 'info') metadata.value = suggestMetadataBindings(sheet.value, row, props.metadataFields)
  }
}

function applyBinding(type, key, target) {
  binding.clear()
  if (type === 'column') columnBindings.value = setImportedColumnBinding(columnBindings.value, target, key)
  else metadata.value[key] = target
}

const startColumnDrag = (key, event) => binding.startDrag('column', key, event)
const startMetadataDrag = (key, event) => binding.startDrag('metadata', key, event)

function applyImport() {
  if (reading.value || !boundColumns.value.length) return
  const layout = createImportedLogisticsLayout(sheet.value, regions.value, columnBindings.value, metadata.value, props.fields, props.metadataFields)
  const importedName = file.value.name.replace(/\.xlsx$/i, '').trim().slice(0, 60)
  layout.name = importedName === '系统默认模板' ? '系统默认模板导入' : importedName || '导入模板'
  dialog.value.close()
  emit('import-layout', layout)
}

defineExpose({ open })
</script>

<style scoped>
.template-dialog {
  width: min(440px, calc(100vw - 24px));
  max-width: none;
  max-height: calc(100dvh - 24px);
  margin: auto;
  padding: 0;
  overflow: auto;
  border: 1px solid #dce5ed;
  border-radius: 12px;
  background: #fff;
  box-shadow: 0 18px 56px #14273b30;
  color: #172638;
  font-size: 13px;
}

.template-dialog::backdrop { background: #14273b5c; }
.template-dialog[open] { display: flex; flex-direction: column; }
.template-dialog.reviewing { width: min(1120px, calc(100vw - 24px)); height: min(730px, calc(100dvh - 24px)); }
.dialog-header, .file-controls, .dialog-footer, .source-caption, .import-section-heading {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.dialog-header, .file-controls, .dialog-footer { padding: 10px 14px; }
.dialog-header { border-bottom: 1px solid #dce5ed; }
.dialog-header h2 { margin: 0; font-size: 16px; }
.dialog-button, .creation-option {
  color: #314961;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}

.dialog-button {
  display: inline-flex;
  min-height: 32px;
  align-items: center;
  justify-content: center;
  padding: 0 9px;
  border: 1px solid #d3dee8;
  border-radius: 6px;
  background: #fff;
  white-space: nowrap;
}

.dialog-button:hover:not(:disabled), .creation-option:hover { background: #f1f6f8; }
.dialog-button.primary { border-color: #087b60; background: #087b60; color: #fff; }
.dialog-button.primary:hover:not(:disabled) { background: #06694f; }
.dialog-button:disabled { opacity: .48; cursor: default; }
.icon-button svg { width: 15px; height: 15px; }
.template-dialog :focus-visible { outline: 2px solid #08745a; outline-offset: 2px; }

.creation-options { display: grid; gap: 10px; padding: 14px; }
.creation-option {
  display: grid;
  grid-template-columns: 20px minmax(0, 1fr) 16px;
  align-items: center;
  gap: 10px;
  padding: 12px;
  border: 1px solid #dce5ed;
  border-radius: 8px;
  background: #fff;
  text-align: left;
}

.creation-option svg { width: 18px; height: 18px; color: #08745a; }
.creation-option .option-arrow { width: 15px; color: #586b80; }
.creation-option strong { display: block; }
.creation-option small { display: block; margin-top: 3px; color: #586b80; font-weight: 400; }
.file-controls { justify-content: flex-start; flex-wrap: wrap; }
.file-field, .sheet-picker { display: flex; min-width: 0; align-items: center; gap: 7px; }
.file-field { flex: 1; }
.file-field span, .sheet-picker span { flex: none; }
.file-field input { width: 100%; min-width: 95px; color: #314961; font: inherit; }
.file-field input::file-selector-button {
  margin-right: 6px;
  padding: 5px 7px;
  border: 1px solid #d3dee8;
  border-radius: 5px;
  background: #f1f5f8;
  color: inherit;
  font: inherit;
  cursor: pointer;
}

.sheet-picker select { max-width: 220px; }
.import-alert, .file-hint { flex: none; margin: 0; padding: 5px 14px 10px; }
.import-alert { color: #9c2f21; }
.file-hint, .dialog-footer p { color: #586b80; font-size: 12px; }
.dialog-footer { border-top: 1px solid #dce5ed; }
.dialog-footer .primary { margin-left: auto; }

.import-workspace {
  display: grid;
  min-height: 0;
  flex: 1;
  grid-template-columns: minmax(0, 1fr) minmax(270px, 330px);
  grid-template-rows: minmax(0, 1fr);
  border-top: 1px solid #dce5ed;
}

.source-pane { display: flex; min-width: 0; min-height: 0; flex-direction: column; background: #edf2f6 radial-gradient(#ccd8e3 1px, transparent 1px) 0 0 / 18px 18px; }
.source-caption { padding: 10px 12px; color: #586b80; font-size: 12px; }
.source-caption h3, .import-section h3 { margin: 0; color: #263d54; font-size: 13px; }
.source-scroll, .import-inspector { min-height: 0; overflow: auto; overscroll-behavior: contain; scrollbar-width: thin; }
.source-scroll { flex: 1; padding: 0 12px 12px; }
.source-scroll:focus-visible { outline-offset: -2px; }
.source-sheet { width: max-content; border-collapse: separate; border-spacing: 0; border-top: 1px solid #cbd7e1; border-left: 1px solid #cbd7e1; background: #fff; }
.row-number-column { width: 66px; }
.source-sheet th, .source-sheet td { padding: 0; border-right: 1px solid #cbd7e1; border-bottom: 1px solid #cbd7e1; }
.source-sheet th { padding: 4px; background: #f3f7fa; color: #586b80; font-size: 12px; text-align: center; }
.source-sheet .source-row-label { font-variant-numeric: tabular-nums; }
.source-row-label small { display: block; font-size: 11px; font-weight: 600; }
.source-sheet :is(.title, .info, .body) .source-row-label { background: #edf6ff; color: #1e598b; }
.source-sheet .header .source-row-label { background: #e9f8f3; color: #08745a; }
.source-value { display: block; max-width: 340px; min-height: 24px; padding: 4px 6px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.source-binding, .source-info {
  display: grid;
  width: 100%;
  min-height: 24px;
  padding: 4px 6px;
  border: 0;
  background: #edf6ff;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.source-binding { gap: 3px; min-height: 46px; background: #edf7f2; }
.source-binding.unresolved { background: #fff6e6; }
.source-binding small { color: #08745a; }
.source-binding.unresolved small, .mapping-warning { color: #8a5016; }
.source-binding.drop-active, .source-info.drop-active, .info-target.drop-active { outline: 2px solid #08745a; outline-offset: -2px; background: #d9f1e8; }
.empty-sheet { padding: 12px; background: #fff; color: #586b80; }

.import-inspector { padding: 12px; border-left: 1px solid #dce5ed; }
.import-section { display: grid; gap: 8px; }
.import-section + .import-section { margin-top: 14px; padding-top: 14px; border-top: 1px solid #dce5ed; }
.import-section p, .import-section-heading span { margin: 0; font-size: 12px; }
.import-section-heading span { color: #586b80; }
.region-selects, .column-mappings { display: grid; gap: 6px; }
.region-selects { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.region-selects label { display: grid; gap: 4px; }
.template-dialog select { width: 100%; min-width: 0; height: 30px; padding: 0 5px; border: 1px solid #d3dee8; border-radius: 5px; background: #fff; color: inherit; font: inherit; }
.column-mappings label, .metadata-mapping { display: grid; min-width: 0; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); align-items: center; gap: 6px; }
.column-mappings span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.column-mappings b { color: #586b80; }
.info-targets { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 5px; }
.info-target { padding: 0 3px; font-size: 12px; }

@media (max-width: 690px) {
  .import-workspace { grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(0, 2fr) minmax(0, 3fr); }
  .import-inspector { border-top: 1px solid #dce5ed; border-left: 0; }
  .file-field { flex-basis: 100%; }
}
</style>
