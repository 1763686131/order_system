<template>
  <div class="print-template-page">
    <section class="template-workbench" aria-label="打印模板工作台">
      <header class="workbench-toolbar">
        <div class="category-filter segmented-group" role="group" aria-label="业务类型筛选">
          <button
            v-for="category in categories"
            :key="category.value"
            type="button"
            :aria-pressed="businessType === category.value"
            @click="businessType = category.value"
          >
            <span v-if="category.value" class="type-dot" :class="`type-${category.value}`"></span>
            {{ category.label }}
            <span class="category-count">{{ categoryCounts.get(category.value) || 0 }}</span>
          </button>
        </div>
        <div class="toolbar-actions">
          <div class="template-search">
            <Search :size="15" aria-hidden="true" />
            <input
              ref="searchInput"
              v-model="keyword"
              type="search"
              aria-label="搜索模板名称"
              placeholder="搜索模板名称…"
            />
            <button v-if="keyword" type="button" aria-label="清除搜索" @click="clearSearch">
              <X :size="14" aria-hidden="true" />
            </button>
          </div>
          <label class="disabled-filter">
            显示停用
            <span class="template-switch">
              <input v-model="showDisabled" type="checkbox" role="switch" />
              <span aria-hidden="true"></span>
            </span>
          </label>
          <div class="view-switch segmented-group" role="group" aria-label="视图切换">
            <button
              type="button"
              :aria-pressed="view === 'table'"
              aria-label="列表视图"
              title="列表视图"
              @click="view = 'table'"
            ><List :size="15" aria-hidden="true" /></button>
            <button
              type="button"
              :aria-pressed="view === 'cards'"
              aria-label="缩略图视图"
              title="缩略图视图"
              @click="view = 'cards'"
            ><LayoutGrid :size="15" aria-hidden="true" /></button>
          </div>
          <button
            type="button"
            class="button icon-button"
            aria-label="刷新列表"
            title="刷新列表"
            :disabled="loading || Boolean(pendingAction)"
            @click="handleRefresh"
          ><RefreshCw :size="15" :class="{ spinning: loading }" aria-hidden="true" /></button>
          <button v-if="can('create')" type="button" class="button primary-button" :disabled="loading || Boolean(pendingAction)" @click="openCreateDialog">
            <Plus :size="15" aria-hidden="true" />新增模板
          </button>
        </div>
      </header>

      <div v-if="loadError" class="load-error" role="alert">
        <CircleAlert :size="16" aria-hidden="true" />
        <span>{{ loadError }}</span>
      </div>
      <div v-if="loading && !templates.length" class="workbench-state" role="status">
        <LoaderCircle :size="24" class="spinning" aria-hidden="true" />
        <span>正在加载打印模板…</span>
      </div>
      <div v-else-if="!visibleTemplates.length" class="workbench-state">
        <Printer :size="36" aria-hidden="true" />
        <strong>暂无符合条件的打印模板</strong>
        <span>可调整分类、清除搜索或开启「显示停用」。</span>
      </div>
      <div v-else-if="view === 'table'" class="table-scroll">
        <table class="template-table">
          <thead>
            <tr>
              <th scope="col">模板名称</th>
              <th scope="col">业务类型</th>
              <th scope="col">纸张规格</th>
              <th scope="col">默认设置</th>
              <th scope="col" class="status-column">启用状态</th>
              <th scope="col" class="actions-column">相关操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="template in visibleTemplates" :key="template.id" :class="{ 'disabled-template': !template.enabled }">
              <td class="name-column">
                <div class="template-name">
                  <button
                    type="button"
                    class="name-button"
                    :class="{ 'fresh-template-name': isFreshTemplate(template) }"
                    @click="openPreview(template, $event)"
                  >{{ template.name }}</button>
                  <span v-if="template.isDefault" class="default-badge">默认</span>
                  <span v-if="!template.enabled" class="paper-badge">已停用</span>
                </div>
              </td>
              <td>
                <span class="type-badge" :class="`type-${template.businessType}`">
                  <span class="type-dot"></span>{{ businessTypeLabel(template.businessType) }}
                </span>
              </td>
              <td>
                <div class="paper-spec">
                  <File :size="16" aria-hidden="true" />
                  <span class="paper-badge">{{ template.paperType || '自定义' }}</span>
                  <span class="paper-size">{{ paperSizeLabel(template) }}</span>
                </div>
              </td>
              <td>
                <span v-if="template.isDefault" class="default-label"><Star :size="13" aria-hidden="true" />默认模板</span>
                <button v-else-if="can('set_default')" class="button default-button" type="button" :disabled="actionBusy" @click="handleSetDefault(template)">设为默认</button>
              </td>
              <td class="status-column">
                <label class="template-switch" :title="template.enabled ? '停用模板' : '启用模板'">
                  <input
                    type="checkbox"
                    role="switch"
                    :aria-label="`${template.name}启用状态`"
                    :checked="template.enabled"
                    :disabled="actionBusy || !can('edit')"
                    @change="handleToggleEnabled(template, $event)"
                  />
                  <span aria-hidden="true"></span>
                </label>
              </td>
              <td class="actions-column">
                <div class="template-actions">
                  <button v-if="can('edit')" type="button" class="button design-button" :disabled="actionBusy" @click="openDesigner(template, $event)">设计</button>
                  <button type="button" class="button" @click="openPreview(template, $event)">预览</button>
                  <button type="button" class="button icon-button more-button" :aria-label="`${template.name}更多操作`" :aria-expanded="menuTemplate?.id === template.id" :disabled="actionBusy" @click="toggleActions(template, $event)">
                    <Ellipsis :size="16" aria-hidden="true" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-else class="template-cards">
        <article v-for="template in visibleTemplates" :key="template.id" class="template-card" :class="{ 'disabled-template': !template.enabled }">
          <button type="button" class="thumbnail-stage" :aria-label="`预览${template.name}`" @click="openPreview(template, $event)">
            <span class="type-badge" :class="`type-${template.businessType}`"><span class="type-dot"></span>{{ businessTypeLabel(template.businessType) }}</span>
            <span v-if="template.isDefault" class="default-badge"><Star :size="11" aria-hidden="true" />默认</span>
            <iframe
              v-if="thumbnailPreviews[template.id]?.html"
              class="thumbnail-preview-frame"
              :srcdoc="thumbnailPreviews[template.id].html"
              sandbox="allow-same-origin"
              :title="`${template.name}模板缩略图`"
              tabindex="-1"
              aria-hidden="true"
              @load="fitThumbnailFrame"
            ></iframe>
            <span
              v-else
              class="thumbnail-preview-placeholder"
              :class="{ 'thumbnail-preview-error': thumbnailPreviews[template.id]?.state === 'error' }"
              aria-hidden="true"
            >
              {{ thumbnailStateLabel(template) }}
            </span>
          </button>
          <div class="card-content">
            <div class="card-heading">
              <button
                type="button"
                class="name-button"
                :class="{ 'fresh-template-name': isFreshTemplate(template) }"
                @click="openPreview(template, $event)"
              >{{ template.name }}</button>
              <label class="template-switch" :title="template.enabled ? '停用模板' : '启用模板'">
                <input type="checkbox" role="switch" :aria-label="`${template.name}启用状态`" :checked="template.enabled" :disabled="actionBusy || !can('edit')" @change="handleToggleEnabled(template, $event)" />
                <span aria-hidden="true"></span>
              </label>
            </div>
            <div class="paper-spec">
              <span class="paper-badge">{{ template.paperType || '自定义' }}</span>
              <span class="paper-size">{{ paperSizeLabel(template) }}</span>
              <span v-if="!template.enabled" class="paper-badge">已停用</span>
            </div>
            <div class="card-footer">
              <span v-if="template.isDefault" class="default-label">当前默认</span>
              <button v-else-if="can('set_default')" type="button" class="button default-button" :disabled="actionBusy" @click="handleSetDefault(template)">设为默认</button>
              <div class="template-actions">
                <button v-if="can('edit')" type="button" class="button design-button" :disabled="actionBusy" @click="openDesigner(template, $event)">设计</button>
                <button type="button" class="button" @click="openPreview(template, $event)">预览</button>
                <button type="button" class="button icon-button more-button" :aria-label="`${template.name}更多操作`" :aria-expanded="menuTemplate?.id === template.id" :disabled="actionBusy" @click="toggleActions(template, $event)">
                  <Ellipsis :size="16" aria-hidden="true" />
                </button>
              </div>
            </div>
          </div>
        </article>
      </div>
      <footer class="workbench-footer">
        <span aria-live="polite">
          当前显示 <strong>{{ visibleTemplates.length }}</strong> 个模板
          <span v-if="hiddenCount">（已隐藏 {{ hiddenCount }} 个停用模板）</span>
        </span>
        <span>同一业务类型保留一个默认模板</span>
      </footer>
    </section>

    <Teleport to="body">
      <div
        v-if="menuTemplate"
        ref="actionsMenu"
        class="print-template-page actions-menu"
        :style="menuPosition"
        role="group"
        :aria-label="`${menuTemplate.name}更多操作`"
        @keydown.esc.stop.prevent="closeActions()"
        @focusout="handleMenuFocusout"
      >
        <button v-if="can('create')" type="button" @click="handleCopy(menuTemplate)"><Copy :size="15" aria-hidden="true" />复制模板</button>
        <button
          type="button"
          class="delete-action"
          v-if="can('delete')"
          :disabled="menuTemplate.isDefault"
          :title="menuTemplate.isDefault ? '请先设置同类型的其他模板为默认' : undefined"
          @click="openDeleteDialog(menuTemplate)"
        ><Trash2 :size="15" aria-hidden="true" />删除模板</button>
      </div>
      <dialog ref="createDialog" class="print-template-page template-dialog" aria-labelledby="create-template-title">
        <form class="dialog-layout" @submit.prevent="startNewTemplate">
          <header class="dialog-header">
            <h2 id="create-template-title">新增打印模板</h2>
            <button type="button" class="button icon-button" aria-label="关闭新增模板" @click="createDialog.close()"><X :size="16" aria-hidden="true" /></button>
          </header>
          <div class="template-form">
            <label class="full-field">
              模板名称
              <input v-model.trim="newTemplate.name" required autofocus placeholder="例如：销售送货单标准版" />
            </label>
            <label>
              业务类型
              <select v-model="newTemplate.businessType">
                <option v-for="category in printBusinessTypes" :key="category.value" :value="category.value">{{ category.label }}</option>
              </select>
            </label>
            <label>
              纸张规格预设
              <select v-model="newTemplate.paperType" @change="applyPaperPreset">
                <option v-for="preset in printPaperPresets" :key="preset.label" :value="preset.label">
                  {{ preset.label }}（{{ preset.width }} × {{ preset.height }}）
                </option>
                <option value="自定义">自定义尺寸</option>
              </select>
            </label>
            <label>
              纸张宽度（mm）
              <input v-model.number="newTemplate.pageWidth" type="number" min="0.01" step="0.01" required @input="newTemplate.paperType = '自定义'" />
            </label>
            <label>
              纸张高度（mm）
              <input v-model.number="newTemplate.pageHeight" type="number" min="0.01" step="0.01" required @input="newTemplate.paperType = '自定义'" />
            </label>
            <div class="form-options full-field">
              <label><input v-model="newTemplate.enabled" type="checkbox" />启用模板</label>
              <label v-if="can('set_default')"><input v-model="newTemplate.isDefault" type="checkbox" />设为该业务类型的默认模板</label>
            </div>
          </div>
          <footer class="dialog-footer">
            <button type="button" class="button" @click="createDialog.close()">取消</button>
            <button type="submit" class="button primary-button">进入设计器</button>
          </footer>
        </form>
      </dialog>
      <dialog
        ref="deleteDialog"
        class="print-template-page template-dialog"
        aria-labelledby="delete-template-title"
        @cancel="guardDeleteCancel"
        @close="deleteTarget = null"
      >
        <div class="dialog-layout">
          <header class="dialog-header">
            <h2 id="delete-template-title">确认删除模板</h2>
            <button type="button" class="button icon-button" aria-label="关闭删除确认" :disabled="actionBusy" @click="deleteDialog.close()"><X :size="16" aria-hidden="true" /></button>
          </header>
          <div class="delete-content">
            <p>确定删除「{{ deleteTarget?.name }}」吗？</p>
            <p class="delete-warning"><CircleAlert :size="16" aria-hidden="true" />删除后无法恢复。</p>
            <p v-if="deleteError" class="delete-error" role="alert">{{ deleteError }}</p>
          </div>
          <footer class="dialog-footer">
            <button type="button" class="button" autofocus :disabled="actionBusy" @click="deleteDialog.close()">取消</button>
            <button type="button" class="button danger-button" :disabled="actionBusy" @click="handleDelete">
              {{ pendingAction === 'delete' ? '正在删除…' : '确认删除' }}
            </button>
          </footer>
        </div>
      </dialog>
      <Transition name="notice">
        <div v-if="notice" class="print-template-page template-notice" :class="{ 'error-notice': notice.error }" :role="notice.error ? 'alert' : 'status'">
          <CircleAlert v-if="notice.error" :size="16" aria-hidden="true" />
          <CircleCheck v-else :size="16" aria-hidden="true" />
          {{ notice.message }}
        </div>
      </Transition>
    </Teleport>

    <OrderPrintPreview
      :visible="Boolean(previewTemplate)"
      :template="previewTemplate"
      :variables="previewVariables"
      preview-label="模板测试数据预览"
      :template-workbench="can('edit')"
      @design="openDesigner(previewTemplate)"
      @close="closePreview"
    />
    <PrintDesignerEditor
      :visible="Boolean(designerTemplate)"
      :template="designerTemplate"
      :templates="templates"
      :saving="pendingAction === 'save'"
      @save="handleDesignerSave"
      @close="closeDesigner"
    />
    <print-designer
      v-if="view === 'cards'"
      ref="thumbnailDesigner"
      class="thumbnail-render-engine"
      aria-hidden="true"
      tabindex="-1"
      @ready="handleThumbnailDesignerReady"
    ></print-designer>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import {
  CircleAlert, CircleCheck, Copy, Ellipsis, File, LayoutGrid, List,
  LoaderCircle, Plus, Printer, RefreshCw, Search, Star, Trash2, X
} from '@lucide/vue'
import {
  createTemplate, deleteTemplate, getTemplates, migrateTemplates, setDefaultTemplate, updateTemplate
} from '@/api/printTemplate'
import {
  printBusinessTypes, printPaperPresets
} from '@/utils/printTemplateDefaults'
import { getPrintTemplateTestData } from '@/utils/printTemplateVariables.js'
import {
  normalizePrintTemplateHtml, wrapPrintTemplateThumbnailHtml
} from '@/utils/printTemplatePreview'
import OrderPrintPreview from '@/components/print/OrderPrintPreview.vue'
import PrintDesignerEditor from '@/components/print/PrintDesignerEditor.vue'
import { useUserStore } from '@/stores/user'

const user = useUserStore()
const can = action => user.hasPerm(`admin.system.print_template.${action}`)

const categories = [{ value: '', label: '全部' }, ...printBusinessTypes]
const templateStorageKey = 'order-system-print-templates'
const templates = ref([])
const loading = ref(false)
const loadError = ref('')
const pendingAction = ref('')
const actionBusy = computed(() => loading.value || Boolean(pendingAction.value))
const keyword = ref('')
const businessType = ref('')
const showDisabled = ref(false)
const view = ref('table')
const searchInput = ref(null)
const createDialog = ref(null)
const deleteDialog = ref(null)
const newTemplate = ref({})
const designerTemplate = ref(null)
const previewTemplate = ref(null)
const deleteTarget = ref(null)
const deleteError = ref('')
const menuTemplate = ref(null)
const actionsMenu = ref(null)
const thumbnailDesigner = ref(null)
const thumbnailDesignerReady = ref(false)
const thumbnailPreviews = ref({})
const freshTemplateIds = ref(new Set())
const menuPosition = ref({})
const notice = ref(null)
let menuTrigger = null
let workspaceTrigger = null
let noticeTimer
let unmounted = false
let thumbnailRenderVersion = 0
const freshTemplateTimers = new Map()
const FRESH_TEMPLATE_DURATION = 5 * 60 * 1000

const matchesCategory = template => !businessType.value || template.businessType === businessType.value
const matchesSearch = computed(() => {
  const query = keyword.value.trim().toLowerCase()
  return templates.value.filter(template => String(template.name || '').toLowerCase().includes(query))
})
const availableTemplates = computed(() => matchesSearch.value.filter(template => showDisabled.value || template.enabled))
const visibleTemplates = computed(() => availableTemplates.value.filter(matchesCategory))
const hiddenCount = computed(() => showDisabled.value ? 0 : matchesSearch.value.filter(template => !template.enabled && matchesCategory(template)).length)
const categoryCounts = computed(() => {
  const counts = new Map([['', availableTemplates.value.length]])
  for (const template of availableTemplates.value) {
    if (template.businessType) {
      counts.set(template.businessType, (counts.get(template.businessType) || 0) + 1)
    }
  }
  return counts
})
const previewVariables = computed(() => getPrintTemplateTestData(
  previewTemplate.value?.businessType,
  previewTemplate.value?.content || {}
))
const thumbnailTemplateSignature = computed(() => (
  view.value === 'cards'
    ? visibleTemplates.value
      .map(template => {
        const design = template.content || template.design || template.data
        const designLength = design ? JSON.stringify(design).length : 0
        return `${template.id}:${template.updatedAt || template.createdAt || ''}:${designLength}`
      })
      .join('|')
    : ''
))

const businessTypeLabel = type => printBusinessTypes.find(category => category.value === type)?.label || type || '未分类'
const paperSizeLabel = template => `${template.pageWidth} × ${template.pageHeight} mm`
const isFreshTemplate = template => freshTemplateIds.value.has(String(template.id))
const clearFreshTemplateMarkers = () => {
  for (const timer of freshTemplateTimers.values()) window.clearTimeout(timer)
  freshTemplateTimers.clear()
  freshTemplateIds.value = new Set()
}
const markFreshTemplate = id => {
  if (id === undefined || id === null) return
  const key = String(id)
  const previousTimer = freshTemplateTimers.get(key)
  if (previousTimer) window.clearTimeout(previousTimer)
  freshTemplateIds.value.add(key)
  const timer = window.setTimeout(() => {
    freshTemplateIds.value.delete(key)
    freshTemplateTimers.delete(key)
  }, FRESH_TEMPLATE_DURATION)
  freshTemplateTimers.set(key, timer)
}
const thumbnailStateLabel = template => {
  const state = thumbnailPreviews.value[template.id]?.state
  if (state === 'loading') return '正在生成版式…'
  if (state === 'error') return '缩略图生成失败'
  return '尚未设计'
}

const fitThumbnailFrame = event => {
  const frame = event.currentTarget
  const document = frame.contentDocument
  const content = document?.getElementById('preview-paper-content')
  const viewport = document?.getElementById('preview-paper-viewport')
  if (!content || !viewport) return
  const pages = Array.from(content.querySelectorAll('.print-page'))
  const paperWidth = Math.max(0, ...pages.map(page => page.offsetWidth)) || content.scrollWidth
  const paperHeight = Math.max(content.scrollHeight, ...pages.map(page => page.offsetHeight))
  if (!paperWidth || !paperHeight) return
  const availableWidth = Math.max(1, frame.clientWidth - 8)
  const availableHeight = Math.max(1, frame.clientHeight)
  const scale = availableWidth / paperWidth
  content.style.transform = `scale(${scale})`
  viewport.style.width = `${paperWidth * scale}px`
  viewport.style.height = `${Math.min(paperHeight * scale, availableHeight)}px`
}

const renderThumbnail = async (template, renderVersion) => {
  const designer = thumbnailDesigner.value
  const design = template.content || template.design || template.data
  const hasDesignedElements = (design?.pages || [])
    .some(page => (page?.elements || []).length > 0)
  if (!design || !hasDesignedElements) {
    thumbnailPreviews.value = {
      ...thumbnailPreviews.value,
      [template.id]: { state: 'empty' }
    }
    return
  }

  const signature = `${template.updatedAt || template.createdAt || ''}:${JSON.stringify(design).length}`
  const cached = thumbnailPreviews.value[template.id]
  if (cached?.signature === signature && cached.state === 'ready') return
  thumbnailPreviews.value = {
    ...thumbnailPreviews.value,
    [template.id]: { state: 'loading', signature }
  }

  try {
    const variables = getPrintTemplateTestData(template.businessType, design)
    const runtimeDesign = JSON.parse(JSON.stringify(design))
    runtimeDesign.testData = variables
    designer.setLanguage('zh')
    designer.loadTemplateData(runtimeDesign)
    await designer.setTestData(variables, { merge: false })
    await designer.setTemplateVariables(variables, { merge: false })
    await designer.setVariables(variables, { merge: false })
    const html = normalizePrintTemplateHtml(
      await designer.getPreviewHtml(),
      runtimeDesign
    )
    if (renderVersion !== thumbnailRenderVersion || unmounted) return
    thumbnailPreviews.value = {
      ...thumbnailPreviews.value,
      [template.id]: {
        state: 'ready',
        signature,
        html: wrapPrintTemplateThumbnailHtml(html)
      }
    }
  } catch (error) {
    if (renderVersion !== thumbnailRenderVersion || unmounted) return
    console.warn(`生成打印模板缩略图失败：${template.name}`, error)
    thumbnailPreviews.value = {
      ...thumbnailPreviews.value,
      [template.id]: { state: 'error', signature }
    }
  }
}

const renderVisibleThumbnails = async () => {
  const renderVersion = ++thumbnailRenderVersion
  if (view.value !== 'cards') {
    thumbnailDesignerReady.value = false
    return
  }
  if (!thumbnailDesignerReady.value || unmounted || !thumbnailDesigner.value) return
  for (const template of visibleTemplates.value) {
    if (renderVersion !== thumbnailRenderVersion) return
    await renderThumbnail(template, renderVersion)
  }
}

const handleThumbnailDesignerReady = () => {
  thumbnailDesignerReady.value = true
  renderVisibleThumbnails()
}

const clearSearch = () => {
  keyword.value = ''
  searchInput.value?.focus()
}
const showNotice = (message, error = false) => {
  if (unmounted) return
  window.clearTimeout(noticeTimer)
  notice.value = { message, error }
  noticeTimer = window.setTimeout(() => { notice.value = null }, error ? 5000 : 3000)
}
const handleRefresh = () => {
  clearFreshTemplateMarkers()
  return loadTemplates()
}
const notifyUpdate = id => {
  window.dispatchEvent(new CustomEvent('order-system-print-templates-updated', {
    detail: { id, updatedAt: new Date().toISOString() }
  }))
}
const loadTemplates = async () => {
  if (loading.value || unmounted) return
  loading.value = true
  loadError.value = ''
  closeActions(false)
  try {
    let response = await getTemplates()
    if (!response?.success) throw new Error(response?.message || '加载打印模板失败')
    if (!response.data?.length && can('create')) {
      const stored = readLegacyTemplates()
      if (stored.length) {
        const migration = await migrateTemplates(stored)
        if (!migration?.success) throw new Error(migration?.message || '迁移历史打印模板失败')
        localStorage.removeItem(templateStorageKey)
        response = await getTemplates()
        if (!response?.success) throw new Error(response?.message || '加载迁移后的打印模板失败')
      }
    }
    templates.value = response.data || []
  } catch (error) {
    loadError.value = error?.message || '加载打印模板失败，请刷新重试'
  } finally {
    loading.value = false
  }
}
const readLegacyTemplates = () => {
  try {
    const stored = JSON.parse(localStorage.getItem(templateStorageKey) || '[]')
    return Array.isArray(stored) ? stored : []
  } catch (error) {
    console.warn('读取历史打印模板失败', error)
    return []
  }
}

const openCreateDialog = event => {
  if (!can('create')) return
  workspaceTrigger = event.currentTarget
  newTemplate.value = {
    name: '', businessType: businessType.value || 'sale', paperType: '三联单',
    pageWidth: 210, pageHeight: 140, enabled: true, isDefault: false
  }
  createDialog.value.showModal()
}
const applyPaperPreset = () => {
  const preset = printPaperPresets.find(item => item.label === newTemplate.value.paperType)
  if (!preset) return
  newTemplate.value.pageWidth = preset.width
  newTemplate.value.pageHeight = preset.height
}
const startNewTemplate = () => {
  if (!can('create')) return
  if (!newTemplate.value.name.trim()) {
    const input = createDialog.value.querySelector('input')
    input.setCustomValidity('请输入模板名称')
    input.reportValidity()
    input.setCustomValidity('')
    return
  }
  createDialog.value.close()
  openDesigner({ ...newTemplate.value, id: null, content: null })
}
const openDesigner = (template, event) => {
  if (!can(template?.id == null ? 'create' : 'edit')) return
  if (!template || actionBusy.value) return
  if (event) workspaceTrigger = event.currentTarget
  previewTemplate.value = null
  designerTemplate.value = template
}
const restoreWorkspaceFocus = async () => {
  await nextTick()
  if (workspaceTrigger?.isConnected && !workspaceTrigger.disabled) workspaceTrigger.focus()
  else searchInput.value?.focus()
}
const closeDesigner = () => {
  if (pendingAction.value === 'save') return
  designerTemplate.value = null
  restoreWorkspaceFocus()
}
const openPreview = (template, event) => {
  workspaceTrigger = event.currentTarget
  previewTemplate.value = template
}
const closePreview = () => {
  previewTemplate.value = null
  restoreWorkspaceFocus()
}
const handleDesignerSave = async template => {
  if (!can(template.id == null ? 'create' : 'edit')) return
  if (actionBusy.value) return
  pendingAction.value = 'save'
  try {
    const { id, ...payload } = template
    if (!can('set_default')) delete payload.isDefault
    const response = id == null ? await createTemplate(payload) : await updateTemplate(id, payload)
    if (!response?.success) throw new Error(response?.message || '保存模板失败')
    designerTemplate.value = null
    const savedId = id ?? response.data?.id
    notifyUpdate(savedId)
    await loadTemplates()
    if (id == null) markFreshTemplate(savedId)
    showNotice(`模板「${template.name}」保存成功`)
  } catch (error) {
    showNotice(error?.message || '保存模板失败，请稍后重试', true)
  } finally {
    pendingAction.value = ''
    if (!designerTemplate.value) restoreWorkspaceFocus()
  }
}
const handleCopy = async template => {
  if (!can('create')) return
  closeActions()
  if (actionBusy.value) return
  pendingAction.value = 'copy'
  try {
    const response = await createTemplate({
      name: `${template.name}复制版`,
      businessType: template.businessType,
      paperType: template.paperType,
      pageWidth: template.pageWidth,
      pageHeight: template.pageHeight,
      enabled: template.enabled,
      isDefault: false,
      content: template.content
    })
    if (!response?.success) throw new Error(response?.message || '复制模板失败')
    const copiedId = response.data?.id
    notifyUpdate(copiedId)
    await loadTemplates()
    markFreshTemplate(copiedId)
    showNotice(`已复制模板「${template.name}」`)
  } catch (error) {
    showNotice(error?.message || '复制模板失败，请稍后重试', true)
  } finally {
    pendingAction.value = ''
  }
}
const handleSetDefault = async template => {
  if (!can('set_default')) return
  if (actionBusy.value) return
  pendingAction.value = 'default'
  try {
    const response = await setDefaultTemplate(template.id)
    if (!response?.success) throw new Error(response?.message || '设置默认模板失败')
    for (const item of templates.value) {
      if (item.businessType === template.businessType) item.isDefault = item.id === template.id
    }
    notifyUpdate(template.id)
    showNotice(`已将「${template.name}」设为默认模板`)
  } catch (error) {
    showNotice(error?.message || '设置默认模板失败，请稍后重试', true)
  } finally {
    pendingAction.value = ''
  }
}
const handleToggleEnabled = async (template, event) => {
  const enabled = event.target.checked
  event.target.checked = template.enabled
  if (!can('edit')) return
  if (actionBusy.value) return
  pendingAction.value = 'toggle'
  try {
    const response = await updateTemplate(template.id, { enabled })
    if (!response?.success) throw new Error(response?.message || '更新启用状态失败')
    template.enabled = enabled
    notifyUpdate(template.id)
    showNotice(`「${template.name}」已${enabled ? '启用' : '停用'}`)
  } catch (error) {
    showNotice(error?.message || '更新启用状态失败，请稍后重试', true)
  } finally {
    pendingAction.value = ''
  }
}
const openDeleteDialog = template => {
  if (!can('delete')) return
  if (template.isDefault || actionBusy.value) return
  closeActions()
  deleteTarget.value = template
  deleteError.value = ''
  deleteDialog.value.showModal()
}
const guardDeleteCancel = event => {
  if (pendingAction.value === 'delete') event.preventDefault()
}
const handleDelete = async () => {
  if (!can('delete')) return
  const template = deleteTarget.value
  if (!template || actionBusy.value) return
  pendingAction.value = 'delete'
  deleteError.value = ''
  try {
    const response = await deleteTemplate(template.id)
    if (!response?.success) throw new Error(response?.message || '删除模板失败')
    deleteDialog.value?.close()
    templates.value = templates.value.filter(item => item.id !== template.id)
    notifyUpdate(template.id)
    showNotice(`已删除模板「${template.name}」`)
  } catch (error) {
    deleteError.value = error?.message || '删除模板失败，请稍后重试'
  } finally {
    pendingAction.value = ''
  }
}

const closeActions = (restore = true) => {
  if (!menuTemplate.value) return
  menuTemplate.value = null
  if (restore) menuTrigger?.focus()
  menuTrigger = null
}
const toggleActions = async (template, event) => {
  if (menuTemplate.value?.id === template.id) {
    closeActions()
    return
  }
  menuTrigger = event.currentTarget
  const anchor = menuTrigger.getBoundingClientRect()
  menuTemplate.value = template
  await nextTick()
  const menu = actionsMenu.value
  if (!menu) return
  const left = Math.max(8, anchor.right - menu.offsetWidth)
  const top = anchor.bottom + menu.offsetHeight + 6 <= window.innerHeight
    ? anchor.bottom + 6
    : Math.max(8, anchor.top - menu.offsetHeight - 6)
  menuPosition.value = { left: `${left}px`, top: `${top}px` }
  menu.querySelector('button')?.focus({ preventScroll: true })
}
const handleOutsidePointer = event => {
  if (!actionsMenu.value?.contains(event.target) && !menuTrigger?.contains(event.target)) closeActions(false)
}
const handleMenuFocusout = event => {
  if (event.relatedTarget !== menuTrigger && !actionsMenu.value?.contains(event.relatedTarget)) closeActions(false)
}
const handleViewportChange = () => closeActions(false)
watch([keyword, businessType, showDisabled, view], handleViewportChange)
watch(
  [view, thumbnailTemplateSignature, thumbnailDesignerReady],
  renderVisibleThumbnails,
  { flush: 'post' }
)
onMounted(() => {
  loadTemplates()
  document.addEventListener('pointerdown', handleOutsidePointer)
  document.addEventListener('scroll', handleViewportChange, true)
  window.addEventListener('resize', handleViewportChange)
})
onBeforeUnmount(() => {
  unmounted = true
  thumbnailRenderVersion += 1
  window.clearTimeout(noticeTimer)
  clearFreshTemplateMarkers()
  document.removeEventListener('pointerdown', handleOutsidePointer)
  document.removeEventListener('scroll', handleViewportChange, true)
  window.removeEventListener('resize', handleViewportChange)
})
</script>

<style scoped>
.print-template-page {
  --template-accent: #0e9f76;
  --template-accent-hover: #0a8562;
  --template-accent-soft: rgba(14, 159, 118, 0.09);
  --template-accent-border: rgba(14, 159, 118, 0.34);
  --template-surface: #fbfcfd;
  --template-card: #fff;
  --template-subtle: #f4f6f9;
  --template-hover: #eef2f6;
  --template-border: #e3e8ef;
  --template-border-soft: #edf1f6;
  --template-border-strong: #cfd8e3;
  --template-text: #0f172a;
  --template-secondary: #475569;
  --template-muted: #64748b;
  --template-faint: #94a3b8;
  --template-danger: #dc2626;
  width: 100%;
  max-width: 1440px;
  margin: 0 auto;
  color: var(--template-text);
  font-family: inherit;
  font-size: 13px;
  line-height: 1.5;
}

.print-template-page *,
.print-template-page *::before,
.print-template-page *::after {
  box-sizing: border-box;
}

button,
input,
select {
  font: inherit;
}

button {
  cursor: pointer;
}

button:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

button:focus-visible,
input:focus-visible,
select:focus-visible {
  outline: 2px solid var(--template-accent);
  outline-offset: 3px;
}

.template-workbench {
  min-width: 0;
  border: 1px solid var(--template-border);
  border-radius: 12px;
  background: var(--template-surface);
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
}

.workbench-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--template-border);
}

.segmented-group {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--template-border);
  border-radius: 10px;
  background: var(--template-subtle);
}

.segmented-group > button {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 28px;
  padding: 5px 10px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--template-secondary);
  font-size: 12px;
  white-space: nowrap;
  transition: background 0.15s, color 0.15s;
}

.segmented-group > button:hover {
  color: var(--template-text);
}

.segmented-group > button[aria-pressed="true"] {
  background: var(--template-card);
  color: var(--template-text);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}

.category-filter {
  max-width: 100%;
  overflow-x: auto;
  scrollbar-width: thin;
}

.category-count {
  min-width: 18px;
  padding: 0 5px;
  border-radius: 20px;
  background: var(--template-subtle);
  color: var(--template-muted);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  text-align: center;
}

[aria-pressed="true"] .category-count {
  background: var(--template-accent-soft);
  color: var(--template-accent);
}

.toolbar-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  min-width: 0;
  margin-left: auto;
}

.template-search {
  position: relative;
  display: flex;
  align-items: center;
}

.template-search > svg {
  position: absolute;
  left: 10px;
  color: var(--template-faint);
  pointer-events: none;
}

.template-search input,
.template-form input:not([type="checkbox"]),
.template-form select {
  min-width: 0;
  height: 36px;
  padding: 0 10px;
  border: 1px solid var(--template-border);
  border-radius: 8px;
  background: var(--template-card);
  color: var(--template-text);
  transition: border-color 0.15s, box-shadow 0.15s;
}

.template-search input {
  width: 200px;
  height: 32px;
  padding: 0 30px;
  font-size: 12px;
}

.template-search input::-webkit-search-cancel-button {
  display: none;
}

input::placeholder {
  color: var(--template-faint);
}

.template-search input:focus,
.template-form input:not([type="checkbox"]):focus,
.template-form select:focus {
  border-color: var(--template-accent);
  outline: none;
  box-shadow: 0 0 0 3px var(--template-accent-soft);
}

.template-search button {
  position: absolute;
  right: 8px;
  display: flex;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--template-muted);
}

.disabled-filter {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 32px;
  padding: 0 10px;
  border: 1px solid var(--template-border);
  border-radius: 8px;
  background: var(--template-subtle);
  color: var(--template-secondary);
  font-size: 12px;
  cursor: pointer;
}

.view-switch {
  padding: 2px;
  border-radius: 8px;
}

.view-switch > button {
  width: 28px;
  min-height: 26px;
  padding: 0;
}

.button {
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 32px;
  padding: 0 12px;
  border: 1px solid var(--template-border);
  border-radius: 8px;
  background: var(--template-card);
  color: var(--template-secondary);
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
  transition: background 0.15s, color 0.15s, border-color 0.15s;
}

.button:hover:not(:disabled) {
  background: var(--template-hover);
  color: var(--template-text);
}

.primary-button {
  border-color: var(--template-accent);
  background: var(--template-accent);
  color: #fff;
}

.primary-button:hover:not(:disabled) {
  border-color: var(--template-accent-hover);
  background: var(--template-accent-hover);
  color: #fff;
}

.icon-button {
  width: 32px;
  height: 32px;
  padding: 0;
}

.design-button {
  border-color: var(--template-accent-border);
  background: var(--template-accent-soft);
  color: var(--template-accent);
}

.design-button:hover:not(:disabled) {
  border-color: var(--template-accent);
  background: var(--template-accent);
  color: #fff;
}

.default-button {
  border-style: dashed;
  border-color: var(--template-border-strong);
  background: transparent;
  color: var(--template-muted);
}

.default-button:hover:not(:disabled) {
  border-color: var(--template-accent);
  background: var(--template-accent-soft);
  color: var(--template-accent);
}

.danger-button {
  border-color: var(--template-danger);
  background: var(--template-danger);
  color: #fff;
}

.danger-button:hover:not(:disabled) {
  border-color: #b91c1c;
  background: #b91c1c;
  color: #fff;
}

.template-switch {
  position: relative;
  display: inline-flex;
  flex-shrink: 0;
  align-items: center;
  width: 34px;
  height: 19px;
  vertical-align: middle;
  cursor: pointer;
}

.template-switch input {
  position: absolute;
  z-index: 1;
  width: 100%;
  height: 100%;
  margin: 0;
  opacity: 0;
  cursor: pointer;
}

.template-switch > span {
  position: relative;
  width: 34px;
  height: 19px;
  border-radius: 999px;
  background: var(--template-border-strong);
  transition: background 0.18s;
}

.template-switch > span::after {
  position: absolute;
  top: 2px;
  left: 2px;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.18);
  content: '';
  transition: transform 0.18s;
}

.template-switch input:checked + span {
  background: var(--template-accent);
}

.template-switch input:checked + span::after {
  transform: translateX(15px);
}

.template-switch input:focus-visible + span {
  outline: 2px solid var(--template-accent);
  outline-offset: 3px;
}

.template-switch input:disabled {
  cursor: not-allowed;
}

.template-switch input:disabled + span {
  opacity: 0.5;
}

.type-dot {
  width: 6px;
  height: 6px;
  flex-shrink: 0;
  border-radius: 50%;
  background: currentColor;
}

.type-sale {
  --type-background: rgba(14, 159, 118, 0.11);
  color: #047857;
}

.type-purchase {
  --type-background: rgba(14, 165, 233, 0.11);
  color: #0369a1;
}

.type-return {
  --type-background: rgba(245, 158, 11, 0.13);
  color: #b45309;
}

.type-transfer,
.type-inventory {
  --type-background: rgba(139, 92, 246, 0.1);
  color: #6d28d9;
}

.type-receipt,
.type-payment {
  --type-background: rgba(6, 182, 212, 0.1);
  color: #0e7490;
}

.type-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 20px;
  background: var(--type-background, var(--template-subtle));
  font-size: 12px;
  white-space: nowrap;
}

.table-scroll {
  max-width: 100%;
  overflow-x: auto;
  scrollbar-width: thin;
}

.template-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  text-align: left;
}

.template-table th {
  padding: 11px 16px;
  border-bottom: 1px solid var(--template-border);
  background: var(--template-subtle);
  color: var(--template-muted);
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
}

.template-table td {
  padding: 15px 16px;
  border-bottom: 1px solid var(--template-border-soft);
  vertical-align: middle;
}

.template-table tr:last-child td {
  border-bottom: 0;
}

.template-table tbody tr:hover td {
  background: var(--template-hover);
}

.name-column {
  min-width: 210px;
}

.template-name {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
}

.name-button {
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--template-text);
  font-weight: 600;
  line-height: 1.6;
  text-align: left;
  overflow-wrap: anywhere;
}

.name-button:hover {
  color: var(--template-accent);
}

.name-button.fresh-template-name,
.name-button.fresh-template-name:hover {
  color: #dc2626;
  font-weight: 700;
}

.paper-badge,
.default-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 6px;
  border: 1px solid var(--template-border);
  border-radius: 4px;
  background: var(--template-subtle);
  color: var(--template-muted);
  font-size: 11px;
  white-space: nowrap;
}

.default-badge {
  border-color: var(--template-accent-border);
  background: var(--template-accent-soft);
  color: var(--template-accent);
}

.default-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--template-accent);
  font-size: 12px;
  white-space: nowrap;
}

.default-label svg {
  fill: currentColor;
}

.paper-spec {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--template-muted);
  white-space: nowrap;
}

.paper-size {
  color: var(--template-secondary);
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.status-column {
  text-align: center;
  white-space: nowrap;
}

.actions-column {
  text-align: right;
}

.template-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
}

.template-actions > button {
  min-height: 28px;
  height: 28px;
  padding: 0 10px;
  border-radius: 6px;
}

.template-actions .icon-button {
  width: 28px;
  padding: 0;
}

.disabled-template .name-button,
.disabled-template .paper-spec {
  opacity: 0.6;
}

.workbench-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 12px 16px;
  border-top: 1px solid var(--template-border);
  border-radius: 0 0 12px 12px;
  background: var(--template-subtle);
  color: var(--template-muted);
  font-size: 12px;
}

.workbench-footer strong {
  color: var(--template-text);
  font-variant-numeric: tabular-nums;
}

.workbench-state {
  display: flex;
  min-height: 240px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 32px 16px;
  color: var(--template-faint);
  text-align: center;
  font-size: 12px;
}

.workbench-state strong {
  color: var(--template-secondary);
  font-size: 14px;
  font-weight: 500;
}

.load-error {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 16px;
  background: rgba(220, 38, 38, 0.07);
  color: var(--template-danger);
}

.template-cards {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 16px;
  padding: 20px;
}

.template-card {
  display: flex;
  min-width: 0;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--template-border);
  border-radius: 12px;
  background: var(--template-card);
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
  transition: border-color 0.18s, box-shadow 0.18s;
}

.template-card:hover {
  border-color: var(--template-border-strong);
  box-shadow: 0 8px 24px -10px rgba(15, 23, 42, 0.14);
}

.thumbnail-stage {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 174px;
  padding: 38px 16px 16px;
  border: 0;
  border-bottom: 1px solid var(--template-border-soft);
  background: var(--template-subtle);
}

.thumbnail-stage > .type-badge {
  position: absolute;
  top: 10px;
  left: 10px;
  font-size: 11px;
}

.thumbnail-stage > .default-badge {
  position: absolute;
  top: 10px;
  right: 10px;
}

.thumbnail-preview-frame {
  position: absolute;
  inset: 26px 4px 0;
  width: calc(100% - 8px);
  height: calc(100% - 26px);
  border: 0;
  background: transparent;
  pointer-events: none;
}

.thumbnail-preview-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  min-width: 130px;
  max-width: 90%;
  min-height: 56px;
  padding: 12px 18px;
  border: 1px dashed var(--template-border-strong);
  border-radius: 3px;
  background: var(--template-card);
  color: var(--template-muted);
  box-shadow: 0 4px 12px rgba(15, 23, 42, 0.08);
  font-size: 11px;
  text-align: center;
}

.thumbnail-preview-error {
  border-color: rgba(220, 38, 38, 0.3);
  color: var(--template-danger);
}

.thumbnail-render-engine {
  position: fixed;
  top: 0;
  left: -10000px;
  width: 794px;
  height: 529px;
  overflow: hidden;
  opacity: 0;
  pointer-events: none;
}

.card-content {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
}

.card-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.card-content .paper-spec {
  flex-wrap: wrap;
}

.card-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--template-border-soft);
}

.actions-menu {
  position: fixed;
  z-index: 10000;
  width: 156px;
  padding: 5px;
  border: 1px solid var(--template-border);
  border-radius: 10px;
  background: var(--template-card);
  box-shadow: 0 12px 28px -6px rgba(15, 23, 42, 0.18);
}

.actions-menu button {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 9px 10px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--template-secondary);
  font-size: 12px;
  text-align: left;
}

.actions-menu button:hover:not(:disabled) {
  background: var(--template-hover);
}

.actions-menu .delete-action {
  color: var(--template-danger);
}

.actions-menu .delete-action:hover:not(:disabled) {
  background: rgba(220, 38, 38, 0.08);
}

.template-dialog {
  position: fixed;
  width: min(460px, calc(100vw - 32px));
  max-height: min(90vh, calc(100dvh - 32px));
  margin: auto;
  padding: 0;
  overflow: auto;
  border: 1px solid var(--template-border);
  border-radius: 16px;
  background: var(--template-surface);
  box-shadow: 0 24px 48px -12px rgba(15, 23, 42, 0.24);
}

.template-dialog::backdrop {
  background: rgba(15, 23, 42, 0.46);
}

.dialog-layout {
  display: flex;
  flex-direction: column;
}

.dialog-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--template-border);
}

.dialog-header h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
}

.template-form {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px 12px;
  padding: 20px;
}

.template-form > label {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 7px;
  color: var(--template-secondary);
  font-size: 12px;
  font-weight: 500;
}

.full-field {
  grid-column: 1 / -1;
}

.form-options {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  border: 1px solid var(--template-border);
  border-radius: 10px;
  background: var(--template-subtle);
}

.form-options label {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--template-secondary);
  font-size: 12px;
  cursor: pointer;
}

.form-options input {
  margin: 0;
  accent-color: var(--template-accent);
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 14px 20px;
  border-top: 1px solid var(--template-border);
}

.delete-content {
  display: grid;
  gap: 14px;
  padding: 20px;
  overflow-wrap: anywhere;
}

.delete-content p {
  margin: 0;
}

.delete-warning {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px;
  border: 1px solid rgba(245, 158, 11, 0.34);
  border-radius: 8px;
  background: rgba(245, 158, 11, 0.11);
  color: #b45309;
  font-size: 12px;
}

.delete-error {
  color: var(--template-danger);
}

.template-notice {
  position: fixed;
  top: 76px;
  left: 50%;
  z-index: 150000;
  display: flex;
  align-items: center;
  gap: 8px;
  width: max-content;
  max-width: calc(100vw - 32px);
  padding: 12px 16px;
  border-radius: 10px;
  background: #0f172a;
  color: #f8fafc;
  box-shadow: 0 12px 28px rgba(0, 0, 0, 0.24);
  transform: translateX(-50%);
  overflow-wrap: anywhere;
}

.template-notice svg {
  flex-shrink: 0;
  color: #34d399;
}

.error-notice svg {
  color: #fca5a5;
}

.spinning {
  animation: template-spin 1s linear infinite;
}

.notice-enter-active,
.notice-leave-active {
  transition: opacity 0.18s;
}

.notice-enter-from,
.notice-leave-to {
  opacity: 0;
}

@keyframes template-spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 1100px) {
  .template-cards {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .workbench-toolbar {
    padding: 12px;
  }

  .toolbar-actions {
    flex: 1;
    gap: 8px;
    margin-left: 0;
  }

  .template-search {
    flex: 1 1 100%;
  }

  .template-search input {
    width: 100%;
  }

  .toolbar-actions > .primary-button {
    margin-left: auto;
  }

  .template-cards {
    grid-template-columns: minmax(0, 1fr);
    padding: 12px;
  }

  .workbench-footer {
    padding: 12px;
  }

  .template-form {
    padding: 16px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .print-template-page *,
  .print-template-page *::before,
  .print-template-page *::after {
    animation: none !important;
    transition: none !important;
  }
}
</style>
