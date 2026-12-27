<template>
  <section class="export-templates-page" aria-labelledby="excel-export-template-title">
    <h1 id="excel-export-template-title" class="sr-only">Excel 导出模板</h1>
    <div v-if="loading" class="status-panel" role="status">正在加载模板…</div>
    <div v-else-if="!builtin" class="status-panel" role="alert">
      {{ notice.text }}
      <button type="button" class="button" @click="load()">重新加载</button>
    </div>
    <template v-else>
      <header class="studio-toolbar">
        <div class="template-controls">
          <label class="category-picker" :title="currentCategory?.label || '模板分类'">
            <span>{{ currentCategory?.label || '模板分类' }}</span>
            <ChevronDown aria-hidden="true" />
            <select aria-label="切换模板分类" :value="scope" :disabled="busy || loading" @change="changeCategory($event.target.value)">
              <option v-for="category in categories" :key="category.scope" :value="category.scope">{{ category.label }}</option>
            </select>
          </label>
          <label class="template-picker" :title="`${form.name || '未命名模板'} · ${activeBadge}`">
            <FileSpreadsheet class="template-icon" aria-hidden="true" />
            <span class="template-name" aria-hidden="true">{{ form.name || '未命名模板' }}</span>
            <span class="template-badge" :class="{ unsaved: dirty, published: selected?.version && !dirty }" aria-hidden="true">
              {{ activeBadge }}
            </span>
            <ChevronDown aria-hidden="true" />
            <select aria-label="切换导出模板" :aria-describedby="activeId ? 'export-template-status' : undefined" :value="activeId" :disabled="busy" @change="selectTemplate(Number($event.target.value))">
              <option :value="0">{{ builtin.name }} · 内置</option>
              <option v-for="entry in templates" :key="entry.id" :value="entry.id">{{ templateOptionLabel(entry) }}</option>
            </select>
          </label>
          <button v-if="can('create')" type="button" class="button new-template" aria-label="新建模板" aria-haspopup="dialog" title="新建模板" :disabled="busy" @click="createDialog.open()">
            <Plus aria-hidden="true" />
          </button>
          <span v-if="activeId" id="export-template-status" class="draft-status" :title="draftStatus">{{ draftStatus }}</span>
        </div>

        <div class="toolbar-actions" role="group" aria-label="模板操作">
          <button type="button" class="button ghost" :title="discardLabel" :aria-label="discardLabel" :disabled="busy || !dirty" @click="discardChanges">
            <RotateCcw aria-hidden="true" /><span>{{ activeId < 0 ? '取消新建' : '还原' }}</span>
          </button>
          <button v-if="can('create')" type="button" class="button" title="复制模板" aria-label="复制模板" :disabled="busy" @click="newTemplate(form, true)">
            <Copy aria-hidden="true" /><span>复制</span>
          </button>
          <button v-if="can('preview')" type="button" class="button" title="下载预览" aria-label="下载预览" :disabled="busy" @click="downloadPreview">
            <Download aria-hidden="true" /><span>{{ pending === 'preview' ? '正在生成…' : '下载预览' }}</span>
          </button>
          <button v-if="canSave" type="submit" form="export-template-editor" class="button" title="保存草稿" aria-label="保存草稿" :disabled="busy || !dirty">
            <Save aria-hidden="true" /><span>{{ pending === 'save' ? '正在保存…' : '保存草稿' }}</span>
          </button>
          <button v-if="can('publish')" type="button" class="button primary" title="发布模板" aria-label="发布模板" :disabled="busy || !canPublish" @click="publish">
            <Check aria-hidden="true" /><span>{{ pending === 'publish' ? '正在发布…' : '发布模板' }}</span>
          </button>
        </div>
      </header>

      <p v-if="notice.text" class="notice" :class="{ error: notice.error }" :role="notice.error ? 'alert' : 'status'">{{ notice.text }}</p>

      <div class="workspace">
        <section class="preview-pane" aria-labelledby="export-preview-title">
          <div class="preview-caption">
            <h2 id="export-preview-title">工作表实时预览</h2>
            <span class="preview-hint">{{ bindingActive ? '拖动字段到空白列表头，悬停列可增删' : columnEditing ? '悬停列时在表头显示 − / +' : '点击表格区域查看样式' }}</span>
            <span class="preview-column-count">{{ tableColumns.length }} 列</span>
          </div>
          <LogisticsExportPreview
            :layout="form"
            :example="example"
            :scope="scope"
            :fields="categoryFields"
            :metadata-fields="categoryMetadataFields"
            :builtin="activeId === 0"
            :fit="fitPreview"
            :show-margins="showMargins"
            :active-region="activeTab === 'styles' ? activeRegion : ''"
            :binding="bindingActive ? binding : null"
            :column-editing="columnEditing"
            @remove-column="removePreviewColumn"
            @add-column-after="addBlankColumnAfter"
            @select-region="selectRegion"
          />
          <div class="preview-tools">
            <div class="segmented-control preview-scale" role="group" aria-label="预览缩放">
              <button type="button" :aria-pressed="fitPreview" @click="fitPreview = true">适应宽度</button>
              <button type="button" :aria-pressed="!fitPreview" @click="fitPreview = false">实际大小</button>
            </div>
            <button type="button" class="button ghost margin-toggle" :aria-pressed="showMargins" @click="showMargins = !showMargins">
              <ScanLine aria-hidden="true" /> 页边距线
            </button>
          </div>
        </section>

        <aside class="inspector" aria-label="模板属性">
          <div v-if="!activeId" class="readonly-banner">
            <span>内置模板只读</span>
            <button v-if="can('create')" type="button" class="button" :disabled="busy" @click="newTemplate(form, true)">复制编辑</button>
          </div>
          <div class="inspector-tab-bar">
            <div class="segmented-control" role="tablist" aria-label="模板属性分类" @keydown="handleTabKeydown">
              <button
                v-for="tab in inspectorTabs"
                :id="`export-tab-${tab.key}`"
                :key="tab.key"
                type="button"
                role="tab"
                :aria-controls="`export-panel-${tab.key}`"
                :aria-selected="activeTab === tab.key"
                :tabindex="activeTab === tab.key ? 0 : -1"
                @click="activeTab = tab.key"
              >{{ tab.label }}</button>
            </div>
          </div>

          <form id="export-template-editor" :key="`${activeId}:${selected?.revision ?? 0}:${editorReset}`" ref="editorForm" class="editor" novalidate @submit.prevent="saveDraft">
            <div id="export-panel-layout" v-show="activeTab === 'layout'" class="inspector-panel" data-tab="layout" role="tabpanel" aria-labelledby="export-tab-layout" tabindex="0">
              <fieldset class="inspector-fields" :disabled="editorDisabled">
                <section class="settings-section fields">
                  <label>模板名称<input ref="nameInput" v-model="form.name" type="text" placeholder="输入模板名称" maxlength="60" required /></label>
                  <label>表格标题<input v-model="form.title" type="text" placeholder="输入表格标题" maxlength="100" /></label>
                </section>

                <section class="settings-section">
                  <h3>信息行位置</h3>
                  <div v-for="field in categoryMetadataFields" :key="field.key" class="property-row">
                    <span>{{ field.label }}</span>
                    <div class="segmented-control" role="group" :aria-label="`${field.label}位置`">
                      <button
                        v-for="position in metadataPositions"
                        :key="position.key"
                        type="button"
                        :aria-pressed="form.metadata[field.key] === position.key"
                        @click="form.metadata[field.key] = position.key"
                      >{{ position.label }}</button>
                    </div>
                  </div>
                </section>

                <section class="settings-section checks">
                  <h3>合并规则</h3>
                  <label>合并标题所在行<input v-model="form.mergeTitle" type="checkbox" /></label>
                  <label>合并同单附加费行的公共字段<input v-model="form.mergeOrderCells" type="checkbox" /></label>
                </section>

                <section class="settings-section">
                  <div class="settings-heading"><h3>打印页边距 (mm)</h3><p>留空沿用系统模板</p></div>
                  <div class="fields margin-grid">
                    <label v-for="edge in edges" :key="edge.key" :style="{ gridArea: edge.key }">
                      {{ edge.label }}
                      <input
                        type="number" min="0" max="55" step="any"
                        :value.attr="form.margins[edge.key]"
                        :placeholder="numberHint(example.margins[edge.key])"
                        @input="setNumber(form.margins, edge.key, $event)"
                      />
                    </label>
                    <div class="margin-page" aria-hidden="true"></div>
                  </div>
                </section>
              </fieldset>
            </div>

            <div id="export-panel-columns" v-show="activeTab === 'columns'" class="inspector-panel" data-tab="columns" role="tabpanel" aria-labelledby="export-tab-columns" tabindex="0">
              <fieldset class="inspector-fields" :disabled="editorDisabled">
                <div class="settings-heading">
                  <div><h3>导出字段</h3><p>列宽留空沿用系统模板</p></div>
                  <button type="button" class="button" @click="orderDialog = true"><ListFilter aria-hidden="true" /> 排序与显隐</button>
                </div>
                <div v-if="activeId" class="binding-settings" @keydown.esc.stop="binding.clear">
                  <h3>明细字段</h3>
                  <p>拖到左侧空白列，或点选字段后点击空白列表头。</p>
                  <LogisticsTemplateFieldPalette
                    :fields="categoryFields" label="可绑定的明细字段" :bound-keys="visibleColumns.map(column => column.key)"
                    :selected="selectedColumnField" :disabled="busy"
                    @select="binding.select('column', $event)" @drag-field="startColumnDrag" @end-drag="binding.clear"
                  />
                  <h3>信息行字段</h3>
                  <LogisticsTemplateFieldPalette
                    :fields="categoryMetadataFields" label="可绑定的信息字段" :bound-keys="boundMetadata"
                    :selected="selectedMetadataField" :disabled="busy"
                    @select="binding.select('metadata', $event)" @drag-field="startMetadataDrag" @end-drag="binding.clear"
                  />
                </div>
                <div class="column-list">
                  <div v-for="column in orderedColumns" :key="column.key" class="column-row" :class="{ 'is-hidden': form.hiddenKeys.includes(column.key) }">
                    <button
                      type="button"
                      class="button ghost column-visibility"
                      :aria-label="`导出${column.label}列`"
                      :aria-pressed="!form.hiddenKeys.includes(column.key)"
                      :disabled="visibleColumnCount === 1 && !form.hiddenKeys.includes(column.key)"
                      :title="form.hiddenKeys.includes(column.key) ? '显示该列' : '隐藏该列'"
                      @click="toggleColumn(column.key)"
                    >
                      <EyeOff v-if="form.hiddenKeys.includes(column.key)" aria-hidden="true" />
                      <Eye v-else aria-hidden="true" />
                    </button>
                    <span>{{ column.label }}</span>
                    <label class="column-width">
                      <span>列宽</span>
                      <input
                        type="number" min="5" max="100" step="any"
                        :aria-label="`${column.label}列宽`"
                        :value.attr="form.widths[column.key]"
                        :placeholder="numberHint(example.widths[column.key])"
                        @input="setNumber(form.widths, column.key, $event)"
                      />
                    </label>
                  </div>
                  <div v-for="column in blankColumns" :key="column.id" class="column-row blank-column-row">
                    <span class="blank-column-mark" aria-hidden="true">□</span>
                    <span>空白列</span>
                    <label class="column-width">
                      <span>列宽</span>
                      <input
                        type="number" min="5" max="100" step="any"
                        :aria-label="`空白列宽度`"
                        :value.attr="form.widths[column.id]"
                        :placeholder="numberHint(example.widths[categoryFields[0]?.key] ?? 14)"
                        @input="setNumber(form.widths, column.id, $event)"
                      />
                    </label>
                  </div>
                </div>
              </fieldset>
            </div>

            <div id="export-panel-styles" v-show="activeTab === 'styles'" ref="stylePanel" class="inspector-panel" data-tab="styles" role="tabpanel" aria-labelledby="export-tab-styles" tabindex="0">
              <div class="segmented-control region-picker" role="group" aria-label="单元格区域">
                <button v-for="region in regions" :key="region.key" type="button" :aria-pressed="activeRegion === region.key" @click="selectRegion(region.key)">
                  {{ region.label }}
                </button>
              </div>
              <fieldset
                v-for="region in regions"
                v-show="activeRegion === region.key"
                :key="region.key"
                :data-style-region="region.key"
                class="inspector-fields style-fields"
                :disabled="editorDisabled"
                :aria-label="`${region.label}样式`"
              >
                <p>留空或选择「沿用」时使用系统样式。</p>
                <div class="fields two-columns">
                  <label>
                    行高 (pt)
                    <input
                      type="number" min="12" max="120" step="any"
                      :value.attr="form.heights[region.key]"
                      :placeholder="numberHint(example.heights[region.key])"
                      @input="setNumber(form.heights, region.key, $event)"
                    />
                  </label>
                  <label>
                    字号 (pt)
                    <input
                      type="number" min="8" max="48" step="any"
                      :value.attr="form.styles[region.key].size"
                      placeholder="沿用"
                      @input="setNumber(form.styles[region.key], 'size', $event)"
                    />
                  </label>
                </div>
                <label class="field">
                  字体
                  <select :value="form.styles[region.key].font || ''" @change="setOption(form.styles[region.key], 'font', $event.target.value)">
                    <option value="">沿用原样</option>
                    <option value="Microsoft YaHei">微软雅黑</option>
                    <option value="SimSun">宋体</option>
                    <option value="SimHei">黑体</option>
                    <option value="Arial">Arial</option>
                  </select>
                </label>
                <div v-for="property in styleProperties" :key="property.key" class="field">
                  <span>{{ property.label }}</span>
                  <div class="segmented-control" role="group" :aria-label="property.label">
                    <button
                      v-for="option in property.options"
                      :key="option.label"
                      type="button"
                      :aria-pressed="(form.styles[region.key][property.key] ?? '') === option.value"
                      @click="setOption(form.styles[region.key], property.key, option.value)"
                    >{{ option.label }}</button>
                  </div>
                </div>
              </fieldset>
            </div>
          </form>
        </aside>
      </div>

      <LogisticsTemplateCreateDialog ref="createDialog" :fields="categoryFields" :metadata-fields="categoryMetadataFields" @direct="newTemplate(builtin, false, 'columns')" @import-layout="createImportedTemplate" />
    </template>

    <TableColumnOrderDialog
      v-if="form && activeId"
      v-model:visible="orderDialog"
      title="模板字段顺序与显隐"
      :columns="orderedColumns"
      :default-columns="categoryFields"
      :hidden-keys="form.hiddenKeys"
      @apply="applyColumnOrder"
    />
  </section>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { Check, ChevronDown, Copy, Download, Eye, EyeOff, FileSpreadsheet, ListFilter, Plus, RotateCcw, Save, ScanLine } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'

const user = useUserStore()
const can = action => user.hasPerm(`admin.system.export_template.${action}`)
const canSave = computed(() => can(activeId.value < 0 ? 'create' : 'edit'))
import LogisticsExportPreview from '@/components/admin/LogisticsExportPreview.vue'
import LogisticsTemplateCreateDialog from '@/components/admin/LogisticsTemplateCreateDialog.vue'
import LogisticsTemplateFieldPalette from '@/components/admin/LogisticsTemplateFieldPalette.vue'
import TableColumnOrderDialog from '@/components/common/TableColumnOrderDialog.vue'
import { useLogisticsFieldBinding } from '@/composables/useLogisticsFieldBinding'
import { normalizeColumnOrder } from '@/composables/useTableColumnOrder'
import { LOGISTICS_EXPORT_COLUMNS, LOGISTICS_EXPORT_METADATA_FIELDS, normalizeLogisticsColumnLayout } from '@/utils/logisticsExport'
import { createExportTemplatePreview } from '@/utils/exportTemplatePreview'

const scope = ref('logistics')
const categories = ref([])
const categoryFields = ref(LOGISTICS_EXPORT_COLUMNS)
const categoryMetadataFields = ref(LOGISTICS_EXPORT_METADATA_FIELDS)
const currentCategory = computed(() => categories.value.find(category => category.scope === scope.value))
const endpoint = computed(() => `/export-templates/${scope.value}`)
const metadataPositions = [
  { key: 'left', label: '左侧' },
  { key: 'right', label: '右侧' },
  { key: 'hidden', label: '隐藏' }
]
const inspectorTabs = [
  { key: 'layout', label: '版式与信息' },
  { key: 'columns', label: '字段与列宽' },
  { key: 'styles', label: '单元格样式' }
]
const regions = [
  { key: 'title', label: '标题' },
  { key: 'info', label: '信息行' },
  { key: 'header', label: '表头' },
  { key: 'body', label: '明细' }
]
const styleProperties = [
  {
    key: 'bold', label: '字重', options: [
      { value: '', label: '沿用' },
      { value: false, label: '常规' },
      { value: true, label: '加粗' }
    ]
  },
  {
    key: 'align', label: '对齐', options: [
      { value: '', label: '沿用' },
      { value: 'left', label: '左对齐' },
      { value: 'center', label: '居中' },
      { value: 'right', label: '右对齐' }
    ]
  },
  {
    key: 'border', label: '边框', options: [
      { value: '', label: '沿用' },
      { value: 'thin', label: '细实线' },
      { value: 'none', label: '无边框' }
    ]
  }
]
const edges = [
  { key: 'top', label: '上边距' }, { key: 'right', label: '右边距' },
  { key: 'bottom', label: '下边距' }, { key: 'left', label: '左边距' }
]

const templates = ref([])
const builtin = ref(null)
const example = ref(null)
const activeIds = ref({ logistics: 0 })
const activeId = computed({
  get: () => activeIds.value[scope.value] ?? 0,
  set: id => { activeIds.value = { ...activeIds.value, [scope.value]: id } }
})
const drafts = ref({})
const localTemplates = ref({})
const loading = ref(true)
const pending = ref('')
const busy = computed(() => Boolean(pending.value))
const notice = ref({ text: '', error: false })
const fitPreview = ref(true)
const showMargins = ref(true)
const activeTab = ref('layout')
const activeRegion = ref('title')
const orderDialog = ref(false)
const editorForm = ref(null)
const editorReset = ref(0)
const nameInput = ref(null)
const stylePanel = ref(null)
const createDialog = ref(null)
const binding = useLogisticsFieldBinding(bindField)
let localId = 0
const draftKey = (id, categoryScope = scope.value) => `${categoryScope}:${id}`

const templateBadge = entry => {
  if (entry.id < 0) return '未保存'
  if (!entry.version) return '草稿'
  return entry.hasUnpublishedChanges ? `V${entry.version} 草稿` : `V${entry.version}`
}
const templateOptionLabel = entry => {
  const name = (drafts.value[draftKey(entry.id)]?.name ?? entry.layout.name) || '未命名模板'
  return `${name} · ${templateBadge(entry)}`
}
const selected = computed(() => templates.value.find(template => template.id === activeId.value))
const form = computed(() => activeId.value ? drafts.value[draftKey(activeId.value)] : builtin.value)
const orderedColumns = computed(() => normalizeColumnOrder(categoryFields.value, form.value?.columnOrder))
const visibleColumns = computed(() => orderedColumns.value.filter(column => !form.value.hiddenKeys.includes(column.key)))
const tableColumns = computed(() => normalizeLogisticsColumnLayout(form.value || {}, categoryFields.value))
const blankColumns = computed(() => tableColumns.value.filter(column => !column.key))
const visibleColumnCount = computed(() => visibleColumns.value.length)
const boundMetadata = computed(() => categoryMetadataFields.value.filter(field => form.value.metadata[field.key] !== 'hidden').map(field => field.key))
const selectedColumnField = computed(() => binding.field?.type === 'column' ? binding.field.key : '')
const selectedMetadataField = computed(() => binding.field?.type === 'metadata' ? binding.field.key : '')
const editorDisabled = computed(() => !activeId.value || busy.value || !canSave.value)
const bindingActive = computed(() => !editorDisabled.value && activeTab.value === 'columns')
const columnEditing = computed(() => !editorDisabled.value)
watch([activeTab, activeId, scope, busy], binding.clear)
const dirty = computed(() => activeId.value < 0 || Boolean(selected.value &&
  JSON.stringify(form.value) !== JSON.stringify(selected.value.layout)))
const canPublish = computed(() => activeId.value > 0 && !dirty.value && selected.value?.hasUnpublishedChanges)
const activeBadge = computed(() => {
  if (!selected.value) return '内置'
  return activeId.value > 0 && dirty.value ? '有修改' : templateBadge(selected.value)
})
const discardLabel = computed(() => activeId.value < 0 ? '取消新建' : '还原到已保存草稿')
const draftStatus = computed(() => {
  if (dirty.value) return '有未保存的修改，保存草稿后可发布。'
  if (!selected.value?.version) return '草稿已保存，发布后可用于导出。'
  return selected.value.hasUnpublishedChanges
    ? `已有 V${selected.value.version} 使用中，草稿尚未发布。`
    : `已发布 V${selected.value.version}`
})

const clone = value => JSON.parse(JSON.stringify(value))
let blankColumnCounter = 0

const ensureColumnLayout = () => {
  if (!Array.isArray(form.value.columnLayout)) {
    form.value.columnLayout = normalizeLogisticsColumnLayout(form.value, categoryFields.value).map(({ id, key }) => ({ id, key }))
  }
  return form.value.columnLayout
}

const uniqueColumnId = (base, columns = tableColumns.value) => {
  const used = new Set(columns.map(column => column.id))
  let id = base
  let suffix = 1
  while (used.has(id)) id = `${base}-${suffix++}`
  return id
}

const newBlankColumnId = () => {
  let id
  do { id = `blank-${++blankColumnCounter}` }
  while (tableColumns.value.some(column => column.id === id))
  return id
}

const syncColumnSettings = () => {
  const columns = ensureColumnLayout()
  const bound = columns.map(column => column.key).filter(Boolean)
  const boundSet = new Set(bound)
  const previousOrder = normalizeColumnOrder(categoryFields.value, form.value.columnOrder).map(column => column.key)
  form.value.columnOrder = [...bound, ...previousOrder.filter(key => !boundSet.has(key))]
  form.value.hiddenKeys = categoryFields.value.map(column => column.key).filter(key => !boundSet.has(key))
}

const setNotice = (text = '', error = false) => { notice.value = { text, error } }
watch(notice, ({ text, error }, _previous, onCleanup) => {
  if (!text || error) return
  const timer = setTimeout(setNotice, 3000)
  onCleanup(() => clearTimeout(timer))
})
const apiError = async (error, fallback) => {
  let data = error?.response?.data
  if (data instanceof Blob) {
    try {
      data = JSON.parse(await data.text())
    } catch {
      data = null
    }
  }
  setNotice(data?.error || data?.message || fallback, true)
}

const load = async (nextScope = scope.value) => {
  if (nextScope !== scope.value) {
    localTemplates.value = {
      ...localTemplates.value,
      [scope.value]: templates.value.filter(template => template.id < 0)
    }
    scope.value = nextScope
  }
  loading.value = true
  setNotice()
  try {
    const categoryRequest = categories.value.length
      ? Promise.resolve(null)
      : request.get('/export-templates/categories')
    const [categoryResult, result] = await Promise.all([
      categoryRequest,
      request.get(endpoint.value)
    ])
    if (categoryResult) categories.value = categoryResult.categories
    const local = localTemplates.value[scope.value] || []
    templates.value = [...local, ...result.templates]
    builtin.value = result.builtin
    example.value = result.example
    categoryFields.value = result.fields
    categoryMetadataFields.value = result.metadataFields
    if (activeId.value && !templates.value.some(template => template.id === activeId.value)) activeId.value = 0
  } catch (error) {
    await apiError(error, '加载模板分类失败')
  } finally {
    loading.value = false
  }
}

const changeCategory = nextScope => {
  if (nextScope !== scope.value && categories.value.some(category => category.scope === nextScope)) load(nextScope)
}

const selectTemplate = id => {
  activeId.value = id
  const key = draftKey(id)
  if (id && !drafts.value[key]) drafts.value[key] = clone(selected.value.layout)
  setNotice()
}

const handleTabKeydown = event => {
  const current = inspectorTabs.findIndex(tab => tab.key === activeTab.value)
  const count = inspectorTabs.length
  let index
  switch (event.key) {
    case 'ArrowLeft': index = (current - 1 + count) % count; break
    case 'ArrowRight': index = (current + 1) % count; break
    case 'Home': index = 0; break
    case 'End': index = count - 1; break
    default: return
  }
  event.preventDefault()
  activeTab.value = inspectorTabs[index].key
  event.currentTarget.children[index].focus()
}

const selectRegion = async region => {
  activeRegion.value = region
  activeTab.value = 'styles'
  await nextTick()
  stylePanel.value?.scrollTo(0, 0)
}

const newTemplate = (source, copy = false, tab = 'layout') => {
  const layout = clone(source)
  layout.name = copy ? `${(source.name || '未命名模板').slice(0, 57)} 副本` : ''
  return addTemplate(layout, tab)
}

const createImportedTemplate = importedLayout => addTemplate({ ...clone(builtin.value), ...importedLayout }, 'columns')

const addTemplate = async (layout, tab) => {
  if (!can('create')) return
  if (!Array.isArray(layout.columnLayout)) {
    layout.columnLayout = normalizeLogisticsColumnLayout(layout, categoryFields.value).map(({ id, key }) => ({ id, key }))
  }
  const id = --localId
  templates.value.unshift({ id, layout, version: 0 })
  selectTemplate(id)
  activeTab.value = tab
  await nextTick()
  if (tab === 'layout') {
    nameInput.value?.focus()
    nameInput.value?.select()
  } else {
    editorForm.value?.querySelector('#export-panel-columns')?.focus()
  }
}

const discardChanges = () => {
  const id = activeId.value
  delete drafts.value[draftKey(id)]
  if (id < 0) {
    templates.value = templates.value.filter(template => template.id !== id)
    localTemplates.value = {
      ...localTemplates.value,
      [scope.value]: (localTemplates.value[scope.value] || []).filter(template => template.id !== id)
    }
    selectTemplate(0)
  } else {
    editorReset.value += 1
    selectTemplate(id)
  }
}

const storeResponse = (id, template) => {
  const index = templates.value.findIndex(entry => entry.id === id)
  if (index >= 0) templates.value.splice(index, 1, template)
  else templates.value.unshift(template)
  delete drafts.value[draftKey(id)]
  delete drafts.value[draftKey(template.id)]
  localTemplates.value = {
    ...localTemplates.value,
    [scope.value]: (localTemplates.value[scope.value] || []).filter(entry => entry.id !== id)
  }
  selectTemplate(template.id)
}

const saveDraft = async () => {
  if (!canSave.value) return
  if (busy.value || !dirty.value) return
  const invalidInput = editorForm.value.querySelector('input:invalid')
  if (invalidInput) {
    activeTab.value = invalidInput.closest('[data-tab]').dataset.tab
    const region = invalidInput.closest('[data-style-region]')?.dataset.styleRegion
    if (region) activeRegion.value = region
    await nextTick()
    invalidInput.focus()
    invalidInput.reportValidity()
    return
  }
  const id = activeId.value
  const name = form.value.name.trim()
  if (!name || name === builtin.value.name) {
    setNotice('请填写自定义模板名称', true)
    activeTab.value = 'layout'
    await nextTick()
    nameInput.value?.focus()
    return
  }

  pending.value = 'save'
  setNotice()
  try {
    const data = { layout: form.value, revision: selected.value.revision }
    const result = id < 0 ? await request.post(endpoint.value, data) : await request.put(`${endpoint.value}/${id}`, data)
    storeResponse(id, result.template)
    setNotice('草稿已保存')
  } catch (error) {
    await apiError(error, '保存草稿失败')
  } finally {
    pending.value = ''
  }
}

const publish = async () => {
  if (!can('publish')) return
  if (busy.value || !canPublish.value) return
  const id = activeId.value
  pending.value = 'publish'
  setNotice()
  try {
    const result = await request.post(`${endpoint.value}/${id}/publish`, { revision: selected.value.revision })
    storeResponse(id, result.template)
    setNotice(`${currentCategory.value?.label || '模板'} V${result.template.version} 已发布`)
  } catch (error) {
    await apiError(error, '发布模板失败')
  } finally {
    pending.value = ''
  }
}

const downloadPreview = async () => {
  if (!can('preview')) return
  if (busy.value) return
  pending.value = 'preview'
  setNotice()
  try {
    const blob = scope.value === 'logistics'
      ? await request.post(`${endpoint.value}/preview`, { layout: form.value, builtin: activeId.value === 0 }, { responseType: 'blob' })
      : createExportTemplatePreview({ layout: form.value, fields: categoryFields.value, metadataFields: categoryMetadataFields.value, example: example.value })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${(form.value.title || currentCategory.value?.label || '导出模板').replace(/[\\/:*?"<>|]/g, '_')}-模板预览.xlsx`
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch (error) {
    await apiError(error, '下载预览失败')
  } finally {
    pending.value = ''
  }
}

const numberHint = value => String(Number(value.toFixed(2)))
const setOption = (object, key, value) => {
  if (value === '') delete object[key]
  else object[key] = value
}
const setNumber = (object, key, event) => {
  // :value.attr 保留当前输入，预览只读取已通过校验的值。
  const input = event.target
  if (input.value === '' && !input.validity.badInput) delete object[key]
  else if (input.validity.valid) object[key] = input.valueAsNumber
}
const toggleColumn = key => {
  const columns = ensureColumnLayout()
  const index = columns.findIndex(column => column.key === key)
  if (index >= 0) {
    if (visibleColumnCount.value <= 1) return
    columns.splice(index, 1)
  } else {
    const id = uniqueColumnId(key, columns)
    columns.push({ id, key })
  }
  syncColumnSettings()
}
const removePreviewColumn = key => {
  if (!columnEditing.value) return
  const columns = ensureColumnLayout()
  const index = columns.findIndex(column => column.id === key)
  if (index < 0 || columns.length <= 1) return
  if (columns[index].key && visibleColumnCount.value <= 1) return
  const [removed] = columns.splice(index, 1)
  if (!removed.key) delete form.value.widths[removed.id]
  syncColumnSettings()
}
const addBlankColumnAfter = key => {
  if (!columnEditing.value) return
  const columns = ensureColumnLayout()
  if (columns.length >= 64) return
  const index = columns.findIndex(column => column.id === key)
  if (index < 0) return
  const previous = columns[index]
  const id = newBlankColumnId()
  form.value.widths[id] = form.value.widths[previous.id] ?? form.value.widths[previous.key] ?? example.value.widths[previous.key] ?? 14
  columns.splice(index + 1, 0, { id, key: null })
  syncColumnSettings()
}
const applyColumnOrder = (order, hidden) => {
  form.value.columnOrder = order
  form.value.hiddenKeys = hidden
  const columns = ensureColumnLayout()
  const nextKeys = order.filter(key => !hidden.includes(key))
  let nextIndex = 0
  const nextColumns = []
  for (const column of columns) {
    if (column.key) {
      const key = nextKeys[nextIndex++]
      if (key) nextColumns.push({ ...column, key })
    } else {
      nextColumns.push(column)
    }
  }
  while (nextIndex < nextKeys.length) {
    const key = nextKeys[nextIndex++]
    nextColumns.push({ id: uniqueColumnId(key, nextColumns), key })
  }
  form.value.columnLayout = nextColumns
  syncColumnSettings()
}

const startColumnDrag = (key, event) => binding.startDrag('column', key, event)
const startMetadataDrag = (key, event) => binding.startDrag('metadata', key, event)

function bindField(type, key, target, field) {
  if (!bindingActive.value) return
  if (type === 'metadata') {
    form.value.metadata[key] = target
    return
  }
  const columns = ensureColumnLayout()
  const targetIndex = columns.findIndex(column => column.id === target.columnId)
  if (targetIndex < 0) return
  if (field?.sourceId) {
    const sourceIndex = columns.findIndex(column => column.id === field.sourceId)
    if (sourceIndex < 0 || sourceIndex === targetIndex) return
    const [column] = columns.splice(sourceIndex, 1)
    const nextTargetIndex = columns.findIndex(item => item.id === target.columnId)
    columns.splice(nextTargetIndex + Number(target.after), 0, column)
    syncColumnSettings()
    return
  }
  if (!key) return
  const sourceIndex = columns.findIndex(column => column.key === key)
  if (sourceIndex === targetIndex) return
  const targetKey = columns[targetIndex].key
  columns[targetIndex].key = key
  if (sourceIndex >= 0) columns[sourceIndex].key = targetKey
  syncColumnSettings()
}

onMounted(load)
</script>

<style scoped>
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.export-templates-page {
  --studio-border: #dce5ed;
  --studio-muted: #586b80;
  --studio-soft: #f1f5f8;
  --studio-accent: #08745a;
  --studio-tint: #e9f8f3;

  display: flex;
  flex-direction: column;
  box-sizing: border-box;
  height: 100%;
  min-height: 0;
  overflow: hidden;
  container-type: inline-size;
  border: 1px solid var(--studio-border);
  border-radius: 10px;
  background: #fff;
  color: #172638;
  font-size: 13px;
}

.studio-toolbar {
  display: flex;
  flex: 0 0 58px;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 0 14px;
  border-bottom: 1px solid var(--studio-border);
}

.template-controls, .toolbar-actions, .template-picker, .button {
  display: flex;
  align-items: center;
  gap: 6px;
}

.category-picker {
  position: relative;
  display: flex;
  flex: none;
  max-width: 125px;
  height: 36px;
  align-items: center;
  gap: 6px;
  padding: 0 9px;
  border: 1px solid var(--studio-border);
  border-radius: 8px;
  background: #fff;
  color: #354960;
  font-size: 12px;
  font-weight: 600;
}

.category-picker span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.category-picker svg { flex: none; width: 14px; height: 14px; }
.category-picker:hover { background: var(--studio-soft); }
.category-picker:focus-within { outline: 2px solid var(--studio-accent); outline-offset: 2px; }
.category-picker select { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: pointer; }

.template-controls {
  flex: 1;
  min-width: 0;
  gap: 8px;
}

.template-picker {
  position: relative;
  min-width: 0;
  max-width: 280px;
  height: 36px;
  padding: 0 9px;
  border: 1px solid var(--studio-border);
  border-radius: 8px;
  background: #fff;
}

.template-picker:hover, .button:not(:disabled):hover { background: var(--studio-soft); }
.template-picker:focus-within { outline: 2px solid var(--studio-accent); outline-offset: 2px; }
.template-picker select {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  font: inherit;
  opacity: 0;
  cursor: pointer;
}

.template-picker select:disabled { cursor: default; }
.template-picker svg, .button svg { flex: none; width: 15px; height: 15px; }
.template-icon { color: var(--studio-accent); }
.template-name, .draft-status, .preview-hint {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.template-name { font-weight: 600; }
.draft-status { flex: 1; color: var(--studio-muted); font-size: 12px; }
.template-badge {
  flex: none;
  padding: 2px 5px;
  border-radius: 4px;
  background: var(--studio-soft);
  color: var(--studio-muted);
  font-size: 11px;
  font-weight: 600;
}

.template-badge.published { background: var(--studio-tint); color: var(--studio-accent); }
.template-badge.unsaved { background: #fff3d7; color: #8d5207; }
.toolbar-actions { flex: none; }
.button {
  justify-content: center;
  min-height: 32px;
  padding: 0 9px;
  border: 1px solid var(--studio-border);
  border-radius: 7px;
  background: #fff;
  color: #354960;
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
}

.button.primary { border-color: #087b60; background: #087b60; color: #fff; }
.button.primary:not(:disabled):hover { background: #06694f; }
.button.ghost { border-color: transparent; background: transparent; }
.button:disabled, .segmented-control button:disabled { opacity: .52; cursor: default; }
.new-template { flex: none; width: 34px; min-height: 34px; padding: 0; color: var(--studio-accent); }
.export-templates-page :focus-visible { outline: 2px solid var(--studio-accent); outline-offset: 2px; }

.status-panel, .notice { padding: 10px 14px; }
.status-panel { display: flex; align-items: center; gap: 10px; }
.notice { background: var(--studio-tint); color: var(--studio-accent); overflow-wrap: anywhere; }
.notice.error { background: #fff1ee; color: #9c2f21; }

.workspace {
  display: grid;
  flex: 1;
  min-height: 0;
  grid-template-columns: minmax(0, 1fr) clamp(320px, 36%, 380px);
  grid-template-rows: minmax(0, 1fr);
}

.preview-pane, .inspector, .editor {
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  overflow: hidden;
}

.preview-pane {
  position: relative;
  background: #edf2f6 radial-gradient(#ccd8e3 1px, transparent 1px) 0 0 / 18px 18px;
}

.preview-caption {
  display: flex;
  flex: none;
  align-items: center;
  gap: 10px;
  padding: 12px 16px 0;
  color: var(--studio-muted);
  font-size: 12px;
}

.preview-caption h2 { flex: none; color: #263d54; font-size: 13px; }
.preview-column-count { flex: none; margin-left: auto; font-variant-numeric: tabular-nums; }
.preview-tools {
  position: absolute;
  bottom: 14px;
  left: 50%;
  z-index: 1;
  display: flex;
  width: max-content;
  max-width: calc(100% - 16px);
  align-items: center;
  gap: 5px;
  padding: 4px;
  transform: translateX(-50%);
  border: 1px solid var(--studio-border);
  border-radius: 999px;
  background: #ffffffeb;
  box-shadow: 0 4px 16px #24395116;
  backdrop-filter: blur(8px);
}

.segmented-control {
  display: flex;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--studio-border);
  border-radius: 8px;
  background: var(--studio-soft);
}

.segmented-control button {
  flex: 1;
  min-width: 0;
  min-height: 26px;
  padding: 0 7px;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: var(--studio-muted);
  font: inherit;
  font-size: 12px;
  white-space: nowrap;
  cursor: pointer;
}

.segmented-control button:hover:not(:disabled) { color: #253b52; }
.segmented-control button[aria-selected="true"], .segmented-control button[aria-pressed="true"] {
  background: #fff;
  box-shadow: 0 1px 3px #253b5218;
  color: var(--studio-accent);
  font-weight: 600;
}

.preview-scale, .preview-scale button, .margin-toggle { border-radius: 999px; }
.preview-scale { border: 0; }
.margin-toggle[aria-pressed="true"] { color: var(--studio-accent); }

.inspector { border-left: 1px solid var(--studio-border); }
.readonly-banner {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 7px 14px;
  border-bottom: 1px solid var(--studio-border);
  background: var(--studio-tint);
  color: var(--studio-accent);
  font-weight: 600;
}

.readonly-banner .button { min-height: 28px; color: var(--studio-accent); }
.inspector-tab-bar { flex: none; padding: 10px 12px; border-bottom: 1px solid var(--studio-border); }
.inspector-tab-bar button { min-height: 30px; }
.editor, .inspector-panel { flex: 1; }
.inspector-panel {
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: #c4d0dc transparent;
  padding: 16px;
}

.inspector-panel:focus-visible { outline-offset: -2px; }
.inspector-fields { min-width: 0; padding: 0; border: 0; }
.inspector h3 { margin: 0; font-size: 13px; font-weight: 650; }
.inspector p { color: var(--studio-muted); font-size: 12px; }
.settings-section + .settings-section { margin-top: 16px; padding-top: 16px; border-top: 1px solid var(--studio-border); }
.settings-heading, .property-row, .checks label, .column-width {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.settings-heading p { margin-top: 3px; }
.property-row, .checks label { margin-top: 8px; }
.checks input { width: 16px; height: 16px; accent-color: var(--studio-accent); }
.fields, .style-fields, .column-list { display: grid; gap: 10px; }
.two-columns { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.fields label, .field { display: grid; min-width: 0; gap: 5px; }

.inspector input:not([type="checkbox"]), .inspector select {
  width: 100%;
  min-width: 0;
  height: 33px;
  padding: 0 8px;
  border: 1px solid var(--studio-border);
  border-radius: 6px;
  background: #fff;
  color: inherit;
  font: inherit;
}

.inspector input::placeholder { color: var(--studio-muted); }
.inspector input:disabled, .inspector select:disabled { background: var(--studio-soft); }
.margin-grid {
  align-items: center;
  grid-template-areas: ". top ." "left paper right" ". bottom .";
  grid-template-columns: repeat(3, minmax(0, 72px));
  justify-content: center;
  margin-top: 10px;
  padding: 10px;
  border: 1px solid var(--studio-border);
  border-radius: 8px;
  background: var(--studio-soft);
  text-align: center;
}

.margin-grid input { text-align: center; }
.margin-page {
  grid-area: paper;
  height: 46px;
  padding: 6px;
  border: 1px solid #c4d0dc;
  border-radius: 2px;
  background: #fff;
}

.margin-page::before { display: block; height: 100%; border: 1px dashed #71a5f1; content: ''; }
.binding-settings { display: grid; gap: 7px; margin-top: 12px; padding: 10px 0 12px; border-bottom: 1px solid var(--studio-border); }
.binding-settings h3:not(:first-child) { margin-top: 4px; }
.column-list { gap: 6px; margin-top: 12px; }
.column-row {
  display: grid;
  grid-template-columns: 28px minmax(0, 1fr) auto;
  align-items: center;
  gap: 7px;
  min-height: 42px;
  padding: 4px 8px;
  border: 1px solid var(--studio-border);
  border-radius: 7px;
}

.column-row.is-hidden { background: var(--studio-soft); color: var(--studio-muted); }
.blank-column-mark { width: 28px; color: var(--studio-muted); text-align: center; }
.column-visibility { width: 28px; min-height: 28px; padding: 0; }
.column-visibility[aria-pressed="true"] { color: var(--studio-accent); }
.column-width span { color: var(--studio-muted); font-size: 12px; white-space: nowrap; }
.column-width input[type="number"] { width: 65px; height: 29px; text-align: right; }
.style-fields { gap: 12px; margin-top: 12px; }

@container (max-width: 940px) {
  .draft-status { display: none; }
}

@container (max-width: 680px) {
  .studio-toolbar { gap: 6px; padding: 0 8px; }
  .template-controls, .toolbar-actions { gap: 4px; }
  .toolbar-actions .button { width: 32px; padding: 0; }
  .toolbar-actions .button span { display: none; }
  .workspace { grid-template-columns: minmax(0, 1fr); grid-template-rows: minmax(0, 2fr) minmax(0, 3fr); }
  .inspector { border-top: 1px solid var(--studio-border); border-left: 0; }
}

@container (max-width: 390px) {
  .template-picker { padding: 0 5px; }
  .category-picker { max-width: 90px; padding: 0 5px; }
  .template-picker .template-icon, .preview-hint { display: none; }
  .new-template, .toolbar-actions .button { width: 30px; }
}

@container (max-width: 340px) {
  .template-badge { display: none; }
}
</style>
