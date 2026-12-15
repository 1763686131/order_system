import { nextTick, onBeforeUnmount, toRaw, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useDocumentDraftStore } from '@/stores/documentDraft'

export function captureDocumentViewport() {
  const form = document.querySelector('.business-document-form')
  const inputs = Array.from(form?.querySelectorAll('input, select, textarea') || [])
  return {
    scrollTop: document.querySelector('.main-content')?.scrollTop || 0,
    tableScrollLeft: form?.querySelector('.products-table-wrapper')?.scrollLeft || 0,
    activeFieldIndex: inputs.indexOf(document.activeElement)
  }
}

export async function restoreDocumentViewport(viewport) {
  if (!viewport) return
  await nextTick()
  const main = document.querySelector('.main-content')
  const form = document.querySelector('.business-document-form')
  if (main) main.scrollTop = viewport.scrollTop || 0
  const table = form?.querySelector('.products-table-wrapper')
  if (table) table.scrollLeft = viewport.tableScrollLeft || 0
  const input = form?.querySelectorAll('input, select, textarea')[viewport.activeFieldIndex]
  input?.focus({ preventScroll: true })
}

export function useDocumentDraft(props, ui) {
  const route = useRoute()
  const store = useDocumentDraftStore()
  const type = props.documentType
  const purchaseOrder = type === 'purchase-order'
  const path = route.fullPath
  let ready = false
  let timer
  const persistDraft = () => {
    clearTimeout(timer)
    timer = undefined
    if (!ready || ui.loading || ui.loadFailed || ui.readOnly) return
    const form = JSON.parse(JSON.stringify(purchaseOrder ? toRaw(ui.form) : ui.form))
    if (!purchaseOrder) form.items.forEach(item => { item.showDropdown = false; item.filteredProducts = [] })
    store.saveDraft(type, {
      path, action: props.action, documentId: props.documentId, form,
      savedDocumentId: ui.savedDocumentId ?? ui.savedReturnId,
      viewport: captureDocumentViewport()
    })
  }
  const discardDraft = () => {
    ready = false
    clearTimeout(timer)
    store.clearDraft(type)
  }
  watch(() => ui.loading, async loading => {
    if (loading || ui.loadFailed || ui.readOnly) return
    const saved = store.drafts[type]
    if (saved?.path === path) {
      let restored = true
      if (ui.restoreDraft) restored = (await ui.restoreDraft(saved)) !== false
      else {
        ui.form = JSON.parse(JSON.stringify(saved.form))
        if (type === 'purchase') ui.savedDocumentId = saved.savedDocumentId ?? props.documentId
        else ui.savedReturnId = saved.savedDocumentId ?? props.documentId
      }
      if (restored) await restoreDocumentViewport(saved.viewport)
      else store.clearDraft(type)
    }
    ready = true
    persistDraft()
  }, { immediate: true })
  // Purchase lines have flat fields. Skip the nested read-only review history.
  watch(() => ui.form, () => {
    if (!ready) return
    clearTimeout(timer)
    timer = setTimeout(persistDraft, purchaseOrder ? 400 : 120)
  }, { deep: purchaseOrder ? 3 : true })
  const flushPending = () => {
    if (timer !== undefined) persistDraft()
  }
  if (purchaseOrder) window.addEventListener('pagehide', flushPending)
  onBeforeUnmount(() => {
    if (purchaseOrder) window.removeEventListener('pagehide', flushPending)
    persistDraft()
    ready = false
  })
  return { discardDraft }
}
