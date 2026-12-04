<template>
  <Teleport to="body">
    <dialog
      id="admin-tutorial-manual"
      ref="dialogRef"
      class="tutorial-manual manual-theme"
      :data-theme="theme"
      aria-labelledby="tutorial-manual-title"
      @cancel.prevent="closeManual"
      @click.self="closeManual"
      @close="restoreEntryFocus"
    >
      <div class="manual-content">
        <header class="manual-header">
          <div class="manual-heading">
            <div class="manual-title">
              <h2 id="tutorial-manual-title" tabindex="-1" autofocus>教程手册</h2>
              <span class="manual-badge">新手引导</span>
            </div>
            <p>基础配置与业务操作</p>
          </div>
          <div class="manual-tools">
            <div class="manual-search">
              <Search :size="15" aria-hidden="true" />
              <input v-model="query" type="search" aria-label="搜索教程" placeholder="搜索教程…" />
            </div>
            <button class="manual-icon-button manual-theme-toggle" type="button" :aria-label="themeLabel" :title="themeLabel" @click="toggleTheme">
              <Moon v-if="theme === 'light'" :size="16" aria-hidden="true" />
              <Sun v-else :size="16" aria-hidden="true" />
            </button>
            <button class="manual-icon-button" type="button" aria-label="关闭教程手册" title="关闭教程手册" @click="closeManual">
              <X :size="17" aria-hidden="true" />
            </button>
          </div>
        </header>

        <div ref="bodyRef" class="manual-body" :class="{ 'is-split': visiblePrimaryTopics.length && visibleAdvancedGroups.length }">
          <section v-if="visiblePrimaryTopics.length" class="manual-core" aria-labelledby="tutorial-manual-core-title">
            <div class="manual-section-header">
              <h3 id="tutorial-manual-core-title">核心开单流程</h3>
              <span class="manual-progress" role="status">已完成 {{ completedPrimaryCount }}/{{ primaryTopics.length }}</span>
            </div>
            <ol class="manual-primary-topics" role="list">
              <li v-for="entry in visiblePrimaryTopics" :key="entry.id" :value="entry.number" class="manual-step">
                <button
                  type="button"
                  class="manual-step-marker"
                  :class="{ 'is-current': entry.topics.some(isCurrentTopic) }"
                  :aria-label="`${entry.title || entry.topics[0].title}完成状态`"
                  :aria-pressed="completedIds.has(entry.id)"
                  :title="completedIds.has(entry.id) ? '标记为未完成' : '标记为已完成'"
                  @click="toggleCompletion(entry.id)"
                >
                  <Check v-if="completedIds.has(entry.id)" :size="17" aria-hidden="true" />
                  <span v-else aria-hidden="true">{{ String(entry.number).padStart(2, '0') }}</span>
                </button>
                <div class="manual-step-content">
                  <h4 v-if="entry.title" class="manual-step-title">{{ entry.title }}</h4>
                  <div :class="{ 'manual-step-tiles': entry.title }">
                    <TutorialManualTopic
                      v-for="topic in entry.topics"
                      :key="topic.id"
                      :topic="topic"
                      :tile="Boolean(entry.title)"
                      :current="isCurrentTopic(topic)"
                      :starting="startingTopic === topic.id"
                      :disabled="Boolean(startingTopic)"
                      @click="startTour(topic)"
                    />
                  </div>
                </div>
              </li>
            </ol>
          </section>

          <section v-if="visibleAdvancedGroups.length" class="manual-advanced" aria-labelledby="tutorial-manual-advanced-title">
            <div class="manual-section-header">
              <h3 id="tutorial-manual-advanced-title">更多功能引导</h3>
              <span class="manual-section-label">按业务模块</span>
            </div>
            <div v-for="group in visibleAdvancedGroups" :key="group.title" class="manual-advanced-group">
              <h4>{{ group.title }}</h4>
              <ul role="list">
                <li v-for="topic in group.topics" :key="topic.id">
                  <TutorialManualTopic
                    :topic="topic"
                    :icon="advancedTopicIcons[topic.id]"
                    :current="isCurrentTopic(topic)"
                    :completed="completedIds.has(topic.id)"
                    :starting="startingTopic === topic.id"
                    :disabled="Boolean(startingTopic)"
                    @click="startTour(topic)"
                  />
                </li>
              </ul>
            </div>
          </section>

          <div v-if="!visiblePrimaryTopics.length && !visibleAdvancedGroups.length" class="manual-empty" role="status">
            <Search v-if="availableTopics.length" :size="21" aria-hidden="true" />
            <Info v-else :size="21" aria-hidden="true" />
            <p>{{ availableTopics.length ? '未找到匹配的教程' : '当前账号暂无可用教程' }}</p>
          </div>
        </div>

        <p v-if="errorMessage" class="manual-error" role="alert">{{ errorMessage }}</p>
        <footer class="manual-footer">
          <span class="manual-footer-note"><Info :size="14" aria-hidden="true" />本机进度</span>
          <div class="manual-footer-actions">
            <button class="manual-reset" type="button" :disabled="!completedIds.size" @click="resetProgress">重置进度</button>
            <button class="manual-done" type="button" @click="closeManual">关闭</button>
          </div>
        </footer>
      </div>
    </dialog>

    <Transition name="manual-toast">
      <div v-if="toast" class="tutorial-toast manual-theme" :data-theme="theme" role="status">
        <CircleCheck :size="20" aria-hidden="true" />
        <div><strong>{{ toast.message }}</strong><small>{{ toast.title }}</small></div>
      </div>
    </Transition>
  </Teleport>

  <TutorialSpotlight
    v-if="activeStep"
    :step="activeStep"
    :number="stepIndex + 1"
    :total="tour.steps.length"
    :next-target="nextTarget"
    :can-go-back="canGoBack"
    @next="advanceTour"
    @back="stepIndex -= 1"
    @close="endTour"
    @complete="completeTour"
    @target-missing="handleMissingTarget"
  />
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { Box, Check, CircleCheck, CreditCard, Download, FileText, Info, Moon, Search, Sun, UserRoundPlus, X } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import TutorialManualTopic from './TutorialManualTopic.vue'
import TutorialSpotlight from './TutorialSpotlight.vue'
import { tutorialTopics } from './tutorialTopics'

const primaryTopicGroups = [
  { id: 'store', ids: ['store'] },
  { id: 'warehouse', ids: ['warehouse'] },
  { id: 'inventory-items', title: '新建物品', ids: ['product', 'material'] },
  { id: 'customer', ids: ['customer'] },
  { id: 'sale', ids: ['sale'] },
]
const advancedTopicGroups = [
  { title: '采购与入库', ids: ['supplier', 'purchase-order', 'purchase-inbound', 'stock-inbound'] },
  { title: '财务管理', ids: ['bank-account'] },
]
const advancedTopicIcons = {
  supplier: UserRoundPlus,
  'purchase-order': FileText,
  'purchase-inbound': Download,
  'stock-inbound': Box,
  'bank-account': CreditCard,
}
const themeKey = 'admin-tutorial-manual-theme'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const query = ref('')
const searchTokens = computed(() => query.value.trim().toLowerCase().split(/\s+/).filter(Boolean))
const canOpenTopic = topic => topic.permissions.every(permission => userStore.hasPerm(permission))
const availableTopics = computed(() => tutorialTopics.filter(canOpenTopic))
const topicsById = computed(() => new Map(availableTopics.value.map(topic => [topic.id, topic])))
const primaryTopics = computed(() => primaryTopicGroups.map((group, index) => ({
  id: group.id,
  number: index + 1,
  title: group.title,
  topics: group.ids.map(id => topicsById.value.get(id)).filter(Boolean),
})).filter(entry => entry.topics.length))

function matchesSearch(topic, groupTitle) {
  const searchText = [topic.title, topic.shortTitle, topic.location, groupTitle].join(' ').toLowerCase()
  return searchTokens.value.every(token => searchText.includes(token))
}

const visiblePrimaryTopics = computed(() => primaryTopics.value.map(entry => ({
  ...entry,
  topics: entry.topics.filter(topic => matchesSearch(topic, entry.title)),
})).filter(entry => entry.topics.length))
const visibleAdvancedGroups = computed(() => advancedTopicGroups.map(group => ({
  title: group.title,
  topics: group.ids.map(id => topicsById.value.get(id)).filter(topic => topic && matchesSearch(topic, group.title)),
})).filter(group => group.topics.length))

const isCurrentTopic = topic => route.name && (route.name === topic.routeName || topic.steps.some(step => step.routeName === route.name))
const theme = ref(readSetting(themeKey) === 'dark' ? 'dark' : 'light')
const themeLabel = computed(() => theme.value === 'light' ? '切换到深色模式' : '切换到浅色模式')
const progressKey = computed(() => `admin-tutorial-manual-progress:${userStore.id ?? 'anonymous'}`)
const completedIds = ref(new Set())
const completedPrimaryCount = computed(() => primaryTopics.value.filter(entry => completedIds.value.has(entry.id)).length)
const dialogRef = ref(null)
const bodyRef = ref(null)
const errorMessage = ref('')
const startingTopic = ref('')
const tour = shallowRef(null)
const toast = shallowRef(null)
const stepIndex = ref(0)
const activeStep = computed(() => tour.value?.steps[stepIndex.value])
const nextStep = computed(() => tour.value?.steps[stepIndex.value + 1])
const stepRoute = step => step?.routeName ?? tour.value?.routeName
const nextTarget = computed(() => nextStep.value && stepRoute(nextStep.value) === route.name
  ? activeStep.value.advanceTarget || nextStep.value.target
  : '')
const canGoBack = computed(() => {
  const previous = tour.value?.steps[stepIndex.value - 1]
  return Boolean(previous && !previous.actionTarget && stepRoute(previous) === route.name)
})
let entryButton = null
let launchAttempt = 0
let toastTimer

function readSetting(key) {
  try { return JSON.parse(window.localStorage.getItem(key)) } catch { return null }
}

function saveSetting(key, value) {
  try { window.localStorage.setItem(key, JSON.stringify(value)) } catch { /* Browser storage is optional. */ }
}

function toggleTheme() {
  theme.value = theme.value === 'light' ? 'dark' : 'light'
  saveSetting(themeKey, theme.value)
}

function saveProgress() {
  saveSetting(progressKey.value, [...completedIds.value])
}

function toggleCompletion(id) {
  if (!completedIds.value.delete(id)) completedIds.value.add(id)
  saveProgress()
}

function resetProgress() {
  completedIds.value.clear()
  saveProgress()
}

function clearToast() {
  clearTimeout(toastTimer)
  toast.value = null
}

function showToast(message, { title }) {
  clearToast()
  toast.value = { message, title }
  toastTimer = window.setTimeout(clearToast, 3500)
}

function endTour() {
  tour.value = null
  stepIndex.value = 0
  clearToast()
}

function completeTour() {
  const topic = tour.value
  if (!topic) return
  const group = primaryTopicGroups.find(entry => entry.ids.includes(topic.id))
  completedIds.value.add(group?.id ?? topic.id)
  saveProgress()
  endTour()
  showToast('已完成引导', topic)
}

function advanceTour() {
  if (nextStep.value && stepRoute(nextStep.value) === route.name) stepIndex.value += 1
}

function open(trigger) {
  if (!dialogRef.value || dialogRef.value.open) return
  entryButton = trigger
  errorMessage.value = ''
  query.value = ''
  endTour()
  dialogRef.value.showModal()
  if (bodyRef.value) bodyRef.value.scrollTop = 0
}

function closeManual() {
  launchAttempt += 1
  startingTopic.value = ''
  dialogRef.value?.close()
}

function restoreEntryFocus() {
  if (!dialogRef.value?.open && !activeStep.value && entryButton?.isConnected) {
    entryButton.focus({ preventScroll: true })
  }
}

async function startTour(topic) {
  if (!dialogRef.value?.open || startingTopic.value || !canOpenTopic(topic)) return
  const attempt = ++launchAttempt
  startingTopic.value = topic.id
  errorMessage.value = ''
  const pageStepIndex = topic.steps.findIndex(step => step.routeName && step.routeName === route.name)
  const routeName = pageStepIndex >= 0 ? route.name : topic.routeName
  const useMobileSteps = pageStepIndex < 0 && topic.mobileSteps && window.matchMedia('(max-width: 780px)').matches

  try {
    if (route.name !== routeName) await router.push({ name: routeName })
    await nextTick()
    if (attempt !== launchAttempt || !dialogRef.value?.open) return
    if (route.name !== routeName || !canOpenTopic(topic)) {
      errorMessage.value = '暂时无法打开教程页面，请重试。'
      return
    }

    const steps = useMobileSteps ? topic.mobileSteps : topic.steps
    const existingMobileDraft = useMobileSteps && document.querySelector('[data-tutorial-target="mobile-order-contact"]')
    stepIndex.value = existingMobileDraft
      ? Math.max(0, steps.findIndex(step => step.target === 'mobile-order-contact'))
      : Math.max(0, pageStepIndex)
    tour.value = { ...topic, steps }
    closeManual()
    showToast('已启动引导', topic)
  } catch {
    if (attempt === launchAttempt) errorMessage.value = '暂时无法打开教程页面，请重试。'
  } finally {
    if (attempt === launchAttempt) startingTopic.value = ''
  }
}

function handleMissingTarget() {
  endTour()
  errorMessage.value = '暂时无法定位这一步，请重新开始引导。'
  dialogRef.value?.showModal()
}

watch(progressKey, key => {
  endTour()
  const saved = readSetting(key)
  completedIds.value = new Set(Array.isArray(saved) ? saved : [])
}, { immediate: true })

watch([() => route.name, availableTopics], ([name, topics]) => {
  if (!tour.value) return
  if (!topics.some(topic => topic.id === tour.value.id)) {
    endTour()
    return
  }
  if (name === stepRoute(activeStep.value)) return
  if (activeStep.value.actionTarget && nextStep.value && name === stepRoute(nextStep.value)) advanceTour()
  else endTour()
})

onBeforeUnmount(() => {
  launchAttempt += 1
  clearToast()
})

defineExpose({ open })
</script>

<style scoped>
.manual-theme {
  color-scheme: light;
  --manual-bg: #fdfefe;
  --manual-secondary: #f2f5f6;
  --manual-control: #f6f8fa;
  --manual-hover: #edf2f5;
  --manual-border: #dce5ec;
  --manual-thread: #d1dce4;
  --manual-text: #162033;
  --manual-muted: #526579;
  --manual-chevron: #8899a9;
  --manual-accent: #0c746d;
  --manual-accent-solid: #0c746d;
  --manual-accent-soft: #eaf5f3;
  --manual-accent-hover: #e0f0ee;
  --manual-accent-border: #a4d0c8;
  --manual-error: #912d38;
  --manual-error-bg: #fff2f3;
  color: var(--manual-text);
}

.manual-theme[data-theme="dark"] {
  color-scheme: dark;
  --manual-bg: #1b2022;
  --manual-secondary: #202729;
  --manual-control: #252d30;
  --manual-hover: #2b3538;
  --manual-border: #374449;
  --manual-thread: #435054;
  --manual-text: #e7eef0;
  --manual-muted: #acbdc2;
  --manual-chevron: #809497;
  --manual-accent: #83d8c9;
  --manual-accent-solid: #15766d;
  --manual-accent-soft: #233b39;
  --manual-accent-hover: #2b4743;
  --manual-accent-border: #487770;
  --manual-error: #ffb0b7;
  --manual-error-bg: #40282d;
}

.tutorial-manual {
  box-sizing: border-box;
  width: min(880px, calc(100% - 28px));
  max-width: none;
  max-height: calc(100dvh - 28px);
  margin: auto;
  padding: 0;
  overflow: hidden;
  background: var(--manual-bg);
  border: 1px solid var(--manual-border);
  border-radius: 16px;
  box-shadow: 0 20px 60px #10192340;
}

.tutorial-manual::backdrop {
  background: #11182775;
}

.manual-content {
  display: flex;
  flex-direction: column;
  height: min(620px, calc(100dvh - 30px));
  font-size: 13px;
  line-height: 1.45;
}

.manual-header,
.manual-footer,
.manual-section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.manual-header {
  flex: none;
  padding: 16px 24px;
  border-bottom: 1px solid var(--manual-border);
}

.manual-title,
.manual-tools {
  display: flex;
  align-items: center;
  gap: 8px;
}

.manual-title h2 {
  margin: 0;
  font-size: 18px;
  line-height: 1.35;
  outline: none;
}

.manual-badge {
  padding: 3px 7px;
  border-radius: 5px;
  color: var(--manual-accent);
  background: var(--manual-accent-soft);
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
}

.manual-heading p {
  margin: 4px 0 0;
  color: var(--manual-muted);
  font-size: 12px;
}

.manual-search {
  display: flex;
  align-items: center;
  gap: 7px;
  box-sizing: border-box;
  width: 192px;
  height: 32px;
  padding: 0 9px;
  color: var(--manual-muted);
  background: var(--manual-control);
  border: 1px solid var(--manual-border);
  border-radius: 8px;
}

.manual-search svg { flex: none; }
.manual-search input {
  min-width: 0;
  width: 100%;
  padding: 0;
  border: 0;
  outline: none;
  color: var(--manual-text);
  background: transparent;
  font: inherit;
  font-size: 12px;
}

.manual-search input::placeholder { color: var(--manual-muted); opacity: .9; }
.manual-search:focus-within { border-color: var(--manual-accent); }

.manual-icon-button,
.manual-step-marker {
  display: grid;
  flex: none;
  place-items: center;
  box-sizing: border-box;
  width: 32px;
  height: 32px;
  padding: 0;
  color: var(--manual-muted);
  background: transparent;
  border: 1px solid transparent;
  border-radius: 8px;
  cursor: pointer;
}

.manual-theme-toggle,
.manual-done {
  background: var(--manual-control);
  border-color: var(--manual-border);
}

.manual-content button:focus-visible {
  outline: 2px solid var(--manual-accent);
  outline-offset: 2px;
}

.manual-icon-button:hover,
.manual-done:hover { background: var(--manual-hover); }

.manual-body {
  display: grid;
  flex: 1;
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
}

.manual-body.is-split { grid-template-columns: minmax(0, 56fr) minmax(0, 44fr); }

.manual-core,
.manual-advanced { min-width: 0; padding: 24px; }

.manual-advanced { background: var(--manual-secondary); }
.is-split .manual-advanced { border-inline-start: 1px solid var(--manual-border); }

.manual-section-header {
  min-height: 24px;
  margin-bottom: 16px;
}

.manual-section-header h3 {
  margin: 0;
  font-size: 14px;
}

.manual-section-label {
  color: var(--manual-muted);
  font-size: 11px;
  white-space: nowrap;
}

.manual-progress {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 9px;
  color: var(--manual-muted);
  background: var(--manual-secondary);
  border-radius: 6px;
  font-size: 11px;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.manual-progress::before {
  width: 6px;
  height: 6px;
  background: var(--manual-accent);
  border-radius: 50%;
  content: '';
}

.manual-primary-topics,
.manual-advanced-group ul {
  display: grid;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.manual-step {
  position: relative;
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr);
  column-gap: 12px;
}

.manual-step:not(:last-child)::after {
  position: absolute;
  inset: 42px auto -12px 15px;
  width: 2px;
  background: var(--manual-thread);
  content: '';
  pointer-events: none;
}

.manual-step-marker {
  z-index: 1;
  margin-top: 6px;
  background: var(--manual-bg);
  border-color: var(--manual-border);
  border-radius: 50%;
  font: inherit;
  font-size: 12px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.manual-step-marker:hover,
.manual-step-marker.is-current,
.manual-step-marker[aria-pressed="true"] {
  color: var(--manual-accent);
  background: var(--manual-accent-soft);
  border-color: var(--manual-accent-border);
}

.manual-step-title,
.manual-advanced-group h4 {
  margin: 0;
  font-size: 12px;
  font-weight: 600;
}

.manual-step-title { padding: 10px 13px 10px; font-size: 13px; }
.manual-step-tiles {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  padding: 0 13px 8px;
}

.manual-advanced-group + .manual-advanced-group { margin-top: 18px; }
.manual-advanced-group h4 { margin: 0 0 8px 4px; color: var(--manual-muted); }
.manual-advanced-group ul { gap: 4px; }

.manual-empty {
  display: grid;
  align-content: center;
  justify-items: center;
  gap: 7px;
  padding: 20px;
  color: var(--manual-muted);
  text-align: center;
}

.manual-empty p { margin: 0; }

.manual-error {
  flex: none;
  margin: 0;
  padding: 8px 24px;
  color: var(--manual-error);
  background: var(--manual-error-bg);
}

.manual-footer {
  flex: none;
  padding: 11px 24px;
  border-top: 1px solid var(--manual-border);
}

.manual-footer-note,
.manual-footer-actions { display: flex; align-items: center; gap: 8px; }
.manual-footer-note { color: var(--manual-muted); font-size: 12px; }

.manual-footer button {
  min-height: 32px;
  padding: 0 12px;
  border: 1px solid transparent;
  border-radius: 8px;
  color: inherit;
  font: inherit;
  font-size: 12px;
  white-space: nowrap;
  cursor: pointer;
}

.manual-footer .manual-done { border-color: var(--manual-border); }
.manual-reset { background: transparent; }
.manual-reset:disabled { opacity: .55; cursor: default; }
.manual-reset:not(:disabled):hover { background: var(--manual-hover); }

.tutorial-toast {
  position: fixed;
  z-index: 2147483002;
  inset-inline-end: 20px;
  bottom: 20px;
  display: flex;
  align-items: center;
  gap: 10px;
  box-sizing: border-box;
  width: max-content;
  min-width: 190px;
  max-width: calc(100vw - 40px);
  padding: 10px 13px;
  background: var(--manual-bg);
  border: 1px solid var(--manual-accent-border);
  border-radius: 8px;
  box-shadow: 0 8px 22px #1019232e;
  pointer-events: none;
  font-size: 13px;
}

.tutorial-toast svg { flex: none; color: var(--manual-accent); }
.tutorial-toast small { display: block; color: var(--manual-muted); margin-top: 2px; }
.manual-toast-enter-active,
.manual-toast-leave-active { transition: opacity .16s, transform .16s; }
.manual-toast-enter-from,
.manual-toast-leave-to { opacity: 0; transform: translateY(4px); }

@media (max-width: 760px) {
  .manual-body.is-split {
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
  }

  .is-split .manual-advanced {
    border-inline-start: 0;
    border-top: 1px solid var(--manual-border);
  }
}

@media (max-width: 540px) {
  .manual-header { flex-direction: column; align-items: stretch; gap: 10px; }
  .manual-header, .manual-footer, .manual-core, .manual-advanced, .manual-error { padding-inline: 16px; }
  .manual-core, .manual-advanced { padding-block: 16px; }
  .manual-search { flex: 1; width: auto; min-width: 0; }
  .manual-step { column-gap: 8px; }
  .manual-step-tiles { padding-inline: 0; gap: 7px; }
}

@media (max-width: 390px) {
  .manual-step-tiles { grid-template-columns: minmax(0, 1fr); }
}

@media (prefers-reduced-motion: reduce) {
  .manual-toast-enter-active,
  .manual-toast-leave-active { transition: none; }
}
</style>
