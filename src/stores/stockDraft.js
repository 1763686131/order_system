import { defineStore } from 'pinia'

// Stock drafts intentionally live only in Pinia memory. They are not sent to
// the API and disappear when the application process is restarted.
export const useStockDraftStore = defineStore('stockDraft', {
  state: () => ({
    inboundByEntry: {}
  }),

  actions: {
    getInboundDraft(entry) {
      return this.inboundByEntry[entry] || null
    },

    saveInboundDraft(entry, draft) {
      this.inboundByEntry[entry] = JSON.parse(JSON.stringify(draft))
    },

    clearInboundDraft(entry) {
      delete this.inboundByEntry[entry]
    }
  }
})
