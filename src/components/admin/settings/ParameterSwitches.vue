<template>
  <form @submit.prevent="save">
    <div v-if="savedValue !== null" class="parameter-row">
      <div>
        <label for="allow-negative-stock" class="parameter-title">允许成品负库存</label>
        <p id="negative-stock-hint" class="parameter-hint">
          开启后，库存不足也可提交销售单和确认发货，缺口按门店及仓库记为负库存。关闭后拦截库存不足的新预占和发货，已有负库存保留。
        </p>
      </div>
      <input id="allow-negative-stock" v-model="enabled" class="parameter-switch" type="checkbox" role="switch"
        aria-describedby="negative-stock-hint" :disabled="saving">
    </div>
    <p v-if="error" class="parameter-error" role="alert">{{ error }}</p>
    <div class="parameter-actions">
      <span class="parameter-hint" role="status">{{ status }}</span>
      <button v-if="savedValue !== null" class="parameter-button" type="submit" :disabled="saving || !changed">
        {{ saving ? '保存中…' : '保存参数' }}
      </button>
      <button v-else-if="!loading" class="parameter-button" type="button" @click="load">重新读取</button>
    </div>
  </form>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import request from '@/api/request'

const endpoint = '/settings/parameters'
const savedValue = ref(null)
const enabled = ref(false)
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const changed = computed(() => savedValue.value !== null && enabled.value !== savedValue.value)
const status = computed(() => {
  if (loading.value) return '正在读取参数…'
  if (savedValue.value === null) return ''
  if (changed.value) return '有未保存的更改'
  return savedValue.value ? '当前已开启' : '当前已关闭'
})

function applyResponse(response) {
  const value = response?.data?.allowNegativeStock
  if (!response?.success || typeof value !== 'boolean') throw new Error('参数响应无效')
  savedValue.value = enabled.value = value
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
  if (saving.value || !changed.value) return
  saving.value = true
  error.value = ''
  try {
    applyResponse(await request.put(endpoint, { allowNegativeStock: enabled.value }))
  } catch (failure) {
    error.value = failure?.response?.data?.message || '参数保存失败，请重试。'
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.parameter-row,
.parameter-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.parameter-title {
  font-size: 14px;
  font-weight: 650;
  color: var(--text);
  cursor: pointer;
}

.parameter-hint {
  color: var(--text-secondary);
  font-size: 13px;
}

p.parameter-hint { margin: 4px 0 0; }
.parameter-row + .parameter-actions, .parameter-error + .parameter-actions { margin-top: 16px; }
.parameter-error { color: #b91c1c; font-size: 13px; }

.parameter-switch {
  appearance: none;
  flex: none;
  display: inline-flex;
  align-items: center;
  padding: 3px;
  width: 40px;
  height: 24px;
  border: 0;
  border-radius: 999px;
  background: #64748b;
  cursor: pointer;
  transition: background 0.18s ease;
}

.parameter-switch::before {
  content: '';
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #fff;
  transition: transform 0.18s ease;
}

.parameter-switch:checked { background: var(--accent-dark); }
.parameter-switch:checked::before { transform: translateX(16px); }

.parameter-button {
  min-height: 36px;
  padding: 0 14px;
  border: 0;
  border-radius: 6px;
  background: var(--accent-dark);
  color: #fff;
  font: inherit;
  white-space: nowrap;
  cursor: pointer;
}

.parameter-button:disabled, .parameter-switch:disabled { opacity: 0.55; cursor: not-allowed; }
.parameter-button:focus-visible, .parameter-switch:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
</style>
