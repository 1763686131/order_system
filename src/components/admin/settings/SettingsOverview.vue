<template>
  <SettingsPanel :section="section" :badge="badge" :tone="tone" :busy="loadingRetention || savingRetention">
    <div class="sc-card">
      <div v-for="item in rows" :key="item.title" class="sc-row">
        <span class="sc-row-icon"><component :is="item.icon" :size="17" aria-hidden="true" /></span>
        <div class="sc-row-copy">
          <div class="sc-row-title">{{ item.title }}</div>
          <p class="sc-hint">{{ item.hint }}</p>
        </div>

        <RouterLink v-if="item.route" class="sc-button" :to="item.route">
          {{ item.action }} <ArrowUpRight :size="14" aria-hidden="true" />
        </RouterLink>
        <button v-else-if="item.open" class="sc-button" type="button" @click="item.open">
          {{ item.action }} <ArrowUpRight :size="14" aria-hidden="true" />
        </button>
        <span v-else-if="item.value" class="sc-chip">{{ item.value }}</span>
      </div>
      <div v-if="canManageRetention" class="sc-row">
        <span class="sc-row-icon"><History :size="17" aria-hidden="true" /></span>
        <div class="sc-row-copy">
          <div class="sc-row-title"><label for="settings-log-retention">操作日志保留期限</label></div>
          <p id="settings-log-retention-hint" class="sc-hint">只清理超过保留天数的日志；选择「无」则不自动清除。保存后生效。</p>
        </div>
        <select
          v-if="savedRetention !== undefined" id="settings-log-retention" v-model="retentionDays"
          class="sc-field sc-retention-select" aria-describedby="settings-log-retention-hint" :disabled="savingRetention || !canEditRetention"
        >
          <option v-for="days in retentionOptions" :key="days" :value="days">保留 {{ days }} 天</option>
          <option :value="null">无（不自动清除）</option>
        </select>
        <span v-else class="sc-chip">{{ loadingRetention ? '读取中…' : '读取失败' }}</span>
      </div>
      <div v-if="canManageRetention" class="sc-row">
        <span class="sc-row-icon"><Shield :size="17" aria-hidden="true" /></span>
        <div class="sc-row-copy">
          <div class="sc-row-title"><label for="settings-backup-interval">系统数据库备份周期</label></div>
          <p id="settings-backup-interval-hint" class="sc-hint">自动备份 order_system.db 到路径参数设置中的备份目录；选择「无」则关闭自动备份。默认每 7 天一次。</p>
        </div>
        <select
          v-if="savedBackupInterval !== undefined" id="settings-backup-interval" v-model="backupIntervalDays"
          class="sc-field sc-retention-select" aria-describedby="settings-backup-interval-hint" :disabled="savingRetention || !canEditRetention"
        >
          <option v-for="days in backupIntervalOptions" :key="days" :value="days">每 {{ days }} 天一次</option>
          <option :value="null">无（关闭自动备份）</option>
        </select>
        <span v-else class="sc-chip">{{ loadingRetention ? '读取中…' : '读取失败' }}</span>
      </div>
    </div>
    <p v-if="retentionError" class="sc-notice is-error" role="alert">{{ retentionError }}</p>
    <template #status>{{ footer }}</template>
    <template v-if="canManageRetention" #actions>
      <button v-if="savedRetention !== undefined && canEditRetention" class="sc-button is-primary" type="button" :disabled="!retentionChanged || savingRetention" @click="saveRetention">
        {{ savingRetention ? '保存中…' : '保存安全设置' }}
      </button>
      <button v-else-if="!loadingRetention" class="sc-button" type="button" @click="loadRetention">重新读取</button>
    </template>
    <Teleport to="body">
      <Transition name="notice">
        <div v-if="notice" class="page-notice notice-success" role="status">
          <CircleCheck :size="19" :stroke-width="1.8" aria-hidden="true" /><span>{{ notice }}</span>
        </div>
      </Transition>
    </Teleport>
  </SettingsPanel>
</template>

<script setup>
import { computed, inject, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
import { ArrowUpRight, Bell, CircleCheck, Clock, Copy, FileSpreadsheet, History, LockKeyhole, MessageSquare, Printer, Shield } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS as ACCESS } from '@/utils/adminAccess'
import { ADMIN_LOGISTICS_COPY_PERMISSIONS, ADMIN_OPERATION_LOG_PERMISSIONS } from '@/utils/accessControl'
import SettingsPanel from './SettingsPanel.vue'

const props = defineProps({ section: { type: Object, required: true } })
const emit = defineEmits(['update-badge'])
const user = useUserStore()
const shortcuts = inject('adminSettingsShortcuts', {})
const canManageRetention = computed(() => props.section.id === 'security' && user.hasPerm(ACCESS.SYSTEM.SETTINGS))
const canEditRetention = computed(() => canManageRetention.value && user.hasPerm('admin.system.settings.security.edit'))
const retentionDays = ref(null)
const savedRetention = ref(undefined)
const backupIntervalDays = ref(7)
const savedBackupInterval = ref(undefined)
const loadingRetention = ref(false)
const savingRetention = ref(false)
const retentionError = ref('')
const notice = ref('')
let noticeTimer
const retentionChanged = computed(() => savedRetention.value !== undefined && (
  retentionDays.value !== savedRetention.value || backupIntervalDays.value !== savedBackupInterval.value
))
const tone = computed(() => retentionError.value ? 'error' : retentionChanged.value ? 'warn' : notice.value ? 'ok' : '')
const endpoint = '/settings/security'
const retentionOptions = [30, 90, 180, 365]
const backupIntervalOptions = [1, 7, 30]

function applyRetention(response) {
  const days = response?.data?.operationLogRetentionDays
  if (!response?.success || (days !== null && !retentionOptions.includes(days))) {
    throw new Error(response?.message || '安全设置响应无效')
  }
  const hasBackupInterval = Object.hasOwn(response.data, 'databaseBackupIntervalDays')
  const backupDays = hasBackupInterval
    ? response.data.databaseBackupIntervalDays
    : (savedBackupInterval.value === undefined ? 7 : savedBackupInterval.value)
  if (backupDays !== null && !backupIntervalOptions.includes(backupDays)) {
    throw new Error(response?.message || '系统备份周期响应无效')
  }
  retentionDays.value = days
  savedRetention.value = days
  backupIntervalDays.value = backupDays
  savedBackupInterval.value = backupDays
}

async function loadRetention() {
  if (loadingRetention.value) return
  loadingRetention.value = true
  retentionError.value = ''
  try {
    applyRetention(await request.get(endpoint))
  } catch (failure) {
    retentionError.value = failure?.response?.data?.message || failure.message || '无法读取安全设置，请重试。'
  } finally {
    loadingRetention.value = false
  }
}

function clearNotice() {
  window.clearTimeout(noticeTimer)
  notice.value = ''
}

async function saveRetention() {
  if (!canEditRetention.value) return
  if (!canManageRetention.value || !retentionChanged.value || savingRetention.value) return
  savingRetention.value = true
  retentionError.value = ''
  clearNotice()
  try {
    const payload = {}
    if (retentionDays.value !== savedRetention.value) payload.operationLogRetentionDays = retentionDays.value
    if (backupIntervalDays.value !== savedBackupInterval.value) payload.databaseBackupIntervalDays = backupIntervalDays.value
    const response = await request.put(endpoint, payload)
    applyRetention(response)
    notice.value = response.message || '安全设置已保存'
    noticeTimer = window.setTimeout(clearNotice, 3500)
  } catch (failure) {
    retentionError.value = failure?.response?.data?.message || failure.message || '安全设置保存失败，请重试。'
  } finally {
    savingRetention.value = false
  }
}
const rows = computed(() => {
  if (props.section.id === 'message') {
    return [
      { title: '审核通知', hint: '查看待审和审核结果等业务通知，可从通知打开对应单据。', icon: Bell, open: shortcuts.openNotifications, action: '查看通知' },
      { title: '站内留言', hint: '查看同事发送的站内消息和未读记录。', icon: MessageSquare, open: shortcuts.openMessages, action: '查看留言' }
    ]
  }
  if (props.section.id === 'security') {
    return [
      { title: '登录会话有效期', hint: '普通登录会话有效期为 7 天，长期登录为 365 天，可在登录设备中查看具体到期时间。', icon: Clock, value: '系统内置' },
      { title: '密码长度要求', hint: '开通账号、修改和重置密码时，新密码至少需要 8 位。', icon: LockKeyhole, value: '系统内置' },
      user.hasPerm(ACCESS.SYSTEM.ROLES) && {
        title: '角色与权限', hint: '配置角色可访问的页面、可操作的单据与数据范围。', icon: Shield,
        route: { name: 'admin-roles' }, action: '管理权限'
      },
      user.hasPerm(ACCESS.SYSTEM.OPERATION_LOGS) && user.hasPerm(ADMIN_OPERATION_LOG_PERMISSIONS.READ) && {
        title: '操作日志', hint: '查询系统记录的账号及业务操作。', icon: History,
        route: { name: 'admin-operation-logs' }, action: '查看日志'
      }
    ].filter(Boolean)
  }
  return [
    user.hasPerm(ACCESS.SYSTEM.PRINT_TEMPLATE) && {
      title: '打印模板', hint: '配置销售、采购等单据的打印版式。', icon: Printer,
      route: { name: 'admin-print-template' }, action: '管理模板'
    },
    {
      title: 'Excel 导出模板', hint: '维护系统支持的 Excel 导出模板。', icon: FileSpreadsheet,
      route: { name: 'admin-export-templates' }, action: '管理模板'
    },
    user.hasPerm(ADMIN_LOGISTICS_COPY_PERMISSIONS.ENTRY) && user.hasPerm(ADMIN_LOGISTICS_COPY_PERMISSIONS.READ) && shortcuts.openCopySettings && {
      title: '复制字段设置', hint: '自定义订单信息和物流信息的复制内容。', icon: Copy,
      open: shortcuts.openCopySettings, action: '设置字段'
    }
  ].filter(Boolean)
})
const badge = computed(() => (rows.value.length + Number(canManageRetention.value) * 2) + ' 项')
const footer = computed(() => {
  if (canManageRetention.value) {
    if (loadingRetention.value) return '正在读取安全设置…'
    if (retentionError.value) return '安全设置未能同步，请重试'
    if (retentionChanged.value) return '有未保存的安全设置'
    if (notice.value) return notice.value
    if (savedRetention.value !== undefined) {
      const logPolicy = savedRetention.value === null ? '操作日志不自动清除' : `日志保留 ${savedRetention.value} 天`
      const backupPolicy = savedBackupInterval.value === null ? '自动备份已关闭' : `数据库每 ${savedBackupInterval.value} 天备份一次`
      return `${logPolicy}；${backupPolicy}`
    }
  }
  return ({
  message: '通知按业务流程与接收权限发送，当前版本不支持编辑全局推送策略。',
  security: '内置登录规则仅供查看；角色与操作日志按权限显示。',
  templates: '此处的入口与原业务菜单共用同一套配置。'
  }[props.section.id])
})

watch(canManageRetention, allowed => {
  if (allowed) loadRetention()
  else { savedRetention.value = undefined; clearNotice() }
}, { immediate: true })
watch(badge, value => emit('update-badge', props.section.id, value), { immediate: true })
onBeforeUnmount(clearNotice)
onDeactivated(clearNotice)
</script>

<style scoped>
.sc-retention-select { flex: 0 0 156px; width: 156px; max-width: 50%; }
.sc-notice { margin-top: 12px; }
.page-notice {
  position: fixed;
  top: 24px;
  left: 50%;
  z-index: 3000;
  display: flex;
  align-items: center;
  gap: 9px;
  max-width: min(520px, calc(100vw - 32px));
  min-height: 44px;
  padding: 10px 16px;
  border: 1px solid #dfe5ec;
  border-radius: 6px;
  box-sizing: border-box;
  color: #172033;
  background: #fff;
  box-shadow: 0 10px 30px rgb(15 23 42 / 16%);
  transform: translateX(-50%);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.notice-success svg { flex: 0 0 19px; color: #0f9f78; }
.notice-enter-active, .notice-leave-active { transition: opacity .18s ease, transform .18s ease; }
.notice-enter-from, .notice-leave-to { opacity: 0; transform: translate(-50%, -8px); }
@media (max-width: 780px) { .page-notice { top: 12px; } }
@media (prefers-reduced-motion: reduce) { .notice-enter-active, .notice-leave-active { transition: none; } }
</style>
