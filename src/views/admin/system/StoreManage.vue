<template>
  <div class="store-management-page">
    <main class="store-workspace">
      <section class="toolbar surface-panel" aria-label="门店筛选与操作">
        <div class="toolbar-filters">
          <div class="status-segments" role="tablist" aria-label="门店状态筛选">
            <button
              v-for="item in statusTabs"
              :key="item.value"
              type="button"
              role="tab"
              :aria-selected="statusFilter === item.value"
              :class="['segment-button', { 'is-active': statusFilter === item.value }]"
              @click="statusFilter = item.value"
            >
              <span v-if="item.value !== 'all'" :class="['status-dot', item.value === 'active' ? 'dot-active' : 'dot-inactive']"></span>
              <span>{{ item.label }}</span>
              <span class="count-pill">{{ item.count }}</span>
            </button>
          </div>

          <label class="search-box">
            <Search :size="15" aria-hidden="true" />
            <input v-model="searchQuery" type="search" placeholder="搜索门店名称、编码或备注…" aria-label="搜索门店" />
            <button v-if="searchQuery" type="button" aria-label="清空搜索" @click="searchQuery = ''">
              <X :size="14" aria-hidden="true" />
            </button>
          </label>
        </div>

        <div class="toolbar-actions">
          <button class="icon-button refresh-button" type="button" title="刷新列表" aria-label="刷新列表" :disabled="loading" @click="loadStores">
            <RefreshCw :size="15" :class="{ spinning: loading }" aria-hidden="true" />
          </button>
          <div class="view-switch" role="group" aria-label="视图切换">
            <button type="button" :class="{ 'is-active': viewMode === 'cards' }" title="卡片视图" aria-label="卡片视图" @click="viewMode = 'cards'">
              <LayoutGrid :size="15" aria-hidden="true" /><span>卡片</span>
            </button>
            <button type="button" :class="{ 'is-active': viewMode === 'table' }" title="表格视图" aria-label="表格视图" @click="viewMode = 'table'">
              <List :size="15" aria-hidden="true" /><span>表格</span>
            </button>
          </div>
          <button v-if="can('create')" class="primary-button" type="button" data-tutorial-target="store-add" @click="handleNew">
            <Plus :size="15" aria-hidden="true" />新增门店
          </button>
        </div>
      </section>

      <div v-if="loadError" class="error-banner" role="alert">
        <span>{{ loadError }}</span>
        <button type="button" @click="loadStores">重试</button>
      </div>

      <section v-if="loading && stores.length === 0" class="empty-panel surface-panel" aria-live="polite">
        <LoaderCircle class="spinning" :size="28" aria-hidden="true" />
        <p>正在加载门店…</p>
      </section>

      <section v-else-if="filteredStores.length && viewMode === 'cards'" class="store-grid" aria-label="门店卡片列表">
        <article v-for="store in filteredStores" :key="store.id" :class="['store-card', { 'is-disabled': store.status !== 'active' }]">
          <div class="card-heading">
            <div class="store-identity">
              <div class="identity-line">
                <h2 :title="store.name">{{ store.name }}</h2>
                <span class="code-chip">{{ store.code }}</span>
                <span class="store-id">#{{ store.id }}</span>
              </div>
              <p :title="store.remark || '暂无备注信息'">{{ store.remark || '暂无备注信息' }}</p>
            </div>
            <div class="card-status">
              <span :class="['status-badge', store.status === 'active' ? 'badge-active' : 'badge-inactive']">
                <span :class="['status-dot', store.status === 'active' ? 'dot-active' : 'dot-inactive']"></span>
                {{ store.status === 'active' ? '启用中' : '已停用' }}
              </span>
              <label class="switch-wrap" :title="store.status === 'active' ? '停用门店' : '启用门店'">
                <input type="checkbox" :disabled="!can('edit')" :checked="store.status === 'active'" :aria-label="`切换${store.name}状态`" @change="requestStatusToggle(store, $event)" />
                <span class="switch-track" aria-hidden="true"></span>
              </label>
            </div>
          </div>

          <div class="preview-stage">
            <div class="preview-heading">
              <span>单据列表配色预览</span>
              <span :class="['contrast-badge', contrastFor(store.color, store.textColor).good ? 'contrast-good' : 'contrast-warn']">
                {{ contrastFor(store.color, store.textColor).label }}
              </span>
            </div>
            <div class="preview-row" :style="{ backgroundColor: validColor(store.color, '#FFF7E6'), color: validColor(store.textColor, '#333333') }">
              <div class="preview-row-label">
                <span class="preview-color-bar"></span>
                <strong>{{ store.name }}</strong>
                <span class="preview-row-caption">示例单据行 · 销售订单</span>
              </div>
              <span class="preview-amount">¥480.00</span>
            </div>
            <div class="color-values">
              <button type="button" title="点击复制背景颜色" @click="copyColor(store.color || '#FFF7E6')">
                <span class="color-swatch" :style="{ backgroundColor: validColor(store.color, '#FFF7E6') }"></span>
                <span class="color-label">背景</span><code>{{ store.color || '#FFF7E6' }}</code>
              </button>
              <button type="button" title="点击复制字体颜色" @click="copyColor(store.textColor || '#333333')">
                <span class="color-swatch" :style="{ backgroundColor: validColor(store.textColor, '#333333') }"></span>
                <span class="color-label">字体</span><code>{{ store.textColor || '#333333' }}</code>
              </button>
            </div>
          </div>

          <div class="card-footer">
            <div class="created-date"><span>创建时间</span><strong>{{ store.created_at || '-' }}</strong></div>
            <div class="card-actions">
              <button v-if="can('edit')" type="button" title="编辑门店" :aria-label="`编辑${store.name}`" @click="handleEdit(store)"><Pencil :size="14" aria-hidden="true" /></button>
              <button v-if="can('delete')" type="button" class="danger-action" title="删除门店" :aria-label="`删除${store.name}`" @click="requestDelete(store)"><Trash2 :size="14" aria-hidden="true" /></button>
            </div>
          </div>
        </article>

        <button v-if="can('create') && !searchQuery.trim() && statusFilter === 'all'" class="ghost-add-card" type="button" @click="handleNew">
          <span class="ghost-add-icon"><Plus :size="19" aria-hidden="true" /></span>
          <strong>新增门店</strong>
          <span>配置独立门店编码与单据配色</span>
        </button>
      </section>

      <section v-else-if="filteredStores.length && viewMode === 'table'" class="table-panel surface-panel" aria-label="门店表格列表">
        <div class="table-scroll">
          <table class="store-table">
            <thead>
              <tr>
                <th>门店编码</th>
                <th>门店名称</th>
                <th>单据配色预览</th>
                <th>备注</th>
                <th>创建时间</th>
                <th class="center-cell">状态</th>
                <th class="right-cell">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="store in filteredStores" :key="store.id" :class="{ 'is-disabled-row': store.status !== 'active' }">
                <td>
                  <div class="table-code"><span>#{{ store.id }}</span><code class="code-chip">{{ store.code }}</code></div>
                </td>
                <td><strong class="table-store-name">{{ store.name }}</strong></td>
                <td>
                  <div class="table-color-preview">
                    <span class="sample-pill" :style="{ backgroundColor: validColor(store.color, '#FFF7E6'), color: validColor(store.textColor, '#333333') }">{{ store.name }} · 示例</span>
                    <button type="button" title="复制背景颜色" @click="copyColor(store.color || '#FFF7E6')">{{ store.color || '#FFF7E6' }}</button>
                    <button type="button" title="复制字体颜色" @click="copyColor(store.textColor || '#333333')">{{ store.textColor || '#333333' }}</button>
                  </div>
                </td>
                <td class="remark-cell">{{ store.remark || '-' }}</td>
                <td class="date-cell">{{ store.created_at || '-' }}</td>
                <td class="center-cell">
                  <label class="switch-wrap" :title="store.status === 'active' ? '停用门店' : '启用门店'">
                    <input type="checkbox" :disabled="!can('edit')" :checked="store.status === 'active'" :aria-label="`切换${store.name}状态`" @change="requestStatusToggle(store, $event)" />
                    <span class="switch-track" aria-hidden="true"></span>
                  </label>
                </td>
                <td class="right-cell">
                  <div class="table-actions">
                    <button v-if="can('edit')" class="edit-text-button" type="button" @click="handleEdit(store)">编辑</button>
                    <button v-if="can('delete')" class="icon-button danger-icon-button" type="button" title="删除门店" :aria-label="`删除${store.name}`" @click="requestDelete(store)"><Trash2 :size="14" aria-hidden="true" /></button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section v-else class="empty-panel surface-panel">
        <Store :size="34" aria-hidden="true" />
        <strong>{{ stores.length ? '暂无符合条件的门店' : '还没有门店' }}</strong>
        <p>{{ stores.length ? '可以切换状态筛选或清空搜索词。' : '新增门店后，可为不同业务设置独立的单据行配色。' }}</p>
        <button v-if="can('create') && !stores.length" class="primary-button" type="button" data-tutorial-target="store-add" @click="handleNew"><Plus :size="15" aria-hidden="true" />新增门店</button>
        <button v-else-if="searchQuery || statusFilter !== 'all'" class="secondary-button" type="button" @click="resetFilters">清除筛选条件</button>
      </section>

      <section class="rules-panel surface-panel">
        <div class="rules-heading">
          <div><Info :size="16" aria-hidden="true" /><strong>门店管理规则说明</strong></div>
          <button type="button" :aria-expanded="rulesExpanded" @click="rulesExpanded = !rulesExpanded">
            {{ rulesExpanded ? '收起' : '展开' }}<ChevronDown :size="14" :class="{ rotated: rulesExpanded }" aria-hidden="true" />
          </button>
        </div>
        <div v-if="rulesExpanded" class="rules-grid">
          <div class="rule-item"><span class="rule-icon"><Check :size="14" aria-hidden="true" /></span><p><strong>编码创建后锁定</strong>门店编码用于系统关联，创建后不可修改。</p></div>
          <div class="rule-item"><span class="rule-icon"><Check :size="14" aria-hidden="true" /></span><p><strong>停用保留历史数据</strong>停用后，该门店的记录会从业务列表中隐藏，重新启用后恢复显示。</p></div>
          <div class="rule-item"><span class="rule-icon"><Info :size="14" aria-hidden="true" /></span><p><strong>关联数据防误删</strong>关联了订单、客户或仓库的门店不能删除，不再使用时请停用。</p></div>
        </div>
      </section>
    </main>

    <StoreFormModal ref="storeFormModal" :saving="saving" @save="handleSave" />

    <div v-if="pendingAction" class="dialog-scrim" @click.self="pendingAction = null">
      <section class="action-dialog" role="dialog" aria-modal="true" aria-labelledby="action-dialog-title">
        <div :class="['dialog-icon', pendingAction.type === 'delete' ? 'dialog-icon-danger' : 'dialog-icon-warning']">
          <Trash2 v-if="pendingAction.type === 'delete'" :size="19" aria-hidden="true" />
          <Info v-else :size="19" aria-hidden="true" />
        </div>
        <div class="dialog-copy">
          <h2 id="action-dialog-title">{{ pendingAction.type === 'delete' ? `删除门店「${pendingAction.store.name}」？` : `${pendingAction.status === 'active' ? '启用' : '停用'}门店「${pendingAction.store.name}」？` }}</h2>
          <p>{{ pendingAction.type === 'delete' ? '如果门店仍关联订单、客户或仓库，系统会阻止删除。' : pendingAction.status === 'active' ? '启用后，该门店的业务数据将重新显示，也可以新建业务单据。' : '停用后，该门店的业务数据将从列表和统计中隐藏，历史记录会保留。' }}</p>
        </div>
        <div class="dialog-actions">
          <button class="secondary-button" type="button" :disabled="actionBusy" @click="pendingAction = null">取消</button>
          <button :class="['confirm-button', pendingAction.type === 'delete' ? 'confirm-danger' : 'confirm-warning']" type="button" :disabled="actionBusy" @click="confirmPendingAction">
            <LoaderCircle v-if="actionBusy" class="spinning" :size="14" aria-hidden="true" />
            {{ actionBusy ? '处理中…' : pendingAction.type === 'delete' ? '确认删除' : pendingAction.status === 'active' ? '确认启用' : '确认停用' }}
          </button>
        </div>
      </section>
    </div>

    <Transition name="toast">
      <div v-if="toast" :class="['store-toast', { 'toast-error': toast.error }]" role="status">
        <span class="toast-dot"></span>{{ toast.message }}
      </div>
    </Transition>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Check, ChevronDown, Info, LayoutGrid, List, LoaderCircle, Pencil, Plus, RefreshCw, Search, Store, Trash2, X } from '@lucide/vue'
import StoreFormModal from '@/components/admin/StoreFormModal.vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { clearStoreCache } from '@/utils/storeHelper'

const user = useUserStore()
const can = action => user.hasPerm(`admin.system.store.${action}`)
const stores = ref([])
const storeFormModal = ref(null)
const searchQuery = ref('')
const statusFilter = ref('all')
const viewMode = ref('cards')
const rulesExpanded = ref(true)
const loading = ref(false)
const saving = ref(false)
const actionBusy = ref(false)
const loadError = ref('')
const pendingAction = ref(null)
const toast = ref(null)
let toastTimer

const statusTabs = computed(() => [
  { value: 'all', label: '全部', count: stores.value.length },
  { value: 'active', label: '启用中', count: stores.value.filter(store => store.status === 'active').length },
  { value: 'inactive', label: '已停用', count: stores.value.filter(store => store.status !== 'active').length }
])

const filteredStores = computed(() => {
  const query = searchQuery.value.trim().toLocaleLowerCase()
  return stores.value.filter(store => {
    const matchesStatus = statusFilter.value === 'all' || (statusFilter.value === 'active' ? store.status === 'active' : store.status !== 'active')
    const searchText = [store.name, store.code, store.remark].filter(Boolean).join(' ').toLocaleLowerCase()
    return matchesStatus && (!query || searchText.includes(query))
  })
})

const validColor = (value, fallback) => /^#[0-9a-f]{6}$/i.test(String(value || '')) ? value : fallback

const contrastFor = (background, foreground) => {
  const toLuminance = color => {
    const channels = validColor(color, '#FFFFFF').slice(1).match(/.{2}/g).map(channel => parseInt(channel, 16) / 255)
    const linear = channels.map(channel => channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
  }
  const first = toLuminance(background)
  const second = toLuminance(foreground)
  const ratio = (Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05)
  return {
    good: ratio >= 4.5,
    label: ratio >= 7 ? `可读性极佳 ${ratio.toFixed(1)}:1` : ratio >= 4.5 ? `可读性良好 ${ratio.toFixed(1)}:1` : `对比度偏低 ${ratio.toFixed(1)}:1`
  }
}

const showToast = (message, error = false) => {
  window.clearTimeout(toastTimer)
  toast.value = { message, error }
  toastTimer = window.setTimeout(() => { toast.value = null }, 2800)
}

const loadStores = async () => {
  if (loading.value) return
  loading.value = true
  loadError.value = ''
  try {
    const response = await request({ url: '/stores', method: 'GET' })
    if (!Array.isArray(response)) throw new Error('门店列表数据格式不正确')
    stores.value = response
  } catch (error) {
    console.error('加载门店列表失败:', error)
    loadError.value = error.response?.data?.error || error.message || '加载门店列表失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

const handleNew = () => {
  if (can('create')) storeFormModal.value?.open()
}
const handleEdit = store => {
  if (can('edit')) storeFormModal.value?.open(store)
}
const resetFilters = () => {
  searchQuery.value = ''
  statusFilter.value = 'all'
}

const handleSave = async storeData => {
  if (!can(storeData.id ? 'edit' : 'create')) return
  if (saving.value) return
  saving.value = true
  try {
    const isEdit = Boolean(storeData.id)
    const response = await request({
      url: isEdit ? `/stores/${storeData.id}` : '/stores',
      method: isEdit ? 'PUT' : 'POST',
      data: storeData
    })
    if (!response?.success) throw new Error(response?.error || '保存门店失败')
    clearStoreCache()
    await loadStores()
    storeFormModal.value?.close()
    showToast(isEdit ? '门店信息已更新' : '门店已创建')
  } catch (error) {
    console.error('保存门店失败:', error)
    showToast(error.response?.data?.error || error.message || '保存失败，请稍后重试', true)
  } finally {
    saving.value = false
  }
}

const requestStatusToggle = (store, event) => {
  event.target.checked = store.status === 'active'
  if (!can('edit')) return
  pendingAction.value = { type: 'status', store, status: store.status === 'active' ? 'inactive' : 'active' }
}

const requestDelete = store => {
  if (!can('delete')) return
  pendingAction.value = { type: 'delete', store }
}

const confirmPendingAction = async () => {
  if (!pendingAction.value || actionBusy.value) return
  const action = pendingAction.value
  if (!can(action.type === 'delete' ? 'delete' : 'edit')) return
  actionBusy.value = true
  try {
    let response
    if (action.type === 'delete') {
      response = await request({ url: `/stores/${action.store.id}`, method: 'DELETE' })
    } else {
      response = await request({
        url: `/stores/${action.store.id}`,
        method: 'PUT',
        data: { ...action.store, status: action.status }
      })
    }
    if (!response?.success) throw new Error(response?.error || '操作失败')
    clearStoreCache()
    pendingAction.value = null
    await loadStores()
    showToast(action.type === 'delete' ? '门店已删除' : action.status === 'active' ? '门店已启用' : '门店已停用')
  } catch (error) {
    console.error('门店操作失败:', error)
    pendingAction.value = null
    showToast(error.response?.data?.error || error.message || '操作失败，请稍后重试', true)
  } finally {
    actionBusy.value = false
  }
}

const copyColor = async color => {
  try {
    await navigator.clipboard.writeText(color)
  } catch {
    const input = document.createElement('textarea')
    input.value = color
    input.style.position = 'fixed'
    input.style.opacity = '0'
    document.body.appendChild(input)
    input.select()
    document.execCommand('copy')
    input.remove()
  }
  showToast(`已复制色值 ${color}`)
}

onMounted(loadStores)
onBeforeUnmount(() => window.clearTimeout(toastTimer))
</script>

<style scoped>
.store-management-page {
  --brand: #0e9f76;
  --brand-hover: #0a8562;
  --brand-soft: rgba(14, 159, 118, 0.09);
  --text-main: #0f172a;
  --text-sub: #475569;
  --text-muted: #64748b;
  --text-faint: #94a3b8;
  --canvas: #f2f4f7;
  --surface: #fbfcfd;
  --card: #ffffff;
  --subtle: #f4f6f9;
  --hover: #edf1f6;
  --border: #e2e8f0;
  --border-soft: #edf2f7;
  --border-strong: #cbd5e1;
  min-height: 100%;
  padding: 14px;
  color: var(--text-main);
  background: var(--canvas);
  font-family: Inter, -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
  font-size: 14px;
  -webkit-font-smoothing: antialiased;
}

.store-workspace { width: 100%; margin: 0; display: grid; gap: 14px; }
.surface-panel { background: var(--surface); border: 1px solid var(--border); box-shadow: 0 1px 2px rgba(15, 23, 42, .04), 0 1px 3px rgba(15, 23, 42, .02); }
.toolbar { display: flex; align-items: center; justify-content: space-between; gap: 14px; padding: 14px; border-radius: 12px; }
.toolbar-filters, .toolbar-actions { display: flex; align-items: center; gap: 10px; min-width: 0; }
.toolbar-actions { flex-shrink: 0; }
.status-segments, .view-switch { display: inline-flex; align-items: center; padding: 3px; background: var(--subtle); border: 1px solid var(--border); border-radius: 10px; }
.segment-button, .view-switch button { min-height: 34px; border: 0; border-radius: 7px; padding: 0 11px; display: inline-flex; align-items: center; justify-content: center; gap: 7px; white-space: nowrap; color: var(--text-sub); background: transparent; cursor: pointer; font: inherit; font-size: 13px; transition: .15s ease; }
.segment-button:hover, .view-switch button:hover { color: var(--text-main); }
.segment-button.is-active, .view-switch button.is-active { color: var(--text-main); background: var(--card); box-shadow: 0 1px 2px rgba(15, 23, 42, .08); font-weight: 600; }
.count-pill { min-width: 22px; padding: 2px 7px; border-radius: 999px; color: var(--text-muted); background: var(--subtle); font-size: 11px; text-align: center; font-variant-numeric: tabular-nums; }
.segment-button.is-active .count-pill { color: var(--brand); background: var(--brand-soft); }
.status-dot, .toast-dot { width: 7px; height: 7px; flex: 0 0 auto; border-radius: 50%; }
.dot-active, .toast-dot { background: #10b981; }
.dot-inactive { background: #94a3b8; }
.search-box { height: 38px; width: clamp(220px, 26vw, 330px); padding: 0 10px; display: flex; align-items: center; gap: 8px; border: 1px solid var(--border); border-radius: 8px; color: var(--text-faint); background: var(--card); }
.search-box:focus-within { border-color: var(--brand); box-shadow: 0 0 0 3px var(--brand-soft); }
.search-box input { min-width: 0; flex: 1; border: 0; outline: 0; color: var(--text-main); background: transparent; font: inherit; font-size: 13px; }
.search-box input::placeholder { color: var(--text-faint); }
.search-box input::-webkit-search-cancel-button { display: none; }
.search-box button { width: 20px; height: 22px; padding: 0; display: grid; place-items: center; color: var(--text-faint); border: 0; background: transparent; cursor: pointer; }
.search-box button:hover { color: var(--text-main); }
.icon-button { width: 36px; height: 36px; display: inline-flex; align-items: center; justify-content: center; border: 1px solid var(--border); border-radius: 8px; color: var(--text-muted); background: var(--card); cursor: pointer; transition: .15s ease; }
.icon-button:hover:not(:disabled) { color: var(--text-main); background: var(--hover); border-color: var(--border-strong); }
.icon-button:disabled { opacity: .55; cursor: default; }
.view-switch { padding: 2px; border-radius: 8px; }
.view-switch button { min-height: 31px; padding: 0 10px; gap: 6px; font-size: 12px; }
.primary-button, .secondary-button, .confirm-button { min-height: 36px; padding: 0 14px; display: inline-flex; align-items: center; justify-content: center; gap: 7px; border-radius: 8px; font: inherit; font-size: 13px; font-weight: 600; white-space: nowrap; cursor: pointer; transition: background-color .15s ease, border-color .15s ease, color .15s ease; }
.primary-button { color: #fff; background: var(--brand); border: 1px solid var(--brand); }
.primary-button:hover { background: var(--brand-hover); border-color: var(--brand-hover); }
.secondary-button { color: var(--text-sub); background: var(--card); border: 1px solid var(--border); }
.secondary-button:hover { color: var(--text-main); background: var(--hover); border-color: var(--border-strong); }
.primary-button:disabled, .secondary-button:disabled, .confirm-button:disabled { opacity: .6; cursor: not-allowed; }
.store-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; align-items: stretch; }
.store-card { min-width: 0; min-height: 292px; padding: 18px; display: flex; flex-direction: column; justify-content: space-between; gap: 15px; border: 1px solid var(--border); border-radius: 12px; background: var(--surface); box-shadow: 0 1px 2px rgba(15, 23, 42, .04); transition: border-color .18s ease, box-shadow .18s ease, transform .18s ease, opacity .2s ease; }
.store-card:hover { transform: translateY(-2px); border-color: var(--border-strong); box-shadow: 0 10px 24px -10px rgba(15, 23, 42, .12), 0 2px 6px -2px rgba(15, 23, 42, .04); }
.store-card.is-disabled { opacity: .72; filter: saturate(.55); }
.card-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; }
.store-identity { min-width: 0; }
.identity-line { min-width: 0; display: flex; align-items: center; flex-wrap: wrap; gap: 7px; }
.identity-line h2 { max-width: 230px; margin: 0; overflow: hidden; color: var(--text-main); font-size: 17px; font-weight: 650; text-overflow: ellipsis; white-space: nowrap; }
.store-identity > p { margin: 6px 0 0; overflow: hidden; color: var(--text-muted); font-size: 12px; text-overflow: ellipsis; white-space: nowrap; }
.code-chip { padding: 4px 8px; color: var(--text-sub); background: var(--subtle); border: 1px solid var(--border); border-radius: 6px; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11px; }
.store-id { color: var(--text-faint); font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11px; }
.card-status { display: flex; align-items: center; gap: 8px; flex-shrink: 0; }
.status-badge { padding: 5px 9px; display: inline-flex; align-items: center; gap: 6px; border-radius: 999px; font-size: 11px; font-weight: 600; white-space: nowrap; }
.badge-active { color: #047857; background: rgba(14, 159, 118, .11); }
.badge-inactive { color: #64748b; background: #eef2f6; }
.switch-wrap { position: relative; width: 38px; height: 22px; display: inline-flex; flex: 0 0 auto; align-items: center; cursor: pointer; }
.switch-wrap input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; }
.switch-track { width: 38px; height: 21px; display: block; position: relative; border-radius: 999px; background: var(--border-strong); pointer-events: none; transition: background .18s ease; }
.switch-track::after { content: ''; width: 17px; height: 17px; position: absolute; top: 2px; left: 2px; border-radius: 50%; background: #fff; box-shadow: 0 1px 2px rgba(0, 0, 0, .18); transition: transform .18s ease; }
.switch-wrap input:checked + .switch-track { background: var(--brand); }
.switch-wrap input:checked + .switch-track::after { transform: translateX(17px); }
.switch-wrap input:focus-visible + .switch-track { outline: 3px solid var(--brand-soft); }
.preview-stage { padding: 13px; display: grid; gap: 11px; border: 1px solid var(--border-soft); border-radius: 11px; background: var(--subtle); }
.preview-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; color: var(--text-muted); font-size: 11px; font-weight: 600; }
.contrast-badge { padding: 4px 7px; border-radius: 999px; font-size: 10px; font-weight: 600; white-space: nowrap; }
.contrast-good { color: #047857; background: rgba(14, 159, 118, .11); }
.contrast-warn { color: #b45309; background: rgba(245, 158, 11, .14); }
.preview-row { min-width: 0; min-height: 43px; padding: 9px 11px; display: flex; align-items: center; justify-content: space-between; gap: 8px; overflow: hidden; border: 1px solid rgba(15, 23, 42, .12); border-radius: 8px; box-shadow: 0 1px 3px rgba(15, 23, 42, .05); font-size: 12px; }
.preview-row-label { min-width: 0; display: flex; align-items: center; gap: 7px; }
.preview-color-bar { width: 3px; height: 15px; flex: 0 0 auto; border-radius: 4px; background: currentColor; opacity: .45; }
.preview-row-label strong { max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.preview-row-caption { overflow: hidden; opacity: .78; text-overflow: ellipsis; white-space: nowrap; }
.preview-amount { flex: 0 0 auto; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-weight: 650; font-size: 12px; }
.color-values { display: flex; flex-wrap: wrap; gap: 7px; }
.color-values button { min-height: 28px; padding: 4px 8px; display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--border); border-radius: 6px; color: var(--text-sub); background: var(--card); cursor: pointer; transition: .14s ease; }
.color-values button:hover, .table-color-preview button:hover { color: var(--brand); border-color: var(--brand); background: var(--brand-soft); }
.color-swatch { width: 11px; height: 11px; border: 1px solid rgba(0, 0, 0, .15); border-radius: 3px; }
.color-label { color: var(--text-faint); font-size: 10px; }
.color-values code, .table-color-preview button { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 10px; }
.card-footer { padding-top: 8px; display: flex; align-items: center; justify-content: space-between; gap: 8px; border-top: 1px solid var(--border-soft); }
.created-date { display: grid; gap: 4px; color: var(--text-faint); font-size: 10px; }
.created-date strong { color: var(--text-muted); font-size: 11px; font-weight: 500; font-variant-numeric: tabular-nums; }
.card-actions, .table-actions { display: inline-flex; align-items: center; gap: 5px; }
.card-actions button { width: 30px; height: 29px; display: inline-flex; align-items: center; justify-content: center; border: 1px solid transparent; border-radius: 8px; color: var(--text-muted); background: transparent; cursor: pointer; transition: .14s ease; }
.card-actions button:hover { color: var(--text-main); background: var(--hover); border-color: var(--border); }
.card-actions button.danger-action:hover, .danger-icon-button:hover { color: #b91c1c; background: rgba(220, 38, 38, .08); border-color: rgba(220, 38, 38, .24); }
.ghost-add-card { min-height: 292px; padding: 20px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; border: 1.5px dashed var(--border-strong); border-radius: 12px; color: var(--text-muted); background: transparent; cursor: pointer; transition: .18s ease; }
.ghost-add-card:hover { color: var(--brand); border-color: var(--brand); background: var(--brand-soft); }
.ghost-add-card strong { color: inherit; font-size: 14px; }
.ghost-add-card > span:last-child { color: var(--text-faint); font-size: 11px; }
.ghost-add-icon { width: 40px; height: 40px; display: grid; place-items: center; border: 1px solid var(--border); border-radius: 50%; background: var(--surface); }
.table-panel { overflow: hidden; border-radius: 12px; }
.table-scroll { overflow-x: auto; }
.store-table { width: 100%; min-width: 900px; border-collapse: separate; border-spacing: 0; }
.store-table th { padding: 13px 16px; color: var(--text-muted); background: var(--subtle); border-bottom: 1px solid var(--border); font-size: 12px; font-weight: 600; text-align: left; white-space: nowrap; }
.store-table td { padding: 14px 16px; color: var(--text-sub); border-bottom: 1px solid var(--border-soft); font-size: 13px; vertical-align: middle; }
.store-table tbody tr:last-child td { border-bottom: 0; }
.store-table tbody tr:hover td { background: var(--hover); }
.store-table tbody tr.is-disabled-row td { color: var(--text-muted); }
.table-code, .table-color-preview { display: flex; align-items: center; gap: 7px; white-space: nowrap; }
.table-code > span { color: var(--text-faint); font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 11px; }
.table-store-name { color: var(--text-main); font-weight: 600; white-space: nowrap; }
.sample-pill { padding: 5px 9px; border: 1px solid rgba(0, 0, 0, .1); border-radius: 6px; font-size: 11px; font-weight: 600; }
.table-color-preview button { padding: 3px 5px; color: var(--text-muted); border: 1px solid var(--border); border-radius: 5px; background: var(--card); cursor: pointer; }
.remark-cell { max-width: 220px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.date-cell { color: var(--text-muted) !important; font-size: 12px !important; white-space: nowrap; font-variant-numeric: tabular-nums; }
.center-cell { text-align: center !important; }
.right-cell { text-align: right !important; white-space: nowrap; }
.edit-text-button { min-height: 32px; padding: 0 11px; color: var(--text-sub); border: 1px solid var(--border); border-radius: 6px; background: var(--card); font: inherit; font-size: 12px; cursor: pointer; }
.edit-text-button:hover { color: var(--brand); border-color: var(--brand); }
.danger-icon-button { width: 32px; height: 32px; }
.empty-panel { min-height: 230px; padding: 32px 20px; display: flex; flex-direction: column; align-items: center; justify-content: center; border-radius: 12px; color: var(--text-faint); text-align: center; }
.empty-panel strong { margin-top: 10px; color: var(--text-sub); font-size: 15px; }
.empty-panel p { margin: 5px 0 13px; color: var(--text-muted); font-size: 13px; }
.empty-panel > .primary-button, .empty-panel > .secondary-button { margin-top: 4px; }
.error-banner { padding: 11px 14px; display: flex; align-items: center; justify-content: space-between; gap: 12px; color: #991b1b; border: 1px solid rgba(220, 38, 38, .2); border-radius: 9px; background: rgba(220, 38, 38, .06); font-size: 13px; }
.error-banner button { color: #991b1b; border: 0; background: transparent; font: inherit; font-weight: 600; cursor: pointer; }
.rules-panel { overflow: hidden; border-radius: 12px; }
.rules-heading { min-height: 48px; padding: 0 16px; display: flex; align-items: center; justify-content: space-between; gap: 10px; border-bottom: 1px solid var(--border-soft); }
.rules-heading > div, .rules-heading button { display: inline-flex; align-items: center; gap: 7px; }
.rules-heading > div { color: var(--text-sub); font-size: 13px; }
.rules-heading > div svg { color: var(--brand); }
.rules-heading button { padding: 5px 0 5px 8px; color: var(--text-muted); border: 0; background: transparent; font: inherit; font-size: 12px; cursor: pointer; }
.rules-heading button:hover { color: var(--text-main); }
.rules-heading button svg { transition: transform .16s ease; }
.rules-heading button svg.rotated { transform: rotate(180deg); }
.rules-grid { padding: 16px; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.rule-item { display: flex; align-items: flex-start; gap: 10px; color: var(--text-sub); font-size: 12px; line-height: 1.6; }
.rule-item p { margin: 0; }
.rule-item strong { display: block; margin-bottom: 3px; color: var(--text-main); font-size: 12px; }
.rule-icon { width: 30px; height: 30px; display: grid; place-items: center; flex: 0 0 auto; border: 1px solid var(--border); border-radius: 8px; color: var(--text-muted); background: var(--subtle); }
.dialog-scrim { position: fixed; inset: 0; z-index: 1100; padding: 18px; display: grid; place-items: center; background: rgba(15, 23, 42, .44); }
.action-dialog { width: min(100%, 410px); padding: 20px; display: grid; grid-template-columns: auto 1fr; gap: 12px; border: 1px solid var(--border); border-radius: 16px; background: var(--surface); box-shadow: 0 24px 48px -12px rgba(15, 23, 42, .22); }
.dialog-icon { width: 39px; height: 39px; display: grid; place-items: center; border-radius: 12px; }
.dialog-icon-danger { color: #b91c1c; background: rgba(220, 38, 38, .09); }
.dialog-icon-warning { color: #b45309; background: rgba(245, 158, 11, .13); }
.dialog-copy h2 { margin: 1px 0 5px; color: var(--text-main); font-size: 14px; font-weight: 650; }
.dialog-copy p { margin: 0; color: var(--text-muted); font-size: 11px; line-height: 1.6; }
.dialog-actions { grid-column: 1 / -1; padding-top: 5px; display: flex; justify-content: flex-end; gap: 8px; }
.confirm-button { color: #fff; border: 1px solid transparent; }
.confirm-danger { background: #dc2626; }
.confirm-danger:hover { background: #b91c1c; }
.confirm-warning { color: #92400e; border-color: rgba(245, 158, 11, .32); background: rgba(245, 158, 11, .13); }
.confirm-warning:hover { background: rgba(245, 158, 11, .2); }
.store-toast { position: fixed; right: 22px; bottom: 22px; z-index: 1200; max-width: min(420px, calc(100vw - 32px)); padding: 11px 14px; display: flex; align-items: center; gap: 9px; color: var(--text-main); border: 1px solid var(--border); border-radius: 11px; background: var(--surface); box-shadow: 0 10px 28px rgba(15, 23, 42, .14); font-size: 12px; }
.store-toast.toast-error { color: #991b1b; border-color: rgba(220, 38, 38, .22); }
.toast-error .toast-dot { background: #dc2626; }
.toast-enter-active, .toast-leave-active { transition: opacity .18s ease, transform .18s ease; }
.toast-enter-from, .toast-leave-to { opacity: 0; transform: translateY(6px); }
.spinning { animation: spin .9s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

@media (max-width: 1050px) {
  .store-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 780px) {
  .store-management-page { padding: 14px; }
  .toolbar { align-items: stretch; flex-direction: column; }
  .toolbar-filters { flex-wrap: wrap; }
  .toolbar-actions { justify-content: flex-end; }
  .search-box { flex: 1; width: auto; }
  .store-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .rules-grid { grid-template-columns: 1fr; gap: 12px; }
}
@media (max-width: 560px) {
  .store-management-page { padding: 10px; }
  .toolbar-filters { align-items: stretch; flex-direction: column; }
  .status-segments { justify-content: space-between; }
  .segment-button { padding: 0 8px; }
  .toolbar-actions { flex-wrap: wrap; }
  .refresh-button { margin-right: auto; }
  .store-grid { grid-template-columns: 1fr; }
  .store-card, .ghost-add-card { min-height: 0; }
  .identity-line h2 { max-width: 150px; }
  .preview-row-caption { display: none; }
  .rules-grid { padding: 12px; }
}
</style>
