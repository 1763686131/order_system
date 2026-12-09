<template>
  <div class="export-templates-page">
    <header class="page-header">
      <div class="heading">
        <span class="heading-icon"><Sheet aria-hidden="true" /></span>
        <div>
          <h1>Excel 导出模板</h1>
          <p>设置物流运费记录单的排版。发布后可在物流列表的导出设置中选用。</p>
        </div>
      </div>
      <button type="button" class="button primary" :disabled="loading || busy || !builtin" @click="newTemplate(builtin)">
        <Plus aria-hidden="true" /> 新建模板
      </button>
    </header>

    <div v-if="loading" class="card status-panel" role="status">正在加载模板…</div>
    <div v-else-if="!builtin" class="card status-panel" role="alert">
      {{ notice.text }}
      <button type="button" class="button" @click="load">重新加载</button>
    </div>

    <div v-else class="workspace">
      <aside class="card template-list" aria-label="物流模板列表">
        <h2>物流模板</h2>
        <button
          type="button"
          class="template-item"
          :class="{ selected: activeId === 0 }"
          :aria-pressed="activeId === 0"
          :disabled="busy"
          @click="selectTemplate(0)"
        >
          <FileSpreadsheet aria-hidden="true" />
          <span class="template-name">{{ builtin.name }}</span>
          <span class="badge">内置</span>
        </button>
        <button
          v-for="entry in templates"
          :key="entry.id"
          type="button"
          class="template-item"
          :class="{ selected: activeId === entry.id }"
          :aria-pressed="activeId === entry.id"
          :disabled="busy"
          @click="selectTemplate(entry.id)"
        >
          <FileSpreadsheet aria-hidden="true" />
          <span class="template-name" :title="drafts[entry.id]?.name || entry.layout.name">{{ drafts[entry.id]?.name || entry.layout.name || '未命名模板' }}</span>
          <span class="badge" :class="{ published: entry.version }">
            {{ entry.version ? `V${entry.version}` : entry.id < 0 ? '未保存' : '草稿' }}
          </span>
        </button>
      </aside>

      <div class="template-content">
        <section class="card template-header">
          <div class="template-heading">
            <h2>{{ form.name || '未命名模板' }}</h2>
            <p v-if="!activeId">从系统模板复制后，可调整工作表布局。</p>
            <p v-else>{{ draftStatus }}</p>
          </div>
          <div class="template-actions" aria-label="模板操作">
            <button type="button" class="button" :disabled="busy" @click="newTemplate(form, true)">
              <Copy aria-hidden="true" /> 复制模板
            </button>
            <button type="button" class="button" :disabled="busy" @click="downloadPreview">
              <Download aria-hidden="true" /> {{ pending === 'preview' ? '正在生成…' : '下载预览' }}
            </button>
            <button v-if="activeId" type="button" class="button" :disabled="busy || !dirty" @click="saveDraft">
              <Save aria-hidden="true" /> {{ pending === 'save' ? '正在保存…' : '保存草稿' }}
            </button>
            <button v-if="activeId" type="button" class="button primary" :disabled="busy || !canPublish" @click="publish">
              <Check aria-hidden="true" /> {{ pending === 'publish' ? '正在发布…' : '发布模板' }}
            </button>
          </div>
          <p v-if="notice.text" class="notice" :class="{ error: notice.error }" :role="notice.error ? 'alert' : 'status'">
            {{ notice.text }}
          </p>
        </section>

        <section class="card panel" aria-labelledby="export-preview-title">
          <div class="section-header">
            <div>
              <h2 id="export-preview-title">工作表预览</h2>
              <p>示例含销售发货单、独立物流单及附加费明细。下载可在 Excel 中核对打印效果。</p>
            </div>
            <div class="preview-scale" role="group" aria-label="预览缩放">
              <button type="button" :aria-pressed="fitPreview" @click="fitPreview = true">适应宽度</button>
              <button type="button" :aria-pressed="!fitPreview" @click="fitPreview = false">实际大小</button>
            </div>
          </div>
          <LogisticsExportPreview :layout="form" :example="example" :builtin="activeId === 0" :fit="fitPreview" />
        </section>

        <form v-if="activeId" ref="editorForm" class="editor" @submit.prevent="saveDraft">
          <fieldset class="editor-fields" :disabled="busy">
            <section class="card panel">
              <div class="section-header">
                <div><h2>标题与单据信息</h2></div>
                <button v-if="dirty" type="button" class="text-button" @click="discardChanges">
                  {{ activeId < 0 ? '取消新建' : '还原到已保存草稿' }}
                </button>
              </div>
              <div class="fields two-columns">
                <label>模板名称<input ref="nameInput" v-model="form.name" type="text" placeholder="输入模板名称" maxlength="60" required /></label>
                <label>表格标题<input v-model="form.title" type="text" placeholder="运费记录单" maxlength="100" /></label>
              </div>
              <div class="fields metadata-fields">
                <label v-for="field in metadataFields" :key="field.key">
                  {{ field.label }}
                  <select v-model="form.metadata[field.key]">
                    <option value="left">信息行左侧</option>
                    <option value="right">信息行右侧</option>
                    <option value="hidden">隐藏</option>
                  </select>
                </label>
              </div>
              <div class="checks">
                <label><input v-model="form.mergeTitle" type="checkbox" />合并标题所在行</label>
                <label><input v-model="form.mergeOrderCells" type="checkbox" />合并同单附加费行的公共字段</label>
              </div>
            </section>

            <section class="card panel">
              <div class="section-header">
                <div><h2>导出字段与列宽</h2><p>列宽留空时沿用系统模板。</p></div>
                <button type="button" class="button" @click="orderDialog = true"><ListFilter aria-hidden="true" /> 字段顺序与显隐</button>
              </div>
              <div class="fields column-widths">
                <label v-for="column in orderedColumns" :key="column.key">
                  <span>{{ column.label }} <small v-if="form.hiddenKeys.includes(column.key)">隐藏</small></span>
                  <input
                    type="number" min="5" max="100" step="any"
                    :value="form.widths[column.key]"
                    :placeholder="numberHint(example.widths[column.key])"
                    @input="setNumber(form.widths, column.key, $event)"
                  />
                </label>
              </div>
            </section>

            <section class="card panel">
              <div class="section-header">
                <div><h2>单元格样式</h2><p>行高和字号使用 pt。留空时沿用系统模板。</p></div>
              </div>
              <div class="style-scroll">
                <table class="style-grid">
                  <thead><tr><th scope="col">区域</th><th scope="col">行高</th><th scope="col">字体</th><th scope="col">字号</th><th scope="col">字重</th><th scope="col">对齐</th><th scope="col">边框</th></tr></thead>
                  <tbody>
                    <tr v-for="region in regions" :key="region.key">
                      <th scope="row">{{ region.label }}</th>
                      <td><input type="number" min="12" max="120" step="any" :aria-label="`${region.label}行高`" :value="form.heights[region.key]" :placeholder="numberHint(example.heights[region.key])" @input="setNumber(form.heights, region.key, $event)" /></td>
                      <td><select :aria-label="`${region.label}字体`" :value="form.styles[region.key].font || ''" @change="setOption(form.styles[region.key], 'font', $event.target.value)">
                        <option value="">沿用原样</option><option value="Microsoft YaHei">微软雅黑</option><option value="SimSun">宋体</option><option value="SimHei">黑体</option><option value="Arial">Arial</option>
                      </select></td>
                      <td><input type="number" min="8" max="48" step="any" :aria-label="`${region.label}字号`" :value="form.styles[region.key].size" placeholder="沿用" @input="setNumber(form.styles[region.key], 'size', $event)" /></td>
                      <td><select :aria-label="`${region.label}字重`" :value="form.styles[region.key].bold?.toString() ?? ''" @change="setBold(form.styles[region.key], $event.target.value)">
                        <option value="">沿用原样</option><option value="true">加粗</option><option value="false">常规</option>
                      </select></td>
                      <td><select :aria-label="`${region.label}对齐`" :value="form.styles[region.key].align || ''" @change="setOption(form.styles[region.key], 'align', $event.target.value)">
                        <option value="">沿用原样</option><option value="left">左对齐</option><option value="center">居中</option><option value="right">右对齐</option>
                      </select></td>
                      <td><select :aria-label="`${region.label}边框`" :value="form.styles[region.key].border || ''" @change="setOption(form.styles[region.key], 'border', $event.target.value)">
                        <option value="">沿用原样</option><option value="thin">细实线</option><option value="none">无边框</option>
                      </select></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </section>

            <section class="card panel">
              <div class="section-header"><div><h2>打印页边距</h2><p>单位为毫米，留空时沿用系统模板。</p></div></div>
              <div class="fields margin-fields">
                <label v-for="edge in edges" :key="edge.key">
                  {{ edge.label }}
                  <input type="number" min="0" max="55" step="any" :value="form.margins[edge.key]" :placeholder="numberHint(example.margins[edge.key])" @input="setNumber(form.margins, edge.key, $event)" />
                </label>
              </div>
            </section>
          </fieldset>
        </form>
      </div>
    </div>

    <TableColumnOrderDialog
      v-if="form && activeId"
      v-model:visible="orderDialog"
      title="模板字段顺序与显隐"
      :columns="orderedColumns"
      :default-columns="LOGISTICS_EXPORT_COLUMNS"
      :hidden-keys="form.hiddenKeys"
      @apply="applyColumnOrder"
    />
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref } from 'vue'
import { Check, Copy, Download, FileSpreadsheet, ListFilter, Plus, Save, Sheet } from '@lucide/vue'
import request from '@/api/request'
import LogisticsExportPreview from '@/components/admin/LogisticsExportPreview.vue'
import TableColumnOrderDialog from '@/components/common/TableColumnOrderDialog.vue'
import { normalizeColumnOrder } from '@/composables/useTableColumnOrder'
import { LOGISTICS_EXPORT_COLUMNS } from '@/utils/logisticsExport'

const endpoint = '/export-templates/logistics'
const metadataFields = [
  { key: 'author', label: '制单人' },
  { key: 'dateRange', label: '日期范围' },
  { key: 'count', label: '单据总数' }
]
const regions = [
  { key: 'title', label: '标题' },
  { key: 'info', label: '信息行' },
  { key: 'header', label: '表头' },
  { key: 'body', label: '明细' }
]
const edges = [
  { key: 'top', label: '上边距' }, { key: 'right', label: '右边距' },
  { key: 'bottom', label: '下边距' }, { key: 'left', label: '左边距' }
]

const templates = ref([])
const builtin = ref(null)
const example = ref(null)
const activeId = ref(0)
const drafts = ref({})
const loading = ref(true)
const pending = ref('')
const busy = computed(() => Boolean(pending.value))
const notice = ref({ text: '', error: false })
const fitPreview = ref(true)
const orderDialog = ref(false)
const editorForm = ref(null)
const nameInput = ref(null)
let localId = 0

const selected = computed(() => templates.value.find(template => template.id === activeId.value))
const form = computed(() => activeId.value ? drafts.value[activeId.value] : builtin.value)
const orderedColumns = computed(() => normalizeColumnOrder(LOGISTICS_EXPORT_COLUMNS, form.value?.columnOrder))
const dirty = computed(() => activeId.value < 0 || Boolean(selected.value &&
  JSON.stringify(form.value) !== JSON.stringify(selected.value.layout)))
const canPublish = computed(() => activeId.value > 0 && !dirty.value && selected.value?.hasUnpublishedChanges)
const draftStatus = computed(() => {
  if (dirty.value) return '有未保存的修改，保存草稿后可发布。'
  if (!selected.value?.version) return '草稿已保存，发布后可用于导出。'
  return selected.value.hasUnpublishedChanges
    ? `已有 V${selected.value.version} 使用中，草稿尚未发布。`
    : `已发布 V${selected.value.version}`
})

const clone = value => JSON.parse(JSON.stringify(value))
const setNotice = (text = '', error = false) => { notice.value = { text, error } }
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

const load = async () => {
  loading.value = true
  setNotice()
  try {
    const result = await request.get(endpoint)
    templates.value = result.templates
    builtin.value = result.builtin
    example.value = result.example
  } catch (error) {
    await apiError(error, '加载物流模板失败')
  } finally {
    loading.value = false
  }
}

const selectTemplate = id => {
  activeId.value = id
  if (id && !drafts.value[id]) drafts.value[id] = clone(selected.value.layout)
  setNotice()
}

const newTemplate = async (source, copy = false) => {
  const layout = clone(source)
  layout.name = copy ? `${(source.name || '未命名模板').slice(0, 57)} 副本` : ''
  const id = --localId
  templates.value.unshift({ id, layout, version: 0 })
  selectTemplate(id)
  await nextTick()
  nameInput.value?.focus()
  nameInput.value?.select()
}

const discardChanges = () => {
  const id = activeId.value
  delete drafts.value[id]
  if (id < 0) {
    templates.value = templates.value.filter(template => template.id !== id)
    selectTemplate(0)
  } else {
    selectTemplate(id)
  }
}

const storeResponse = (id, template) => {
  const index = templates.value.findIndex(entry => entry.id === id)
  templates.value.splice(index, 1, template)
  delete drafts.value[id]
  selectTemplate(template.id)
}

const saveDraft = async () => {
  if (busy.value || !dirty.value || !editorForm.value?.reportValidity()) return
  const id = activeId.value
  const name = form.value.name.trim()
  if (!name || name === builtin.value.name) {
    setNotice('请填写自定义模板名称', true)
    nameInput.value?.focus()
    return
  }

  pending.value = 'save'
  setNotice()
  try {
    const data = { layout: form.value, revision: selected.value.revision }
    const result = id < 0 ? await request.post(endpoint, data) : await request.put(`${endpoint}/${id}`, data)
    storeResponse(id, result.template)
    setNotice('草稿已保存')
  } catch (error) {
    await apiError(error, '保存草稿失败')
  } finally {
    pending.value = ''
  }
}

const publish = async () => {
  if (busy.value || !canPublish.value) return
  const id = activeId.value
  pending.value = 'publish'
  setNotice()
  try {
    const result = await request.post(`${endpoint}/${id}/publish`, { revision: selected.value.revision })
    storeResponse(id, result.template)
    setNotice(`V${result.template.version} 已发布，可在物流导出设置中选用`)
  } catch (error) {
    await apiError(error, '发布模板失败')
  } finally {
    pending.value = ''
  }
}

const downloadPreview = async () => {
  if (busy.value) return
  pending.value = 'preview'
  setNotice()
  try {
    const blob = await request.post(`${endpoint}/preview`, { layout: form.value, builtin: activeId.value === 0 }, { responseType: 'blob' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = '运费记录单-模板预览.xlsx'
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
  const input = event.target
  if (input.value === '' && !input.validity.badInput) delete object[key]
  else if (input.validity.valid) object[key] = input.valueAsNumber
}
const setBold = (style, value) => setOption(style, 'bold', value === '' ? '' : value === 'true')
const applyColumnOrder = (order, hidden) => {
  form.value.columnOrder = order
  form.value.hiddenKeys = hidden
}

onMounted(load)
</script>

<style scoped>
.export-templates-page {
  display: grid;
  gap: 14px;
  color: #182638;
  font-size: 14px;
}

.page-header, .card {
  min-width: 0;
  padding: 16px;
  border: 1px solid #d9e3ec;
  border-radius: 8px;
  background: #fff;
}

.page-header, .template-header, .section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
}

.heading, .template-actions, .button, .checks, .status-panel {
  display: flex;
  align-items: center;
  gap: 8px;
}

.heading { gap: 12px; }
.heading-icon {
  display: grid;
  flex: 0 0 42px;
  width: 42px;
  height: 42px;
  place-items: center;
  border-radius: 8px;
  background: #e6f5f0;
  color: #087559;
}

.heading-icon svg { width: 21px; height: 21px; }
.export-templates-page h1, .export-templates-page h2, .export-templates-page p { margin: 0; }
.export-templates-page h1 { font-size: 20px; line-height: 1.4; }
.export-templates-page h2 { font-size: 15px; line-height: 1.45; }
.export-templates-page p { margin-top: 4px; color: #5d7087; font-size: 13px; line-height: 1.45; }
.template-heading { min-width: 0; overflow-wrap: anywhere; }
.template-actions, .checks { flex-wrap: wrap; }
.template-actions { min-width: 0; justify-content: flex-end; }

.button, .text-button, .template-item {
  font: inherit;
  cursor: pointer;
}

.button {
  min-height: 36px;
  padding: 0 11px;
  border: 1px solid #cedae6;
  border-radius: 6px;
  background: #fff;
  color: #30465d;
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
}

.button svg, .template-item svg { flex: none; width: 15px; height: 15px; }
.button:not(:disabled):hover { background: #f0f5f8; }
.button.primary { border-color: #087b60; background: #087b60; color: #fff; }
.button.primary:not(:disabled):hover { background: #06694f; }
.button:disabled, .template-item:disabled { opacity: .54; cursor: default; }
.text-button { padding: 4px 0; border: 0; background: none; color: #087559; font-size: 13px; }
.text-button:hover { text-decoration: underline; }

.workspace { display: grid; grid-template-columns: minmax(190px, 224px) minmax(0, 1fr); gap: 14px; align-items: start; }
.template-list { display: grid; gap: 5px; padding: 12px; }
.template-list h2 { padding: 2px 7px 7px; }
.template-item {
  display: grid;
  grid-template-columns: 16px minmax(0, 1fr) auto;
  align-items: center;
  gap: 7px;
  padding: 8px;
  min-height: 38px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: transparent;
  color: #3d536c;
  font-size: 13px;
  text-align: left;
}

.template-item:not(:disabled):hover { background: #f1f5f8; }
.template-item.selected, .template-item.selected:not(:disabled):hover { border-color: #bfe3d6; background: #ecf8f3; color: #066a52; }
.template-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.badge { padding: 2px 5px; border-radius: 4px; background: #eef3f7; color: #536981; font-size: 11px; line-height: 1.4; }
.badge.published { background: #dbf2e9; color: #08634d; }
.template-content, .editor-fields { display: grid; min-width: 0; gap: 14px; }
.editor-fields { margin: 0; padding: 0; border: 0; }
.panel { display: grid; gap: 12px; }
.notice { flex: 1 0 100%; padding: 8px 10px; border-radius: 5px; background: #eaf7f0; color: #09694e !important; }
.notice.error { background: #fff1ee; color: #9c2f21 !important; }
.preview-scale { display: inline-flex; padding: 3px; gap: 2px; border-radius: 6px; background: #edf2f6; }
.preview-scale button {
  min-height: 26px;
  padding: 0 8px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: #4f657b;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.preview-scale button[aria-pressed="true"] { background: #fff; color: #087559; }

.fields { display: grid; gap: 10px; }
.two-columns { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.metadata-fields { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.column-widths, .margin-fields { grid-template-columns: repeat(auto-fit, minmax(118px, 1fr)); }
.fields label { display: grid; min-width: 0; gap: 5px; color: #3c5168; font-size: 13px; }
.fields small { margin-left: 4px; color: #667a90; font-size: 11px; }
.checks { gap: 12px 18px; }
.checks label { display: inline-flex; align-items: center; gap: 6px; font-size: 13px; }
.checks input { width: 16px; height: 16px; accent-color: #087b60; }

.fields input, .fields select, .style-grid input, .style-grid select {
  width: 100%;
  min-width: 0;
  height: 34px;
  padding: 0 7px;
  border: 1px solid #d4dfea;
  border-radius: 5px;
  background: #fff;
  color: #263b51;
  font: inherit;
}

.fields input::placeholder, .style-grid input::placeholder { color: #667a90; }
.export-templates-page :focus-visible { outline: 2px solid #0c8c6c; outline-offset: 2px; }
.style-scroll { overflow-x: auto; }
.style-grid { width: 100%; min-width: 570px; border-collapse: collapse; font-size: 13px; }
.style-grid td, .style-grid th { padding: 6px; border-bottom: 1px solid #e3ebf2; text-align: left; }
.style-grid thead { background: #f4f7fa; color: #485f77; }
.style-grid th { font-weight: 600; white-space: nowrap; }

@media (max-width: 1000px) {
  .workspace { grid-template-columns: 1fr; }
  .template-list { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }
  .template-list h2 { grid-column: 1 / -1; }
}

@media (max-width: 600px) {
  .page-header, .card { padding: 12px; }
  .heading { align-items: flex-start; }
  .template-actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); width: 100%; }
  .template-actions .button { justify-content: center; }
  .metadata-fields { grid-template-columns: repeat(auto-fit, minmax(105px, 1fr)); }
}
</style>
