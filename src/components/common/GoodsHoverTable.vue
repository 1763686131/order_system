<template>
  <Teleport to="body">
    <section :id="id" class="goods-hover-table" :style="position" role="tooltip">
      <header class="goods-hover-heading">
        <strong>{{ title }}</strong>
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
        <tbody>
          <tr v-for="(row, index) in rows" :key="row.key ?? index">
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
      <p v-if="totalRows > rows.length" class="goods-hover-note">另有 {{ totalRows - rows.length }} 项</p>
    </section>
  </Teleport>
</template>

<script setup>
defineProps({
  id: { type: String, required: true },
  position: { type: Object, required: true },
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  columns: { type: Array, required: true },
  rows: { type: Array, required: true },
  totalRows: { type: Number, default: 0 },
  footerValues: { type: Object, default: null },
  emptyText: { type: String, default: '暂无明细' }
})
</script>

<style scoped>
.goods-hover-table {
  position: fixed;
  z-index: 2147481700;
  pointer-events: none;
  box-sizing: border-box;
  overflow: hidden;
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

.goods-hover-note {
  margin: 0;
  padding: 3px 8px;
  color: #64748b;
  border-top: 1px solid #edf1f5;
  font-size: 11px;
  line-height: 16px;
}
</style>
