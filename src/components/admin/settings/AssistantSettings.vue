<template>
  <SettingsPanel :section="section" :badge="badge" :tone="tone" :busy="loading || saving">
    <div class="sc-stack">
      <div v-if="loaded" class="sc-row sc-card">
        <div class="sc-row-copy">
          <div class="sc-row-title">
            固固助手（GuGu AI）
            <span class="sc-chip" :class="{ 'is-ok': activeConfigured }">{{ activeConfigured ? '已启用' : '未启用' }}</span>
          </div>
          <p class="sc-hint">{{ activeConfigured ? '当前聊天使用 ' + activeProviderName + '。' : '验证并保存服务商配置后，员工才可使用固固助手。' }}</p>
        </div>
      </div>

      <p v-if="loading" class="sc-empty">正在读取服务商配置…</p>
      <form v-else-if="loaded" id="settings-ai-form" class="sc-stack" autocomplete="off" @submit.prevent="save">
        <fieldset class="sc-stack" :disabled="!canEdit || saving" style="border: 0; padding: 0; margin: 0; min-width: 0">
        <label>
          <span class="sc-field-label">服务商</span>
          <select v-model="form.provider" class="sc-field" :disabled="saving" @change="changeProvider">
            <option v-for="provider in providers" :key="provider.id" :value="provider.id">{{ provider.name }}</option>
          </select>
        </label>
        <div class="sc-grid ai-fields">
          <label>
            <span class="sc-field-label">API Endpoint</span>
            <input v-model.trim="form.baseUrl" class="sc-field sc-mono" type="url" placeholder="https://…" required spellcheck="false" :disabled="saving">
          </label>
          <label>
            <span class="sc-field-label">默认模型</span>
            <input v-model.trim="form.model" class="sc-field sc-mono" type="text" required spellcheck="false" :placeholder="selected?.modelPlaceholder || '输入模型 ID'" :disabled="saving">
          </label>
        </div>
        <div>
          <label class="sc-field-label" for="settings-ai-key">API Key</label>
          <div class="ai-key">
            <input
              id="settings-ai-key" v-model="form.apiKey" class="sc-field sc-mono" :type="showKey ? 'text' : 'password'"
              :placeholder="saved?.maskedApiKey || '输入接口密钥'" autocomplete="new-password"
              spellcheck="false" maxlength="512" aria-describedby="settings-ai-key-hint" :disabled="saving"
            >
            <button class="sc-button is-quiet" type="button" aria-label="显示输入的 API 密钥" :aria-pressed="showKey" @click="showKey = !showKey">
              <component :is="showKey ? EyeOff : Eye" :size="16" aria-hidden="true" />
            </button>
          </div>
          <p id="settings-ai-key-hint" class="sc-hint">
            {{ needsKey ? '请填写密钥。接口地址变更时不能沿用已保存的密钥。' : '留空沿用已保存的密钥；系统不会返回完整密钥。' }}
          </p>
        </div>
        </fieldset>
      </form>
      <p v-if="error" class="sc-notice is-error" role="alert">{{ error }}</p>
    </div>

    <template #status>{{ status }}</template>
    <template #actions>
      <template v-if="loaded">
        <button v-if="canEdit && (saved?.configured || saved?.configurationError)" class="sc-button is-danger" type="button" :disabled="saving || loading" @click="clear">
          <Trash2 :size="14" aria-hidden="true" />清除密钥
        </button>
        <button v-if="canEdit" class="sc-button is-primary" type="submit" form="settings-ai-form" :disabled="saving || loading || !canSave">
          {{ saving ? '处理中…' : '验证并启用' }}
        </button>
      </template>
      <button v-else-if="!loading" class="sc-button" type="button" @click="load(form.provider || undefined)">重新读取</button>
    </template>
  </SettingsPanel>
</template>

<script setup>
import { computed, onDeactivated, onMounted, reactive, ref, watch } from 'vue'
import { Eye, EyeOff, Trash2 } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import SettingsPanel from './SettingsPanel.vue'

const props = defineProps({ section: { type: Object, required: true } })
const user = useUserStore()
const canEdit = computed(() => user.hasPerm('admin.system.settings.ai.edit'))
const emit = defineEmits(['update-badge'])
const endpoint = '/settings/ai'
const form = reactive({ provider: '', baseUrl: '', model: '', apiKey: '' })
const saved = ref(null)
const providers = ref([])
const activeProvider = ref('')
const activeConfigured = ref(false)
const loaded = ref(false)
const loading = ref(true)
const saving = ref(false)
const showKey = ref(false)
const error = ref('')
const notice = ref('')
const selected = computed(() => providers.value.find(item => item.id === form.provider))
const activeProviderName = computed(() => providers.value.find(item => item.id === activeProvider.value)?.name || activeProvider.value)
const needsKey = computed(() => !saved.value?.configured || form.baseUrl !== saved.value.baseUrl)
const canSave = computed(() => form.baseUrl && form.model && (form.apiKey.trim() || !needsKey.value))
const changed = computed(() => saved.value && (form.apiKey || form.baseUrl !== saved.value.baseUrl || form.model !== saved.value.model))
const badge = computed(() => loading.value ? '读取中' : !loaded.value ? '读取失败' : activeConfigured.value ? '已启用' : '未配置')
const tone = computed(() => error.value ? 'error' : changed.value ? 'warn' : activeConfigured.value ? 'ok' : '')
const status = computed(() => loading.value ? '正在读取 AI 配置…' : saving.value ? '正在处理服务商配置…'
  : !loaded.value ? '未能读取 AI 配置' : changed.value ? '有未保存的更改'
    : notice.value || (saved.value?.configured ? '当前服务商已保存密钥' : '当前服务商尚未保存密钥'))

watch(badge, value => emit('update-badge', props.section.id, value), { immediate: true })

function applyResponse(response) {
  const data = response?.data
  if (!response?.success || !data?.provider || !Array.isArray(data.providers)) {
    throw new Error(response?.message || 'AI 配置响应无效')
  }
  saved.value = data
  Object.assign(form, { provider: data.provider, baseUrl: data.baseUrl || '', model: data.model || '', apiKey: '' })
  providers.value = data.providers
  activeProvider.value = data.activeProvider || ''
  activeConfigured.value = Boolean(data.activeConfigured)
  showKey.value = false
  loaded.value = true
  error.value = data.configurationError || ''
}

async function load(provider) {
  loading.value = true
  loaded.value = false
  error.value = notice.value = ''
  try {
    applyResponse(await request.get(endpoint, { params: provider ? { provider } : undefined }))
  } catch (failure) {
    error.value = failure?.response?.data?.message || failure.message || '固固助手配置读取失败'
  } finally {
    loading.value = false
  }
}

function changeProvider() {
  if (changed.value && !window.confirm('切换服务商将丢弃当前服务商未保存的更改，继续切换吗？')) {
    form.provider = saved.value.provider
    return
  }
  form.apiKey = ''
  showKey.value = false
  load(form.provider)
}

async function update(payload, timeout) {
  if (!canEdit.value) return
  if (!loaded.value || loading.value || saving.value) return
  saving.value = true
  error.value = notice.value = ''
  try {
    const response = await request.put(endpoint, payload, { timeout })
    applyResponse(response)
    notice.value = response.message
  } catch (failure) {
    error.value = failure?.response?.data?.message || failure.message || '固固助手配置保存失败'
  } finally {
    saving.value = false
  }
}

function save() {
  if (!canSave.value) return
  update({ ...form, apiKey: form.apiKey.trim() }, 75000)
}

function clear() {
  if (!window.confirm(`确定清除 ${selected.value?.name || '当前服务商'} 的 API 密钥吗？如果它是当前启用的服务商，固固助手将无法继续使用。`)) return
  update({ provider: form.provider, clear: true }, 10000)
}

onMounted(() => load())
onDeactivated(() => { showKey.value = false })
</script>

<style scoped>
.ai-fields { grid-template-columns: repeat(auto-fit, minmax(min(240px, 100%), 1fr)); }
.ai-key { display: flex; align-items: center; position: relative; }
.ai-key input { padding-right: 42px; }
.ai-key button { position: absolute; right: 3px; min-height: 29px; padding: 0 9px; }
</style>
