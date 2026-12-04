import { ref } from 'vue'

export const DOCUMENT_PARTY_USAGE_STORAGE_KEY = 'business-document-party-usage:v1'

const PARTY_TYPES = new Set(['customers', 'suppliers'])
const usageRevision = ref(0)

function emptyUsage() {
  return { customers: {}, suppliers: {} }
}

function readUsage() {
  if (typeof window === 'undefined') return emptyUsage()

  try {
    const parsed = JSON.parse(window.localStorage.getItem(DOCUMENT_PARTY_USAGE_STORAGE_KEY) || '{}')
    const result = emptyUsage()
    for (const type of PARTY_TYPES) {
      const source = parsed?.[type]
      if (!source || typeof source !== 'object' || Array.isArray(source)) continue
      for (const [id, entry] of Object.entries(source)) {
        if (!entry || typeof entry !== 'object') continue
        const count = Number(entry.count)
        const lastSelectedAt = Number(entry.lastSelectedAt)
        if (Number.isFinite(count) && count > 0) {
          result[type][id] = {
            count,
            lastSelectedAt: Number.isFinite(lastSelectedAt) ? lastSelectedAt : 0
          }
        }
      }
    }
    return result
  } catch {
    return emptyUsage()
  }
}

export function sortPartiesBySelectionUsage(parties, type) {
  if (!PARTY_TYPES.has(type) || !Array.isArray(parties)) return parties || []

  // Make usage changes invalidate consumers such as the open selection dropdown.
  usageRevision.value
  const usage = readUsage()[type]
  return parties
    .map((party, index) => ({
      party,
      index,
      usage: usage[String(party?.id)] || { count: 0, lastSelectedAt: 0 }
    }))
    .sort((a, b) =>
      b.usage.count - a.usage.count ||
      b.usage.lastSelectedAt - a.usage.lastSelectedAt ||
      a.index - b.index
    )
    .map(entry => entry.party)
}

export function recordPartySelection(type, partyOrId) {
  if (!PARTY_TYPES.has(type)) return
  const id = typeof partyOrId === 'object' && partyOrId !== null
    ? partyOrId.id
    : partyOrId
  if (id == null || String(id).trim() === '') return

  const usage = readUsage()
  const key = String(id)
  const previousCount = Number(usage[type][key]?.count) || 0
  usage[type][key] = { count: previousCount + 1, lastSelectedAt: Date.now() }

  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(DOCUMENT_PARTY_USAGE_STORAGE_KEY, JSON.stringify(usage))
    } catch {
      // Selection must still work when local storage is unavailable or full.
    }
  }
  usageRevision.value += 1
}
