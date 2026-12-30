<template>
  <SettingsPanel :section="section" :badge="badge" :tone="tone" :busy="loading || saving">
    <form id="settings-parameters-form" class="sc-stack" @submit.prevent="save">
      <template v-if="saved">
        <div v-for="item in switches" :key="item.key" class="sc-row sc-card">
          <span class="sc-row-icon"><component :is="item.icon" :size="17" aria-hidden="true" /></span>
          <div class="sc-row-copy">
            <div class="sc-row-title">
              <label :for="item.key">{{ item.title }}</label>
              <span class="sc-chip" :class="{ 'is-ok': form[item.key] }">{{ form[item.key] ? '已开启' : '已关闭' }}</span>
              <span class="sc-chip">{{ item.scope }}</span>
            </div>
            <p :id="item.key + '-hint'" class="sc-hint">{{ item.hint }}</p>
          </div>
          <input
            :id="item.key" v-model="form[item.key]" class="sc-switch" type="checkbox" role="switch"
            :aria-describedby="item.key + '-hint'" :disabled="saving || !canEdit"
          >
        </div>
      </template>
      <p v-if="loading" class="sc-empty">正在读取参数…</p>
      <p v-if="error" class="sc-notice is-error" role="alert">{{ error }}</p>
    </form>

    <template #status>{{ status }}</template>
    <template #actions>
      <button v-if="saved && canEdit" class="sc-button is-primary" type="submit" form="settings-parameters-form" :disabled="saving || !changed">
        {{ saving ? '保存中…' : '保存参数' }}
      </button>
      <button v-else-if="!loading" class="sc-button" type="button" @click="load">重新读取</button>
    </template>
  </SettingsPanel>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { Box, Layers } from '@lucide/vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'
import SettingsPanel from './SettingsPanel.vue'

defineProps({ section: { type: Object, required: true } })
const user = useUserStore()
const canEdit = computed(() => user.hasPerm('admin.system.settings.parameters.edit'))

const switches = [
  {
    key: 'allowNegativeStock', title: '允许成品负库存', scope: '销售、发货与生产冲销', icon: Box,
    hint: '开启后，库存不足仍可提交销售单和发货；生产联动入库可核对原批次、填写原因后强制冲销，但不能占用已有销售预占。关闭后拦截这些新增负库存操作，已有负库存保留。'
  },
  {
    key: 'allowNegativeRawMaterial', title: '允许原材料负库存', scope: '生产与出库', icon: Layers,
    hint: '开启后，库存不足也可提交并审核原材料出库单，缺口按门店及仓库记为负库存。关闭后库存不足会拦截审核，已有负库存保留。'
  },
  {
    key: 'attributeStockMerged', title: '属性库存合并开关', scope: '出入库、盘点与调拨', icon: Layers,
    hint: '开启后，各属性共用商品库存，盘点和调拨按商品汇总。关闭后，有属性的商品按具体属性记录出入库、盘点和调拨。切换模式不会自动拆分现有总库存，请先核对库存。'
  }
]
const endpoint = '/settings/parameters'
const form = reactive({})
const saved = ref(null)
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const changed = computed(() => saved.value && switches.some(({ key }) => form[key] !== saved.value[key]))
const badge = computed(() => loading.value ? '读取中' : !saved.value ? '读取失败' : changed.value ? '待保存' : '已同步')
const tone = computed(() => error.value ? 'error' : changed.value ? 'warn' : saved.value ? 'ok' : '')
const status = computed(() => {
  if (loading.value) return '正在读取参数…'
  if (!saved.value) return '未能同步参数'
  if (changed.value) return '有未保存的更改'
  return `参数已同步，属性库存${form.attributeStockMerged ? '合并计算' : '按属性分别计算'}`
})

function applyResponse(response) {
  const data = response?.data
  if (!response?.success || switches.some(({ key }) => typeof data?.[key] !== 'boolean')) {
    throw new Error(response?.message || '参数响应无效')
  }
  saved.value = Object.fromEntries(switches.map(({ key }) => [key, data[key]]))
  Object.assign(form, saved.value)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    applyResponse(await request.get(endpoint))
  } catch (failure) {
    error.value = failure?.response?.data?.message || '无法读取参数开关，请重试。'
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!canEdit.value) return
  if (saving.value || !changed.value) return
  saving.value = true
  error.value = ''
  try {
    applyResponse(await request.put(endpoint, { ...form }))
  } catch (failure) {
    error.value = failure?.response?.data?.message || '参数保存失败，请重试。'
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>
