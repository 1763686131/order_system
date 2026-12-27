<template>
  <div class="warehouse-manage-page">
    <!-- 顶部标题与操作栏 -->
    <header class="page-header">
      <div class="header-left">
        <div class="title-row">
          <h2 class="page-title">仓库管理</h2>
          <span v-if="loading" class="summary-badge">正在加载…</span>
          <span v-else-if="loadFailed" class="summary-badge">加载失败</span>
          <span v-else class="summary-badge">
            {{ totalStats.storeCount }} 家门店 · {{ totalStats.warehouseCount }} 个仓库 · {{ totalStats.categoryCount }} 个分类
          </span>
        </div>
      </div>

      <div class="header-actions">
        <!-- 门店分段筛选（保留教程引导锚点） -->
        <div class="store-tabs" data-tutorial-target="warehouse-store" role="tablist" aria-label="门店筛选">
          <button
            type="button"
            class="store-tab"
            :class="{ active: selectedStoreId === '' }"
            @click="handleStoreChange('')"
          >
            全部门店
          </button>
          <button
            v-for="(store, idx) in stores"
            :key="store.id"
            type="button"
            class="store-tab"
            :class="[{ active: selectedStoreId === store.id }, getThemeClass(idx)]"
            @click="handleStoreChange(store.id)"
          >
            <span class="tab-dot"></span>
            {{ store.name }}
          </button>
        </div>

        <!-- 搜索框 -->
        <div class="search-box">
          <svg class="search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <circle cx="11" cy="11" r="7" />
            <path d="M20 20l-3.5-3.5" stroke-linecap="round" />
          </svg>
          <input
            v-model.trim="searchKeyword"
            type="text"
            class="search-input"
            placeholder="搜索仓库或分类..."
          />
          <button
            v-if="searchKeyword"
            type="button"
            class="search-clear"
            aria-label="清空搜索"
            @click="searchKeyword = ''"
          >
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M18 6L6 18M6 6l12 12" stroke-linecap="round" />
            </svg>
          </button>
        </div>

        <!-- 主按钮（保留教程引导锚点） -->
        <button
          v-if="canWarehouse('create')"
          type="button"
          class="btn-primary"
          data-tutorial-target="warehouse-add"
          :disabled="busy || loadFailed"
          @click="handleAddWarehouse()"
        >
          <svg class="btn-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
            <path d="M12 5v14M5 12h14" stroke-linecap="round" />
          </svg>
          <span>新增仓库</span>
        </button>
      </div>
    </header>

    <!-- 按门店分组的主内容区 -->
    <main v-if="groupedStores.length > 0" class="store-groups">
      <section
        v-for="group in groupedStores"
        :key="group.store.id"
        class="store-section"
        :class="getThemeClass(group.themeIndex)"
      >
        <!-- 门店分组头部（全部门店视图展示分组栏，单店视图精简为轻量上下文条） -->
        <div class="store-section-header">
          <div class="store-heading">
            <span class="store-accent-bar"></span>
            <h3 class="store-section-title">{{ group.store.name }}</h3>
            <span class="store-section-meta">
              {{ group.warehouses.length }} 个仓库 · {{ group.totalCategories }} 个分类
            </span>
          </div>
          <button
            v-if="canWarehouse('create')"
            type="button"
            class="btn-text-add"
            :disabled="busy"
            @click="handleAddWarehouse(group.store.id)"
          >
            <svg class="btn-svg-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M12 5v14M5 12h14" stroke-linecap="round" />
            </svg>
            <span>在此门店新增仓库</span>
          </button>
        </div>

        <!-- 仓库卡片网格 -->
        <div class="warehouse-grid">
          <article
            v-for="warehouse in group.warehouses"
            :key="warehouse.id"
            class="warehouse-card"
          >
            <!-- 卡片头部 -->
            <div class="warehouse-header">
              <div class="warehouse-info">
                <div class="warehouse-title-line">
                  <h4 class="warehouse-name">{{ warehouse.name }}</h4>
                  <span v-if="warehouse.code" class="warehouse-code">{{ warehouse.code }}</span>
                </div>
                <div class="warehouse-meta">
                  <span v-if="!selectedStoreId" class="warehouse-store-tag">
                    {{ group.store.name }}
                  </span>
                  <span class="warehouse-stats">{{ warehouse.categories.length }} 个分类</span>
                </div>
              </div>

              <div class="warehouse-actions">
                <button
                  v-if="canWarehouse('edit')"
                  type="button"
                  class="icon-btn"
                  title="修改仓库"
                  aria-label="修改仓库"
                  :disabled="busy"
                  @click="handleEditWarehouse(warehouse)"
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                    <path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7" stroke-linecap="round" stroke-linejoin="round" />
                    <path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z" stroke-linecap="round" stroke-linejoin="round" />
                  </svg>
                </button>
                <button
                  v-if="canWarehouse('delete')"
                  type="button"
                  class="icon-btn icon-btn-danger"
                  title="删除仓库"
                  aria-label="删除仓库"
                  :disabled="busy"
                  @click="requestDeleteWarehouse(warehouse)"
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                    <path d="M3 6h18M8 6V4a2 2 0 012-2h4a2 2 0 012 2v2m3 0v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6h14z" stroke-linecap="round" stroke-linejoin="round" />
                  </svg>
                </button>
              </div>
            </div>

            <!-- 分类列表区（去嵌套，扁平分割线） -->
            <div class="category-body">
              <div class="category-subheader">
                <span class="category-label">下属分类</span>
                <span class="category-hint">悬停可编辑或删除</span>
              </div>

              <ul v-if="warehouse.categories.length > 0" class="category-list">
                <li
                  v-for="category in warehouse.categories"
                  :key="category.id"
                  class="category-item"
                >
                  <!-- 行内编辑态 -->
                  <div
                    v-if="isEditingCategory(warehouse.id, category.id)"
                    class="inline-editor"
                  >
                    <input
                      ref="categoryInputs"
                      v-model.trim="editingCategory.name"
                      type="text"
                      class="inline-input"
                      placeholder="输入分类名称"
                      :readonly="savingCategory"
                      @keyup.enter="confirmEditCategory(warehouse, category)"
                      @keyup.esc="cancelCategoryEdit"
                    />
                    <button
                      type="button"
                      class="inline-btn inline-btn-save"
                      :disabled="busy"
                      @click="confirmEditCategory(warehouse, category)"
                    >
                      {{ savingCategory ? '保存中…' : '保存' }}
                    </button>
                    <button
                      type="button"
                      class="inline-btn inline-btn-cancel"
                      :disabled="savingCategory"
                      @click="cancelCategoryEdit"
                    >
                      取消
                    </button>
                  </div>

                  <!-- 常规展示态 -->
                  <template v-else>
                    <div class="category-main">
                      <span class="category-dot"></span>
                      <span class="category-name">{{ category.name }}</span>
                      <span
                        v-if="typeof category.productCount === 'number'"
                        class="category-count"
                        :class="{ 'is-empty': category.productCount === 0 }"
                      >
                        {{ category.productCount }} 件商品
                      </span>
                    </div>

                    <div class="category-actions">
                      <button
                        v-if="canCategory('edit')"
                        type="button"
                        class="icon-btn-sm"
                        title="修改分类"
                        aria-label="修改分类"
                        :disabled="busy"
                        @click="startEditCategory(warehouse.id, category)"
                      >
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                          <path d="M12 20h9M16.5 3.5a2.121 2.121 0 013 3L7 19l-4 1 1-4L16.5 3.5z" stroke-linecap="round" stroke-linejoin="round" />
                        </svg>
                      </button>
                      <button
                        v-if="canCategory('delete')"
                        type="button"
                        class="icon-btn-sm icon-btn-danger"
                        title="删除分类"
                        aria-label="删除分类"
                        :disabled="busy"
                        @click="requestDeleteCategory(warehouse, category)"
                      >
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                          <path d="M18 6L6 18M6 6l12 12" stroke-linecap="round" />
                        </svg>
                      </button>
                    </div>
                  </template>
                </li>
              </ul>

              <div v-else class="empty-category">
                暂无分类，点击下方按钮快速添加
              </div>

              <!-- 底部行内新增分类 -->
              <div class="category-footer">
                <div v-if="addingCategoryWarehouseId === warehouse.id" class="inline-editor">
                  <input
                    ref="categoryInputs"
                    v-model.trim="newCategoryName"
                    type="text"
                    class="inline-input"
                    placeholder="输入新分类名称，按 Enter 保存"
                    :readonly="savingCategory"
                    @keyup.enter="confirmAddCategory(warehouse)"
                    @keyup.esc="cancelCategoryEdit"
                  />
                  <button
                    type="button"
                    class="inline-btn inline-btn-save"
                    :disabled="busy"
                    @click="confirmAddCategory(warehouse)"
                  >
                    {{ savingCategory ? '保存中…' : '添加' }}
                  </button>
                  <button
                    type="button"
                    class="inline-btn inline-btn-cancel"
                    :disabled="savingCategory"
                    @click="cancelCategoryEdit"
                  >
                    取消
                  </button>
                </div>
                <button
                  v-else-if="canCategory('create')"
                  type="button"
                  class="btn-add-category"
                  :disabled="busy"
                  @click="startAddCategory(warehouse.id)"
                >
                  <svg class="btn-svg-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                    <path d="M12 5v14M5 12h14" stroke-linecap="round" />
                  </svg>
                  <span>新增分类</span>
                </button>
              </div>
            </div>
          </article>

          <!-- 门店区块尾部快捷新增幽灵卡片 -->
          <button
            v-if="!searchKeyword && canWarehouse('create')"
            type="button"
            class="warehouse-ghost-card"
            :disabled="busy"
            @click="handleAddWarehouse(group.store.id)"
          >
            <span class="ghost-icon">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
                <path d="M12 5v14M5 12h14" stroke-linecap="round" />
              </svg>
            </span>
            <span class="ghost-title">为 {{ group.store.name }} 新增仓库</span>
            <span class="ghost-desc">自动归属当前门店，可直接配置下属分类</span>
          </button>
        </div>
      </section>
    </main>

    <!-- 全局空状态 -->
    <div v-else class="empty-warehouse">
      <div class="empty-icon">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6">
          <path d="M3 9l9-6 9 6v11a2 2 0 01-2 2H5a2 2 0 01-2-2V9z" stroke-linejoin="round" />
          <path d="M9 22V12h6v10" stroke-linejoin="round" />
        </svg>
      </div>
      <p v-if="loading" class="empty-title" role="status">正在加载门店和仓库…</p>
      <p v-else-if="loadFailed" class="empty-title">门店或仓库加载失败</p>
      <p v-else-if="!stores.length" class="empty-title">暂无启用门店</p>
      <p v-else class="empty-title">
        {{ searchKeyword ? '未找到匹配的仓库或分类' : '暂无仓库数据' }}
      </p>
      <p v-if="!loading && !loadFailed && !stores.length" class="empty-tip">
        请先在门店管理中新增或启用门店
      </p>
      <p v-else-if="!loading && !loadFailed" class="empty-tip">
        {{ searchKeyword ? '尝试更换关键词或清空搜索条件' : '点击右上角“新增仓库”创建第一个仓库' }}
      </p>
      <button
        v-if="loadFailed"
        type="button"
        class="btn-secondary"
        @click="loadData"
      >
        重新加载
      </button>
      <button
        v-else-if="searchKeyword && !loading"
        type="button"
        class="btn-secondary"
        @click="searchKeyword = ''"
      >
        清空搜索
      </button>
    </div>

    <!-- 新增/编辑仓库弹窗 -->
    <div v-if="showWarehouseModal" class="modal-overlay" @click="closeWarehouseModal">
      <div class="modal-container" role="dialog" aria-modal="true" :aria-busy="savingWarehouse" @click.stop>
        <div class="modal-header">
          <h3 class="modal-title">{{ isEditMode ? '编辑仓库' : '新增仓库' }}</h3>
          <button type="button" class="btn-close" aria-label="关闭" :disabled="savingWarehouse" @click="closeWarehouseModal">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M18 6L6 18M6 6l12 12" stroke-linecap="round" />
            </svg>
          </button>
        </div>

        <div class="modal-body">
          <div class="form-group" :data-tutorial-target="!isEditMode ? 'warehouse-code' : undefined">
            <label class="form-label">
              仓库 ID <span class="required-mark">*</span>
            </label>
            <input
              v-model.trim="warehouseForm.code"
              type="text"
              placeholder="例如：WH-A01"
              class="form-input"
              :readonly="savingWarehouse"
            />
          </div>

          <div class="form-group">
            <label class="form-label">
              仓库名称 <span class="required-mark">*</span>
            </label>
            <input
              v-model.trim="warehouseForm.name"
              type="text"
              placeholder="例如：A仓库"
              class="form-input"
              :readonly="savingWarehouse"
            />
          </div>

          <div class="form-group">
            <label class="form-label">
              所属门店 <span class="required-mark">*</span>
            </label>
            <select v-model="warehouseForm.storeId" class="form-input" :disabled="savingWarehouse">
              <option value="">请选择门店</option>
              <option v-for="store in stores" :key="store.id" :value="store.id">
                {{ store.name }}
              </option>
            </select>
          </div>

          <p v-if="formError" class="form-error">{{ formError }}</p>
        </div>

        <div class="modal-footer">
          <button type="button" class="btn-secondary" :disabled="savingWarehouse" @click="closeWarehouseModal">取消</button>
          <button
            type="button"
            class="btn-primary"
            :data-tutorial-target="!isEditMode ? 'warehouse-save' : undefined"
            :disabled="busy"
            @click="saveWarehouse"
          >
            {{ savingWarehouse ? '保存中…' : (isEditMode ? '保存修改' : '确认新增') }}
          </button>
        </div>
      </div>
    </div>

    <!-- 删除确认弹窗 -->
    <div v-if="confirmDialog" class="modal-overlay" @click="closeConfirmDialog">
      <div class="modal-container modal-sm" role="dialog" aria-modal="true" :aria-busy="deleting" @click.stop>
        <div class="modal-header">
          <h3 class="modal-title">{{ confirmDialog.title }}</h3>
          <button type="button" class="btn-close" aria-label="关闭" :disabled="deleting" @click="closeConfirmDialog">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M18 6L6 18M6 6l12 12" stroke-linecap="round" />
            </svg>
          </button>
        </div>

        <div class="modal-body">
          <p class="confirm-text">{{ confirmDialog.message }}</p>
          <div v-if="confirmDialog.warning" class="confirm-warning">
            {{ confirmDialog.warning }}
          </div>
        </div>

        <div class="modal-footer">
          <button type="button" class="btn-secondary" :disabled="deleting" @click="closeConfirmDialog">取消</button>
          <button type="button" class="btn-danger-solid" :disabled="busy" @click="executeConfirmAction">
            {{ deleting ? '删除中…' : '确认删除' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 轻量 Toast 提示 -->
    <transition name="toast-fade">
      <div v-if="toast.visible" class="toast" :class="`toast-${toast.type}`" role="status">
        {{ toast.message }}
      </div>
    </transition>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import request from '@/api/request'
import { useUserStore } from '@/stores/user'

const userStore = useUserStore()
const canWarehouse = action => userStore.hasPerm(`admin.inventory.warehouse.${action}`)
const canCategory = action => userStore.hasPerm(`admin.inventory.warehouse_category.${action}`)

const selectedStoreId = ref('')
const searchKeyword = ref('')
const stores = ref([])
const warehouses = ref([])

const loading = ref(false)
const loadFailed = ref(false)
const savingWarehouse = ref(false)
const savingCategory = ref(false)
const deleting = ref(false)
const busy = computed(() => loading.value || savingWarehouse.value || savingCategory.value || deleting.value)

const showWarehouseModal = ref(false)
const isEditMode = ref(false)
const formError = ref('')
const warehouseForm = ref({
  id: null,
  code: '',
  name: '',
  storeId: ''
})

const addingCategoryWarehouseId = ref(null)
const newCategoryName = ref('')
const editingCategory = ref(null)
const categoryInputs = ref([])
const confirmDialog = ref(null)

const toast = ref({
  visible: false,
  message: '',
  type: 'success'
})
let toastTimer = null
let disposed = false

const showToast = (message, type = 'success') => {
  if (disposed) return
  clearTimeout(toastTimer)
  toast.value = { visible: true, message, type }
  toastTimer = setTimeout(() => {
    toast.value.visible = false
  }, 2400)
}

const showRequestError = (error) => {
  showToast(error?.response?.data?.error || '操作失败', 'error')
}

const runMutation = async (pending, update) => {
  if (busy.value) return
  pending.value = true
  try {
    await update()
  } catch (error) {
    showRequestError(error)
  } finally {
    pending.value = false
  }
}

const normalizeCategory = (category) => ({
  ...category,
  productCount: Number.isSafeInteger(category.productCount) && category.productCount >= 0
    ? category.productCount
    : undefined
})

const normalizeWarehouse = (warehouse) => ({
  ...warehouse,
  categories: Array.isArray(warehouse.categories)
    ? warehouse.categories.filter((category) => category?.id != null).map(normalizeCategory)
    : []
})

const loadData = async () => {
  if (busy.value) return
  loading.value = true
  loadFailed.value = false
  try {
    const [storeList, warehouseList] = await Promise.all([
      request({ url: '/stores', method: 'GET' }),
      request({ url: '/warehouses', method: 'GET' })
    ])
    if (!Array.isArray(storeList) || !Array.isArray(warehouseList)) {
      throw new TypeError('门店或仓库列表格式无效')
    }
    if (disposed) return

    const loadedWarehouses = warehouseList.map(normalizeWarehouse)
    stores.value = storeList.filter((store) => store.status === 'active')
    warehouses.value = loadedWarehouses
  } catch (error) {
    loadFailed.value = true
    showRequestError(error)
  } finally {
    loading.value = false
  }
}

const getThemeClass = (index) => `store-theme-${index % 4}`
const countCategories = (list) => list.reduce((sum, warehouse) => sum + warehouse.categories.length, 0)

const allStoreGroups = computed(() => stores.value.map((store, index) => {
  const storeWarehouses = warehouses.value.filter((warehouse) => Number(warehouse.storeId) === Number(store.id))
  return {
    store,
    themeIndex: index,
    warehouses: storeWarehouses,
    totalCategories: countCategories(storeWarehouses)
  }
}))

const totalStats = computed(() => ({
  storeCount: allStoreGroups.value.length,
  warehouseCount: allStoreGroups.value.reduce((sum, group) => sum + group.warehouses.length, 0),
  categoryCount: allStoreGroups.value.reduce((sum, group) => sum + group.totalCategories, 0)
}))

const groupedStores = computed(() => {
  const storeId = selectedStoreId.value
  const keyword = searchKeyword.value.toLowerCase()
  const groups = storeId === ''
    ? allStoreGroups.value
    : allStoreGroups.value.filter((group) => group.store.id === storeId)
  if (!keyword) return groups

  return groups.map((group) => {
    const matchingWarehouses = group.warehouses.filter((warehouse) =>
      warehouse.name.toLowerCase().includes(keyword) ||
      warehouse.code?.toLowerCase().includes(keyword) ||
      warehouse.categories.some((category) => category.name.toLowerCase().includes(keyword))
    )
    return {
      ...group,
      warehouses: matchingWarehouses,
      totalCategories: countCategories(matchingWarehouses)
    }
  }).filter((group) => group.warehouses.length > 0)
})

const handleStoreChange = (storeId) => {
  selectedStoreId.value = storeId
}

const handleAddWarehouse = (presetStoreId = null) => {
  if (!canWarehouse('create') || busy.value || loadFailed.value) return
  if (!stores.value.length) {
    showToast('请先新增或启用门店', 'warning')
    return
  }

  isEditMode.value = false
  formError.value = ''
  warehouseForm.value = {
    id: null,
    code: '',
    name: '',
    storeId: presetStoreId ?? (selectedStoreId.value || stores.value[0].id)
  }
  showWarehouseModal.value = true
}

const handleEditWarehouse = (warehouse) => {
  if (!canWarehouse('edit') || busy.value) return
  const store = stores.value.find((store) => Number(store.id) === Number(warehouse.storeId))
  isEditMode.value = true
  formError.value = ''
  warehouseForm.value = {
    id: warehouse.id,
    code: warehouse.code || '',
    name: warehouse.name,
    storeId: store?.id ?? ''
  }
  showWarehouseModal.value = true
}

const closeWarehouseModal = () => {
  if (savingWarehouse.value) return
  showWarehouseModal.value = false
  formError.value = ''
}

const saveWarehouse = async () => {
  if (!canWarehouse(isEditMode.value ? 'edit' : 'create') || busy.value) return
  const { id, code, name, storeId } = warehouseForm.value
  if (!code) {
    formError.value = '请输入仓库 ID'
    return
  }
  if (!name) {
    formError.value = '请输入仓库名称'
    return
  }
  if (!stores.value.some((store) => store.id === storeId)) {
    formError.value = '请选择所属门店'
    return
  }

  formError.value = ''
  const editing = isEditMode.value
  const data = { code, name, storeId: Number(storeId) }
  await runMutation(savingWarehouse, async () => {
    const saved = normalizeWarehouse(await request({
      url: editing ? `/warehouses/${id}` : '/warehouses',
      method: editing ? 'PUT' : 'POST',
      data: editing ? data : { ...data, remark: '' }
    }))

    if (editing) {
      warehouses.value = warehouses.value.map((warehouse) => warehouse.id === id ? saved : warehouse)
    } else {
      warehouses.value.push(saved)
    }
    showWarehouseModal.value = false
    showToast(editing ? '仓库信息已更新' : '新增仓库成功')
  })
}

const resetCategoryDrafts = () => {
  addingCategoryWarehouseId.value = null
  newCategoryName.value = ''
  editingCategory.value = null
}

const cancelCategoryEdit = () => {
  if (!savingCategory.value) resetCategoryDrafts()
}

const startAddCategory = async (warehouseId) => {
  if (!canCategory('create') || busy.value) return
  resetCategoryDrafts()
  addingCategoryWarehouseId.value = warehouseId
  await nextTick()
  categoryInputs.value[0]?.focus()
}

const confirmAddCategory = async (warehouse) => {
  if (!canCategory('create') || busy.value || addingCategoryWarehouseId.value !== warehouse.id) return
  const name = newCategoryName.value
  if (!name) {
    showToast('请输入分类名称', 'warning')
    return
  }

  await runMutation(savingCategory, async () => {
    const saved = await request({
      url: `/warehouses/${warehouse.id}/categories`,
      method: 'POST',
      data: { name }
    })
    warehouse.categories.push(normalizeCategory(saved))
    resetCategoryDrafts()
    showToast('新增分类成功')
  })
}

const isEditingCategory = (warehouseId, categoryId) =>
  editingCategory.value?.warehouseId === warehouseId &&
  editingCategory.value?.categoryId === categoryId

const startEditCategory = async (warehouseId, category) => {
  if (!canCategory('edit') || busy.value) return
  resetCategoryDrafts()
  editingCategory.value = {
    warehouseId,
    categoryId: category.id,
    name: category.name
  }
  await nextTick()
  categoryInputs.value[0]?.focus()
}

const confirmEditCategory = async (warehouse, category) => {
  if (!canCategory('edit') || busy.value || !isEditingCategory(warehouse.id, category.id)) return
  const { name } = editingCategory.value
  if (!name) {
    showToast('分类名称不能为空', 'warning')
    return
  }

  await runMutation(savingCategory, async () => {
    const saved = normalizeCategory(await request({
      url: `/warehouses/${warehouse.id}/categories/${category.id}`,
      method: 'PUT',
      data: { name, code: category.code }
    }))
    warehouse.categories = warehouse.categories.map((item) => item.id === category.id ? saved : item)
    resetCategoryDrafts()
    showToast('分类名称已修改')
  })
}

const requestDeleteWarehouse = (warehouse) => {
  if (!canWarehouse('delete') || busy.value) return
  const { categories } = warehouse
  const linkedCategoryCount = categories.filter((category) => category.productCount > 0).length
  let warning = ''
  if (linkedCategoryCount > 0) {
    warning = `该仓库有 ${categories.length} 个分类，其中 ${linkedCategoryCount} 个已关联商品。请确认后再删除。`
  } else if (categories.length) {
    warning = `该仓库下包含 ${categories.length} 个分类，删除后将一并移除。`
  }

  confirmDialog.value = {
    title: '删除仓库',
    message: `确定要删除“${warehouse.name}”吗？删除后将无法恢复。`,
    warning,
    onConfirm: async () => {
      if (!canWarehouse('delete')) return
      await request({ url: `/warehouses/${warehouse.id}`, method: 'DELETE' })
      warehouses.value = warehouses.value.filter((item) => item.id !== warehouse.id)
      if (addingCategoryWarehouseId.value === warehouse.id || editingCategory.value?.warehouseId === warehouse.id) {
        resetCategoryDrafts()
      }
      showToast(`已删除仓库「${warehouse.name}」`)
    }
  }
}

const requestDeleteCategory = (warehouse, category) => {
  if (!canCategory('delete') || busy.value) return
  confirmDialog.value = {
    title: '删除分类',
    message: `确定要删除“${warehouse.name}”下的分类“${category.name}”吗？`,
    warning: category.productCount > 0
      ? `该分类当前关联了 ${category.productCount} 件商品，删除前请确认是否已迁移库存。`
      : '',
    onConfirm: async () => {
      if (!canCategory('delete')) return
      await request({
        url: `/warehouses/${warehouse.id}/categories/${category.id}`,
        method: 'DELETE'
      })
      warehouse.categories = warehouse.categories.filter((item) => item.id !== category.id)
      showToast(`已删除分类「${category.name}」`)
    }
  }
}

const closeConfirmDialog = () => {
  if (!deleting.value) confirmDialog.value = null
}

const executeConfirmAction = async () => {
  if (!confirmDialog.value) return
  const { onConfirm } = confirmDialog.value
  await runMutation(deleting, async () => {
    await onConfirm()
    confirmDialog.value = null
  })
}

onMounted(loadData)
onBeforeUnmount(() => {
  disposed = true
  clearTimeout(toastTimer)
})
</script>

<style scoped>
/* 低眩光色板变量（便于后续接入全局暗色模式变量） */
.warehouse-manage-page {
  --wm-bg-page: var(--page-bg, #f2f4f7);
  --wm-bg-surface: var(--panel-bg, #fbfcfd);
  --wm-bg-subtle: #f4f6f9;
  --wm-bg-hover: #edf2f0;
  --wm-border: var(--border, #e3e8ef);
  --wm-border-strong: var(--border-strong, #cfd8e3);
  --wm-text-primary: var(--text, #1e293b);
  --wm-text-secondary: var(--text-secondary, #526071);
  --wm-text-muted: var(--text-muted, #8492a6);
  --wm-brand: var(--accent, #0e9f76);
  --wm-brand-hover: var(--accent-dark, #0a8562);
  --wm-brand-soft: var(--accent-soft, #e6f6f0);
  --wm-danger: #dc2626;
  --wm-danger-soft: #fef2f2;
  --wm-warning-bg: #fffbeb;
  --wm-warning-border: #fde68a;
  --wm-warning-text: #92400e;
  --wm-shadow-card: 0 1px 2px rgba(15, 23, 42, 0.04), 0 4px 12px rgba(15, 23, 42, 0.03);
  --wm-shadow-hover: 0 6px 18px rgba(15, 23, 42, 0.07);

  min-height: 100vh;
  padding: 24px 28px 40px;
  background-color: var(--wm-bg-page);
  color: var(--wm-text-primary);
  box-sizing: border-box;
}

/* 门店语义色板（仅用于小面积强调条/标签，不污染卡片底色） */
.store-theme-0 {
  --store-accent: var(--wm-brand);
  --store-accent-soft: var(--wm-brand-soft);
}
.store-theme-1 {
  --store-accent: #2b7de9;
  --store-accent-soft: #eaf3fe;
}
.store-theme-2 {
  --store-accent: #d97706;
  --store-accent-soft: #fef3e2;
}
.store-theme-3 {
  --store-accent: #7c5cfa;
  --store-accent-soft: #f1edfe;
}

/* 顶部栏 */
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
  margin-bottom: 24px;
  padding-bottom: 18px;
  border-bottom: 1px solid var(--wm-border);
}

.title-row {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 12px;
}

.page-title {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  letter-spacing: -0.01em;
  color: var(--wm-text-primary);
}

.summary-badge {
  font-size: 13px;
  color: var(--wm-text-secondary);
  background: var(--wm-bg-surface);
  border: 1px solid var(--wm-border);
  padding: 3px 10px;
  border-radius: 999px;
}

.header-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}

/* 分段门店切换器 */
.store-tabs {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px;
  background: var(--wm-bg-surface);
  border: 1px solid var(--wm-border);
  border-radius: 10px;
}

.store-tab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
  border: none;
  border-radius: 7px;
  background: transparent;
  color: var(--wm-text-secondary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.2s, color 0.2s;
}

.store-tab:hover {
  color: var(--wm-text-primary);
  background: var(--wm-bg-subtle);
}

.store-tab.active {
  background: var(--wm-brand);
  color: #ffffff;
}

.tab-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--store-accent, var(--wm-brand));
}

.store-tab.active .tab-dot {
  background: #ffffff;
}

/* 搜索框 */
.search-box {
  position: relative;
  display: flex;
  align-items: center;
}

.search-icon {
  position: absolute;
  left: 10px;
  width: 15px;
  height: 15px;
  color: var(--wm-text-muted);
  pointer-events: none;
}

.search-input {
  width: 200px;
  padding: 8px 28px 8px 32px;
  border: 1px solid var(--wm-border);
  border-radius: 8px;
  background: var(--wm-bg-surface);
  color: var(--wm-text-primary);
  font-size: 13px;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.search-input:focus {
  outline: none;
  border-color: var(--wm-brand);
  box-shadow: 0 0 0 3px rgba(14, 159, 118, 0.12);
}

.search-input::placeholder {
  color: var(--wm-text-muted);
}

.search-clear {
  position: absolute;
  right: 6px;
  width: 20px;
  height: 20px;
  padding: 0;
  border: none;
  background: transparent;
  color: var(--wm-text-muted);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 4px;
}

.search-clear:hover {
  color: var(--wm-text-primary);
  background: var(--wm-bg-subtle);
}

.search-clear svg {
  width: 13px;
  height: 13px;
}

/* 通用按钮 */
.btn-primary,
.btn-secondary,
.btn-danger-solid {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 8px 16px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.2s, border-color 0.2s, transform 0.15s;
}

.btn-primary {
  border: 1px solid var(--wm-brand);
  background: var(--wm-brand);
  color: #ffffff;
}

.btn-primary:hover {
  background: var(--wm-brand-hover);
  border-color: var(--wm-brand-hover);
}

.btn-secondary {
  border: 1px solid var(--wm-border-strong);
  background: var(--wm-bg-surface);
  color: var(--wm-text-secondary);
}

.btn-secondary:hover {
  background: var(--wm-bg-subtle);
  color: var(--wm-text-primary);
}

.btn-danger-solid {
  border: 1px solid var(--wm-danger);
  background: var(--wm-danger);
  color: #ffffff;
}

.btn-danger-solid:hover {
  background: #b91c1c;
}

.warehouse-manage-page button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn-svg {
  width: 15px;
  height: 15px;
}

.btn-svg-sm {
  width: 14px;
  height: 14px;
}

/* 门店分组区块 */
.store-groups {
  display: flex;
  flex-direction: column;
  gap: 28px;
}

.store-section {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.store-section-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.store-heading {
  display: flex;
  align-items: center;
  gap: 10px;
}

.store-accent-bar {
  width: 4px;
  height: 18px;
  border-radius: 99px;
  background: var(--store-accent, var(--wm-brand));
}

.store-section-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--wm-text-primary);
}

.store-section-meta {
  font-size: 13px;
  color: var(--wm-text-muted);
}

.btn-text-add {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--store-accent, var(--wm-brand));
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: background-color 0.2s;
}

.btn-text-add:hover {
  background: var(--store-accent-soft, var(--wm-brand-soft));
}

/* 仓库卡片网格 */
.warehouse-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 18px;
  align-items: stretch;
}

.warehouse-card {
  display: flex;
  flex-direction: column;
  background: var(--wm-bg-surface);
  border: 1px solid var(--wm-border);
  border-top: 3px solid var(--store-accent, var(--wm-brand));
  border-radius: 12px;
  box-shadow: var(--wm-shadow-card);
  transition: border-color 0.2s, box-shadow 0.2s, transform 0.2s;
  overflow: hidden;
}

.warehouse-card:hover {
  border-color: var(--wm-border-strong);
  border-top-color: var(--store-accent, var(--wm-brand));
  box-shadow: var(--wm-shadow-hover);
  transform: translateY(-2px);
}

/* 卡片头部 */
.warehouse-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  padding: 18px 18px 14px;
  border-bottom: 1px solid var(--wm-border);
}

.warehouse-info {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.warehouse-title-line {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.warehouse-name {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--wm-text-primary);
}

.warehouse-code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 11px;
  color: var(--wm-text-muted);
  background: var(--wm-bg-subtle);
  border: 1px solid var(--wm-border);
  padding: 1px 6px;
  border-radius: 4px;
}

.warehouse-meta {
  display: flex;
  align-items: center;
  gap: 8px;
}

.warehouse-store-tag {
  font-size: 12px;
  font-weight: 500;
  color: var(--store-accent, var(--wm-brand));
  background: var(--store-accent-soft, var(--wm-brand-soft));
  padding: 2px 8px;
  border-radius: 999px;
}

.warehouse-stats {
  font-size: 12px;
  color: var(--wm-text-muted);
}

.warehouse-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}

.icon-btn,
.icon-btn-sm {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: none;
  background: transparent;
  color: var(--wm-text-muted);
  border-radius: 6px;
  cursor: pointer;
  transition: background-color 0.15s, color 0.15s;
}

.icon-btn {
  width: 30px;
  height: 30px;
}

.icon-btn svg {
  width: 15px;
  height: 15px;
}

.icon-btn:hover {
  background: var(--wm-bg-subtle);
  color: var(--wm-text-primary);
}

.icon-btn-sm {
  width: 26px;
  height: 26px;
}

.icon-btn-sm svg {
  width: 14px;
  height: 14px;
}

.icon-btn-sm:hover {
  background: var(--wm-bg-subtle);
  color: var(--wm-text-primary);
}

.icon-btn-danger:hover {
  background: var(--wm-danger-soft);
  color: var(--wm-danger);
}

/* 分类区（扁平化，去除灰底套娃） */
.category-body {
  display: flex;
  flex-direction: column;
  flex: 1;
  padding: 12px 18px 16px;
}

.category-subheader {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.category-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--wm-text-secondary);
}

.category-hint {
  font-size: 11px;
  color: var(--wm-text-muted);
}

.category-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
}

.category-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  padding: 6px 8px;
  margin: 0 -8px;
  border-radius: 7px;
  border-bottom: 1px dashed var(--wm-border);
  transition: background-color 0.15s;
}

.category-item:last-child {
  border-bottom: none;
}

.category-item:hover {
  background: var(--wm-bg-hover);
}

.category-main {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  flex: 1;
}

.category-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--store-accent, var(--wm-brand));
  opacity: 0.65;
  flex-shrink: 0;
}

.category-name {
  font-size: 14px;
  font-weight: 500;
  color: var(--wm-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.category-count {
  font-size: 12px;
  color: var(--wm-text-secondary);
  background: var(--wm-bg-subtle);
  padding: 1px 7px;
  border-radius: 999px;
  flex-shrink: 0;
}

.category-count.is-empty {
  color: var(--wm-text-muted);
}

.category-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  opacity: 0.35;
  transition: opacity 0.15s;
}

.category-item:hover .category-actions {
  opacity: 1;
}

/* 行内编辑器 */
.inline-editor {
  display: flex;
  align-items: center;
  gap: 6px;
  width: 100%;
}

.inline-input {
  flex: 1;
  min-width: 0;
  padding: 6px 10px;
  border: 1px solid var(--wm-brand);
  border-radius: 6px;
  background: var(--wm-bg-surface);
  color: var(--wm-text-primary);
  font-size: 13px;
}

.inline-input:focus {
  outline: none;
  box-shadow: 0 0 0 3px rgba(14, 159, 118, 0.12);
}

.inline-btn {
  padding: 6px 10px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  border: 1px solid transparent;
  white-space: nowrap;
}

.inline-btn-save {
  background: var(--wm-brand);
  color: #ffffff;
}

.inline-btn-save:hover {
  background: var(--wm-brand-hover);
}

.inline-btn-cancel {
  background: var(--wm-bg-subtle);
  color: var(--wm-text-secondary);
  border-color: var(--wm-border);
}

.inline-btn-cancel:hover {
  color: var(--wm-text-primary);
}

.empty-category {
  padding: 18px 8px;
  text-align: center;
  font-size: 13px;
  color: var(--wm-text-muted);
}

.category-footer {
  margin-top: auto;
  padding-top: 12px;
}

.btn-add-category {
  width: 100%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 8px 12px;
  border: 1px dashed var(--wm-border-strong);
  border-radius: 8px;
  background: transparent;
  color: var(--wm-text-secondary);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: border-color 0.2s, color 0.2s, background-color 0.2s;
}

.btn-add-category:hover {
  border-color: var(--wm-brand);
  color: var(--wm-brand);
  background: var(--wm-brand-soft);
}

/* 门店快捷新增幽灵卡片 */
.warehouse-ghost-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  min-height: 210px;
  padding: 24px;
  border: 1.5px dashed var(--wm-border-strong);
  border-radius: 12px;
  background: rgba(251, 252, 253, 0.55);
  color: var(--wm-text-secondary);
  cursor: pointer;
  transition: border-color 0.2s, background-color 0.2s, color 0.2s;
}

.warehouse-ghost-card:hover {
  border-color: var(--store-accent, var(--wm-brand));
  background: var(--store-accent-soft, var(--wm-brand-soft));
  color: var(--store-accent, var(--wm-brand));
}

.ghost-icon {
  width: 36px;
  height: 36px;
  border-radius: 999px;
  background: var(--wm-bg-surface);
  border: 1px solid var(--wm-border);
  display: flex;
  align-items: center;
  justify-content: center;
}

.ghost-icon svg {
  width: 18px;
  height: 18px;
}

.ghost-title {
  font-size: 14px;
  font-weight: 600;
}

.ghost-desc {
  font-size: 12px;
  color: var(--wm-text-muted);
}

/* 全局空状态 */
.empty-warehouse {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 64px 20px;
  background: var(--wm-bg-surface);
  border: 1.5px dashed var(--wm-border-strong);
  border-radius: 14px;
  text-align: center;
}

.empty-icon {
  width: 44px;
  height: 44px;
  color: var(--wm-text-muted);
}

.empty-icon svg {
  width: 100%;
  height: 100%;
}

.empty-title {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  color: var(--wm-text-primary);
}

.empty-tip {
  margin: 0 0 6px;
  font-size: 13px;
  color: var(--wm-text-muted);
}

/* 弹窗样式 */
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  backdrop-filter: blur(2px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  z-index: 1000;
}

.modal-container {
  width: 100%;
  max-width: 460px;
  background: var(--wm-bg-surface);
  border: 1px solid var(--wm-border);
  border-radius: 14px;
  box-shadow: 0 18px 40px rgba(15, 23, 42, 0.16);
  overflow: hidden;
}

.modal-sm {
  max-width: 400px;
}

.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid var(--wm-border);
}

.modal-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--wm-text-primary);
}

.btn-close {
  width: 28px;
  height: 28px;
  padding: 0;
  border: none;
  border-radius: 6px;
  background: transparent;
  color: var(--wm-text-muted);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.btn-close:hover {
  background: var(--wm-bg-subtle);
  color: var(--wm-text-primary);
}

.btn-close svg {
  width: 16px;
  height: 16px;
}

.modal-body {
  padding: 20px;
}

.form-group {
  margin-bottom: 16px;
}

.form-group:last-of-type {
  margin-bottom: 0;
}

.form-label {
  display: block;
  margin-bottom: 6px;
  font-size: 13px;
  font-weight: 500;
  color: var(--wm-text-secondary);
}

.required-mark {
  color: var(--wm-danger);
}

.form-input {
  width: 100%;
  padding: 9px 12px;
  border: 1px solid var(--wm-border-strong);
  border-radius: 8px;
  background: var(--wm-bg-surface);
  color: var(--wm-text-primary);
  font-size: 14px;
  box-sizing: border-box;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.form-input:focus {
  outline: none;
  border-color: var(--wm-brand);
  box-shadow: 0 0 0 3px rgba(14, 159, 118, 0.12);
}

.form-error {
  margin: 12px 0 0;
  font-size: 13px;
  color: var(--wm-danger);
}

.confirm-text {
  margin: 0;
  font-size: 14px;
  line-height: 1.6;
  color: var(--wm-text-primary);
}

.confirm-warning {
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: 8px;
  background: var(--wm-warning-bg);
  border: 1px solid var(--wm-warning-border);
  color: var(--wm-warning-text);
  font-size: 13px;
  line-height: 1.5;
}

.modal-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 14px 20px;
  border-top: 1px solid var(--wm-border);
  background: var(--wm-bg-subtle);
}

/* 轻提示 */
.toast {
  position: fixed;
  right: 24px;
  bottom: 24px;
  padding: 10px 16px;
  border-radius: 9px;
  font-size: 13px;
  font-weight: 500;
  color: #ffffff;
  background: #1e293b;
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.2);
  z-index: 1100;
}

.toast-success {
  background: var(--wm-brand);
}

.toast-warning {
  background: #d97706;
}

.toast-error {
  background: var(--wm-danger);
}

.toast-fade-enter-active,
.toast-fade-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.toast-fade-enter-from,
.toast-fade-leave-to {
  opacity: 0;
  transform: translateY(8px);
}

@media (max-width: 768px) {
  .warehouse-manage-page {
    padding: 16px;
  }

  .warehouse-grid {
    grid-template-columns: 1fr;
  }

  .search-input {
    width: 100%;
  }
}
</style>
