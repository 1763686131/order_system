<template>
  <SettingsPanel :section="section" :badge="badge">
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
    </div>
    <template #status>{{ footer }}</template>
  </SettingsPanel>
</template>

<script setup>
import { computed, inject, watch } from 'vue'
import { ArrowUpRight, Bell, Clock, Copy, FileSpreadsheet, History, LockKeyhole, MessageSquare, Printer, Shield } from '@lucide/vue'
import { useUserStore } from '@/stores/user'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS as ACCESS } from '@/utils/adminAccess'
import { ADMIN_LOGISTICS_COPY_PERMISSIONS, ADMIN_OPERATION_LOG_PERMISSIONS } from '@/utils/accessControl'
import SettingsPanel from './SettingsPanel.vue'

const props = defineProps({ section: { type: Object, required: true } })
const emit = defineEmits(['update-badge'])
const user = useUserStore()
const shortcuts = inject('adminSettingsShortcuts', {})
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
const badge = computed(() => rows.value.length + ' 项')
const footer = computed(() => ({
  message: '通知按业务流程与接收权限发送，当前版本不支持编辑全局推送策略。',
  security: '内置登录规则仅供查看；角色与操作日志按权限显示。',
  templates: '此处的入口与原业务菜单共用同一套配置。'
}[props.section.id]))

watch(badge, value => emit('update-badge', props.section.id, value), { immediate: true })
</script>
