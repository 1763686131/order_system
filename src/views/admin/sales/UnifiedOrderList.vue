<template>
  <div class="unified-order-list-page">
    <Teleport to="body">
      <Transition name="notice">
        <div
          v-if="notice.visible"
          :class="['page-notice', `notice-${notice.type}`]"
          :role="notice.type === 'error' ? 'alert' : 'status'"
          :aria-live="notice.type === 'error' ? 'assertive' : 'polite'"
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="9"></circle>
            <path v-if="notice.type === 'success'" d="m8 12 2.7 2.7L16.5 9"></path>
            <path v-else d="M12 8v5M12 17h.01"></path>
          </svg>
          <span>{{ notice.message }}</span>
        </div>
      </Transition>
    </Teleport>

    <Teleport to="body">
      <Transition name="confirm-modal">
        <div
          v-if="confirmation.visible"
          class="confirm-dialog-overlay"
          @click.self="resolveConfirmation(false)"
          @keydown.esc.prevent="resolveConfirmation(false)"
        >
          <section
            class="confirm-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="confirm-dialog-title"
          >
            <header class="confirm-dialog-header">
              <div class="confirm-dialog-icon" aria-hidden="true">!</div>
              <h3 id="confirm-dialog-title">{{ confirmation.title }}</h3>
            </header>
            <div class="confirm-dialog-body">
              <p>{{ confirmation.message }}</p>
            </div>
            <footer class="confirm-dialog-footer">
              <button
                class="confirm-dialog-cancel"
                type="button"
                @click="resolveConfirmation(false)"
              >
                取消
              </button>
              <button
                ref="confirmButton"
                class="confirm-dialog-submit"
                :class="{ danger: confirmation.danger }"
                type="button"
                @click="resolveConfirmation(true)"
              >
                {{ confirmation.confirmText }}
              </button>
            </footer>
          </section>
        </div>
      </Transition>
    </Teleport>

    <ExportSettingsDialog
      v-if="mode === 'logistics'"
      v-model="logisticsExportDialogVisible"
      scope="logistics"
      settings-url="/logistics-shipments/export-settings"
      :columns="logisticsExportColumns"
      :default-settings="DEFAULT_LOGISTICS_EXPORT_SETTINGS"
      :exporting="logisticsExportBusy"
      title="物流导出设置"
      @export="exportConfiguredLogisticsOrders"
    >
      <template #template-selector="{ templateId, templates, disabled, selectTemplate }">
        <div class="logistics-export-template">
          <label for="logistics-export-template">Excel 模板</label>
          <select
            id="logistics-export-template"
            :value="templateId ?? ''"
            :disabled="disabled"
            @change="selectTemplate($event.target.value)"
          >
            <option value="">系统默认模板</option>
            <option v-for="template in templates" :key="template.id" :value="template.id">
              {{ template.name }} · V{{ template.version }}
            </option>
          </select>
          <small v-if="templates.length">切换模板会载入该模板的字段顺序和显示设置</small>
        </div>
      </template>
      <template #options="{ settings }">
        <div class="logistics-export-options">
          <fieldset class="logistics-export-option">
            <legend>多种物品名称</legend>
            <div class="logistics-export-segments" role="group" aria-label="多种物品名称导出方式">
              <button
                type="button"
                :class="{ active: settings.goodsNameMode === 'all' }"
                :aria-pressed="settings.goodsNameMode === 'all'"
                @click="settings.goodsNameMode = 'all'"
              >全部物品名称</button>
              <button
                type="button"
                :class="{ active: settings.goodsNameMode === 'first' }"
                :aria-pressed="settings.goodsNameMode === 'first'"
                @click="settings.goodsNameMode = 'first'"
              >仅首个物品名称</button>
            </div>
          </fieldset>

          <fieldset class="logistics-export-option">
            <legend>收货地址导出长度</legend>
            <div class="logistics-export-segments" role="group" aria-label="收货地址导出长度">
              <button
                type="button"
                :class="{ active: settings.addressLength === 6 }"
                :aria-pressed="settings.addressLength === 6"
                @click="settings.addressLength = 6"
              >前 6 个字符</button>
              <button
                type="button"
                :class="{ active: settings.addressLength === 'all' }"
                :aria-pressed="settings.addressLength === 'all'"
                @click="settings.addressLength = 'all'"
              >完整地址</button>
            </div>
          </fieldset>
        </div>
      </template>

    </ExportSettingsDialog>
    <ExportSettingsDialog
      v-else-if="mode === 'finance'"
      v-model="salesExportDialogVisible"
      scope="sales-orders"
      :columns="salesExportColumns"
      :default-settings="defaultSalesExportSettings"
      :exporting="salesExportBusy"
      title="销售订单导出字段设置"
      @export="exportSalesOrders"
    >
      <template #template-selector="{ templateId, templates, disabled, selectTemplate }">
        <div class="logistics-export-template">
          <label for="sales-order-export-template">Excel 模板</label>
          <select
            id="sales-order-export-template"
            :value="templateId ?? ''"
            :disabled="disabled"
            @change="selectTemplate($event.target.value)"
          >
            <option value="">系统默认格式</option>
            <option v-for="template in templates" :key="template.id" :value="template.id">
              {{ template.name }} · V{{ template.version }}
            </option>
          </select>
          <small v-if="templates.length">仅使用已发布模板，订单数据仍来自当前筛选结果</small>
        </div>
      </template>
    </ExportSettingsDialog>

    <MobileOrderCreateWizard
      v-if="mobileCreateWizardOpen"
      :stores="stores"
      :warehouses="warehouses"
      @ready="startMobileOrderDraft"
      @cancel="mobileCreateWizardOpen = false"
    />

    <!-- 顶部业务线页头：左侧门店 Tab + 右侧全局操作 -->
    <div
      v-if="showStoreSelector || mode !== 'finance' || canExportSalesOrders || canCreateSalesOrders || canDeleteSalesOrders"
      class="order-page-topbar"
    >
      <div
        v-if="showStoreSelector"
        class="material-type-slider"
        role="tablist"
        aria-label="门店分类筛选"
      >
        <button
          :class="['slider-tab', { active: filters.category === '' }]"
          type="button"
          @click="filters.category = ''"
        >
          <span>全部订单</span>
          <span class="tab-count">{{ getCategoryCount('') }}</span>
        </button>
        <button
          v-for="store in stores"
          :key="store.id"
          :class="['slider-tab', { active: filters.category === store.name + '订单' }]"
          type="button"
          @click="filters.category = store.name + '订单'"
        >
          <span>{{ store.name }}订单</span>
          <span class="tab-count">{{ getCategoryCount(store.name + '订单') }}</span>
        </button>
      </div>

      <div class="topbar-actions">
        <Teleport :to="pinnedOrderActions" :disabled="!searchPanelPinned">
          <button
            v-if="canDeleteSalesOrders && (mode === 'finance' || selectedOrders.length > 0)"
            class="button button-delete"
            :class="{ 'has-selection': selectedOrders.length > 0, 'mobile-selection-action': true }"
            type="button"
            :disabled="loading || batchDeleting || selectedOrders.length === 0"
            @click="handleBatchDelete"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24">
              <path d="M3 6h18"></path>
              <path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"></path>
              <path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"></path>
              <path d="M10 11v6"></path>
              <path d="M14 11v6"></path>
            </svg>
            批量删除（{{ selectedOrders.length }}）
          </button>

          <button
            v-if="mode !== 'finance' || canExportSalesOrders"
            class="button button-export mobile-overflow-action"
            type="button"
            title="导出Excel"
            :disabled="loading"
            @click="handleExport"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
              <polyline points="7 10 12 15 17 10"></polyline>
              <line x1="12" y1="15" x2="12" y2="3"></line>
            </svg>
            导出 Excel
          </button>

          <button
            v-if="canCreateListRecord"
            class="button button-primary create-button mobile-overflow-action"
            type="button"
            :data-tutorial-target="mode === 'finance' ? 'sales-add' : undefined"
            @click="handleAdd"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24">
              <path d="M12 5v14"></path>
              <path d="M5 12h14"></path>
            </svg>
            {{ addButtonText }}
          </button>
        </Teleport>
      </div>
    </div>

    <!-- 订单记录面板 -->
    <section class="records-panel">
      <header class="records-toolbar">
        <div class="toolbar-filters">
          <!-- 手机端多选入口 -->
          <div v-if="mode !== 'finance' || canDeleteSalesOrders" class="mobile-select-bar">
            <button
              v-if="mobileSelecting && canDeleteSalesOrders && (mode === 'finance' || selectedOrders.length > 0)"
              class="mobile-batch-delete"
              type="button"
              :disabled="loading || batchDeleting || selectedOrders.length === 0"
              @click="handleBatchDelete"
            >
              {{ mode === 'logistics' ? '批量删除' : '删除' }}{{ selectedOrders.length ? `（${selectedOrders.length}）` : '' }}
            </button>
            <button
              class="mobile-select-toggle"
              type="button"
              :aria-pressed="mobileSelecting"
              @click="toggleMobileSelecting"
            >
              {{ mobileSelecting ? '完成' : '选择' }}
            </button>
          </div>

          <!-- 状态筛选滑块 -->
          <div class="status-filter-slider" role="tablist" aria-label="订单状态筛选">
            <button
              :class="['slider-tab', { active: filters.status === '' }]"
              type="button"
              @click="filters.status = ''"
            >
              全部
              <span class="count-badge">{{ getStatusCount('') }}</span>
            </button>
            <button
              v-if="mode === 'finance'"
              :class="['slider-tab', { active: filters.status === 'pending' }]"
              type="button"
              @click="filters.status = 'pending'"
            >
              未完成
              <span class="count-badge">{{ getStatusCount('pending') }}</span>
            </button>
            <button
              v-if="mode === 'finance'"
              :class="['slider-tab', { active: filters.status === 'completed' }]"
              type="button"
              @click="filters.status = 'completed'"
            >
              已完成
              <span class="count-badge">{{ getStatusCount('completed') }}</span>
            </button>
            <button
              :class="['slider-tab', { active: filters.status === 'shipped' }]"
              type="button"
              @click="filters.status = 'shipped'"
            >
              已发货
              <span class="count-badge">{{ getStatusCount('shipped') }}</span>
            </button>
          </div>

          <!-- 选中提示 -->
          <div v-if="selectedOrders.length > 0" class="selection-count">
            已选中 <strong>{{ selectedOrders.length }}</strong> 项
          </div>
        </div>

        <!-- 一体化内联筛选条（保留移动端折叠与 sticky ref） -->
        <div
          ref="searchPanelShell"
          class="search-panel-shell"
          :class="{ 'is-pinned': searchPanelPinned }"
          :style="[searchPanelPlaceholderStyle, searchPanelPinned ? { width: pinnedSearchWidth } : null]"
        >
          <div ref="searchPanelContent" class="search-panel-content" :style="searchPanelContentStyle">
            <section
              id="order-search-panel"
              class="search-panel"
              aria-label="订单筛选"
              :class="{ 'is-mobile-collapsed': !mobileSearchExpanded }"
            >
              <form
                class="search-grid"
                :class="{ 'is-logistics': mode === 'logistics' }"
                @submit.prevent="handleFilter"
              >
                <button type="submit" hidden>查询</button>
                <label class="field-group keyword-field">
                  <span class="field-label">关键词搜索</span>
                  <span class="input-with-icon">
                    <svg aria-hidden="true" viewBox="0 0 24 24">
                      <circle cx="11" cy="11" r="7"></circle>
                      <path d="m20 20-3.7-3.7"></path>
                    </svg>
                    <input
                      v-model="filters.keyword"
                      type="search"
                      :placeholder="searchPlaceholder"
                    />
                  </span>
                </label>

                <div class="field-group date-field">
                  <span class="field-label">订单日期</span>
                  <div class="date-range">
                    <input
                      v-model="filters.startDate"
                      type="date"
                      aria-label="开始日期"
                      :max="filters.endDate || undefined"
                    />
                    <span aria-hidden="true">~</span>
                    <input
                      v-model="filters.endDate"
                      type="date"
                      aria-label="结束日期"
                      :min="filters.startDate || undefined"
                    />
                  </div>
                </div>

                <div v-if="mode === 'logistics'" class="field-group shipping-method-filter">
                  <span class="field-label">发货方式</span>
                  <div class="multi-select-wrapper" @click.stop>
                    <div class="multi-select-trigger" @click="shippingDropdownOpen = !shippingDropdownOpen">
                      <span class="selected-text">{{ selectedShippingMethodText }}</span>
                      <svg class="dropdown-icon" :class="{ open: shippingDropdownOpen }" viewBox="0 0 24 24">
                        <path d="m6 9 6 6 6-6"></path>
                      </svg>
                    </div>
                    <div v-if="shippingDropdownOpen" class="multi-select-dropdown">
                      <label
                        v-for="method in shippingMethods"
                        :key="method"
                        class="dropdown-option"
                        @click.stop
                      >
                        <input
                          type="checkbox"
                          :checked="filters.shippingMethods.includes(method)"
                          @change="toggleShippingMethod(method)"
                        />
                        <span>{{ method }}</span>
                      </label>
                    </div>
                  </div>
                </div>

                <div class="search-icon-actions">
                  <button
                    class="icon-button reset-button"
                    type="button"
                    title="重置筛选"
                    aria-label="重置筛选"
                    @click="handleReset"
                  >
                    <svg aria-hidden="true" viewBox="0 0 24 24">
                      <path d="M3 12a9 9 0 1 0 3-6.7"></path>
                      <path d="M3 4v6h6"></path>
                    </svg>
                    <span>重置</span>
                  </button>
                  <button
                    class="icon-button refresh-button"
                    type="button"
                    title="刷新列表"
                    aria-label="刷新列表"
                    :disabled="loading"
                    @click="fetchOrdersData"
                  >
                    <svg :class="{ spinning: loading }" aria-hidden="true" viewBox="0 0 24 24">
                      <path d="M20 11a8.1 8.1 0 0 0-14.9-4L3 10"></path>
                      <path d="M3 4v6h6"></path>
                      <path d="M4 13a8.1 8.1 0 0 0 14.9 4L21 14"></path>
                      <path d="M15 14h6v6"></path>
                    </svg>
                    <span>刷新</span>
                  </button>
                </div>
              </form>
              <div v-show="searchPanelPinned" ref="pinnedOrderActions" class="pinned-order-actions"></div>
            </section>
          </div>
        </div>
      </header>

      <div class="table-scroll">
        <table
          v-table-layout="{ storageKey: `sales-${mode}-list`, minWidth: 64, resizeMode: 'fit' }"
          class="records-table"
        >
          <colgroup>
            <col
              v-for="column in orderedColumns"
              :key="column.key"
              :data-column-key="column.key"
              :data-column-fixed="column.fixed"
              :style="{ width: `${column.width}px` }"
            />
          </colgroup>
          <thead>
            <tr>
              <th
                v-for="column in orderedColumns"
                :key="column.key"
                :class="column.headerClass"
                :data-column-key="column.key"
                :data-column-fixed="column.fixed"
                :data-min-width="column.minWidth"
                :data-resizable="column.resizable === false ? 'false' : undefined"
                :aria-sort="column.key === 'date' ? (sortOrder === 'desc' ? 'descending' : 'ascending') : undefined"
              >
                <input
                  v-if="column.key === 'selection'"
                  type="checkbox"
                  :checked="isAllSelected"
                  :indeterminate="isPagePartiallySelected"
                  @change="toggleSelectAll"
                />
                <button
                  v-else-if="column.key === 'date'"
                  class="date-sort-button"
                  type="button"
                  :title="sortOrder === 'desc' ? '切换为从远到近' : '切换为从近到远'"
                  @click="toggleSort"
                >
                  日期
                  <span class="date-sort-indicator" aria-hidden="true">
                    <Triangle class="date-sort-arrow" :class="{ active: sortOrder === 'asc' }" />
                    <Triangle
                      class="date-sort-arrow date-sort-arrow-desc"
                      :class="{ active: sortOrder === 'desc' }"
                    />
                  </span>
                </button>
                <template v-else>{{ column.label }}</template>
              </th>
            </tr>
          </thead>
          <tbody>
            <template v-if="loading">
              <tr v-for="index in 5" :key="`loading-${index}`" class="skeleton-row">
                <td v-for="cell in columnCount" :key="cell"><span></span></td>
              </tr>
            </template>
            <tr v-else-if="pagedRecords.length === 0">
              <td :colspan="columnCount" class="empty-cell">
                <div class="empty-mark" aria-hidden="true">
                  <svg viewBox="0 0 24 24">
                    <path d="M4 6h16v14H4z"></path>
                    <path d="M8 3h8v3H8z"></path>
                    <path d="M8 11h8M8 15h5"></path>
                  </svg>
                </div>
                <strong>{{ emptyMessage }}</strong>
                <span>调整筛选条件后重新查询</span>
              </td>
            </tr>
            <tr
              v-for="order in paginatedOrders"
              v-else
              :key="order.id"
              class="record-row"
              :class="{ selected: isSelected(order.id) }"
              :style="getOrderStoreStyle(order)"
              tabindex="0"
              @click="openOrderDetail(order)"
              @keydown.enter.self.prevent="openOrderDetail(order)"
            >
              <template v-for="column in orderedColumns" :key="column.key">
                <td
                  v-if="column.key === 'selection'"
                  class="col-checkbox"
                  @click.stop
                >
                  <input
                    type="checkbox"
                    :checked="isSelected(order.id)"
                    :title="isSalesOrderLocked(order) ? '已审核单据可勾选，删除前请先反审核' : '选择订单'"
                    @change="toggleSelect(order.id)"
                  />
                </td>
                <td v-else-if="column.key === 'order-number'">
                  <button class="document-link" type="button" @click.stop="openOrderDetail(order)">
                    {{ order.order_number || order.id }}
                    <svg aria-hidden="true" viewBox="0 0 24 24">
                      <path d="m9 18 6-6-6-6"></path>
                    </svg>
                  </button>
                </td>
                <td v-else-if="column.key === 'date'" class="date-cell">{{ formatDate(order) }}</td>
                <td v-else-if="column.key === 'customer'" class="customer-cell" :title="getOrderPartyName(order) || '-'">
                  {{ getOrderPartyName(order) || '-' }}
                </td>
                <td v-else-if="column.key === 'contact-person'" class="party-cell" :title="getContactPerson(order)">
                  <span class="recipient-inline">
                    <span class="recipient-name">{{ getContactPerson(order) }}</span>
                    <button
                      class="recipient-copy"
                      type="button"
                      title="复制收货信息"
                      aria-label="复制收货人姓名、电话和地址"
                      @click.stop="copyRecipientInfo(order)"
                    >
                      <Copy :size="14" aria-hidden="true" />
                    </button>
                  </span>
                </td>
                <td v-else-if="column.key === 'phone'" class="phone-cell">{{ getContactPhone(order) }}</td>
                <td v-else-if="column.key === 'address'" class="address-cell" :title="getContactAddress(order)">
                  {{ getContactAddress(order).substring(0, 15) }}{{ getContactAddress(order).length > 15 ? '...' : '' }}
                </td>
                <td v-else-if="column.key === 'goods'" class="material-cell">
                  <div class="goods-summary">
                    <strong
                      class="goods-summary-name"
                      tabindex="0"
                      :aria-describedby="goodsPreview?.order.id === order.id ? goodsPreviewId : undefined"
                      @mouseenter="openGoodsPreview(order, $event)"
                      @mouseleave="closeGoodsPreview"
                      @focus="openGoodsPreview(order, $event)"
                      @blur="closeGoodsPreview"
                      @keydown.esc.stop="closeGoodsPreview"
                    >
                      {{ getGoodsDisplay(order).substring(0, 12) }}{{ getGoodsDisplay(order).length > 12 ? '...' : '' }}
                    </strong>
                    <span v-if="getGoodsCount(order) > 1" class="goods-count-badge">
                      商品+{{ getGoodsCount(order) }}
                    </span>
                  </div>
                </td>

                <td v-else-if="column.key === 'receivable'" :class="['number-column', 'numeric', getAmountCellClass('receivable', order)]">
                  {{ withThousands(getShouldReceive(order)) }}
                </td>
                <td v-else-if="column.key === 'received'" :class="['number-column', 'numeric', getAmountCellClass('received', order)]">
                  {{ withThousands(getCurrentPayment(order)) }}
                </td>
                <td v-else-if="column.key === 'outstanding'" :class="['number-column', 'numeric', getAmountCellClass('outstanding', order)]">
                  {{ withThousands(getCurrentDebt(order)) }}
                </td>

                <td v-else-if="column.key === 'weight'" class="weight-cell">{{ getTotalWeight(order) }}</td>
                <td v-else-if="column.key === 'shipping-method'">
                  <span
                    :class="['shipping-tag', 'clickable', { 'can-edit': hasLogistics(order) }]"
                    @click.stop="handleShippingTagClick(order)"
                  >
                    {{ getShippingMethodText(order) }}
                  </span>
                </td>
                <td v-else-if="column.key === 'tracking-number'" class="tracking-cell">
                  <span
                    v-if="getTrackingLines(order).length"
                    class="tracking-number clickable"
                    @click.stop="copyLogisticsNo(order)"
                  >
                    <template v-for="(part, index) in getTrackingLines(order)" :key="index">
                      <br v-if="index > 0" />{{ part }}
                    </template>
                  </span>
                  <span v-else>-</span>
                </td>
                <td v-else-if="column.key === 'receipt'">
                  <span
                    v-if="hasReceipt(order)"
                    class="receipt-status has-receipt clickable"
                    @click.stop="handleReceiptClick(order)"
                  >
                    回单
                  </span>
                </td>

                <td v-else-if="column.key === 'status'">
                  <span :class="['status-tag', getStatusClass(order)]">
                    <i aria-hidden="true"></i>
                    {{ getStatusText(order) }}
                  </span>
                </td>
                <td v-else-if="column.key === 'freight'" class="number-column money-value">
                  <span v-if="getFreightTotal(order) > 0" class="freight-amount" @click.stop="showFreightDetail(order)">
                    ¥{{ getFreightTotal(order).toFixed(2) }}
                  </span>
                  <span v-else>-</span>
                </td>
                <td v-else-if="column.key === 'remark'" class="remark-cell">
                  {{ order.remark && order.remark.length > 4 ? order.remark.substring(0, 4) + '...' : (order.remark || '-') }}
                </td>
                <td v-else-if="column.key === 'actions'" class="table-action-column" @click.stop>
                  <div class="table-row-actions">
                    <button
                      v-if="mode === 'finance' && canCreateSalesOrders && isNewOrder(order)"
                      class="table-action-button"
                      type="button"
                      title="复制为新订单"
                      @click="handleCopySalesOrder(order)"
                    >
                      <Copy :size="15" aria-hidden="true" />
                    </button>
                    <button
                      v-if="mode === 'logistics'"
                      class="table-action-button"
                      type="button"
                      title="物流信息"
                      @click="handleCopyOrderInfo(order)"
                    >
                      <Copy :size="15" aria-hidden="true" />
                    </button>
                    <button
                      v-if="canPrintSalesOrders && !order.shipmentId"
                      class="table-action-button"
                      type="button"
                      title="打印订单"
                      @click="handlePrintOrder(order)"
                    >
                      <Printer :size="15" aria-hidden="true" />
                    </button>
                    <button
                      v-if="hasRowMenuActions(order)"
                      class="table-action-button row-menu-trigger"
                      type="button"
                      title="更多操作"
                      :aria-label="`订单 ${order.order_number || order.id} 更多操作`"
                      aria-haspopup="menu"
                      :aria-expanded="openActionMenuOrderId === order.id"
                      @click="toggleActionMenu(order, $event)"
                    >
                      <EllipsisVertical :size="15" aria-hidden="true" />
                    </button>
                  </div>
                </td>
              </template>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="mobile-order-list">
        <div v-if="loading && !mobileOrderDraft" class="mobile-order-loading" aria-hidden="true">
          <div v-for="index in 5" :key="`mobile-loading-${index}`" class="mobile-order-skeleton">
            <span></span>
            <span></span>
            <span></span>
          </div>
        </div>

        <div v-else-if="mobileCardOrders.length === 0" class="mobile-order-empty">
          <div class="empty-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <path d="M4 6h16v14H4z"></path>
              <path d="M8 3h8v3H8z"></path>
              <path d="M8 11h8M8 15h5"></path>
            </svg>
          </div>
          <strong>{{ emptyMessage }}</strong>
          <span>调整筛选条件后重新查询</span>
        </div>

        <article
          v-for="order in mobileCardOrders"
          v-else
          :key="order.id"
          class="mobile-order-card"
          :class="{ selected: isSelected(order.id), expanded: isMobileOrderExpanded(order.id), 'is-new-draft': isMobileOrderDraft(order.id) }"
          :style="getOrderStoreStyle(order)"
        >
          <MobileOrderEditor
            v-slot="editor"
            :order="order"
            :creating="isMobileOrderDraft(order.id)"
            :editing="isMobileOrderEditing(order.id)"
            :products="products"
            :warehouses="isMobileOrderDraft(order.id) ? filterAccessibleOptions(warehouses, userStore, 'warehouse') : warehouses"
            @saved="handleMobileOrderSaved($event, order.id)"
            @cancel="stopMobileOrderEditing(order.id)"
          >
          <form
            :class="{ 'mobile-order-editor': isMobileOrderEditing(order.id) }"
            :data-order-editor-id="isMobileOrderEditing(order.id) ? order.id : undefined"
            :aria-label="isMobileOrderDraft(order.id) ? '新增订单草稿' : isMobileOrderEditing(order.id) ? '修改订单' : undefined"
            :aria-busy="editor.saving"
            @submit.prevent="editor.save()"
          >
          <div class="mobile-order-strip">
            <span v-if="isMobileOrderDraft(order.id)" class="mobile-order-draft-icon"><FileText aria-hidden="true" /></span>
            <label
              v-else-if="(mode !== 'finance' || canDeleteSalesOrders) && mobileSelecting"
              class="mobile-order-select"
            >
              <input
                type="checkbox"
                :checked="isSelected(order.id)"
                :aria-label="`选择订单 ${order.order_number || order.id}`"
                :title="isSalesOrderLocked(order) ? '已审核单据可勾选，删除前请先反审核' : '选择订单'"
                @change="toggleSelect(order.id)"
              />
            </label>
            <button
              class="mobile-order-toggle"
              type="button"
              :aria-expanded="isMobileOrderExpanded(order.id)"
              :aria-controls="`mobile-order-body-${order.id}`"
              :disabled="isMobileOrderEditing(order.id)"
              @click="toggleMobileOrder(order.id)"
            >
              <span class="mobile-order-strip-text">
                <span class="mobile-order-strip-line">
                  <strong class="mobile-order-customer">{{ getOrderPartyName(order) || '-' }}</strong>
                  <strong v-if="order.shipmentId" class="mobile-order-total">费用 ¥{{ formatMobileMoney(getFreightTotal(order)) }}</strong>
                  <strong v-else class="mobile-order-total">{{ withThousands(getShouldReceive(editor.order)) }}</strong>
                </span>
                <span class="mobile-order-strip-line mobile-order-strip-meta">
                  <span class="mobile-order-date">{{ formatDate(order) }}</span>
                  <span class="mobile-order-no">{{ isMobileOrderDraft(order.id) ? editor.form.orderNumber || '新建订单' : order.order_number || order.id }}</span>
                  <span :class="['status-tag', 'mobile-order-status', getStatusClass(order)]">
                    <i aria-hidden="true"></i>
                    {{ isMobileOrderDraft(order.id) ? '待提交' : getStatusText(order) }}
                  </span>
                </span>
              </span>
              <ChevronDown class="mobile-order-chevron" aria-hidden="true" />
            </button>
          </div>

          <div
            v-if="isMobileOrderExpanded(order.id)"
            :id="`mobile-order-body-${order.id}`"
            class="mobile-order-body"
          >
            <div v-if="isMobileOrderDraft(order.id)" class="mobile-order-draft-context">
              <span>{{ getStoreName(order) }}</span>
              <span>{{ getWarehouseName(order.warehouse_id) }}</span>
            </div>
            <label v-if="isMobileOrderDraft(order.id)" class="mobile-order-field mobile-order-draft-number">
              <span>单据编号</span>
              <input v-model.trim="editor.form.orderNumber" :ref="editor.setNumberInput" class="mobile-order-inline-input" type="text" placeholder="保存时自动生成" :disabled="editor.saving" :aria-invalid="Boolean(editor.numberError)" @input="editor.onNumberInput" />
              <span v-if="editor.numberError" class="mobile-order-save-error" role="alert">{{ editor.numberError }}</span>
            </label>
            <div class="mobile-order-contact-row" :data-tutorial-target="isMobileOrderDraft(order.id) ? 'mobile-order-contact' : undefined">
              <div class="mobile-order-field">
                <span>收货人</span>
                <input
                  v-if="isMobileOrderEditing(order.id)"
                  v-model.trim="editor.form.contactPerson"
                  class="mobile-order-inline-input"
                  aria-label="收货人"
                  :disabled="editor.saving"
                  required
                />
                <div v-else class="recipient-inline">
                  <strong class="recipient-name">{{ getContactPerson(order) }}</strong>
                  <button
                    class="recipient-copy"
                    type="button"
                    title="复制收货信息"
                    aria-label="复制收货人姓名、电话和地址"
                    @click.stop="copyRecipientInfo(order)"
                  >
                    <Copy :size="14" aria-hidden="true" />
                  </button>
                </div>
              </div>
              <div class="mobile-order-field">
                <span>收货电话</span>
                <input
                  v-if="isMobileOrderEditing(order.id)"
                  v-model.trim="editor.form.contactPhone"
                  class="mobile-order-inline-input"
                  aria-label="收货电话"
                  type="tel"
                  :disabled="editor.saving"
                  required
                />
                <a
                  v-else-if="getMobilePhoneHref(order)"
                  class="mobile-order-phone"
                  :href="getMobilePhoneHref(order)"
                >{{ getContactPhone(order) }}</a>
                <strong v-else>{{ getContactPhone(order) }}</strong>
              </div>
              <div class="mobile-order-field mobile-order-address-field">
                <span>{{ order.shipmentId ? '收货地址' : '客户地址' }}</span>
                <textarea
                  v-if="isMobileOrderEditing(order.id)"
                  v-model.trim="editor.form.contactAddress"
                  class="mobile-order-inline-input"
                  aria-label="客户地址"
                  rows="2"
                  :disabled="editor.saving"
                ></textarea>
                <strong v-else>{{ getContactAddress(order) }}</strong>
              </div>
              <div v-if="order.shipmentId" class="mobile-order-field mobile-order-address-field">
                <span>发货地址</span>
                <strong>{{ order.sender_address }}</strong>
              </div>
            </div>

            <section v-if="order.shipmentId" class="mobile-order-products" aria-label="物品信息">
              <div class="mobile-order-products-head"><span>物品信息</span></div>
              <p class="shipment-goods-text">{{ order.goods_description }}</p>
            </section>
            <section v-else class="mobile-order-products" aria-label="商品明细">
              <div class="mobile-order-products-head">
                <span>商品明细 · 共 {{ editor.order.order_goods?.length ?? getMobileGoodsItems(order).length }} 项</span>
                <span v-if="hasMobileTax(order)" class="mobile-order-tax-tag">含税价</span>
                <button
                  v-if="isMobileOrderEditing(order.id)"
                  class="mobile-order-add-product"
                  type="button"
                  :disabled="editor.saving || !editor.unitsReady"
                  :data-tutorial-target="isMobileOrderDraft(order.id) ? 'mobile-order-add-item' : undefined"
                  @click="editor.addItem()"
                ><Plus aria-hidden="true" />新增商品</button>
              </div>
              <div
                v-for="(item, index) in editor.order.order_goods?.length || isMobileOrderDraft(order.id) ? editor.order.order_goods : getMobileGoodsItems(order)"
                :key="`${order.id}-mobile-item-${index}`"
                class="mobile-order-product"
                :data-tutorial-target="isMobileOrderDraft(order.id) && index === 0 ? 'mobile-order-item-added' : undefined"
                :class="{ 'is-editing': isMobileOrderEditing(order.id) }"
              >
                <strong class="mobile-order-product-name">{{ getGoodsItemName(item) }}</strong>
                <strong class="mobile-order-product-amount">¥{{ getMobileGoodsAmount(editor.order, item) }}</strong>
                <span class="mobile-order-product-spec">{{ getGoodsItemSpec(item) }} · 属性：{{ getGoodsItemVariant(item) }}</span>
                <span class="mobile-order-product-calc">
                  {{ item.quantity ?? '-' }}{{ item.unit || '' }} × ¥{{ formatMobileMoney(getMobileGoodsPrice(editor.order, item)) }}
                </span>
                <div v-if="isMobileOrderEditing(order.id)" class="mobile-order-product-actions">
                  <button class="mobile-order-edit-item" type="button" :aria-label="`修改第${index + 1}项商品`" title="修改商品" :disabled="editor.saving" @click="editor.editItem(index)"><Pencil aria-hidden="true" /></button>
                  <button class="mobile-order-delete-item" type="button" :aria-label="`删除第${index + 1}项商品`" title="删除商品" :disabled="editor.saving || (!isMobileOrderDraft(order.id) && editor.form.items.length === 1)" @click="handleMobileRemoveItem(order, editor, index)"><Trash2 aria-hidden="true" /></button>
                </div>
              </div>
              <p v-if="isMobileOrderDraft(order.id) && !editor.form.items.length" class="mobile-order-draft-empty">暂无商品</p>
            </section>

            <div v-if="!order.shipmentId" class="mobile-order-summary" :class="{ 'is-finance': mode === 'finance' }">
              <div class="mobile-order-field mobile-order-money">
                <span>应收金额</span>
                <input
                  v-if="isMobileOrderEditing(order.id)"
                  :value="editor.order.should_receive"
                  class="mobile-order-inline-input"
                  aria-label="应收金额"
                  type="number"
                  min="0"
                  step="0.01"
                  inputmode="decimal"
                  :disabled="editor.saving"
                  @input="editor.changeReceivable($event.target.value)"
                />
                <strong v-else>{{ withThousands(getShouldReceive(order)) }}</strong>
              </div>
              <div v-if="mode === 'finance'" class="mobile-order-field mobile-order-money">
                <span>已收金额</span>
                <input
                  v-if="isMobileOrderEditing(order.id)"
                  v-model.number="editor.form.currentPayment"
                  class="mobile-order-inline-input"
                  aria-label="已收金额"
                  type="number"
                  min="0"
                  step="0.01"
                  inputmode="decimal"
                  :disabled="editor.saving"
                />
                <strong v-else>{{ withThousands(getCurrentPayment(order)) }}</strong>
              </div>
              <div class="mobile-order-field mobile-order-money">
                <span>未收金额</span>
                <strong>{{ withThousands(getCurrentDebt(editor.order)) }}</strong>
              </div>
            </div>

            <div v-if="mode === 'logistics'" class="mobile-order-logistics">
              <div v-if="!order.shipmentId" class="mobile-order-field">
                <span>重量</span>
                <strong>{{ getTotalWeight(order) }}</strong>
              </div>
              <div class="mobile-order-field">
                <span>发货方式</span>
                <button
                  :class="['shipping-tag', 'mobile-order-shipping', { 'can-edit': hasLogistics(order) }]"
                  type="button"
                  @click="handleShippingTagClick(order)"
                >{{ getShippingMethodText(order) }}</button>
              </div>
              <div class="mobile-order-field">
                <span>运费</span>
                <button
                  v-if="getFreightTotal(order) > 0"
                  class="mobile-order-link"
                  type="button"
                  @click="showFreightDetail(order)"
                >¥{{ getFreightTotal(order).toFixed(2) }}</button>
                <strong v-else>-</strong>
              </div>
              <div class="mobile-order-field mobile-order-tracking-field">
                <span>物流单号</span>
                <button
                  v-if="order.logistics_no"
                  class="mobile-order-tracking"
                  type="button"
                  title="点击复制单号"
                  @click="copyLogisticsNo(order)"
                >
                  <span v-for="(part, partIndex) in getTrackingLines(order)" :key="partIndex">{{ part }}</span>
                </button>
                <strong v-else>-</strong>
              </div>
              <div v-if="hasReceipt(order)" class="mobile-order-field">
                <span>回单</span>
                <button
                  class="receipt-status has-receipt mobile-order-receipt"
                  type="button"
                  @click="handleReceiptClick(order)"
                >查看回单</button>
              </div>
            </div>

            <div v-if="order.remark || isMobileOrderEditing(order.id)" class="mobile-order-remark">
              <span>备注</span>
              <textarea
                v-if="isMobileOrderEditing(order.id)"
                v-model="editor.form.orderRemark"
                class="mobile-order-inline-input"
                aria-label="订单备注"
                rows="1"
                :disabled="editor.saving"
              ></textarea>
              <template v-else>{{ order.remark }}</template>
            </div>

            <label v-if="isMobileOrderEditing(order.id) && editor.needsStockReview" class="mobile-stock-review">
              <input type="checkbox" :checked="editor.stockConfirmed" :disabled="editor.saving" @change="editor.setStockConfirmed($event.target.checked)" />
              <span>旧单待核对。确认商品、仓库和数量后勾选，保存时建立预占。</span>
            </label>
            <p v-if="isMobileOrderEditing(order.id) && editor.error" class="mobile-order-save-error" role="alert">{{ editor.error }}</p>
            <footer v-if="isMobileOrderEditing(order.id)" class="mobile-order-actions">
              <button class="mobile-order-action cancel-button" type="button" :disabled="editor.saving" @click="editor.cancel()">取消</button>
              <button class="mobile-order-action mobile-order-save-button save-button" type="submit" :disabled="editor.saving" :data-tutorial-target="isMobileOrderDraft(order.id) ? 'mobile-order-submit' : undefined"><Check aria-hidden="true" />{{ editor.saving ? '保存中...' : isMobileOrderDraft(order.id) ? '完成提交' : '修改完成' }}</button>
            </footer>
            <footer v-else class="mobile-order-actions">
              <button
                v-if="mode === 'finance' && order.status === 'pending'"
                class="mobile-order-action button-force-complete"
                type="button"
                :disabled="orderActionLoading !== '' || !canCompleteSalesOrders"
                :title="canCompleteSalesOrders ? '将订单状态设为已完成' : '没有完成订单的权限'"
                @click="handleForceComplete(order)"
              >
                <Check aria-hidden="true" />
                {{ orderActionLoading === 'force-complete' ? '处理中...' : '完成' }}
              </button>
              <div
                v-else-if="mode === 'finance' && order.status === 'shipped' && !isOrderAudited(order) && mobileAuditOrderId === order.id && canAuditOrder(order)"
                class="audit-slide-row mobile-audit-slide-row"
              >
                <div
                  class="audit-slide-track mobile-audit-slide-track"
                  :class="{ loading: orderActionLoading === 'audit' }"
                  :style="{ '--audit-slide-progress': mobileAuditSlideValue }"
                >
                  <div class="audit-slide-progress" aria-hidden="true"></div>
                  <span class="audit-slide-label">
                    {{ orderActionLoading === 'audit' ? '审核中...' : '滑动以审核' }}
                  </span>
                  <input
                    class="audit-slide-input mobile-audit-slider-input"
                    type="range"
                    min="0"
                    max="100"
                    step="1"
                    aria-label="向右滑动确认审核"
                    :aria-valuetext="`${mobileAuditSlideValue}%`"
                    :value="mobileAuditSlideValue"
                    :disabled="orderActionLoading !== ''"
                    @input="mobileAuditSlideValue = Number($event.target.value)"
                    @change="handleMobileAuditSlideRelease(order)"
                    @keydown.esc.prevent="closeMobileAuditSlider"
                  />
                </div>
                <button
                  class="audit-slide-cancel"
                  type="button"
                  title="取消审核"
                  aria-label="取消审核"
                  :disabled="orderActionLoading !== ''"
                  @click="closeMobileAuditSlider"
                >
                  <X aria-hidden="true" />
                </button>
              </div>
              <button
                v-else-if="mode === 'finance' && order.status === 'shipped' && !isOrderAudited(order)"
                class="mobile-order-action button-audit"
                type="button"
                :disabled="orderActionLoading !== '' || !canAuditOrder(order)"
                :title="canAuditOrder(order) ? '向右滑动确认审核' : '仅支持审核已发货的销售订单，且需具备审核权限'"
                @click="handleMobileAuditOrder(order, $event)"
              >
                <Check aria-hidden="true" />审核
              </button>
              <button
                v-else-if="mode === 'finance' && order.status === 'shipped' && isOrderAudited(order)"
                class="mobile-order-action button-reverse-audit"
                type="button"
                :disabled="orderActionLoading !== '' || !canReverseAuditOrder(order)"
                :title="canReverseAuditOrder(order) ? '撤销订单审核' : '仅支持撤销已发货销售订单的审核，且需具备反审核权限'"
                @click="handleReverseAuditOrder(order)"
              >
                <RotateCcw aria-hidden="true" /><span>{{ orderActionLoading === 'reverse-audit' ? '撤销中...' : '撤销审核' }}</span>
              </button>
              <button
                v-else-if="mode !== 'finance'"
                class="mobile-order-action is-primary"
                type="button"
                @click="openOrderDetail(order)"
              >
                <FileText aria-hidden="true" />
                详情
              </button>
              <template v-if="!(mode === 'finance' && order.status === 'shipped' && mobileAuditOrderId === order.id && canAuditOrder(order))">
                <button
                  class="mobile-order-action"
                  type="button"
                  @click="handleCopyOrderInfo(order, mode === 'finance' ? 'order-info' : 'logistics-info')"
                >
                  <Copy aria-hidden="true" />
                  复制
                </button>
                <button
                  v-if="canPrintSalesOrders && !order.shipmentId"
                  class="mobile-order-action"
                  type="button"
                  @click="handlePrintOrder(order)"
                >
                  <Printer aria-hidden="true" />
                  打印
                </button>
                <button
                  v-if="hasRowMenuActions(order)"
                  class="mobile-order-action row-menu-trigger"
                  type="button"
                  :aria-label="`订单 ${order.order_number || order.id} 更多操作`"
                  aria-haspopup="menu"
                  :aria-expanded="openActionMenuOrderId === order.id"
                  @click="toggleActionMenu(order, $event)"
                >
                  <span aria-hidden="true">⋯</span>
                  更多
                </button>
              </template>
            </footer>
          </div>
          </form>
          </MobileOrderEditor>
        </article>
      </div>

      <button
        v-if="canCreateListRecord"
        ref="mobileCreateFab"
        class="mobile-create-fab"
        :class="{ 'is-dragging': mobileCreateFabDragging }"
        :style="mobileCreateFabStyle"
        type="button"
        :data-tutorial-target="mode === 'finance' ? 'sales-add' : undefined"
        :aria-label="addButtonText"
        @pointerdown="handleMobileCreateFabPointerDown"
        @pointermove="handleMobileCreateFabPointerMove"
        @pointerup="handleMobileCreateFabPointerUp"
        @pointercancel="handleMobileCreateFabPointerUp"
        @click="handleMobileCreateFabClick"
      >
        <svg aria-hidden="true" viewBox="0 0 24 24">
          <path d="M12 5v14"></path>
          <path d="M5 12h14"></path>
        </svg>
      </button>

      <footer class="table-footer">
        <span>
          共 <strong>{{ filteredOrders.length }}</strong> 条记录
          <template v-if="filteredOrders.length">，当前 {{ pageStart }}-{{ pageEnd }} 条</template>
        </span>
        <div class="pagination" aria-label="分页">
          <select v-model.number="pageSize" aria-label="每页条数">
            <option :value="30">30 条 / 页</option>
            <option :value="50">50 条 / 页</option>
            <option :value="99999">全部</option>
          </select>
          <button
            type="button"
            title="上一页"
            :disabled="currentPage <= 1"
            @click="currentPage--"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24"><path d="m15 18-6-6 6-6"></path></svg>
          </button>
          <span>{{ currentPage }} / {{ totalPages }}</span>
          <button
            type="button"
            title="下一页"
            :disabled="currentPage >= totalPages"
            @click="currentPage++"
          >
            <svg aria-hidden="true" viewBox="0 0 24 24"><path d="m9 18 6-6-6-6"></path></svg>
          </button>
        </div>
      </footer>
    </section>

    <Teleport to="body">
      <div
        v-if="actionMenuOrder"
        ref="actionMenuElement"
        class="row-action-menu"
        role="menu"
        :aria-label="`订单 ${actionMenuOrder.order_number || actionMenuOrder.id} 操作`"
        :style="actionMenuStyle"
        @keydown.esc.prevent="closeActionMenu(true)"
        @keydown.down.prevent="moveActionMenuFocus(1)"
        @keydown.up.prevent="moveActionMenuFocus(-1)"
        @keydown.home.prevent="focusActionMenuItem(0)"
        @keydown.end.prevent="focusActionMenuItem(-1)"
      >
        <button
          v-if="mode === 'finance' && canEditSalesOrders && isSalesOrder(actionMenuOrder) && !isOrderAudited(actionMenuOrder)"
          type="button"
          role="menuitem"
          @click="runActionMenuAction('edit', actionMenuOrder)"
        >
          修改订单
        </button>
        <button
          v-if="mode === 'finance' && canReopenSalesOrders && actionMenuOrder.status === 'completed'"
          type="button"
          role="menuitem"
          @click="runActionMenuAction('reopen', actionMenuOrder)"
        >
          撤销已完成
        </button>
        <button
          v-if="mode === 'finance' && canAuditOrder(actionMenuOrder)"
          type="button"
          role="menuitem"
          @click="runActionMenuAction('audit', actionMenuOrder)"
        >
          审核
        </button>
        <button
          v-if="mode === 'logistics' && canEditLogistics(actionMenuOrder)"
          type="button"
          role="menuitem"
          @click="runActionMenuAction('logistics', actionMenuOrder)"
        >
          {{ hasLogistics(actionMenuOrder) ? '修改物流信息' : '录入物流信息' }}
        </button>
      </div>
    </Teleport>

    <Teleport to="body">
      <section
        v-if="goodsPreview"
        :id="goodsPreviewId"
        class="goods-preview"
        :style="goodsPreview.position"
        role="tooltip"
      >
        <header class="goods-preview-heading">
          <strong>商品明细</strong>
          <span>共 {{ goodsPreviewItems.length }} 项</span>
        </header>
        <ul v-if="goodsPreviewLines.length" class="goods-preview-list">
          <li v-for="(line, index) in goodsPreviewLines" :key="index">
            <div class="goods-preview-line">
              <strong>{{ line.name }}</strong>
              <span v-if="line.total" class="goods-preview-total">含税 {{ line.total }}</span>
            </div>
            <div class="goods-preview-meta">{{ line.details }}</div>
            <div v-if="line.amounts" class="goods-preview-meta">{{ line.amounts }}</div>
          </li>
        </ul>
        <p v-else class="goods-preview-note">暂无商品明细</p>
        <p v-if="goodsPreviewItems.length > goodsPreviewLines.length" class="goods-preview-note">
          另有 {{ goodsPreviewItems.length - goodsPreviewLines.length }} 项
        </p>
        <footer v-if="goodsPreviewTotals" class="goods-preview-footer">
          <div class="goods-preview-line">
            <strong>合计 · {{ goodsPreviewTotals.packages }} 件 · 数量 {{ goodsPreviewTotals.quantity }}</strong>
            <span class="goods-preview-total">含税 ¥{{ goodsPreviewTotals.total }}</span>
          </div>
          <div class="goods-preview-meta">未税 ¥{{ goodsPreviewTotals.subtotal }} · 税额 ¥{{ goodsPreviewTotals.tax }}</div>
        </footer>
      </section>
    </Teleport>

    <!-- 订单详情居中弹窗 -->
    <Teleport to="body">
      <Transition name="detail-modal">
        <div v-if="detailModalOpen && selectedOrder" class="detail-modal-layer">
          <div class="detail-modal-backdrop" @click="closeDetailModal"></div>
          <section
            class="detail-modal"
            role="dialog"
            aria-modal="true"
            :aria-label="`${mode === 'logistics' ? '物流' : '订单'}详情`"
            tabindex="-1"
            @keydown.esc="closeDetailModal"
          >
            <header class="detail-modal-header">
              <div class="detail-modal-title-wrap">
                <span class="detail-modal-mark" aria-hidden="true">
                  <svg viewBox="0 0 24 24">
                    <path d="M5 3h11l3 3v15H5z"></path>
                    <path d="M16 3v4h4"></path>
                    <path d="M8 12h8M8 16h6"></path>
                  </svg>
                </span>
                <div>
                  <span>{{ selectedOrder.shipmentId ? '独立物流单' : mode === 'logistics' ? '物流详情' : '订单详情' }}</span>
                  <h2>{{ selectedOrder.order_number || selectedOrder.id }}</h2>
                </div>
              </div>
              <button class="detail-modal-close" type="button" title="关闭" @click="closeDetailModal">
                <svg aria-hidden="true" viewBox="0 0 24 24">
                  <path d="m6 6 12 12M18 6 6 18"></path>
                </svg>
              </button>
            </header>

            <div class="detail-modal-body">
              <section class="detail-modal-overview">
                <div class="overview-head">
                  <span :class="['status-tag', getStatusClass(selectedOrder)]">
                    <i aria-hidden="true"></i>
                    {{ getStatusText(selectedOrder) }}
                  </span>
                  <div class="overview-head-actions">
                    <span>{{ getCategoryText(selectedOrder) }}</span>
                    <button
                      class="detail-copy-button"
                      type="button"
                      :title="selectedOrder.shipmentId ? '复制物流信息' : '复制订单信息'"
                      @click="handleCopyOrderInfo(selectedOrder, 'order-info')"
                    >
                      <svg aria-hidden="true" viewBox="0 0 24 24">
                        <rect x="8" y="8" width="12" height="12" rx="2"></rect>
                        <path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"></path>
                      </svg>
                      {{ selectedOrder.shipmentId ? '复制物流信息' : '订单信息复制' }}
                    </button>
                  </div>
                </div>
                <dl class="meta-grid">
                  <div>
                    <dt>{{ selectedOrder.shipmentId ? '录入时间' : '订单日期' }}</dt>
                    <dd>{{ selectedOrder.shipmentId ? formatDateTime(selectedOrder.created_at?.replace(' ', 'T')) : formatDate(selectedOrder) }}</dd>
                  </div>
                  <div v-for="field in orderDetailContactFields" :key="field.label">
                    <dt>{{ field.label }}</dt>
                    <dd>
                      <button
                        v-if="field.copyable"
                        class="detail-field-copy"
                        type="button"
                        :title="field.maxLength ? `双击复制前 ${field.maxLength} 个字符` : '双击复制'"
                        @click.stop="copyOrderDetailValue($event, field.maxLength)"
                        @dblclick.stop="copyOrderDetailValue($event, field.maxLength)"
                      >
                        {{ field.value }}
                      </button>
                      <template v-else>{{ field.value }}</template>
                    </dd>
                  </div>
                  <div v-if="isOrderAudited(selectedOrder)">
                    <dt>审核人</dt>
                    <dd>{{ selectedOrder.audit_by || '-' }}</dd>
                  </div>
                  <div v-if="isOrderAudited(selectedOrder) && selectedOrder.audit_date">
                    <dt>审核时间</dt>
                    <dd>{{ formatDateTime(selectedOrder.audit_date) }}</dd>
                  </div>
                  <div v-if="selectedOrder.status === 'completed' && selectedOrder.completed_by">
                    <dt>完成人</dt>
                    <dd>{{ selectedOrder.completed_by }}</dd>
                  </div>
                  <div v-if="selectedOrder.status === 'completed' && selectedOrder.completed_date">
                    <dt>完成时间</dt>
                    <dd>{{ formatDateTime(selectedOrder.completed_date) }}</dd>
                  </div>
                </dl>

              </section>

              <section v-if="selectedOrder.shipmentId" class="detail-section">
                <div class="section-heading"><h3>物品信息</h3></div>
                <p class="shipment-goods-text">{{ selectedOrder.goods_description }}</p>
              </section>

              <!-- 商品明细 -->
              <section v-if="isNewOrder(selectedOrder)" class="detail-section">
                <div class="section-heading">
                  <div>
                    <h3>商品明细</h3>
                    <span>共 {{ selectedOrder.order_goods?.length || 0 }} 行</span>
                  </div>
                </div>
                <div class="detail-table-scroll">
                  <table
                    v-table-layout="{ storageKey: 'sales-order-detail-items', resizeMode: 'fit' }"
                    class="detail-table order-goods-table"
                  >
                    <colgroup>
                      <col data-column-key="index" style="width: 45px" />
                      <col data-column-key="name" />
                      <col data-column-key="spec" style="width: 90px" />
                      <col data-column-key="attribute" style="width: 100px" />
                      <col data-column-key="unit" style="width: 50px" />
                      <col data-column-key="packages" style="width: 55px" />
                      <col data-column-key="quantity" style="width: 65px" />
                      <col data-column-key="price" style="width: 75px" />
                      <col data-column-key="amount" style="width: 88px" />
                      <col data-column-key="tax-rate" style="width: 62px" />
                      <col data-column-key="tax-amount" style="width: 85px" />
                      <col data-column-key="total-amount" style="width: 95px" />
                    </colgroup>
                    <thead>
                      <tr>
                        <th data-column-key="index">序号</th>
                        <th class="material-detail-column" data-column-key="name" data-min-width="100">商品名称</th>
                        <th data-column-key="spec" data-min-width="64">规格型号</th>
                        <th data-column-key="attribute" data-min-width="70">属性</th>
                        <th data-column-key="unit">单位</th>
                        <th class="number-column" data-column-key="packages">件数</th>
                        <th class="number-column" data-column-key="quantity">数量</th>
                        <th class="number-column" data-column-key="price" data-min-width="64">单价</th>
                        <th class="money-column" data-column-key="amount" data-min-width="64">金额</th>
                        <th class="number-column" data-column-key="tax-rate">税率</th>
                        <th class="money-column" data-column-key="tax-amount" data-min-width="64">税额</th>
                        <th class="money-column" data-column-key="total-amount" data-min-width="80">含税金额</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="(item, index) in selectedOrder.order_goods" :key="index">
                        <td>{{ index + 1 }}</td>
                        <td>
                          <strong>
                            <button
                              class="detail-field-copy"
                              type="button"
                              title="双击复制商品名称"
                              @click.stop="copyOrderDetailValue"
                              @dblclick.stop="copyOrderDetailValue"
                            >
                              {{ getGoodsItemName(item) }}
                            </button>
                          </strong>
                        </td>
                        <td>{{ item.spec || '-' }}</td>
                        <td>{{ getGoodsItemVariant(item) }}</td>
                        <td>{{ item.unit || '-' }}</td>
                        <td class="number-column numeric">{{ item.packages || '-' }}</td>
                        <td class="number-column numeric">{{ item.quantity || '-' }}</td>
                        <td class="number-column numeric">{{ item.price ? `¥${item.price.toFixed(2)}` : '-' }}</td>
                        <td class="money-column item-amount">{{ item.amount ? `¥${item.amount.toFixed(2)}` : '-' }}</td>
                        <td class="number-column numeric">{{ formatItemTaxRate(item) }}</td>
                        <td class="money-column numeric">¥{{ calculateItemTaxAmount(item) }}</td>
                        <td class="money-column item-amount">{{ item.total_amount ? `¥${item.total_amount.toFixed(2)}` : '-' }}</td>
                      </tr>
                      <tr v-if="!selectedOrder.order_goods || selectedOrder.order_goods.length === 0">
                        <td colspan="12" class="detail-modal-empty">暂无商品明细</td>
                      </tr>
                    </tbody>
                    <tfoot v-if="selectedOrder.order_goods && selectedOrder.order_goods.length > 0">
                      <tr class="detail-total-row">
                        <td colspan="5" class="detail-total-label">合计</td>
                        <td class="number-column numeric">{{ calculateTotalPackages(selectedOrder) }}</td>
                        <td class="number-column numeric">
                          <button
                            class="detail-field-copy"
                            type="button"
                            title="双击复制合计数量"
                            @click.stop="copyOrderDetailValue"
                            @dblclick.stop="copyOrderDetailValue"
                          >
                            {{ calculateTotalQuantity(selectedOrder) }}
                          </button>
                        </td>
                        <td></td>
                        <td class="money-column item-amount">¥{{ calculateSubtotal(selectedOrder) }}</td>
                        <td></td>
                        <td class="money-column item-amount">¥{{ calculateTaxAmount(selectedOrder) }}</td>
                        <td class="money-column item-amount">¥{{ calculateTotalAmount(selectedOrder) }}</td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </section>

              <!-- 财务信息 -->
              <section v-if="mode === 'finance' && isNewOrder(selectedOrder)" class="detail-section">
                <div class="section-heading">
                  <div>
                    <h3>财务信息</h3>
                  </div>
                </div>
                <div class="summary-strip financial-summary-strip">
                  <div><span>应收金额</span><strong>{{ getShouldReceive(selectedOrder) }}</strong></div>
                  <div class="received-amount"><span>已收金额</span><strong>{{ getCurrentPayment(selectedOrder) }}</strong></div>
                  <div class="outstanding-amount"><span>未收金额</span><strong>{{ getCurrentDebt(selectedOrder) }}</strong></div>
                </div>
              </section>

              <!-- 物流信息 -->
              <section v-if="mode === 'logistics'" class="detail-section">
                <div class="section-heading">
                  <div>
                    <h3>物流信息</h3>
                  </div>
                </div>
                <dl class="meta-grid logistics-meta-grid">
                  <div>
                    <dt>发货方式</dt>
                    <dd>{{ getShippingMethodText(selectedOrder) }}</dd>
                  </div>
                  <div>
                    <dt>发货日期</dt>
                    <dd>{{ selectedOrder.shipmentId ? formatDate(selectedOrder) : selectedOrder.shipped_date || selectedOrder.completed_date || '-' }}</dd>
                  </div>
                  <div>
                    <dt>物流单号</dt>
                    <dd>{{ (selectedOrder.shipmentId ? selectedOrder.tracking_number : selectedOrder.logistics_no) || '-' }}</dd>
                  </div>
                  <div v-if="selectedOrder.shipmentId && selectedOrder.carrier_name">
                    <dt>物流公司 / 承运车队</dt>
                    <dd>{{ selectedOrder.carrier_name }}</dd>
                  </div>
                  <div v-if="!selectedOrder.shipmentId">
                    <dt>总重量</dt>
                    <dd>{{ getTotalWeight(selectedOrder) }}</dd>
                  </div>
                  <div v-if="getFreightTotal(selectedOrder) > 0">
                    <dt>运费</dt>
                    <dd>¥{{ getFreightTotal(selectedOrder).toFixed(2) }}</dd>
                  </div>
                </dl>
              </section>

              <!-- 备注信息 -->
              <section v-if="selectedOrder.remark" class="detail-section">
                <div class="section-heading">
                  <div>
                    <h3>备注信息</h3>
                  </div>
                </div>
                <div style="padding: 15px;">
                  <p style="margin: 0; color: #374151; line-height: 1.6;">{{ selectedOrder.remark }}</p>
                </div>
              </section>
            </div>

            <footer class="detail-modal-footer">
              <div class="detail-modal-left-actions">
                <button
                  v-if="
                    mode === 'finance' &&
                    canEditSalesOrders &&
                    isSalesOrder(selectedOrder) &&
                    !isOrderAudited(selectedOrder)
                  "
                  class="button button-edit"
                  type="button"
                  @click="handleEditOrder(selectedOrder)"
                >
                  修改
                </button>
                <button
                  v-if="mode === 'finance' && canDeleteOrder(selectedOrder)"
                  class="button button-danger-light"
                  type="button"
                  :disabled="orderActionLoading !== ''"
                  @click="handleDelete(selectedOrder)"
                >
                  删除
                </button>
              </div>
              <div class="detail-modal-actions">
                <button
                  v-if="canPrintSalesOrders && !selectedOrder.shipmentId"
                  class="button button-secondary mobile-order-print-action"
                  type="button"
                  @click="handlePrintOrder(selectedOrder)"
                >
                  <Printer aria-hidden="true" />
                  打印
                </button>
                <template v-if="mode === 'finance' && canAuditOrder(selectedOrder)">
                  <button
                    v-if="!auditSlideVisible"
                    class="button button-audit"
                    type="button"
                    :disabled="orderActionLoading !== ''"
                    @click="handleAuditOrder"
                  >
                    审核
                  </button>
                  <div v-else class="audit-slide-row">
                    <div
                      class="audit-slide-track"
                      :class="{ loading: orderActionLoading === 'audit' }"
                      :style="{ '--audit-slide-progress': auditSlideValue }"
                    >
                      <div class="audit-slide-progress" aria-hidden="true"></div>
                      <span class="audit-slide-label">
                        {{ orderActionLoading === 'audit' ? '审核中...' : '滑动以审核' }}
                      </span>
                      <input
                        ref="auditSlideInput"
                        v-model.number="auditSlideValue"
                        class="audit-slide-input"
                        type="range"
                        min="0"
                        max="100"
                        step="1"
                        aria-label="向右滑动确认审核"
                        :aria-valuetext="`${auditSlideValue}%`"
                        :disabled="orderActionLoading === 'audit'"
                        @change="handleAuditSlideRelease"
                        @keydown.esc.prevent="closeAuditSlider"
                      />
                    </div>
                    <button
                      class="audit-slide-cancel"
                      type="button"
                      title="取消审核"
                      aria-label="取消审核"
                      :disabled="orderActionLoading === 'audit'"
                      @click="closeAuditSlider"
                    >
                      <svg aria-hidden="true" viewBox="0 0 24 24">
                        <path d="m6 6 12 12M18 6 6 18"></path>
                      </svg>
                    </button>
                  </div>
                </template>
                <button
                  v-if="mode === 'finance' && canReverseAuditOrder(selectedOrder)"
                  class="button button-reverse-audit"
                  type="button"
                  :disabled="orderActionLoading !== ''"
                  @click="handleReverseAuditOrder(selectedOrder)"
                >
                  {{ orderActionLoading === 'reverse-audit' ? '反审核中...' : '反审核' }}
                </button>
                <button
                  v-if="
                    mode === 'finance' &&
                    canReopenSalesOrders &&
                    selectedOrder.status === 'completed'
                  "
                  class="button button-reverse-audit"
                  type="button"
                  :disabled="orderActionLoading !== ''"
                  @click="handleUncompleteOrder(selectedOrder)"
                >
                  {{ orderActionLoading === 'uncomplete' ? '撤销中...' : '撤销已完成' }}
                </button>
                <button
                  v-if="
                    mode === 'finance' &&
                    canCompleteSalesOrders &&
                    selectedOrder.status === 'pending'
                  "
                  class="button button-force-complete"
                  type="button"
                  :disabled="orderActionLoading !== ''"
                  @click="handleForceComplete(selectedOrder)"
                >
                  {{ orderActionLoading === 'force-complete' ? '处理中...' : '强制完成' }}
                </button>
                <button
                  v-if="mode === 'logistics' && !hasLogistics(selectedOrder)"
                  class="button button-primary"
                  type="button"
                  @click="handleShippingClick(selectedOrder)"
                >
                  录入物流
                </button>
                <button
                  v-if="mode === 'logistics' && hasLogistics(selectedOrder) && canEditLogistics(selectedOrder)"
                  class="button button-primary"
                  type="button"
                  @click="handleEdit(selectedOrder)"
                >
                  修改物流
                </button>
                <button
                  v-if="mode === 'logistics' && (!selectedOrder.shipmentId || hasReceipt(selectedOrder) || canUploadReceipt)"
                  class="button button-secondary"
                  type="button"
                  @click="handleShippingTagClick(selectedOrder)"
                >
                  {{ hasReceipt(selectedOrder) ? '管理回单' : '上传回单' }}
                </button>
              </div>
            </footer>
          </section>
        </div>
      </Transition>
    </Teleport>

    <PrintTemplateSelector
      :visible="printTemplateDialogOpen"
      business-type="sale"
      title="打印订单"
      :document-number="printTargetOrder?.order_number || printTargetOrder?.id || ''"
      :variables="printOrderVariables"
      show-return-to-sales-list
      @close="closePrintTemplateDialog"
      @return-to-sales-list="closePrintTemplateDialog"
    />

    <!-- 展开信息弹窗 -->
    <div v-if="expandModal.visible" class="expand-modal-overlay" @click="closeExpandModal">
      <div class="expand-modal" @click.stop>
        <div class="expand-modal-header">
          <h3>{{ expandModal.title }}</h3>
          <button class="modal-close-btn" @click="closeExpandModal">✕</button>
        </div>
        <div class="expand-modal-body">
          <p>{{ expandModal.content }}</p>
        </div>
      </div>
    </div>

    <!-- 运费明细弹窗 -->
    <div v-if="freightDetailVisible" class="expand-modal-overlay" @click="closeFreightDetail">
      <div class="freight-detail-modal" @click.stop>
        <div class="freight-modal-header">
          <h3>运费明细</h3>
          <button class="modal-close-btn" @click="closeFreightDetail">✕</button>
        </div>
        <div class="freight-modal-body">
          <div class="freight-info">
            <div class="info-row">
              <span class="label">{{ freightDetailData?.standalone ? '物流单号' : '订单编号' }}：</span>
              <span class="value">{{ freightDetailData?.orderId }}</span>
            </div>
            <div class="info-row">
              <span class="label">{{ freightDetailData?.standalone ? '发货人' : '订单归属' }}：</span>
              <span class="value">{{ freightDetailData?.orderClient }}</span>
            </div>
          </div>
          <div class="freight-items">
            <div
              v-for="(item, index) in freightDetailData?.costs"
              :key="index"
              class="freight-item"
            >
              <div class="item-note">{{ item.note }}</div>
              <div class="item-amount">¥{{ item.amount.toFixed(2) }}</div>
            </div>
          </div>
          <div class="freight-total">
            <span class="total-label">合计：</span>
            <span class="total-amount">¥{{ freightDetailData?.total.toFixed(2) }}</span>
          </div>
        </div>
      </div>
    </div>

    <!-- 商品明细弹窗 -->
    <div v-if="orderDetailVisible" class="expand-modal-overlay" @click="closeOrderDetail">
      <div class="order-detail-modal" @click.stop>
        <div class="order-detail-header">
          <h3>订单明细</h3>
          <button class="modal-close-btn" @click="closeOrderDetail">✕</button>
        </div>
        <div class="order-detail-body">
          <!-- 基本信息 -->
          <div class="detail-section">
            <div class="detail-row">
              <span class="detail-label">订单编号：</span>
              <span class="detail-value">{{ currentDetailOrder?.order_number || '-' }}</span>
            </div>
            <div class="detail-row">
              <span class="detail-label">客户名称：</span>
              <span class="detail-value">{{ currentDetailOrder?.order_client || '-' }}</span>
            </div>
            <div class="detail-row">
              <span class="detail-label">订单日期：</span>
              <span class="detail-value">{{ currentDetailOrder?.order_date || currentDetailOrder?.date || '-' }}</span>
            </div>
            <div class="detail-row">
              <span class="detail-label">工程项目：</span>
              <span class="detail-value">{{ currentDetailOrder?.project_name || '-' }}</span>
            </div>
          </div>

          <!-- 商品明细表格 -->
          <div class="detail-section">
            <h4>商品明细</h4>
            <table class="detail-table">
              <thead>
                <tr>
                  <th>序号</th>
                  <th>商品名称</th>
                  <th>规格型号</th>
                  <th>属性</th>
                  <th>单位</th>
                  <th>件数</th>
                  <th>数量</th>
                  <th>单价</th>
                  <th>金额</th>
                  <th>含税金额</th>
                  <th>备注</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(item, index) in currentDetailOrder?.order_goods" :key="index">
                  <td>{{ index + 1 }}</td>
                  <td>{{ getGoodsItemName(item) }}</td>
                  <td>{{ item.spec || '-' }}</td>
                  <td>{{ getGoodsItemVariant(item) }}</td>
                  <td>{{ item.unit || '-' }}</td>
                  <td>{{ item.packages || '-' }}</td>
                  <td>{{ item.quantity || '-' }}</td>
                  <td>{{ item.price ? `¥${item.price.toFixed(2)}` : '-' }}</td>
                  <td>{{ item.amount ? `¥${item.amount.toFixed(2)}` : '-' }}</td>
                  <td>{{ item.total_amount ? `¥${item.total_amount.toFixed(2)}` : '-' }}</td>
                  <td>{{ item.remark || '-' }}</td>
                </tr>
              </tbody>
              <tfoot>
                <tr class="detail-total-row">
                  <td colspan="5" class="detail-total-label">合计</td>
                  <td>{{ getDetailTotalPackages(currentDetailOrder) }}</td>
                  <td>{{ getDetailTotalQuantity(currentDetailOrder) }}</td>
                  <td colspan="4"></td>
                </tr>
              </tfoot>
            </table>
          </div>

          <!-- 财务汇总 -->
          <div class="detail-section financial-summary">
            <div class="summary-row">
              <span class="summary-label">小计（不含税）：</span>
              <span class="summary-value">{{ currentDetailOrder?.subtotal_amount ? `¥${currentDetailOrder.subtotal_amount.toFixed(2)}` : '-' }}</span>
            </div>
            <div class="summary-row">
              <span class="summary-label">税额：</span>
              <span class="summary-value">{{ currentDetailOrder?.tax_amount ? `¥${currentDetailOrder.tax_amount.toFixed(2)}` : '-' }}</span>
            </div>
            <div class="summary-row">
              <span class="summary-label">价税合计：</span>
              <span class="summary-value">{{ currentDetailOrder?.total_amount ? `¥${currentDetailOrder.total_amount.toFixed(2)}` : '-' }}</span>
            </div>
            <div class="summary-row">
              <span class="summary-label">折扣金额：</span>
              <span class="summary-value">{{ currentDetailOrder?.discount_amount ? `¥${currentDetailOrder.discount_amount.toFixed(2)}` : '¥0.00' }}</span>
            </div>
            <div class="summary-row">
              <span class="summary-label">其他费用：</span>
              <span class="summary-value">{{ currentDetailOrder?.other_fees ? `¥${currentDetailOrder.other_fees.toFixed(2)}` : '¥0.00' }}</span>
            </div>
            <div class="summary-row highlight">
              <span class="summary-label">本单应收：</span>
              <span class="summary-value">{{ currentDetailOrder?.should_receive ? `¥${currentDetailOrder.should_receive.toFixed(2)}` : '-' }}</span>
            </div>
            <div class="summary-row">
              <span class="summary-label">本次收款：</span>
              <span class="summary-value">{{ currentDetailOrder?.current_payment ? `¥${currentDetailOrder.current_payment.toFixed(2)}` : '¥0.00' }}</span>
            </div>
            <div class="summary-row highlight">
              <span class="summary-label">本单欠款：</span>
              <span class="summary-value">{{ currentDetailOrder?.current_debt ? `¥${currentDetailOrder.current_debt.toFixed(2)}` : '-' }}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, inject, h, watch, nextTick, useId } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Check, ChevronDown, Copy, EllipsisVertical, FileText, Pencil, Plus, Printer, RotateCcw, Trash2, Triangle, X } from '@lucide/vue'
import request from '@/api/request'
import { LOGISTICS_COPY_SETTINGS_CHANGED_EVENT, resolveLogisticsCopySettings } from '@/api/logisticsCopy'
import { useOrderStore } from '@/stores/order'
import { useOrderDraftStore } from '@/stores/orderDraft'
import { useOrderSelectionStore } from '@/stores/orderSelection'
import { useUserStore } from '@/stores/user'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS } from '@/utils/adminAccess'
import {
  ADMIN_SALES_ORDER_PERMISSIONS,
  filterAccessibleOptions,
  filterRecordsByScope,
  hasMultipleScopeOptions
} from '@/utils/accessControl'
import {
  formatLogisticsOrderForCopy,
  getDefaultLogisticsCopyFields,
  normalizeLogisticsCopyFields
} from '@/utils/logisticsCopy'
import { filterActiveStores, getStores } from '@/utils/storeHelper'
import { copyTextWithExecCommand, copyToClipboard } from '@/utils/tools'
import { toChineseMoney } from '@/utils/chineseMoney'
import { DATA_STYLE, TITLE_STYLE, exportToExcel } from '@/utils/excelExport'
import { exportTemplateWorkbook } from '@/utils/exportTemplateWorkbook'
import { useAdminStickyPanel } from '@/composables/useAdminStickyPanel'
import PrintTemplateSelector from '@/components/print/PrintTemplateSelector.vue'
import MobileOrderEditor from '@/components/admin/MobileOrderEditor.vue'
import MobileOrderCreateWizard from '@/components/admin/MobileOrderCreateWizard.vue'
import ExportSettingsDialog from '@/components/common/ExportSettingsDialog.vue'
import {
  DEFAULT_LOGISTICS_EXPORT_SETTINGS,
  LOGISTICS_EXPORT_COLUMNS
} from '@/utils/logisticsExport'

const router = useRouter()
const route = useRoute()

const props = defineProps({
  mode: {
    type: String,
    required: true,
    validator: (value) => ['finance', 'logistics'].includes(value)
  }
})

const orderStore = useOrderStore()
const orderDraftStore = useOrderDraftStore()
const orderSelectionStore = useOrderSelectionStore()
const userStore = useUserStore()
const canCreateSalesOrders = computed(() =>
  userStore.hasPerm(ADMIN_SALES_ORDER_PERMISSIONS.CREATE)
)
const canManageShipments = computed(() => (
  userStore.canAccessAdmin &&
  userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.SALES.LOGISTICS) &&
  userStore.hasPerm('touch.shipment.audit')
))
const canCreateListRecord = computed(() =>
  props.mode === 'logistics' ? canManageShipments.value : canCreateSalesOrders.value
)
const canUploadReceipt = computed(() => userStore.hasPerm('touch.receipt.upload'))
const canEditSalesOrders = computed(() =>
  userStore.hasPerm(ADMIN_SALES_ORDER_PERMISSIONS.EDIT)
)
const canDeleteSalesOrders = computed(() =>
  userStore.hasPerm(ADMIN_SALES_ORDER_PERMISSIONS.DELETE)
)
const canPrintSalesOrders = computed(() =>
  userStore.hasPerm(ADMIN_SALES_ORDER_PERMISSIONS.PRINT)
)
const canExportSalesOrders = computed(() =>
  userStore.hasPerm(ADMIN_SALES_ORDER_PERMISSIONS.EXPORT)
)
const canCompleteSalesOrders = computed(() =>
  userStore.hasPerm(ADMIN_SALES_ORDER_PERMISSIONS.COMPLETE)
)
const canReopenSalesOrders = computed(() =>
  userStore.hasPerm(ADMIN_SALES_ORDER_PERMISSIONS.REOPEN)
)
const canAuditSalesOrders = computed(() =>
  userStore.hasPerm(ADMIN_SALES_ORDER_PERMISSIONS.AUDIT)
)
const canReverseAuditSalesOrders = computed(() =>
  userStore.hasPerm(ADMIN_SALES_ORDER_PERMISSIONS.REVERSE_AUDIT)
)

// 注入 Admin 组件提供的方法
const setHeaderActions = inject('setHeaderActions', null)

// 订单数据
const orders = ref([])
const loading = ref(false)
const batchDeleting = ref(false)
let orderChangesDuringLoad = null
const accessibleStores = ref([])
const storesById = computed(() => new Map(accessibleStores.value.map(store => [Number(store.id), store])))
const stores = computed(() => filterActiveStores(accessibleStores.value))
const products = ref([]) // 商品列表，用于反查商品名称
const warehouses = ref([])
const mobileCreateWizardOpen = ref(false)
const mobileOrderDraft = ref(null)
let mobileDraftSequence = 0
const showStoreSelector = computed(() => hasMultipleScopeOptions(stores.value))

// 打印模板预览
const printTemplateDialogOpen = ref(false)
const printTargetOrder = ref(null)

// 详情弹窗状态
const detailModalOpen = ref(false)
const selectedOrder = ref(null)
const orderActionLoading = ref('')
const auditSlideVisible = ref(false)
const auditSlideValue = ref(0)
const auditSlideInput = ref(null)
const mobileAuditOrderId = ref(null)
const mobileAuditSlideValue = ref(0)
const logisticsCopySettingsCache = new Map()
const logisticsCopySettingsRequests = new Map()
let logisticsCopySettingsVersion = 0
const openActionMenuOrderId = ref(null)
const actionMenuElement = ref(null)
const actionMenuStyle = ref({})
let actionMenuTrigger = null

// 顶部通知
const notice = ref({
  visible: false,
  type: 'success',
  message: ''
})
let noticeTimer = null

const showNotice = (message, type = 'success') => {
  if (noticeTimer) {
    clearTimeout(noticeTimer)
  }

  notice.value = {
    visible: true,
    type,
    message: String(message || '')
  }

  noticeTimer = window.setTimeout(() => {
    notice.value.visible = false
    noticeTimer = null
  }, type === 'error' ? 5000 : 3000)
}

// 自定义确认弹窗
const confirmation = ref({
  visible: false,
  title: '确认操作',
  message: '',
  confirmText: '确定',
  danger: false
})
const confirmButton = ref(null)
let confirmationResolver = null

const requestConfirmation = (options = {}) => {
  if (confirmationResolver) {
    confirmationResolver(false)
  }

  confirmation.value = {
    visible: true,
    title: options.title || '确认操作',
    message: String(options.message || ''),
    confirmText: options.confirmText || '确定',
    danger: Boolean(options.danger)
  }

  nextTick(() => {
    confirmButton.value?.focus()
  })

  return new Promise(resolve => {
    confirmationResolver = resolve
  })
}

const resolveConfirmation = (confirmed) => {
  if (!confirmation.value.visible) return

  const resolver = confirmationResolver
  confirmationResolver = null
  confirmation.value.visible = false
  resolver?.(confirmed)
}

const handleMobileRemoveItem = async (order, editor, index) => {
  if (editor.saving || !isMobileOrderEditing(order.id)) return
  const item = editor.form.items[index]
  if (!item || (!isMobileOrderDraft(order.id) && editor.form.items.length === 1)) return
  const confirmed = await requestConfirmation({
    title: '确认删除商品',
    message: `确定删除商品“${item.goodsName || `第${index + 1}项商品`}”吗？删除后订单金额和件数将重新计算。`,
    confirmText: '删除商品',
    danger: true
  })
  if (!confirmed || !isMobileOrderEditing(order.id) || editor.saving) return
  const currentIndex = editor.form.items.findIndex(candidate => candidate.key === item.key)
  if (currentIndex !== -1) editor.removeItem(currentIndex)
}

// 发货方式输入
// 排序状态
const sortOrder = ref('desc') // 'desc' = 最近到远, 'asc' = 最远到近
const logisticsExportDialogVisible = ref(false)
const logisticsExportBusy = ref(false)
const logisticsExportColumns = LOGISTICS_EXPORT_COLUMNS
const salesExportDialogVisible = ref(false)
const salesExportBusy = ref(false)
const salesExportColumns = Object.freeze([
  { key: 'serial', label: '序号' },
  { key: 'orderNumber', label: '订单编号' },
  { key: 'date', label: '日期' },
  { key: 'customer', label: '客户' },
  { key: 'receiver', label: '收货人' },
  { key: 'phone', label: '电话' },
  { key: 'address', label: '地址' },
  { key: 'goods', label: '货物' },
  { key: 'quantity', label: '数量' },
  { key: 'unit', label: '单位' },
  { key: 'unitPrice', label: '单价' },
  { key: 'amount', label: '金额' },
  { key: 'totalAmount', label: '合计金额' },
  { key: 'receivable', label: '应收金额' },
  { key: 'received', label: '已收金额' },
  { key: 'unreceived', label: '未收金额' },
  { key: 'status', label: '状态' },
  { key: 'remark', label: '备注' }
])
const defaultSalesExportSettings = Object.freeze({
  columnOrder: salesExportColumns.map(column => column.key),
  hiddenKeys: ['amount', 'totalAmount']
})
onMounted(() => {
  if (setHeaderActions) {
    // 订单列表只显示导出按钮（新增订单按钮已移到顶部）
    if (props.mode === 'finance' && canExportSalesOrders.value) {
      setHeaderActions(() =>
        h('button', {
          class: 'btn-export',
          onClick: handleExport,
          disabled: loading.value,
          style: 'padding: 10px 20px; background: #fff; color: #6b7280; border: 1px solid #d1d5db; border-radius: 6px; font-size: 14px; font-weight: 500; cursor: pointer; display: flex; align-items: center; gap: 6px;'
        }, [
          h('span', '📥'),
          '导出数据'
        ])
      )
    } else if (props.mode === 'logistics') {
      // 物流列表只显示导出按钮
      setHeaderActions(() =>
        h('button', {
          class: 'btn-export',
          onClick: handleExport,
          disabled: loading.value,
          style: 'padding: 10px 20px; background: #fff; color: #6b7280; border: 1px solid #d1d5db; border-radius: 6px; font-size: 14px; font-weight: 500; cursor: pointer; display: flex; align-items: center; gap: 6px;'
        }, [
          h('span', '📥'),
          '导出数据'
        ])
      )
    } else setHeaderActions(null)
  }

  // 注册全局刷新回调，当弹窗操作完成后刷新数据
  window.refreshUnifiedOrderList = fetchOrdersData

  // 添加点击外部关闭下拉框的监听
  document.addEventListener('click', handleClickOutside)
  document.addEventListener('scroll', handleActionMenuScroll, true)
  document.addEventListener('pointermove', trackGoodsPreviewPointer, true)
  document.documentElement.addEventListener('pointerleave', closeGoodsPreview)
  window.addEventListener('blur', closeGoodsPreview)
  window.addEventListener('resize', handleActionMenuScroll)
  window.addEventListener('resize', restoreMobileCreateFabPosition)
  restoreMobileCreateFabPosition()
  window.addEventListener(LOGISTICS_COPY_SETTINGS_CHANGED_EVENT, refreshLogisticsCopySettings)
  window.addEventListener('focus', refreshLogisticsCopySettings)
  refreshLogisticsCopySettings()
  fetchOrdersData()
})

onUnmounted(() => {
  if (window.refreshUnifiedOrderList === fetchOrdersData) {
    delete window.refreshUnifiedOrderList
  }
  // 清理事件监听
  document.removeEventListener('click', handleClickOutside)
  document.removeEventListener('scroll', handleActionMenuScroll, true)
  document.removeEventListener('pointermove', trackGoodsPreviewPointer, true)
  document.documentElement.removeEventListener('pointerleave', closeGoodsPreview)
  window.removeEventListener('blur', closeGoodsPreview)
  window.removeEventListener('resize', handleActionMenuScroll)
  window.removeEventListener('resize', restoreMobileCreateFabPosition)
  window.removeEventListener(LOGISTICS_COPY_SETTINGS_CHANGED_EVENT, refreshLogisticsCopySettings)
  window.removeEventListener('focus', refreshLogisticsCopySettings)
  if (noticeTimer) {
    clearTimeout(noticeTimer)
  }
  if (confirmationResolver) {
    confirmationResolver(false)
    confirmationResolver = null
  }
  if (setHeaderActions) {
    setHeaderActions(null)
  }
})

// 切换列表时恢复顶部布局并重新获取数据
watch(() => props.mode, () => {
  if (props.mode === 'finance') orders.value = orders.value.filter(order => !order.shipmentId)
  resetSearchPanel()
  closeActionMenu()
  mobileAuditOrderId.value = null
  mobileAuditSlideValue.value = 0
  editingMobileOrderIds.value = new Set()
  mobileCreateWizardOpen.value = false
  mobileOrderDraft.value = null
  refreshLogisticsCopySettings()
  fetchOrdersData()
})

watch(() => userStore.id, () => refreshLogisticsCopySettings())

watch([() => userStore.id, canCreateSalesOrders], () => {
  mobileCreateWizardOpen.value = false
  mobileOrderDraft.value = null
})

watch(() => route.query.documentId, () => {
  openNotificationOrderFromRoute()
})


const getOrderStoreId = (order) => {
  const storeId = order.store_id ?? order.storeId
  if (storeId !== undefined && storeId !== null && storeId !== '') {
    const normalizedId = Number(storeId)
    return Number.isInteger(normalizedId) ? normalizedId : null
  }
  if (order.type === 1 || order.type === '1') return 1
  if ([0, '0', 2, '2'].includes(order.type)) return 2
  return null
}

const inactiveStoreIds = computed(() => new Set(accessibleStores.value
  .filter(store => store.status !== undefined && store.status !== 'active')
  .map(store => Number(store.id))))
const visibleOrders = computed(() => orders.value.filter(order => !inactiveStoreIds.value.has(getOrderStoreId(order))))

const getStoreName = order => storesById.value.get(getOrderStoreId(order))?.name || '未知门店'

const getOrderStoreStyle = order => {
  const store = storesById.value.get(getOrderStoreId(order))
  return {
    '--store-bg-color': store?.color || '#f5f5f5',
    '--store-text-color': store?.textColor || null
  }
}

// 根据 store_id 或 type 判断是否为绝缘（用于样式，已废弃）
const isInsulationStore = (order) => {
  const storeId = getOrderStoreId(order)
  return storeId === 1
}

// 筛选条件
const filters = ref({
  keyword: '',
  category: '',
  status: '', // 新增状态筛选
  shippingMethods: [], // 改为数组以支持多选
  startDate: '',
  endDate: ''
})

// 发货方式选项
const shippingMethods = ['物流', '零担快运', '快递', '专车', '其它']
const shippingDropdownOpen = ref(false)

// 切换发货方式选中状态
const toggleShippingMethod = (method) => {
  const index = filters.value.shippingMethods.indexOf(method)
  if (index > -1) {
    filters.value.shippingMethods.splice(index, 1)
  } else {
    filters.value.shippingMethods.push(method)
  }
}

const mobileSearchExpanded = ref(false)
const mobileSelecting = ref(false)
const searchPanelShell = ref(null)
const searchPanelContent = ref(null)
const pinnedOrderActions = ref(null)
const pinnedSearchWidth = ref('')
const {
  reset: resetSearchPanel,
  pinned: searchPanelPinned,
  placeholderStyle: searchPanelPlaceholderStyle,
  contentStyle: searchPanelContentStyle
} = useAdminStickyPanel(searchPanelShell, searchPanelContent, {
  id: 'order-search-panel',
  label: '订单筛选',
  // 手机端搜索面板默认隐藏，由顶栏下方的按钮展开
  mobileHeaderToggle: true,
  onPin: () => {
    pinnedSearchWidth.value = `${searchPanelShell.value.getBoundingClientRect().width}px`
  },
  onExpand: () => {
    mobileSearchExpanded.value = true
  },
  onCollapse: () => {
    shippingDropdownOpen.value = false
    mobileSearchExpanded.value = false
  }
})

// 计算选中的发货方式显示文本
const selectedShippingMethodText = computed(() => {
  if (filters.value.shippingMethods.length === 0) {
    return '全部发货方式'
  } else if (filters.value.shippingMethods.length === shippingMethods.length) {
    return '全部发货方式'
  } else {
    return `已选 ${filters.value.shippingMethods.length} 项`
  }
})

// 选中的订单
const selectedOrders = computed({
  get: () => orderSelectionStore.selectedIdsFor(props.mode, userStore.id),
  set: ids => orderSelectionStore.setSelectedIds(props.mode, userStore.id, ids)
})

// 展开弹窗状态
const expandModal = ref({
  visible: false,
  title: '',
  content: ''
})

// 分页
const currentPage = ref(1)
const pageSize = ref(30)
const showAll = ref(false) // 是否显示全部

watch([filters, pageSize], () => {
  currentPage.value = 1
}, { deep: true })

// 计算属性
const pageTitle = computed(() => {
  return props.mode === 'logistics' ? '物流订单列表' : '订单列表'
})

const addButtonText = computed(() => {
  return props.mode === 'logistics' ? '新增物流单' : '新增订单'
})

const searchPlaceholder = computed(() => {
  return props.mode === 'logistics'
    ? '搜索物流单ID、客户、收货人、电话、单号...'
    : '搜索订单ID、客户、收货人、电话...'
})

const emptyMessage = computed(() => {
  return props.mode === 'logistics' ? '暂无物流订单数据' : '暂无订单数据'
})

const tableColumns = computed(() => {
  const columns = [
    { key: 'order-number', label: '订单编号', width: 140, minWidth: 100, headerClass: 'document-column' },
    { key: 'date', label: '日期', width: 110, minWidth: 100 },
    { key: 'customer', label: props.mode === 'logistics' ? '客户 / 发货人' : '客户', width: 140, minWidth: 80 },
    { key: 'contact-person', label: '收货人', width: 100 },
    { key: 'phone', label: '电话', width: 120, minWidth: 100 },
    { key: 'address', label: '地址', width: 140, minWidth: 80, headerClass: 'address-column' },
    { key: 'goods', label: '货物', width: 150, minWidth: 80, headerClass: 'material-column' }
  ]
  if (props.mode !== 'finance' || canDeleteSalesOrders.value) {
    columns.unshift({
      key: 'selection', label: '多选', width: 50, headerClass: 'col-checkbox', resizable: false, fixed: 'start'
    })
  }
  if (props.mode === 'finance') {
    columns.push(
      { key: 'receivable', label: '应收金额', width: 100, minWidth: 90, headerClass: 'number-column' },
      { key: 'received', label: '已收金额', width: 100, minWidth: 90, headerClass: 'number-column' },
      { key: 'outstanding', label: '未收金额', width: 100, minWidth: 90, headerClass: 'number-column' },
      { key: 'status', label: '状态', width: 90, minWidth: 80 }
    )
  } else {
    columns.push(
      { key: 'weight', label: '重量', width: 80 },
      { key: 'shipping-method', label: '发货方式', width: 100, minWidth: 80 },
      { key: 'tracking-number', label: '单号', width: 120, minWidth: 80 },
      { key: 'receipt', label: '回单', width: 64 },
      { key: 'freight', label: '运费', width: 100, minWidth: 80, headerClass: 'number-column' }
    )
  }
  columns.push(
    { key: 'remark', label: '备注', width: 120 },
    { key: 'actions', label: '操作', width: 112, headerClass: 'table-action-column', resizable: false, fixed: 'end' }
  )
  return columns
})

const orderedColumns = tableColumns
const columnCount = computed(() => orderedColumns.value.length)

const toLogisticsRow = shipment => ({
  ...shipment,
  id: `shipment:${shipment.id}`,
  shipmentId: shipment.id,
  order_number: shipment.shipment_no,
  date: shipment.shipped_date || shipment.created_at,
  status: 'shipped',
  goods_name: shipment.goods_description,
  logistics_no: [shipment.carrier_name, shipment.tracking_number].filter(Boolean).join('-')
})

const fetchOrdersData = async () => {
  const logisticsMode = props.mode === 'logistics'
  const changes = { receipts: new Map(), shipments: new Map() }
  orderChangesDuringLoad = changes
  loading.value = true
  try {
    const [salesResult, shipmentsResult, storesResult, productsResult, warehousesResult] = await Promise.allSettled([
      request.get('/orders'),
      logisticsMode ? request.get('/logistics-shipments') : Promise.resolve([]),
      getStores(true),
      request.get('/products/inventory'),
      request.get('/warehouses')
    ])
    if (orderChangesDuringLoad !== changes) return

    const storesData = Array.isArray(storesResult.value) ? storesResult.value : []
    accessibleStores.value = filterAccessibleOptions(storesData, userStore, 'store')
    if (
      filters.value.category &&
      !stores.value.some(store => filters.value.category === `${store.name}订单`)
    ) {
      filters.value.category = ''
    }

    if (Array.isArray(productsResult.value)) products.value = productsResult.value
    if (Array.isArray(warehousesResult.value)) warehouses.value = warehousesResult.value

    let salesRows = salesResult.reason?.response?.status === 403
      ? []
      : filterRecordsByScope(orders.value.filter(order => !order.shipmentId), userStore, 'store', getOrderStoreId)
    if (Array.isArray(salesResult.value)) {
      const scopedOrders = filterRecordsByScope(
        salesResult.value,
        userStore,
        'store',
        getOrderStoreId
      )
      for (const order of scopedOrders) {
        const key = String(order.id)
        if (changes.receipts.has(key)) order.receipt_img_url = changes.receipts.get(key)
      }
      orderStore.setOrders(scopedOrders)
      salesRows = scopedOrders
    } else if (!logisticsMode) {
      throw salesResult.reason || new Error('销售订单数据格式无效')
    }

    if (logisticsMode) {
      const shipmentRows = Array.isArray(shipmentsResult.value)
        ? shipmentsResult.value.map(toLogisticsRow)
        : []
      const byId = new Map(shipmentRows.map(row => [row.id, row]))
      for (const [id, row] of changes.shipments) byId.set(id, row)
      for (const row of byId.values()) {
        if (changes.receipts.has(row.id)) row.receipt_img_url = changes.receipts.get(row.id)
      }
      orders.value = [
        ...salesRows.filter(order => ['completed', 'shipped'].includes(order.status)),
        ...byId.values()
      ]
      if (shipmentsResult.status === 'rejected') {
        showNotice('独立物流单加载失败，可刷新重试', 'error')
      } else if (salesResult.status === 'rejected' && salesResult.reason?.response?.status !== 403) {
        showNotice('销售订单的物流记录加载失败，可刷新重试', 'error')
      }
    } else {
      orders.value = salesRows
    }
    const availableIds = new Set(visibleOrders.value.map(order => order.id))
    selectedOrders.value = selectedOrders.value.filter(id => availableIds.has(id))
  } catch (error) {
    if (orderChangesDuringLoad === changes) {
      console.error('获取订单失败:', error)
      orders.value = []
    }
  } finally {
    if (orderChangesDuringLoad === changes) {
      orderChangesDuringLoad = null
      loading.value = false
      await openNotificationOrderFromRoute()
    }
  }
}

const formatDate = (order) => {
  const date = order.date || ''
  return date ? date.substring(0, 10) : '-'
}

const sortableOrderDate = order => {
  const date = order.date || ''
  // 独立物流单按发货日期排序，同一天再按录入时间排序。
  return order.shipmentId && order.shipped_date
    ? date + (order.created_at?.slice(10) || '')
    : date
}

// 格式化日期时间
const formatDateTime = (datetime) => {
  if (!datetime) return '-'
  try {
    const date = new Date(datetime)
    return date.toLocaleString('zh-CN', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false
    })
  } catch (e) {
    return datetime.substring(0, 19).replace('T', ' ')
  }
}

// 获取分类文本
const getCategoryText = (order) => {
  return getStoreName(order) + '订单'
}

const getOrderPartyName = order => order.shipmentId ? order.sender_name : order.order_client

// 获取发货方式文本
const getShippingMethodText = (order) => {
  const methodMap = { 0: '物流', 1: '零担快运', 2: '快递', 3: '专车', 4: '其它' }

  if (order.shipping_method !== undefined && order.shipping_method !== '') {
    let method = methodMap[order.shipping_method] || '其它'
    if (order.shipping_method === 4 && order.shipping_custom) {
      method = order.shipping_custom
    }
    return method
  } else if (order.logistics_type) {
    return order.logistics_type
  }
  return '未选择'
}

// 检查是否有回单
const hasReceipt = (order) => {
  return order.receipt_img_url && String(order.receipt_img_url).trim() !== ''
}

// 计算过滤后的订单
const filteredOrders = computed(() => {
  let result = [...visibleOrders.value]

  // 关键词搜索（扩展支持新字段）
  if (filters.value.keyword) {
    const keyword = filters.value.keyword.trim().toLowerCase()
    result = result.filter(order => {
      // 订单ID
      if (String(order.id).toLowerCase().includes(keyword)) return true

      // 订单编号（新订单）
      if (order.order_number && order.order_number.toLowerCase().includes(keyword)) return true

      // 客户名称
      if ((getOrderPartyName(order) || '').toLowerCase().includes(keyword)) return true

      // 联系人（新旧字段）
      if ((order.contact_person || '').toLowerCase().includes(keyword)) return true
      if ((order.receiver_name || '').toLowerCase().includes(keyword)) return true

      // 联系电话（新旧字段）
      if (String(order.contact_phone || '').toLowerCase().includes(keyword)) return true
      if (String(order.receiver_phone || '').toLowerCase().includes(keyword)) return true

      // 联系地址（新旧字段）
      if ((order.contact_address || '').toLowerCase().includes(keyword)) return true
      if ((order.receiver_address || '').toLowerCase().includes(keyword)) return true
      if ((order.sender_address || '').toLowerCase().includes(keyword)) return true

      // 工程项目（新订单）
      if (order.project_name && order.project_name.toLowerCase().includes(keyword)) return true

      // 商品名称（旧字段）
      if ((order.goods_name || '').toLowerCase().includes(keyword)) return true

      // 商品明细（新字段）
      if (order.order_goods && order.order_goods.length > 0) {
        const hasMatch = order.order_goods.some(item =>
          (item.goods_name || '').toLowerCase().includes(keyword)
        )
        if (hasMatch) return true
      }

      // 物流单号（物流模式）
      if (props.mode === 'logistics' && (order.logistics_no || '').toLowerCase().includes(keyword)) {
        return true
      }

      return false
    })
  }

  // 分类筛选
  if (filters.value.category) {
    result = result.filter(order => {
      const orderCategory = getCategoryText(order)
      return orderCategory === filters.value.category
    })
  }

  // 状态筛选
  if (filters.value.status) {
    result = result.filter(order => {
      return order.status === filters.value.status
    })
  }

  // 发货方式筛选（仅物流模式）
  if (props.mode === 'logistics' && filters.value.shippingMethods.length > 0) {
    result = result.filter(order => {
      const method = getShippingMethodText(order)
      const methodGroup = Number(order.shipping_method) === 4 ? '其它' : method
      return filters.value.shippingMethods.includes(methodGroup)
    })
  }

  // 日期筛选
  if (filters.value.startDate || filters.value.endDate) {
    result = result.filter(order => {
      const orderDate = formatDate(order)
      if (filters.value.startDate && orderDate < filters.value.startDate) return false
      if (filters.value.endDate && orderDate > filters.value.endDate) return false
      return true
    })
  }

  // 日期排序
  result.sort((a, b) => {
    const dateA = sortableOrderDate(a)
    const dateB = sortableOrderDate(b)

    if (sortOrder.value === 'desc') {
      return dateB.localeCompare(dateA) // 最近到远
    } else {
      return dateA.localeCompare(dateB) // 最远到近
    }
  })

  return result
})

const totalOrders = computed(() => filteredOrders.value.length)
const totalPages = computed(() => Math.max(1, Math.ceil(totalOrders.value / pageSize.value)))

// 分页后的订单数据
const paginatedOrders = computed(() => {
  if (showAll.value) {
    return filteredOrders.value
  }
  const start = (currentPage.value - 1) * pageSize.value
  const end = start + pageSize.value
  return filteredOrders.value.slice(start, end)
})

const pagedRecords = computed(() => paginatedOrders.value)
const mobileCardOrders = computed(() => mobileOrderDraft.value
  ? [mobileOrderDraft.value, ...paginatedOrders.value]
  : paginatedOrders.value)
const actionMenuOrder = computed(() =>
  paginatedOrders.value.find(order => order.id === openActionMenuOrderId.value) || null
)

watch(paginatedOrders, () => {
  closeActionMenu()
})

const pageStart = computed(() => filteredOrders.value.length ? (currentPage.value - 1) * pageSize.value + 1 : 0)
const pageEnd = computed(() => Math.min(currentPage.value * pageSize.value, filteredOrders.value.length))

const selectableOrders = computed(() => paginatedOrders.value)

const isAllSelected = computed(() => {
  return selectableOrders.value.length > 0 &&
    selectableOrders.value.every(order => selectedOrders.value.includes(order.id))
})

const isPagePartiallySelected = computed(() => {
  const selectedCount = selectableOrders.value.filter(order =>
    selectedOrders.value.includes(order.id)
  ).length
  return selectedCount > 0 && selectedCount < selectableOrders.value.length
})

// 计算当前页运费总额
const currentPageFreightTotal = computed(() => {
  return paginatedOrders.value.reduce((sum, order) => {
    return sum + getFreightTotal(order)
  }, 0)
})

// 方法
const isSelected = (orderId) => {
  return selectedOrders.value.includes(orderId)
}

// ========== 新旧字段兼容辅助函数 ==========

// 获取联系人
const getContactPerson = (order) => {
  return order.contact_person || order.receiver_name || '-'
}

// 获取联系电话
const getContactPhone = (order) => {
  return order.contact_phone || order.receiver_phone || '-'
}

// 获取联系地址
const getContactAddress = (order) => {
  return order.contact_address || order.receiver_address || '-'
}

const orderDetailContactFields = computed(() => {
  const order = selectedOrder.value
  if (!order) return []

  const fields = order.shipmentId ? [
    { label: '发货人', value: order.sender_name },
    { label: '发货地址', value: order.sender_address },
    { label: '收货人', value: getContactPerson(order) },
    { label: '收货电话', value: getContactPhone(order) }
  ] : [
    { label: '客户名称', value: order.order_client || '-' },
    { label: '收货人', value: getContactPerson(order) },
    { label: '联系电话', value: getContactPhone(order) }
  ]
  if (order.project_name) {
    fields.push({ label: '工程项目', value: order.project_name, copyable: false })
  }
  fields.push({ label: '收货地址', value: getContactAddress(order), maxLength: 6 })

  return fields.map(field => ({
    ...field,
    copyable: field.copyable !== false && !['', '-'].includes(String(field.value).trim())
  }))
})

// 手机号可点击拨打；占位符或带分机等非常规号码不生成链接
const getMobilePhoneHref = (order) => {
  const phone = String(getContactPhone(order)).replace(/[\s-]/g, '')
  return /^\+?\d{6,15}$/.test(phone) ? `tel:${phone}` : ''
}

const getTrackingLines = order => order.shipmentId
  ? [order.carrier_name, order.tracking_number].filter(Boolean)
  : String(order.logistics_no || '').split('-').filter(Boolean)

const getMobileGoodsItems = (order) => {
  if (Array.isArray(order.order_goods) && order.order_goods.length > 0) {
    return order.order_goods
  }
  return [{
    goods_name: order.goods_name || '-',
    spec: order.goods_spec || order.model || '',
    quantity: order.goods_quantity,
    price: order.goods_price ?? order.price
  }]
}

// 获取商品信息显示
const getGoodsDisplay = (order) => {
  // 1. 如果有 order_goods 数组（新订单）
  if (order.order_goods && order.order_goods.length > 0) {
    const first = order.order_goods[0]
    return order.order_goods.length > 1
      ? (first.goods_name || '-')
      : `${first.goods_name || '-'} ${first.spec || ''}`.trim()
  }
  // 2. 回退到旧字段
  return order.goods_name || '-'
}

const getGoodsCount = (order) => {
  return Array.isArray(order.order_goods) ? order.order_goods.length : 0
}

// 获取总重量
const getTotalWeight = (order) => {
  // 1. 如果有 order_goods 数组
  if (order.order_goods && order.order_goods.length > 0) {
    const total = order.order_goods.reduce((sum, item) => sum + (item.quantity || 0), 0)
    const unit = order.order_goods[0]?.unit || 'kg'
    return `${total}${unit}`
  }
  // 2. 回退到旧字段
  return order.goods_weight || '-'
}

// 获取件数
const getPackageCount = (order) => {
  const storedTotal = Number(order?.total_packages)
  if (
    order?.total_packages !== undefined &&
    order?.total_packages !== null &&
    Number.isFinite(storedTotal)
  ) {
    return `${storedTotal}件`
  }

  // 1. 如果有 order_goods 数组
  if (order.order_goods && order.order_goods.length > 0) {
    const total = order.order_goods.reduce((sum, item) => sum + (item.packages || 0), 0)
    return `${total}件`
  }
  // 2. 回退到旧字段
  return order.goods_quantity || '-'
}

// 桌面表格金额加千分位：¥10375.00 -> ¥10,375.00
const withThousands = (text) => String(text).replace(/\d(?=(\d{3})+\.)/g, '$&,')

// 仅用于控制桌面表格金额列颜色层级（零值弱化、欠款高亮）
const getAmountCellClass = (type, order) => {
  const rawText = type === 'receivable'
    ? getShouldReceive(order)
    : type === 'received'
      ? getCurrentPayment(order)
      : getCurrentDebt(order)
  const amount = Number(String(rawText).replace(/[¥,]/g, ''))
  if (!Number.isFinite(amount) || amount === 0) return 'amount-zero'
  if (type === 'outstanding') return amount > 0 ? 'amount-debt' : 'amount-received'
  if (type === 'received') return 'amount-received'
  return 'amount-receivable'
}

// 获取应收金额
const getShouldReceive = (order) => {
  if (order.should_receive !== undefined && order.should_receive !== null) {
    return `¥${order.should_receive.toFixed(2)}`
  }
  if (order.total_amount !== undefined && order.total_amount !== null) {
    return `¥${order.total_amount.toFixed(2)}`
  }
  return '-'
}

// 获取已收金额
const getCurrentPayment = (order) => {
  if (order.current_payment !== undefined && order.current_payment !== null) {
    const received = Number(order.current_payment || 0) +
      Number(order.balance_applied || 0)
    return `¥${received.toFixed(2)}`
  }
  return '-'
}

// 获取未收金额
const getCurrentDebt = (order) => {
  if (order.current_debt !== undefined && order.current_debt !== null) {
    return `¥${order.current_debt.toFixed(2)}`
  }
  // 如果没有 current_debt，尝试计算
  if (order.should_receive !== undefined && order.current_payment !== undefined) {
    const debt = order.should_receive -
      Number(order.current_payment || 0) -
      Number(order.balance_applied || 0)
    return `¥${debt.toFixed(2)}`
  }
  return '-'
}

// 判断是否为新订单（有商品明细）
const isNewOrder = (order) => {
  return Array.isArray(order?.order_goods) && order.order_goods.length > 0
}

// 新销售订单同时具备规范订单编号和商品明细，旧兼容数据不进入审核流程。
const isSalesOrder = (order) => {
  return Boolean(String(order?.order_number || '').trim()) && isNewOrder(order)
}

const isOrderAudited = (order) => Number(order?.audit_state) === 1
const isSalesOrderLocked = (order) => isSalesOrder(order) && isOrderAudited(order)
const hasShippedSalesStock = order => order.stock_state === 'shipped'
  || (order.stock_state === 'needs_review' && order.status === 'shipped')
const canDeleteOrder = (order) =>
  canDeleteSalesOrders.value && !isSalesOrderLocked(order) && !hasShippedSalesStock(order)

// 根据 product_id 查找商品名称
const getProductNameById = (productId) => {
  if (!productId) return '-'
  const product = products.value.find(p => p.id === productId)
  return product ? product.name : `商品#${productId}`
}

// 获取商品明细的商品名称（兼容空 goods_name）
const getGoodsItemName = (item) => {
  // 1. 优先使用 goods_name
  if (item.goods_name && item.goods_name.trim()) {
    return item.goods_name
  }
  // 2. 回退到通过 product_id 查找
  if (item.product_id) {
    return getProductNameById(item.product_id)
  }
  // 3. 都没有，返回默认值
  return '-'
}

const getGoodsItemSpec = (item) => {
  return item?.spec || item?.model || '-'
}

const getGoodsItemVariant = item => item?.variant_name || item?.variantName || item?.attribute || '无'

const formatMobileMoney = (value) => {
  if (value === undefined || value === null || value === '') return '-'
  const amount = Number(value)
  return Number.isFinite(amount) ? amount.toFixed(2) : '-'
}

const hasMobileTax = (order) => {
  return Boolean(order.tax_enabled) || getMobileGoodsItems(order).some(item =>
    Number(item.tax_rate ?? item.taxRate) > 0 ||
    Number(item.tax_included_price ?? item.taxIncludedPrice) > 0 ||
    Number(item.total_amount ?? item.totalAmount) > 0
  ) || Number(order.tax_amount) > 0
}

const getMobileGoodsPrice = (order, item) => {
  return hasMobileTax(order) ? (item.tax_included_price ?? item.taxIncludedPrice) : item.price
}

const getMobileGoodsAmount = (order, item) => {
  const amount = hasMobileTax(order) ? (item.total_amount ?? item.totalAmount) : item.amount
  if (amount !== undefined && amount !== null && amount !== '') {
    return formatMobileMoney(amount)
  }
  const price = getMobileGoodsPrice(order, item)
  if ([item.quantity, price].some(value => value === undefined || value === null || value === '')) {
    return '-'
  }
  return formatMobileMoney(Number(item.quantity) * Number(price))
}

// 计算合计件数
const calculateTotalPackages = (order) => {
  const storedTotal = Number(order?.total_packages)
  if (
    order?.total_packages !== undefined &&
    order?.total_packages !== null &&
    Number.isFinite(storedTotal)
  ) {
    return storedTotal
  }

  if (!order || !Array.isArray(order.order_goods)) return 0
  return order.order_goods.reduce((total, item) => {
    return total + (Number(item.packages) || 0)
  }, 0)
}

// 详情弹窗沿用订单头上的可编辑合计
const getDetailTotalPackages = (order) => calculateTotalPackages(order)

// 计算合计数量
const calculateTotalQuantity = (order) => {
  if (!order || !Array.isArray(order.order_goods)) return '0'
  const total = order.order_goods.reduce((sum, item) => {
    return sum + (Number(item.quantity) || 0)
  }, 0)
  return Number.isInteger(total) ? total.toString() : total.toFixed(2)
}

// 计算小计（不含税）
const calculateSubtotal = (order) => {
  if (!order || !Array.isArray(order.order_goods)) return '0.00'
  const subtotal = order.order_goods.reduce((sum, item) => {
    return sum + (Number(item.amount) || 0)
  }, 0)
  return subtotal.toFixed(2)
}

// 计算含税总额
const calculateTotalAmount = (order) => {
  if (!order || !Array.isArray(order.order_goods)) return '0.00'
  const total = order.order_goods.reduce((sum, item) => {
    return sum + (Number(item.total_amount) || 0)
  }, 0)
  return total.toFixed(2)
}

const getItemTaxAmount = (item) => {
  const totalAmount = Number(item?.total_amount) || 0
  if (totalAmount === 0) return 0

  return totalAmount - (Number(item?.amount) || 0)
}

const calculateItemTaxAmount = (item) => getItemTaxAmount(item).toFixed(2)

const formatItemTaxRate = (item) => {
  const taxRate = Number(item?.tax_rate) || 0
  return `${Number.isInteger(taxRate) ? taxRate : taxRate.toFixed(2)}%`
}

// 计算税额
const calculateTaxAmount = (order) => {
  if (!order || !Array.isArray(order.order_goods)) return '0.00'
  const tax = order.order_goods.reduce((sum, item) => {
    return sum + getItemTaxAmount(item)
  }, 0)
  return tax.toFixed(2)
}

const goodsPreviewId = useId()
const goodsPreview = ref(null)

const goodsPreviewItems = computed(() => {
  const order = goodsPreview.value?.order
  if (!order) return []
  if (isNewOrder(order)) return order.order_goods
  if (!order.goods_name && !order.goods_quantity && !order.goods_weight) return []
  return [{
    goods_name: order.goods_name,
    spec: order.goods_spec || order.model,
    unit: order.goods_unit,
    packages: order.total_packages ?? order.goods_quantity,
    quantity: order.goods_weight,
    price: order.goods_price ?? order.price
  }]
})

const goodsPreviewTotals = computed(() => {
  const order = goodsPreview.value?.order
  if (!isNewOrder(order)) return null
  return {
    packages: calculateTotalPackages(order),
    quantity: calculateTotalQuantity(order),
    subtotal: calculateSubtotal(order),
    tax: calculateTaxAmount(order),
    total: calculateTotalAmount(order)
  }
})

const goodsPreviewLines = computed(() => goodsPreviewItems.value.slice(0, goodsPreview.value?.limit).map(item => {
  const spec = getGoodsItemSpec(item)
  const tax = getItemTaxAmount(item)
  return {
    name: getGoodsItemName(item),
    total: Number(item.total_amount) ? `¥${formatMobileMoney(item.total_amount)}` : '',
    details: [
      spec !== '-' && spec,
      `属性 ${getGoodsItemVariant(item)}`,
      item.quantity != null && item.quantity !== '' && `数量 ${item.quantity}${item.unit || ''}`,
      item.packages && `件数 ${item.packages}`
    ].filter(Boolean).join(' · '),
    amounts: [
      Number(item.price) && `单价 ¥${formatMobileMoney(item.price)}`,
      Number(item.amount) && `未税 ¥${formatMobileMoney(item.amount)}`,
      (Number(item.tax_rate) || tax) && `税 ${formatItemTaxRate(item)} ¥${tax.toFixed(2)}`
    ].filter(Boolean).join(' · ')
  }
}))

function closeGoodsPreview() {
  goodsPreview.value = null
}

function isPointerOnGoodsName(anchor, event) {
  return anchor.contains(document.elementFromPoint(event.clientX, event.clientY))
}

function trackGoodsPreviewPointer(event) {
  const anchor = goodsPreview.value?.anchor
  // The table layout can move cells, so the original element may miss mouseleave.
  if (anchor && !isPointerOnGoodsName(anchor, event)) closeGoodsPreview()
}

function openGoodsPreview(order, event) {
  if (loading.value || detailModalOpen.value) return

  const anchor = event.currentTarget
  if (event.type === 'focus' ? !anchor.matches(':focus-visible') : !isPointerOnGoodsName(anchor, event)) return

  const rect = anchor.getBoundingClientRect()
  const { clientWidth, clientHeight } = document.documentElement
  const edge = 8
  const gap = 4
  const width = Math.min(348, clientWidth - edge * 2)
  const below = clientHeight - rect.bottom - gap - edge
  const above = rect.top - gap - edge
  const maxItems = 4
  const rowHeight = 62
  const sectionHeight = 94
  const preferredHeight = sectionHeight + Math.max(1, Math.min(maxItems, getGoodsCount(order))) * rowHeight
  const openBelow = below >= preferredHeight || below >= above
  const availableHeight = openBelow ? below : above

  goodsPreview.value = {
    order,
    anchor,
    limit: Math.max(1, Math.min(maxItems, Math.floor((availableHeight - sectionHeight) / rowHeight))),
    position: {
      width: `${width}px`,
      left: `${Math.max(edge, Math.min(rect.left, clientWidth - width - edge))}px`,
      maxHeight: `${availableHeight}px`,
      ...(openBelow
        ? { top: `${rect.bottom + gap}px` }
        : { bottom: `${clientHeight - rect.top + gap}px` })
    }
  }
}

watch([paginatedOrders, loading, detailModalOpen], closeGoodsPreview)

const getWarehouseName = (warehouseId) => {
  if (!warehouseId) return ''
  return warehouses.value.find(warehouse => (
    String(warehouse.id) === String(warehouseId)
  ))?.name || ''
}

const normalizePrintLogisticsService = (value) => {
  if (Array.isArray(value)) {
    return value.filter(Boolean).join('、')
  }
  return String(value || '')
}

const getOrderPrintVariables = (order) => {
  if (!order) return {}

  const orderWarehouseName = order.warehouse_name || getWarehouseName(order.warehouse_id)
  const items = (Array.isArray(order.order_goods) ? order.order_goods : []).map((item, index) => ({
    index: index + 1,
    productId: item.product_id || item.productId || '',
    goodsName: getGoodsItemName(item),
    spec: item.spec || '',
    variantId: item.variant_id ?? item.variantId ?? 0,
    variantName: getGoodsItemVariant(item),
    attribute: getGoodsItemVariant(item),
    unit: item.unit || '',
    warehouseId: item.warehouse_id || item.warehouseId || order.warehouse_id || '',
    warehouseName: item.warehouse_name ||
      item.warehouseName ||
      getWarehouseName(item.warehouse_id || item.warehouseId) ||
      orderWarehouseName,
    packages: Number(item.packages) || 0,
    quantity: Number(item.quantity) || 0,
    price: Number(item.price) || 0,
    taxRate: Number(item.tax_rate ?? item.taxRate) || 0,
    taxIncludedPrice: Number(item.tax_included_price ?? item.taxIncludedPrice) || 0,
    amount: Number(item.amount) || 0,
    totalAmount: Number(item.total_amount ?? item.totalAmount) || 0,
    remark: item.remark || ''
  }))
  const firstItem = items[0] || {}
  const currentPayment = Number(order.current_payment) || 0
  const balanceApplied = Number(order.balance_applied) || 0
  const shouldReceive = Number(order.should_receive ?? order.total_amount) || 0
  const currentDebt = order.current_debt !== undefined && order.current_debt !== null
    ? Number(order.current_debt) || 0
    : shouldReceive - currentPayment - balanceApplied

  return {
    ...firstItem,
    storeId: order.store_id || '',
    storeName: getStoreName(order),
    customerId: order.customer_id || '',
    customerName: order.order_client || '',
    warehouseId: order.warehouse_id || '',
    warehouseName: orderWarehouseName || firstItem.warehouseName || '',
    orderDate: formatDate(order) === '-' ? '' : formatDate(order),
    orderNumber: order.order_number || String(order.id || ''),
    orderNo: order.order_number || String(order.id || ''),
    contactPerson: getContactPerson(order) === '-' ? '' : getContactPerson(order),
    contactPhone: getContactPhone(order) === '-' ? '' : getContactPhone(order),
    contactAddress: getContactAddress(order) === '-' ? '' : getContactAddress(order),
    projectName: order.project_name || '',
    logisticsService: normalizePrintLogisticsService(order.logistics_service),
    goodsPackaging: order.goods_packaging || '',
    packaging: order.goods_packaging || '',
    salesPerson: order.sales_person || '',
    creator: order.creator || '',
    orderRemark: order.remark || '',
    taxEnabled: items.some(item => item.taxRate > 0),
    taxRate: Number(firstItem.taxRate) || 0,
    totalPackages: calculateTotalPackages(order),
    totalQuantity: Number(calculateTotalQuantity(order)) || 0,
    totalAmount: Number(order.subtotal_amount) || Number(calculateSubtotal(order)) || 0,
    totalTaxAmount: Number(order.total_amount) || Number(calculateTotalAmount(order)) || 0,
    discountAmount: Number(order.discount_amount) || 0,
    otherFees: Number(order.other_fees) || 0,
    settlementAccount: order.settlement_account || '',
    customerReceivable: Number(order.customer_receivable) || 0,
    shouldReceive,
    amountInWords: toChineseMoney(shouldReceive),
    currentPayment: currentPayment + balanceApplied,
    currentDebt,
    items
  }
}

const printOrderVariables = computed(() => getOrderPrintVariables(printTargetOrder.value))

const closePrintTemplateDialog = () => {
  printTemplateDialogOpen.value = false
  printTargetOrder.value = null
}

// 商品明细弹窗状态
const orderDetailVisible = ref(false)
const currentDetailOrder = ref(null)

// 打开订单详情弹窗
const openOrderDetail = (order) => {
  selectedOrder.value = order
  detailModalOpen.value = true
}

// 手机端订单卡片默认折叠为一行摘要，点击后展开明细；可同时展开多张
const expandedMobileOrderIds = ref(new Set())
const editingMobileOrderIds = ref(new Set())

const isMobileOrderDraft = id => mobileOrderDraft.value?.id === id
const isMobileOrderExpanded = (id) => isMobileOrderDraft(id) || expandedMobileOrderIds.value.has(id)
const isMobileOrderEditing = (id) => isMobileOrderDraft(id) || editingMobileOrderIds.value.has(id)

const stopMobileOrderEditing = (id) => {
  if (isMobileOrderDraft(id)) {
    mobileOrderDraft.value = null
    return
  }
  const next = new Set(editingMobileOrderIds.value)
  next.delete(id)
  editingMobileOrderIds.value = next
}

const handleMobileOrderSaved = (updatedOrder, sourceId) => {
  const accountId = userStore.id
  request.get('/products/inventory').then(data => {
    if (accountId === userStore.id && Array.isArray(data)) products.value = data
  }).catch(() => {})

  if (isMobileOrderDraft(sourceId)) {
    orders.value = [updatedOrder, ...orders.value.filter(order => order.id !== updatedOrder.id)]
    orderStore.applyOrderEvent({ action: 'created', order: updatedOrder })
    mobileOrderDraft.value = null
    handleReset()
    sortOrder.value = 'desc'
    currentPage.value = 1
    expandedMobileOrderIds.value = new Set([...expandedMobileOrderIds.value, updatedOrder.id])
    showNotice('订单新增成功')
    return
  }
  orders.value = orders.value.map(order => order.id === updatedOrder.id ? updatedOrder : order)
  orderStore.updateOrder(updatedOrder.id, updatedOrder)
  stopMobileOrderEditing(updatedOrder.id)
  showNotice('订单修改成功')
}

const toggleMobileOrder = (id) => {
  const next = new Set(expandedMobileOrderIds.value)
  if (!next.delete(id)) next.add(id)
  expandedMobileOrderIds.value = next
}

const clearNotificationOrderQuery = async () => {
  const query = { ...route.query }
  delete query.documentId
  delete query.documentNo
  await router.replace({
    name: route.name,
    params: route.params,
    query,
    hash: route.hash
  })
}

const openNotificationOrderFromRoute = async () => {
  if (props.mode !== 'finance' || loading.value) return

  const rawDocumentId = Array.isArray(route.query.documentId)
    ? route.query.documentId[0]
    : route.query.documentId
  const documentId = String(rawDocumentId || '').trim()
  if (!documentId) return

  const order = visibleOrders.value.find(item => String(item.id) === documentId)
  if (order) {
    openOrderDetail(order)
  } else {
    showNotice('未找到该待审核订单，请检查单据状态、门店状态及数据权限', 'error')
  }

  await clearNotificationOrderQuery()
}

// 关闭详情弹窗
const closeDetailModal = () => {
  detailModalOpen.value = false
  selectedOrder.value = null
  orderActionLoading.value = ''
  auditSlideVisible.value = false
  auditSlideValue.value = 0
}

// 显示商品明细弹窗
const showOrderDetail = (order) => {
  console.log('打开订单明细弹窗', order)
  console.log('订单编号:', order.order_number)
  console.log('商品明细:', order.order_goods)
  currentDetailOrder.value = order
  orderDetailVisible.value = true
  console.log('弹窗状态:', orderDetailVisible.value)
}

// 关闭商品明细弹窗
const closeOrderDetail = () => {
  console.log('关闭订单明细弹窗')
  orderDetailVisible.value = false
  currentDetailOrder.value = null
}

// ========== 原有方法 ==========

const toggleSelect = (orderId) => {
  selectedOrders.value = selectedOrders.value.includes(orderId)
    ? selectedOrders.value.filter(id => id !== orderId)
    : [...selectedOrders.value, orderId]
}

// 手机端平时不显示勾选框，点「选择」才进入多选，点「完成」退出并清空已选
const toggleMobileSelecting = () => {
  mobileSelecting.value = !mobileSelecting.value
  if (!mobileSelecting.value) selectedOrders.value = []
}

const toggleSelectAll = () => {
  const currentPageIds = selectableOrders.value.map(order => order.id)

  if (isAllSelected.value) {
    selectedOrders.value = selectedOrders.value.filter(
      orderId => !currentPageIds.includes(orderId)
    )
  } else {
    selectedOrders.value = [
      ...new Set([...selectedOrders.value, ...currentPageIds])
    ]
  }
}

const getCategoryColor = (category) => {
  const colors = {
    '绝缘订单': '#e3f2fd',
    '中固订单': '#fff3e0'
  }
  return colors[category] || '#f5f5f5'
}

const getShippingColor = (method) => {
  const colors = {
    '快递': '#e8f5e9',
    '物流': '#e3f2fd',
    '零担快运': '#e3f2fd',
    '专车': '#f3e5f5',
    '其它': '#f5f5f5'
  }
  return colors[method] || '#f5f5f5'
}

const handleFilter = () => {
  currentPage.value = 1
}

const handleReset = () => {
  filters.value = {
    keyword: '',
    category: '',
    status: '', // 重置状态筛选
    shippingMethods: [], // 改为数组
    startDate: '',
    endDate: ''
  }
}

// 获取各状态的订单数量（基于当前所有筛选后的订单）
const getStatusCount = (status) => {
  if (!status) {
    // 全部：返回应用了除状态外所有筛选条件的订单数
    return filteredOrders.value.length
  }

  // 特定状态：在当前筛选结果基础上再按状态过滤
  return filteredOrders.value.filter(order => order.status === status).length
}

// 获取各门店分类的订单数量
const getCategoryCount = (category) => {
  if (!category) return visibleOrders.value.length
  return visibleOrders.value.filter(order => getCategoryText(order) === category).length
}

const handleAdd = () => {
  if (props.mode === 'logistics') {
    if (!canManageShipments.value || loading.value) return
    if (!stores.value.length) {
      showNotice('当前账号没有可录入物流单的启用门店', 'error')
      return
    }
    const selectedStore = stores.value.find(store => filters.value.category === `${store.name}订单`)
    const initialStore = selectedStore || (stores.value.length === 1 ? stores.value[0] : null)
    const senderDefaults = {}
    for (const order of visibleOrders.value) {
      if (!order.shipmentId || order.shipmentId <= (senderDefaults[order.store_id]?.shipmentId ?? 0)) continue
      senderDefaults[order.store_id] = {
        shipmentId: order.shipmentId,
        sender_name: order.sender_name,
        sender_address: order.sender_address
      }
    }
    window.triggerShippedActionModal(null, 'create', {
      stores: stores.value,
      store_id: initialStore?.id ?? '',
      senderDefaults
    })
    return
  }
  if (!canCreateSalesOrders.value) return
  if (props.mode === 'finance' && window.matchMedia('(max-width: 780px)').matches) {
    if (mobileOrderDraft.value) {
      document.querySelector(`[data-order-editor-id="${mobileOrderDraft.value.id}"]`)?.scrollIntoView({ block: 'nearest' })
      showNotice('请先完成或取消当前新增订单')
      return
    }
    if (loading.value) {
      showNotice('订单数据正在加载，请稍后再试。', 'error')
      return
    }
    closeActionMenu()
    closeDetailModal()
    mobileCreateWizardOpen.value = true
    return
  }
  openOrderTask({ name: 'admin-sales-create' })
}

// 手机端新增按钮可以拖动，松手后吸附到最近的左右边缘，位置记在本地
const MOBILE_CREATE_FAB_POSITION_KEY = 'mobile-create-fab-position'
const MOBILE_CREATE_FAB_MARGIN = 12
const mobileCreateFab = ref(null)
const mobileCreateFabPosition = ref(null)
const mobileCreateFabDragging = ref(false)
let mobileCreateFabDrag = null
let mobileCreateFabMoved = false

const clampMobileCreateFab = ({ x, y }) => {
  const size = mobileCreateFab.value?.offsetWidth || 52
  const margin = MOBILE_CREATE_FAB_MARGIN
  return {
    x: Math.max(margin, Math.min(x, window.innerWidth - size - margin)),
    y: Math.max(margin, Math.min(y, window.innerHeight - size - margin))
  }
}

const mobileCreateFabStyle = computed(() => {
  const position = mobileCreateFabPosition.value
  if (!position) return undefined
  return { left: `${position.x}px`, top: `${position.y}px`, right: 'auto', bottom: 'auto' }
})

const handleMobileCreateFabPointerDown = event => {
  if (!event.isPrimary || event.button !== 0 || !mobileCreateFab.value) return
  const rect = mobileCreateFab.value.getBoundingClientRect()
  mobileCreateFabDrag = {
    pointerId: event.pointerId,
    x: event.clientX,
    y: event.clientY,
    left: rect.left,
    top: rect.top
  }
  mobileCreateFabMoved = false
  event.currentTarget.setPointerCapture(event.pointerId)
}

const handleMobileCreateFabPointerMove = event => {
  const drag = mobileCreateFabDrag
  if (!drag || event.pointerId !== drag.pointerId) return
  const dx = event.clientX - drag.x
  const dy = event.clientY - drag.y
  if (!mobileCreateFabMoved && Math.hypot(dx, dy) < 6) return
  mobileCreateFabMoved = true
  mobileCreateFabDragging.value = true
  mobileCreateFabPosition.value = clampMobileCreateFab({ x: drag.left + dx, y: drag.top + dy })
}

const handleMobileCreateFabPointerUp = event => {
  const drag = mobileCreateFabDrag
  if (!drag || event.pointerId !== drag.pointerId) return
  mobileCreateFabDrag = null
  if (event.currentTarget.hasPointerCapture(event.pointerId)) {
    event.currentTarget.releasePointerCapture(event.pointerId)
  }
  mobileCreateFabDragging.value = false
  if (!mobileCreateFabMoved || !mobileCreateFabPosition.value) return
  const size = mobileCreateFab.value?.offsetWidth || 52
  const { y } = mobileCreateFabPosition.value
  const snapLeft = mobileCreateFabPosition.value.x + size / 2 < window.innerWidth / 2
  mobileCreateFabPosition.value = clampMobileCreateFab({
    x: snapLeft ? 0 : window.innerWidth,
    y
  })
  localStorage.setItem(MOBILE_CREATE_FAB_POSITION_KEY, JSON.stringify({
    side: snapLeft ? 'left' : 'right',
    ratio: y / window.innerHeight
  }))
}

const handleMobileCreateFabClick = () => {
  // 拖动结束时会触发一次 click，这次不算新增
  if (mobileCreateFabMoved) {
    mobileCreateFabMoved = false
    return
  }
  handleAdd()
}

const restoreMobileCreateFabPosition = () => {
  try {
    const saved = JSON.parse(localStorage.getItem(MOBILE_CREATE_FAB_POSITION_KEY) || 'null')
    if (!saved || !['left', 'right'].includes(saved.side) || !Number.isFinite(saved.ratio)) return
    mobileCreateFabPosition.value = clampMobileCreateFab({
      x: saved.side === 'left' ? 0 : window.innerWidth,
      y: saved.ratio * window.innerHeight
    })
  } catch {
    localStorage.removeItem(MOBILE_CREATE_FAB_POSITION_KEY)
  }
}

const startMobileOrderDraft = async setup => {
  if (!canCreateSalesOrders.value || props.mode !== 'finance' || mobileOrderDraft.value) return
  mobileOrderDraft.value = {
    id: `mobile-new-${++mobileDraftSequence}`,
    type: 1, status: 'pending', audit_state: 0,
    store_id: setup.store.id, store_name: setup.store.name,
    customer_id: setup.customer.id, order_client: setup.customer.customerName || setup.customer.name || '',
    warehouse_id: setup.warehouse.id, warehouse_name: setup.warehouse.name,
    date: setup.orderDate, order_date: setup.orderDate, order_number: '',
    contact_person: setup.customer.contactPerson || '', contact_phone: setup.customer.phone || '',
    contact_address: setup.customer.address || '',
    project_name: setup.projectName, goods_packaging: setup.packaging,
    logistics_service: setup.logisticsService, sales_person: setup.salesPerson,
    settlement_account: setup.settlementAccount, creator: String(userStore.name || userStore.username || ''),
    tax_enabled: setup.taxEnabled, tax_rate: setup.taxRate,
    remark: '', discount_amount: 0, other_fees: 0, current_payment: 0,
    should_receive: 0, current_debt: 0, total_packages: 0, order_goods: []
  }
  mobileCreateWizardOpen.value = false
  await nextTick()
  document.querySelector(`[data-order-editor-id="${mobileOrderDraft.value?.id}"]`)?.scrollIntoView({ block: 'nearest' })
}

const canEditLogistics = order => !order.shipmentId || canManageShipments.value

const handleEdit = (order) => {
  if (!canEditLogistics(order)) return
  closeDetailModal()
  const record = { ...order, store_name: getStoreName(order) }
  if (order.shipmentId) {
    const storeId = getOrderStoreId(order)
    const currentStore = accessibleStores.value.find(store => store.id === storeId)
    record.stores = stores.value
    if (currentStore?.status !== 'active') {
      const name = currentStore ? `${currentStore.name}（当前门店）` : `当前门店 #${storeId}`
      record.stores = [{ id: storeId, name }, ...stores.value]
    }
  }
  window.triggerShippedActionModal(order.id, 'edit', record)
}

// 手机端在订单卡片中编辑，桌面端继续使用完整编辑页面。
const handleEditOrder = async (order) => {
  if (!canEditSalesOrders.value || !isSalesOrder(order) || isOrderAudited(order)) return
  closeDetailModal()
  if (window.matchMedia('(max-width: 780px)').matches) {
    const orderIndex = filteredOrders.value.findIndex(item => item.id === order.id)
    if (orderIndex >= 0 && !showAll.value) {
      currentPage.value = Math.floor(orderIndex / pageSize.value) + 1
    }
    expandedMobileOrderIds.value = new Set([...expandedMobileOrderIds.value, order.id])
    editingMobileOrderIds.value = new Set([...editingMobileOrderIds.value, order.id])
    await nextTick()
    document.querySelector(`[data-order-editor-id="${order.id}"]`)?.scrollIntoView({ block: 'nearest' })
    return
  }
  openOrderTask({ name: 'admin-sales-edit', params: { id: order.id } })
}

// 打印订单
const handlePrintOrder = (order) => {
  if (order.shipmentId) return
  if (!canPrintSalesOrders.value) return
  if (isNewOrder(order)) {
    printTargetOrder.value = order
    printTemplateDialogOpen.value = true
  } else {
    // 旧订单：显示提示信息
    showNotice('该订单为旧格式订单，不支持打印功能', 'error')
  }
}

// 复制新格式销售订单：进入新增页并由表单重新生成订单编号
const handleCopySalesOrder = (order) => {
  if (!canCreateSalesOrders.value) return
  openOrderTask(
    {
      name: 'admin-sales-create',
      query: { copyFrom: String(order.id) }
    }
  )
}

const openOrderTask = (location) => {
  // 新增和修改只保留一个任务，后打开的页面替换原草稿。
  orderDraftStore.clearDraft()
  router.push(location)
}

// 计算运费总额
const getFreightTotal = (order) => {
  if (!order.freight_costs || !Array.isArray(order.freight_costs)) {
    return 0
  }
  return order.freight_costs.reduce((sum, item) => {
    return sum + (Number(item.amount) || 0)
  }, 0)
}

// 显示运费明细
const freightDetailVisible = ref(false)
const freightDetailData = ref(null)

const showFreightDetail = (order) => {
  if (!order.freight_costs || order.freight_costs.length === 0) {
    return
  }
  freightDetailData.value = {
    orderId: order.shipmentId ? order.order_number : order.id,
    orderClient: getOrderPartyName(order),
    standalone: Boolean(order.shipmentId),
    costs: order.freight_costs,
    total: getFreightTotal(order)
  }
  freightDetailVisible.value = true
}

const closeFreightDetail = () => {
  freightDetailVisible.value = false
  freightDetailData.value = null
}

// 判断订单是否已录入物流单号
const hasLogistics = (order) => {
  if (order.shipmentId) return true
  const logistics = order.logistics_no || ''
  return logistics &&
         logistics !== '暂未录入单号' &&
         logistics !== '无单号记录' &&
         logistics !== '暂无记录'
}

const loadLogisticsCopySettings = async bindingTarget => {
  if (logisticsCopySettingsCache.has(bindingTarget)) {
    return logisticsCopySettingsCache.get(bindingTarget)
  }
  if (logisticsCopySettingsRequests.has(bindingTarget)) {
    return logisticsCopySettingsRequests.get(bindingTarget)
  }

  const version = logisticsCopySettingsVersion
  const requestPromise = resolveLogisticsCopySettings(bindingTarget)
    .then(settings => {
      if (!settings?.success) {
        throw new Error(settings?.message || '读取复制字段设置失败')
      }
      if (settings.data?.fields !== null && !Array.isArray(settings.data?.fields)) {
        throw new Error('复制字段设置数据格式不正确')
      }
      const fields = settings.data?.fields === null
        ? getDefaultLogisticsCopyFields()
        : normalizeLogisticsCopyFields(settings.data?.fields)
      if (version !== logisticsCopySettingsVersion) {
        throw new Error('复制配置已更新，请重新点击复制')
      }
      logisticsCopySettingsCache.set(bindingTarget, fields)
      return fields
    })
    .finally(() => {
      if (logisticsCopySettingsRequests.get(bindingTarget) === requestPromise) {
        logisticsCopySettingsRequests.delete(bindingTarget)
      }
    })
  logisticsCopySettingsRequests.set(bindingTarget, requestPromise)
  return requestPromise
}

const refreshLogisticsCopySettings = () => {
  logisticsCopySettingsVersion++
  logisticsCopySettingsCache.clear()
  logisticsCopySettingsRequests.clear()
  const target = props.mode === 'finance' ? 'order-info' : 'logistics-info'
  void loadLogisticsCopySettings(target).catch(error => {
    console.warn('预加载复制字段设置失败:', error)
  })
}

const copyOrderText = async text => {
  const copied = await copyToClipboard(text)
  showCopyMessage(copied ? '复制成功' : '复制失败，请手动复制', copied ? 'success' : 'error')
}

const copyRecipientInfo = order => {
  const [name, phone, address] = [
    getContactPerson(order),
    getContactPhone(order),
    getContactAddress(order)
  ].map(value => value === '-' ? '' : String(value).trim())
  if (!name && !phone && !address) {
    showCopyMessage('暂无收货信息可复制', 'error')
    return
  }
  return copyOrderText(`姓名：${name}  电话：${phone}  地址：${address}`)
}

const copyOrderDetailValue = (event, maxLength) => {
  // 点击由键盘或辅助技术触发时，detail 为 0。
  if (event.type === 'click' && event.detail !== 0) return

  const text = event.currentTarget.textContent.trim()
  if (!text || text === '-') return

  return copyOrderText(maxLength ? Array.from(text).slice(0, maxLength).join('') : text)
}

// 复制字段配置异步读取，剪贴板写入必须在点击事件同步阶段发起，以兼容 iOS Safari。
const handleCopyOrderInfo = async (order, bindingTarget = 'logistics-info') => {
  if (order.shipmentId) {
    return copyOrderText([
      `物流单：${order.order_number}`,
      `发货人：${order.sender_name}`,
      `发货地址：${order.sender_address}`,
      `收货人：${order.receiver_name}`,
      order.receiver_phone && `收货电话：${order.receiver_phone}`,
      `收货地址：${order.receiver_address}`,
      `物品信息：${order.goods_description}`,
      `发货方式：${getShippingMethodText(order)}`,
      order.carrier_name && `承运商：${order.carrier_name}`,
      order.tracking_number && `运单号：${order.tracking_number}`,
      order.remark && `备注：${order.remark}`
    ].filter(Boolean).join('\n'))
  }
  try {
    const formatText = fields => formatLogisticsOrderForCopy(order, {
      storeName: getStoreName(order),
      printVariables: getOrderPrintVariables(order),
      fields
    })
    const cachedFields = logisticsCopySettingsCache.get(bindingTarget)
    let textToCopy
    let textPromise
    let clipboardWrite
    if (cachedFields) {
      textToCopy = formatText(cachedFields)
      try {
        if (window.isSecureContext && navigator.clipboard?.writeText) {
          clipboardWrite = navigator.clipboard.writeText(textToCopy)
        } else if (copyTextWithExecCommand(textToCopy)) {
          showCopyMessage('复制成功')
          return
        } else {
          throw new Error('当前浏览器未允许复制，请使用 HTTPS 或系统浏览器重试')
        }
      } catch (error) {
        if (copyTextWithExecCommand(textToCopy)) {
          showCopyMessage('复制成功')
          return
        }
        throw error
      }
    } else {
      textPromise = loadLogisticsCopySettings(bindingTarget).then(formatText)
      if (window.isSecureContext && navigator.clipboard?.write && typeof ClipboardItem === 'function') {
        // WebKit accepts promised data, but write() must start in the original click stack.
        const blobPromise = textPromise.then(text => new Blob([text], { type: 'text/plain' }))
        void blobPromise.catch(() => {})
        try {
          clipboardWrite = navigator.clipboard.write([
            new ClipboardItem({ 'text/plain': blobPromise })
          ])
        } catch (error) {
          clipboardWrite = Promise.reject(error)
        }
      } else {
        await textPromise
        showNotice('复制内容已准备好，请再次点击复制', 'info')
        return
      }
    }

    try {
      await clipboardWrite
      showCopyMessage('复制成功')
    } catch (error) {
      if (textPromise) textToCopy = await textPromise
      if (copyTextWithExecCommand(textToCopy)) {
        showCopyMessage('复制成功')
      } else {
        console.error('复制失败:', error)
        showNotice('复制失败，请手动复制', 'error')
      }
    }
  } catch (error) {
    console.error('复制失败:', error)
    showNotice(error.response?.data?.message || error.message || '复制失败，请重试', 'error')
  }
}

const handleReceiptClick = (order) => {
  if (hasReceipt(order)) window.triggerShippedActionModal(order.id, 'view_receipt', order)
}

const updateOrderReceipt = ({ orderId, imageUrl }) => {
  const id = String(orderId)
  orderChangesDuringLoad?.receipts.set(id, imageUrl)
  const order = orders.value.find(item => String(item.id) === id)
  if (order) order.receipt_img_url = imageUrl
  if (selectedOrder.value && String(selectedOrder.value.id) === id) {
    selectedOrder.value.receipt_img_url = imageUrl
  }
}

const updateLogisticsShipment = ({ shipment, created }) => {
  if (props.mode !== 'logistics') return
  const row = toLogisticsRow(shipment)
  orderChangesDuringLoad?.shipments.set(row.id, row)
  orders.value = [row, ...orders.value.filter(item => item.id !== row.id)]
  if (!created) {
    currentPage.value = Math.min(currentPage.value, totalPages.value)
    return
  }
  const index = filteredOrders.value.findIndex(item => item.id === row.id)
  if (index < 0) {
    showNotice('物流单已保存，当前筛选条件下未显示该单据', 'info')
  } else if (!showAll.value) {
    currentPage.value = Math.floor(index / pageSize.value) + 1
  }
}

const handleShippingClick = (order) => {
  closeDetailModal()

  // 物流录入与订单审核相互独立
  window.triggerShippedActionModal(order.id, 'entry', { ...order, store_name: getStoreName(order) })
}

const handleLogisticsAction = (order) => {
  if (hasLogistics(order)) {
    handleEdit(order)
    return
  }
  handleShippingClick(order)
}

const canAuditOrder = (order) => {
  return canAuditSalesOrders.value &&
    isSalesOrder(order) &&
    order?.status === 'shipped' &&
    !isOrderAudited(order)
}

const hasRowMenuActions = (order) => (
  (props.mode === 'logistics' && canEditLogistics(order)) ||
  (
    props.mode === 'finance' &&
    (
      (canEditSalesOrders.value && isSalesOrder(order) && !isOrderAudited(order)) ||
      (canReopenSalesOrders.value && order.status === 'completed') ||
      canAuditOrder(order)
    )
  )
)

const canReverseAuditOrder = (order) => {
  return canReverseAuditSalesOrders.value &&
    isSalesOrder(order) &&
    order?.status === 'shipped' &&
    isOrderAudited(order)
}

const updateOrderAuditState = async (order, audited) => {
  if (!isSalesOrder(order) || order.status !== 'shipped') return

  const actionLabel = audited ? '审核' : '反审核'
  const nextStatusLabel = audited ? '已过帐' : getStatusText({ ...order, audit_state: 0 })
  if (!audited) {
    const confirmed = await requestConfirmation({
      title: `确认${actionLabel}`,
      message: `确定要${actionLabel}订单 ${order.order_number || order.id} 吗？`,
      confirmText: `确认${actionLabel}`,
      danger: true
    })
    if (!confirmed) {
      return
    }
  }

  orderActionLoading.value = audited ? 'audit' : 'reverse-audit'
  try {
    await request({
      url: `/orders/${order.id}`,
      method: 'PUT',
      data: {
        audit_state: audited ? 1 : 0
      }
    })

    await fetchOrdersData()
    selectedOrder.value = orders.value.find(item => item.id === order.id) || {
      ...order,
      audit_state: audited ? 1 : 0
    }
    if (audited) {
      selectedOrders.value = selectedOrders.value.filter(id => id !== order.id)
    }
    showNotice(`${actionLabel}成功，订单状态已更新为${nextStatusLabel}`)
  } catch (error) {
    console.error(`${actionLabel}订单失败:`, error)
    showNotice(
      error?.response?.data?.message || `${actionLabel}失败，请稍后重试`,
      'error'
    )
  } finally {
    orderActionLoading.value = ''
    if (audited) {
      closeAuditSlider()
    }
  }
}

const handleMobileAuditOrder = (order, event) => {
  if (!canAuditOrder(order) || orderActionLoading.value) return
  mobileAuditOrderId.value = order.id
  mobileAuditSlideValue.value = 0
  const card = event.currentTarget.closest('.mobile-order-card')
  nextTick(() => card?.querySelector('.mobile-audit-slider-input')?.focus({ preventScroll: true }))
}

const closeMobileAuditSlider = () => {
  if (orderActionLoading.value === 'audit') return
  mobileAuditOrderId.value = null
  mobileAuditSlideValue.value = 0
}

const handleMobileAuditSlideRelease = async order => {
  if (mobileAuditSlideValue.value < 95) {
    mobileAuditSlideValue.value = 0
    return
  }
  if (!canAuditOrder(order) || orderActionLoading.value) {
    closeMobileAuditSlider()
    return
  }
  mobileAuditSlideValue.value = 100
  await updateOrderAuditState(order, true)
  mobileAuditOrderId.value = null
  mobileAuditSlideValue.value = 0
}

const handleAuditOrder = () => {
  auditSlideValue.value = 0
  auditSlideVisible.value = true
  nextTick(() => {
    auditSlideInput.value?.focus()
  })
}

const closeAuditSlider = () => {
  if (orderActionLoading.value === 'audit') return
  auditSlideValue.value = 0
  auditSlideVisible.value = false
}

const handleAuditSlideRelease = async () => {
  if (auditSlideValue.value < 95) {
    auditSlideValue.value = 0
    return
  }

  auditSlideValue.value = 100
  const order = selectedOrder.value
  if (!order) {
    closeAuditSlider()
    return
  }
  await updateOrderAuditState(order, true)
}

const handleReverseAuditOrder = (order) => updateOrderAuditState(order, false)

// 点击发货方式标签 - 回单随时可上传或管理
const handleShippingTagClick = (order) => {
  if (order?.status === 'completed' || !hasLogistics(order)) {
    handleShippingClick(order)
    return
  }
  closeDetailModal()
  if (order.shipmentId && !canUploadReceipt.value) {
    if (hasReceipt(order)) handleReceiptClick(order)
    else showNotice('当前账号没有上传回单权限', 'error')
    return
  }
  window.triggerShippedActionModal(order.id, 'receipt', order)
}

// 复制单号
const copyLogisticsNo = (order) => {
  const value = order.shipmentId ? order.tracking_number || order.carrier_name : order.logistics_no
  if (value) return copyOrderText(value)
}

// 显示复制消息
const showCopyMessage = (text, type = 'success') => {
  showNotice(text, type)
}

// 切换排序
const toggleSort = () => {
  sortOrder.value = sortOrder.value === 'desc' ? 'asc' : 'desc'
  currentPage.value = 1
}

// 获取订单状态文本
const getStatusText = (order) => {
  if (isNewOrder(order) && isOrderAudited(order)) {
    return '已过帐'
  } else if (order.status === 'shipped') {
    return '已发货'
  } else if (order.status === 'completed') {
    return '已完成'
  } else {
    return '未完成'
  }
}

// 获取订单状态样式类
const getStatusClass = (order) => {
  if (isNewOrder(order) && isOrderAudited(order)) {
    return 'status-posted'
  } else if (order.status === 'shipped') {
    return 'status-shipped'
  } else if (order.status === 'completed') {
    return 'status-completed'
  } else {
    return 'status-pending'
  }
}

// 点击外部关闭下拉框
const handleClickOutside = (event) => {
  const target = event.target
  if (!target.closest('.shipping-method-filter')) {
    shippingDropdownOpen.value = false
  }
  if (!target.closest('.row-action-menu, .row-menu-trigger')) {
    closeActionMenu()
  }
}

const closeActionMenu = (restoreFocus = false) => {
  const trigger = actionMenuTrigger
  openActionMenuOrderId.value = null
  actionMenuTrigger = null
  if (restoreFocus && trigger?.isConnected) {
    nextTick(() => trigger.focus())
  }
}

const handleActionMenuScroll = () => {
  closeActionMenu()
  closeGoodsPreview()
}

const toggleActionMenu = (order, event) => {
  if (openActionMenuOrderId.value === order.id) {
    closeActionMenu()
    return
  }

  const trigger = event.currentTarget
  const rect = trigger.getBoundingClientRect()
  const menuWidth = 164
  const menuItemCount = props.mode === 'logistics'
    ? 1
    : Number(canEditSalesOrders.value && isSalesOrder(order) && !isOrderAudited(order)) +
      Number(canReopenSalesOrders.value && order.status === 'completed') +
      Number(canAuditOrder(order))
  const menuHeight = menuItemCount * 36 + 12
  actionMenuTrigger = trigger
  actionMenuStyle.value = {
    left: `${Math.max(8, Math.min(rect.right - menuWidth, window.innerWidth - menuWidth - 8))}px`,
    top: `${rect.bottom + menuHeight + 8 > window.innerHeight
      ? Math.max(8, rect.top - menuHeight - 6)
      : rect.bottom + 6}px`
  }
  openActionMenuOrderId.value = order.id
  nextTick(() => focusActionMenuItem(0))
}

const focusActionMenuItem = (index) => {
  const items = actionMenuElement.value?.querySelectorAll('[role="menuitem"]')
  if (!items?.length) return
  items[index < 0 ? items.length - 1 : index]?.focus({ preventScroll: true })
}

const moveActionMenuFocus = (direction) => {
  const items = actionMenuElement.value?.querySelectorAll('[role="menuitem"]')
  if (!items?.length) return
  const current = Array.from(items).indexOf(document.activeElement)
  items[(current + direction + items.length) % items.length]?.focus({ preventScroll: true })
}

const runActionMenuAction = (action, order) => {
  closeActionMenu()
  if (action === 'edit') handleEditOrder(order)
  if (action === 'reopen') handleUncompleteOrder(order)
  if (action === 'audit') openOrderDetail(order)
  if (action === 'logistics') handleLogisticsAction(order)
}

const handleUncompleteOrder = async (order) => {
  if (!canReopenSalesOrders.value) return
  if (!order || order.status !== 'completed') return
  const confirmed = await requestConfirmation({
    title: '确认撤销完成',
    message: `确定撤销订单 ${order.order_number || order.id} 的已完成状态吗？`,
    confirmText: '确认撤销',
    danger: true
  })
  if (!confirmed) return

  orderActionLoading.value = 'uncomplete'
  try {
    await request({
      url: `/orders/${order.id}`,
      method: 'PUT',
      data: { status: 'pending', stockRevision: order.stock_revision }
    })
    closeDetailModal()
    await fetchOrdersData()
    showNotice('已撤销完成，订单已恢复为未完成状态')
  } catch (error) {
    console.error('撤销已完成失败:', error)
    showNotice(
      error?.response?.data?.message || '撤销失败，请稍后重试',
      'error'
    )
  } finally {
    orderActionLoading.value = ''
  }
}

const handleForceComplete = async (order) => {
  if (!canCompleteSalesOrders.value) return
  if (!order) return
  if (order.status === 'completed') {
    showNotice('订单已完成，无需重复操作', 'info')
    return
  }

  const confirmMsg = `确定要强制完成订单 ${order.order_number || order.id} 吗？\n\n强制完成后订单状态将更新为已完成。`
  const confirmed = await requestConfirmation({
    title: '确认强制完成',
    message: confirmMsg,
    confirmText: '确认完成'
  })
  if (!confirmed) return

  orderActionLoading.value = 'force-complete'
  try {
    await request({
      url: `/orders/${order.id}`,
      method: 'PUT',
      data: { status: 'completed', stockRevision: order.stock_revision }
    })

    closeDetailModal()
    await fetchOrdersData()
    showNotice('订单已强制完成')
  } catch (error) {
    console.error('强制完成订单失败:', error)
    showNotice(
      error?.response?.data?.message || '操作失败，请稍后重试',
      'error'
    )
  } finally {
    orderActionLoading.value = ''
  }
}

const handleViewReceipt = (order) => {
  if (hasReceipt(order)) {
    console.log('查看回单', order)
  }
}

const handleDelete = async (order) => {
  if (!canDeleteSalesOrders.value) return
  if (isSalesOrderLocked(order)) {
    showNotice('已过账单据不可删除，请先反审核', 'error')
    return
  }
  if (hasShippedSalesStock(order)) {
    showNotice(order.stock_state === 'shipped' ? '销售单已出库，请先撤销发货' : '历史销售单需要先核对出库记录', 'error')
    return
  }
  const releaseNote = order.stock_state === 'reserved' ? '\n\n删除后会释放本单已预占的库存。' : ''
  const confirmMsg = `确定要删除订单 ${order.order_number || order.id} 吗？${releaseNote}`

  const confirmed = await requestConfirmation({
    title: '确认删除订单',
    message: confirmMsg,
    confirmText: '确定删除',
    danger: true
  })
  if (!confirmed) return

  try {
    await request({
      url: `/orders/${order.id}`,
      method: 'DELETE'
    })
    showNotice('删除成功' + (order.stock_state === 'reserved' ? '，预占库存已释放' : ''))
    closeDetailModal()
    selectedOrders.value = selectedOrders.value.filter(id => id !== order.id)
    await fetchOrdersData()
  } catch (error) {
    console.error('删除失败:', error)
    showNotice(
      '删除失败：' + (error?.response?.data?.message || error.message || '未知错误'),
      'error'
    )
  }
}

const handleBatchDelete = async () => {
  if (!canDeleteSalesOrders.value || loading.value || batchDeleting.value || !selectedOrders.value.length) return
  const mode = props.mode
  const accountId = userStore.id
  const selectedIds = new Set(selectedOrders.value)

  const selectedRecords = visibleOrders.value.filter(order => selectedIds.has(order.id))
  if (selectedRecords.length !== selectedIds.size) {
    showNotice('选中单据的数据尚未更新，请刷新列表后重试', 'error')
    return
  }
  const lockedOrders = selectedRecords.filter(isSalesOrderLocked)
  if (lockedOrders.length > 0) {
    showNotice(
      `选中的订单中有 ${lockedOrders.length} 个已过账单据，请先反审核`,
      'error'
    )
    return
  }
  if (selectedRecords.some(hasShippedSalesStock)) {
    showNotice('选中的单据有已发货销售单，请先确认出库状态，或取消选择这些单据。', 'error')
    return
  }

  const shipmentCount = selectedRecords.filter(order => order.shipmentId).length
  const salesCount = selectedRecords.length - shipmentCount
  const reservedOrderCount = selectedRecords.filter(order => order.stock_state === 'reserved').length
  const confirmMessage = [
    `确定要删除选中的 ${selectedRecords.length} 个订单吗？`,
    shipmentCount > 0 && `${shipmentCount} 个独立物流单及其回单将一并删除。`,
    mode === 'logistics' && salesCount > 0 && `${salesCount} 个销售来源订单也会从销售列表移除。`,
    reservedOrderCount > 0 && `其中 ${reservedOrderCount} 个销售单将释放已预占的库存。`
  ].filter(Boolean).join('\n')

  batchDeleting.value = true
  try {
    const confirmed = await requestConfirmation({
      title: '确认批量删除',
      message: confirmMessage,
      confirmText: '确定删除',
      danger: true
    })
    if (!confirmed || mode !== props.mode || accountId !== userStore.id || !canDeleteSalesOrders.value) return

    const results = await Promise.allSettled(
      selectedRecords.map(order =>
        request.delete(order.shipmentId ? `/logistics-shipments/${order.shipmentId}` : `/orders/${order.id}`)
      )
    )

    const failed = results.filter(result => result.status === 'rejected')
    const deletedRecords = selectedRecords.filter((_, index) => results[index].status === 'fulfilled')
    const deletedIds = new Set(deletedRecords.map(order => order.id))
    const currentSelection = orderSelectionStore.selectedIdsFor(mode, accountId)
    orderSelectionStore.setSelectedIds(mode, accountId, currentSelection.filter(id => !deletedIds.has(id)))
    if (accountId !== userStore.id) return

    for (const order of deletedRecords) {
      if (!order.shipmentId) orderStore.deleteOrder(order.id)
    }
    orders.value = orders.value.filter(order => !deletedIds.has(order.id))
    if (selectedOrder.value && deletedIds.has(selectedOrder.value.id)) closeDetailModal()

    if (failed.length > 0) {
      const message = failed[0].reason?.response?.data?.message || '请重试'
      showNotice(`已删除 ${deletedRecords.length} 项，${failed.length} 项删除失败。 ${message}`, 'error')
    } else {
      showNotice(`已删除 ${deletedRecords.length} 项` + (reservedOrderCount > 0 ? '，预占库存已释放' : ''))
    }

    if (deletedRecords.length) await fetchOrdersData()
  } finally {
    batchDeleting.value = false
  }
}

const getLogisticsExportDateRange = records => {
  const dates = records.map(formatDate).filter(date => date !== '-').sort()
  const startDate = filters.value.startDate || dates[0] || ''
  const endDate = filters.value.endDate || dates.at(-1) || ''
  const format = value => {
    const [year, month, day] = value.split('-')
    return year && month && day ? `${year}年${Number(month)}月${Number(day)}日` : value
  }
  if (startDate && endDate) return `${format(startDate)}-${format(endDate)}`
  return format(startDate || endDate)
}

const exportConfiguredLogisticsOrders = async settings => {
  if (loading.value || logisticsExportBusy.value) return
  const records = filteredOrders.value
  if (records.length === 0) {
    showNotice('暂无可导出的物流记录', 'info')
    return
  }

  logisticsExportBusy.value = true
  const identities = records.map(order => ({
    type: order.shipmentId ? 'shipment' : 'order',
    id: order.shipmentId || order.id
  }))
  try {
    const response = await request.post('/logistics-shipments/export', {
      records: identities,
      settings,
      dateRange: getLogisticsExportDateRange(records)
    }, { params: { activeStoresOnly: 1 }, responseType: 'blob' })
    const blob = response instanceof Blob ? response : new Blob([response], {
      type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `运费记录单-${new Date().toISOString().slice(0, 10).replaceAll('-', '')}.xlsx`
    document.body.append(link)
    link.click()
    link.remove()
    URL.revokeObjectURL(url)
    showNotice(`已导出当前筛选物流记录，共 ${records.length} 条`)
    logisticsExportDialogVisible.value = false
  } catch (error) {
    let message = error?.response?.data?.error || error?.response?.data?.message
    if (!message && error?.response?.data instanceof Blob) {
      try {
        const payload = JSON.parse(await error.response.data.text())
        message = payload.error || payload.message
      } catch {
        message = ''
      }
    }
    showNotice(message || '导出失败，请重试', 'error')
  } finally {
    logisticsExportBusy.value = false
  }
}

const handleExport = () => {
  if (props.mode === 'logistics') {
    if (loading.value || logisticsExportBusy.value) return
    logisticsExportDialogVisible.value = true
    return
  }
  if (props.mode === 'finance' && !canExportSalesOrders.value) return
  if (loading.value) return
  salesExportDialogVisible.value = true
}

const exportSalesOrders = settings => {
  if (loading.value || salesExportBusy.value || !canExportSalesOrders.value) return
  // 与页面共用筛选和排序结果，导出范围不经过分页切片。
  const records = filteredOrders.value
  if (records.length === 0) {
    showNotice('暂无可导出的订单', 'info')
    return
  }

  salesExportBusy.value = true
  try {
    const toNumber = value => {
      const number = Number(value)
      return Number.isFinite(number) ? number : 0
    }
    const getReceivable = order => toNumber(order.should_receive ?? order.total_amount)
    const getReceived = order =>
      Number((toNumber(order.current_payment) + toNumber(order.balance_applied)).toFixed(2))
    const allColumns = [
      { key: 'serial', title: '序号', width: 8, value: (order, item, orderIndex) => orderIndex + 1 },
      { key: 'orderNumber', title: '订单编号', width: 22, value: order => String(order.order_number || order.id) },
      { key: 'date', title: '日期', width: 12, value: formatDate },
      { key: 'customer', title: '客户', width: 20, value: order => getOrderPartyName(order) || '' },
      { key: 'receiver', title: '收货人', width: 14, value: getContactPerson },
      { key: 'phone', title: '电话', width: 18, value: order => String(getContactPhone(order)) },
      { key: 'address', title: '地址', width: 40, value: getContactAddress },
      {
        key: 'goods',
        title: '货物',
        width: 40,
        itemColumn: true,
        value: (order, item) => item
          ? [
            getGoodsItemName(item),
            item.spec || item.model || ''
          ].filter(Boolean).join(' ')
          : order.goods_name || ''
      },
      {
        key: 'quantity',
        title: '数量',
        width: 14,
        itemColumn: true,
        value: (order, item) => item?.quantity != null && item.quantity !== ''
          ? toNumber(item.quantity)
          : ''
      },
      { key: 'unit', title: '单位', width: 10, itemColumn: true, value: (order, item) => item?.unit || '' },
      {
        key: 'unitPrice',
        title: '单价',
        width: 14,
        itemColumn: true,
        value: (order, item) => item?.price != null && item.price !== ''
          ? toNumber(item.price)
          : ''
      },
      {
        key: 'amount',
        title: '金额',
        width: 14,
        itemColumn: true,
        value: (order, item) => item?.price != null && item?.quantity != null
          ? Number((toNumber(item.price) * toNumber(item.quantity)).toFixed(2))
          : ''
      },
      { key: 'totalAmount', title: '合计金额', width: 16, value: getReceivable }
    ]

    allColumns.push(
      { key: 'receivable', title: '应收金额', width: 16, value: getReceivable },
      { key: 'received', title: '已收金额', width: 16, value: getReceived },
      {
        key: 'unreceived',
        title: '未收金额',
        width: 16,
        value: order => order.current_debt != null
          ? toNumber(order.current_debt)
          : Number((getReceivable(order) - getReceived(order)).toFixed(2))
      },
      { key: 'status', title: '状态', width: 12, value: getStatusText },
      { key: 'remark', title: '备注', width: 40, value: order => order.remark || '' }
    )
    const hidden = new Set(settings.hiddenKeys || [])
    const columnMap = new Map(allColumns.map(column => [column.key, column]))
    const columns = (settings.columnOrder || [])
      .map(key => columnMap.get(key))
      .filter(column => column && !hidden.has(column.key))

    const dates = records.map(formatDate).filter(date => date !== '-').sort()
    const startDate = filters.value.startDate || dates[0] || ''
    const endDate = filters.value.endDate || dates[dates.length - 1] || ''
    const periodText = startDate && endDate ? `${startDate}至${endDate}` : startDate || endDate
    const title = `销售单${periodText}`
    if (settings.templateId && settings.templateLayout) {
      const groups = records.map((order, orderIndex) => {
        const goods = Array.isArray(order.order_goods) ? order.order_goods.filter(Boolean) : []
        const items = goods.length > 0 ? goods : [null]
        return {
          rows: items.map((item, index) => Object.fromEntries(allColumns.map(column => [
            column.key,
            column.itemColumn || index === 0 ? column.value(order, item, orderIndex) : ''
          ])))
        }
      })
      const day = new Date().toISOString().slice(0, 10)
      exportTemplateWorkbook({
        filename: `销售订单-${day}`,
        sheetName: '销售订单',
        layout: settings.templateLayout,
        title: /(?:19|20)\d{2}.*(?:至|到|~|-)/.test(settings.templateLayout.title || '')
          ? `销售单${periodText}`
          : settings.templateLayout.title,
        fields: salesExportColumns,
        metadataFields: [
          { key: 'author', label: '制单人', prefix: '制单人：' },
          { key: 'dateRange', label: '日期范围', prefix: '日期：' },
          { key: 'count', label: '单据总数', prefix: '共 ', suffix: ' 单' }
        ],
        metadataValues: {
          author: userStore.name || userStore.username,
          dateRange: periodText,
          count: String(records.length)
        },
        groups,
        mergeGroupKeys: allColumns.filter(column => !column.itemColumn).map(column => column.key),
        columnOrder: settings.columnOrder,
        hiddenKeys: settings.hiddenKeys
      })
      showNotice(`已按发布模板导出当前筛选结果，共 ${records.length} 条订单`)
      salesExportDialogVisible.value = false
      return
    }
    const data = [[title], columns.map(column => column.title)]
    const merges = [{ s: { r: 0, c: 0 }, e: { r: 0, c: columns.length - 1 } }]
    records.forEach((order, orderIndex) => {
      const goods = Array.isArray(order.order_goods) ? order.order_goods.filter(Boolean) : []
      const items = goods.length > 0 ? goods : [null]
      const startRow = data.length
      items.forEach((item, index) => {
        data.push(columns.map(column =>
          column.itemColumn || index === 0 ? column.value(order, item, orderIndex) : ''
        ))
      })

      // 共用订单列只写入一次并纵向合并，避免商品展开后重复统计订单金额。
      if (items.length > 1) {
        columns.forEach((column, columnIndex) => {
          if (column.itemColumn) return
          merges.push({
            s: { r: startRow, c: columnIndex },
            e: { r: data.length - 1, c: columnIndex }
          })
        })
      }
    })

    const now = new Date()
    const date = [
      now.getFullYear(),
      String(now.getMonth() + 1).padStart(2, '0'),
      String(now.getDate()).padStart(2, '0')
    ].join('-')
    const label = '销售订单'
    exportToExcel({
      filename: `${label}-${date}`,
      sheetName: label,
      data,
      merges,
      colWidths: columns.map(column => ({ wch: column.width })),
      rowHeights: data.map((row, index) => ({ hpt: index === 0 ? 36 : index === 1 ? 28 : 32 })),
      styles: {
        defaultStyle: {
          ...DATA_STYLE,
          alignment: { ...DATA_STYLE.alignment, wrapText: true }
        },
        titleRow: 0,
        titleStyle: TITLE_STYLE,
        headerRow: 1,
        headerStyle: {
          font: { bold: true, sz: 11 },
          fill: { patternType: 'solid', fgColor: { rgb: 'E2E8F0' } }
        }
      }
    })
    showNotice(`已导出当前筛选结果，共 ${records.length} 条订单`)
    salesExportDialogVisible.value = false
  } catch (error) {
    console.error('导出订单失败:', error)
    showNotice('导出失败，请重试', 'error')
  } finally {
    salesExportBusy.value = false
  }
}

const showExpandModal = (content, title) => {
  expandModal.value = {
    visible: true,
    title: title,
    content: content
  }
}

const closeExpandModal = () => {
  expandModal.value.visible = false
}

const prevPage = () => {
  if (currentPage.value > 1) {
    currentPage.value--
  }
}

const nextPage = () => {
  if (currentPage.value < totalPages.value) {
    currentPage.value++
  }
}

const changePageSize = (size) => {
  if (size === 'all') {
    showAll.value = true
    pageSize.value = totalOrders.value || 9999 // 设置一个足够大的数字
  } else {
    showAll.value = false
    pageSize.value = size
  }
  currentPage.value = 1 // 切换每页显示数量时重置到第一页
}

// 供顶栏「⋮」菜单调用：手机上导出按钮被收起后，从这里触发
defineExpose({
  canExport: computed(() => props.mode !== 'finance' || canExportSalesOrders.value),
  exportOrders: handleExport,
  updateOrderReceipt,
  updateLogisticsShipment
})
</script>

<style scoped>
.unified-order-list-page {
  --accent: #0f9f78;
  --accent-rgb: 15, 159, 120;
  --accent-dark: #08745a;
  --accent-soft: #ecfdf5;
  --accent-border: #a7f3d0;
  --page-bg: #f4f7f9;
  --panel-bg: #ffffff;
  --surface-subtle: #f8fafc;
  --border: #e5eaf0;
  --border-strong: #d3dce6;
  --text: #0f172a;
  --text-secondary: #475569;
  --text-muted: #94a3b8;
  --shadow-card: 0 1px 3px rgba(15, 23, 42, 0.04), 0 4px 14px rgba(15, 23, 42, 0.03);
  --radius-card: 10px;
  --radius-control: 7px;
  min-width: 0;
  min-height: calc(100vh - 100px);
  color: var(--text);
  background: var(--page-bg);
  font-size: 14px;
}

.page-notice {
  position: fixed;
  top: 22px;
  left: 50%;
  z-index: 2147483000;
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  max-width: min(520px, calc(100vw - 32px));
  min-height: 42px;
  padding: 9px 16px;
  color: #0f172a;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 9px;
  box-shadow: 0 12px 32px rgba(15, 23, 42, 0.14);
  transform: translateX(-50%);
  box-sizing: border-box;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.logistics-export-template {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 6px 10px;
  padding: 12px 18px 0;
  color: #41546c;
  font-size: 12px;
}

.logistics-export-template label {
  font-weight: 600;
}

.logistics-export-template select {
  min-width: 0;
  height: 34px;
  padding: 0 8px;
  border: 1px solid #d8e2ed;
  border-radius: 5px;
  background: #fff;
  color: #25374d;
  font: inherit;
}

.logistics-export-template small {
  grid-column: 2;
  color: #62738a;
  font-size: 11px;
}

.logistics-export-options {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  padding: 12px 18px 14px;
  border-top: 1px solid #edf1f5;
}

.logistics-export-option {
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}

.logistics-export-option legend {
  margin-bottom: 8px;
  color: #475569;
  font-size: 12px;
  font-weight: 650;
}

.logistics-export-segments {
  display: flex;
  min-width: 0;
  gap: 4px;
  padding: 3px;
  background: #f1f5f9;
  border-radius: 5px;
}

.logistics-export-segments button {
  min-width: 0;
  min-height: 32px;
  flex: 1 1 0;
  padding: 0 8px;
  color: #596579;
  background: transparent;
  border: 0;
  border-radius: 4px;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}

.logistics-export-segments button.active {
  color: #08745a;
  background: #fff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.1);
  font-weight: 650;
}

.logistics-export-save-status {
  min-width: 0;
  flex: 1 1 auto;
  align-self: center;
  color: #8a96a8;
  font-size: 11px;
}

.logistics-export-run {
  color: #08745a;
}

.logistics-export-run:hover:not(:disabled) {
  color: #075d49;
  background: #ecfdf5;
  border-color: #a9e5d2;
}

.page-notice svg {
  flex: 0 0 18px;
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.9;
}

.notice-success svg {
  color: #0f9f78;
}

.notice-error svg {
  color: #dc2626;
}

.notice-info svg {
  color: #2563eb;
}

.notice-enter-active,
.notice-leave-active {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.notice-enter-from,
.notice-leave-to {
  opacity: 0;
  transform: translate(-50%, -8px);
}

/* 确认弹窗 */
.confirm-dialog-overlay {
  position: fixed;
  inset: 0;
  z-index: 2147483500;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: rgba(15, 23, 42, 0.45);
  backdrop-filter: blur(2px);
}

.confirm-dialog {
  width: min(410px, calc(100vw - 48px));
  overflow: hidden;
  color: #0f172a;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  box-shadow: 0 20px 50px rgba(15, 23, 42, 0.2);
}

.confirm-dialog-header {
  padding: 24px 24px 16px;
  text-align: center;
  border-bottom: 1px solid #f1f5f9;
}

.confirm-dialog-icon {
  display: flex;
  width: 52px;
  height: 52px;
  align-items: center;
  justify-content: center;
  margin: 0 auto 12px;
  color: #d97706;
  background: #fef3c7;
  border-radius: 50%;
  font-size: 28px;
  font-weight: 700;
  line-height: 1;
}

.confirm-dialog-header h3 {
  margin: 0;
  color: #0f172a;
  font-size: 17px;
  font-weight: 700;
}

.confirm-dialog-body {
  padding: 20px 24px;
  text-align: center;
}

.confirm-dialog-body p {
  margin: 0;
  color: #475569;
  font-size: 14px;
  line-height: 1.65;
  white-space: pre-line;
}

.confirm-dialog-footer {
  display: flex;
  justify-content: center;
  gap: 10px;
  padding: 14px 24px 22px;
}

.confirm-dialog-cancel,
.confirm-dialog-submit {
  min-width: 116px;
  height: 36px;
  padding: 0 24px;
  border-radius: 7px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.16s ease, border-color 0.16s ease,
    color 0.16s ease, box-shadow 0.16s ease, transform 0.16s ease;
}

.confirm-dialog-cancel {
  color: #475569;
  background: #fff;
  border: 1px solid #cbd5e1;
}

.confirm-dialog-cancel:hover {
  color: #0f172a;
  background: #f8fafc;
  border-color: #94a3b8;
}

.confirm-dialog-submit {
  color: #fff;
  background: #0f9f78;
  border: 1px solid #0f9f78;
}

.confirm-dialog-submit:hover {
  background: #08745a;
  border-color: #08745a;
  box-shadow: 0 4px 12px rgba(15, 159, 120, 0.24);
  transform: translateY(-1px);
}

.confirm-dialog-submit.danger {
  background: #ef4444;
  border-color: #ef4444;
}

.confirm-dialog-submit.danger:hover {
  background: #dc2626;
  border-color: #dc2626;
  box-shadow: 0 4px 12px rgba(239, 68, 68, 0.25);
}

.confirm-dialog-cancel:focus-visible,
.confirm-dialog-submit:focus-visible {
  outline: 2px solid #0f9f78;
  outline-offset: 2px;
}

.confirm-dialog-submit:active {
  transform: translateY(0);
}

.confirm-modal-enter-active,
.confirm-modal-leave-active {
  transition: opacity 0.18s ease;
}

.confirm-modal-enter-active .confirm-dialog,
.confirm-modal-leave-active .confirm-dialog {
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.confirm-modal-enter-from,
.confirm-modal-leave-to {
  opacity: 0;
}

.confirm-modal-enter-from .confirm-dialog,
.confirm-modal-leave-to .confirm-dialog {
  opacity: 0;
  transform: translateY(12px) scale(0.98);
}

* {
  box-sizing: border-box;
}

button,
input,
select {
  font: inherit;
}

button:focus-visible,
input:focus-visible,
select:focus-visible,
.record-row:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

svg {
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

/* ==================== 搜索筛选面板 ==================== */
.search-panel-shell {
  position: relative;
}

.search-panel-content {
  position: relative;
  background: var(--page-bg);
  container-type: inline-size;
}

.search-panel {
  padding: 14px 18px;
  background: var(--panel-bg);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-card);
}

.mobile-search-toggle,
.mobile-select-bar {
  display: none;
}

.search-grid {
  display: flex;
  gap: 10px;
  align-items: flex-end;
}

.keyword-field {
  flex: 0 1 260px;
  min-width: 180px;
}

.search-grid.is-logistics .keyword-field {
  flex: 0 1 230px;
  min-width: 170px;
}

.date-field {
  flex: 0 1 286px;
  min-width: 248px;
}

.search-grid.is-logistics .date-field {
  flex: 0 1 268px;
  min-width: 236px;
}

.shipping-method-filter {
  flex: 0 1 168px;
  min-width: 136px;
}

.field-group {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 5px;
}

.field-group > span:first-child {
  color: #64748b;
  font-size: 11.5px;
  font-weight: 600;
  line-height: 1.2;
}

.field-group input,
.field-group select {
  width: 100%;
  height: 36px;
  color: var(--text);
  background: var(--surface-subtle);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
  padding: 0 10px;
  font-size: 13px;
  outline: none;
  transition: background 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
}

.field-group input::placeholder {
  color: #94a3b8;
}

.field-group input:hover,
.field-group select:hover {
  border-color: #b8c4d4;
}

.field-group input:focus,
.field-group select:focus {
  background: #fff;
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(var(--accent-rgb), 0.12);
}

.input-with-icon {
  position: relative;
  display: block;
}

.input-with-icon svg {
  position: absolute;
  top: 10px;
  left: 10px;
  z-index: 1;
  width: 15px;
  height: 15px;
  color: var(--text-muted);
  pointer-events: none;
}

.input-with-icon input {
  padding-left: 32px;
}

.date-range {
  display: grid;
  grid-template-columns: minmax(110px, 1fr) auto minmax(110px, 1fr);
  gap: 6px;
  align-items: center;
}

.date-range > span {
  color: var(--text-muted);
  font-size: 12px;
}

/* 多选下拉框（物流模式发货方式） */
.multi-select-wrapper {
  position: relative;
}

.multi-select-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  height: 36px;
  padding: 0 10px;
  color: var(--text);
  background: var(--surface-subtle);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
  cursor: pointer;
  transition: background 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease;
}

.multi-select-trigger:hover {
  background: #fff;
  border-color: var(--accent);
}

.multi-select-trigger .selected-text {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 13px;
}

.multi-select-trigger .dropdown-icon {
  width: 15px;
  height: 15px;
  color: var(--text-muted);
  transition: transform 0.2s ease;
}

.multi-select-trigger .dropdown-icon.open {
  transform: rotate(180deg);
}

.multi-select-dropdown {
  position: absolute;
  top: calc(100% + 5px);
  left: 0;
  right: 0;
  z-index: 120;
  max-height: 240px;
  padding: 4px;
  overflow-y: auto;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  box-shadow: 0 10px 26px rgba(15, 23, 42, 0.12);
}

.dropdown-option {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  border-radius: 5px;
  cursor: pointer;
  transition: background 0.14s ease;
}

.dropdown-option:hover {
  background: var(--accent-soft);
}

.dropdown-option input[type="checkbox"] {
  flex-shrink: 0;
  width: 20px;
  height: 20px;
  cursor: pointer;
  accent-color: var(--accent);
}

.dropdown-option span {
  flex: 1;
  font-size: 13px;
  color: var(--text);
}

.search-actions {
  display: flex;
  min-width: 0;
  flex: 0 0 auto;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.button {
  display: inline-flex;
  height: 36px;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 0 14px;
  border: 1px solid transparent;
  border-radius: var(--radius-control);
  cursor: pointer;
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  transition: background 0.16s ease, border-color 0.16s ease, color 0.16s ease, box-shadow 0.16s ease;
}

.button svg {
  width: 15px;
  height: 15px;
}

.button:disabled {
  cursor: not-allowed;
  opacity: 0.45;
}

.button-primary {
  color: #fff;
  background: var(--accent);
  border-color: var(--accent);
  box-shadow: 0 1px 2px rgba(var(--accent-rgb), 0.2), 0 2px 6px rgba(var(--accent-rgb), 0.16);
}

.button-primary:hover:not(:disabled) {
  background: var(--accent-dark);
  border-color: var(--accent-dark);
}

.button-secondary {
  color: #475569;
  background: #fff;
  border-color: var(--border-strong);
}

.button-secondary:hover:not(:disabled) {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.button-export {
  color: #334155;
  background: #fff;
  border-color: var(--border-strong);
}

.button-export:hover:not(:disabled) {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.button-delete {
  color: #94a3b8;
  background: #f8fafc;
  border-color: #e2e8f0;
  cursor: not-allowed;
  transition: all 0.18s ease;
}

.button-delete.has-selection {
  color: #fff;
  background: #ef4444;
  border-color: #dc2626;
  cursor: pointer;
  box-shadow: 0 2px 6px rgba(239, 68, 68, 0.24);
}

.button-delete.has-selection:hover:not(:disabled) {
  background: #dc2626;
  border-color: #b91c1c;
  box-shadow: 0 4px 10px rgba(239, 68, 68, 0.32);
}

/* ==================== 订单记录面板 ==================== */
.records-panel {
  margin-top: 12px;
  overflow: hidden;
  background: var(--panel-bg);
  border: 1px solid var(--border);
  border-radius: var(--radius-card);
  box-shadow: var(--shadow-card);
}

.records-toolbar {
  display: flex;
  min-height: 54px;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 9px 18px;
  background: #fff;
  border-bottom: 1px solid var(--border);
}

.toolbar-filters {
  display: flex;
  min-width: 0;
  flex: 1 1 auto;
  align-items: center;
  gap: 10px;
}

.material-type-slider {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 3px;
  background: #f1f5f9;
  border-radius: 8px;
}

.status-filter-slider {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 3px;
  background: #f1f5f9;
  border-radius: 8px;
  margin-left: 14px;
}

.toolbar-filters > .status-filter-slider:first-child {
  margin-left: 0;
}

.slider-tab {
  display: inline-flex;
  height: 32px;
  align-items: center;
  gap: 6px;
  padding: 0 13px;
  color: var(--text-secondary);
  background: transparent;
  border: 0;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 600;
  transition: all 0.16s ease;
  position: relative;
}

.slider-tab:hover {
  color: var(--accent-dark);
  background: rgba(var(--accent-rgb), 0.08);
}

.slider-tab.active {
  color: #fff;
  background: var(--accent);
  box-shadow: 0 2px 5px rgba(var(--accent-rgb), 0.25);
}

.count-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 19px;
  height: 19px;
  padding: 0 5px;
  background: rgba(15, 23, 42, 0.07);
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  line-height: 1;
}

.slider-tab.active .count-badge {
  background: rgba(255, 255, 255, 0.24);
}

.selection-count {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 28px;
  padding: 0 11px;
  color: var(--accent-dark);
  background: var(--accent-soft);
  border: 1px solid var(--accent-border);
  border-radius: 999px;
  font-size: 12px;
  font-weight: 600;
  margin-left: auto;
}

.selection-count strong {
  color: var(--accent-dark);
  font-size: 13px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.toolbar-actions {
  display: flex;
  min-width: 0;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
}

.icon-button {
  display: inline-flex;
  width: 36px;
  height: 36px;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: #64748b;
  background: #fff;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-control);
  cursor: pointer;
  transition: all 0.16s ease;
}

.search-grid .icon-button {
  width: 36px;
  height: 36px;
  flex: 0 0 36px;
}

.icon-button:hover:not(:disabled) {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.icon-button svg {
  width: 16px;
  height: 16px;
}

.spinning {
  animation: spin 0.8s linear infinite;
}

@keyframes spin {
  to { transform: rotate(360deg); }
}

/* ==================== 数据表格 ==================== */
.table-scroll {
  overflow-x: auto;
  scrollbar-width: thin;
  scrollbar-color: #cbd5e1 transparent;
}

.table-scroll::-webkit-scrollbar {
  height: 7px;
}

.table-scroll::-webkit-scrollbar-track {
  background: #f8fafc;
}

.table-scroll::-webkit-scrollbar-thumb {
  background: #cbd5e1;
  border-radius: 999px;
}

.table-scroll::-webkit-scrollbar-thumb:hover {
  background: #94a3b8;
}

.mobile-order-list {
  display: none;
}

.records-table {
  width: 100%;
  min-width: 1300px;
  border-collapse: separate;
  border-spacing: 0;
  table-layout: fixed;
}

.records-table th {
  height: 42px;
  padding: 0 12px;
  color: #64748b;
  background: #f8fafc;
  border-bottom: 1px solid var(--border);
  font-size: 12px;
  font-weight: 600;
  text-align: left;
  white-space: nowrap;
  vertical-align: middle;
}

.date-sort-button {
  display: inline-flex;
  height: 30px;
  align-items: center;
  gap: 5px;
  padding: 0;
  color: inherit;
  background: transparent;
  border: 0;
  border-radius: 4px;
  font: inherit;
  cursor: pointer;
}

.date-sort-button:hover {
  color: var(--accent-dark);
}

.date-sort-button:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}

.date-sort-indicator {
  display: inline-flex;
  width: 10px;
  height: 16px;
  flex: 0 0 10px;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
}

.date-sort-arrow {
  width: 7px;
  height: 5px;
  flex: 0 0 5px;
  color: #cbd5e1;
  fill: currentColor;
  stroke: none;
}

.date-sort-arrow.active {
  color: var(--accent);
}

.date-sort-arrow-desc {
  transform: rotate(180deg);
}

.records-table.resizable-columns-table th,
.order-goods-table.resizable-columns-table th {
  overflow: hidden;
  text-overflow: ellipsis;
}

.records-table td {
  height: 52px;
  padding: 8px 12px;
  overflow: hidden;
  color: #334155;
  border-bottom: 1px solid #eef2f6;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: middle;
}

.records-table tbody tr:last-child td {
  border-bottom: 0;
}

.record-row {
  cursor: pointer;
  transition: background-color 0.15s ease;
  background-color: var(--store-bg-color, #fff);
}

.records-table .record-row > td {
  box-sizing: border-box;
  height: 60px;
  color: var(--store-text-color, #334155) !important;
  font-size: 14px;
}

.records-table .record-row :is(.document-link, .goods-summary-name, .goods-count-badge, .status-tag, .shipping-tag, .tracking-number, .receipt-status) {
  font-size: inherit;
}

.record-row:hover {
  background-color: color-mix(in srgb, rgb(var(--accent-rgb)) 18%, var(--store-bg-color, var(--panel-bg)));
}

.record-row.selected {
  background-color: color-mix(in srgb, rgb(var(--accent-rgb)) 12%, var(--store-bg-color, var(--panel-bg)));
}

.record-row td:first-child {
  position: relative;
}

.record-row td:first-child::before {
  content: '';
  position: absolute;
  top: 0;
  bottom: 0;
  left: 0;
  width: 3.5px;
  background: var(--store-bg-color, transparent);
  filter: saturate(1.85) brightness(0.84);
  pointer-events: none;
}

.record-row.selected td:first-child::before {
  background: var(--accent);
  filter: none;
}

/* 复选框列 */
.col-checkbox {
  width: 48px !important;
  text-align: center !important;
  vertical-align: middle !important;
  padding: 0 14px !important;
  line-height: 1 !important;
}

.records-table th.col-checkbox {
  padding: 0 14px !important;
  vertical-align: middle !important;
  line-height: 42px !important;
}

.records-table td.col-checkbox {
  padding: 0 14px !important;
  vertical-align: middle !important;
  line-height: 52px !important;
}

.records-table input[type="checkbox"] {
  width: 20px;
  height: 20px;
  cursor: pointer;
  accent-color: var(--accent);
  margin: 0;
  padding: 0;
  vertical-align: middle;
}

.document-column { width: 140px; }
.records-table th[data-column-key="date"] { width: 110px; }
.records-table th[data-column-key="customer"] { width: 140px; }
.records-table th[data-column-key="contact-person"] { width: 100px; }
.records-table th[data-column-key="phone"] { width: 120px; }

.records-table thead:focus-visible {
  outline: 2px solid var(--accent, #0f9f78);
  outline-offset: -2px;
}

.address-column { width: 140px; }
.material-column { width: 150px; }
.number-column { width: 100px; text-align: right !important; }
.money-column { width: 120px; text-align: right !important; }

.records-table th.table-action-column,
.records-table td.table-action-column {
  padding-left: 8px;
  padding-right: 8px;
}

.records-table td.table-action-column {
  /* Match the row's animated color while covering the scrolling cells underneath. */
  background-color: inherit;
}

.records-table .table-action-button:hover:not(:disabled):not([aria-expanded="true"]) {
  background-color: transparent;
}

.numeric,
.money-value {
  font-variant-numeric: tabular-nums;
}

/* 订单编号 */
.document-link {
  display: inline-flex;
  max-width: 100%;
  align-items: center;
  gap: 3px;
  overflow: hidden;
  padding: 3px 0;
  color: var(--store-text-color, var(--accent-dark));
  background: transparent;
  border: 0;
  cursor: pointer;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12.5px;
  font-weight: 700;
  letter-spacing: -0.01em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.document-link:hover {
  color: var(--store-text-color, var(--accent));
  text-decoration: underline;
}

.document-link svg {
  width: 13px;
  height: 13px;
  flex: 0 0 auto;
  opacity: 0.65;
  transition: transform 0.15s ease, opacity 0.15s ease;
}

.document-link:hover svg {
  opacity: 1;
  transform: translateX(2px);
}

.customer-cell {
  font-weight: 600;
}

.recipient-inline {
  display: inline-flex;
  max-width: 100%;
  min-width: 0;
  align-items: center;
  gap: 4px;
  vertical-align: middle;
}

.recipient-name { min-width: 0; }

.party-cell .recipient-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recipient-copy {
  display: inline-grid;
  flex: none;
  width: 22px;
  height: 22px;
  place-items: center;
  padding: 0;
  color: var(--accent-dark, #08745a);
  background: transparent;
  border: 0;
  border-radius: 4px;
  cursor: pointer;
}

.recipient-copy:hover,
.recipient-copy:focus-visible {
  background: var(--accent-soft, #e9f8f3);
}

.recipient-copy:focus-visible {
  outline: 2px solid currentColor;
  outline-offset: -2px;
}

@media (hover: hover) and (pointer: fine) {
  .recipient-copy {
    opacity: 0;
    pointer-events: none;
  }

  .party-cell:hover .recipient-copy,
  .recipient-inline:hover .recipient-copy,
  .recipient-copy:focus-visible {
    opacity: 1;
    pointer-events: auto;
  }
}

@media (pointer: coarse) {
  .recipient-copy { width: 30px; height: 30px; }
}

.date-cell,
.party-cell {
  font-variant-numeric: tabular-nums;
}

.phone-cell {
  font-variant-numeric: tabular-nums;
  font-size: 12.5px;
}

.address-cell,
.remark-cell {
  font-size: 12.5px;
}

.weight-cell {
  font-variant-numeric: tabular-nums;
  font-weight: 500;
}

/* 货物列 */
.material-cell {
  max-width: 170px;
}

.goods-summary {
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 6px;
}

.goods-summary-name:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
}

.goods-preview {
  position: fixed;
  z-index: 2147481700;
  pointer-events: none;
  overflow: hidden;
  box-sizing: border-box;
  color: #334155;
  background: #fff;
  border: 1px solid #dbe4ed;
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.14);
  font-size: 12px;
  line-height: 1.35;
}

.goods-preview-heading {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 6px 9px;
  color: #1e293b;
  background: #f6f8fa;
}

.goods-preview-heading span,
.goods-preview-meta,
.goods-preview-note {
  color: #64748b;
  font-size: 11px;
}

.goods-preview-list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.goods-preview-list li,
.goods-preview-footer {
  display: grid;
  gap: 2px;
  padding: 5px 9px;
  border-top: 1px solid #edf1f5;
}

.goods-preview-line {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px;
}

.goods-preview-line strong,
.goods-preview-meta {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.goods-preview-meta:empty { display: none; }

.goods-preview-total {
  flex-shrink: 0;
  color: #1e293b;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.goods-preview-note {
  margin: 0;
  padding: 4px 9px;
  border-top: 1px solid #edf1f5;
}

.goods-preview-footer { background: #f6f8fa; }

.material-cell .goods-summary-name {
  display: block;
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.material-cell .goods-count-badge {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  height: 20px;
  padding: 0 6px;
  color: #475569;
  background: #edf2f7;
  font-size: 11px;
  font-weight: 600;
  line-height: 1;
}

/* 财务金额语义色（零值灰显，核心欠款突出） */
.records-table td.amount-zero {
  color: #94a3b8 !important;
  font-weight: 400;
}

.records-table td.amount-receivable {
  font-weight: 600;
}

.records-table td.amount-received {
  color: #059669 !important;
  font-weight: 600;
}

.records-table td.amount-debt {
  color: #dc2626 !important;
  font-weight: 700;
}

.money-value {
  font-weight: 500;
}

/* 状态胶囊 */
.status-tag {
  display: inline-flex;
  height: 24px;
  align-items: center;
  gap: 5px;
  padding: 0 9px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  white-space: nowrap;
}

.status-tag i {
  width: 6px;
  height: 6px;
  background: currentColor;
  border-radius: 50%;
}

.status-posted {
  color: #1d4ed8;
  background: #eff6ff;
  border-color: #bfdbfe;
}

.status-shipped {
  color: #047857;
  background: #ecfdf5;
  border-color: #a7f3d0;
}

.status-reviewed,
.status-completed {
  color: #0e7490;
  background: #ecfeff;
  border-color: #a5f3fc;
}

.status-pending,
.status-out {
  color: #b45309;
  background: #fffbeb;
  border-color: #fde68a;
}

.status-cancelled {
  color: #b91c1c;
  background: #fef2f2;
  border-color: #fecaca;
}

.record-row .status-tag,
.status-tag.mobile-order-status {
  border: 0;
}

/* 物流模式专属胶囊与单号 */
.shipping-tag {
  display: inline-flex;
  align-items: center;
  height: 24px;
  padding: 0 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  background: #f8fafc;
  color: #64748b;
  border: 1px dashed #cbd5e1;
  transition: all 0.15s ease;
}

.shipping-tag.clickable:hover {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent);
}

.shipping-tag.clickable.can-edit {
  background: #eff6ff;
  color: #1d4ed8;
  border: 1px solid #bfdbfe;
  cursor: pointer;
}

.shipping-tag.clickable.can-edit:hover {
  background: #dbeafe;
  border-color: #93c5fd;
}

.tracking-cell {
  text-align: left;
  font-size: 12px;
}

.tracking-number {
  display: inline-block;
  padding: 2px 5px;
  margin-left: -5px;
  border-radius: 4px;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12px;
  line-height: 1.35;
  cursor: pointer;
  transition: color 0.15s ease, background 0.15s ease;
}

.tracking-number:hover {
  text-decoration: underline;
}

.receipt-status {
  display: inline-flex;
  align-items: center;
  height: 23px;
  padding: 0 8px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
}

.has-receipt {
  color: #047857;
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  cursor: pointer;
  transition: background 0.15s ease;
}

.has-receipt:hover {
  background: #d1fae5;
}

.freight-amount {
  color: var(--store-text-color, #0284c7);
  font-weight: 650;
  cursor: pointer;
}

.freight-amount:hover {
  text-decoration: underline;
}

/* ==================== 移动端订单卡片 ==================== */
.mobile-order-card {
  min-width: 0;
  color: var(--store-text-color, var(--text));
  background: var(--store-bg-color, #fff);
  border: 1px solid var(--border);
  border-radius: 8px;
  -webkit-tap-highlight-color: transparent;
}

.mobile-order-card.expanded {
  box-shadow: 0 2px 8px rgba(23, 32, 51, 0.08);
}

.mobile-order-card.selected {
  border-color: var(--accent-border);
  background: #f4fbf8;
  background-color: color-mix(in srgb, rgb(var(--accent-rgb)) 12%, var(--store-bg-color, #fff));
}

.mobile-order-card.is-new-draft {
  border-color: var(--accent);
}

.mobile-order-draft-icon {
  display: flex;
  width: 20px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: var(--accent);
}

.mobile-order-draft-icon svg {
  width: 17px;
  height: 17px;
}

.mobile-order-draft-context {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 14px;
  padding-bottom: 12px;
  color: color-mix(in srgb, var(--store-text-color, #647086) 65%, var(--store-bg-color, #fff));
  font-size: 12px;
  overflow-wrap: anywhere;
}

.mobile-order-draft-number {
  margin-bottom: 10px;
}

.mobile-order-draft-empty {
  margin: 0;
  padding: 12px 0;
  color: color-mix(in srgb, var(--store-text-color, #647086) 65%, var(--store-bg-color, #fff));
  font-size: 12px;
}

.mobile-order-strip {
  display: flex;
  align-items: center;
}

.mobile-order-toggle {
  display: flex;
  min-width: 0;
  min-height: 60px;
  flex: 1 1 auto;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  color: inherit;
  background: transparent;
  border: 0;
  cursor: pointer;
  font-family: inherit;
  text-align: left;
}

.mobile-order-toggle:active .mobile-order-customer {
  color: var(--store-text-color, var(--accent-dark));
}

.mobile-order-strip-text {
  display: flex;
  min-width: 0;
  flex: 1 1 auto;
  flex-direction: column;
  gap: 5px;
}

.mobile-order-strip-line {
  display: flex;
  min-width: 0;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.mobile-order-customer {
  min-width: 0;
  overflow: hidden;
  font-size: 15px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mobile-order-total {
  flex: 0 0 auto;
  font-size: 15px;
  font-variant-numeric: tabular-nums;
  font-weight: 650;
}

.mobile-order-select {
  display: inline-flex;
  width: 40px;
  flex: 0 0 auto;
  align-items: center;
  align-self: stretch;
  justify-content: center;
}

.mobile-order-select + .mobile-order-toggle {
  padding-left: 2px;
}

.mobile-order-select input {
  width: 24px;
  height: 24px;
  margin: 0;
  accent-color: var(--accent);
}

.mobile-order-strip-meta {
  gap: 8px;
  color: var(--store-text-color, #7a8492);
  font-size: 12px;
}

.mobile-order-date {
  flex: 0 0 auto;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.mobile-order-no {
  min-width: 0;
  flex: 1 1 auto;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mobile-order-chevron {
  width: 20px;
  height: 20px;
  flex: 0 0 auto;
  color: color-mix(in srgb, var(--store-text-color, #98a2b3) 55%, var(--store-bg-color, #fff));
}

.mobile-order-card.expanded .mobile-order-chevron {
  transform: rotate(180deg);
}

.mobile-order-body {
  border-top: 1px solid #f0f2f4;
}

.mobile-order-contact-row {
  display: grid;
  grid-template-columns: minmax(0, 0.8fr) minmax(0, 1.2fr);
  gap: 10px 12px;
  padding: 12px;
}

.mobile-order-address-field {
  grid-column: 1 / -1;
}

.mobile-order-field {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
}

.mobile-order-field > span:first-child {
  color: color-mix(in srgb, var(--store-text-color, #7a8492) 65%, var(--store-bg-color, #fff));
  font-size: 12px;
  line-height: 1.4;
}

.mobile-order-field strong {
  color: var(--store-text-color, #2f3946);
  font-size: 14px;
  font-weight: 500;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.mobile-order-inline-input {
  width: 100%;
  min-width: 0;
  margin: 0;
  padding: 2px 4px;
  color: var(--store-text-color, #2f3946);
  background: var(--store-bg-color, #fff);
  border: 1px solid var(--accent-border);
  border-radius: 4px;
  font: inherit;
  font-size: 16px;
  line-height: 1.5;
}

textarea.mobile-order-inline-input {
  display: block;
  field-sizing: content;
  resize: vertical;
}

.mobile-order-summary .mobile-order-inline-input {
  appearance: textfield;
  -moz-appearance: textfield;
}

.mobile-order-summary .mobile-order-inline-input::-webkit-inner-spin-button,
.mobile-order-summary .mobile-order-inline-input::-webkit-outer-spin-button {
  margin: 0;
  appearance: none;
}

.mobile-stock-review {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  color: #92400e;
  background: #fff7ed;
  border-radius: 6px;
}
.mobile-stock-review input { flex: none; accent-color: #08755e; }
.mobile-order-save-error {
  margin: 10px 12px 0;
  color: #b4232f;
  font-size: 13px;
  overflow-wrap: anywhere;
}

.mobile-order-phone {
  display: inline-block;
  align-self: flex-start;
  margin: -6px 0;
  padding: 6px 0;
  color: var(--store-text-color, #1677ff);
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  line-height: 1.5;
  text-decoration: none;
}

.mobile-order-products {
  margin: 0 12px;
  padding: 10px 0 4px;
  border-top: 1px solid #f0f2f4;
}

.mobile-order-products-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: color-mix(in srgb, var(--store-text-color, #7a8492) 65%, var(--store-bg-color, #fff));
  font-size: 12px;
}

.mobile-order-products-head > span:first-child {
  min-width: 0;
  flex: 1 1 auto;
  white-space: nowrap;
}

.mobile-order-add-product {
  display: inline-flex;
  min-height: 28px;
  flex: 0 0 auto;
  align-items: center;
  gap: 3px;
  margin-left: auto;
  padding: 0 5px;
  color: var(--accent-dark);
  background: transparent;
  border: 0;
  border-radius: 4px;
  cursor: pointer;
  font: inherit;
}

.mobile-order-add-product svg {
  width: 14px;
  height: 14px;
}

.mobile-order-product.is-editing {
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) 30px;
  column-gap: 6px;
}

.mobile-order-product.is-editing .mobile-order-product-name {
  grid-column: 1;
  grid-row: 1;
}

.mobile-order-product.is-editing .mobile-order-product-amount {
  grid-column: 2;
  grid-row: 1;
  overflow-wrap: anywhere;
}

.mobile-order-product.is-editing .mobile-order-product-spec {
  grid-column: 1;
  grid-row: 2;
}

.mobile-order-product.is-editing .mobile-order-product-calc {
  grid-column: 2;
  grid-row: 2;
  overflow-wrap: anywhere;
  white-space: normal;
}

.mobile-order-product-actions {
  display: flex;
  grid-column: 3;
  grid-row: 1 / span 2;
  flex-direction: column;
  align-items: center;
}

.mobile-order-product-actions button {
  display: inline-flex;
  width: 30px;
  height: 28px;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: #1677ff;
  background: transparent;
  border: 0;
  border-radius: 4px;
  cursor: pointer;
}

.mobile-order-product-actions .mobile-order-delete-item {
  color: #b4232f;
}

.mobile-order-product-actions svg {
  width: 15px;
  height: 15px;
}

.mobile-order-editor .mobile-order-action:disabled,
.mobile-order-editor .mobile-order-add-product:disabled,
.mobile-order-product-actions button:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.mobile-order-tax-tag {
  flex: 0 0 auto;
  padding: 1px 6px;
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-radius: 4px;
  font-size: 11px;
  white-space: nowrap;
}

.mobile-order-product {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 2px 12px;
  padding: 9px 0;
  line-height: 1.5;
}

.mobile-order-product + .mobile-order-product {
  border-top: 1px dashed #edf0f3;
}

.mobile-order-product-name {
  min-width: 0;
  font-size: 14px;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.mobile-order-product-amount {
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  font-weight: 650;
  text-align: right;
}

.mobile-order-product-spec,
.mobile-order-product-calc {
  color: color-mix(in srgb, var(--store-text-color, #7a8492) 65%, var(--store-bg-color, #fff));
  font-size: 12px;
}

.mobile-order-product-spec {
  min-width: 0;
  overflow-wrap: anywhere;
}

.mobile-order-product-calc {
  font-variant-numeric: tabular-nums;
  text-align: right;
  white-space: nowrap;
}

.mobile-order-summary {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  margin: 6px 12px 0;
  padding: 10px 12px;
  background: #f7f9fb;
  background: color-mix(in srgb, var(--store-bg-color, #f7f9fb) 94%, var(--store-text-color, #f7f9fb));
  border-radius: 6px;
}

.mobile-order-summary.is-finance {
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}

.mobile-order-field.mobile-order-money strong {
  font-size: 14px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}

.mobile-order-logistics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px 12px;
  margin: 0 12px;
  padding: 12px 0 0;
}

.mobile-order-tracking-field {
  grid-column: span 2;
}

.mobile-order-shipping,
.mobile-order-link,
.mobile-order-tracking,
.mobile-order-receipt {
  align-self: flex-start;
  border: 0;
  cursor: pointer;
  font-family: inherit;
}

.mobile-order-shipping {
  padding: 3px 10px;
  font-size: 12px;
}

.mobile-order-shipping.can-edit {
  background: #e6f4ff;
  color: #1677ff;
}

.mobile-order-link {
  padding: 0;
  color: var(--store-text-color, #1890ff);
  background: transparent;
  font-size: 14px;
  font-weight: 650;
  line-height: 1.5;
}

.mobile-order-tracking {
  display: flex;
  flex-direction: column;
  padding: 0;
  color: var(--store-text-color, #2f3946);
  background: transparent;
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  line-height: 1.5;
  text-align: left;
  overflow-wrap: anywhere;
}

.mobile-order-receipt {
  padding: 3px 10px;
  font-size: 12px;
}

.mobile-order-remark {
  margin: 10px 12px 0;
  padding: 8px 10px;
  color: var(--store-text-color, #4b5563);
  background: color-mix(in srgb, var(--store-bg-color, #fffaf0) 92%, #fbbf24);
  border-radius: 6px;
  font-size: 13px;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.mobile-order-remark span {
  margin-right: 6px;
  color: var(--store-text-color, #a16207);
  font-weight: 600;
}

.mobile-order-status {
  flex: 0 0 auto;
  height: auto;
  min-height: 22px;
  gap: 5px;
  padding: 2px 8px;
  border: 0;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
}

.mobile-order-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
  padding: 10px 12px 12px;
  border-top: 1px solid #f0f2f4;
}

.mobile-audit-slide-row {
  width: 100%;
  min-width: 0;
}

.audit-slide-track.mobile-audit-slide-track {
  width: auto;
  max-width: none;
  min-width: 0;
  flex: 1 1 auto;
}

.mobile-order-action.button-reverse-audit {
  white-space: normal;
  line-height: 1.2;
}

.mobile-order-action.button-reverse-audit svg {
  flex-shrink: 0;
}

.mobile-order-action.button-audit:disabled,
.mobile-order-action.button-reverse-audit:disabled,
.mobile-order-action.button-force-complete:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.mobile-order-action {
  display: inline-flex;
  min-width: 0;
  min-height: 40px;
  flex: 1 1 0;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 0 4px;
  color: #4b5563;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 6px;
  cursor: pointer;
  font-family: inherit;
  font-size: 14px;
  white-space: nowrap;
}

.mobile-order-action.is-primary {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.mobile-order-action.mobile-order-save-button {
  flex-grow: 2;
  color: #fff;
  background: var(--accent);
  border-color: var(--accent);
}

.mobile-order-action:active,
.mobile-order-action[aria-expanded="true"] {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.mobile-order-action svg {
  width: 16px;
  height: 16px;
}

.mobile-order-toggle:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
}

.mobile-order-action:focus-visible,
.mobile-order-phone:focus-visible,
.mobile-order-link:focus-visible,
.mobile-order-tracking:focus-visible,
.mobile-order-shipping:focus-visible,
.mobile-order-receipt:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.mobile-order-print-action {
  display: none;
}

.mobile-order-loading,
.mobile-order-empty {
  padding: 16px 8px;
}

.mobile-order-skeleton {
  display: grid;
  grid-template-columns: 1fr 0.7fr 0.45fr;
  gap: 8px;
  min-height: 74px;
  align-items: center;
  margin-bottom: 8px;
  padding: 12px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 6px;
}

.mobile-order-skeleton span {
  display: block;
  height: 10px;
  background: linear-gradient(90deg, #edf1f5 25%, #f8fafc 50%, #edf1f5 75%);
  background-size: 200% 100%;
  border-radius: 3px;
  animation: skeleton 1.25s infinite linear;
}

.mobile-order-empty {
  color: var(--text-muted);
  text-align: center;
}

.mobile-order-empty strong,
.mobile-order-empty span {
  display: block;
}

.mobile-order-empty strong {
  margin-top: 11px;
  color: #4c586b;
  font-size: 14px;
}

.mobile-order-empty span {
  margin-top: 5px;
  font-size: 12px;
}

/* 更多操作下拉菜单 */
.row-action-menu {
  position: fixed;
  z-index: 2147481800;
  display: grid;
  width: 164px;
  padding: 5px;
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 9px;
  box-shadow: 0 12px 30px rgba(15, 23, 42, 0.14);
  box-sizing: border-box;
}

.row-action-menu button {
  min-height: 34px;
  padding: 6px 10px;
  color: #334155;
  background: transparent;
  border: 0;
  border-radius: 6px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 500;
  text-align: left;
  transition: background 0.14s ease, color 0.14s ease;
}

.row-action-menu button:hover,
.row-action-menu button:focus-visible {
  color: var(--accent-dark);
  background: var(--accent-soft);
  outline: none;
}

/* 空状态与骨架屏 */
.empty-cell {
  height: 260px !important;
  color: var(--text-muted) !important;
  text-align: center;
}

.empty-cell strong,
.empty-cell span {
  display: block;
}

.empty-cell strong {
  margin-top: 10px;
  color: #475569;
  font-size: 14px;
}

.empty-cell span {
  margin-top: 4px;
  font-size: 12px;
}

.empty-mark {
  display: inline-flex;
  width: 48px;
  height: 48px;
  align-items: center;
  justify-content: center;
  color: #94a3b8;
  background: #f1f5f9;
  border-radius: 50%;
}

.empty-mark svg {
  width: 24px;
  height: 24px;
}

.skeleton-row td span {
  display: block;
  width: 78%;
  height: 11px;
  background: linear-gradient(90deg, #edf1f5 25%, #f8fafc 50%, #edf1f5 75%);
  background-size: 200% 100%;
  border-radius: 4px;
  animation: skeleton 1.25s infinite linear;
}

@keyframes skeleton {
  to { background-position: -200% 0; }
}

/* ==================== 底部页脚分页 ==================== */
.table-footer {
  display: flex;
  min-height: 52px;
  align-items: center;
  justify-content: space-between;
  padding: 9px 18px;
  color: var(--text-secondary);
  background: #fff;
  border-top: 1px solid var(--border);
  font-size: 12.5px;
}

.table-footer strong {
  color: var(--text);
  font-variant-numeric: tabular-nums;
}

.pagination {
  display: flex;
  align-items: center;
  gap: 8px;
}

.pagination select {
  width: 102px;
  height: 31px;
  padding: 0 8px;
  color: var(--text-secondary);
  background: var(--surface-subtle);
  border: 1px solid var(--border-strong);
  border-radius: 6px;
  font-size: 12px;
  outline: none;
}

.pagination select:focus {
  background: #fff;
  border-color: var(--accent);
}

.pagination button {
  display: inline-flex;
  width: 31px;
  height: 31px;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: #475569;
  background: #fff;
  border: 1px solid var(--border-strong);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.14s ease;
}

.pagination button:hover:not(:disabled) {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.pagination button:disabled {
  cursor: not-allowed;
  opacity: 0.4;
}

.pagination button svg {
  width: 14px;
  height: 14px;
}

.pagination > span {
  min-width: 48px;
  text-align: center;
  font-variant-numeric: tabular-nums;
  font-weight: 600;
  color: #334155;
}

/* ==================== 订单详情居中弹窗 ==================== */
.detail-modal-layer {
  --accent: #0f9f78;
  --accent-rgb: 15, 159, 120;
  --accent-dark: #08745a;
  --accent-soft: #ecfdf5;
  --accent-border: #a7f3d0;
  --border-strong: #cbd5e1;
  position: fixed;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  z-index: 2147482000;
}

.detail-modal-backdrop {
  position: absolute;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  backdrop-filter: blur(2px);
}

.detail-modal {
  position: relative;
  display: flex;
  width: min(960px, calc(100vw - 48px));
  max-height: min(880px, calc(100vh - 48px));
  flex-direction: column;
  overflow: hidden;
  color: #0f172a;
  background: #f4f7f9;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  box-shadow: 0 24px 70px rgba(15, 23, 42, 0.24);
  outline: none;
}

.detail-modal-header {
  display: flex;
  min-height: 72px;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 14px 20px;
  background: #fff;
  border-bottom: 1px solid #e5eaf0;
}

.detail-modal-title-wrap {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 12px;
}

.detail-modal-mark {
  display: inline-flex;
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: var(--accent-dark);
  background: var(--accent-soft);
  border: 1px solid var(--accent-border);
  border-radius: 9px;
}

.detail-modal-mark svg {
  width: 20px;
  height: 20px;
}

.detail-modal-title-wrap > div {
  min-width: 0;
}

.detail-modal-title-wrap span:not(.detail-modal-mark) {
  color: #64748b;
  font-size: 11.5px;
  font-weight: 600;
}

.detail-modal-title-wrap h2 {
  margin: 2px 0 0;
  overflow: hidden;
  color: #0f172a;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 17px;
  letter-spacing: -0.01em;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-modal-close {
  display: inline-flex;
  width: 34px;
  height: 34px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: #64748b;
  background: transparent;
  border: 0;
  border-radius: 7px;
  cursor: pointer;
}

.detail-modal-close:hover {
  color: #0f172a;
  background: #f1f5f9;
}

.detail-modal-close svg {
  width: 19px;
  height: 19px;
}

.detail-modal-body {
  flex: 1;
  overflow-y: auto;
  padding: 16px 18px;
}

.detail-modal-overview,
.detail-section {
  background: #fff;
  border: 1px solid #e5eaf0;
  border-radius: 10px;
}

.detail-modal-overview {
  padding: 16px 18px;
}

.overview-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 13px;
  border-bottom: 1px solid #edf1f5;
}

.overview-head > span:last-child {
  color: #64748b;
  font-size: 12px;
  font-weight: 600;
}

.overview-head-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  min-width: 0;
}

.overview-head-actions > span {
  color: #64748b;
  font-size: 12px;
  font-weight: 600;
}

.detail-copy-button {
  display: inline-flex;
  min-height: 30px;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 0 11px;
  color: #08745a;
  background: #ecfdf5;
  border: 1px solid #a7f3d0;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.14s ease, border-color 0.14s ease;
}

.detail-copy-button:hover {
  background: #d1fae5;
  border-color: #6ee7b7;
}

.detail-copy-button svg {
  width: 14px;
  height: 14px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px 22px;
  margin: 15px 0 4px;
}

.logistics-meta-grid {
  margin: 0;
  padding: 16px 18px;
}

.shipment-goods-text {
  margin: 0;
  padding: 12px 14px;
  color: var(--text-secondary);
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.meta-grid > div {
  min-width: 0;
}

.meta-grid dt {
  margin-bottom: 4px;
  color: #94a3b8;
  font-size: 11.5px;
}

.meta-grid dd {
  margin: 0;
  overflow: hidden;
  color: #1e293b;
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-field-copy {
  display: inline-block;
  max-width: 100%;
  overflow: hidden;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  text-overflow: ellipsis;
  vertical-align: bottom;
  white-space: nowrap;
  cursor: copy;
  touch-action: manipulation;
}

.detail-field-copy:hover {
  color: #08745a;
}

.detail-field-copy:focus-visible {
  outline: 1px solid #08745a;
  outline-offset: -1px;
}

.summary-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  overflow: hidden;
  background: #f8fafc;
  border: 1px solid #e5eaf0;
  border-radius: 8px;
}

.summary-strip > div {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
  padding: 13px 16px;
  border-right: 1px solid #e5eaf0;
}

.summary-strip > div:last-child {
  border-right: 0;
}

.summary-strip span {
  color: #64748b;
  font-size: 11.5px;
}

.summary-strip strong {
  overflow: hidden;
  color: #0f172a;
  font-size: 16px;
  font-variant-numeric: tabular-nums;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.financial-summary-strip .received-amount strong {
  color: #059669;
}

.financial-summary-strip .outstanding-amount strong {
  color: #dc2626;
}

.financial-summary-strip {
  margin: 15px;
}

.detail-section {
  margin-top: 14px;
  overflow: hidden;
}

.section-heading {
  display: flex;
  min-height: 48px;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  border-bottom: 1px solid #edf1f5;
}

.section-heading > div {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.section-heading h3 {
  margin: 0;
  color: #1e293b;
  font-size: 14px;
  font-weight: 700;
}

.section-heading span {
  color: #94a3b8;
  font-size: 11.5px;
}

.detail-table-scroll {
  overflow-x: auto;
  padding-right: 12px;
}

.detail-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
}

.detail-table th {
  height: 38px;
  padding: 0 8px;
  color: #64748b;
  background: #f8fafc;
  border-bottom: 1px solid #e5eaf0;
  font-size: 11.5px;
  font-weight: 600;
  text-align: left;
  white-space: nowrap;
}

.detail-table td {
  height: 46px;
  padding: 6px 8px;
  color: #334155;
  border-bottom: 1px solid #f1f5f9;
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-table tr:last-child td {
  border-bottom: 0;
}

.detail-table th:is([data-layout-column-index="1"], :not([data-layout-column-index]):nth-child(1)) { width: 45px; text-align: center; }
.detail-table .material-detail-column { width: auto; min-width: 120px; }
.detail-table th:is([data-layout-column-index="3"], :not([data-layout-column-index]):nth-child(3)) { width: 90px; }
.detail-table th:is([data-layout-column-index="4"], :not([data-layout-column-index]):nth-child(4)) { width: 50px; text-align: center; }
.detail-table th:is([data-layout-column-index="5"], :not([data-layout-column-index]):nth-child(5)) { width: 55px; }
.detail-table th:is([data-layout-column-index="6"], :not([data-layout-column-index]):nth-child(6)) { width: 65px; }
.detail-table th:is([data-layout-column-index="7"], :not([data-layout-column-index]):nth-child(7)) { width: 75px; }
.detail-table th:is([data-layout-column-index="8"], :not([data-layout-column-index]):nth-child(8)) { width: 85px; }
.detail-table th:is([data-layout-column-index="9"], :not([data-layout-column-index]):nth-child(9)) { width: 95px; }

.order-goods-table {
  min-width: 880px;
}

.order-goods-table th:is([data-layout-column-index="1"], :not([data-layout-column-index]):nth-child(1)) { width: 45px; text-align: center; }
.order-goods-table .material-detail-column { width: auto; min-width: 130px; }
.order-goods-table th:is([data-layout-column-index="3"], :not([data-layout-column-index]):nth-child(3)) { width: 90px; }
.order-goods-table th:is([data-layout-column-index="4"], :not([data-layout-column-index]):nth-child(4)) { width: 50px; text-align: center; }
.order-goods-table th:is([data-layout-column-index="5"], :not([data-layout-column-index]):nth-child(5)) { width: 55px; }
.order-goods-table th:is([data-layout-column-index="6"], :not([data-layout-column-index]):nth-child(6)) { width: 65px; }
.order-goods-table th:is([data-layout-column-index="7"], :not([data-layout-column-index]):nth-child(7)) { width: 75px; }
.order-goods-table th:is([data-layout-column-index="8"], :not([data-layout-column-index]):nth-child(8)) { width: 88px; }
.order-goods-table th:is([data-layout-column-index="9"], :not([data-layout-column-index]):nth-child(9)) { width: 62px; }
.order-goods-table th:is([data-layout-column-index="10"], :not([data-layout-column-index]):nth-child(10)) { width: 85px; }
.order-goods-table th:is([data-layout-column-index="11"], :not([data-layout-column-index]):nth-child(11)) { width: 95px; }

.order-goods-table th:last-child,
.order-goods-table td:last-child {
  padding-right: 14px;
}

.detail-table td:is([data-layout-column-index="1"], :not([data-layout-column-index]):first-child) {
  text-align: center;
}

.detail-table td strong {
  display: block;
  overflow: hidden;
  color: #1e293b;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-table tfoot {
  background: #f8fafc;
  font-weight: 600;
}

.detail-total-row td {
  color: #0f172a;
  border-top: 1px solid #e2e8f0;
  border-bottom: none;
  font-weight: 700;
}

.detail-total-label {
  text-align: right !important;
  color: #475569 !important;
}

.order-goods-table .detail-total-label {
  padding-left: 20px !important;
  text-align: left !important;
}

.item-amount {
  color: #0f172a !important;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.detail-modal-empty {
  height: 140px !important;
  color: #94a3b8 !important;
  text-align: center;
}

.detail-modal-footer {
  display: flex;
  min-height: 64px;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 18px;
  background: #fff;
  border-top: 1px solid #e5eaf0;
}

.detail-modal-left-actions,
.detail-modal-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.detail-modal-left-actions {
  justify-content: flex-start;
}

.detail-modal-actions {
  justify-content: flex-end;
  margin-left: auto;
}

.button-edit {
  color: #fff;
  background: #2563eb;
  border-color: #2563eb;
  box-shadow: 0 2px 5px rgba(37, 99, 235, 0.2);
}

.button-edit:hover:not(:disabled) {
  background: #1d4ed8;
  border-color: #1d4ed8;
}

.detail-modal-actions .button-primary {
  color: #fff;
  background: var(--accent, #0f9f78);
  border-color: var(--accent, #0f9f78);
  box-shadow: 0 2px 5px rgba(15, 159, 120, 0.18);
}

.detail-modal-actions .button-primary:hover:not(:disabled) {
  background: var(--accent-dark, #08745a);
  border-color: var(--accent-dark, #08745a);
}

.button-audit {
  color: #fff;
  background: var(--accent, #0f9f78);
  border-color: var(--accent, #0f9f78);
  box-shadow: 0 2px 5px rgba(15, 159, 120, 0.18);
}

.button-audit:hover:not(:disabled) {
  background: var(--accent-dark, #08745a);
  border-color: var(--accent-dark, #08745a);
}

/* 滑动审核 */
.audit-slide-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.audit-slide-track {
  --audit-slide-progress: 0;
  position: relative;
  width: 244px;
  max-width: calc(100vw - 150px);
  height: 40px;
  overflow: hidden;
  background: #f1f5f9;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  box-shadow: inset 0 1px 2px rgba(15, 23, 42, 0.08);
}

.audit-slide-progress {
  position: absolute;
  inset: 0 auto 0 0;
  width: calc(var(--audit-slide-progress) * 1%);
  background: linear-gradient(90deg, #a7f3d0, #0f9f78);
  transition: width 0.08s linear;
}

.audit-slide-label {
  position: absolute;
  inset: 0;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding-left: 28px;
  color: #475569;
  font-size: 12px;
  font-weight: 650;
  pointer-events: none;
  transition: color 0.18s ease;
}

.audit-slide-track.loading .audit-slide-label {
  color: #fff;
}

.audit-slide-input {
  position: absolute;
  inset: 3px;
  z-index: 2;
  width: calc(100% - 6px);
  height: 34px;
  margin: 0;
  appearance: none;
  -webkit-appearance: none;
  background: transparent;
  cursor: grab;
  touch-action: none;
}

.audit-slide-input:active {
  cursor: grabbing;
}

.audit-slide-input:disabled {
  cursor: wait;
}

.audit-slide-input::-webkit-slider-runnable-track {
  height: 34px;
  background: transparent;
}

.audit-slide-input::-webkit-slider-thumb {
  width: 34px;
  height: 34px;
  margin-top: 0;
  appearance: none;
  -webkit-appearance: none;
  background: #fff;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.18);
}

.audit-slide-input::-moz-range-track {
  height: 34px;
  background: transparent;
  border: 0;
}

.audit-slide-input::-moz-range-progress {
  height: 34px;
  background: transparent;
}

.audit-slide-input::-moz-range-thumb {
  width: 32px;
  height: 32px;
  background: #fff;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.18);
}

.audit-slide-input:focus-visible {
  outline: 2px solid var(--accent, #0f9f78);
  outline-offset: -2px;
  border-radius: 6px;
}

.audit-slide-cancel {
  display: inline-flex;
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: #64748b;
  background: #fff;
  border: 1px solid #cbd5e1;
  border-radius: 7px;
  cursor: pointer;
}

.audit-slide-cancel:hover:not(:disabled) {
  color: #dc2626;
  background: #fef2f2;
  border-color: #fecaca;
}

.audit-slide-cancel:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.audit-slide-cancel svg {
  width: 16px;
  height: 16px;
}

.button-reverse-audit {
  color: #b45309;
  background: #fffbeb;
  border-color: #fde68a;
}

.button-reverse-audit:hover:not(:disabled) {
  color: #92400e;
  background: #fef3c7;
  border-color: #fcd34d;
}

.button-force-complete {
  color: #fff;
  background: #f59e0b;
  border-color: #f59e0b;
  box-shadow: 0 2px 5px rgba(245, 158, 11, 0.2);
}

.button-force-complete:hover:not(:disabled) {
  background: #d97706;
  border-color: #d97706;
}

.button-danger-light {
  color: #dc2626;
  background: #fff;
  border-color: #fecaca;
}

.button-danger-light:hover:not(:disabled) {
  color: #fff;
  background: #ef4444;
  border-color: #dc2626;
}

.detail-modal-enter-active,
.detail-modal-leave-active {
  transition: opacity 0.18s ease;
}

.detail-modal-enter-active .detail-modal,
.detail-modal-leave-active .detail-modal {
  transition: transform 0.2s ease, opacity 0.18s ease;
}

.detail-modal-enter-from,
.detail-modal-leave-to {
  opacity: 0;
}

.detail-modal-enter-from .detail-modal,
.detail-modal-leave-to .detail-modal {
  opacity: 0;
  transform: translateY(10px) scale(0.985);
}

/* 运费明细 / 展开弹窗 / 商品明细弹窗 */
.expand-modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  backdrop-filter: blur(2px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
  z-index: 99999;
}

.expand-modal,
.freight-detail-modal,
.order-detail-modal {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 22px 24px;
  max-width: 92vw;
  max-height: 88vh;
  overflow-y: auto;
  box-shadow: 0 20px 50px rgba(15, 23, 42, 0.2);
}

.expand-modal,
.freight-detail-modal {
  width: 480px;
}

.order-detail-modal {
  width: 860px;
}

.expand-modal-header,
.freight-modal-header,
.order-detail-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 18px;
  padding-bottom: 12px;
  border-bottom: 1px solid #eef2f6;
}

.expand-modal-header h3,
.freight-modal-header h3,
.order-detail-header h3 {
  font-size: 16px;
  font-weight: 700;
  color: #0f172a;
  margin: 0;
}

.modal-close-btn {
  background: none;
  border: none;
  font-size: 20px;
  color: #94a3b8;
  cursor: pointer;
  padding: 0;
  width: 30px;
  height: 30px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 7px;
  transition: all 0.16s ease;
}

.modal-close-btn:hover {
  background: #f1f5f9;
  color: #0f172a;
}

.freight-modal-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.freight-info {
  background: #f8fafc;
  border: 1px solid #eef2f6;
  padding: 12px 14px;
  border-radius: 8px;
}

.info-row {
  display: flex;
  align-items: center;
  margin-bottom: 6px;
  font-size: 13px;
}

.info-row:last-child {
  margin-bottom: 0;
}

.info-row .label {
  font-weight: 600;
  color: #64748b;
  min-width: 86px;
}

.info-row .value {
  color: #0f172a;
  font-weight: 600;
}

.freight-items {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.freight-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 11px 14px;
  background: #f8fafc;
  border-radius: 8px;
  border-left: 3.5px solid #0284c7;
}

.item-note {
  font-size: 13.5px;
  color: #334155;
  font-weight: 500;
}

.freight-item .item-amount {
  font-size: 15px;
  color: #0284c7 !important;
  font-weight: 700;
}

.freight-total {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  padding-top: 12px;
  border-top: 1px solid #e2e8f0;
}

.total-label {
  font-size: 14px;
  font-weight: 700;
  color: #334155;
}

.total-amount {
  font-size: 19px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: #0284c7;
}

/* 中等宽度容器响应 */
@container (max-width: 1120px) {
  .search-grid,
  .search-grid.is-logistics {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .toolbar-actions {
    margin-left: 0 !important;
    padding-left: 0 !important;
    border-left: 0 !important;
    flex-wrap: wrap;
    justify-content: flex-end;
  }

  .search-grid:not(.is-logistics) .search-actions {
    grid-column: 1;
  }

  .search-grid.is-logistics .toolbar-actions {
    grid-column: 1 / -1;
  }
}

/* ==================== 桌面端视觉精修（不影响 ≤780px 移动端） ==================== */
@media (min-width: 781px) {
  .mobile-select-bar,
  .mobile-select-toggle {
    display: none;
  }

  /* 筛选区（左）与全局操作区（右）清晰分组 */
  .toolbar-actions {
    margin-left: auto;
    padding-left: 12px;
    border-left: 1px solid var(--border);
  }

  /* 未勾选订单时隐藏桌面端“批量删除”，释放空间；勾选后立即红色高亮浮现 */
  .button-delete:not(.has-selection) {
    display: none;
  }

  /* 「查询」采用清新描边态，将唯一实心主绿焦点留给「+ 新增订单」 */
  .search-actions .button-primary {
    color: var(--accent-dark);
    background: var(--accent-soft);
    border-color: var(--accent-border);
    box-shadow: none;
  }

  .search-actions .button-primary:hover:not(:disabled) {
    color: #fff;
    background: var(--accent);
    border-color: var(--accent);
  }

  /* 门店分类：干净下划线 Tab，与状态胶囊形成主次层级 */
  .material-type-slider {
    gap: 4px;
    padding: 0;
    background: transparent;
    border-radius: 0;
  }

  .material-type-slider .slider-tab {
    height: 36px;
    padding: 0 11px;
    color: #64748b;
    border-bottom: 2px solid transparent;
    border-radius: 0;
  }

  .material-type-slider .slider-tab:hover {
    color: #0f172a;
    background: transparent;
  }

  .material-type-slider .slider-tab.active {
    color: var(--accent-dark);
    background: transparent;
    border-bottom-color: var(--accent);
    box-shadow: none;
  }

  /* 两组筛选之间的竖线分隔 */
  .material-type-slider + .status-filter-slider {
    position: relative;
    margin-left: 24px;
  }

  .material-type-slider + .status-filter-slider::before {
    content: '';
    position: absolute;
    top: 50%;
    left: -13px;
    height: 18px;
    border-left: 1px solid var(--border);
    transform: translateY(-50%);
  }

  /* 状态筛选：浅灰轨道 + 白底浮起胶囊 */
  .status-filter-slider {
    gap: 2px;
    padding: 3px;
    background: #f1f5f9;
    border: 1px solid #e5eaf0;
    border-radius: 8px;
  }

  .status-filter-slider .slider-tab {
    height: 29px;
    padding: 0 11px;
    color: #475569;
    font-size: 12.5px;
  }

  .status-filter-slider .slider-tab:hover {
    color: #0f172a;
    background: rgba(255, 255, 255, 0.55);
  }

  .status-filter-slider .slider-tab.active {
    color: var(--accent-dark);
    background: #fff;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08), 0 0 0 1px rgba(15, 23, 42, 0.04);
  }

  .status-filter-slider .count-badge {
    min-width: 18px;
    height: 18px;
    padding: 0 5px;
    color: #64748b;
    background: rgba(15, 23, 42, 0.06);
    font-weight: 600;
  }

  .status-filter-slider .slider-tab.active .count-badge {
    color: var(--accent-dark);
    background: var(--accent-soft);
  }
}

/* ==================== 移动端样式（完整保留原有交互体验） ==================== */
@media (max-width: 780px) {
  .search-panel-shell {
    margin-bottom: 0;
  }

  .search-panel-shell:has(.search-panel.is-mobile-collapsed) {
    display: none;
  }

  .search-panel-content {
    padding-bottom: 0;
  }

  .search-panel {
    padding: 12px;
    border-radius: 7px;
  }

  .search-panel.is-mobile-collapsed .field-group,
  .search-panel.is-mobile-collapsed .search-actions {
    display: none;
  }

  .mobile-search-toggle {
    display: none;
  }

  .page-notice {
    top: 12px;
    min-width: 0;
    max-width: calc(100vw - 32px);
  }

  .table-scroll {
    display: none;
  }

  .mobile-order-list {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
    padding: 0;
    background: #fff;
  }

  .mobile-order-print-action {
    display: inline-flex;
    align-items: center;
    gap: 5px;
  }

  .mobile-order-print-action svg {
    width: 15px;
    height: 15px;
  }

  .records-panel {
    margin-top: 0;
    border-radius: 7px;
  }

  .records-toolbar {
    align-items: stretch;
    flex-direction: column;
    gap: 8px;
    padding: 10px 12px;
  }

  .toolbar-filters {
    width: 100%;
    align-items: stretch;
    flex-direction: column;
    gap: 6px;
  }

  .material-type-slider,
  .status-filter-slider {
    position: relative;
    width: 100%;
    max-width: 100%;
    margin-left: 0;
    gap: 2px;
    padding: 3px;
    background: #f1f5f9;
    border-radius: 8px;
    box-shadow: none;
    overflow-x: auto;
    scrollbar-width: none;
    mask-image: linear-gradient(to right, #000 calc(100% - 28px), transparent);
  }

  .material-type-slider::-webkit-scrollbar,
  .status-filter-slider::-webkit-scrollbar {
    display: none;
  }

  .slider-tab {
    flex: 0 0 auto;
    height: 30px;
    padding: 0 12px;
    color: var(--text-secondary);
  }

  .material-type-slider .slider-tab.active,
  .status-filter-slider .slider-tab.active {
    color: var(--accent-dark);
    background: #fff;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
  }

  .material-type-slider .count-badge,
  .status-filter-slider .count-badge {
    min-width: 18px;
    height: 18px;
    padding: 0 5px;
    color: var(--text-muted);
    background: rgba(15, 23, 42, 0.06);
    font-weight: 600;
  }

  .material-type-slider .slider-tab.active .count-badge,
  .status-filter-slider .slider-tab.active .count-badge {
    color: var(--accent-dark);
    background: var(--accent-soft);
  }

  .selection-count {
    margin-left: 0;
    align-self: flex-start;
  }

  .toolbar-actions {
    width: 100%;
    flex-wrap: wrap;
    justify-content: flex-start;
  }

  .toolbar-actions .button {
    flex: 1 1 auto;
  }

  .confirm-dialog-overlay {
    padding: 16px;
  }

  .confirm-dialog {
    width: calc(100vw - 32px);
    max-width: calc(100vw - 32px);
  }

  .confirm-dialog-footer {
    flex-direction: column-reverse;
  }

  .confirm-dialog-cancel,
  .confirm-dialog-submit {
    width: 100%;
  }

  .search-grid,
  .search-grid.is-logistics {
    grid-template-columns: 1fr;
  }

  .date-field {
    min-width: 0;
  }

  .date-range {
    grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  }

  .date-range input {
    min-width: 0;
    padding: 0 6px;
  }

  .search-actions .button {
    flex: 1 1 auto;
  }

  .mobile-overflow-action,
  .mobile-selection-action {
    display: none;
  }

  .mobile-select-bar {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 12px;
    margin: -4px 0 6px;
  }

  .mobile-select-toggle,
  .mobile-batch-delete {
    height: 30px;
    padding: 0;
    background: transparent;
    border: 0;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
  }

  .mobile-select-toggle {
    color: var(--accent-dark);
  }

  .mobile-select-toggle[aria-pressed="true"] {
    color: var(--text-secondary);
  }

  .mobile-batch-delete {
    color: #c2410c;
  }

  .mobile-batch-delete:disabled {
    color: #c4c9d1;
    cursor: not-allowed;
  }

  .search-panel.is-mobile-collapsed .search-grid:not(:has(.toolbar-actions > :not(.mobile-overflow-action):not(.mobile-selection-action))) {
    display: none;
  }

  .search-panel.is-mobile-collapsed:has(.search-grid:not(:has(.toolbar-actions > :not(.mobile-overflow-action):not(.mobile-selection-action)))) {
    padding: 0;
    border: 0;
    box-shadow: none;
  }

  .search-panel.is-mobile-collapsed .toolbar-actions:not(:has(.mobile-selection-action.has-selection)) {
    display: none;
  }

  .mobile-order-card {
    border-width: 0 0 1px;
    border-radius: 0;
    transition: margin 0.2s ease, border-radius 0.2s ease, box-shadow 0.2s ease;
  }

  .mobile-order-card.expanded {
    position: relative;
    z-index: 1;
    margin: 8px;
    overflow: hidden;
    border-width: 1px;
    border-color: #dde3ea;
    border-radius: 10px;
    box-shadow: 0 4px 16px rgba(15, 23, 42, 0.12);
  }

  .mobile-order-card.expanded .mobile-order-strip {
    border-bottom: 1px solid rgba(15, 23, 42, 0.08);
  }

  .mobile-order-card.expanded .mobile-order-body {
    border-top: 0;
  }

  .mobile-order-card.expanded .mobile-order-body .mobile-order-field > span:first-child,
  .mobile-order-card.expanded .mobile-order-body .mobile-order-product-spec,
  .mobile-order-card.expanded .mobile-order-body .mobile-order-product-calc,
  .mobile-order-card.expanded .mobile-order-body .mobile-order-products-head {
    color: var(--store-text-color, #5b6573);
  }

  .mobile-order-card.expanded .mobile-order-actions {
    border-top-color: #e5e9ef;
  }

  .mobile-order-strip {
    min-height: 64px;
  }

  .mobile-create-fab {
    position: fixed;
    right: 16px;
    bottom: calc(16px + env(safe-area-inset-bottom));
    z-index: 90;
    display: flex;
    width: 52px;
    height: 52px;
    align-items: center;
    justify-content: center;
    padding: 0;
    color: #fff;
    background: var(--accent);
    border: 0;
    border-radius: 50%;
    box-shadow: 0 6px 16px rgba(var(--accent-rgb), 0.35);
    cursor: pointer;
    touch-action: none;
    user-select: none;
    -webkit-user-select: none;
    -webkit-touch-callout: none;
    transition: left 0.22s ease, top 0.22s ease, transform 0.15s ease;
  }

  .mobile-create-fab:active {
    background: var(--accent-dark);
  }

  .mobile-create-fab.is-dragging {
    transform: scale(1.08);
    transition: none;
  }

  .mobile-create-fab:focus-visible {
    outline: 2px solid var(--accent-dark);
    outline-offset: 3px;
  }

  .mobile-create-fab svg {
    width: 24px;
    height: 24px;
    stroke-width: 2.2;
  }

  .detail-modal-layer {
    padding: 0;
  }

  .detail-modal {
    width: 100vw;
    height: 100vh;
    max-height: 100vh;
    border-radius: 0;
  }

  .detail-modal-footer {
    align-items: center;
    flex-wrap: wrap;
  }

  .detail-modal-left-actions,
  .detail-modal-actions {
    width: auto;
  }
}

@media (prefers-reduced-motion: reduce) {
  .mobile-order-card,
  .notice-enter-active,
  .notice-leave-active,
  .confirm-modal-enter-active,
  .confirm-modal-leave-active,
  .confirm-modal-enter-active .confirm-dialog,
  .confirm-modal-leave-active .confirm-dialog {
    transition: none;
  }
}

/* ==================== 顶部页头 + 表格卡片一体化工具栏 ==================== */
.order-page-topbar {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  min-height: 48px;
  margin-bottom: 14px;
  border-bottom: 1px solid var(--border);
}

.topbar-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
  padding-bottom: 8px;
  flex-shrink: 0;
}

.topbar-actions .button {
  height: 36px;
  padding: 0 15px;
  border-radius: 8px;
}

.order-page-topbar .material-type-slider {
  display: flex;
  align-items: center;
  gap: 20px;
  padding: 0;
  background: transparent;
  border-radius: 0;
  box-shadow: none;
}

.order-page-topbar .material-type-slider .slider-tab {
  height: 44px;
  padding: 0 2px;
  gap: 7px;
  color: #475569;
  background: transparent;
  border: 0;
  border-bottom: 2px solid transparent;
  border-radius: 0;
  margin-bottom: -1px;
  font-size: 14px;
  font-weight: 600;
  box-shadow: none;
}

.order-page-topbar .material-type-slider .slider-tab:hover {
  color: #0f172a;
  background: transparent;
}

.order-page-topbar .material-type-slider .slider-tab.active {
  color: var(--accent-dark);
  background: transparent;
  border-bottom-color: var(--accent);
  font-weight: 700;
  box-shadow: none;
}

.tab-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 24px;
  height: 20px;
  padding: 0 7px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: #64748b;
  background: #edf2f7;
}

.order-page-topbar .material-type-slider .slider-tab.active .tab-count {
  color: var(--accent-dark);
  background: var(--accent-soft);
}

.search-icon-actions .icon-button > span {
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
}

/* 桌面端：把筛选条直接嵌入表格卡片顶部右侧 */
@media (min-width: 781px) {
  .records-panel {
    margin-top: 0;
    container: order-records / inline-size;
  }

  .records-toolbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 10px 14px;
    min-height: 58px;
    padding: 10px 16px;
  }

  .toolbar-filters {
    flex: 0 1 auto;
    gap: 10px;
  }

  .status-filter-slider {
    margin-left: 0 !important;
    padding: 3px;
    background: #f1f5f9;
    border: 1px solid #eef2f6;
    border-radius: 9px;
  }

  .status-filter-slider .slider-tab {
    height: 30px;
    padding: 0 12px;
    border-radius: 7px;
    font-size: 13px;
    color: #475569;
  }

  .status-filter-slider .slider-tab.active {
    color: #0f172a;
    background: #ffffff;
    font-weight: 700;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08);
  }

  .status-filter-slider .slider-tab.active .count-badge {
    color: var(--accent-dark);
    background: #e6f7f1;
  }

  /* 页首筛选条内联；下滑后保留占位，在顶栏下展开原筛选面板。 */
  .records-toolbar .search-panel-shell {
    flex: 0 1 auto;
    min-width: 0;
    max-width: 100%;
    margin-left: auto;
  }

  .records-toolbar .search-panel-content {
    position: static;
    background: transparent;
    container-type: normal;
  }

  .records-toolbar .search-panel-shell:not(.is-pinned) .search-panel {
    padding: 0;
    background: transparent;
    border: 0;
    border-radius: 0;
    box-shadow: none;
  }

  .search-panel-shell.is-pinned .search-panel {
    padding: 12px;
  }

  .pinned-order-actions:not(:empty) {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 8px;
    margin-top: 10px;
  }

  .records-toolbar .search-grid,
  .records-toolbar .search-grid.is-logistics {
    display: flex !important;
    flex-wrap: nowrap;
    align-items: center;
    gap: 8px;
  }

  .records-toolbar .field-label {
    display: none;
  }

  .records-toolbar .search-grid .keyword-field {
    flex: 0 1 240px;
    min-width: 96px;
  }

  .records-toolbar .search-grid.is-logistics .keyword-field {
    flex-basis: 210px;
  }

  .records-toolbar .keyword-field input {
    height: 36px;
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    font-size: 13px;
  }

  /* 一体式双日期输入框：[ 年/月/日 ~ 年/月/日 ] */
  .records-toolbar .search-grid .date-field {
    flex: 0 1 auto;
    min-width: 216px;
  }

  .records-toolbar .date-range {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    height: 36px;
    padding: 0 10px;
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    transition: border-color 0.16s ease, box-shadow 0.16s ease;
  }

  .records-toolbar .date-range:hover {
    border-color: #cbd5e1;
  }

  .records-toolbar .date-range:focus-within {
    border-color: var(--accent);
    box-shadow: 0 0 0 3px rgba(var(--accent-rgb), 0.12);
  }

  .records-toolbar .date-range input[type="date"] {
    width: 118px;
    min-width: 0;
    height: 32px;
    padding: 0 2px;
    background: transparent;
    border: 0;
    border-radius: 0;
    box-shadow: none;
    font-size: 12.5px;
    color: #334155;
  }

  .records-toolbar .date-range input[type="date"]:focus {
    box-shadow: none;
  }

  .records-toolbar .date-range > span {
    color: #94a3b8;
    font-size: 12px;
    padding: 0 2px;
  }

  /* 物流模式发货方式下拉框对齐 */
  .records-toolbar .shipping-method-filter {
    flex: 0 1 138px;
    min-width: 90px;
  }

  .records-toolbar .multi-select-trigger {
    height: 36px;
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
  }

  .search-icon-actions {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    flex-shrink: 0;
  }

  .search-icon-actions .icon-button {
    width: auto;
    height: 36px;
    flex: 0 0 auto;
    gap: 4px;
    padding: 0 8px;
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    color: #475569;
  }

  .search-icon-actions .icon-button:hover:not(:disabled) {
    color: var(--accent-dark);
    background: var(--accent-soft);
    border-color: var(--accent-border);
  }

  @container order-records (max-width: 600px) {
    .search-grid.is-logistics .search-icon-actions .icon-button {
      padding-inline: 4px;
    }

    .search-grid.is-logistics .search-icon-actions .icon-button svg {
      display: none;
    }
  }
}

/* 移动端适配：保持折叠搜索、滑块滚动与操作入口不变 */
@media (max-width: 780px) {
  .order-page-topbar {
    margin-bottom: 0;
    padding: 8px 12px 0;
    background: #fff;
    border-bottom: 0;
  }

  .order-page-topbar:not(:has(.material-type-slider)) {
    display: none;
  }

  .topbar-actions {
    display: none;
  }

  .order-page-topbar .material-type-slider {
    width: 100%;
    gap: 4px;
    padding: 3px;
    background: #f1f5f9;
    border-radius: 8px;
    overflow-x: auto;
  }

  .order-page-topbar .material-type-slider .slider-tab {
    height: 30px;
    padding: 0 11px;
    margin-bottom: 0;
    border-bottom: 0;
    border-radius: 6px;
    font-size: 13px;
  }

  .order-page-topbar .material-type-slider .slider-tab.active {
    background: #fff;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
  }

  .records-toolbar .search-panel-shell {
    /* The fixed filter must not add a flex gap and trigger scroll-to-collapse. */
    position: absolute;
  }

  .search-icon-actions {
    display: flex;
    gap: 8px;
    width: 100%;
  }

  .search-icon-actions .icon-button {
    flex: 1 1 0;
    width: auto;
    gap: 6px;
  }
}

@media (max-width: 520px) {
  .logistics-export-options {
    grid-template-columns: 1fr;
    gap: 10px;
    padding: 10px 14px;
  }

  .logistics-export-save-status {
    flex-basis: 100%;
  }
}
</style>

<style scoped src="@/assets/styles/table-row-actions.css"></style>
