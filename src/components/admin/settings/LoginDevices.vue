<template>
  <SettingsPanel :section="section" :badge="badge" :tone="tone" :busy="busy">
    <div class="sc-stack">
      <div class="device-toolbar">
        <div class="device-filters" role="group" aria-label="筛选会话状态">
          <button
            v-for="item in filters" :key="item.id" type="button" class="sc-button"
            :class="{ 'is-current': filter === item.id }" :aria-pressed="filter === item.id"
            @click="filter = item.id"
          >
            {{ item.label }}<span v-if="loaded" class="sc-chip">{{ counts[item.id] }}</span>
          </button>
        </div>
        <div class="device-tools">
          <label class="device-search">
            <Search :size="15" aria-hidden="true" />
            <input v-model.trim="keyword" class="sc-field" type="search" placeholder="搜索设备、账号或 IP" aria-label="搜索设备、账号或 IP">
          </label>
          <button class="sc-button" type="button" :disabled="busy" @click="refresh">
            <RefreshCw :size="14" aria-hidden="true" /> 刷新
          </button>
        </div>
      </div>

      <p v-if="error" class="sc-notice is-error" role="alert">{{ error }}</p>
      <p v-if="loading && !loaded" class="sc-empty">正在读取登录设备…</p>
      <template v-else-if="loaded">
        <div v-if="matching.length" class="device-table sc-card" role="region" aria-label="登录设备列表" tabindex="0">
          <table>
            <thead>
              <tr>
                <th scope="col">设备</th>
                <th scope="col">账号 / IP</th>
                <th scope="col">最近活动</th>
                <th scope="col">会话时间</th>
                <th scope="col">状态</th>
                <th scope="col">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="device in visibleDevices" :key="device.id">
                <td>
                  <div class="sc-row-title">
                    {{ device.deviceName || '未命名设备' }}
                    <span v-if="device.currentSession" class="sc-chip is-ok">当前设备</span>
                  </div>
                  <small>{{ deviceDescription(device) }}</small>
                </td>
                <td>
                  {{ device.displayName || device.username || '—' }}
                  <small v-if="device.username && device.displayName && device.username !== device.displayName">{{ device.username }}</small>
                  <small class="sc-mono">{{ device.ipAddress || '—' }}</small>
                </td>
                <td class="device-time">{{ formatTime(device.lastSeenAt) }}</td>
                <td class="device-time">
                  登录 {{ formatTime(device.createdAt) }}
                  <small>到期 {{ formatTime(device.expiresAt) }}</small>
                </td>
                <td><span class="sc-chip" :class="statusStyle[device.status]?.tone">{{ statusStyle[device.status]?.label || '未知' }}</span></td>
                <td>
                  <div class="device-actions">
                    <button v-if="device.status === 'active'" class="sc-button" type="button" :disabled="busy" @click="changeSession(device, 'revoke')">
                      撤销登录
                    </button>
                    <button class="sc-button is-danger" type="button" :disabled="busy" @click="changeSession(device, 'delete')">
                      删除记录
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="sc-empty">{{ devices.length ? '没有匹配的登录设备。' : '暂无登录设备记录。' }}</p>
      </template>
    </div>

    <template #status>{{ footer }}</template>
    <template v-if="pageCount > 1" #actions>
      <button class="sc-button" type="button" :disabled="page === 1" aria-label="上一页" @click="page--"><ChevronLeft :size="16" /></button>
      <span class="sc-hint device-page-text">第 {{ page }} / {{ pageCount }} 页</span>
      <button class="sc-button" type="button" :disabled="page === pageCount" aria-label="下一页" @click="page++"><ChevronRight :size="16" /></button>
    </template>
  </SettingsPanel>
</template>

<script setup>
import { computed, onActivated, ref, watch } from 'vue'
import { ChevronLeft, ChevronRight, RefreshCw, Search } from '@lucide/vue'
import { useRouter } from 'vue-router'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import SettingsPanel from './SettingsPanel.vue'

const props = defineProps({ section: { type: Object, required: true } })
const emit = defineEmits(['update-badge'])
const router = useRouter()
const user = useUserStore()
const endpoint = '/settings/login-devices'
const devices = ref([])
const loaded = ref(false)
const loading = ref(false)
const updating = ref(false)
const error = ref('')
const notice = ref('')
const filter = ref('all')
const keyword = ref('')
const page = ref(1)
const pageSize = 20
const filters = [
  { id: 'all', label: '全部' }, { id: 'active', label: '有效' },
  { id: 'expired', label: '已过期' }, { id: 'revoked', label: '已撤销' }
]
const statusStyle = {
  active: { label: '会话有效', tone: 'is-ok' },
  expired: { label: '已过期', tone: '' },
  revoked: { label: '已撤销', tone: 'is-warn' }
}
const counts = computed(() => {
  const result = { all: devices.value.length, active: 0, expired: 0, revoked: 0 }
  for (const device of devices.value) {
    if (Object.hasOwn(statusStyle, device.status)) result[device.status]++
  }
  return result
})
const matching = computed(() => {
  const term = keyword.value.toLowerCase()
  return devices.value.filter(device =>
    (filter.value === 'all' || device.status === filter.value) &&
    (!term || [device.deviceName, device.username, device.displayName, device.ipAddress, device.browser, device.operatingSystem]
      .some(value => String(value || '').toLowerCase().includes(term)))
  )
})
const pageCount = computed(() => Math.max(1, Math.ceil(matching.value.length / pageSize)))
const visibleDevices = computed(() => matching.value.slice((page.value - 1) * pageSize, page.value * pageSize))
const busy = computed(() => loading.value || updating.value)
const badge = computed(() => loaded.value ? counts.value.active + ' 个有效' : '')
const tone = computed(() => error.value ? 'error' : loaded.value ? 'ok' : '')
const footer = computed(() => {
  if (loading.value) return '正在更新设备会话…'
  if (updating.value) return '正在处理会话…'
  if (error.value) return loaded.value ? '上次读取或操作未成功' : '未能同步设备会话'
  const summary = `共 ${counts.value.all} 条记录 · ${counts.value.active} 个有效会话`
  return notice.value ? `${notice.value} · ${summary}`
    : matching.value.length !== counts.value.all ? `匹配 ${matching.value.length} 条 · ${summary}` : summary
})

watch([filter, keyword], () => { page.value = 1 })
watch(pageCount, count => { if (page.value > count) page.value = count })
watch(badge, value => emit('update-badge', props.section.id, value), { immediate: true })
watch(() => user.isSuperAdmin, allowed => {
  if (!allowed) {
    devices.value = []
    loaded.value = false
    filter.value = 'all'
    keyword.value = ''
    error.value = notice.value = ''
  }
})

const dateFormat = new Intl.DateTimeFormat('zh-CN', {
  year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
})

function formatTime(value) {
  if (!value) return '—'
  const normalized = String(value).replace(' ', 'T')
  const date = new Date(/(?:Z|[+-]\d{2}:?\d{2})$/i.test(normalized) ? normalized : normalized + 'Z')
  return Number.isNaN(date.getTime()) ? value : dateFormat.format(date)
}

function deviceDescription(device) {
  return [device.sessionKind === 'touch' ? '触屏端' : '后台管理', device.browser, device.operatingSystem].filter(Boolean).join(' · ')
}

async function load() {
  if (!user.isSuperAdmin || loading.value) return
  loading.value = true
  error.value = ''
  try {
    const response = await request.get(endpoint)
    if (!response?.success || !Array.isArray(response.data)) throw new Error('设备会话响应无效')
    if (user.isSuperAdmin) {
      devices.value = response.data
      loaded.value = true
    }
  } catch (failure) {
    if ([401, 403].includes(failure?.response?.status)) {
      devices.value = []
      loaded.value = false
    }
    error.value = failure?.response?.data?.message || '登录设备读取失败，请重试。'
  } finally {
    loading.value = false
  }
}

function refresh() {
  notice.value = ''
  return load()
}

async function changeSession(device, action) {
  if (busy.value || !user.isSuperAdmin) return
  const revoke = action === 'revoke'
  const name = device.deviceName || '该设备'
  const impact = device.currentSession ? '当前页面将退出登录。'
    : !revoke && device.status === 'active' ? '该设备的登录也会失效。' : ''
  if (!window.confirm((revoke ? `确定撤销「${name}」的登录？` : `确定删除「${name}」的登录记录？删除后无法恢复。`) + impact)) return
  updating.value = true
  error.value = notice.value = ''
  try {
    const url = `${endpoint}/${device.id}`
    const response = revoke ? await request.post(url + '/revoke') : await request.delete(url)
    if (!response?.success) throw new Error(response?.message || '操作失败')
    if (device.currentSession) {
      user.clearUser()
      user.authChecked = true
      await router.replace({ name: 'login', query: { reason: 'device-session-ended' } })
      return
    }
    // Keep the table consistent even if the refresh following a successful write fails.
    devices.value = revoke
      ? devices.value.map(item => item.id === device.id ? { ...item, status: 'revoked' } : item)
      : devices.value.filter(item => item.id !== device.id)
    notice.value = response.message || (revoke ? '设备登录已撤销' : '设备记录已删除')
    await load()
  } catch (failure) {
    error.value = failure?.response?.data?.message || failure.message || '会话操作失败'
  } finally {
    updating.value = false
  }
}

onActivated(() => { if (!busy.value) refresh() })
</script>

<style scoped>
.device-toolbar, .device-filters, .device-tools {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.device-toolbar { justify-content: space-between; }
.device-filters { gap: 4px; padding: 3px; border-radius: 9px; background: var(--sc-chip); }
.device-filters .sc-button { min-height: 28px; padding: 0 8px; border-color: transparent; background: transparent; color: var(--sc-muted); }
.device-filters .sc-button.is-current { background: #fff; color: var(--sc-accent-text); font-weight: 650; box-shadow: 0 1px 2px rgb(16 34 57 / 10%); }
.device-tools { flex: 1 1 240px; justify-content: flex-end; }
.device-search { display: flex; align-items: center; position: relative; width: min(100%, 218px); flex: 0 1 218px; }
.device-search svg { position: absolute; left: 10px; color: var(--sc-muted); pointer-events: none; }
.device-search input { padding-left: 32px; }
.device-table { overflow: auto; }
.device-table:focus-visible { outline: 2px solid var(--sc-accent); outline-offset: 2px; }
table { min-width: 760px; width: 100%; border-collapse: collapse; }
th { background: var(--sc-subtle); color: var(--sc-muted); text-align: left; font-weight: 600; }
td, th { padding: 11px 13px; border-bottom: 1px solid var(--sc-line); }
tr:last-child td { border-bottom: 0; }
td small { display: block; color: var(--sc-muted); margin-top: 3px; font-size: 11px; }
.device-time, .device-actions { white-space: nowrap; }
.device-actions { display: flex; gap: 6px; }
.device-actions .sc-button { min-height: 29px; padding-inline: 8px; }
.device-page-text { margin: 0 2px; }
</style>
