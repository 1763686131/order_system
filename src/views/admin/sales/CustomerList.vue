<template>
  <PartyList ref="partyList" entity-type="customer" />
</template>

<script setup>
import { computed, ref } from 'vue'
import PartyList from '@/components/admin/PartyList.vue'

const partyList = ref(null)

defineExpose({
  canExport: computed(() => Boolean(partyList.value?.canExport)),
  handleExport: () => partyList.value?.handleExport(),
  loadCustomers: () => partyList.value?.loadList(),
  handleAdd: () => partyList.value?.handleAdd(),
  handleEdit: record => partyList.value?.handleEdit(record)
})
</script>
