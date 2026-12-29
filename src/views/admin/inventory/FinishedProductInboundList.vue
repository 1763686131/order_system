<template>
  <StockRecordList ref="list" mode="INBOUND" />
</template>

<script setup>
import { computed, ref } from 'vue'
import StockRecordList from '@/views/admin/products/StockRecordList.vue'

defineOptions({ name: 'FinishedProductInboundList' })

const list = ref(null)
const canExport = computed(() => Boolean(list.value?.canExport))

defineExpose({
  canExport,
  closeDrawer: () => list.value?.closeDrawer(),
  exportOrders: () => list.value?.exportExcel(),
  reload: () => list.value?.reload()
})
</script>
