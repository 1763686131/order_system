<template>
  <Teleport to="body">
    <section :id="id" class="goods-hover-table" :style="position" role="region" :aria-labelledby="`${id}-title`">
      <header class="goods-hover-heading">
        <strong :id="`${id}-title`">{{ title }}</strong>
        <span v-if="subtitle">{{ subtitle }}</span>
      </header>
      <table v-if="rows.length">
        <colgroup>
          <col v-for="column in columns" :key="column.key" :style="{ width: column.width }" />
        </colgroup>
        <thead>
          <tr>
            <th v-for="column in columns" :key="column.key" scope="col" :class="{ numeric: column.numeric }">
              {{ column.label }}
            </th>
          </tr>
        </thead>
        <tbody
          :class="{ 'goods-hover-short-page': spacerRows > 0 }"
          :style="spacerRows ? { '--goods-hover-spacer-rows': spacerRows } : undefined"
        >
          <tr v-for="(row, index) in pageRows" :key="row.key ?? index">
            <td v-for="column in columns" :key="column.key" :class="{ numeric: column.numeric }">
              {{ row[column.key] ?? '—' }}
            </td>
          </tr>
        </tbody>
        <tfoot v-if="footerValues">
          <tr>
            <td v-for="column in columns" :key="column.key" :class="{ numeric: column.numeric }">
              {{ footerValues[column.key] }}
            </td>
          </tr>
        </tfoot>
      </table>
      <p v-else class="goods-hover-note">{{ emptyText }}</p>
      <footer v-if="pageCount > 1" class="goods-hover-footer">
        <span>{{ remainingRows > 0 ? `另有 ${remainingRows} 项` : '已到末页' }}</span>
        <div class="goods-hover-pagination" role="group" aria-label="明细分页">
          <button
            ref="previousButton"
            type="button"
            aria-label="上一页"
            :disabled="currentPage === 1"
            @click="changePage(-1, $event)"
          ><ChevronLeft :size="14" aria-hidden="true" /></button>
          <span aria-live="polite">{{ currentPage }} / {{ pageCount }}</span>
          <button
            ref="nextButton"
            type="button"
            aria-label="下一页"
            :disabled="currentPage === pageCount"
            @click="changePage(1, $event)"
          ><ChevronRight :size="14" aria-hidden="true" /></button>
        </div>
      </footer>
    </section>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import { ChevronLeft, ChevronRight } from '@lucide/vue'

const props = defineProps({
  id: { type: String, required: true },
  position: { type: Object, required: true },
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  columns: { type: Array, required: true },
  rows: { type: Array, required: true },
  pageSize: { type: Number, required: true },
  footerValues: { type: Object, default: null },
  emptyText: { type: String, default: '暂无明细' }
})

const page = ref(1)
const previousButton = ref(null)
const nextButton = ref(null)
const pageCount = computed(() => Math.max(1, Math.ceil(props.rows.length / props.pageSize)))
const currentPage = computed(() => Math.min(page.value, pageCount.value))
const pageEnd = computed(() => currentPage.value * props.pageSize)
const pageRows = computed(() => props.rows.slice(pageEnd.value - props.pageSize, pageEnd.value))
const remainingRows = computed(() => Math.max(0, props.rows.length - pageEnd.value))
const spacerRows = computed(() => pageCount.value > 1 ? props.pageSize - pageRows.value.length : 0)

async function changePage(direction, { currentTarget }) {
  const targetPage = currentPage.value + direction
  if (targetPage < 1 || targetPage > pageCount.value) return
  const buttonWasFocused = currentTarget === currentTarget.ownerDocument.activeElement
  page.value = targetPage
  // Keep keyboard focus in the pager if this action disables the focused button.
  if (buttonWasFocused) {
    await nextTick()
    if (currentTarget.disabled) {
      const availableButton = direction < 0 ? nextButton.value : previousButton.value
      availableButton?.focus({ preventScroll: true })
    }
  }
}
</script>

<style scoped>
.goods-hover-table {
  position: fixed;
  z-index: 2147481700;
  box-sizing: border-box;
  overflow: auto;
  color: #334155;
  background: #fff;
  border: 1px solid #dbe4ed;
  border-radius: 6px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.14);
  font-size: 12px;
  line-height: 16px;
}

.goods-hover-heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  padding: 5px 8px;
  line-height: 16px;
}

.goods-hover-heading strong {
  min-width: 0;
  overflow: hidden;
  color: #1e293b;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.goods-hover-heading span {
  flex-shrink: 0;
  color: #64748b;
  font-size: 11px;
}

.goods-hover-table table {
  width: 100%;
  table-layout: fixed;
  border-collapse: separate;
  border-spacing: 0;
}

.goods-hover-table :is(th, td) {
  overflow: hidden;
  padding: 4px 5px;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.goods-hover-table :is(th, td) + :is(th, td) {
  border-left: 1px solid #dbe4ed;
}

.goods-hover-table .numeric {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.goods-hover-table thead th {
  padding-block: 4px;
  color: #475569;
  background: #f1f5f9;
  border-bottom: 1px solid #dbe4ed;
  font-size: 11px;
  font-weight: 600;
  line-height: 16px;
}

.goods-hover-table tbody tr + tr td {
  border-top: 1px solid #edf1f5;
}

.goods-hover-table tbody tr:nth-child(even) {
  background: #f8fafc;
}

/* Reserve the row space on a short last page so the pager stays under the pointer. */
.goods-hover-short-page::after {
  display: table-row;
  height: calc(var(--goods-hover-spacer-rows) * 25px);
  content: "";
}

.goods-hover-table tbody td:first-child {
  color: #1e293b;
  font-weight: 600;
}

.goods-hover-table tfoot td {
  padding-block: 4px;
  color: #1e293b;
  background: #f1f5f9;
  border-top: 1px solid #dbe4ed;
  font-weight: 600;
}

.goods-hover-note,
.goods-hover-footer {
  margin: 0;
  padding: 3px 8px;
  color: #64748b;
  border-top: 1px solid #edf1f5;
  font-size: 11px;
  line-height: 16px;
}

.goods-hover-footer,
.goods-hover-pagination {
  display: flex;
  align-items: center;
  gap: 6px;
}

.goods-hover-footer {
  justify-content: space-between;
}

.goods-hover-pagination {
  font-variant-numeric: tabular-nums;
}

.goods-hover-pagination button {
  display: grid;
  width: 24px;
  height: 22px;
  padding: 0;
  place-items: center;
  color: #334155;
  background: #fff;
  border: 1px solid #dbe4ed;
  border-radius: 4px;
  cursor: pointer;
}

.goods-hover-pagination button:hover:not(:disabled),
.goods-hover-pagination button:focus-visible {
  background: #f1f5f9;
  border-color: #94a3b8;
}

.goods-hover-pagination button:disabled {
  color: #94a3b8;
  cursor: default;
}
</style>
