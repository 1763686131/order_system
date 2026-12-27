<template>
  <SettingsPanel :section="section" :tone="tone" :busy="loading || saving">
    <form v-if="saved" id="settings-paths-form" class="sc-stack" @submit.prevent="save">
      <div class="sc-grid path-grid">
        <div v-for="item in fields" :key="item.key" class="path-card sc-card">
          <div class="path-heading">
            <div>
              <label :for="'settings-' + item.key" class="sc-row-title">{{ item.title }}</label>
              <p :id="'settings-hint-' + item.key" class="sc-hint">{{ item.hint }}</p>
            </div>
            <span v-if="results[item.key]" class="sc-chip" :class="'is-' + results[item.key].tone" role="status">
              {{ results[item.key].label }}
            </span>
          </div>
          <div class="path-inputs">
            <input
              :id="'settings-' + item.key"
              v-model="form[item.key]"
              class="sc-field sc-mono"
              type="text"
              spellcheck="false"
              autocomplete="off"
              :placeholder="item.key === 'reportPath' ? reportDefault : undefined"
              :aria-describedby="'settings-hint-' + item.key"
              :disabled="saving || !canEdit"
              @input="delete results[item.key]"
            >
            <button
              class="sc-button" type="button" aria-haspopup="dialog" :aria-label="'选择目录：' + item.title"
              :disabled="saving || !canEdit" @click="openBrowser(item)"
            >
              选择目录
            </button>
            <button
              class="sc-button" type="button" :disabled="pending.has(item.key) || saving"
              :aria-label="'测试' + item.title" @click="testPath(item)"
            >
              <Activity :size="14" aria-hidden="true" />{{ pending.has(item.key) ? '测试中' : '测试' }}
            </button>
          </div>
          <p v-if="results[item.key]?.detail" class="sc-hint">{{ results[item.key].detail }}</p>
        </div>
      </div>
    </form>
    <p v-if="loading" class="sc-empty">正在读取存储路径…</p>
    <p v-if="error" class="sc-notice is-error" :class="{ 'path-notice': saved }" role="alert">{{ error }}</p>

    <template #status>{{ status }}</template>
    <template #actions>
      <template v-if="saved">
        <button class="sc-button is-quiet" type="button" :disabled="saving || pending.size > 0" @click="testAll">一键测试全部</button>
        <button v-if="canEdit" class="sc-button is-primary" type="submit" form="settings-paths-form" :disabled="saving || !changed || pending.size > 0">
          {{ saving ? '保存中…' : '保存路径配置' }}
        </button>
      </template>
      <button v-else-if="!loading" class="sc-button" type="button" @click="load">重新读取</button>
    </template>

    <dialog ref="dialog" class="sc-dialog" aria-labelledby="settings-directory-title" @close="stopBrowsing">
      <header class="sc-heading">
        <div class="sc-heading-icon"><Folder :size="22" aria-hidden="true" /></div>
        <div class="sc-heading-copy">
          <h3 id="settings-directory-title">选择服务器目录</h3>
          <p class="sc-hint">{{ browser.target?.title }}</p>
        </div>
        <button class="sc-button is-quiet" type="button" aria-label="关闭目录选择" @click="dialog.close()"><X :size="17" /></button>
      </header>
      <div class="sc-body sc-stack" :aria-busy="browser.loading">
        <div v-if="browser.path" class="directory-toolbar">
          <code>{{ browser.path }}</code>
          <button v-if="browser.path" class="sc-button" type="button" :disabled="browser.loading" @click="browse(browser.parentPath)">
            <ArrowUp :size="14" aria-hidden="true" />上一级
          </button>
        </div>
        <p class="sc-hint" role="status">{{ browser.loading ? '正在读取目录…' : browser.message }}</p>
        <div v-if="!browser.loading && browser.items.length" class="sc-card directory-list">
          <button v-for="folder in browser.items" :key="folder.path" class="directory-item" type="button" @click="browse(folder.path)">
            <Folder :size="16" aria-hidden="true" /> <span>{{ folder.name }}</span> <ChevronRight :size="14" aria-hidden="true" />
          </button>
        </div>
      </div>
      <footer class="sc-footer">
        <div class="sc-actions">
          <button class="sc-button" type="button" @click="dialog.close()">取消</button>
          <button class="sc-button is-primary" type="button" :disabled="browser.loading || !browser.selectable || saving" @click="useDirectory">
            使用当前目录
          </button>
        </div>
      </footer>
    </dialog>
  </SettingsPanel>
</template>

<script setup>
import { computed, onDeactivated, onMounted, reactive, ref } from 'vue'
import { Activity, ArrowUp, ChevronRight, Folder, X } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import SettingsPanel from './SettingsPanel.vue'

defineProps({ section: { type: Object, required: true } })
const user = useUserStore()
const canEdit = computed(() => user.hasPerm('admin.system.settings.paths.edit'))

const fields = [
  { key: 'reportPath', title: '检测报告文件路径', hint: '存储检测报告，留空恢复部署默认目录', readOnly: true },
  { key: 'documentPath', title: '公司资料文件路径', hint: '存放合同、资质等公司文档' },
  { key: 'receiptPath', title: '回单上传路径', hint: '客户回执单据的上传目录' },
  { key: 'receiptAttachmentPath', title: '收款单附件路径', hint: '收款单附件的服务器存储目录' },
  { key: 'paymentAttachmentPath', title: '付款单附件路径', hint: '供应商付款单附件的服务器存储目录' },
  { key: 'bankCardBgPath', title: '银行卡背景图路径', hint: '银行卡背景图片的上传目录' },
  { key: 'bankIconPath', title: '银行图标路径', hint: '银行 LOGO 图标的上传目录' },
  { key: 'databaseBackupPath', title: '系统备份路径', hint: '定期备份 order_system.db 的服务器目录，默认 /app/Backup/data' }
]
const defaultDatabaseBackupPath = '/app/Backup/data'
const form = reactive({})
const results = reactive({})
const pending = reactive(new Set())
const saved = ref(null)
const reportDefault = ref('')
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const changed = computed(() => saved.value && fields.some(({ key }) => form[key].trim() !== saved.value[key].trim()))
const savedNotice = ref('')
const tone = computed(() => error.value ? 'error' : changed.value ? 'warn' : saved.value ? 'ok' : '')
const status = computed(() => loading.value ? '正在读取路径…' : !saved.value ? '未能同步路径'
  : changed.value ? '有未保存的路径更改' : savedNotice.value || '共 8 项存储路径 · 建议修改后先测试连通性')

function explainStatus(data, readOnly) {
  if (!data?.is_directory || !data?.readable) {
    return { tone: 'error', label: '不可用', detail: data?.message || '无法读取目录' }
  }
  return data.writable
    ? { tone: 'ok', label: '✓ 目录可读写' }
    : { tone: readOnly ? 'ok' : 'warn', label: '仅可读', detail: readOnly ? '' : '服务器没有此目录的写入权限' }
}

function applyResponse(response) {
  const data = response?.data
  const requiredFields = fields.filter(({ key }) => key !== 'databaseBackupPath')
  if (!response?.success || requiredFields.some(({ key }) => typeof data?.[key] !== 'string')) {
    throw new Error(response?.message || '路径配置响应无效')
  }
  const responseData = {
    ...data,
    databaseBackupPath: typeof data.databaseBackupPath === 'string' ? data.databaseBackupPath : defaultDatabaseBackupPath
  }
  saved.value = Object.fromEntries(fields.map(({ key }) => [key, responseData[key]]))
  for (const { key } of fields) if (form[key] !== data[key]) delete results[key]
  Object.assign(form, saved.value)
  if (typeof data.reportPathDefault === 'string') reportDefault.value = data.reportPathDefault
  if (data.reportStatus) results.reportPath = explainStatus(data.reportStatus, true)
  if (data.bankCardBgStatus) results.bankCardBgPath = explainStatus(data.bankCardBgStatus)
  if (data.bankIconStatus) results.bankIconPath = explainStatus(data.bankIconStatus)
  if (data.databaseBackupStatus) results.databaseBackupPath = explainStatus(data.databaseBackupStatus)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    applyResponse(await request.get('/settings/paths'))
  } catch (failure) {
    error.value = failure?.response?.data?.message || failure.message || '路径配置读取失败'
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!canEdit.value) return
  if (!changed.value || saving.value || pending.size) return
  saving.value = true
  savedNotice.value = error.value = ''
  try {
    const payload = Object.fromEntries(fields.map(({ key }) => [key, form[key].trim()]))
    const response = await request.put('/settings/paths', payload)
    applyResponse(response)
    savedNotice.value = response.message || '路径配置已保存'
  } catch (failure) {
    error.value = failure?.response?.data?.message || failure.message || '路径配置保存失败'
  } finally {
    saving.value = false
  }
}

async function testPath({ key, readOnly }) {
  if (pending.has(key) || saving.value) return
  const input = form[key]
  const path = input.trim() || (readOnly ? reportDefault.value : '')
  pending.add(key)
  delete results[key]
  try {
    const response = await request.post('/settings/paths/test', { path })
    if (form[key] === input) results[key] = explainStatus(response?.data, readOnly)
  } catch (failure) {
    if (form[key] === input) {
      results[key] = { tone: 'error', label: '测试失败', detail: failure?.response?.data?.message || '服务器无响应，请重试' }
    }
  } finally {
    pending.delete(key)
  }
}

function testAll() {
  return Promise.all(fields.map(testPath))
}

const dialog = ref(null)
const browser = reactive({ target: null, path: '', parentPath: '', items: [], message: '', loading: false, selectable: false })
let browseVersion = 0

async function browse(path = '') {
  const version = ++browseVersion
  browser.loading = true
  browser.selectable = false
  browser.items = []
  try {
    const response = await request.get('/settings/directories', { params: path ? { path } : undefined })
    if (version !== browseVersion) return
    if (!response?.success || !response.data) throw new Error(response?.message || '读取目录失败')
    const data = response.data
    Object.assign(browser, {
      path: data.path || '', parentPath: data.parent_path || '', items: data.directories || [],
      message: data.message || '', selectable: Boolean(data.path && data.message === '读取成功')
    })
  } catch (failure) {
    if (version === browseVersion) browser.message = failure?.response?.data?.message || failure.message || '读取目录失败'
  } finally {
    if (version === browseVersion) browser.loading = false
  }
}

function openBrowser(item) {
  browser.target = item
  browser.path = browser.parentPath = ''
  dialog.value.showModal()
  browse()
}

function stopBrowsing() {
  // The native close event may arrive after another field has reopened the dialog.
  if (dialog.value?.open) return
  browseVersion++
  browser.target = null
}

function useDirectory() {
  if (!canEdit.value) return
  const key = browser.target?.key
  if (!key || !browser.selectable || browser.loading || saving.value) return
  form[key] = browser.path
  delete results[key]
  dialog.value.close()
}

onMounted(load)
onDeactivated(() => { if (dialog.value?.open) dialog.value.close() })
</script>

<style scoped>
.path-grid { grid-template-columns: repeat(auto-fit, minmax(min(100%, max(355px, calc((100% - 15px) / 2))), 1fr)); }
.path-card { padding: 14px 16px; background: var(--sc-subtle); min-width: 0; }
.path-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 4px 8px; margin-bottom: 8px; }
.path-inputs { display: flex; flex-wrap: wrap; gap: 6px; }
.path-inputs .sc-field { flex: 1 0 125px; width: auto; }
.path-inputs .sc-button { padding-inline: 9px; }
.path-notice { margin-top: 12px; }
.directory-toolbar { display: flex; gap: 8px; align-items: center; justify-content: space-between; }
.directory-toolbar code { overflow-wrap: anywhere; min-width: 0; }
.directory-list { max-height: 280px; overflow: auto; }
.directory-item { display: flex; width: 100%; align-items: center; gap: 8px; padding: 9px 12px; border: 0; background: transparent; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.directory-item + .directory-item { border-top: 1px solid var(--sc-line); }
.directory-item:hover { background: var(--sc-mint); }
.directory-item:focus-visible { outline-offset: -2px; }
.directory-item span { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.directory-item svg { flex: none; }
</style>
