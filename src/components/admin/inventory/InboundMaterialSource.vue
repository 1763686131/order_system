<template>
  <section v-if="sourceId || sourceNo" class="inbound-material-source" aria-label="来源原材料出库单">
    <header class="source-header">
      <p class="source-title">来源原材料出库单</p>
      <RouterLink
        v-if="canReadOutbound && directlyReadableSource"
        class="source-link"
        :to="{ name: 'admin-inventory-material-outbounds', query: { documentId: String(sourceId) } }"
      >查看原出库单</RouterLink>
    </header>

    <dl class="source-metadata">
      <div>
        <dt>来源单号</dt>
        <dd>{{ sourceNo || '—' }}</dd>
      </div>
      <div v-if="sourceStage">
        <dt>来源状态</dt>
        <dd>{{ sourceStage }}</dd>
      </div>
      <template v-if="source">
        <div>
          <dt>出库日期</dt>
          <dd>
            <time v-if="source.documentDate" :datetime="source.documentDate">{{ source.documentDate }}</time>
            <template v-else>—</template>
          </dd>
        </div>
        <div>
          <dt>出库仓库</dt>
          <dd>{{ source.warehouseName || '—' }}</dd>
        </div>
      </template>
    </dl>

    <details v-if="source" class="inbound-material-source__details" :open="defaultOpen">
      <summary>原材料出库明细</summary>
      <div v-if="source.items.length" class="source-table-scroll" role="region" aria-label="原材料出库明细表" tabindex="0">
        <table v-table-layout="sourceTableLayout" class="source-table" aria-label="原材料出库明细">
          <colgroup>
            <col data-column-key="index" data-column-fixed="start" data-column-hideable="false" data-resizable="false" />
            <col data-column-key="product" data-column-hideable="false" data-min-width="104" />
            <col data-column-key="code" data-column-hideable="false" data-min-width="88" />
            <col data-column-key="specification" data-column-hideable="false" />
            <col data-column-key="attribute" data-column-hideable="false" />
            <col data-column-key="quantity" data-column-hideable="false" data-min-width="80" />
            <col data-column-key="remark" data-column-hideable="false" data-min-width="88" />
          </colgroup>
          <thead>
            <tr>
              <th scope="col" class="source-index">序号</th>
              <th scope="col">原材料名称</th>
              <th scope="col">原材料编码</th>
              <th scope="col">规格</th>
              <th scope="col">属性</th>
              <th scope="col" class="source-quantity">出库数量</th>
              <th scope="col">行内备注</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(item, index) in source.items" :key="item.id ?? index">
              <td class="source-index">{{ index + 1 }}</td>
              <td>{{ item.productName || '—' }}</td>
              <td>{{ item.productCode || '—' }}</td>
              <td>{{ item.specification || '—' }}</td>
              <td>{{ item.variantName || '—' }}</td>
              <td class="source-quantity">{{ item.quantity }}</td>
              <td class="source-line-remark">{{ item.remark || '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="source-empty">暂无原材料出库明细。</p>
    </details>

    <dl v-if="source" class="source-footer">
      <div class="source-footer-remark">
        <dt>单据备注</dt>
        <dd>{{ source.remark || '—' }}</dd>
      </div>
      <div>
        <dt>制单人</dt>
        <dd>{{ source.createdBy || '—' }}</dd>
      </div>
      <div>
        <dt>审核人</dt>
        <dd>{{ source.auditedBy || '—' }}</dd>
      </div>
    </dl>
  </section>
</template>

<script setup>
import { computed, shallowRef, watch } from 'vue'
import { RouterLink } from 'vue-router'
import request from '@/api/request'
import vTableLayout from '@/directives/tableLayout'
import { useUserStore } from '@/stores/user'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS } from '@/utils/adminAccess'

const props = defineProps({
  receipt: { type: Object, required: true },
  defaultOpen: Boolean,
})

function documentId(value) {
  return (typeof value === 'string' || typeof value === 'number')
    && /^[1-9]\d*$/.test(value) && Number.isSafeInteger(Number(value))
    ? Number(value) : null
}

function formatQuantity(quantity, unit) {
  if (quantity == null || quantity === '' || !Number.isFinite(Number(quantity))) return '—'
  const formatted = Number(quantity).toLocaleString('zh-CN', { maximumFractionDigits: 4 })
  return unit ? `${formatted} ${unit}` : formatted
}

const userStore = useUserStore()
const canReadOutbound = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.INVENTORY.MATERIAL_OUTBOUNDS))
const sourceId = computed(() => documentId(props.receipt.sourceMaterialOutboundId))
const inboundId = computed(() => documentId(props.receipt.id))
const storeId = computed(() => documentId(props.receipt.storeId))
const directlyReadableSource = shallowRef(null)
const projectedSource = computed(() => normalizeSource(props.receipt.sourceMaterialOutbound, sourceId.value, inboundId.value, storeId.value))
const source = computed(() => projectedSource.value || (canReadOutbound.value ? directlyReadableSource.value : null))
const sourceNo = computed(() => props.receipt.sourceMaterialOutboundNo || source.value?.documentNo || (sourceId.value ? `#${sourceId.value}` : ''))
const sourceStage = computed(() => {
  if (props.receipt.sourceVoided || source.value?.voidedAt) return '已作废（已留档）'
  if (props.receipt.sourceDeletionPending ?? source.value?.deleteRequestedAt) return '作废审批中'
  return ''
})
const sourceTableLayout = computed(() => ({
  storageKey: 'inventory-finished-inbound-source-lines',
  resizeMode: 'fit',
  fillColumnKey: 'remark',
  minWidth: 64,
  structureKey: JSON.stringify(source.value?.items.map((item, index) => item.id ?? index) ?? [])
}))

function normalizeSource(document, id, receiptId, receiptStore) {
  if (!document || !id || !receiptId || !receiptStore || documentId(document.id) !== id
      || documentId(document.finishedInboundId) !== receiptId || documentId(document.storeId) !== receiptStore) return null
  return {
    documentNo: document.documentNo,
    documentDate: document.documentDate,
    warehouseName: document.warehouseName,
    voidedAt: document.voidedAt,
    deleteRequestedAt: document.deleteRequestedAt,
    remark: document.remark,
    createdBy: document.createdBy,
    auditedBy: document.auditedBy,
    items: (Array.isArray(document.items) ? document.items : []).filter(Boolean).map(item => ({
      id: item.id,
      productName: item.productName,
      productCode: item.productCode,
      specification: item.specification,
      variantName: item.variantName,
      quantity: formatQuantity(item.quantity, item.unit),
      remark: item.remark
    }))
  }
}

watch([sourceId, inboundId, storeId, canReadOutbound, () => userStore.id], async ([id, receiptId, receiptStore, allowed], _, onCleanup) => {
  directlyReadableSource.value = null
  if (!id || !receiptId || !receiptStore || !allowed) return

  const controller = new AbortController()
  onCleanup(() => controller.abort())

  try {
    const document = await request.get(`/material-outbounds/${id}`, {
      params: { view: 'admin' },
      signal: controller.signal
    })
    if (!controller.signal.aborted) directlyReadableSource.value = normalizeSource(document, id, receiptId, receiptStore)
  } catch {
    // An unavailable or out-of-scope source must not affect the receipt editor.
  }
}, { immediate: true })
</script>

<style scoped>
.inbound-material-source {
  min-width: 0;
  padding: 12px 16px;
  border: 1px solid #dce6e8;
  border-radius: 10px;
  background: #fff;
  font-size: 13px;
}
.source-header {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px 16px;
}
.source-title { margin: 0; font-size: 15px; font-weight: 700; line-height: 1.4; }
.source-link { color: #08765a; text-underline-offset: 3px; }
.source-metadata, .source-footer { display: flex; flex-wrap: wrap; gap: 6px 24px; margin: 8px 0 0; }
.source-metadata > div, .source-footer > div { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 8px; min-width: 0; }
.source-metadata dt, .source-footer dt, .source-empty { color: #62717f; }
.source-metadata dd, .source-footer dd { min-width: 0; margin: 0; font-weight: 600; overflow-wrap: anywhere; }
.inbound-material-source__details { margin-top: 9px; }
.inbound-material-source__details summary { width: fit-content; color: #08765a; cursor: pointer; }
.inbound-material-source__details summary, .source-link { min-height: 24px; line-height: 24px; }
.source-table-scroll { max-height: min(35vh, 17rem); overflow: auto; margin-top: 5px; }
/* Compact columns plus the minimum readable space for the flexible remark column. */
.source-table { width: 100%; min-width: 624px; table-layout: fixed; border-spacing: 0; }
.source-table col[data-column-key='index'] { width: 44px; }
.source-table col[data-column-key='product'] { width: 136px; }
.source-table col[data-column-key='code'] { width: 108px; }
.source-table col:is([data-column-key='specification'], [data-column-key='attribute']) { width: 80px; }
.source-table col[data-column-key='quantity'] { width: 88px; }
.source-table :is(th, td) { padding: 7px 8px; border-bottom: 1px solid #e1e8eb; text-align: left; overflow-wrap: anywhere; }
.source-table th { position: sticky; top: 0; color: #334452; background: #f3f7f8; }
.source-table .source-index { text-align: center; font-variant-numeric: tabular-nums; }
.source-table td.source-index { color: #62717f; }
.source-table .source-quantity { text-align: right; font-variant-numeric: tabular-nums; }
.source-line-remark, .source-footer-remark dd { white-space: pre-wrap; }
.source-footer { align-items: baseline; padding: 7px 10px; border-radius: 4px; background: #f3f7f8; }
.source-footer > .source-footer-remark { display: grid; flex: 1 1 16rem; grid-template-columns: auto minmax(0, 1fr); }
.source-footer-remark dd { font-weight: 400; }
.source-empty { margin: 6px 0 0; }
</style>
