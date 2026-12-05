<template>
  <div class="warehouse-manage-page">
    <!-- 顶部标题与操作栏 -->
    <header class="page-header">
      <div class="header-left">
        <div class="title-row">
          <h2 class="page-title">仓库管理</h2>
          <span class="summary-badge">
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

        <!-- 主按钮：常亮可点击（保留教程引导锚点） -->
        <button
          type="button"
          class="btn-primary"
          data-tutorial-target="warehouse-add"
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
            type="button"
            class="btn-text-add"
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
                  type="button"
                  class="icon-btn"
                  title="修改仓库"
                  aria-label="修改仓库"
                  @click="handleEditWarehouse(warehouse)"
                >
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                    <path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7" stroke-linecap="round" stroke-linejoin="round" />
                    <path d="M18.5 2.5a2.121 2.121 0 013 3L12 15l-4 1 1-4 9.5-9.5z" stroke-linecap="round" stroke-linejoin="round" />
                  </svg>
                </button>
                <button
                  type="button"
                  class="icon-btn icon-btn-danger"
                  title="删除仓库"
                  aria-label="删除仓库"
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
                      v-model.trim="editingCategory.name"
                      type="text"
                      class="inline-input"
                      placeholder="输入分类名称"
                      @keyup.enter="confirmEditCategory(warehouse.id, category)"
                      @keyup.esc="cancelEditCategory"
                    />
                    <button
                      type="button"
                      class="inline-btn inline-btn-save"
                      @click="confirmEditCategory(warehouse.id, category)"
                    >
                      保存
                    </button>
                    <button
                      type="button"
                      class="inline-btn inline-btn-cancel"
                      @click="cancelEditCategory"
                    >
                      取消
                    </button>
                  </div>

                  <!-- 常规展示态 -->
                  <template v-else>
                    <div class="category-main">
                      <span class="category-dot"></span>
                      <span class="category-name">{{ category.name }}</span>
                      <!-- 占位统计：后续接真实接口可按后端字段控制显隐 -->
                      <span
                        v-if="typeof category.productCount === 'number'"
                        class="category-count"
                        :class="{ 'is-empty': category.productCount === 0 }"
                      >
                        {{ category.productCount > 0 ? `${category.productCount} 件商品` : '空闲' }}
                      </span>
                    </div>

                    <div class="category-actions">
                      <button
                        type="button"
                        class="icon-btn-sm"
                        title="修改分类"
                        aria-label="修改分类"
                        @click="startEditCategory(warehouse.id, category)"
                      >
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8">
                          <path d="M12 20h9M16.5 3.5a2.121 2.121 0 013 3L7 19l-4 1 1-4L16.5 3.5z" stroke-linecap="round" stroke-linejoin="round" />
                        </svg>
                      </button>
                      <button
                        type="button"
                        class="icon-btn-sm icon-btn-danger"
                        title="删除分类"
                        aria-label="删除分类"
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
                    v-model.trim="newCategoryName"
                    type="text"
                    class="inline-input"
                    placeholder="输入新分类名称，按 Enter 保存"
                    @keyup.enter="confirmAddCategory(warehouse.id)"
                    @keyup.esc="cancelAddCategory"
                  />
                  <button
                    type="button"
                    class="inline-btn inline-btn-save"
                    @click="confirmAddCategory(warehouse.id)"
                  >
                    添加
                  </button>
                  <button
                    type="button"
                    class="inline-btn inline-btn-cancel"
                    @click="cancelAddCategory"
                  >
                    取消
                  </button>
                </div>
                <button
                  v-else
                  type="button"
                  class="btn-add-category"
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
            v-if="!searchKeyword"
            type="button"
            class="warehouse-ghost-card"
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
      <p class="empty-title">
        {{ searchKeyword ? '未找到匹配的仓库或分类' : '暂无仓库数据' }}
      </p>
      <p class="empty-tip">
        {{ searchKeyword ? '尝试更换关键词或清空搜索条件' : '点击右上角“新增仓库”创建第一个仓库' }}
      </p>
      <button
        v-if="searchKeyword"
        type="button"
        class="btn-secondary"
        @click="searchKeyword = ''"
      >
        清空搜索
      </button>
    </div>

    <!-- 新增/编辑仓库弹窗 -->
    <div v-if="showWarehouseModal" class="modal-overlay" @click="closeWarehouseModal">
      <div class="modal-container" role="dialog" aria-modal="true" @click.stop>
        <div class="modal-header">
          <h3 class="modal-title">{{ isEditMode ? '编辑仓库' : '新增仓库' }}</h3>
          <button type="button" class="btn-close" aria-label="关闭" @click="closeWarehouseModal">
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
            />
          </div>

          <div class="form-group">
            <label class="form-label">
              所属门店 <span class="required-mark">*</span>
            </label>
            <select v-model="warehouseForm.storeId" class="form-input">
              <option value="">请选择门店</option>
              <option v-for="store in stores" :key="store.id" :value="store.id">
                {{ store.name }}
              </option>
            </select>
          </div>

          <p v-if="formError" class="form-error">{{ formError }}</p>
        </div>

        <div class="modal-footer">
          <button type="button" class="btn-secondary" @click="closeWarehouseModal">取消</button>
          <button
            type="button"
            class="btn-primary"
            :data-tutorial-target="!isEditMode ? 'warehouse-save' : undefined"
            @click="saveWarehouse"
          >
            {{ isEditMode ? '保存修改' : '确认新增' }}
          </button>
        </div>
      </div>
    </div>

    <!-- 删除确认弹窗 -->
    <div v-if="confirmDialog.visible" class="modal-overlay" @click="closeConfirmDialog">
      <div class="modal-container modal-sm" role="dialog" aria-modal="true" @click.stop>
        <div class="modal-header">
          <h3 class="modal-title">{{ confirmDialog.title }}</h3>
          <button type="button" class="btn-close" aria-label="关闭" @click="closeConfirmDialog">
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
          <button type="button" class="btn-secondary" @click="closeConfirmDialog">取消</button>
          <button type="button" class="btn-danger-solid" @click="executeConfirmAction">
            确认删除
          </button>
        </div>
      </div>
    </div>

    <!-- 轻量 Toast 提示 -->
    <transition name="toast-fade">
      <div v-if="toast.visible" class="toast" :class="`toast-${toast.type}`">
        {{ toast.message }}
      </div>
    </transition>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
// TODO(Codex): 恢复真实接口调用时取消注释
// import request from '@/api/request'

// =========================================================
// 本地假数据（仅用于结构与样式预览，后续由 Codex 替换为真实接口）
// =========================================================
const MOCK_STORES = [
  { id: 1, name: '芊芊小店', status: 'active' },
  { id: 2, name: '珍棒小店', status: 'active' }
]

const MOCK_WAREHOUSES = [
  {
    id: 101,
    code: 'QQ-WH01',
    name: 'A仓库',
    storeId: 1,
    remark: '',
    categories: [
      { id: 1001, code: 'CAT-01', name: '成品仓', productCount: 12 },
      { id: 1002, code: 'CAT-02', name: '原材料仓', productCount: 8 },
      { id: 1003, code: 'CAT-03', name: '包装仓', productCount: 0 }
    ]
  },
  {
    id: 102,
    code: 'QQ-WH02',
    name: 'B仓库',
    storeId: 1,
    remark: '',
    categories: [
      { id: 1004, code: 'CAT-04', name: '成品仓', productCount: 5 },
      { id: 1005, code: 'CAT-05', name: '原材料仓', productCount: 3 },
      { id: 1006, code: 'CAT-06', name: '包装仓', productCount: 0 }
    ]
  },
  {
    id: 201,
    code: 'ZB-WH01',
    name: 'A仓库',
    storeId: 2,
    remark: '',
    categories: [
      { id: 2001, code: 'CAT-07', name: '成品仓', productCount: 9 },
      { id: 2002, code: 'CAT-08', name: '原材料仓', productCount: 4 },
      { id: 2003, code: 'CAT-09', name: '包装仓', productCount: 2 }
    ]
  },
  {
    id: 202,
    code: 'ZB-WH02',
    name: 'B仓库',
    storeId: 2,
    remark: '',
    categories: [
      { id: 2004, code: 'CAT-10', name: '成品仓', productCount: 6 },
      { id: 2005, code: 'CAT-11', name: '中转仓', productCount: 0 }
    ]
  }
]

// =========================================================
// 状态管理
// =========================================================
const selectedStoreId = ref('')
const searchKeyword = ref('')
const stores = ref([])
const warehouses = ref([])

// 仓库弹窗状态
const showWarehouseModal = ref(false)
const isEditMode = ref(false)
const formError = ref('')
const warehouseForm = ref({
  id: null,
  code: '',
  name: '',
  storeId: ''
})

// 行内分类增改状态
const addingCategoryWarehouseId = ref(null)
const newCategoryName = ref('')
const editingCategory = ref({
  warehouseId: null,
  categoryId: null,
  name: ''
})

// 确认删除弹窗状态
const confirmDialog = ref({
  visible: false,
  title: '',
  message: '',
  warning: '',
  onConfirm: null
})

// 轻提示状态
const toast = ref({
  visible: false,
  message: '',
  type: 'success'
})
let toastTimer = null
let mockIdSeed = 9000

const showToast = (message, type = 'success') => {
  toast.value = { visible: true, message, type }
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = setTimeout(() => {
    toast.value.visible = false
  }, 2400)
}

// 门店主题色板循环（避免整卡涂色，仅用于顶部细条与微标签）
const getThemeClass = (index) => `store-theme-${index % 4}`

// =========================================================
// 计算属性：统计与按门店分组
// =========================================================
const totalStats = computed(() => {
  const storeCount = stores.value.length
  const warehouseCount = warehouses.value.length
  const categoryCount = warehouses.value.reduce((sum, w) => sum + (w.categories?.length || 0), 0)
  return { storeCount, warehouseCount, categoryCount }
})

const groupedStores = computed(() => {
  const keyword = searchKeyword.value.toLowerCase()

  return stores.value
    .map((store, index) => {
      if (selectedStoreId.value !== '' && Number(selectedStoreId.value) !== Number(store.id)) {
        return null
      }

      const storeWarehouses = warehouses.value
        .filter((w) => Number(w.storeId) === Number(store.id))
        .filter((w) => {
          if (!keyword) return true
          const matchWarehouse =
            w.name.toLowerCase().includes(keyword) ||
            (w.code && w.code.toLowerCase().includes(keyword))
          const matchCategory = (w.categories || []).some((c) =>
            c.name.toLowerCase().includes(keyword)
          )
          return matchWarehouse || matchCategory
        })

      // 搜索态下隐藏没有命中项的门店区块
      if (keyword && storeWarehouses.length === 0) {
        return null
      }

      const totalCategories = storeWarehouses.reduce(
        (sum, w) => sum + (w.categories?.length || 0),
        0
      )

      return {
        store,
        themeIndex: index,
        warehouses: storeWarehouses,
        totalCategories
      }
    })
    .filter(Boolean)
})

// =========================================================
// 数据加载（当前使用假数据）
// =========================================================
const loadStores = async () => {
  // TODO(Codex): 替换为 GET /stores 并过滤 s.status === 'active'
  stores.value = MOCK_STORES.map((item) => ({ ...item }))
}

const loadWarehouses = async () => {
  // TODO(Codex): 替换为 GET /warehouses
  warehouses.value = MOCK_WAREHOUSES.map((w) => ({
    ...w,
    categories: (w.categories || []).map((c) => ({ ...c }))
  }))
}

const handleStoreChange = (storeId) => {
  selectedStoreId.value = storeId
}

// =========================================================
// 仓库增删改（当前操作本地假数据）
// =========================================================
const handleAddWarehouse = (presetStoreId = null) => {
  isEditMode.value = false
  formError.value = ''
  const defaultStoreId = presetStoreId ?? (selectedStoreId.value || (stores.value[0]?.id ?? ''))
  warehouseForm.value = {
    id: null,
    code: '',
    name: '',
    storeId: defaultStoreId
  }
  showWarehouseModal.value = true
}

const handleEditWarehouse = (warehouse) => {
  isEditMode.value = true
  formError.value = ''
  warehouseForm.value = {
    id: warehouse.id,
    code: warehouse.code || '',
    name: warehouse.name,
    storeId: warehouse.storeId
  }
  showWarehouseModal.value = true
}

const closeWarehouseModal = () => {
  showWarehouseModal.value = false
  formError.value = ''
}

const saveWarehouse = async () => {
  if (!warehouseForm.value.code) {
    formError.value = '请输入仓库 ID'
    return
  }
  if (!warehouseForm.value.name) {
    formError.value = '请输入仓库名称'
    return
  }
  if (!warehouseForm.value.storeId) {
    formError.value = '请选择所属门店'
    return
  }

  // TODO(Codex): 替换为 PUT /warehouses/:id 与 POST /warehouses
  if (isEditMode.value) {
    const target = warehouses.value.find((w) => w.id === warehouseForm.value.id)
    if (target) {
      target.code = warehouseForm.value.code
      target.name = warehouseForm.value.name
      target.storeId = Number(warehouseForm.value.storeId)
    }
    showToast('仓库信息已更新')
  } else {
    warehouses.value.push({
      id: ++mockIdSeed,
      code: warehouseForm.value.code,
      name: warehouseForm.value.name,
      storeId: Number(warehouseForm.value.storeId),
      remark: '',
      categories: []
    })
    showToast('新增仓库成功')
  }

  closeWarehouseModal()
}

const requestDeleteWarehouse = (warehouse) => {
  const categoryCount = warehouse.categories?.length || 0
  const productTotal = (warehouse.categories || []).reduce(
    (sum, c) => sum + (c.productCount || 0),
    0
  )

  confirmDialog.value = {
    visible: true,
    title: '删除仓库',
    message: `确定要删除“${warehouse.name}”吗？删除后将无法恢复。`,
    warning:
      productTotal > 0
        ? `注意：该仓库下包含 ${categoryCount} 个分类，当前关联约 ${productTotal} 件商品，请确认后再删除。`
        : categoryCount > 0
          ? `该仓库下包含 ${categoryCount} 个分类，删除后将一并移除。`
          : '',
    onConfirm: async () => {
      // TODO(Codex): 替换为 DELETE /warehouses/:id
      warehouses.value = warehouses.value.filter((w) => w.id !== warehouse.id)
      showToast(`已删除仓库「${warehouse.name}」`)
    }
  }
}

// =========================================================
// 分类行内增删改（当前操作本地假数据）
// =========================================================
const startAddCategory = (warehouseId) => {
  cancelEditCategory()
  addingCategoryWarehouseId.value = warehouseId
  newCategoryName.value = ''
}

const cancelAddCategory = () => {
  addingCategoryWarehouseId.value = null
  newCategoryName.value = ''
}

const confirmAddCategory = async (warehouseId) => {
  if (!newCategoryName.value) {
    showToast('请输入分类名称', 'warning')
    return
  }

  // TODO(Codex): 替换为 POST /warehouses/:warehouseId/categories
  const warehouse = warehouses.value.find((w) => w.id === warehouseId)
  if (warehouse) {
    warehouse.categories.push({
      id: ++mockIdSeed,
      code: '',
      name: newCategoryName.value,
      productCount: 0
    })
  }
  showToast('新增分类成功')
  cancelAddCategory()
}

const isEditingCategory = (warehouseId, categoryId) =>
  editingCategory.value.warehouseId === warehouseId &&
  editingCategory.value.categoryId === categoryId

const startEditCategory = (warehouseId, category) => {
  cancelAddCategory()
  editingCategory.value = {
    warehouseId,
    categoryId: category.id,
    name: category.name
  }
}

const cancelEditCategory = () => {
  editingCategory.value = {
    warehouseId: null,
    categoryId: null,
    name: ''
  }
}

const confirmEditCategory = async (warehouseId, category) => {
  if (!editingCategory.value.name) {
    showToast('分类名称不能为空', 'warning')
    return
  }

  // TODO(Codex): 替换为 PUT /warehouses/:warehouseId/categories/:categoryId
  category.name = editingCategory.value.name
  showToast('分类名称已修改')
  cancelEditCategory()
}

const requestDeleteCategory = (warehouse, category) => {
  confirmDialog.value = {
    visible: true,
    title: '删除分类',
    message: `确定要删除“${warehouse.name}”下的分类“${category.name}”吗？`,
    warning:
      category.productCount > 0
        ? `该分类当前关联了 ${category.productCount} 件商品，删除前请确认是否已迁移库存。`
        : '',
    onConfirm: async () => {
      // TODO(Codex): 替换为 DELETE /warehouses/:warehouseId/categories/:categoryId
      warehouse.categories = warehouse.categories.filter((c) => c.id !== category.id)
      showToast(`已删除分类「${category.name}」`)
    }
  }
}

// =========================================================
// 通用确认弹窗控制
// =========================================================
const closeConfirmDialog = () => {
  confirmDialog.value.visible = false
  confirmDialog.value.onConfirm = null
}

const executeConfirmAction = async () => {
  const fn = confirmDialog.value.onConfirm
  closeConfirmDialog()
  if (typeof fn === 'function') {
    await fn()
  }
}

onMounted(() => {
  loadStores()
  loadWarehouses()
})
</script>

<style scoped>
/* 低眩光色板变量（便于后续接入全局暗色模式变量） */
.warehouse-manage-page {
  --wm-bg-page: #f2f4f7;
  --wm-bg-surface: #fbfcfd;
  --wm-bg-subtle: #f4f6f9;
  --wm-bg-hover: #edf2f0;
  --wm-border: #e3e8ef;
  --wm-border-strong: #cfd8e3;
  --wm-text-primary: #1e293b;
  --wm-text-secondary: #526071;
  --wm-text-muted: #8492a6;
  --wm-brand: #0e9f76;
  --wm-brand-hover: #0a8562;
  --wm-brand-soft: #e6f6f0;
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
  --store-accent: #0e9f76;
  --store-accent-soft: #e6f6f0;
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