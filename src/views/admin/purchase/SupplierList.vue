<template>
  <PartyList ref="partyList" entity-type="supplier" />
</template>

<script setup>
import { computed, ref } from 'vue'
import PartyList from '@/components/admin/PartyList.vue'

const partyList = ref(null)

defineExpose({
  canExport: computed(() => Boolean(partyList.value?.canExport)),
  handleExport: () => partyList.value?.handleExport(),
  loadSuppliers: () => partyList.value?.loadList(),
  openCreate: () => partyList.value?.handleAdd(),
  openEdit: record => partyList.value?.handleEdit(record)
})
</script>
