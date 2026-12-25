<template>
  <div class="system-settings">
    <div class="sc-layout">
      <nav class="sc-nav" aria-label="系统配置中心">
        <RouterLink
          v-for="item in availableSections"
          :key="item.id"
          :to="{ name: 'admin-settings', query: { ...route.query, section: item.id } }"
          class="sc-nav-item"
          :class="{ 'is-selected': item.id === section.id }"
          :aria-current-value="item.id === section.id ? 'page' : null"
        >
          <component :is="item.icon" :size="15" aria-hidden="true" />
          <span>{{ item.title }}</span>
          <small v-if="badges[item.id] || item.badge" class="sc-chip">{{ badges[item.id] || item.badge }}</small>
        </RouterLink>
      </nav>

      <div class="sc-main">
        <KeepAlive>
          <component
            :is="section.panel"
            :key="section.id"
            :section="section"
            @update-badge="setBadge"
          />
        </KeepAlive>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, reactive } from 'vue'
import { useRoute } from 'vue-router'
import { Bell, Bot, ClipboardList, Folder, Hash, MonitorSmartphone, Printer, Shield, SlidersHorizontal } from '@lucide/vue'
import { useUserStore } from '@/stores/user'
import ParameterSwitches from '@/components/admin/settings/ParameterSwitches.vue'
import PathSettings from '@/components/admin/settings/PathSettings.vue'
import AssistantSettings from '@/components/admin/settings/AssistantSettings.vue'
import BusinessRuleSettings from '@/components/admin/settings/BusinessRuleSettings.vue'
import NumberingSettings from '@/components/admin/settings/NumberingSettings.vue'
import LoginDevices from '@/components/admin/settings/LoginDevices.vue'
import SettingsOverview from '@/components/admin/settings/SettingsOverview.vue'
import '@/components/admin/settings/settings.css'

const route = useRoute()
const user = useUserStore()
const badges = reactive({})

// Keep the existing ?section=nomi link from 固固助手.
const sections = [
  { id: 'parameters', title: '参数开关', desc: '控制库存校验与属性库存合并等业务开关，修改后需点击保存生效', icon: SlidersHorizontal, panel: ParameterSwitches, badge: '3 项' },
  { id: 'path', title: '路径参数设置', desc: '管理服务器文件存储目录、附件上传路径与系统备份目录', icon: Folder, panel: PathSettings, badge: '8 项配置' },
  { id: 'nomi', title: '固固助手 AI 配置', desc: '配置 GuGu 智能业务助手的服务商、接口地址、密钥与默认模型', icon: Bot, panel: AssistantSettings, badge: '服务商' },
  { id: 'message', title: '消息通知设置', desc: '查看审核提醒与站内留言的接收入口', icon: Bell, panel: SettingsOverview, badge: '2 项' },
  { id: 'business', title: '业务规则设置', desc: '配置单据人员部门绑定、供应商付款规则及其他业务选项', icon: ClipboardList, panel: BusinessRuleSettings, badge: '按权限' },
  { id: 'numbering', title: '单号规则设置', desc: '自定义业务单据编号前缀、日期格式、位数和排列方式', icon: Hash, panel: NumberingSettings, badge: '14 类单据' },
  { id: 'security', title: '系统安全设置', desc: '设置操作日志保留期限与数据库备份周期，查看登录规则并管理角色权限', icon: Shield, panel: SettingsOverview, badge: '系统规则' },
  { id: 'devices', title: '登录设备', desc: '查看后台与触屏端会话，撤销设备登录或清理历史记录', icon: MonitorSmartphone, panel: LoginDevices, badge: '管理员', superAdmin: true },
  { id: 'templates', title: '模板与复制', desc: '管理打印模板、Excel 导出模板及后台复制字段', icon: Printer, panel: SettingsOverview, badge: '快捷入口' }
]
const availableSections = computed(() => sections.filter(item => !item.superAdmin || user.isSuperAdmin))
const section = computed(() => availableSections.value.find(item => item.id === route.query.section) || sections[0])

function setBadge(id, text) {
  badges[id] = text
}
</script>
