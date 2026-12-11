<template>
  <Teleport to="body">
    <Transition name="store-modal">
      <div v-if="visible" class="modal-layer" @keydown.esc.stop="close">
        <button class="modal-scrim" type="button" aria-label="关闭门店表单" :disabled="saving" @click="close"></button>
        <aside class="store-dialog" role="dialog" aria-modal="true" aria-labelledby="store-drawer-title">
          <header class="drawer-header">
            <div>
              <h2 id="store-drawer-title">{{ isEdit ? `编辑门店 · #${formData.id}` : '新增门店' }}</h2>
              <p>{{ isEdit ? '可修改门店名称、配色方案、备注与启用状态' : '配置新的门店编码与单据列表识别配色' }}</p>
            </div>
            <button class="icon-button" type="button" aria-label="关闭抽屉" :disabled="saving" @click="close"><X :size="16" aria-hidden="true" /></button>
          </header>

          <form class="drawer-form" @submit.prevent="handleSave">
            <section class="form-section">
              <div class="field-block" :data-tutorial-target="!isEdit ? 'store-code' : undefined">
                <div class="field-label-row">
                  <label for="store-code-field">门店编码 <span class="required-mark">*</span></label>
                  <span v-if="isEdit" class="locked-hint"><LockKeyhole :size="12" aria-hidden="true" />创建后不可修改</span>
                </div>
                <input
                  id="store-code-field"
                  ref="codeInput"
                  v-model.trim="formData.code"
                  class="field-control code-input"
                  type="text"
                  required
                  :disabled="isEdit || saving"
                  autocomplete="off"
                  placeholder="例如：huachao（仅限英文、数字、下划线）"
                />
                <p class="field-hint">门店编码用于系统识别，创建后不能修改。</p>
                <p v-if="formError" class="field-error" role="alert">{{ formError }}</p>
              </div>

              <div class="field-block" :data-tutorial-target="!isEdit ? 'store-name' : undefined">
                <label for="store-name-field">门店名称 <span class="required-mark">*</span></label>
                <input id="store-name-field" v-model.trim="formData.name" class="field-control" type="text" required :disabled="saving" placeholder="例如：华超材料门店" />
              </div>

              <div class="field-block">
                <label for="store-remark-field">备注信息</label>
                <textarea id="store-remark-field" v-model="formData.remark" class="field-control remark-input" rows="2" :disabled="saving" placeholder="填写门店主营方向或补充说明…"></textarea>
              </div>

              <div class="enabled-row">
                <div><strong>启用状态</strong><span>停用后无法创建新的关联单据</span></div>
                <label class="switch-wrap" :title="formData.status === 'active' ? '停用门店' : '启用门店'">
                  <input v-model="formData.status" type="checkbox" true-value="active" false-value="inactive" :disabled="saving" aria-label="门店启用状态" />
                  <span class="switch-track" aria-hidden="true"></span>
                </label>
              </div>
            </section>

            <div class="section-divider"></div>

            <section class="form-section color-section">
              <div class="color-section-heading">
                <strong>配色方案</strong>
                <span>一键套用推荐低眩光配色</span>
              </div>

              <div class="preset-grid" aria-label="推荐配色">
                <button
                  v-for="preset in colorPresets"
                  :key="preset.name"
                  type="button"
                  :class="['preset-button', { 'is-selected': isPresetSelected(preset) }]"
                  :aria-pressed="isPresetSelected(preset)"
                  @click="applyPreset(preset)"
                >
                  <span class="preset-sample" :style="{ backgroundColor: preset.bg, color: preset.text }">A</span>
                  <span>{{ preset.name }}</span>
                </button>
              </div>

              <div class="color-input-grid">
                <div class="field-block">
                  <label for="store-background-hex">背景颜色</label>
                  <div class="color-control-row">
                    <input v-model="formData.color" type="color" aria-label="选择背景颜色" :disabled="saving" />
                    <input id="store-background-hex" v-model="formData.color" class="field-control hex-input" type="text" maxlength="7" :disabled="saving" />
                  </div>
                </div>
                <div class="field-block">
                  <label for="store-text-hex">字体颜色</label>
                  <div class="color-control-row">
                    <input v-model="formData.textColor" type="color" aria-label="选择字体颜色" :disabled="saving" />
                    <input id="store-text-hex" v-model="formData.textColor" class="field-control hex-input" type="text" maxlength="7" :disabled="saving" />
                  </div>
                </div>
              </div>
            </section>

            <section class="live-preview">
              <div class="preview-title-row">
                <strong>实时视觉预览</strong>
                <span :class="['contrast-badge', contrast.good ? 'contrast-good' : 'contrast-warn']">{{ contrast.label }}</span>
              </div>
              <div class="preview-order-row" :style="previewStyle">
                <div class="preview-order-name"><span></span><strong>{{ formData.name || '示例门店' }}</strong><span>销售订单 · DD20261210</span></div>
                <strong class="preview-price">¥1,280.00</strong>
              </div>
              <div class="preview-pill-row"><span>标签胶囊效果：</span><span class="preview-pill" :style="previewStyle">{{ formData.name || '示例门店' }}</span></div>
            </section>
          </form>

          <footer class="drawer-footer">
            <button class="secondary-button" type="button" :disabled="saving" @click="close">取消</button>
            <button class="primary-button" type="button" :disabled="saving" :data-tutorial-target="!isEdit ? 'store-save' : undefined" @click="handleSave">
              <LoaderCircle v-if="saving" class="spinning" :size="14" aria-hidden="true" />
              {{ saving ? '保存中…' : '保存门店' }}
            </button>
          </footer>
        </aside>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, reactive, ref } from 'vue'
import { LoaderCircle, LockKeyhole, X } from '@lucide/vue'

defineProps({ saving: { type: Boolean, default: false } })
const emit = defineEmits(['save'])

const visible = ref(false)
const isEdit = ref(false)
const codeInput = ref(null)
const formError = ref('')
const colorPresets = [
  { name: '暖杏黄', bg: '#FFF7E6', text: '#333333' },
  { name: '极简白', bg: '#FFFFFF', text: '#333333' },
  { name: '薄荷青', bg: '#E6F7F1', text: '#065F46' },
  { name: '晴空蓝', bg: '#EBF5FF', text: '#1E40AF' },
  { name: '柔樱粉', bg: '#FFF0F5', text: '#9D174D' },
  { name: '浅丁香', bg: '#F3F0FF', text: '#5B21B6' }
]

const formData = reactive({
  id: null,
  code: '',
  name: '',
  status: 'active',
  color: '#FFF7E6',
  textColor: '#333333',
  remark: '',
  created_at: ''
})

const normalizedColor = (value, fallback) => /^#[0-9a-f]{6}$/i.test(String(value || '')) ? value : fallback
const previewStyle = computed(() => ({
  backgroundColor: normalizedColor(formData.color, '#FFF7E6'),
  color: normalizedColor(formData.textColor, '#333333')
}))
const contrast = computed(() => {
  const luminance = color => {
    const parts = normalizedColor(color, '#FFFFFF').slice(1).match(/.{2}/g).map(part => parseInt(part, 16) / 255)
    const linear = parts.map(part => part <= 0.03928 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4)
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
  }
  const background = luminance(formData.color)
  const foreground = luminance(formData.textColor)
  const ratio = (Math.max(background, foreground) + 0.05) / (Math.min(background, foreground) + 0.05)
  return {
    good: ratio >= 4.5,
    label: ratio >= 7 ? `可读性极佳 (${ratio.toFixed(1)}:1)` : ratio >= 4.5 ? `可读性良好 (${ratio.toFixed(1)}:1)` : `对比度偏低 (${ratio.toFixed(1)}:1)`
  }
})

const open = async (store = null) => {
  isEdit.value = Boolean(store)
  formError.value = ''
  Object.assign(formData, store ? {
    id: store.id,
    code: store.code || '',
    name: store.name || '',
    status: store.status || 'active',
    color: normalizedColor(store.color, '#FFF7E6'),
    textColor: normalizedColor(store.textColor, '#333333'),
    remark: store.remark || '',
    created_at: store.created_at || ''
  } : {
    id: null,
    code: '',
    name: '',
    status: 'active',
    color: '#FFF7E6',
    textColor: '#333333',
    remark: '',
    created_at: ''
  })
  visible.value = true
  await nextTick()
  if (!isEdit.value) codeInput.value?.focus()
}

const close = () => {
  visible.value = false
  formError.value = ''
}

const isPresetSelected = preset => normalizedColor(formData.color, '').toUpperCase() === preset.bg && normalizedColor(formData.textColor, '').toUpperCase() === preset.text
const applyPreset = preset => {
  formData.color = preset.bg
  formData.textColor = preset.text
}

const handleSave = () => {
  formError.value = ''
  const code = formData.code.trim()
  const name = formData.name.trim()
  if (!isEdit.value && !code) {
    formError.value = '请输入门店编码'
    codeInput.value?.focus()
    return
  }
  if (!isEdit.value && !/^[a-zA-Z0-9_]+$/.test(code)) {
    formError.value = '门店编码仅支持英文字母、数字与下划线'
    codeInput.value?.focus()
    return
  }
  if (!name) {
    formError.value = '请输入门店名称'
    return
  }
  emit('save', {
    ...formData,
    code,
    name,
    color: normalizedColor(formData.color, '#FFF7E6'),
    textColor: normalizedColor(formData.textColor, '#333333')
  })
}

defineExpose({ open, close })
</script>

<style scoped>
.modal-layer { position: fixed; inset: 0; z-index: 1050; padding: 20px; display: grid; place-items: center; }
.modal-scrim { position: absolute; inset: 0; width: 100%; height: 100%; padding: 0; border: 0; background: rgba(15, 23, 42, .48); cursor: default; }
.store-dialog { position: relative; z-index: 1; width: min(100%, 640px); max-height: min(90vh, 860px); display: flex; flex-direction: column; color: #0f172a; border: 1px solid #e2e8f0; border-radius: 16px; background: #fbfcfd; box-shadow: 0 24px 56px -12px rgba(15, 23, 42, .28); transform: scale(1) translateY(0); }
.drawer-header { min-height: 76px; padding: 16px 22px; display: flex; align-items: center; justify-content: space-between; gap: 12px; border-bottom: 1px solid #e2e8f0; }
.drawer-header h2 { margin: 0; color: #0f172a; font-size: 17px; font-weight: 650; }
.drawer-header p { margin: 5px 0 0; color: #64748b; font-size: 12px; }
.icon-button { width: 36px; height: 36px; display: inline-grid; place-items: center; flex: 0 0 auto; color: #64748b; border: 1px solid #e2e8f0; border-radius: 8px; background: #fff; cursor: pointer; }
.icon-button:hover { color: #0f172a; background: #edf1f6; }
.drawer-form { flex: 1; min-height: 0; padding: 22px; overflow-y: auto; display: flex; flex-direction: column; gap: 19px; }
.form-section { display: grid; gap: 15px; }
.field-block { min-width: 0; display: grid; gap: 6px; }
.field-block > label, .field-label-row > label { color: #475569; font-size: 13px; font-weight: 600; }
.field-label-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.required-mark { color: #dc2626; }
.locked-hint { display: inline-flex; align-items: center; gap: 4px; color: #94a3b8; font-size: 11px; }
.field-control { width: 100%; min-height: 40px; padding: 9px 11px; color: #0f172a; border: 1px solid #e2e8f0; border-radius: 8px; outline: 0; background: #fff; font: inherit; font-size: 14px; transition: border-color .15s ease, box-shadow .15s ease; }
.field-control:focus { border-color: #0e9f76; box-shadow: 0 0 0 3px rgba(14, 159, 118, .09); }
.field-control:disabled { color: #64748b; background: #f4f6f9; cursor: not-allowed; }
.field-control::placeholder { color: #94a3b8; }
.code-input { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.remark-input { min-height: 70px; resize: vertical; }
.field-hint { margin: -1px 0 0; color: #94a3b8; font-size: 11px; }
.field-error { margin: 0; color: #dc2626; font-size: 12px; }
.enabled-row { padding-top: 2px; display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.enabled-row > div { display: grid; gap: 3px; }
.enabled-row strong { color: #0f172a; font-size: 13px; }
.enabled-row span:not(.switch-track) { color: #64748b; font-size: 11px; }
.switch-wrap { position: relative; width: 38px; height: 22px; display: inline-flex; flex: 0 0 auto; align-items: center; cursor: pointer; }
.switch-wrap input { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; opacity: 0; cursor: pointer; }
.switch-track { width: 38px; height: 21px; position: relative; border-radius: 999px; background: #cbd5e1; pointer-events: none; transition: background .18s ease; }
.switch-track::after { content: ''; width: 17px; height: 17px; position: absolute; top: 2px; left: 2px; border-radius: 50%; background: #fff; box-shadow: 0 1px 2px rgba(0, 0, 0, .18); transition: transform .18s ease; }
.switch-wrap input:checked + .switch-track { background: #0e9f76; }
.switch-wrap input:checked + .switch-track::after { transform: translateX(17px); }
.switch-wrap input:focus-visible + .switch-track { outline: 3px solid rgba(14, 159, 118, .16); }
.section-divider { height: 1px; background: #edf2f7; }
.color-section-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.color-section-heading strong { color: #0f172a; font-size: 13px; }
.color-section-heading span { color: #64748b; font-size: 11px; }
.preset-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 7px; }
.preset-button { min-width: 0; min-height: 42px; padding: 7px 9px; display: flex; align-items: center; gap: 9px; color: #475569; border: 1px solid #e2e8f0; border-radius: 8px; background: #fff; font: inherit; font-size: 12px; text-align: left; cursor: pointer; transition: border-color .15s ease, transform .15s ease, box-shadow .15s ease; }
.preset-button:hover { transform: translateY(-1px); border-color: #0e9f76; }
.preset-button.is-selected { border-color: #0e9f76; box-shadow: 0 0 0 2px rgba(14, 159, 118, .1); }
.preset-sample { width: 21px; height: 21px; display: grid; place-items: center; flex: 0 0 auto; border: 1px solid rgba(0, 0, 0, .1); border-radius: 6px; font-size: 10px; font-weight: 700; }
.color-input-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.color-control-row { display: flex; align-items: center; gap: 7px; }
.color-control-row input[type="color"] { width: 40px; height: 40px; padding: 2px; flex: 0 0 auto; border: 1px solid #cbd5e1; border-radius: 8px; background: #fff; cursor: pointer; }
.color-control-row input[type="color"]:disabled { opacity: .6; cursor: not-allowed; }
.hex-input { min-width: 0; height: 40px; min-height: 40px; padding: 0 9px; text-transform: uppercase; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12px; }
.live-preview { padding: 14px; display: grid; gap: 11px; border: 1px solid #edf2f7; border-radius: 11px; background: #f4f6f9; }
.preview-title-row, .preview-pill-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.preview-title-row > strong { color: #475569; font-size: 12px; }
.contrast-badge { padding: 4px 8px; border-radius: 999px; font-size: 10px; font-weight: 600; white-space: nowrap; }
.contrast-good { color: #047857; background: rgba(14, 159, 118, .11); }
.contrast-warn { color: #b45309; background: rgba(245, 158, 11, .14); }
.preview-order-row { min-width: 0; min-height: 44px; padding: 9px 11px; display: flex; align-items: center; justify-content: space-between; gap: 8px; overflow: hidden; border: 1px solid rgba(15, 23, 42, .12); border-radius: 8px; box-shadow: 0 1px 3px rgba(15, 23, 42, .05); font-size: 12px; }
.preview-order-name { min-width: 0; display: flex; align-items: center; gap: 7px; }
.preview-order-name > span:first-child { width: 3px; height: 15px; flex: 0 0 auto; border-radius: 4px; background: currentColor; opacity: .45; }
.preview-order-name strong { max-width: 92px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.preview-order-name span:last-child { overflow: hidden; opacity: .76; text-overflow: ellipsis; white-space: nowrap; }
.preview-price { flex: 0 0 auto; font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.preview-pill-row { color: #64748b; font-size: 11px; }
.preview-pill { max-width: 65%; padding: 3px 9px; overflow: hidden; border: 1px solid rgba(0, 0, 0, .1); border-radius: 999px; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.drawer-footer { min-height: 68px; padding: 13px 22px; display: flex; align-items: center; justify-content: flex-end; gap: 9px; border-top: 1px solid #e2e8f0; background: #f4f6f9; }
.primary-button, .secondary-button { min-height: 38px; padding: 0 15px; display: inline-flex; align-items: center; justify-content: center; gap: 7px; border-radius: 8px; font: inherit; font-size: 13px; font-weight: 600; cursor: pointer; }
.primary-button { color: #fff; border: 1px solid #0e9f76; background: #0e9f76; }
.primary-button:hover:not(:disabled) { border-color: #0a8562; background: #0a8562; }
.secondary-button { color: #475569; border: 1px solid #e2e8f0; background: #fff; }
.secondary-button:hover:not(:disabled) { color: #0f172a; background: #edf1f6; }
.primary-button:disabled, .secondary-button:disabled { opacity: .6; cursor: not-allowed; }
.spinning { animation: spin .9s linear infinite; }
.store-modal-enter-active .modal-scrim, .store-modal-leave-active .modal-scrim { transition: opacity .2s ease; }
.store-modal-enter-from .modal-scrim, .store-modal-leave-to .modal-scrim { opacity: 0; }
.store-modal-enter-active .store-dialog, .store-modal-leave-active .store-dialog { transition: transform .2s cubic-bezier(.16, 1, .3, 1), opacity .2s ease; }
.store-modal-enter-from .store-dialog, .store-modal-leave-to .store-dialog { opacity: 0; transform: scale(.97) translateY(6px); }
@keyframes spin { to { transform: rotate(360deg); } }

@media (max-width: 480px) {
  .modal-layer { padding: 10px; }
  .store-dialog { width: 100%; max-height: 94vh; }
  .drawer-form { padding: 16px; }
  .drawer-header, .drawer-footer { padding-left: 16px; padding-right: 16px; }
  .color-section-heading { align-items: flex-start; flex-direction: column; gap: 3px; }
}
</style>
