import assert from 'node:assert/strict'
import { after, beforeEach, test } from 'node:test'
import { computed } from 'vue'
import {
  DOCUMENT_PARTY_USAGE_STORAGE_KEY,
  recordPartySelection,
  sortPartiesBySelectionUsage
} from './documentPartyUsage.js'

const values = new Map()
const originalWindow = globalThis.window
const originalNow = Date.now
let clock = 0
globalThis.window = {
  localStorage: {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, value),
    removeItem: key => values.delete(key)
  }
}

beforeEach(() => {
  values.clear()
  clock = 0
  Date.now = () => ++clock
})
after(() => {
  Date.now = originalNow
  if (originalWindow === undefined) delete globalThis.window
  else globalThis.window = originalWindow
})

test('ranks parties by selection count, then most recent selection', () => {
  const parties = [{ id: 1 }, { id: 2 }, { id: 3 }]
  const rankedCustomerIds = computed(() =>
    sortPartiesBySelectionUsage(parties, 'customers').map(({ id }) => id)
  )
  assert.deepEqual(rankedCustomerIds.value, [1, 2, 3])

  recordPartySelection('customers', 1)
  recordPartySelection('customers', 2)
  recordPartySelection('customers', 1)

  assert.deepEqual(rankedCustomerIds.value, [1, 2, 3])

  recordPartySelection('customers', 3)
  assert.deepEqual(rankedCustomerIds.value, [1, 3, 2])

  const saved = JSON.parse(values.get(DOCUMENT_PARTY_USAGE_STORAGE_KEY))
  assert.equal(saved.customers['1'].count, 2)
  assert.equal(saved.customers['3'].count, 1)
})

test('keeps customer and supplier selection history separate', () => {
  const suppliers = [{ id: 2 }, { id: 1 }]
  recordPartySelection('suppliers', 1)
  assert.deepEqual(sortPartiesBySelectionUsage(suppliers, 'suppliers').map(({ id }) => id), [1, 2])
  assert.deepEqual(sortPartiesBySelectionUsage(suppliers, 'customers').map(({ id }) => id), [2, 1])
})
