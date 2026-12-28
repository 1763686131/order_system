<template>
  <div class="inventory-list-page" :class="{ 'raw-material-mode': isRawMaterial }">
    <section class="stats-cards" aria-label="库存概览">
      <component
        :is="stat.status ? 'button' : 'div'"
        v-for="stat in summaryStats"
        :key="stat.label"
        :type="stat.status ? 'button' : undefined"
        class="stat-card"
        :class="[`stat-${stat.tone}`, { 'is-active': filters.status === stat.status }]"
        :aria-pressed="stat.status ? filters.status === stat.status : undefined"
        @click="stat.status && (filters.status = stat.status)"
      >
        <span class="stat-content">
          <span class="stat-label">{{ stat.label }}</span>
          <strong class="stat-value">{{ stat.value }}</strong>
        </span>
        <span class="stat-icon">
          <component :is="stat.icon" :size="20" aria-hidden="true" />
        </span>
      </component>
    </section>

    <section class="table-panel" :aria-label="pageTitle">
      <div class="filter-row primary-filter-row">
        <div class="store-filter">
          <div class="store-tabs" role="group" aria-label="门店筛选">
            <button type="button" class="store-tab" :class="{ active: selectedStoreId === null }" :aria-pressed="selectedStoreId === null" @click="selectedStoreId = null">
              全部门店
            </button>
            <button v-for="store in activeStores" :key="store.id" type="button" class="store-tab" :class="{ active: sameId(selectedStoreId, store.id) }" :aria-pressed="sameId(selectedStoreId, store.id)" :title="store.name" @click="selectedStoreId = store.id">
              {{ store.name }}
            </button>
          </div>
        </div>

        <div class="search-field">
          <Search class="search-icon" :size="16" aria-hidden="true" />
          <input ref="searchInput" v-model.trim="filters.productName" type="search" :aria-label="`搜索${entityLabel}`" placeholder="搜索名称、编号或型号编码" />
          <button v-if="filters.productName" type="button" class="clear-search" aria-label="清除搜索" @click="clearSearch">
            <X :size="15" aria-hidden="true" />
          </button>
        </div>

        <div class="action-buttons">
          <button v-if="canOpenStocktakes" class="btn btn-workflow" type="button" @click="openInventoryWorkflow('/admin/inventory/stocktakes')">
            <ClipboardCheck :size="15" aria-hidden="true" />库存盘点
          </button>
          <button v-if="canOpenTransfers" class="btn btn-workflow" type="button" @click="openInventoryWorkflow('/admin/inventory/transfers')">
            <ArrowLeftRight :size="15" aria-hidden="true" />仓库调拨
          </button>
          <button class="btn btn-secondary icon-button" type="button" title="刷新列表" aria-label="刷新列表" :disabled="loading || deleting" @click="loadInventory">
            <RefreshCw :size="16" aria-hidden="true" />
          </button>
          <button class="btn btn-secondary" :class="{ 'is-filtered': hasActiveFilters }" type="button" @click="resetFilters">
            <RotateCcw :size="16" aria-hidden="true" />重置筛选
          </button>
          <button v-if="canExport" class="btn btn-secondary" type="button" :disabled="loading || !!loadError" @click="handleExport">
            <Download :size="16" aria-hidden="true" />导出
          </button>
          <button v-if="canCreateProducts" class="btn btn-primary" type="button" data-tutorial-target="product-add" :disabled="deleting || loading" @click="handleNew">
            <Plus :size="16" aria-hidden="true" />新增{{ entityLabel }}
          </button>
        </div>
      </div>

      <div class="filter-row secondary-filter-row">
        <label class="filter-field">
          <span>分类</span>
          <select v-model="filters.categoryId">
            <option :value="null">全部分类</option>
            <option v-for="category in allCategories" :key="category.id" :value="category.id">{{ category.name }}</option>
          </select>
        </label>
        <label class="filter-field">
          <span>仓库</span>
          <select v-model="filters.warehouseId">
            <option :value="null">全部仓库</option>
            <option v-for="warehouse in visibleWarehouses" :key="warehouse.id" :value="warehouse.id">{{ warehouse.name }}</option>
          </select>
        </label>
        <label v-if="isRawMaterial" class="filter-field">
          <span>库存状态</span>
          <select v-model="filters.status">
            <option v-for="status in statusOptions" :key="status.value" :value="status.value">{{ status.label }}</option>
          </select>
        </label>
        <div class="status-filter">
          <span class="filter-label">{{ entityLabel }}状态</span>
          <div class="status-tabs" role="group" :aria-label="`${entityLabel}状态筛选`">
            <button v-for="status in productStatusOptions" :key="status.value" type="button" :class="{ active: filters.productStatus === status.value }" :aria-pressed="filters.productStatus === status.value" @click="filters.productStatus = status.value">
              {{ status.label }}
            </button>
          </div>
        </div>
        <div v-if="canDeleteProducts" class="batch-toolbar" role="group" aria-label="批量操作">
          <span class="selection-count" role="status" :title="`已选 ${selectedCount} 项`">已选 <strong>{{ selectedCount }}</strong> 项</span>
          <button class="btn btn-danger" type="button" :disabled="!selectedCount || deleting || loading" @click="handleBatchDelete">
            <Trash2 :size="15" aria-hidden="true" />批量删除
          </button>
          <button class="btn btn-secondary clear-selection" type="button" :disabled="!selectedCount || deleting" @click="selectedIds = []">取消选择</button>
        </div>
        <button class="btn btn-secondary column-settings" type="button" aria-haspopup="dialog" @click="openTableColumnSettings(inventoryTable)">
          <Columns3 :size="15" aria-hidden="true" />
          调整表格列
          <span class="column-count" :aria-label="`显示 ${visibleColumnCount} 列，共 ${columnCount} 列`">{{ visibleColumnCount }}/{{ columnCount }}</span>
        </button>
      </div>

      <div class="table-container" :aria-busy="loading">
        <table
          ref="inventoryTable"
          v-table-layout="{ storageKey: `inventory-${mode}-list-v2`, resizeMode: 'fit', minWidth: 40, onReorder: updateVisibleColumns }"
          class="inventory-table"
          :aria-label="pageTitle"
        >
          <colgroup>
            <col data-column-key="selection" data-resizable="false" style="width: 40px" />
            <col data-column-key="id" data-min-width="32" style="width: calc(var(--inventory-column-unit) * 52)" />
            <col data-column-key="code" data-min-width="64" style="width: calc(var(--inventory-column-unit) * 110)" />
            <col data-column-key="name" data-min-width="80" style="width: calc(var(--inventory-column-unit) * 140)" />
            <col data-column-key="specification" data-min-width="56" style="width: calc(var(--inventory-column-unit) * 100)" />
            <col data-column-key="warehouse" data-min-width="48" style="width: calc(var(--inventory-column-unit) * 90)" />
            <col data-column-key="category" data-min-width="48" style="width: calc(var(--inventory-column-unit) * 90)" />
            <col data-column-key="stock" data-min-width="52" style="width: calc(var(--inventory-column-unit) * 90)" />
            <col v-if="!isRawMaterial" data-column-key="reserved" data-min-width="64" style="width: calc(var(--inventory-column-unit) * 88)" />
            <col v-if="!isRawMaterial" data-column-key="available" data-min-width="64" style="width: calc(var(--inventory-column-unit) * 88)" />
            <col v-if="isRawMaterial" data-column-key="inventory-amount" data-min-width="64" style="width: calc(var(--inventory-column-unit) * 110)" />
            <col data-column-key="unit" data-min-width="32" style="width: calc(var(--inventory-column-unit) * 52)" />
            <col data-column-key="attributes" data-min-width="96" style="width: calc(var(--inventory-column-unit) * 150)" />
            <col data-column-key="min-stock" data-min-width="44" style="width: calc(var(--inventory-column-unit) * 76)" />
            <col data-column-key="max-stock" data-min-width="44" style="width: calc(var(--inventory-column-unit) * 76)" />
            <col data-column-key="stock-status" data-min-width="52" style="width: calc(var(--inventory-column-unit) * 90)" />
            <col data-column-key="product-status" data-min-width="52" style="width: calc(var(--inventory-column-unit) * 90)" />
            <col data-column-key="notes" data-min-width="64" style="width: calc(var(--inventory-column-unit) * 120)" />
            <col data-column-key="actions" data-column-fixed="end" data-resizable="false" style="width: var(--inventory-actions-width)" />
          </colgroup>
          <thead>
            <tr>
              <th class="col-checkbox" data-column-key="selection" data-resizable="false">
                <input type="checkbox" :checked="allPageSelected" :indeterminate="somePageSelected" :disabled="!canDeleteProducts || loading || deleting || paginatedInventory.length === 0" :aria-label="`选择本页全部${entityLabel}`" @change="handleSelectAll($event.target.checked)" />
              </th>
              <th class="col-id" data-column-key="id">ID</th>
              <th class="col-code sortable" data-column-key="code" :data-column-label="`${entityLabel}编号`" :aria-sort="getAriaSort('code')" @click="handleSort('code')">
                {{ entityLabel }}编号<span class="sort-icon" aria-hidden="true">{{ getSortIcon('code') }}</span>
              </th>
              <th class="col-name sortable" data-column-key="name" :data-column-label="`${entityLabel}名称`" :aria-sort="getAriaSort('name')" @click="handleSort('name')">
                {{ entityLabel }}名称<span class="sort-icon" aria-hidden="true">{{ getSortIcon('name') }}</span>
              </th>
              <th class="col-spec" data-column-key="specification">型号编码</th>
              <th class="col-warehouse" data-column-key="warehouse">仓库</th>
              <th class="col-category" data-column-key="category">分类</th>
              <th class="col-stock sortable" data-column-key="stock" :data-column-label="isRawMaterial ? '当前库存' : '在库数量'" :aria-sort="getAriaSort('stock')" @click="handleSort('stock')">
                {{ isRawMaterial ? '当前库存' : '在库数量' }}<span class="sort-icon" aria-hidden="true">{{ getSortIcon('stock') }}</span>
              </th>
              <th v-if="!isRawMaterial" class="col-stock" data-column-key="reserved">预占数量</th>
              <th v-if="!isRawMaterial" class="col-stock sortable" data-column-key="available" :aria-sort="getAriaSort('availableQuantity')" @click="handleSort('availableQuantity')">
                可用数量<span class="sort-icon" aria-hidden="true">{{ getSortIcon('availableQuantity') }}</span>
              </th>
              <th v-if="isRawMaterial" class="col-amount sortable" data-column-key="inventory-amount" data-column-label="库存金额" :aria-sort="getAriaSort('inventoryAmount')" @click="handleSort('inventoryAmount')">
                库存金额<span class="sort-icon" aria-hidden="true">{{ getSortIcon('inventoryAmount') }}</span>
              </th>
              <th class="col-unit" data-column-key="unit">单位</th>
              <th class="col-attributes" data-column-key="attributes" data-column-label="属性/规格 / 零售价格">属性/规格 / 零售价格</th>
              <th class="col-min-stock" data-column-key="min-stock">最低库存</th>
              <th class="col-max-stock" data-column-key="max-stock">最高库存</th>
              <th class="col-status" data-column-key="stock-status">库存状态</th>
              <th class="col-product-status" data-column-key="product-status">{{ entityLabel }}状态</th>
              <th class="col-notes" data-column-key="notes">备注信息</th>
              <th class="table-action-column" data-column-key="actions" data-column-fixed="end" data-resizable="false">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in paginatedInventory"
              :key="item.id"
              :class="{ 'row-disabled': item.enabled === false, 'row-selected': isSelected(item) }"
            >
              <td class="col-checkbox" @click.stop @keydown.stop>
                <input type="checkbox" :checked="isSelected(item)" :disabled="!canDeleteProducts || loading || deleting" :aria-label="`选择${entityLabel}${item.productName}`" @change="handleSelect(item, $event.target.checked)" />
              </td>
              <td class="col-id">{{ item.id }}</td>
              <td class="col-code">{{ item.productCode || '-' }}</td>
              <td class="col-name">
                <button v-if="!isRawMaterial" type="button" class="product-link product-detail-trigger" aria-haspopup="dialog" @click="openAttributeDetail(item)">{{ item.productName }}</button>
                <a v-else-if="canEditProducts" href="#" class="product-link" @click.stop.prevent="handleEdit(item)" @keydown.stop>{{ item.productName }}</a>
                <span v-else>{{ item.productName }}</span>
                <small v-if="isRawMaterial || item.storeIds.length || item.visibleBalanceCount" class="store-name" :title="item.storeName">{{ item.storeName }}</small>
              </td>
              <td class="col-spec">{{ item.specification || '-' }}</td>
              <td class="col-warehouse">{{ item.warehouseName || '-' }}</td>
              <td class="col-category"><span class="category-pill" :title="item.categoryName">{{ item.categoryName || '-' }}</span></td>
              <td class="col-stock">
                <button type="button" class="inventory-value-trigger" :aria-label="`查看${item.productName}在库数量明细`" @click="openMovementDetail(item)">
                  <span :class="['stock-value', isRawMaterial && getStockClass(item)]">{{ formatNumber(item.stock) }}</span>
                </button>
              </td>
              <td v-if="!isRawMaterial" class="col-stock">{{ formatNumber(item.reservedQuantity) }}</td>
              <td v-if="!isRawMaterial" class="col-stock">
                <button type="button" class="inventory-value-trigger" :aria-label="`查看${item.productName}可用数量明细`" @click="openMovementDetail(item)">
                  <span :class="['stock-value', getStockClass(item)]">{{ formatNumber(item.availableQuantity) }}</span>
                </button>
              </td>
              <td v-if="isRawMaterial" class="col-amount">¥{{ formatPrice(item.inventoryAmount) }}</td>
              <td class="col-unit">{{ item.unit || '-' }}</td>
              <td class="col-attributes">
                <button
                  type="button"
                  class="attribute-summary-trigger"
                  :aria-label="`查看${item.productName}属性明细`"
                  :aria-controls="attributePreview?.data.id === item.id ? attributePreviewId : undefined"
                  :aria-expanded="attributePreview?.data.id === item.id"
                  aria-haspopup="dialog"
                  @pointerenter="openAttributePreview(item, $event)"
                  @pointerleave="scheduleCloseAttributePreview"
                  @focus="openAttributePreview(item, $event)"
                  @blur="scheduleCloseAttributePreview"
                  @keydown.esc.stop="closeAttributePreview"
                  @click="openAttributeDetail(item)"
                >
                  <span class="attribute-summary-label">
                    <span class="attribute-summary-name">{{ getPrimaryAttributeCombination(item)?.name || '无' }}</span>
                    <span v-if="getAdditionalAttributeCount(item)" class="attribute-count-badge">属性 +{{ getAdditionalAttributeCount(item) }}</span>
                  </span>
                  <span class="attribute-summary-price">{{ formatAttributeRetailPrice(item, getPrimaryAttributeCombination(item)) }}</span>
                </button>
              </td>
              <td class="col-min-stock">{{ item.minStock || '-' }}</td>
              <td class="col-max-stock">{{ item.maxStock || '-' }}</td>
              <td class="col-status">
                <button type="button" class="stock-status-trigger" :aria-label="`查看${item.productName}库存状态明细`" @click="openMovementDetail(item)">
                  <span :class="['status-badge', getStockStatusClass(item)]">{{ getStockStatusText(item) }}</span>
                </button>
              </td>
              <td class="col-product-status">
                <span :class="['status-badge', item.enabled === false ? 'status-disabled' : 'status-success']">{{ item.enabled === false ? '停用' : '启用' }}</span>
              </td>
              <td class="col-notes" :title="item.notes">{{ item.notes || '-' }}</td>
              <td class="table-action-column" @click.stop @keydown.stop>
                <div class="table-row-actions">
                  <button class="table-action-button" type="button" title="库存流水" :aria-label="`查看${item.productName}库存流水`" @click="openMovementDetail(item)">
                    <List :size="15" aria-hidden="true" />
                  </button>
                  <template v-if="canManageProducts">
                    <button v-if="canEditProducts" class="table-action-button" type="button" :title="`修改${entityLabel}`" :aria-label="`修改${entityLabel}${item.productName}`" :disabled="deleting || loading" @click="handleEdit(item)">
                      <Pencil :size="15" aria-hidden="true" />
                    </button>
                    <button v-if="canCreateProducts" class="table-action-button" type="button" :title="`复制${entityLabel}`" :aria-label="`复制${entityLabel}${item.productName}`" :disabled="deleting || loading" @click="handleCopy(item)">
                      <Copy :size="15" aria-hidden="true" />
                    </button>
                    <button v-if="canDeleteProducts" class="table-action-button is-danger" type="button" :title="`删除${entityLabel}`" :aria-label="`删除${entityLabel}${item.productName}`" :disabled="deleting || loading" @click="deleteProducts([item])">
                      <Trash2 :size="15" aria-hidden="true" />
                    </button>
                  </template>
                  <span v-else-if="!isRawMaterial">-</span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="loading || loadError || !totalInventory" class="table-state" :role="loadError ? 'alert' : 'status'">
        <template v-if="loading">
          <RefreshCw :size="24" class="state-icon loading-icon" aria-hidden="true" />
          <span>正在加载{{ pageTitle }}…</span>
        </template>
        <template v-else-if="loadError">
          <CircleAlert :size="28" class="state-icon error-icon" aria-hidden="true" />
          <span>{{ loadError }}</span>
          <button class="btn btn-secondary" type="button" @click="loadInventory">重试</button>
        </template>
        <template v-else>
          <PackageOpen :size="30" class="state-icon" aria-hidden="true" />
          <span>暂无匹配的{{ entityLabel }}</span>
          <button v-if="hasActiveFilters" class="btn btn-secondary" type="button" @click="resetFilters">重置筛选</button>
        </template>
      </div>

      <footer class="pagination">
        <div class="pagination-left">
          <button class="page-btn" type="button" :disabled="currentPage === 1" @click="goToPage(1)">首页</button>
          <button class="page-btn" type="button" :disabled="currentPage === 1" @click="prevPage">上一页</button>
          <span class="current-page" :aria-label="`第 ${currentPage} 页，共 ${totalPages} 页`">{{ currentPage }} / {{ totalPages }}</span>
          <button class="page-btn" type="button" :disabled="currentPage >= totalPages" @click="nextPage">下一页</button>
          <span class="page-jump">
            到第<input v-model.number="jumpPage" type="number" min="1" :max="totalPages" class="jump-input" aria-label="跳转页码" @keyup.enter="jumpToPage" />页
          </span>
          <button class="btn-jump" type="button" @click="jumpToPage">确定</button>
        </div>
        <div class="pagination-right">
          <span class="page-info">共 <strong>{{ totalInventory }}</strong> 条</span>
          <select v-model.number="pageSize" class="page-size-select" aria-label="每页条数">
            <option v-for="size in pageSizes" :key="size" :value="size">{{ size }} 条/页</option>
          </select>
        </div>
      </footer>
    </section>

    <ProductFormModal :key="mode" ref="productFormModal" :mode="mode" @save="handleProductSaved" @refresh="handleProductSaved" />
    <CustomModal
      :visible="!!deleteConfirmation"
      type="warning"
      :title="`删除${entityLabel}`"
      :message="deleteConfirmationMessage"
      confirm-text="确定删除"
      :danger="true"
      :confirm-disabled="deleting || loading || !canDeleteProducts"
      @confirm="confirmDeleteProducts"
      @cancel="deleteConfirmation = null"
    />
    <CustomModal
      :visible="!!deleteError"
      type="error"
      title="删除失败"
      :message="deleteError"
      :show-cancel="false"
      @confirm="deleteError = ''"
      @cancel="deleteError = ''"
    />
    <InventoryMovementModal
      :item="movementDetailItem"
      :is-finished-product="!isRawMaterial"
      :records="movementRecords"
      :query="movementQuery"
      :pagination="movementPagination"
      :summary="movementSummary"
      :loading="movementDetailLoading"
      :error="movementDetailError"
      @query-change="changeMovementQuery"
      @close="closeMovementDetail"
    />
    <GoodsHoverTable
      v-if="attributePreview"
      :key="attributePreview.data.id"
      :id="attributePreviewId"
      :position="attributePreview.position"
      :title="`${attributePreview.data.productName} 属性明细`"
      :subtitle="`共 ${attributePreviewRows.length} 项`"
      :columns="attributePreviewColumns"
      :rows="attributePreviewRows"
      :page-size="attributePreview.pageSize"
      empty-text="未设置属性"
    />
    <Teleport to="body">
      <div v-if="attributeDetailItem" class="attribute-detail-layer" @click.self="closeAttributeDetail" @keydown.esc.stop.prevent="closeAttributeDetail" @keydown.tab="trapAttributeDialogFocus">
        <section ref="attributeDetailDialog" class="attribute-detail-modal" role="dialog" aria-modal="true" aria-labelledby="attributeDetailTitle">
          <header class="attribute-detail-header">
            <div>
              <h2 id="attributeDetailTitle">{{ attributeDetailItem.productName }} 属性明细</h2>
              <p>{{ attributeDetailItem.productCode || '未设置编号' }} · {{ attributeDetailItem.specification || '未设置型号编码' }}</p>
            </div>
            <button ref="attributeDetailCloseButton" type="button" class="attribute-detail-close" aria-label="关闭属性明细" @click="closeAttributeDetail">
              <X :size="17" aria-hidden="true" />
            </button>
          </header>
          <div class="attribute-detail-content">
            <table class="attribute-detail-table">
              <thead>
                <tr>
                  <th>属性/规格</th>
                  <th>零售价格</th>
                  <th>在库数量</th>
                  <th>可用数量</th>
                  <th>状态</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in attributeDetailRows" :key="row.key">
                  <td>{{ row.name }}</td>
                  <td>{{ row.retailPrice }}</td>
                  <td>{{ row.onHandQuantity }}</td>
                  <td>{{ row.availableQuantity }}</td>
                  <td><span :class="['attribute-detail-status', row.enabled ? 'is-enabled' : 'is-disabled']">{{ row.enabled ? '启用' : '停用' }}</span></td>
                </tr>
                <tr v-if="!attributeDetailRows.length">
                  <td colspan="5" class="attribute-detail-empty">该{{ entityLabel }}未设置属性</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </Teleport>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, watch, onBeforeUnmount } from 'vue'
import { ArrowLeftRight, CircleAlert, CircleCheck, ClipboardCheck, Coins, Columns3, Copy, Download, Layers, List, Package, PackageOpen, Pencil, Plus, RefreshCw, RotateCcw, Search, Trash2, TriangleAlert, X } from '@lucide/vue'
import request from '@/api/request'
import { getMeasurementUnits } from '@/utils/unitHelper'
import { filterActiveStores } from '@/utils/storeHelper'
import CustomModal from '@/components/CustomModal.vue'
import GoodsHoverTable from '@/components/common/GoodsHoverTable.vue'
import ProductFormModal from '@/components/admin/ProductFormModal.vue'
import InventoryMovementModal from '@/components/admin/InventoryMovementModal.vue'
import { useTableHoverPreview } from '@/composables/useTableHoverPreview'
import { useUserStore } from '@/stores/user'
import { useRoute, useRouter } from 'vue-router'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS } from '@/utils/adminAccess'
import { openTableColumnSettings } from '@/directives/tableLayout'

const props = defineProps({
  mode: {
    type: String,
    default: 'finished-product',
    validator: value => ['finished-product', 'raw-material'].includes(value)
  }
})

const isRawMaterial = computed(() => props.mode === 'raw-material')
const entityLabel = computed(() => isRawMaterial.value ? '原材料' : '商品')
const pageTitle = computed(() => isRawMaterial.value ? '原材料库存' : '成品库存')
const apiPrefix = computed(() => isRawMaterial.value ? '/raw-material-products' : '/products')
const userStore = useUserStore()
const route = useRoute()
const router = useRouter()
const productPermissionPrefix = computed(() => isRawMaterial.value ? 'admin.inventory.material' : 'admin.inventory.product')
const canCreateProducts = computed(() => userStore.hasPerm(`${productPermissionPrefix.value}.create`))
const canEditProducts = computed(() => userStore.hasPerm(`${productPermissionPrefix.value}.edit`))
const canDeleteProducts = computed(() => userStore.hasPerm(`${productPermissionPrefix.value}.delete`))
const canManageProducts = computed(() => canCreateProducts.value || canEditProducts.value || canDeleteProducts.value)
const canExport = computed(() => userStore.hasPerm(`${productPermissionPrefix.value}.export`))
const canOpenStocktakes = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.INVENTORY.STOCKTAKES))
const canOpenTransfers = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.INVENTORY.TRANSFERS))

const createFilters = () => ({
  productName: '',
  productCode: '',
  warehouseId: null,
  categoryId: null,
  status: 'all',
  productStatus: 'all',
  lowStockOnly: false
})
const filters = ref(createFilters())
const selectedStoreId = ref(null)
const searchInput = ref(null)
const inventoryTable = ref(null)
const products = ref([])
const stockBalances = ref([])
const allStores = ref([])
const activeStores = computed(() => filterActiveStores(allStores.value).filter(store =>
  isRawMaterial.value || userStore.isSuperAdmin || userStore.allStores || userStore.storeIds?.some(id => sameId(id, store.id))
))
const activeStoreIds = computed(() => new Set(activeStores.value.map(store => String(store.id))))
const isStoreVisible = id => id == null || activeStoreIds.value.has(String(id))
const allWarehouses = ref([])
const visibleWarehouses = computed(() => allWarehouses.value.filter(warehouse =>
  isStoreVisible(warehouse.storeId) && (isRawMaterial.value || userStore.isSuperAdmin || userStore.allWarehouses
    || userStore.warehouseIds?.some(id => sameId(id, warehouse.id)))
))
const allUnits = ref([])
const selectedIds = ref([])
const currentPage = ref(1)
const pageSize = ref(30)
const jumpPage = ref(1)
const sortKey = ref('')
const sortDirection = ref('asc')
const loading = ref(false)
const loadError = ref('')
const productFormModal = ref(null)
const deleting = ref(false)
const deleteConfirmation = ref(null)
const deleteError = ref('')
const deleteConfirmationMessage = computed(() =>
  `确定要删除选中的 ${deleteConfirmation.value?.items.length || 0} 个${entityLabel.value}吗？`
)
const movementDetailItem = ref(null)
const attributeDetailItem = ref(null)
const attributeDetailDialog = ref(null)
const attributeDetailCloseButton = ref(null)
const movementRecords = ref([])
const createMovementQuery = () => ({ page: 1, pageSize: 20, keyword: '', movementType: 'all', sortDirection: 'desc' })
const movementQuery = ref(createMovementQuery())
const movementPagination = ref({ page: 1, pageSize: 20, total: 0, totalPages: 1 })
const movementSummary = ref({})
const movementDetailLoading = ref(false)
const movementDetailError = ref('')
let loadVersion = 0
let movementVersion = 0
let movementController
let modeVersion = 0
let disposed = false

const statusOptions = [
  { value: 'all', label: '全部' },
  { value: 'normal', label: '正常' },
  { value: 'low', label: '预警' },
  { value: 'out', label: '缺货' },
  { value: 'alert', label: '预警或缺货' }
]
const productStatusOptions = [
  { value: 'all', label: '全部' },
  { value: 'enabled', label: '启用' },
  { value: 'disabled', label: '停用' }
]
const pageSizes = computed(() => isRawMaterial.value ? [8, 15, 30] : [30, 50, 100])
const columnCount = computed(() => isRawMaterial.value ? 17 : 18)
const visibleColumnCount = ref(columnCount.value)
const hasActiveFilters = computed(() => selectedStoreId.value !== null || Object.entries(createFilters())
  .some(([key, initial]) => filters.value[key] !== initial))

const updateVisibleColumns = async () => {
  await nextTick()
  visibleColumnCount.value = inventoryTable.value?.tHead?.rows[0]?.cells.length ?? columnCount.value
}

const sameId = (left, right) => left !== null && left !== undefined
  && right !== null && right !== undefined && String(left) === String(right)
const findById = (items, id) => items.find(item => sameId(item.id, id))
const toFiniteNumber = value => Number.isFinite(Number(value)) ? Number(value) : 0

// 保留原材料页已有的安全库存基线，档案中的配置优先。
const rawMaterialStockLimits = {
  'RM-001': [500, 2400],
  'RM-002': [400, 1500],
  'RM-003': [1000, 5000],
  'RM-004': [600, 2400],
  'RM-005': [600, 1800],
  'RM-006': [500, 1600],
  'RM-007': [500, 2000],
  'RM-008': [80, 300],
  'RM-009': [120, 500],
  'RM-010': [800, 3000]
}

const loadInventory = async () => {
  const version = ++loadVersion
  const mode = props.mode
  const raw = mode === 'raw-material'
  loading.value = true
  loadError.value = ''
  try {
    const [productResponse, balanceResponse, stores, warehouses, units] = await Promise.all([
      request({ url: raw ? '/raw-material-products' : '/products/inventory', method: 'GET', params: { activeStoresOnly: 1 } }),
      raw ? request({ url: '/stock-balances', method: 'GET', params: { type: mode, activeStoresOnly: 0 } }) : null,
      request({ url: '/stores', method: 'GET' }),
      request({ url: '/warehouses', method: 'GET' }),
      request({ url: '/products/units/measurements', method: 'GET' })
    ])
    // 切换模式或刷新后，较早的请求不能覆盖当前列表。
    if (disposed || version !== loadVersion || mode !== props.mode) return
    products.value = Array.isArray(productResponse) ? productResponse : []
    stockBalances.value = raw
      ? (Array.isArray(balanceResponse) ? balanceResponse : [])
      : products.value.flatMap(product => product.stockByWarehouse || [])
    allStores.value = Array.isArray(stores) ? stores : []
    if (selectedStoreId.value !== null && !findById(activeStores.value, selectedStoreId.value)) {
      selectedStoreId.value = null
    }
    allWarehouses.value = Array.isArray(warehouses) ? warehouses : []
    if (filters.value.warehouseId !== null && !findById(visibleWarehouses.value, filters.value.warehouseId)) {
      filters.value.warehouseId = null
    }
    allUnits.value = getMeasurementUnits(units)
    const existingIds = new Set(inventory.value.map(item => String(item.id)))
    selectedIds.value = selectedIds.value.filter(id => existingIds.has(id))
  } catch (error) {
    if (disposed || version !== loadVersion || mode !== props.mode) return
    products.value = []
    stockBalances.value = []
    selectedIds.value = []
    loadError.value = error?.response?.data?.message || `${pageTitle.value}加载失败，请重试。`
  } finally {
    if (!disposed && version === loadVersion && mode === props.mode) loading.value = false
  }
}

const stockBalanceMap = computed(() => {
  const result = new Map()
  stockBalances.value.forEach(balance => {
    if (balance.productType && balance.productType !== props.mode) return
    const id = String(balance.productId)
    const storeId = Number(balance.storeId) || findById(allWarehouses.value, balance.warehouseId)?.storeId || null
    if (!result.has(id)) result.set(id, [])
    result.get(id).push({ ...balance, storeId })
  })
  return result
})

const inventory = computed(() => products.value.flatMap(product => {
  const warehouse = findById(allWarehouses.value, product.warehouseId)
  const visibleWarehouse = isStoreVisible(warehouse?.storeId) ? warehouse : null
  const categoryId = product.categoryId ?? product.category
  const category = findById(visibleWarehouse?.categories || [], categoryId)
  const assignedStoreIds = new Set((Array.isArray(product.storeIds) ? product.storeIds : []).map(String))
  if (warehouse?.storeId != null) assignedStoreIds.add(String(warehouse.storeId))
  const productBalances = stockBalanceMap.value.get(String(product.id)) || []
  const storeIds = [...assignedStoreIds].filter(isStoreVisible)
  const visibleBalances = productBalances.filter(balance => isStoreVisible(balance.storeId)
    && (balance.storeId !== null || assignedStoreIds.size === storeIds.length))
  if (isRawMaterial.value && (assignedStoreIds.size || productBalances.length) && !storeIds.length && !visibleBalances.length) return []
  const balances = visibleBalances.filter(balance => (
    (selectedStoreId.value === null || sameId(balance.storeId, selectedStoreId.value))
    && (filters.value.warehouseId === null || sameId(balance.warehouseId, filters.value.warehouseId))
  ))
  const storeNames = new Set([...storeIds, ...balances.map(balance => String(balance.storeId))])
  const warehouseNames = [...new Set(balances.map(balance => (
    findById(visibleWarehouses.value, balance.warehouseId)?.name
  )).filter(Boolean))]
  const sumBalance = key => Number(balances.reduce((sum, balance) => sum + toFiniteNumber(balance[key]), 0).toFixed(7))
  const stockLimits = isRawMaterial.value ? rawMaterialStockLimits[product.code] : null
  const item = {
    ...product,
    productId: product.id,
    productCode: product.code || '',
    productName: product.name || '',
    categoryId,
    categoryName: category?.name || (isRawMaterial.value && typeof categoryId === 'string' ? categoryId : '未分类'),
    warehouseName: warehouseNames.join('、') || visibleWarehouse?.name || '未分配',
    storeIds,
    storeName: findById(activeStores.value, selectedStoreId.value)?.name
      || [...storeNames].map(id => findById(activeStores.value, id)?.name).filter(Boolean).join('、') || '全部门店',
    unit: findById(allUnits.value, product.unitId)?.name || (isRawMaterial.value ? '未设置' : '件'),
    minStock: toFiniteNumber(product.minStock ?? stockLimits?.[0]),
    maxStock: toFiniteNumber(product.maxStock ?? stockLimits?.[1]),
    enabled: Boolean(product.enabled ?? true),
    stock: sumBalance('quantity'),
    reservedQuantity: sumBalance('reservedQuantity'),
    availableQuantity: isRawMaterial.value ? sumBalance('quantity') : sumBalance('availableQuantity'),
    visibleBalanceCount: balances.length,
    scopedBalances: balances
  }
  if (!isRawMaterial.value) return item

  const inventoryAmount = balances.reduce((sum, balance) => sum + (
    balance.inventoryAmount === null || balance.inventoryAmount === undefined
      ? toFiniteNumber(balance.quantity) * toFiniteNumber(balance.averageUnitCost)
      : toFiniteNumber(balance.inventoryAmount)
  ), 0)

  return {
    ...item,
    inventoryAmount,
    averageUnitCost: item.stock > 0 ? inventoryAmount / item.stock : 0
  }
}))

const allCategories = computed(() => {
  const categories = new Map()
  visibleWarehouses.value.forEach(warehouse => (warehouse.categories || []).forEach(category => {
    if (!categories.has(String(category.id))) categories.set(String(category.id), category)
  }))
  if (isRawMaterial.value) {
    inventory.value.forEach(item => {
      if (item.categoryId !== null && item.categoryId !== undefined && item.categoryId !== ''
        && !categories.has(String(item.categoryId))) {
        categories.set(String(item.categoryId), { id: item.categoryId, name: item.categoryName })
      }
    })
  }
  return [...categories.values()]
})

const getStockStatus = item => {
  if (item.availableQuantity <= 0) return 'out'
  if (item.availableQuantity < item.minStock) return 'low'
  return 'normal'
}

const inventoryForFilters = computed(() => {
  const keyword = filters.value.productName.toLowerCase()
  return inventory.value.filter(item => {
    const matchesKeyword = !keyword || [item.productName, item.productCode, item.specification, ...(isRawMaterial.value ? [item.categoryName] : [])]
      .some(value => String(value || '').toLowerCase().includes(keyword))
    const matchesCode = !filters.value.productCode || item.productCode.toLowerCase().includes(filters.value.productCode.toLowerCase())
    const matchesCategory = filters.value.categoryId === null || sameId(item.categoryId, filters.value.categoryId)
    const matchesStore = selectedStoreId.value === null || item.storeIds.some(id => sameId(id, selectedStoreId.value))
    const matchesWarehouse = filters.value.warehouseId === null || sameId(item.warehouseId, filters.value.warehouseId)
    // 已有余额按实际位置筛选；零库存档案仍可按默认门店、仓库查到。
    const matchesLocation = matchesStore && matchesWarehouse || item.visibleBalanceCount > 0
    const matchesEnabled = filters.value.productStatus === 'all'
      || (filters.value.productStatus === 'disabled' ? item.enabled === false : item.enabled !== false)
    return matchesKeyword && matchesCode && matchesCategory && matchesLocation && matchesEnabled
      && (!filters.value.lowStockOnly || item.availableQuantity < item.minStock)
  })
})

const filteredInventory = computed(() => {
  const status = filters.value.status
  const result = status === 'all' ? inventoryForFilters.value : inventoryForFilters.value.filter(item => {
    const stockStatus = getStockStatus(item)
    return status === 'alert' ? stockStatus !== 'normal' : stockStatus === status
  })
  if (!sortKey.value) return result
  return result.slice().sort((left, right) => {
    const field = { name: 'productName', code: 'productCode' }[sortKey.value] || sortKey.value
    const a = left[field]
    const b = right[field]
    const comparison = typeof a === 'number' && typeof b === 'number'
      ? a - b : String(a || '').localeCompare(String(b || ''), 'zh-CN')
    return sortDirection.value === 'asc' ? comparison : -comparison
  })
})

const totalInventory = computed(() => filteredInventory.value.length)
const totalPages = computed(() => Math.max(1, Math.ceil(totalInventory.value / pageSize.value)))
const paginatedInventory = computed(() => filteredInventory.value.slice(
  (currentPage.value - 1) * pageSize.value, currentPage.value * pageSize.value
))
const isSelected = item => selectedIds.value.includes(String(item.id))
const selectedCount = computed(() => selectedIds.value.length)
const allPageSelected = computed(() => paginatedInventory.value.length > 0 && paginatedInventory.value.every(isSelected))
const somePageSelected = computed(() => !allPageSelected.value && paginatedInventory.value.some(isSelected))
const formatNumber = value => toFiniteNumber(value).toLocaleString('zh-CN', { maximumFractionDigits: isRawMaterial.value ? 3 : 7 })
const formatPrice = value => toFiniteNumber(value).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const getAllAttributeCombinations = item => item?.enableAttributes && Array.isArray(item.attributeCombinations)
  ? item.attributeCombinations
  : []
const getActiveAttributeCombinations = item => getAllAttributeCombinations(item).filter(combination => combination.enabled !== false)
const getPrimaryAttributeCombination = item => getActiveAttributeCombinations(item)[0] || null
const getAdditionalAttributeCount = item => Math.max(0, getActiveAttributeCombinations(item).length - 1)
const formatAttributeRetailPrice = (item, combination) => {
  const attributePrice = combination?.retailPrice
  const price = attributePrice == null || attributePrice === '' ? item.price : attributePrice
  return price == null || price === '' ? '—' : `${formatPrice(price)} 元`
}

const getAttributeRows = item => {
  const combinations = getAllAttributeCombinations(item)
  if (!combinations.length) return []

  // 属性预览和明细共用当前门店/仓库筛选后的余额，不使用接口的全范围属性合计。
  const balances = item.scopedBalances
  const merged = (balances[0]?.attributeStockMerged ?? item.attributeStockMerged) !== false
  const stockKey = variantId => {
    const id = Number(variantId)
    return !merged && Number.isInteger(id) && id > 0 ? id : 0
  }
  const totalsByVariant = new Map()
  for (const balance of balances) {
    const key = stockKey(balance.variantId)
    const totals = totalsByVariant.get(key) || { onHand: 0, available: 0 }
    totals.onHand += toFiniteNumber(balance.quantity)
    totals.available += toFiniteNumber(balance.availableQuantity ?? balance.quantity)
    totalsByVariant.set(key, totals)
  }
  const withUnit = quantity => `${formatNumber(quantity)}${item.unit ? ` ${item.unit}` : ''}`

  return combinations.map((combination, index) => {
    const totals = totalsByVariant.get(stockKey(combination.id))
    return {
      key: combination.id ?? index,
      enabled: combination.enabled !== false,
      name: combination.name || '未命名属性',
      retailPrice: formatAttributeRetailPrice(item, combination),
      onHandQuantity: withUnit(totals?.onHand ?? 0),
      availableQuantity: withUnit(totals?.available ?? 0)
    }
  })
}
const {
  preview: attributePreview,
  previewId: attributePreviewId,
  openPreview,
  closePreview: closeAttributePreview,
  scheduleClosePreview: scheduleCloseAttributePreview
} = useTableHoverPreview({ width: 400 })
const attributePreviewColumns = [
  { key: 'name', label: '商品属性', width: '34%' },
  { key: 'retailPrice', label: '零售价格', width: '22%', numeric: true },
  { key: 'onHandQuantity', label: '在库数量', width: '22%', numeric: true },
  { key: 'availableQuantity', label: '可用数量', width: '22%', numeric: true }
]
const attributePreviewRows = computed(() => getAttributeRows(attributePreview.value?.data).map(row =>
  row.enabled ? row : { ...row, name: `${row.name}（停用）` }
))
const attributeDetailRows = computed(() => getAttributeRows(attributeDetailItem.value))
const openAttributePreview = (item, event) => {
  if (loading.value || attributeDetailItem.value || movementDetailItem.value || deleteConfirmation.value || deleteError.value) return
  openPreview(item, event, { rowCount: getAllAttributeCombinations(item).length })
}
watch([paginatedInventory, loading, movementDetailItem, attributeDetailItem, deleteConfirmation, deleteError], closeAttributePreview)

const summaryStats = computed(() => {
  const items = inventoryForFilters.value
  const counts = { normal: 0, low: 0, out: 0 }
  for (const item of items) counts[getStockStatus(item)]++

  if (isRawMaterial.value) {
    const totalStock = items.reduce((sum, item) => sum + item.stock, 0)
    const totalValue = items.reduce((sum, item) => sum + item.inventoryAmount, 0)
    return [
      { label: '材料品种', value: items.length, icon: Package, tone: 'brand', status: 'all' },
      { label: '库存总量', value: formatNumber(totalStock), icon: Layers, tone: 'green' },
      { label: '库存预警', value: counts.low + counts.out, icon: TriangleAlert, tone: 'amber', status: 'alert' },
      { label: '库存金额', value: `¥${formatPrice(totalValue)}`, icon: Coins, tone: 'blue' }
    ]
  }

  return [
    { label: '商品总数', value: items.length, icon: Package, tone: 'brand', status: 'all' },
    { label: '库存正常', value: counts.normal, icon: CircleCheck, tone: 'green', status: 'normal' },
    { label: '库存预警', value: counts.low + counts.out, icon: TriangleAlert, tone: 'amber', status: 'alert' },
    { label: '缺货', value: counts.out, icon: CircleAlert, tone: 'red', status: 'out' }
  ]
})

const getStockClass = item => {
  const status = getStockStatus(item)
  if (status === 'out') return 'out-of-stock'
  if (status === 'low') return 'low-stock'
  if (!isRawMaterial.value && item.maxStock > 0 && item.stock > item.maxStock) return 'over-stock'
  return 'normal-stock'
}
const getStockStatusClass = item => ({
  'out-of-stock': 'status-danger', 'low-stock': 'status-warning',
  'over-stock': 'status-info', 'normal-stock': 'status-success'
}[getStockClass(item)])
const getStockStatusText = item => isRawMaterial.value
  ? { normal: '库存正常', low: '库存预警', out: '库存不足' }[getStockStatus(item)]
  : ({
  'out-of-stock': '缺货', 'low-stock': '库存不足',
  'over-stock': '库存过高', 'normal-stock': '正常'
}[getStockClass(item)])
const resetFilters = () => {
  filters.value = createFilters()
  selectedStoreId.value = null
  sortKey.value = isRawMaterial.value ? 'name' : ''
  sortDirection.value = 'asc'
}
const clearSearch = () => {
  filters.value.productName = ''
  searchInput.value?.focus()
}
const handleSelect = (item, selected) => {
  if (!canDeleteProducts.value || loading.value || deleting.value) return
  const id = String(item.id)
  selectedIds.value = selected ? [...new Set([...selectedIds.value, id])] : selectedIds.value.filter(value => value !== id)
}
const handleSelectAll = selected => paginatedInventory.value.forEach(item => handleSelect(item, selected))
const handleNew = () => {
  if (!canCreateProducts.value || loading.value || deleting.value) return
  productFormModal.value?.open(selectedStoreId.value === null ? null : { storeIds: [selectedStoreId.value] })
}
const openInventoryWorkflow = path => {
  const warehouse = filters.value.warehouseId === null ? null : findById(allWarehouses.value, filters.value.warehouseId)
  const storeId = selectedStoreId.value ?? warehouse?.storeId
  const query = {}
  if (storeId !== null && storeId !== undefined) query.storeId = String(storeId)
  if (filters.value.warehouseId !== null) query.warehouseId = String(filters.value.warehouseId)
  if (isRawMaterial.value) query.productType = 'raw-material'
  void router.push({ path, query })
}
const getFormData = item => {
  // 使用原始档案并深拷贝，避免展示字段或取消编辑污染分类、仓库和配置。
  const product = findById(products.value, item.id)
  return product ? JSON.parse(JSON.stringify(product)) : null
}
const handleEdit = item => {
  if (!canEditProducts.value || loading.value || deleting.value) return
  const product = getFormData(item)
  if (product) productFormModal.value?.open(product)
}
const handleCopy = item => {
  if (!canCreateProducts.value || loading.value || deleting.value) return
  const product = getFormData(item)
  if (!product) return
  delete product.id
  productFormModal.value?.open(product)
}
const handleProductSaved = () => loadInventory()
const deleteProducts = items => {
  if (disposed || !canDeleteProducts.value || !items.length || deleting.value || loading.value) return
  deleteConfirmation.value = {
    items: items.map(item => ({ id: item.id })),
    mode: props.mode,
    generation: modeVersion
  }
}
const confirmDeleteProducts = async () => {
  const confirmation = deleteConfirmation.value
  if (!confirmation || !canDeleteProducts.value || deleting.value || loading.value) return
  deleteConfirmation.value = null
  const { items, mode, generation } = confirmation
  if (disposed || generation !== modeVersion || mode !== props.mode) return
  const prefix = apiPrefix.value
  const label = entityLabel.value
  deleting.value = true
  try {
    const results = await Promise.allSettled(items.map(item => request({ url: `${prefix}/${item.id}`, method: 'DELETE' })))
    if (disposed || generation !== modeVersion || mode !== props.mode) return
    if (items.some((item, index) => results[index].status === 'fulfilled' && sameId(item.id, movementDetailItem.value?.id))) closeMovementDetail()
    await loadInventory()
    if (disposed || generation !== modeVersion || mode !== props.mode) return
    const failed = results.filter(result => result.status === 'rejected')
    if (failed.length) {
      const error = failed[0].reason
      deleteError.value = `${failed.length} 个${label}删除失败：${error?.response?.data?.message || error?.message || '请重试。'}`
    }
  } finally {
    if (!disposed && generation === modeVersion && mode === props.mode) deleting.value = false
  }
}
const handleBatchDelete = () => deleteProducts(inventory.value.filter(isSelected))
const handleSort = field => {
  sortDirection.value = sortKey.value === field && sortDirection.value === 'asc' ? 'desc' : 'asc'
  sortKey.value = field
}
const getSortIcon = field => sortKey.value !== field ? '⇅' : sortDirection.value === 'asc' ? '↑' : '↓'
const getAriaSort = field => sortKey.value === field ? sortDirection.value === 'asc' ? 'ascending' : 'descending' : undefined
const goToPage = page => { currentPage.value = Math.max(1, Math.min(totalPages.value, page)) }
const prevPage = () => goToPage(currentPage.value - 1)
const nextPage = () => goToPage(currentPage.value + 1)
const jumpToPage = () => {
  if (Number.isInteger(jumpPage.value) && jumpPage.value >= 1 && jumpPage.value <= totalPages.value) goToPage(jumpPage.value)
}

const handleExport = () => {
  if (!canExport.value || loading.value || loadError.value) return
  const header = ['编号', `${entityLabel.value}名称`, '分类', '型号编码', '门店', '仓库',
    ...(isRawMaterial.value ? ['当前库存'] : ['在库数量', '预占数量', '可用数量']), '单位',
    ...(isRawMaterial.value ? ['库存金额'] : ['商品属性', '零售价格']),
    '最低库存', '最高库存', '库存状态', `${entityLabel.value}状态`, '备注']
  const rows = filteredInventory.value.map(item => [
    item.productCode, item.productName, item.categoryName, item.specification, item.storeName, item.warehouseName, item.stock,
    ...(isRawMaterial.value ? [] : [item.reservedQuantity, item.availableQuantity]), item.unit,
    ...(isRawMaterial.value ? [item.inventoryAmount] : [
      (item.attributeCombinations || []).map(combo => combo.name).join('、'),
      item.enableAttributes && item.attributeCombinations?.length
        ? item.attributeCombinations.map(combo => toFiniteNumber(combo.retailPrice)).join('、')
        : toFiniteNumber(item.attributeCombinations?.[0]?.retailPrice || item.price)
    ]),
    item.minStock, item.maxStock, getStockStatusText(item), item.enabled === false ? '停用' : '启用', item.notes
  ])
  const csv = [header, ...rows].map(row => row.map(value => `"${String(value ?? '').replaceAll('"', '""')}"`).join(',')).join('\n')
  const url = URL.createObjectURL(new Blob([`\ufeff${csv}`], { type: 'text/csv;charset=utf-8;' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `${pageTitle.value}-${new Date().toISOString().slice(0, 10)}.csv`
  link.click()
  URL.revokeObjectURL(url)
}

const closeMovementDetail = () => {
  movementVersion++
  movementController?.abort()
  movementDetailItem.value = null
  movementRecords.value = []
  movementDetailError.value = ''
  movementDetailLoading.value = false
}
const loadMovementDetail = async () => {
  const item = movementDetailItem.value
  if (!item) return
  const version = ++movementVersion
  movementController?.abort()
  const controller = new AbortController()
  movementController = controller
  movementDetailError.value = ''
  movementDetailLoading.value = true
  try {
    const params = { type: props.mode, productId: item.id, ...movementQuery.value }
    if (selectedStoreId.value !== null) params.storeId = selectedStoreId.value
    if (filters.value.warehouseId !== null) params.warehouseId = filters.value.warehouseId
    const response = await request({ url: '/stock-movements', method: 'GET', params, signal: controller.signal })
    if (disposed || version !== movementVersion) return
    movementRecords.value = response.records
    movementPagination.value = response.pagination
    movementSummary.value = response.summary
    // A document can be reversed while the dialog is open; return to the last available page.
    if (movementQuery.value.page > response.pagination.totalPages) {
      movementQuery.value = { ...movementQuery.value, page: response.pagination.totalPages }
      await loadMovementDetail()
    }
  } catch (error) {
    if (!disposed && version === movementVersion && !controller.signal.aborted) {
      movementDetailError.value = error?.response?.data?.message || '库存流水加载失败。'
    }
  } finally {
    if (!disposed && version === movementVersion) movementDetailLoading.value = false
  }
}
const changeMovementQuery = patch => {
  movementQuery.value = { ...movementQuery.value, ...patch, page: patch.page ?? 1 }
  loadMovementDetail()
}
const openMovementDetail = item => {
  if (loading.value) return
  movementDetailItem.value = item
  movementRecords.value = []
  movementQuery.value = createMovementQuery()
  movementPagination.value = { page: 1, pageSize: 20, total: 0, totalPages: 1 }
  movementSummary.value = {}
  loadMovementDetail()
}
const openAttributeDetail = item => {
  if (loading.value) return
  closeAttributePreview()
  attributeDetailItem.value = item
}
const closeAttributeDetail = () => { attributeDetailItem.value = null }
const trapAttributeDialogFocus = event => {
  const focusable = [...(attributeDetailDialog.value?.querySelectorAll('button:not(:disabled), [tabindex]') || [])]
    .filter(element => element.tabIndex >= 0 && element.getClientRects().length)
  const first = focusable[0]
  const last = focusable.at(-1)
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last?.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first?.focus()
  }
}

watch(attributeDetailItem, (item, _, onCleanup) => {
  if (!item) return
  const previousFocus = document.activeElement
  const previousOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
  nextTick(() => attributeDetailCloseButton.value?.focus({ preventScroll: true }))
  onCleanup(() => {
    document.body.style.overflow = previousOverflow
    if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true })
  })
}, { flush: 'post' })

const applyDashboardFilter = () => {
  if (!isRawMaterial.value && route.query.stockStatus === 'alert') {
    filters.value.status = 'alert'
    filters.value.productStatus = 'enabled'
  }
}
watch(() => route.query.stockStatus, applyDashboardFilter)

watch([filters, selectedStoreId, pageSize], () => {
  currentPage.value = 1
  jumpPage.value = 1
}, { deep: true })
watch(totalPages, pages => { currentPage.value = Math.min(currentPage.value, pages) })
watch([inventoryTable, () => props.mode], updateVisibleColumns, { flush: 'post' })
watch(() => props.mode, () => {
  modeVersion++
  resetFilters()
  applyDashboardFilter()
  selectedIds.value = []
  products.value = []
  stockBalances.value = []
  currentPage.value = 1
  jumpPage.value = 1
  pageSize.value = isRawMaterial.value ? 8 : 30
  deleting.value = false
  deleteConfirmation.value = null
  deleteError.value = ''
  closeMovementDetail()
  closeAttributeDetail()
  loadInventory()
}, { immediate: true })
onBeforeUnmount(() => {
  disposed = true
  loadVersion++
  movementVersion++
  movementController?.abort()
})
defineExpose({ reload: loadInventory, canExport })
</script>

<style scoped>
.inventory-list-page {
  --inv-brand: #08765a;
  --inv-brand-bg: #e9f7f1;
  --inv-brand-border: #a8dcca;
  --inv-text: #172033;
  --inv-muted: #5b6c80;
  --inv-surface: #fff;
  --inv-soft: #f7f9fc;
  --inv-hover: #f1f5f9;
  --inv-border: #e1e8ef;
  --inv-border-strong: #cbd7e2;
  --inv-shadow: 0 2px 5px rgba(16, 34, 56, 0.04);

  container: inventory / inline-size;
  display: grid;
  align-content: start;
  gap: 16px;
  min-width: 0;
  width: 100%;
  color: var(--inv-text);
}

.stats-cards { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.stat-brand { --stat-color: var(--inv-brand); --stat-bg: var(--inv-brand-bg); --stat-border: var(--inv-brand-border); }
.stat-green { --stat-color: #166846; --stat-bg: #e7f7ee; --stat-border: #addbc1; }
.stat-amber { --stat-color: #955000; --stat-bg: #fff4dc; --stat-border: #ecd19a; }
.stat-red { --stat-color: #b42349; --stat-bg: #fcecf1; --stat-border: #efbac9; }
.stat-blue { --stat-color: #215e9e; --stat-bg: #eaf2fd; --stat-border: #c5daf4; }
.stat-card {
  position: relative;
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-width: 0;
  min-height: 84px;
  gap: 10px;
  padding: 13px 15px;
  overflow: hidden;
  border: 1px solid var(--inv-border);
  border-radius: 12px;
  background: var(--inv-surface);
  box-shadow: var(--inv-shadow);
  text-align: left;
  font: inherit;
}
button.stat-card { cursor: pointer; transition: border-color 0.15s, background-color 0.15s; }
button.stat-card:hover { border-color: var(--stat-border); background: var(--inv-soft); }
.stat-card.is-active { border-color: var(--stat-border); }
.stat-card.is-active::after {
  position: absolute;
  content: '';
  inset: auto 0 0;
  height: 3px;
  background: var(--stat-color);
}
.stat-label, .stat-value { display: block; }
.stat-content { min-width: 0; }
.stat-label { color: var(--inv-muted); font-size: 12px; font-weight: 600; }
.stat-value {
  margin-top: 4px;
  font-size: 24px;
  font-weight: 650;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
  color: var(--inv-text);
}
.stat-icon {
  display: grid;
  place-items: center;
  flex: 0 0 40px;
  height: 40px;
  border-radius: 10px;
  background: var(--stat-bg);
  color: var(--stat-color);
}

.table-panel {
  min-width: 0;
  overflow: hidden;
  border: 1px solid var(--inv-border);
  border-radius: 12px;
  background: var(--inv-surface);
  box-shadow: var(--inv-shadow);
}
.filter-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  padding: 11px 14px;
  border-bottom: 1px solid var(--inv-border);
}
.secondary-filter-row { padding-block: 8px; background: var(--inv-soft); }
.store-filter { min-width: 0; max-width: 100%; }
.store-tabs, .status-tabs {
  display: flex;
  align-items: center;
  gap: 2px;
  min-width: 0;
  padding: 2px;
  border: 1px solid var(--inv-border);
  border-radius: 8px;
  background: var(--inv-soft);
}
.store-tabs { overflow-x: auto; scrollbar-width: thin; }
.store-tab, .status-tabs button {
  flex-shrink: 0;
  padding: 5px 8px;
  border: 1px solid transparent;
  border-radius: 5px;
  background: transparent;
  color: var(--inv-muted);
  font: inherit;
  font-size: 12px;
  white-space: nowrap;
  cursor: pointer;
}
.store-tab { max-width: 135px; overflow: hidden; text-overflow: ellipsis; }
.store-tab:hover, .status-tabs button:hover { color: var(--inv-text); }
.store-tab.active, .status-tabs button.active {
  background: var(--inv-surface);
  color: var(--inv-brand);
  border-color: var(--inv-border);
  font-weight: 600;
  box-shadow: 0 1px 2px rgba(16, 34, 56, 0.07);
}
.search-field {
  display: flex;
  align-items: center;
  flex: 1 1 190px;
  min-width: min(166px, 100%);
  max-width: 270px;
  height: 34px;
  gap: 8px;
  padding: 0 8px 0 10px;
  border: 1px solid var(--inv-border-strong);
  border-radius: 7px;
}
.search-icon { flex-shrink: 0; color: var(--inv-muted); pointer-events: none; }
.search-field input {
  flex: 1;
  min-width: 0;
  padding: 0;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--inv-text);
  font: inherit;
  font-size: 13px;
}
.search-field input::placeholder { color: var(--inv-muted); }
.search-field input::-webkit-search-cancel-button { appearance: none; }
.search-field:focus-within { border-color: var(--inv-brand); box-shadow: 0 0 0 2px var(--inv-brand-bg); }
.clear-search {
  display: grid;
  flex: 0 0 23px;
  place-items: center;
  height: 23px;
  padding: 0;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: var(--inv-muted);
  cursor: pointer;
}
.clear-search:hover { background: var(--inv-hover); color: var(--inv-text); }
.filter-field, .status-filter { display: flex; align-items: center; gap: 7px; }
.filter-field > span, .filter-label { color: var(--inv-muted); font-size: 12px; white-space: nowrap; }
.filter-field select, .page-size-select, .jump-input {
  height: 31px;
  padding: 0 8px;
  border: 1px solid var(--inv-border-strong);
  border-radius: 6px;
  background: var(--inv-surface);
  color: var(--inv-text);
  font: inherit;
  font-size: 12px;
}
.filter-field select { max-width: 144px; cursor: pointer; }
.action-buttons { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-inline-start: auto; }
.btn, .page-btn, .btn-jump {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-height: 32px;
  padding: 0 9px;
  border: 1px solid transparent;
  border-radius: 7px;
  font: inherit;
  font-size: 12px;
  font-weight: 550;
  white-space: nowrap;
  cursor: pointer;
}
.btn svg { flex-shrink: 0; }
.btn-secondary, .page-btn, .btn-jump { background: var(--inv-surface); color: var(--inv-muted); border-color: var(--inv-border-strong); }
.btn-secondary:hover:not(:disabled), .page-btn:hover:not(:disabled), .btn-jump:hover {
  background: var(--inv-hover);
  color: var(--inv-text);
}
.btn-primary { color: #fff; background: var(--inv-brand); border-color: var(--inv-brand); }
.btn-primary:hover:not(:disabled) { background: #086248; }
.btn-workflow { color: var(--inv-brand); background: var(--inv-brand-bg); border-color: var(--inv-brand-border); }
.btn-workflow:hover:not(:disabled) { background: #dff2ea; border-color: #76c4a7; }
.btn-danger { color: #a51d3e; background: #fff; border-color: #efbac9; }
.btn-danger:hover:not(:disabled) { background: #fcecf1; }
.icon-button { width: 32px; padding: 0; }
.btn-secondary.is-filtered { color: var(--inv-brand); border-color: var(--inv-brand-border); }
.column-settings { margin-inline-start: auto; }
.column-count, .current-page {
  border-radius: 5px;
  background: var(--inv-brand-bg);
  color: var(--inv-brand);
  font-size: 11px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}
.column-count { padding: 2px 5px; }
.batch-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  max-width: 100%;
}
.selection-count {
  flex: 0 0 6.25em;
  overflow: hidden;
  color: var(--inv-brand);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  text-overflow: ellipsis;
  white-space: nowrap;
}
button:disabled { opacity: 0.55; cursor: not-allowed; }
button:focus-visible, select:focus-visible, .jump-input:focus-visible, .product-link:focus-visible {
  outline: 2px solid var(--inv-brand);
  outline-offset: -2px;
}

.table-container {
  container-type: inline-size;
  width: 100%;
  overflow-x: auto;
  scrollbar-color: var(--inv-border-strong) var(--inv-soft);
}
.inventory-table {
  --inventory-table-min-width: 1580px;
  --inventory-actions-width: 144px;
  --inventory-column-weight: 1502;
  /* Flexible columns share the width after the two fixed columns. */
  --inventory-column-unit: calc((max(var(--inventory-table-min-width), 100cqw) - 40px - var(--inventory-actions-width)) / var(--inventory-column-weight));

  width: 100%;
  min-width: var(--inventory-table-min-width);
  border-collapse: separate;
  border-spacing: 0;
  table-layout: fixed;
  font-size: 13px;
}
.raw-material-mode .inventory-table {
  --inventory-table-min-width: 1490px;
  --inventory-actions-width: 144px;
  --inventory-column-weight: 1436;
}
.inventory-table th, .inventory-table td { padding: 10px 8px; overflow: hidden; text-overflow: ellipsis; }
.inventory-table th {
  border-bottom: 1px solid var(--inv-border);
  background: var(--inv-soft);
  color: var(--inv-muted);
  text-align: left;
  white-space: nowrap;
  font-size: 12px;
  font-weight: 650;
}
.inventory-table th.sortable { cursor: pointer; user-select: none; }
.inventory-table th.sortable:hover { background: var(--inv-hover); color: var(--inv-text); }
.sort-icon { margin-left: 3px; color: var(--inv-muted); font-size: 11px; }
th[aria-sort] .sort-icon { color: var(--inv-brand); }
.inventory-table tbody tr { --inventory-row-bg: var(--inv-surface); }
.inventory-table tbody tr.row-disabled { --inventory-row-bg: #f8fafc; }
.inventory-table tbody tr:hover { --inventory-row-bg: var(--inv-hover); }
.inventory-table tbody tr.row-selected { --inventory-row-bg: var(--inv-brand-bg); }
.inventory-table td {
  border-bottom: 1px solid var(--inv-border);
  background: var(--inventory-row-bg);
  vertical-align: middle;
}
.inventory-table .col-checkbox {
  position: sticky;
  z-index: 2;
  left: 0;
  box-shadow: 4px 0 6px -5px #9caabd;
  text-align: center;
}
.col-checkbox input { width: 15px; height: 15px; vertical-align: middle; accent-color: var(--inv-brand); }
.inventory-table thead .col-checkbox { z-index: 3; }
.col-name, .col-spec, .col-warehouse { overflow-wrap: anywhere; }
.col-status, .col-product-status, .col-code, .col-notes { white-space: nowrap; }
.inventory-table :is(.col-stock, .col-min-stock, .col-max-stock, .col-amount) {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.product-link { color: var(--inv-brand); font-weight: 600; text-decoration: none; }
.product-link:hover { text-decoration: underline; text-underline-offset: 3px; }
.product-detail-trigger { max-width: 100%; padding: 0; overflow: hidden; border: 0; background: transparent; font: inherit; text-align: left; text-overflow: ellipsis; white-space: nowrap; cursor: pointer; }
.store-name {
  display: block;
  margin-top: 3px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--inv-muted);
  font-size: 11px;
}
.category-pill {
  display: inline-block;
  max-width: 100%;
  padding: 2px 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  border: 1px solid var(--inv-border);
  border-radius: 5px;
  background: var(--inv-soft);
  color: var(--inv-muted);
  font-size: 12px;
  vertical-align: middle;
}
.attribute-summary-trigger { display: inline-flex; max-width: 100%; min-width: 0; flex-direction: column; align-items: flex-start; gap: 3px; padding: 0; border: 0; background: transparent; color: var(--inv-brand); font: inherit; line-height: 1.3; text-align: left; vertical-align: middle; cursor: pointer; }
.attribute-summary-label { display: flex; max-width: 100%; min-width: 0; align-items: center; gap: 5px; }
.attribute-summary-name { overflow: hidden; font-weight: 600; text-overflow: ellipsis; white-space: nowrap; }
.attribute-count-badge { flex: 0 0 auto; padding: 2px 5px; border-radius: 5px; background: var(--inv-brand-bg); color: var(--inv-brand); font-size: 10px; font-weight: 600; white-space: nowrap; }
.attribute-summary-price { color: var(--inv-text); font-size: 12px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.inventory-value-trigger, .stock-status-trigger { display: inline-flex; align-items: center; padding: 0; border: 0; background: transparent; color: inherit; font: inherit; cursor: pointer; }
.inventory-value-trigger { border-radius: 5px; }
.stock-status-trigger { max-width: 100%; }
.stock-value { font-weight: 650; padding: 3px 6px; border-radius: 5px; white-space: nowrap; }
.status-badge {
  display: inline-block;
  max-width: 100%;
  padding: 3px 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: middle;
  border-radius: 5px;
  font-size: 12px;
  font-weight: 550;
}
.stock-value.normal-stock, .status-badge.status-success { color: #166846; background: #e7f7ee; }
.stock-value.low-stock, .status-badge.status-warning { color: #955000; background: #fff4dc; }
.stock-value.out-of-stock, .status-badge.status-danger { color: #b42349; background: #fcecf1; }
.stock-value.over-stock, .status-badge.status-info { color: #215e9e; background: #eaf2fd; }
.status-badge.status-disabled { color: var(--inv-muted); background: #eef2f6; }
.attribute-detail-layer {
  --detail-brand: #08765a;
  --detail-brand-bg: #e9f7f1;
  --detail-border: #e1e8ef;
  --detail-text: #172033;
  --detail-muted: #5b6c80;
  position: fixed;
  inset: 0;
  z-index: 2147481000;
  display: grid;
  place-items: center;
  padding: 12px;
  color: var(--detail-text);
  background: rgba(20, 27, 36, 0.38);
  backdrop-filter: blur(2px);
}
.attribute-detail-modal { display: flex; width: min(100%, 880px); max-height: min(88dvh, calc(100dvh - 24px)); flex-direction: column; overflow: hidden; border: 1px solid var(--detail-border); border-radius: 12px; background: #fff; box-shadow: 0 24px 60px -16px #141b243d; }
.attribute-detail-header { display: flex; flex: 0 0 auto; align-items: flex-start; justify-content: space-between; gap: 16px; padding: 18px 20px; border-bottom: 1px solid var(--detail-border); }
.attribute-detail-header h2, .attribute-detail-header p { margin: 0; }
.attribute-detail-header h2 { font-size: 16px; font-weight: 650; }
.attribute-detail-header p { margin-top: 4px; color: var(--detail-muted); font-size: 12px; }
.attribute-detail-close { display: grid; width: 32px; height: 32px; flex: 0 0 auto; place-items: center; border: 0; border-radius: 6px; background: transparent; color: var(--detail-muted); cursor: pointer; }
.attribute-detail-close:hover { background: var(--detail-brand-bg); color: var(--detail-brand); }
.attribute-detail-content { overflow: auto; padding: 8px 20px 18px; }
.attribute-detail-table { width: 100%; min-width: 650px; border-collapse: collapse; font-size: 13px; }
.attribute-detail-table th, .attribute-detail-table td { padding: 11px 10px; border-bottom: 1px solid var(--detail-border); text-align: left; white-space: nowrap; }
.attribute-detail-table th { color: var(--detail-muted); background: #f7f9fc; font-size: 12px; font-weight: 600; }
.attribute-detail-table :is(th, td):nth-child(2), .attribute-detail-table :is(th, td):nth-child(3), .attribute-detail-table :is(th, td):nth-child(4) { text-align: right; font-variant-numeric: tabular-nums; }
.attribute-detail-status { display: inline-block; padding: 3px 6px; border-radius: 5px; font-size: 11px; }
.attribute-detail-status.is-enabled { color: #166846; background: #e7f7ee; }
.attribute-detail-status.is-disabled { color: var(--detail-muted); background: #eef2f6; }
.attribute-detail-empty { padding-block: 26px !important; color: var(--detail-muted); text-align: center !important; }
.table-state {
  display: grid;
  min-height: 156px;
  place-content: center;
  justify-items: center;
  gap: 8px;
  padding: 24px 12px;
  color: var(--inv-muted);
  font-size: 13px;
  text-align: center;
}
.state-icon { color: #8193a8; }
.error-icon { color: #b42349; }
.loading-icon { animation: inventory-spin 0.9s linear infinite; }
@keyframes inventory-spin { to { transform: rotate(360deg); } }

.pagination {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px 14px;
  padding: 10px 14px;
  border-top: 1px solid var(--inv-border);
  color: var(--inv-muted);
  font-size: 12px;
}
.pagination-left, .pagination-right, .page-jump { display: flex; align-items: center; gap: 6px; }
.pagination-left, .pagination-right { flex-wrap: wrap; }
.current-page { padding: 6px 8px; }
.jump-input { width: 48px; text-align: center; }
.page-info strong { color: var(--inv-text); }

@container inventory (max-width: 860px) {
  .stats-cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@container inventory (max-width: 620px) {
  .stats-cards { gap: 8px; }
  .stat-card { min-height: 70px; padding: 10px; gap: 6px; }
  .stat-icon { flex-basis: 32px; height: 32px; }
  .stat-value { font-size: 19px; }
  .filter-row, .pagination { padding-inline: 10px; }
  .store-filter, .search-field { flex-basis: 100%; max-width: 100%; }
  .action-buttons { width: 100%; margin: 0; }
  .filter-field { flex: 1 1 120px; }
  .filter-field select { flex: 1; min-width: 0; }
  .column-settings { margin-inline-start: 0; }
}
@media (prefers-reduced-motion: reduce) {
  button.stat-card, .loading-icon { transition: none; animation: none; }
}
</style>

<style scoped src="@/assets/styles/table-row-actions.css"></style>
