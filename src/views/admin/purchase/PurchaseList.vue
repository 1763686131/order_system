<template>
  <div class="purchase-list-page" :class="{ 'is-inbound': isInbound, 'is-application-queue': isApplicationQueue, 'is-return': isReturn }">
    <ExportSettingsDialog
      v-if="!isReturn"
      v-model="exportDialogVisible"
      :scope="isInbound ? 'purchase-inbound' : 'purchase-orders'"
      :columns="exportColumns"
      :title="`${isApplicationQueue ? '采购申请' : isInbound ? '采购入库单' : '采购订单'}导出字段设置`"
      @export="exportConfiguredRecords"
    />
    <Transition name="notice">
      <div v-if="notice" class="page-notice" role="status">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="9"></circle>
          <path d="m8 12 2.7 2.7L16.5 9"></path>
        </svg>
        <span>{{ notice }}</span>
        <button type="button" title="关闭提示" @click="notice = ''">×</button>
      </div>
    </Transition>

    <header class="purchase-page-toolbar">
      <div class="purchase-toolbar-identity">
        <nav v-if="isInbound" class="purchase-flow-switch" aria-label="采购执行类型">
          <button
            type="button"
            :aria-pressed="!isApplicationQueue"
            :class="{ active: !isApplicationQueue }"
            @click="setInboundView('receipts')"
          >
            实收入库 <span>{{ inboundCount }}</span>
          </button>
          <button
            type="button"
            :aria-pressed="isApplicationQueue"
            :class="{ active: isApplicationQueue }"
            @click="setInboundView('applications')"
          >
            采购申请 <span>{{ applicationCount }}</span>
          </button>
        </nav>
        <div v-else class="purchase-page-heading">
          <span>采购管理</span>
          <h1>{{ isReturn ? '采购退货' : '采购订单' }}</h1>
        </div>
        <button
          v-if="!isReturn"
          class="flow-help-button"
          type="button"
          :aria-expanded="flowHelpOpen"
          aria-label="采购流程说明"
          title="采购流程说明"
          @click="flowHelpOpen = !flowHelpOpen"
        >
          <CircleHelp :size="14" aria-hidden="true" />
        </button>
      </div>

      <div class="purchase-page-actions">
        <button
          v-if="isInbound && canViewPurchaseOrders"
          class="button button-secondary"
          type="button"
          @click="router.push({ name: 'admin-purchase-orders' })"
        >
          查看采购订单
        </button>
        <button
          v-if="!isInbound && !isReturn && canManageInbound"
          class="button button-secondary"
          type="button"
          @click="router.push({ name: 'admin-purchase-inbound' })"
        >
          查看采购执行
        </button>
      </div>
      <div v-if="flowHelpOpen && !isReturn" class="purchase-flow-note" role="note">
        <strong>{{ isInbound ? (isApplicationQueue ? '采购申请处理' : '实收入库记录') : '采购计划与订单' }}</strong>
        <p v-if="isInbound && isApplicationQueue">仓库在这里提交采购申请。采购人员在采购订单中审核，仓库随后在实收入库中登记收货。</p>
        <p v-else-if="isInbound">打开采购订单收货记录，可查看已收、待收数量和历史批次。无订单的到货可提交独立入库，采购审核通过后更新库存。</p>
        <p v-else>采购人员在这里审核采购申请和独立入库。申请通过后由仓库分批收货，独立入库通过后会生成正式订单并完成入库。</p>
      </div>
    </header>

    <section class="purchase-filters-panel" aria-label="采购列表筛选">
      <div class="purchase-search-row">
        <nav class="store-filter-switch" aria-label="按门店筛选">
          <button
            v-for="store in storeTabs"
            :key="store.id"
            type="button"
            :class="{ active: filters.storeId === store.id }"
            :aria-pressed="filters.storeId === store.id"
            @click="setStoreFilter(store.id)"
          >
            {{ store.name }}
          </button>
        </nav>
        <label class="compact-keyword">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"></circle><path d="m16 16 4.5 4.5"></path></svg>
          <input v-model.trim="filters.keyword" type="search" :aria-label="'搜索' + searchHint" :placeholder="searchHint" />
        </label>
        <div class="compact-date-range" :class="{ 'with-date-type': isReceiptQueue }" role="group" :aria-label="isReturn ? '业务日期范围' : isReceiptQueue ? '收货日期范围' : '申请日期范围'">
          <select v-if="isReceiptQueue" v-model="filters.dateField" aria-label="筛选日期类型">
            <option value="">入库日期</option>
            <option value="expected">预计到货</option>
          </select>
          <input v-model="filters.startDate" type="date" :max="filters.endDate || undefined" aria-label="开始日期" />
          <span aria-hidden="true">至</span>
          <input v-model="filters.endDate" type="date" :min="filters.startDate || undefined" aria-label="结束日期" />
        </div>
        <button class="reset-filters-button" type="button" :disabled="!hasActiveFilters" @click="resetFilters">重置</button>
        <button v-if="!isInbound" class="more-filters-button" type="button" :aria-expanded="advancedFiltersOpen" @click="advancedFiltersOpen = !advancedFiltersOpen">
          更多筛选 <span v-if="advancedFilterCount" class="count-badge">{{ advancedFilterCount }}</span>
          <ChevronDown :size="14" :class="{ 'is-expanded': advancedFiltersOpen }" aria-hidden="true" />
        </button>
        <div class="purchase-filter-actions">
          <button
            v-if="isInbound && canDelete && (selectedIds.size || deleting)"
            class="button button-danger"
            type="button"
            :disabled="loading || deleting"
            @click="confirmDeleteSelected"
          >
            <Trash2 :size="15" aria-hidden="true" />{{ deleting ? '删除中...' : '批量删除' }}
          </button>
          <template v-if="!isReturn">
            <button v-if="canExport" class="button button-export" type="button" @click="exportRecords">
              <Download :size="14" aria-hidden="true" />导出 Excel
            </button>
            <button
              v-if="canCreateRecord"
              class="button button-primary"
              type="button"
              :data-tutorial-target="isInbound && !isApplicationQueue ? 'purchase-inbound-add' : !isInbound ? 'purchase-order-add' : undefined"
              @click="createRecord"
            >
              <Plus :size="15" aria-hidden="true" />
              {{ isInbound ? (isApplicationQueue ? '新增采购申请' : '新增独立入库') : '新增采购订单' }}
            </button>
          </template>
          <button v-else-if="canReturn('create')" class="button button-primary" type="button" @click="createReturn">
            <Plus :size="15" aria-hidden="true" />新增采购退货
          </button>
        </div>
      </div>

      <div class="purchase-status-row">
        <nav class="purchase-status-tabs" aria-label="按单据状态筛选">
          <button
            v-for="tab in statusTabs"
            :key="tab.key"
            :class="['slider-tab', `status-tone-${tab.tone}`, {
              active: filters.status === tab.key,
              'is-empty': tab.count === 0,
              'has-divider': tab.dividerBefore
            }]"
            :data-status="tab.key"
            :title="tab.label"
            type="button"
            :aria-pressed="filters.status === tab.key"
            @click="setStatusFilter(tab.key)"
          >
            <span>{{ tab.shortLabel || tab.label }}</span>
            <span class="count-badge">{{ tab.count }}</span>
          </button>
        </nav>
        <div class="purchase-search-result">
          <span v-if="isInbound && selectedIds.size" class="selection-count">已选中 <strong>{{ selectedIds.size }}</strong> 项</span>
          <span aria-live="polite">共 {{ filteredRecords.length }} 条记录</span>
          <button class="icon-button refresh-button" type="button" title="刷新列表" aria-label="刷新列表" :disabled="loading" @click="refreshData()">
            <RefreshCw :size="14" aria-hidden="true" />
          </button>
        </div>
      </div>

      <div v-if="advancedFiltersOpen && !isInbound" class="purchase-advanced-filters">
        <label v-if="isReturn" class="advanced-filter-field">
          <span>供应商</span>
          <select v-model="filters.supplierId">
            <option value="">全部供应商</option>
            <option v-for="supplier in returnSuppliersForFilter" :key="supplier.id" :value="String(supplier.id)">{{ supplier.supplierName }}</option>
          </select>
        </label>
        <template v-else>
          <label class="advanced-filter-field">
            <span>开票状态</span>
            <select v-model="filters.invoiceStatus">
              <option value="">全部</option>
              <option v-for="(label, key) in invoiceLabels" :key="key" :value="key">{{ label }}</option>
            </select>
          </label>
          <label class="advanced-filter-field">
            <span>付款状态</span>
            <select v-model="filters.paymentStatus">
              <option value="">全部</option>
              <option v-for="(label, key) in paymentFilterLabels" :key="key" :value="key">{{ label }}</option>
            </select>
          </label>
        </template>
      </div>
    </section>

    <template v-if="isReturn">
      <section class="records-panel">
        <div v-if="returnError" class="notice-bar return-error" role="alert">{{ returnError }}</div>
        <div class="return-summary">
          <span>已审核退货金额<strong>{{ formatMoney(returnAuditedTotal) }}</strong></span>
          <span>已审核单据<strong>{{ returnAuditedCount }}</strong></span>
        </div>
        <div class="table-scroll">
          <table v-table-layout="listLayoutOptions" class="records-table return-records-table">
            <colgroup>
              <col style="width: 9%">
              <col style="width: 10%">
              <col style="width: 14%">
              <col style="width: 8%">
              <col style="width: 5%">
              <col style="width: 9%">
              <col style="width: 10%">
              <col style="width: 10%">
              <col style="width: 7%">
              <col style="width: 9%">
              <col style="width: 136px">
            </colgroup>
            <thead>
              <tr>
                <th>退货单号</th>
                <th class="document-type-column">单据类型</th>
                <th>供应商 / 门店</th>
                <th>业务日期</th>
                <th>明细数</th>
                <th>退货数量</th>
                <th>原成本</th>
                <th>确认退货金额</th>
                <th>状态</th>
                <th>制单 / 审核</th>
                <th class="table-action-column" data-column-fixed="end" data-resizable="false">操作</th>
              </tr>
            </thead>
            <tbody v-if="loading">
              <tr v-for="index in 6" :key="`return-skeleton-${index}`" class="skeleton-row">
                <td v-for="column in recordTableColumnCount" :key="column"><span></span></td>
              </tr>
            </tbody>
            <tbody v-else-if="paginatedRecords.length">
              <tr v-for="record in paginatedRecords" :key="record.id" class="record-row">
                <td>
                  <button class="document-link" type="button" @click="openReturnDetail(record)">
                    {{ record.documentNo }}
                  </button>
                </td>
                <td class="document-type-column">
                  <span class="document-type-tag" :class="`type-${documentTypeFor(record).key}`">
                    <component :is="documentTypeFor(record).icon" :size="14" aria-hidden="true" />
                    <span>{{ documentTypeFor(record).label }}</span>
                  </span>
                </td>
                <td>
                  <div class="primary-cell">{{ record.supplierName }}</div>
                  <div class="secondary-cell">{{ record.storeName }}</div>
                </td>
                <td class="date-cell">{{ formatDate(record.businessDate) }}</td>
                <td>{{ record.items?.length || 0 }}</td>
                <td class="quantity-cell">{{ returnQuantityLabel(record) }}</td>
                <td class="amount-cell">¥ {{ formatMoney(record.originalCost) }}</td>
                <td class="amount-cell">¥ {{ formatMoney(record.returnAmount) }}</td>
                <td>
                  <span class="status-tag" :class="`status-${returnStatusClass(record.status)}`">
                    <i></i>{{ returnStatusLabels[record.status] || record.status }}
                  </span>
                  <div v-if="record.lockedAt" class="secondary-cell">已锁期</div>
                </td>
                <td>
                  <div class="primary-cell">{{ record.createdBy || '-' }}</div>
                  <div class="secondary-cell">{{ record.auditedBy || '-' }}</div>
                </td>
                <td class="table-action-column" @click.stop @keydown.stop>
                  <div class="table-row-actions">
                    <button class="table-action-button" type="button" title="查看详情" :aria-label="`查看${record.documentNo}详情`" @click="openReturnDetail(record)">
                      <Eye :size="15" aria-hidden="true" />
                    </button>
                    <button v-if="record.status === 'draft' && !record.lockedAt && canReturn('edit')" class="table-action-button" type="button" title="编辑草稿" :aria-label="`编辑草稿${record.documentNo}`" @click="editReturn(record)">
                      <Pencil :size="15" aria-hidden="true" />
                    </button>
                    <button v-if="['draft', 'reversed'].includes(record.status) && !record.lockedAt && canReturn('audit')" class="table-action-button" type="button" title="审核退货" :aria-label="`审核退货${record.documentNo}`" @click="confirmReturnAction(record, 'audit')">
                      <Check :size="15" aria-hidden="true" />
                    </button>
                    <button v-if="record.status === 'audited' && !record.lockedAt && canReturn('reverse_audit')" class="table-action-button is-danger" type="button" title="反审核" :aria-label="`反审核${record.documentNo}`" @click="confirmReturnAction(record, 'reverse-audit')">
                      <RotateCcw :size="15" aria-hidden="true" />
                    </button>
                    <button v-if="record.status === 'draft' && !record.lockedAt && canReturn('delete')" class="table-action-button is-danger" type="button" title="删除草稿" :aria-label="`删除草稿${record.documentNo}`" @click="confirmReturnAction(record, 'delete')">
                      <Trash2 :size="15" aria-hidden="true" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
            <tbody v-else>
              <tr>
                <td :colspan="recordTableColumnCount" class="empty-cell">
                  <div class="empty-state">
                    <div class="empty-icon">
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11l2.5 2.5v13a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 18.5Z"></path>
                        <path d="M8 8h8M8 12h8M8 16h5"></path>
                      </svg>
                    </div>
                    <strong>暂无采购退货记录</strong>
                    <span>调整筛选条件，或创建一张新的采购退货单</span>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="table-footer">
          <div class="selection-summary">共 {{ filteredRecords.length }} 条</div>
          <div class="pagination">
            <span>共 {{ filteredRecords.length }} 条</span>
            <button type="button" :disabled="currentPage === 1" @click="currentPage -= 1">上一页</button>
            <button
              v-for="page in pageNumbers"
              :key="page"
              type="button"
              :class="{ active: page === currentPage }"
              @click="currentPage = page"
            >
              {{ page }}
            </button>
            <button type="button" :disabled="currentPage === totalPages" @click="currentPage += 1">下一页</button>
          </div>
        </div>
      </section>
      <CustomModal
        :visible="Boolean(returnPendingAction)"
        :title="returnActionTitle"
        :message="returnActionMessage"
        @confirm="actReturn"
        @cancel="returnPendingAction = null"
      />
    </template>
    <template v-else>
    <section class="records-panel">
      <div class="table-scroll">
        <table v-table-layout="listLayoutOptions" class="records-table">
          <colgroup v-if="isInbound" v-memo="[isApplicationQueue, showSelection]">
            <col v-if="showSelection" style="width: 38px">
            <col style="width: 166px">
            <col style="width: 120px">
            <col style="width: 110px">
            <col style="width: 120px">
            <col style="width: 140px">
            <col style="width: 170px">
            <col v-if="isApplicationQueue" style="width: 110px">
            <col :style="{ width: isApplicationQueue ? '110px' : '260px' }">
            <col v-if="isApplicationQueue" style="width: 90px">
            <col style="width: 115px">
            <col>
            <col :style="{ width: isApplicationQueue ? '106px' : '160px' }">
          </colgroup>
          <colgroup v-else-if="!isReturn">
            <col style="width: 124px">
            <col style="width: 108px">
            <col style="width: 88px">
            <col style="width: 56px">
            <col style="width: 92px">
            <col style="width: 110px">
            <col style="width: 100px">
            <col style="width: 100px">
            <col style="width: 92px">
            <col style="width: 120px">
            <col style="width: 84px">
            <col style="width: 78px">
            <col>
            <col style="width: 136px">
          </colgroup>
          <thead>
            <tr>
              <th v-if="showSelection" class="checkbox-column" data-column-key="selection" data-resizable="false">
                <input
                  type="checkbox"
                  :checked="isAllPageSelected"
                  :indeterminate="isSomePageSelected"
                  :disabled="!currentPageIds.length"
                  aria-label="选择当前页"
                  @change="togglePageSelection"
                />
              </th>
              <th data-column-key="document-no">{{ isApplicationQueue ? '申请单号' : isInbound ? '入库 / 采购单号' : '采购单号' }}</th>
              <th class="document-type-column">单据类型</th>
              <th data-column-key="document-date">{{ isApplicationQueue ? '申请日期' : isInbound ? '预计 / 入库日期' : '申请日期' }}</th>
              <th v-if="isInbound">仓库</th>
              <th v-else>门店</th>
              <th>{{ isApplicationQueue ? '申请人' : '供应商' }}</th>
              <th data-column-key="products">物料摘要</th>
              <th v-if="!isReceiptQueue" data-column-key="purchase-quantity">计划采购数量</th>
              <th
                v-if="isInbound"
                :class="{ 'receipt-progress-column': isReceiptQueue }"
                :data-column-key="isReceiptQueue ? 'receipt-progress' : 'expected-date'"
                :data-min-width="isApplicationQueue ? 76 : 234"
              >{{ isApplicationQueue ? '期望到货日' : '收货进度 / 实收' }}</th>
              <th v-if="isApplicationQueue">等待时长</th>
              <th v-if="!isInbound">应付金额</th>
              <template v-if="!isInbound">
                <th class="finance-column amount-cell">付款金额</th>
                <th class="finance-column payment-status-cell">付款状态</th>
              </template>
              <th data-column-key="status">{{ isApplicationQueue ? '申请状态' : isInbound ? '入库状态' : '单据状态' }}</th>
              <th v-if="!isInbound" class="finance-column">开票状态</th>
              <th>备注</th>
              <th class="table-action-column" data-column-fixed="end" data-resizable="false">操作</th>
            </tr>
          </thead>
          <tbody v-if="loading">
            <tr v-for="index in 6" :key="`skeleton-${index}`" class="skeleton-row">
              <td v-for="column in recordTableColumnCount" :key="column"><span></span></td>
            </tr>
          </tbody>
          <tbody v-else-if="listLoadError">
            <tr>
              <td :colspan="recordTableColumnCount" class="empty-cell">
                <div class="empty-state" role="alert">
                  <strong>采购列表加载失败</strong>
                  <span>{{ listLoadError }}</span>
                  <button class="button button-secondary" type="button" @click="refreshData(false)">
                    <RefreshCw :size="15" aria-hidden="true" />重新加载
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
          <tbody v-else-if="paginatedRecords.length">
            <tr
              v-for="record in paginatedRecords"
              :key="record.id"
              class="record-row"
              :class="{ selected: isSelected(record.id) }"
              tabindex="0"
              @click="openDetail(record)"
              @keydown.enter.self.prevent="openDetail(record)"
            >
              <td v-if="showSelection" class="checkbox-column" @click.stop @keydown.stop>
                <input
                  type="checkbox"
                  :checked="isSelected(record.id)"
                  :disabled="!canSelectForDeletion(record)"
                  :aria-label="`选择${getRecordNo(record)}`"
                  @change="toggleSelection(record)"
                />
              </td>
              <td>
                <button class="document-link" type="button" @click.stop="openDetail(record)">
                  {{ getRecordNo(record) }}
                </button>
                <div v-if="isReceiptQueue && record.batches?.length" class="secondary-cell" :title="record.orderNo">{{ record.orderNo }} · {{ record.batches.length }} 批</div>
                <div v-if="!isInbound && record.originInboundNo" class="secondary-cell">{{ record.originInboundNo }}</div>
              </td>
              <td class="document-type-column">
                <span class="document-type-tag" :class="`type-${documentTypeFor(record).key}`">
                  <component :is="documentTypeFor(record).icon" :size="14" aria-hidden="true" />
                  <span>{{ documentTypeFor(record).label }}</span>
                </span>
              </td>
              <td class="date-cell">
                {{ formatDate(recordDate(record)) }}
                <div v-if="isReceiptQueue" class="secondary-cell" :class="{ 'workflow-warning': overdue(record) }">
                  {{ dateCaption(record) }}{{ overdue(record) ? ' · 逾期' : '' }}
                </div>
              </td>
              <td v-if="isInbound">{{ record.warehouseName }}</td>
              <td v-else>{{ record.storeName || '—' }}</td>
              <td v-if="isApplicationQueue">{{ record.createdBy || record.creator || '—' }}</td>
              <td v-else>
                <div v-if="supplierNamesFor(record).length > 1" class="summary-with-count" :title="supplierNamesFor(record).join('、')">
                  <span class="primary-cell summary-name">{{ supplierNamesFor(record)[0] }}</span>
                  <span class="summary-pill">供应商+{{ supplierNamesFor(record).length }}</span>
                </div>
                <div v-else class="primary-cell">{{ supplierNamesFor(record)[0] || record.supplierName || '—' }}</div>
                <div v-if="isInbound" class="secondary-cell">{{ record.inspector }}</div>
              </td>
              <td>
                <div v-if="itemNamesFor(record).length > 1" class="summary-with-count item-summary-count" :title="itemNamesFor(record).join('、')">
                  <span class="primary-cell summary-name">{{ itemNamesFor(record)[0] }}</span>
                  <span class="summary-pill">商品+{{ itemNamesFor(record).length }}</span>
                </div>
                <div v-else class="primary-cell item-summary">{{ itemNamesFor(record)[0] || '—' }}</div>
              </td>
              <td v-if="!isReceiptQueue">
                <div class="quantity-cell">
                  <strong>{{ isInbound ? inboundQuantityLabel(record, 'totalQuantity') : plannedQuantityLabel(record) }}</strong>
                </div>
              </td>
              <td v-if="isApplicationQueue">{{ formatDate(record.expectedDate) }}</td>
              <td v-else-if="isReceiptQueue" class="receipt-progress-column">
                <div class="receipt-summary">
                  <div class="receipt-summary-line">
                    <div class="receipt-quantities">
                      <span v-for="quantity in receiptQuantityGroups(record)" :key="quantity.unit" class="receipt-quantity-pair">
                        <strong>{{ formatNumber(quantity.received) }}</strong>
                        <span class="receipt-expected">
                          <template v-if="record.receiptProgress">/ {{ formatNumber(quantity.expected) }}</template>
                          {{ quantity.unit }}
                        </span>
                      </span>
                    </div>
                    <span v-if="record.hasOverReceipt" class="receipt-indicator is-over">超收 +{{ receiptDifferenceLabel(record, 'overReceivedQty') }}</span>
                    <template v-else-if="record.receiptProgress">
                      <span
                        v-if="record.receiptProgress.percent === 0 && record.remainingQuantity > 0.0000001 && record.shortClosure?.status !== 'closed'"
                        class="receipt-indicator is-waiting"
                      >待收 {{ receiptDifferenceLabel(record, 'remainingQty') }}</span>
                      <span v-else class="receipt-percent">{{ record.receiptProgress.percent }}%</span>
                    </template>
                  </div>
                  <div
                    v-if="record.receiptProgress"
                    class="receipt-progress"
                    :class="{ complete: record.receiptProgress.percent === 100 }"
                    role="progressbar"
                    :aria-label="`${getRecordNo(record)}收货进度`"
                    aria-valuemin="0"
                    aria-valuemax="100"
                    :aria-valuenow="record.receiptProgress.percent"
                    :aria-valuetext="receiptProgressLabel(record)"
                    :title="receiptProgressLabel(record)"
                  >
                    <span class="progress-track"><i :style="{ width: `${record.receiptProgress.percent}%` }"></i></span>
                  </div>
                  <div v-if="!record.purchaseOrderId" class="receipt-caption">独立入库</div>
                  <div v-if="record.receiptProgress?.byLine" class="receipt-caption">已收齐 {{ record.receiptProgress.completedLines }}/{{ record.receiptProgress.totalLines }} 行</div>
                  <div v-if="record.shortClosure?.status === 'closed' && record.remainingQuantity > 0.0000001" class="receipt-caption">
                    短收 {{ detailQuantityLabel(record, 'remainingQty') }}
                  </div>
                </div>
              </td>
              <td v-if="isApplicationQueue">{{ waitingTime(record) }}</td>
              <td v-if="!isInbound" class="amount-cell">
                <div>¥ {{ formatMoney(isInbound ? (record.estimatedAmount ?? record.totalAmount) : record.estimatedAmount) }}</div>
              </td>
              <template v-if="!isInbound">
                <td class="finance-column amount-cell">
                  ¥ {{ formatMoney(record.paidAmount ?? record.currentPayment) }}
                  <div v-if="record.pendingPayment" class="secondary-cell">待确认 {{ formatMoney(record.currentPayment) }}</div>
                </td>
                <td class="finance-column payment-status-cell">{{ purchasePaymentLabel(record) }}</td>
              </template>
              <td :class="{ 'receipt-status-cell': isReceiptQueue }">
                <span
                  class="status-tag"
                  :class="isReceiptQueue ? ['receipt-status-tag', `receipt-status-${statusTabTones[queueStatus(record)] || 'neutral'}`] : `status-${getStatusClass(queueStatus(record))}`"
                  :title="getStatusLabel(queueStatus(record))"
                >
                  <i aria-hidden="true"></i>{{ getStatusLabel(queueStatus(record), isReceiptQueue) }}
                </span>
                <div v-if="record.status === 'rejected'" class="secondary-cell workflow-warning" :title="record.reviewHistory?.at(-1)?.reason">{{ record.reviewHistory?.at(-1)?.reason }}</div>
                <div v-else-if="isPendingIndependent(record)" class="secondary-cell">尚未计入库存</div>
              </td>
              <td v-if="!isInbound" class="finance-column">{{ invoiceLabels[record.invoiceStatus] || '无需开票' }}</td>
              <td class="remark-cell" :title="record.remark || ''">{{ record.remark || '' }}</td>
              <td class="table-action-column" @click.stop @keydown.stop>
                <div class="table-row-actions">
                  <button v-if="canCreateInbound(record)" class="table-action-button primary-row-action" type="button" @click="editRecord(record)">
                    <PackageCheck :size="15" aria-hidden="true" />登记收货
                  </button>
                  <button v-else-if="canSupplement(record)" class="table-action-button primary-row-action" type="button" @click="supplementRecord(record)">
                    <PackageCheck :size="15" aria-hidden="true" />补充收货
                  </button>
                  <button v-if="canReviewShort(record)" class="table-action-button primary-row-action" type="button" @click="openDetail(record)">处理结案</button>
                  <button
                    v-if="canAuditRecord(record)"
                    class="table-action-button primary-row-action"
                    type="button"
                    :title="auditLabel(record)"
                    :aria-label="`${auditLabel(record)}${getRecordNo(record)}`"
                    @click="auditRecord(record)"
                  >
                    <Check :size="15" aria-hidden="true" />{{ record.sourceType === 'warehouse-inbound' ? '补录审核' : '审核' }}
                  </button>
                  <button
                    v-if="canEdit(record)"
                    class="table-action-button"
                    type="button"
                    title="修改单据"
                    :aria-label="`修改${getRecordNo(record)}`"
                    @click="editRecord(record)"
                  >
                    <Pencil :size="15" aria-hidden="true" />
                  </button>
                  <button
                    v-if="canPrintRecord(record)"
                    class="table-action-button"
                    type="button"
                    :title="record.batches?.length > 1 ? '打印最近一批入库单' : '打印单据'"
                    :aria-label="`打印${getRecordNo(record)}`"
                    @click="printRecord(record)"
                  >
                    <Printer :size="15" aria-hidden="true" />
                  </button>
                  <button
                    v-if="canReverseAudit(record)"
                    class="table-action-button is-danger"
                    type="button"
                    title="反审核采购订单"
                    :aria-label="`反审核采购订单${getRecordNo(record)}`"
                    :disabled="loading"
                    @click="confirmOrderReverseAudit(record)"
                  >
                    <RotateCcw :size="15" aria-hidden="true" />
                  </button>
                  <button class="table-action-button" type="button" title="查看详情" :aria-label="`查看${getRecordNo(record)}详情`" @click="openDetail(record)">
                    <Eye :size="15" aria-hidden="true" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
          <tbody v-else>
            <tr>
              <td :colspan="recordTableColumnCount" class="empty-cell">
                <div class="empty-state">
                  <div class="empty-icon">
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v13a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 18.5Z"></path>
                      <path d="M8 8h8M8 12h8M8 16h5"></path>
                    </svg>
                  </div>
                  <strong>暂无{{ isApplicationQueue ? '采购申请' : isInbound ? '入库单' : '采购订单' }}记录</strong>
                  <span>调整筛选条件，或创建一条新的{{ isApplicationQueue ? '采购申请' : isInbound ? '独立入库单' : '采购订单' }}</span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="table-footer">
        <div v-if="showSelection" class="selection-summary">
          已选择 <strong>{{ selectedIds.size }}</strong> 条
          <button v-if="selectedIds.size" type="button" @click="clearSelection">清空</button>
        </div>
        <div class="pagination">
          <span>共 {{ filteredRecords.length }} 条</span>
          <button type="button" :disabled="currentPage === 1" @click="currentPage -= 1">上一页</button>
          <button
            v-for="page in pageNumbers"
            :key="page"
            type="button"
            :class="{ active: page === currentPage }"
            @click="currentPage = page"
          >
            {{ page }}
          </button>
          <button type="button" :disabled="currentPage === totalPages" @click="currentPage += 1">下一页</button>
        </div>
      </div>
    </section>

    <Teleport to="body">
      <Transition name="detail-modal">
        <div v-if="detailModalOpen && selectedRecord" class="detail-modal-layer" :class="{ 'receipt-detail-layer': isReceiptOrderDetail }" @click.self="closeDetail">
          <article
            class="detail-modal is-purchase-detail"
            :class="{ 'is-inbound': isInbound, 'is-orders': !isInbound, 'is-purchase-receipt': isReceiptOrderDetail }"
            role="dialog"
            aria-modal="true"
            :aria-label="`${documentTypeFor(selectedRecord).label}详情`"
            tabindex="-1"
            @keydown.esc.prevent="closeDetail"
          >
            <header class="detail-modal-header">
              <div class="detail-modal-title-wrap">
                <span class="detail-modal-mark" aria-hidden="true">
                  <FileText v-if="!isInbound" :size="20" />
                  <svg v-else viewBox="0 0 24 24">
                    <path d="M5 3h11l3 3v15H5z"></path>
                    <path d="M16 3v4h4"></path>
                    <path d="M8 12h8M8 16h6"></path>
                  </svg>
                </span>
                <div>
                  <span v-if="isInbound && !isReceiptOrderDetail" class="modal-kicker">{{ isApplicationQueue ? 'PURCHASE REQUEST' : 'PURCHASE INBOUND' }}</span>
                  <div class="detail-title-line">
                    <h2>{{ documentTypeFor(selectedRecord).label }}详情</h2>
                    <span
                      v-if="!isInbound || isReceiptOrderDetail"
                      class="status-tag"
                      :class="isReceiptOrderDetail ? ['receipt-status-tag', `receipt-status-${statusTabTones[queueStatus(selectedRecord)] || 'neutral'}`] : `status-${getStatusClass(queueStatus(selectedRecord))}`"
                      :title="getStatusLabel(queueStatus(selectedRecord))"
                    >
                      <i aria-hidden="true"></i>{{ getStatusLabel(queueStatus(selectedRecord), isReceiptOrderDetail) }}
                    </span>
                  </div>
                  <div v-if="isReceiptOrderDetail" class="receipt-document-subline">
                    <span class="receipt-document-id">
                      <span class="modal-document-no">{{ receiptDetailOrderNo }}</span>
                      <button class="receipt-copy-number" type="button" title="复制单号" :aria-label="`复制单号 ${receiptDetailOrderNo}`" @click="copyDetailDocumentNo">
                        <Copy :size="13" aria-hidden="true" />
                      </button>
                    </span>
                    <span class="receipt-header-meta">供应商：{{ selectedRecord.supplierName || '—' }}</span>
                    <span class="receipt-header-meta">常规采购入库</span>
                    <span v-if="receiptCopyStatus" class="receipt-copy-status" role="status">{{ receiptCopyStatus }}</span>
                  </div>
                  <div v-else class="modal-document-no">{{ getRecordNo(selectedRecord) }}</div>
                </div>
              </div>
              <button class="modal-close" type="button" title="关闭" aria-label="关闭详情" @click="closeDetail">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path d="m6 6 12 12M18 6 6 18"></path>
                </svg>
              </button>
            </header>

            <div v-if="canShowDetailInvoices" class="detail-tabs" role="tablist" aria-label="采购订单详情">
              <button id="purchase-document-tab" type="button" role="tab" :aria-selected="detailTab === 'document'" aria-controls="purchase-detail-content" :tabindex="detailTab === 'document' ? 0 : -1" @click="switchDetailTab('document')" @keydown.right.prevent="switchDetailTab('invoice', true)">单据详情</button>
              <button id="purchase-invoice-tab" type="button" role="tab" :aria-selected="detailTab === 'invoice'" aria-controls="purchase-detail-content" :tabindex="detailTab === 'invoice' ? 0 : -1" @click="switchDetailTab('invoice')" @keydown.left.prevent="switchDetailTab('document', true)">发票记录</button>
            </div>
            <div id="purchase-detail-content" class="detail-modal-body" :class="{ 'invoice-detail-body': detailTab === 'invoice' }" :role="canShowDetailInvoices ? 'tabpanel' : undefined" :aria-labelledby="canShowDetailInvoices ? `purchase-${detailTab}-tab` : undefined">
              <PurchaseInvoicePanel
                v-if="canShowDetailInvoices"
                v-show="detailTab === 'invoice'"
                ref="invoicePanel"
                :record="selectedRecord"
                :initial-invoice-id="detailInvoiceId"
                @updated="refreshData(false)"
                @error="showNotice"
              />
              <div v-show="detailTab === 'document'" class="purchase-detail-document">
              <div v-if="isReceiptOrderDetail" class="detail-overview receipt-order-overview">
                <div>
                  <span class="detail-label">预计到货</span>
                  <strong>{{ formatDate(selectedRecord.expectedDate) }}</strong>
                </div>
                <div v-for="field in receiptDetailFields" :key="field.key">
                  <span class="detail-label">{{ field.label }}</span>
                  <span class="receipt-detail-totals">
                    <span v-for="quantity in receiptDetailQuantities" :key="quantity.unit" class="receipt-detail-quantity" :class="{ 'is-zero': quantity[field.key] === 0 }">
                      <strong>{{ formatNumber(quantity[field.key]) }}</strong><small v-if="quantity.unit">{{ quantity.unit }}</small>
                    </span>
                    <span v-if="!receiptDetailQuantities.length">—</span>
                  </span>
                </div>
              </div>
              <div v-else-if="isInbound" class="detail-overview inbound-detail-overview" :class="{ 'independent-overview': !selectedRecord.purchaseOrderId }">
                <div>
                  <span class="detail-label">{{ isApplicationQueue ? '申请日期' : dateCaption(selectedRecord) }}</span>
                  <strong>{{ formatDate(recordDate(selectedRecord)) }}</strong>
                </div>
                <div v-if="selectedRecord.purchaseOrderId">
                  <span class="detail-label">{{ isApplicationQueue ? '申请总数量' : '应收数量' }}</span>
                  <strong>{{ detailQuantityLabel(selectedRecord, isApplicationQueue ? 'orderedQty' : 'expectedQty') }}</strong>
                </div>
                <template v-if="isApplicationQueue">
                  <div><span class="detail-label">申请人</span><strong>{{ selectedRecord.contact || '—' }}</strong></div>
                  <div><span class="detail-label">期望到货日</span><strong>{{ selectedRecord.expectedDate || '—' }}</strong></div>
                </template>
                <div v-else>
                  <span class="detail-label">{{ selectedRecord.purchaseOrderId ? '累计实收' : '实收数量' }}</span>
                  <strong>{{ detailQuantityLabel(selectedRecord, 'receivedQty') }}</strong>
                </div>
                <div v-if="selectedRecord.purchaseOrderId && !isApplicationQueue">
                  <span class="detail-label">{{ selectedRecord.shortClosure?.status === 'closed' ? '短收数量' : '剩余待收' }}</span>
                  <strong>{{ detailQuantityLabel(selectedRecord, 'remainingQty') }}</strong>
                </div>
                <div>
                  <span class="detail-label">当前状态</span>
                  <span class="status-tag large" :class="`status-${getStatusClass(queueStatus(selectedRecord))}`">
                    <i></i>{{ getStatusLabel(queueStatus(selectedRecord)) }}
                  </span>
                </div>
              </div>
              <template v-else>
                <dl class="order-meta-grid" aria-label="基础信息">
                  <div><dt>{{ isPendingIndependent(selectedRecord) ? '登记日期' : selectedRecord.sourceType === 'warehouse-inbound' ? '入库日期' : '申请日期' }}</dt><dd>{{ formatDate(recordDate(selectedRecord)) }}</dd></div>
                  <div><dt>供应商</dt><dd>{{ selectedRecord.supplierName || '—' }}</dd></div>
                  <div><dt>收货仓库</dt><dd>{{ selectedRecord.warehouseName || '—' }}</dd></div>
                  <div><dt>申请人员</dt><dd>{{ selectedRecord.contact || '—' }}</dd></div>
                  <div><dt>门店</dt><dd>{{ selectedRecord.storeName || '—' }}</dd></div>
                  <div><dt>预计到货</dt><dd>{{ selectedRecord.expectedDate || '—' }}</dd></div>
                  <div v-if="selectedRecord.originInboundNo"><dt>原入库单号</dt><dd>{{ selectedRecord.originInboundNo }}</dd></div>
                  <div v-else-if="selectedRecord.sourceType === 'warehouse-inbound'"><dt>仓库实收</dt><dd>{{ detailQuantityLabel(selectedRecord, 'warehouseReceivedQty') }}</dd></div>
                </dl>

                <section class="detail-section order-settlement" aria-label="金额与结算">
                  <div class="order-settlement-grid">
                    <div class="order-finance-item">
                      <span class="order-finance-label">含税金额</span>
                      <strong class="order-gross-amount">¥ {{ formatMoney(detailTaxIncludedAmount) }}</strong>
                      <div class="order-finance-breakdown">
                        <span>未税 ¥ {{ formatMoney(detailAmountExcludingTax) }}</span>
                        <span>税额 ¥ {{ formatMoney(selectedRecord.totalTaxAmount) }}</span>
                      </div>
                    </div>
                    <div class="order-finance-item">
                      <span class="order-finance-label">已确认应付</span>
                      <strong>¥ {{ formatMoney(selectedRecord.confirmedPayable) }}</strong>
                    </div>
                    <div class="order-finance-item">
                      <span class="order-finance-label">付款</span>
                      <strong>{{ paymentLabels[selectedRecord.paymentStatus] || '未确认应付' }}</strong>
                      <div class="order-finance-breakdown">
                        <span>已核销 ¥ {{ formatMoney(selectedRecord.allocatedAmount) }}</span>
                        <span>未付 ¥ {{ formatMoney(selectedRecord.unpaidAmount) }}</span>
                      </div>
                    </div>
                    <div class="order-finance-item">
                      <span class="order-finance-label">发票</span>
                      <strong>{{ invoiceLabels[selectedRecord.invoiceStatus] || '无需开票' }}</strong>
                      <div class="order-finance-breakdown">
                        <span>已开票 ¥ {{ formatMoney(selectedRecord.billedAmount) }}</span>
                        <span>未开票 ¥ {{ formatMoney(selectedRecord.unbilledAmount) }}</span>
                      </div>
                    </div>
                  </div>
                  <dl v-if="detailHasSettlementAdjustment" class="order-adjustments">
                    <div><dt>订单应付</dt><dd>¥ {{ formatMoney(detailSettlementAmount) }}</dd></div>
                    <div v-if="selectedRecord.paymentAmount != null"><dt>折后金额</dt><dd>¥ {{ formatMoney(selectedRecord.paymentAmount) }}</dd></div>
                    <div v-if="Number(selectedRecord.otherFees || 0) !== 0"><dt>其它费用</dt><dd>¥ {{ formatMoney(selectedRecord.otherFees) }}</dd></div>
                  </dl>
                </section>
              </template>

              <div v-if="returnHistoryRecords.length" class="purchase-latest-return" role="note">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3.5 22 20H2L12 3.5Z"></path><path d="M12 9v4.5M12 17h.01"></path></svg>
                <span :title="returnHistoryRecords[0].reason">最近一次退回：<strong>{{ returnHistoryRecords[0].by || '采购人员' }}</strong> 于 {{ formatReturnTime(returnHistoryRecords[0].at) }} 因「{{ returnHistoryRecords[0].reason || '未填写原因' }}」退回</span>
                <button type="button" @click="switchPurchaseDetailTab('returns', true)">查看全部 {{ returnHistoryRecords.length }} 条 <span aria-hidden="true">→</span></button>
              </div>
              <nav v-if="showPurchaseDetailTabs" class="purchase-detail-tabs" role="tablist" aria-label="采购详情内容">
                <button id="purchase-detail-items-tab" type="button" role="tab" :aria-selected="purchaseDetailTab === 'items'" aria-controls="purchase-detail-items-panel" :tabindex="purchaseDetailTab === 'items' ? 0 : -1" @click="switchPurchaseDetailTab('items')" @keydown.right.prevent="switchPurchaseDetailTab('returns', true)">
                  采购物料明细 <span>{{ selectedRecord.itemCount }}</span>
                </button>
                <button id="purchase-detail-returns-tab" type="button" role="tab" :aria-selected="purchaseDetailTab === 'returns'" aria-controls="purchase-detail-returns-panel" :tabindex="purchaseDetailTab === 'returns' ? 0 : -1" @click="switchPurchaseDetailTab('returns')" @keydown.left.prevent="switchPurchaseDetailTab('items', true)">
                  退回记录 <span>{{ returnHistoryRecords.length }}</span>
                </button>
              </nav>
              <div id="purchase-detail-items-panel" class="purchase-detail-items-panel" v-show="!showPurchaseDetailTabs || purchaseDetailTab === 'items'" :role="showPurchaseDetailTabs ? 'tabpanel' : undefined" :aria-labelledby="showPurchaseDetailTabs ? 'purchase-detail-items-tab' : undefined">
              <section v-if="selectedRecord.shortClosure" class="workflow-note">
                <strong>{{ closureLabels[selectedRecord.shortClosure.status] }}</strong>
                <p>{{ selectedRecord.shortClosure.requestedBy }} · {{ selectedRecord.shortClosure.requestedAt }} · {{ selectedRecord.shortClosure.reason }}</p>
                <p v-if="selectedRecord.shortClosure.reviewedBy">{{ selectedRecord.shortClosure.reviewedBy }} · {{ selectedRecord.shortClosure.reviewedAt }} {{ selectedRecord.shortClosure.declineReason }}</p>
                <details v-if="selectedRecord.shortClosure.history?.length">
                  <summary>查看历次短收申请</summary>
                  <div v-for="(prior, index) in selectedRecord.shortClosure.history" :key="index">
                    <p>{{ prior.requestedBy }} · {{ prior.requestedAt }} · {{ prior.reason }}</p>
                    <p>{{ prior.reviewedBy }} · {{ prior.reviewedAt }} · 继续收货 · {{ prior.declineReason }}</p>
                  </div>
                </details>
              </section>
              <section class="detail-section">
                <div class="section-heading">
                  <h3>采购物料明细</h3>
                  <span>{{ isInbound || independentOrderDetail ? `共 ${selectedRecord.itemCount} 项物料` : `共 ${selectedRecord.itemCount} 项 · ${selectedRecord.progressBasis === 'lines' ? '已完成 / 总行数' : '实收 / 采购'} ${receiptLabel(selectedRecord)}` }}</span>
                </div>
                <div class="detail-items-scroll">
                  <table
                    v-if="isReceiptOrderDetail"
                    v-table-layout="receiptDetailLayoutOptions"
                    class="detail-items-table receipt-order-items-table"
                  >
                    <colgroup>
                      <col style="width: 32%">
                      <col style="width: 14%">
                      <col style="width: 14%">
                      <col style="width: 14%">
                      <col style="width: 16%">
                      <col>
                    </colgroup>
                    <thead>
                      <tr>
                        <th scope="col">物料信息</th>
                        <th v-for="field in receiptDetailFields" :key="field.key" scope="col" class="receipt-number-cell" :data-column-key="field.key">{{ field.label }}</th>
                        <th scope="col" class="receipt-item-progress" data-min-width="104">履约进度</th>
                        <th scope="col" class="receipt-item-remark">备注</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="(item, index) in selectedRecord.items" :key="item.id ?? index">
                        <td class="receipt-product-cell">
                          <strong>{{ item.goodsName }}</strong>
                          <div class="receipt-product-meta">
                            <span v-if="item.productCode">{{ item.productCode }}</span>
                            <span v-if="item.specification" class="receipt-product-spec">{{ item.specification }}</span>
                            <span>属性/规格：{{ item.variantName || item.variant_name || item.attribute || '无' }}</span>
                          </div>
                        </td>
                        <td v-for="field in receiptDetailFields" :key="field.key" class="receipt-number-cell">
                          <span class="receipt-detail-quantity" :class="{ 'is-zero': item[field.key] === 0 }">
                            <strong>{{ formatNumber(item[field.key]) }}</strong><small v-if="item.unit">{{ item.unit }}</small>
                          </span>
                          <small v-if="field.key === 'receivedQty' && item.overReceivedQty > 0.0000001" class="receipt-detail-over">超收 +{{ formatNumber(item.overReceivedQty) }}</small>
                        </td>
                        <td class="receipt-item-progress">
                          <div class="detail-item-progress" :class="{ complete: itemProgress(item) === 100 }">
                            <span class="progress-track" aria-hidden="true"><i :style="{ width: `${itemProgress(item)}%` }"></i></span>
                            <small>{{ itemProgress(item) }}%</small>
                          </div>
                        </td>
                        <td class="receipt-item-remark" :title="item.remark || undefined">{{ item.remark || '—' }}</td>
                      </tr>
                    </tbody>
                    <tfoot>
                      <tr>
                        <td class="detail-total-label">合计</td>
                        <td v-for="field in receiptDetailFields" :key="field.key" class="receipt-number-cell">
                          <div class="receipt-detail-totals">
                            <span v-for="quantity in receiptDetailQuantities" :key="quantity.unit" class="receipt-detail-quantity" :class="{ 'is-zero': quantity[field.key] === 0 }">
                              <strong>{{ formatNumber(quantity[field.key]) }}</strong><small v-if="quantity.unit">{{ quantity.unit }}</small>
                            </span>
                          </div>
                        </td>
                        <td class="receipt-item-progress">
                          <div v-if="selectedRecord.receiptProgress" class="detail-item-progress" :class="{ complete: selectedRecord.receiptProgress.percent === 100 }" :title="receiptProgressLabel(selectedRecord)">
                            <span class="progress-track" aria-hidden="true"><i :style="{ width: `${selectedRecord.receiptProgress.percent}%` }"></i></span>
                            <small>{{ selectedRecord.receiptProgress.percent }}%</small>
                          </div>
                          <template v-else>—</template>
                        </td>
                        <td class="receipt-item-remark">—</td>
                      </tr>
                    </tfoot>
                  </table>
                  <table v-else v-table-layout="{ storageKey: `purchase-${isApplicationQueue ? 'applications' : mode}-detail-items${independentOrderDetail || (isInbound && !selectedRecord.purchaseOrderId) ? '-independent' : ''}`, resizeMode: 'fit' }" class="detail-items-table" :class="{ 'inbound-items-table': isInbound }">
                    <colgroup v-if="isInbound">
                      <col style="width: 115px">
                      <col style="width: 130px">
                      <col style="width: 130px">
                      <col style="width: 120px">
                      <col style="width: 75px">
                      <col v-if="selectedRecord.purchaseOrderId" style="width: 160px">
                      <col v-if="showItemProgress" style="width: 160px">
                      <col v-if="!isApplicationQueue" style="width: 140px">
                      <col v-if="showItemProgress" style="width: 115px">
                      <col>
                    </colgroup>
                    <colgroup v-else>
                      <col style="width: 9%">
                      <col style="width: 9%">
                      <col style="width: 9%">
                      <col style="width: 9%">
                      <col style="width: 6%">
                      <col style="width: 10%">
                      <col style="width: 9%">
                      <col v-if="!independentOrderDetail" style="width: 11%">
                      <col style="width: 9%">
                      <col v-if="!independentOrderDetail" style="width: 10%">
                      <col style="width: 9%">
                      <col style="width: 9%">
                    </colgroup>
                    <thead>
                      <tr>
                        <th>物料编码</th>
                        <th>物料名称</th>
                        <th>型号编码</th>
                        <th>属性/规格</th>
                        <th>单位</th>
                        <th v-if="!isInbound">采购供应商</th>
                        <th v-if="isInbound && selectedRecord.purchaseOrderId">{{ isApplicationQueue ? '申请数量' : '应收数量' }}</th>
                        <th v-if="!isInbound || showItemProgress" data-column-key="expected-quantity">{{ isInbound ? (selectedRecord.shortClosure?.status === 'closed' ? '短收数量' : '剩余待收') : independentOrderDetail ? '仓库实收' : '申请数量' }}</th>
                        <th v-if="!isInbound && !independentOrderDetail">实际采购数量</th>
                        <th v-if="!isApplicationQueue">{{ independentOrderDetail ? '已入库数量' : isInbound && !selectedRecord.purchaseOrderId ? '实收数量' : '累计实收' }}</th>
                        <th v-if="showItemProgress" data-min-width="100">履约进度</th>
                        <th v-if="isInbound">备注</th>
                        <th v-if="!isInbound" data-column-key="采购单价">未税单价</th>
                        <th v-if="!isInbound" data-column-key="金额">未税金额</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="(item, index) in selectedRecord.items" :key="`${selectedRecord.id}-${index}`">
                        <td>{{ item.productCode }}</td>
                        <td>{{ item.goodsName }}</td>
                        <td>{{ item.specification || '—' }}</td>
                        <td>{{ item.variantName || item.variant_name || item.attribute || '无' }}</td>
                        <td>{{ item.unit }}</td>
                        <td v-if="!isInbound" :title="item.supplierName || selectedRecord.supplierName">{{ item.supplierName || '—' }}</td>
                        <td v-if="isInbound && selectedRecord.purchaseOrderId">{{ formatNumber(isApplicationQueue ? item.orderedQty : item.expectedQty) }}</td>
                        <td v-if="!isInbound || showItemProgress">{{ formatNumber(isInbound ? item.remainingQty : independentOrderDetail ? item.warehouseReceivedQty : item.quantity) }}</td>
                        <td v-if="!isInbound && !independentOrderDetail">{{ item.actualPurchaseQty == null ? '待补充' : formatNumber(item.actualPurchaseQty) }}</td>
                        <td v-if="!isApplicationQueue">
                          {{ formatNumber(item.receivedQty ?? 0) }}
                          <small v-if="showItemProgress && Number(item.receivedQty) > Number(item.expectedQty ?? item.quantity)" class="secondary-cell">超收 {{ formatNumber(Number(item.receivedQty) - Number(item.expectedQty ?? item.quantity)) }}</small>
                        </td>
                        <td v-if="showItemProgress">
                          <div class="detail-item-progress">
                            <span class="progress-track">
                              <i :style="{ width: `${itemProgress(item)}%` }"></i>
                            </span>
                            <small>{{ itemProgress(item) }}%</small>
                          </div>
                        </td>
                        <td v-if="isInbound" class="item-remark-cell" :title="item.remark || ''">{{ item.remark || '—' }}</td>
                        <td v-if="!isInbound">{{ item.price == null ? '待补充' : `¥ ${formatMoney(item.price)}` }}</td>
                        <td v-if="!isInbound">{{ item.amount == null ? '待补充' : `¥ ${formatMoney(item.amount)}` }}</td>
                      </tr>
                    </tbody>
                    <tfoot>
                      <tr>
                        <template v-if="isInbound">
                          <td colspan="5" class="detail-total-label">合计</td>
                          <td v-if="selectedRecord.purchaseOrderId">{{ detailQuantityLabel(selectedRecord, isApplicationQueue ? 'orderedQty' : 'expectedQty') }}</td>
                          <td v-if="showItemProgress">{{ detailQuantityLabel(selectedRecord, 'remainingQty') }}</td>
                          <td v-if="!isApplicationQueue">{{ detailQuantityLabel(selectedRecord, 'receivedQty') }}</td>
                          <td v-if="showItemProgress" class="detail-progress-total">
                            <span v-if="selectedRecord.receiptProgress" :title="receiptProgressLabel(selectedRecord)">
                              {{ selectedRecord.receiptProgress.percent }}%
                            </span>
                            <template v-else>—</template>
                          </td>
                          <td></td>
                        </template>
                        <template v-else>
                          <td colspan="5" class="detail-total-label">合计</td>
                          <td>—</td>
                          <td>{{ independentOrderDetail ? detailQuantityLabel(selectedRecord, 'warehouseReceivedQty') : hasMixedUnits(selectedRecord) ? '—' : formatNumber(detailTotals.plannedQuantity) }}</td>
                          <td v-if="!independentOrderDetail">{{ selectedRecord.actualTotalQuantity == null || hasMixedUnits(selectedRecord) ? '—' : formatNumber(selectedRecord.actualTotalQuantity) }}</td>
                          <td>{{ hasMixedUnits(selectedRecord) ? '—' : formatNumber(detailTotals.receivedQuantity) }}</td>
                          <td v-if="showItemProgress" class="detail-progress-total">—</td>
                          <td>—</td>
                          <td>¥ {{ formatMoney(detailTotals.amount) }}</td>
                        </template>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </section>

              <section v-if="selectedRecord.batches?.length" class="detail-section">
                <div class="section-heading">
                  <h3>入库批次</h3>
                  <span>共 {{ selectedRecord.batches.length }} 批</span>
                </div>
                <div class="detail-items-scroll">
                  <table v-table-layout="{ storageKey: 'purchase-receipt-batches', resizeMode: 'fit' }" class="detail-items-table batch-items-table">
                    <colgroup>
                      <col style="width: 12%"><col style="width: 17%"><col style="width: 12%">
                      <col style="width: 8%"><col style="width: 10%"><col style="width: 11%">
                      <col style="width: 10%"><col style="width: 9%"><col style="width: 11%">
                    </colgroup>
                    <thead><tr><th>入库日期</th><th>商品 / 型号编码</th><th>物料批号</th><th>类型</th><th>本批数量</th><th>仓库</th><th>经办人</th><th>状态</th><th data-min-width="94" data-resizable="false">操作</th></tr></thead>
                    <tbody v-for="batch in selectedRecord.batches" :key="batch.id">
                      <tr
                        v-for="(item, itemIndex) in (batch.items?.length ? batch.items : [null])"
                        :key="`${batch.id}-${item?.id ?? itemIndex}`"
                      >
                        <td v-if="itemIndex === 0" :rowspan="batch.items?.length || 1">{{ formatDate(batch.documentDate) }}</td>
                        <td :title="item?.goodsName || item?.productName">{{ item?.goodsName || item?.productName || '—' }}<div class="secondary-cell">{{ item?.specification }}</div></td>
                        <td :title="item?.batchNo">{{ item?.batchNo || '—' }}</td>
                        <td>{{ getInboundTypeLabel(item?.productType || batch.type) }}</td>
                        <td class="batch-quantity">{{ formatNumber(item?.receivedQty ?? item?.quantity ?? batch.receivedQuantity ?? 0) }} {{ item?.unit }}</td>
                        <td v-if="itemIndex === 0" :rowspan="batch.items?.length || 1">{{ batch.warehouseName || '—' }}</td>
                        <td v-if="itemIndex === 0" :rowspan="batch.items?.length || 1">{{ batch.inspector || batch.createdBy || batch.auditedBy || '—' }}</td>
                        <td v-if="itemIndex === 0" :rowspan="batch.items?.length || 1">{{ getBatchStatusLabel(batch.status) }}
                          <div v-if="batch.overReceiptReason" :title="batch.overReceiptReason" class="secondary-cell workflow-warning">超收 · {{ batch.overReceiptReason }}</div>
                        </td>
                        <td v-if="itemIndex === 0" :rowspan="batch.items?.length || 1">
                          <template v-if="isInbound">
                            <button class="document-link" type="button" @click="viewBatch(batch)">查看</button>
                            <button v-if="canPrintRecord(batch)" class="document-link batch-print" type="button" :aria-label="'打印批次 ' + batch.id" @click="printRecord(batch)">打印</button>
                          </template>
                          <span v-else>{{ batch.documentNo || '—' }}</span>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </section>

              <section v-if="isReceiptOrderDetail" class="receipt-order-remark">
                <h3>订单备注</h3>
                <p :class="{ 'is-empty': !selectedRecord.remark?.trim() }">{{ selectedRecord.remark?.trim() || '暂无备注' }}</p>
              </section>
              <section v-else-if="isInbound || selectedRecord.remark?.trim()" class="detail-section remark-section">
                <div class="section-heading"><h3>备注</h3></div>
                <p>{{ selectedRecord.remark || '' }}</p>
              </section>
              </div>
              <section
                id="purchase-detail-returns-panel"
                v-if="showPurchaseDetailTabs"
                v-show="purchaseDetailTab === 'returns'"
                class="purchase-return-history"
                role="tabpanel"
                aria-labelledby="purchase-detail-returns-tab"
              >
                <header class="purchase-return-history-header">
                  <strong>退回历史时间轴</strong>
                  <span>按时间倒序 · 共 {{ returnHistoryRecords.length }} 条</span>
                </header>
                <div v-if="returnHistoryRecords.length" class="purchase-return-timeline">
                  <article
                    v-for="(review, index) in returnHistoryRecords"
                    :key="review.version ?? review.at ?? index"
                    class="purchase-return-event"
                    :class="{ latest: index === 0 }"
                  >
                    <span class="purchase-return-marker" aria-hidden="true"></span>
                    <div class="purchase-return-event-main">
                      <div class="purchase-return-event-meta">
                        <span v-if="index === 0" class="purchase-return-latest">最新</span>
                        <strong>{{ review.by || '采购人员' }}</strong>
                        <time :datetime="review.at?.replace(' ', 'T')">{{ formatReturnTime(review.at, true) }}</time>
                      </div>
                      <p>{{ review.reason || '未填写退回原因' }}</p>
                      <details class="purchase-return-before-details">
                        <summary>查看退回前明细 <ChevronDown :size="14" aria-hidden="true" /></summary>
                        <div v-if="review.lines?.length" class="purchase-return-lines">
                          <p v-for="line in review.lines" :key="line.number" :class="{ 'workflow-warning': line.flagged }">
                            {{ line.flagged ? '需修改 · ' : '' }}第 {{ line.number }} 行 {{ line.productName }} · {{ line.quantity }}{{ line.unit }}<template v-if="line.batchNo"> · {{ line.batchNo }}</template>
                          </p>
                        </div>
                        <p v-else class="purchase-return-lines">此版本未保存物料明细。</p>
                      </details>
                    </div>
                  </article>
                </div>
                <div v-else class="purchase-return-empty">暂无退回记录</div>
              </section>
              </div>
            </div>

            <footer v-if="detailTab === 'document'" class="detail-modal-footer" :class="{ 'purchase-receipt-detail-footer': isReceiptOrderDetail }">
              <span v-if="isReceiptOrderDetail" class="receipt-detail-footer-summary">
                <template v-if="remainingReceiptLineCount">{{ receiptShortClosed ? '短收' : '待收' }} {{ remainingReceiptLineCount }} 项物料，合计 {{ detailQuantityLabel(selectedRecord, 'remainingQty') }}</template>
                <template v-else>共 {{ selectedRecord.itemCount }} 项物料</template>
              </span>
              <button v-if="canReverseAudit(selectedRecord)" class="button button-secondary footer-secondary-action" type="button" @click="confirmOrderReverseAudit(selectedRecord)">
                <RotateCcw :size="16" aria-hidden="true" />反审核采购订单
              </button>
              <div class="footer-actions">
                <button v-if="isReceiptOrderDetail" class="button button-secondary" type="button" @click="closeDetail">关闭</button>
                <button v-if="canReject(selectedRecord)" class="button button-secondary" type="button" @click="startWorkflow('reject')">退回修改</button>
                <button v-if="canRequestShort(selectedRecord)" class="button button-secondary" type="button" @click="startWorkflow('request')">申请短收结案</button>
                <template v-if="canReviewShort(selectedRecord)">
                  <button class="button button-secondary" type="button" @click="startWorkflow('decline')">继续收货</button>
                  <button class="button button-primary" type="button" @click="startWorkflow('approve')">确认短收结案</button>
                </template>
                <button v-if="canAuditRecord(selectedRecord)" class="button button-primary" type="button" @click="auditRecord(selectedRecord)">
                  {{ auditLabel(selectedRecord) }}
                </button>
                <button v-if="canPrintRecord(selectedRecord)" class="button button-secondary" type="button" @click="printRecord(selectedRecord)">
                  <Printer :size="16" aria-hidden="true" />{{ selectedRecord.batches?.length > 1 ? '打印最近一批' : '打印单据' }}
                </button>
                <button v-if="canCreateInbound(selectedRecord)" class="button button-primary" type="button" @click="editRecord(selectedRecord)">
                  登记本次收货
                </button>
                <button v-if="canSupplement(selectedRecord)" class="button button-primary" type="button" @click="supplementRecord(selectedRecord)">
                  <Plus :size="16" aria-hidden="true" />补充收货
                </button>
                <button v-if="canEdit(selectedRecord)" class="button button-primary" type="button" @click="editRecord(selectedRecord)">
                  修改单据
                </button>
                <button v-if="canShowDetailInvoices && invoiceActionState?.fullyBilled && invoiceActionState.canReverse" class="button button-danger" type="button" :disabled="invoiceActionState.busy || !invoiceActionState.canRevoke" :title="invoiceActionState.reverseUnavailableReason" @click="invoicePanel.requestReverse()">
                  <RotateCcw :size="16" aria-hidden="true" />撤销发票
                </button>
                <button v-else-if="canShowDetailInvoices && invoiceActionState?.canCreate && !invoiceActionState.fullyBilled && invoiceActionState.hasSources" class="button button-primary" type="button" :disabled="invoiceActionState.busy || !invoiceActionState.canRegister" @click="registerInvoiceFromDetail">
                  <FilePlus2 :size="16" aria-hidden="true" />登记发票
                </button>
              </div>
            </footer>
          </article>
        </div>
      </Transition>
    </Teleport>
    <PurchaseWorkflowDialog
      v-if="selectedRecord"
      :action="workflowAction"
      :record-no="getRecordNo(selectedRecord)"
      :items="selectedRecord.items"
      :busy="workflowBusy"
      :error="workflowError"
      @cancel="cancelWorkflow"
      @confirm="submitWorkflow"
    />
    <CustomModal
      :visible="deleteConfirmOpen"
      :z-index="2147482100"
      title="确认批量删除"
      :message="deleteConfirmMessage"
      confirm-text="删除"
      :danger="true"
      @confirm="deleteSelected"
      @cancel="deleteConfirmOpen = false"
    />
    <CustomModal
      :visible="Boolean(orderReverseAuditTarget)"
      :z-index="2147482100"
      title="反审核采购订单"
      :message="orderReverseAuditTarget?.paymentMethod === 'bank_transfer' && orderReverseAuditTarget?.paidAmount
        ? `确认反审核该采购订单？系统将冲回对公账户流水 ¥ ${formatMoney(orderReverseAuditTarget.paidAmount)}。`
        : '确认反审核该采购订单？已有入库的订单不能反审核。'"
      @confirm="reverseAuditOrder"
      @cancel="orderReverseAuditTarget = null"
    />
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { Check, ChevronDown, CircleHelp, ClipboardList, Copy, Download, Eye, FilePlus2, FileText, PackageCheck, PackageX, Pencil, Plus, Printer, RefreshCw, RotateCcw, ShoppingCart, Trash2 } from '@lucide/vue'
import { getReceiptProgress, receiptPercentage } from '@/utils/purchaseReceiptProgress'
import request from '@/api/request'
import ExportSettingsDialog from '@/components/common/ExportSettingsDialog.vue'
import { DATA_STYLE, HEADER_STYLE, exportToExcel } from '@/utils/excelExport'
import CustomModal from '@/components/CustomModal.vue'
import PurchaseInvoicePanel from '@/components/admin/purchase/PurchaseInvoicePanel.vue'
import PurchaseWorkflowDialog from '@/components/admin/purchase/PurchaseWorkflowDialog.vue'
import { useUserStore } from '@/stores/user'
import { ADMIN_PURCHASE_ORDER_PERMISSIONS, filterAccessibleOptions } from '@/utils/accessControl'
import { ADMIN_ROUTE_BRANCH_PERMISSIONS } from '@/utils/adminAccess'
import { purchaseReturnStatusLabels } from '@/composables/documents/documentModels'
import { filterActiveStores } from '@/utils/storeHelper'
import { invoiceLabels, operationKey, paymentLabels, fulfillmentLabel } from '@/utils/supplierFinance'
import { copyToClipboard } from '@/utils/tools'

const props = defineProps({
  mode: {
    type: String,
    default: 'orders',
    validator: value => ['orders', 'inbound', 'returns'].includes(value)
  }
})

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const isInbound = computed(() => props.mode === 'inbound')
const isReturn = computed(() => props.mode === 'returns')
const isApplicationQueue = computed(() => isInbound.value && route.query.view === 'applications')
const isReceiptQueue = computed(() => isInbound.value && !isApplicationQueue.value)
const searchHint = computed(() => isApplicationQueue.value ? '单号、申请人、物料'
  : isReceiptQueue.value ? '单号、供应商、物料、批号' : '单号、供应商、物料')
const flowHelpOpen = ref(false)
const advancedFiltersOpen = ref(false)
const canManageInbound = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.PURCHASE.INBOUND))
const canViewPurchaseOrders = computed(() => userStore.hasPerm(ADMIN_ROUTE_BRANCH_PERMISSIONS.PURCHASE.ORDERS))
const exportDialogVisible = ref(false)
const exportColumns = computed(() => isInbound.value ? [
  { key: 'documentNo', label: isApplicationQueue.value ? '申请单号' : '入库单号' },
  { key: 'type', label: '单据类型' },
  { key: 'date', label: isApplicationQueue.value ? '申请日期' : '最近入库日' },
  { key: 'expectedDate', label: '预计到货日' },
  isApplicationQueue.value ? { key: 'creator', label: '申请人' } : { key: 'supplier', label: '供应商' },
  { key: 'purchaseQuantity', label: isApplicationQueue.value ? '计划采购数量' : '应收数量' },
  isApplicationQueue.value ? { key: 'waiting', label: '等待时长' } : { key: 'inboundQuantity', label: '实收数量' },
  { key: 'amount', label: '金额' },
  { key: 'status', label: '状态' }
] : [
  { key: 'documentNo', label: '采购单号' },
  { key: 'type', label: '单据类型' },
  { key: 'date', label: '申请日期' },
  { key: 'store', label: '门店' },
  { key: 'supplier', label: '供应商' },
  { key: 'plannedQuantity', label: '计划采购数量' },
  { key: 'estimatedAmount', label: '应付金额' },
  { key: 'currentPayment', label: '付款金额' },
  { key: 'paymentStatus', label: '付款状态' },
  { key: 'status', label: '履约状态' }
])
const documentTypes = {
  application: { key: 'application', label: '采购申请单', icon: ClipboardList },
  inbound: { key: 'inbound', label: '独立入库单', icon: PackageCheck },
  orderInbound: { key: 'order', label: '采购订单收货', icon: PackageCheck },
  order: { key: 'order', label: '采购订单', icon: ShoppingCart },
  return: { key: 'return', label: '采购退货单', icon: PackageX }
}
const paymentFilterLabels = computed(() => isInbound.value ? paymentLabels : {
  unpaid: '未付款', partial: '部分付款', paid: '已结清', prepaid: '增加预付'
})
const canAudit = computed(() => userStore.hasPerm(ADMIN_PURCHASE_ORDER_PERMISSIONS.AUDIT))
const canDelete = computed(() => userStore.hasPerm(isInbound.value && !isApplicationQueue.value ? 'admin.inventory.stock_inbound.delete' : ADMIN_PURCHASE_ORDER_PERMISSIONS.DELETE))
const canReverseAuditPermission = computed(() => userStore.hasPerm(ADMIN_PURCHASE_ORDER_PERMISSIONS.REVERSE_AUDIT))
const canCreateRecord = computed(() => isInbound.value
  ? canManageInbound.value && userStore.hasPerm(isApplicationQueue.value ? ADMIN_PURCHASE_ORDER_PERMISSIONS.CREATE : 'admin.inventory.stock_inbound.create')
  : userStore.hasPerm(ADMIN_PURCHASE_ORDER_PERMISSIONS.CREATE))
const canExport = computed(() => userStore.hasPerm(isInbound.value ? 'admin.inventory.stock_inbound.export' : 'admin.purchase.order.export'))
const canReturn = action => userStore.hasPerm(`admin.purchase.return.${action}`)
const returnStatusLabels = purchaseReturnStatusLabels

const orderRecords = ref([])
const inboundRecords = ref([])
const listLoadError = ref('')
const applicationRecords = ref([])
const emptyFilters = () => ({ storeId: '', keyword: '', status: 'all', dateField: '', startDate: '', endDate: '', invoiceStatus: '', paymentStatus: '', supplierId: '' })
const filters = ref(emptyFilters())
const todoFilter = ref('')
watch(() => route.query.todo, value => {
  const next = ['overdue', 'pending-supplier'].includes(String(value || '')) ? String(value) : ''
  todoFilter.value = next
  if (next === 'overdue') filters.value.status = 'outstanding'
  if (next === 'pending-supplier') filters.value.status = 'received_pending_review'
}, { immediate: true })
const stores = ref([])
const returnOptions = ref({ stores: [], suppliers: [] })
const returnRecords = ref([])
const returnError = ref('')
const returnPendingAction = ref(null)
const storeTabs = computed(() => {
  const options = isReturn.value ? returnOptions.value.stores : stores.value
  const accessible = filterAccessibleOptions(filterActiveStores(options), userStore, 'store')
  return [{ id: '', name: '全部' }, ...accessible.map(store => ({ id: String(store.id), name: store.name }))]
})
const hasActiveFilters = computed(() => {
  const { status, ...criteria } = filters.value
  return status !== 'all' || Object.values(criteria).some(Boolean)
})
const advancedFilterCount = computed(() => isReturn.value
  ? Number(Boolean(filters.value.supplierId))
  : [filters.value.invoiceStatus, filters.value.paymentStatus].filter(Boolean).length)
const returnSuppliersForFilter = computed(() => returnOptions.value.suppliers.filter(row =>
  !row.storeId || matchesStore(row)
))
const returnActionTitle = computed(() => ({
  audit: '审核采购退货',
  'reverse-audit': '反审核采购退货',
  delete: '删除采购退货'
}[returnPendingAction.value?.action] || '确认操作'))
const returnActionMessage = computed(() => ({
  audit: '确认审核该采购退货？审核后将扣减对应批次库存，并冲减应付或形成供应商贷项。',
  'reverse-audit': '确认反审核该采购退货？系统将冲销对应账务并恢复库存。',
  delete: '确定删除该采购退货草稿？'
}[returnPendingAction.value?.action] || ''))
const loading = ref(true)
const showSelection = computed(() => isInbound.value && canManageInbound.value && canDelete.value)
const recordTableColumnCount = computed(() => isReturn.value ? 11 : isInbound.value
  ? (isApplicationQueue.value ? 12 : 10) + Number(showSelection.value) : 14)
const currentPage = ref(1)
const pageSize = 30
const selectedIds = ref(new Set())
const selectedRecord = ref(null)
const independentOrderDetail = computed(() => !isInbound.value && selectedRecord.value?.sourceType === 'warehouse-inbound')
const showItemProgress = computed(() => isInbound.value ? !isApplicationQueue.value && Boolean(selectedRecord.value?.purchaseOrderId) : !independentOrderDetail.value)
const isReceiptOrderDetail = computed(() => isReceiptQueue.value && Boolean(selectedRecord.value?.procurementStatus))
const purchaseDetailTab = ref('items')
const receiptCopyStatus = ref('')
const returnHistoryRecords = computed(() => [...(selectedRecord.value?.reviewHistory || [])]
  .sort((a, b) => (b.at || '').localeCompare(a.at || '') || Number(b.version || 0) - Number(a.version || 0)))
const showPurchaseDetailTabs = computed(() => isReceiptOrderDetail.value || returnHistoryRecords.value.length > 0)
const receiptDetailOrderNo = computed(() => selectedRecord.value?.orderNo || selectedRecord.value?.inboundNo || '')
const receiptShortClosed = computed(() => selectedRecord.value?.shortClosure?.status === 'closed')
const receiptDetailFields = computed(() => [
  { key: 'expectedQty', label: '应收数量' },
  { key: 'receivedQty', label: '累计实收' },
  { key: 'remainingQty', label: receiptShortClosed.value ? '短收数量' : '剩余待收' }
])
const receiptDetailQuantities = computed(() => {
  const totals = new Map()
  for (const item of selectedRecord.value?.items || []) {
    const unit = String(item.unit || '').trim()
    const group = totals.get(unit) || { unit, expectedQty: 0, receivedQty: 0, remainingQty: 0 }
    group.expectedQty += Number(item.expectedQty || 0)
    group.receivedQty += Number(item.receivedQty || 0)
    group.remainingQty += Number(item.remainingQty || 0)
    totals.set(unit, group)
  }
  return [...totals.values()]
})
const receiptDetailLayoutOptions = computed(() => ({
  storageKey: 'purchase-receipt-order-detail-items',
  resizeMode: 'fit',
  structureKey: selectedRecord.value
}))
const remainingReceiptLineCount = computed(() => (selectedRecord.value?.items || [])
  .filter(item => Number(item.remainingQty || 0) > 0.0000001).length)
const detailTaxIncludedAmount = computed(() => {
  const record = selectedRecord.value
  if (!record) return 0
  return Number(record.totalTaxIncludedAmount ?? (record.sourceType === 'warehouse-inbound'
    ? record.totalAmount
    : Number(record.totalAmount || 0) + Number(record.totalTaxAmount || 0)))
})
const detailAmountExcludingTax = computed(() =>
  Math.round((detailTaxIncludedAmount.value - Number(selectedRecord.value?.totalTaxAmount || 0)) * 100) / 100)
const detailSettlementAmount = computed(() => Number(selectedRecord.value?.estimatedAmount ??
  Math.max(0, Number(selectedRecord.value?.paymentAmount ?? detailTaxIncludedAmount.value) + Number(selectedRecord.value?.otherFees || 0))))
const detailHasSettlementAdjustment = computed(() =>
  Math.round(detailSettlementAmount.value * 100) !== Math.round(detailTaxIncludedAmount.value * 100) ||
  Number(selectedRecord.value?.otherFees || 0) !== 0)
const detailTotals = computed(() => (selectedRecord.value?.items || []).reduce((totals, item) => ({
  plannedQuantity: totals.plannedQuantity + Number(isInbound.value ? item.expectedQty : item.quantity),
  receivedQuantity: totals.receivedQuantity + Number(item.receivedQty ?? item.quantity ?? 0),
  amount: totals.amount + Number(item.amount ?? item.totalAmount ?? 0)
}), { plannedQuantity: 0, receivedQuantity: 0, amount: 0 }))
const detailModalOpen = ref(false)
const detailTab = ref('document')
const detailInvoiceId = ref(null)
const invoicePanel = ref(null)
const invoiceActionState = computed(() => invoicePanel.value?.actionState)
const hasInvoiceTab = computed(() => props.mode === 'orders' && userStore.hasPerm('admin.route.purchase.invoices'))
const canShowDetailInvoices = computed(() => hasInvoiceTab.value && selectedRecord.value
  && (['approved', 'partial', 'completed'].includes(selectedRecord.value.status)
    || Number(selectedRecord.value.payableCount) > 0))
const notice = ref('')
const deleting = ref(false)
const orderReverseAuditTarget = ref(null)
const deleteConfirmOpen = ref(false)
const deleteTargets = ref([])
const deleteConfirmMessage = computed(() => isApplicationQueue.value
  ? `确定删除选中的 ${deleteTargets.value.length} 条采购申请草稿或待审核申请吗？`
  : `确定删除选中的 ${deleteTargets.value.length} 条入库草稿或待补采购信息单据吗？`)

const inboundCount = computed(() => inboundRecords.value.filter(matchesStore).length)
const applicationCount = computed(() => applicationRecords.value.filter(matchesStore).length)
const sourceRecords = computed(() => {
  if (isReturn.value) return returnRecords.value
  if (isInbound.value) return isApplicationQueue.value ? applicationRecords.value : inboundRecords.value
  return orderRecords.value
})

const closureLabels = { pending: '短收待审', closed: '短收结案', declined: '结案申请已退回' }
const closureOptions = ['pending', 'closed'].map(key => ({
  key: `short_${key}`, label: closureLabels[key], hideWhenEmpty: true
}))
function queueStatus(record) {
  const closure = record.shortClosure?.status
  return ['pending', 'closed'].includes(closure) ? `short_${closure}` : record.status
}
function outstanding(record) {
  return ['awaiting_receipt', 'partial'].includes(queueStatus(record))
}
const statusOptions = computed(() => {
  if (isReturn.value) {
    return ['draft', 'audited', 'reversed', 'cancelled'].map(key => ({ key, label: returnStatusLabels[key] }))
  }
  if (isApplicationQueue.value) {
    return [
      { key: 'pending_review', label: '待审核' },
      { key: 'rejected', label: '待修改', hideWhenEmpty: true },
      { key: 'draft', label: '草稿' }
    ]
  }
  if (isInbound.value) {
    return [
      { key: 'outstanding', label: '未收齐', hideWhenEmpty: true },
      { key: 'awaiting_receipt', label: '待收货' },
      { key: 'partial', label: '部分入库' },
      ...closureOptions,
      { key: 'pending_review', label: '待审核' },
      { key: 'rejected', label: '待修改', hideWhenEmpty: true },
      { key: 'received_pending_review', label: '已入库待补采购信息', shortLabel: '待补信息', hideWhenEmpty: true },
      { key: 'reviewed', label: '已入库' },
      { key: 'draft', label: '草稿' },
      { key: 'cancelled', label: '已作废' }
    ]
  }
  return [
    { key: 'draft', label: '草稿' },
    { key: 'pending', label: '待审核' },
    { key: 'approved', label: '已审核' },
    { key: 'partial', label: '部分入库' },
    { key: 'completed', label: '已完成' },
    { key: 'cancelled', label: '已取消' },
    { key: 'rejected', label: '待修改', hideWhenEmpty: true },
    ...closureOptions
  ]
})

const statusTabTones = {
  outstanding: 'progress', awaiting_receipt: 'progress', partial: 'progress',
  pending: 'warning', pending_review: 'warning', short_pending: 'warning',
  received_pending_review: 'attention', rejected: 'attention', reversed: 'attention',
  approved: 'success', reviewed: 'success', completed: 'success', audited: 'success', short_closed: 'success'
}
const statusTabs = computed(() => {
  const counts = new Map()
  for (const record of matchingRecords.value) {
    const status = queueStatus(record)
    counts.set(status, (counts.get(status) || 0) + 1)
    if (isReceiptQueue.value && outstanding(record)) counts.set('outstanding', (counts.get('outstanding') || 0) + 1)
  }
  const tabs = [
    { key: 'all', label: '全部', count: matchingRecords.value.length },
    ...statusOptions.value
      .map(tab => ({ ...tab, count: counts.get(tab.key) || 0 }))
      .filter(tab => !tab.hideWhenEmpty || tab.count > 0 || tab.key === filters.value.status)
  ]
  return tabs.map((tab, index) => ({
    ...tab,
    tone: statusTabTones[tab.key] || 'neutral',
    dividerBefore: index === 1 || (index > 1 && ['reviewed', 'audited', 'draft'].includes(tab.key))
  }))
})

// Build the text once per data change. Date, store and keyword edits reuse the same index.
const recordSearchText = computed(() => sourceRecords.value.map(record => [
  isReturn.value ? record.documentNo : getRecordNo(record),
  record.orderNo,
  record.originInboundNo,
  record.createdBy,
  record.creator,
  ...(record.batches || []).flatMap(batch => [batch.documentNo, ...(batch.items || []).map(item => item.batchNo)]),
  record.supplierName,
  ...(record.supplierNames || []),
  record.storeName,
  record.warehouseName,
  record.itemSummary,
  isReturn.value ? record.remark : '',
  ...(record.items || []).flatMap(item => [item.goodsName || item.productName, item.productCode, item.batchNo])
].join(' ').toLowerCase()))
const matchingRecords = computed(() => {
  const { keyword, startDate, endDate, invoiceStatus, paymentStatus, supplierId } = filters.value
  const query = keyword.toLowerCase()
  return sourceRecords.value.filter((record, index) => {
    if (!matchesStore(record)
      || (todoFilter.value === 'overdue' && !overdue(record))
      || (todoFilter.value === 'pending-supplier' && record.status !== 'received_pending_review')
      || (supplierId && String(record.supplierId) !== supplierId)
      || (invoiceStatus && record.invoiceStatus !== invoiceStatus)
      || (paymentStatus && record.purchasePaymentStatus !== paymentStatus)) return false
    if (startDate || endDate) {
      const dates = !isReceiptQueue.value ? [recordDate(record)]
        : filters.value.dateField === 'expected' ? [record.expectedDate]
          : record.batches ? record.batches.map(batch => batch.documentDate) : [record.documentDate]
      if (!dates.some(date => date && (!startDate || date >= startDate) && (!endDate || date <= endDate))) return false
    }
    return !query || recordSearchText.value[index].includes(query)
  })
})
const filteredRecords = computed(() => matchingRecords.value
  .filter(record => filters.value.status === 'all' || (filters.value.status === 'outstanding'
    ? outstanding(record) : queueStatus(record) === filters.value.status))
  .sort((a, b) => filters.value.status === 'outstanding'
    ? (a.expectedDate || '9999').localeCompare(b.expectedDate || '9999')
    : recordDate(b).localeCompare(recordDate(a))))
const returnAudited = computed(() => isReturn.value ? matchingRecords.value.filter(record => record.status === 'audited') : [])
const returnAuditedCount = computed(() => returnAudited.value.length)
const returnAuditedTotal = computed(() => returnAudited.value.reduce((sum, record) => sum + Number(record.returnAmount || 0), 0))

const totalPages = computed(() => Math.max(1, Math.ceil(filteredRecords.value.length / pageSize)))
const paginatedRecords = computed(() => {
  const start = (currentPage.value - 1) * pageSize
  return filteredRecords.value.slice(start, start + pageSize)
})
const listLayoutOptions = computed(() => ({
  storageKey: isReturn.value ? 'purchase-returns-list'
    : `purchase-${isApplicationQueue.value ? 'applications' : props.mode}-list${showSelection.value ? '-select' : ''}`,
  resizeMode: 'fit',
  structureKey: loading.value ? 'loading' : listLoadError.value ? 'error'
    : JSON.stringify(paginatedRecords.value.map(record => record.id))
}))
const pageNumbers = computed(() => Array.from({ length: totalPages.value }, (_, index) => index + 1))
const currentPageIds = computed(() => paginatedRecords.value
  .filter(canSelectForDeletion)
  .map(record => record.id))
const isAllPageSelected = computed(() => currentPageIds.value.length > 0 && currentPageIds.value.every(id => selectedIds.value.has(id)))
const isSomePageSelected = computed(() => currentPageIds.value.some(id => selectedIds.value.has(id)) && !isAllPageSelected.value)

watch(
  () => props.mode,
  () => {
    flowHelpOpen.value = false
    advancedFiltersOpen.value = false
    filters.value = emptyFilters()
    returnPendingAction.value = null
    returnError.value = ''
    closeDetail()
    refreshData(false)
  }
)

watch(
  isApplicationQueue,
  () => {
    if (!isInbound.value) return
    flowHelpOpen.value = false
    advancedFiltersOpen.value = false
    filters.value = { ...emptyFilters(), storeId: filters.value.storeId }
    closeDetail()
  }
)

watch(
  () => Object.values(filters.value),
  () => {
    currentPage.value = 1
    selectedIds.value = new Set()
  }
)

watch(totalPages, value => {
  if (currentPage.value > value) currentPage.value = value
})

function recordDate(record) {
  if (isReceiptQueue.value) return record.documentDate || record.expectedDate || ''
  return (isReturn.value ? record.businessDate : record.purchaseDate) || ''
}

function isPendingIndependent(record) {
  return record.sourceType === 'warehouse-inbound'
    ? record.inboundStatus === 'draft'
    : isReceiptQueue.value && !record.purchaseOrderId && record.status === 'pending_review'
}

function dateCaption(record) {
  if (record.batches?.length) return '最近入库'
  if (record.purchaseOrderId && !record.inboundId) return '预计到货'
  return ['pending_review', 'rejected'].includes(record.status) ? '登记日期' : '入库日期'
}

function overdue(record) {
  if (!outstanding(record) || !record.expectedDate) return false
  const now = new Date()
  return record.expectedDate < new Date(+now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10)
}

function waitingTime(record) {
  if (record.status === 'draft') return '—'
  const since = Date.parse((record.updatedAt || record.createdAt || '').replace(' ', 'T'))
  if (!Number.isFinite(since)) return '—'
  const hours = Math.max(0, Math.floor((Date.now() - since) / 3600000))
  return hours < 1 ? '不足 1 小时' : hours < 24 ? `${hours} 小时` : `${Math.floor(hours / 24)} 天`
}

function matchesStore(record) {
  const { storeId } = filters.value
  return !storeId || String(record.storeId) === storeId
}

function getRecordNo(record) {
  return isInbound.value ? record.inboundNo : record.orderNo
}

function documentTypeFor(record) {
  if (isReturn.value) return documentTypes.return
  if (isInbound.value) {
    return isApplicationQueue.value ? documentTypes.application
      : record.purchaseOrderId || record.procurementAuditedAt ? documentTypes.orderInbound : documentTypes.inbound
  }
  if (record.sourceType === 'inbound-application') return documentTypes.application
  if (record.sourceType === 'warehouse-inbound' && !record.procurementAuditedAt) return documentTypes.inbound
  return documentTypes.order
}

function formatDate(value) {
  if (!value) return '—'
  return value.replace(/-/g, '.')
}

const quantityFormatter = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 4 })
const moneyFormatter = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

function formatNumber(value) {
  return quantityFormatter.format(Number(value || 0))
}

function detailQuantityLabel(record, field) {
  const totals = new Map()
  for (const item of record.items || []) {
    const value = field === 'orderedQty'
      ? item.orderedQty ?? item.expectedQty
      : item[field]
    if (value == null || value === '') continue
    if (['remainingQty', 'overReceivedQty'].includes(field) && Number(value) <= 0.0000001) continue
    const unit = String(item.unit || '').trim()
    totals.set(unit, (totals.get(unit) || 0) + Number(value || 0))
  }
  return [...totals]
    .map(([unit, value]) => `${formatNumber(value)}${unit ? ` ${unit}` : ''}`)
    .join(' / ') || (field === 'remainingQty' ? '0' : '—')
}

function itemProgress(item) {
  return receiptPercentage(Number(item.receivedQty || 0), Number(item.expectedQty ?? item.quantity ?? 0))
}

function receiptProgressLabel(record) {
  const { byLine, completedLines, totalLines, percent } = record.receiptProgress
  const basis = byLine ? `按收齐的物料行计算，已收齐 ${completedLines}/${totalLines} 行` : '按各物料应收数量计算'
  return `${basis}，进度 ${percent}%，应收 ${inboundQuantityLabel(record, 'totalQuantity')}，实收 ${inboundQuantityLabel(record, 'receivedQuantity')}`
}

function receiptQuantityGroups(record) {
  const groups = new Map()
  for (const item of record.items || []) {
    const unit = String(item.unit || '').trim()
    const group = groups.get(unit) || { unit, received: 0, expected: 0 }
    group.received += Number(item.receivedQty || 0)
    group.expected += Number(item.expectedQty || 0)
    groups.set(unit, group)
  }
  return groups.size ? [...groups.values()] : [{ unit: '', received: 0, expected: 0 }]
}

function receiptDifferenceLabel(record, field) {
  if (hasMixedUnits(record)) return detailQuantityLabel(record, field)
  return formatNumber((record.items || []).reduce((sum, item) => sum + Number(item[field] || 0), 0))
}

function hasMixedUnits(record) {
  return new Set((record.items || []).map(item => item.unit)).size > 1
}
function inboundQuantityLabel(record, field) {
  if (field === 'receivedQuantity') return detailQuantityLabel(record, 'receivedQty')
  if (!record.purchaseOrderId) return '—'
  return detailQuantityLabel(record, isApplicationQueue.value ? 'orderedQty' : 'expectedQty')
}
function receiptLabel(record) {
  if (isInbound.value && !record.purchaseOrderId) {
    return hasMixedUnits(record) ? `${record.items.length} 行` : `${formatNumber(record.receivedQuantity)} ${record.items?.[0]?.unit || ''}`
  }
  return fulfillmentLabel(record)
}
function plannedQuantityLabel(record) {
  if (record.sourceType === 'warehouse-inbound') return '—'
  if (record.progressBasis === 'lines' || hasMixedUnits(record)) {
    return `${record.totalLineCount || record.itemCount || 0} 行`
  }
  return `${formatNumber(record.requestedTotalQuantity)} ${record.items?.[0]?.unit || ''}`.trim()
}
function purchasePaymentLabel(record) {
  if (['draft', 'pending', 'rejected'].includes(record.status)) return record.pendingPayment ? '待审核确认' : '—'
  if (record.settlementType === 'none') return '无需结算'
  if (record.purchasePaymentStatus === 'prepaid') return `增加预付 ¥ ${formatMoney(record.prepaidAmount)}`
  if (record.purchasePaymentStatus !== 'paid') return `未付 ¥ ${formatMoney(record.estimatedUnpaidAmount)}`
  return '已结清'
}
function formatMoney(value) {
  return moneyFormatter.format(Number(value || 0))
}

function getInboundTypeLabel(type) {
  if (type === 'finished-product') return '成品'
  if (type === 'raw-material') return '原材料'
  return '—'
}

function getStatusLabel(status, compact = false) {
  const tab = statusOptions.value.find(item => item.key === status)
  return (compact && tab?.shortLabel) || tab?.label || status
}

function getBatchStatusLabel(status) {
  return ({
    draft: '草稿',
    pending_review: '待审核',
    reviewed: '已入库',
    posted: '已入库',
    cancelled: '已作废'
  })[status] || status
}

function getStatusClass(status) {
  if (['pending', 'pending_review', 'received_pending_review', 'draft', 'rejected', 'short_pending'].includes(status)) return 'unaudited'
  if (status === 'awaiting_receipt' || (isInbound.value && status === 'partial')) return 'processing'
  if (['approved', 'partial', 'completed', 'reviewed', 'posted', 'short_closed'].includes(status)) return 'completed'
  return 'rejected'
}

function returnStatusClass(status) {
  if (status === 'draft' || status === 'reversed') return 'pending'
  if (status === 'audited') return 'completed'
  return 'rejected'
}

function returnQuantityLabel(record) {
  const items = record.items || []
  const quantitiesByUnit = new Map()
  items.forEach(item => {
    const unit = String(item.unit || '').trim()
    quantitiesByUnit.set(unit, (quantitiesByUnit.get(unit) || 0) + Number(item.quantity || 0))
  })
  return [...quantitiesByUnit.entries()]
    .map(([unit, quantity]) => `${formatNumber(quantity)}${unit ? ` ${unit}` : ''}`)
    .join(' / ') || '0'
}

function createReturn() {
  router.push({ name: 'admin-purchase-return-create' })
}

function openReturnDetail(record) {
  router.push({ name: 'admin-purchase-return-view', params: { id: record.id } })
}

function editReturn(record) {
  router.push({ name: 'admin-purchase-return-edit', params: { id: record.id } })
}

function confirmReturnAction(record, action) {
  if (!loading.value) returnPendingAction.value = { row: record, action }
}

async function actReturn() {
  if (!returnPendingAction.value || loading.value) return
  const { row, action } = returnPendingAction.value
  returnPendingAction.value = null
  loading.value = true
  returnError.value = ''
  try {
    const suffix = action === 'delete' ? '' : `/${action}`
    const response = await request({
      url: `/purchase-returns/${row.id}${suffix}`,
      method: action === 'delete' ? 'DELETE' : 'POST',
      data: { version: row.version, idempotencyKey: operationKey() }
    })
    if (response?.success === false) throw new Error(response.message || '操作失败')
    await refreshData(false)
  } catch (error) {
    returnError.value = error?.response?.data?.message || error.message || '操作失败'
  } finally {
    loading.value = false
  }
}

function canEdit(record) {
  if (record.sourceType === 'warehouse-inbound') return false
  if (!isInbound.value) {
    return record.sourceType !== 'inbound-application'
      && userStore.hasPerm(ADMIN_PURCHASE_ORDER_PERMISSIONS.EDIT) && ['draft', 'pending', 'rejected'].includes(record.status)
  }
  if (!canManageInbound.value || record.procurementAuditedAt) return false
  if (isApplicationQueue.value) return userStore.hasPerm(ADMIN_PURCHASE_ORDER_PERMISSIONS.EDIT) && ['draft', 'pending_review', 'rejected'].includes(record.status)
  return userStore.hasPerm('admin.inventory.stock_inbound.edit') && Boolean(record.editableInboundId)
}

function canCreateInbound(record) {
  return isInbound.value && canManageInbound.value && userStore.hasPerm('admin.inventory.stock_inbound.create') && record.status === 'awaiting_receipt'
    && record.remainingQuantity > 0.0000001 && !record.editableInboundId
}

function canAuditRecord(record) {
  return props.mode === 'orders' && canViewPurchaseOrders.value && record.status === 'pending' && canAudit.value
}

function canReject(record) {
  return canAuditRecord(record) && (record.sourceType !== 'warehouse-inbound' || record.inboundStatus === 'draft')
}

function canReviewShort(record) {
  return props.mode === 'orders' && canViewPurchaseOrders.value && canAudit.value
    && record.shortClosure?.status === 'pending'
}

const workflowMessages = { reject: '已退回修改', request: '已提交短收申请', approve: '已短收结案', decline: '已退回申请，仓库可继续收货' }
const workflowAction = ref('')
const workflowError = ref('')
const workflowBusy = ref(false)

function startWorkflow(action) {
  workflowError.value = ''
  workflowAction.value = action
}

function cancelWorkflow() {
  if (!workflowBusy.value) workflowAction.value = ''
}

async function submitWorkflow({ reason, itemId }) {
  const record = selectedRecord.value
  const action = workflowAction.value
  if (!userStore.hasPerm(`admin.purchase.order.${action === 'request' ? 'edit' : 'audit'}`)) return
  if (!record || !action || workflowBusy.value || (action !== 'approve' && !reason)) return
  const target = record.sourceType === 'warehouse-inbound' ? `inbound/${record.inboundId}` : record.purchaseOrderId || record.id
  workflowBusy.value = true
  workflowError.value = ''
  try {
    const response = await request({
      url: `/purchase-orders/${target}/${action === 'reject' ? 'reject' : 'short-close'}`,
      method: 'POST',
      data: { version: record.version, action, reason, itemId: itemId || undefined }
    })
    if (!response?.success) throw new Error(response?.message || '操作失败')
    workflowAction.value = ''
    await closeDetail()
    await refreshData(false)
    showNotice(workflowMessages[action])
  } catch (error) {
    workflowError.value = error?.response?.data?.message || error.message || '操作失败，请刷新重试'
  } finally {
    workflowBusy.value = false
  }
}

function auditLabel(record) {
  if (record.sourceType === 'warehouse-inbound') return '补充采购信息并审核'
  return record.sourceType === 'inbound-application' ? '审核采购申请' : '审核采购订单'
}

function canReverseAudit(record) {
  return props.mode === 'orders'
    && canReverseAuditPermission.value
    && record.sourceType !== 'warehouse-inbound'
    && record.status === 'approved'
    && !record.hasInbound
    && Number(record.inboundCount || 0) === 0
    && Number(record.receivedQuantity || 0) === 0
    && !(record.items || []).some(item => Number(item.receivedQty || 0) > 0)
    && !(record.batches || []).length
}

function confirmOrderReverseAudit(record) {
  if (!loading.value && canReverseAudit(record)) orderReverseAuditTarget.value = record
}

async function reverseAuditOrder() {
  const record = orderReverseAuditTarget.value
  if (!record || loading.value) return
  orderReverseAuditTarget.value = null
  loading.value = true
  try {
    const response = await request({
      url: `/purchase-orders/${record.id}/audit`,
      method: 'DELETE',
      data: { version: record.version }
    })
    if (response?.success === false) throw new Error(response.message || '反审核失败')
    closeDetail()
    await refreshData(false)
    showNotice('采购订单已反审核')
  } catch (error) {
    showNotice(error?.response?.data?.message || error.message || '反审核失败')
  } finally {
    loading.value = false
  }
}

function canSupplement(record) {
  return isInbound.value && canManageInbound.value && userStore.hasPerm('admin.inventory.stock_inbound.create') && record.procurementStatus === 'partial'
    && record.shortClosure?.status !== 'pending'
    && record.remainingQuantity > 0.0000001
    && !record.editableInboundId
}

function canRequestShort(record) {
  return isInbound.value && canManageInbound.value && userStore.hasPerm(ADMIN_PURCHASE_ORDER_PERMISSIONS.EDIT)
    && record.procurementStatus === 'partial' && record.shortClosure?.status !== 'pending'
    && record.remainingQuantity > 0.0000001 && !record.editableInboundId
}

function supplementRecord(record) {
  if (!canSupplement(record)) return
  router.push({
    name: 'admin-purchase-inbound-create',
    query: { purchaseOrderId: record.purchaseOrderId, productType: record.remainingTypes[0], supplement: '1' }
  })
}

function viewBatch(batch) {
  router.push({
    name: 'admin-purchase-inbound-view',
    params: { id: batch.id }
  })
}

function resetFilters() {
  filters.value = emptyFilters()
  todoFilter.value = ''
  const query = { ...route.query }
  delete query.todo
  delete query.status
  router.replace({ query })
}

function setStoreFilter(storeId) {
  filters.value.storeId = storeId
  if (isReturn.value && !returnSuppliersForFilter.value.some(row => String(row.id) === filters.value.supplierId)) {
    filters.value.supplierId = ''
  }
}

function validateStoreFilter() {
  if (!storeTabs.value.some(tab => tab.id === filters.value.storeId)) setStoreFilter('')
}

function setStatusFilter(status) {
  filters.value.status = status
  currentPage.value = 1
  if (todoFilter.value) {
    todoFilter.value = ''
    const query = { ...route.query }
    delete query.todo
    router.replace({ query })
  }
}

function setInboundView(view) {
  if (!isInbound.value || isApplicationQueue.value === (view === 'applications')) return
  const query = { ...route.query }
  if (view === 'applications') query.view = 'applications'
  else delete query.view
  router.replace({ name: 'admin-purchase-inbound', query })
}

function canSelectForDeletion(record) {
  if (!isInbound.value || !canDelete.value || !record || record.procurementAuditedAt) return false
  if (record.purchaseOrderId && ['approved', 'partial', 'completed'].includes(record.procurementStatus)) return false
  if (record.sourceType === 'inbound-application') {
    return Number(record.purchaseOrderId) > 0
      && ['draft', 'pending_review'].includes(record.status)
  }
  return !record.purchaseOrderId
    && Number(record.inboundId) > 0
    && ['draft', 'pending_review', 'received_pending_review'].includes(record.status)
}

function toggleSelection(record) {
  if (!canSelectForDeletion(record)) return
  const next = new Set(selectedIds.value)
  next.has(record.id) ? next.delete(record.id) : next.add(record.id)
  selectedIds.value = next
}

function togglePageSelection(event) {
  const next = new Set(selectedIds.value)
  if (event.target.checked) {
    currentPageIds.value.forEach(id => next.add(id))
  } else {
    currentPageIds.value.forEach(id => next.delete(id))
  }
  selectedIds.value = next
}

function isSelected(id) {
  return selectedIds.value.has(id)
}

function clearSelection() {
  selectedIds.value = new Set()
}

function confirmDeleteSelected() {
  if (!canDelete.value || deleting.value || loading.value) return
  deleteTargets.value = sourceRecords.value.filter(record =>
    selectedIds.value.has(record.id) && canSelectForDeletion(record)
  )
  if (deleteTargets.value.length) deleteConfirmOpen.value = true
}

async function deleteSelected() {
  if (!canDelete.value || deleting.value || !deleteTargets.value.length) return
  deleteConfirmOpen.value = false
  deleting.value = true
  try {
    const response = await request({
      url: '/purchase-inbounds/bulk-delete',
      method: 'POST',
      data: {
        purchaseApplicationIds: deleteTargets.value
          .filter(record => record.sourceType === 'inbound-application')
          .map(record => record.purchaseOrderId),
        purchaseOrderIds: deleteTargets.value
          .filter(record => record.sourceType !== 'inbound-application' && record.purchaseOrderId)
          .map(record => record.purchaseOrderId),
        inboundIds: deleteTargets.value
          .filter(record => record.sourceType !== 'inbound-application' && !record.purchaseOrderId)
          .map(record => record.inboundId)
      }
    })
    if (!response?.success) throw new Error(response?.message || '删除失败')
    clearSelection()
    closeDetail()
    await refreshData(false)
    showNotice(isApplicationQueue.value ? '所选采购申请已删除' : '所选入库单已删除')
  } catch (error) {
    showNotice(error?.response?.data?.message || error.message || '删除失败')
  } finally {
    deleting.value = false
    deleteTargets.value = []
  }
}

function openDetail(record) {
  detailTab.value = 'document'
  purchaseDetailTab.value = 'items'
  receiptCopyStatus.value = ''
  detailInvoiceId.value = null
  selectedRecord.value = record
  detailModalOpen.value = true
}

async function switchPurchaseDetailTab(tab, focus = false) {
  purchaseDetailTab.value = tab
  if (focus) {
    await nextTick()
    document.getElementById(`purchase-detail-${tab}-tab`)?.focus()
  }
}

function formatReturnTime(value, full = false) {
  if (!value) return '—'
  const normalized = String(value).replace('T', ' ')
  return full ? normalized : normalized.slice(5, 16)
}

async function copyDetailDocumentNo() {
  const number = receiptDetailOrderNo.value
  const copied = await copyToClipboard(number)
  if (receiptDetailOrderNo.value === number) receiptCopyStatus.value = copied ? '单号已复制' : '复制失败，请手动复制单号'
}

async function canLeaveInvoice() {
  return !invoicePanel.value || await invoicePanel.value.requestLeave()
}

async function switchDetailTab(tab, focus = false) {
  if (tab === detailTab.value || !await canLeaveInvoice()) return
  invoicePanel.value?.resetEditor()
  detailTab.value = tab
  detailInvoiceId.value = null
  if (focus) {
    await nextTick()
    document.getElementById(`purchase-${tab}-tab`)?.focus()
  }
}

async function registerInvoiceFromDetail() {
  await switchDetailTab('invoice')
  if (detailTab.value !== 'invoice') return
  await nextTick()
  invoicePanel.value?.createInvoice()
}

async function closeDetail() {
  if (workflowAction.value) return cancelWorkflow()
  if (!await canLeaveInvoice()) return
  detailModalOpen.value = false
  selectedRecord.value = null
  detailInvoiceId.value = null
}

onBeforeRouteLeave(canLeaveInvoice)
onBeforeRouteUpdate((to, from) => to.path === from.path || canLeaveInvoice())

async function openLinkedInvoice() {
  const id = Number(route.query.invoiceId)
  if (!hasInvoiceTab.value || !Number.isInteger(id) || id <= 0 || loading.value) return
  if (!await canLeaveInvoice()) return
  try {
    const invoice = await request.get(`/purchase-invoices/${id}`)
    const record = orderRecords.value.find(record => invoice.allocations.some(allocation =>
      record.sourceType === 'warehouse-inbound'
        ? allocation.sourceType === 'stock_inbound' && Number(allocation.sourceId) === Number(record.inboundId)
        : Number(allocation.purchaseOrderId) === Number(record.id)))
    if (!record) throw new Error('该发票关联的采购单据不在当前列表中')
    openDetail(record)
    detailInvoiceId.value = id
    detailTab.value = 'invoice'
  } catch (error) {
    showNotice(error?.response?.data?.message || error.message || '发票加载失败')
  } finally {
    const query = { ...route.query }
    delete query.invoiceId
    router.replace({ query })
  }
}

watch(() => route.query.invoiceId, openLinkedInvoice)

function openNotifiedOrder() {
  if (isReturn.value || loading.value || !route.query.documentId) return
  const warehouseReceipt = route.query.sourceType === 'warehouse-inbound'
  const id = String(route.query.documentId)
  const record = isInbound.value ? sourceRecords.value.find(row =>
    String(isApplicationQueue.value ? row.purchaseOrderId : row.inboundId) === id)
    : orderRecords.value.find(row => warehouseReceipt
    ? String(row.inboundId || row.originInboundId || '') === id
    : String(row.id) === id)
  if (record) {
    openDetail(record)
    const query = { ...route.query }
    delete query.documentId
    delete query.sourceType
    router.replace({ query })
  }
}

watch(() => [route.query.documentId, route.query.sourceType, route.query.view], openNotifiedOrder, { flush: 'post' })

function showNotice(message) {
  notice.value = message
  window.clearTimeout(showNotice.timer)
  showNotice.timer = window.setTimeout(() => {
    notice.value = ''
  }, 3200)
}

async function createRecord() {
  if (!canCreateRecord.value) return
  if (!isInbound.value) {
    router.push({ name: 'admin-purchase-order-create' })
    return
  }
  if (isApplicationQueue.value) {
    router.push({ name: 'admin-purchase-inbound-application-create' })
    return
  }
  router.push({ name: 'admin-purchase-inbound-create' })
}

function editRecord(record) {
  if (!isInbound.value) {
    if (record.sourceType === 'warehouse-inbound') {
      auditRecord(record)
      return
    }
    if (canEdit(record)) router.push({ name: 'admin-purchase-order-edit', params: { id: record.id } })
    else router.push({ name: 'admin-purchase-order-view', params: { id: record.id } })
    return
  }
  if (isApplicationQueue.value && canEdit(record)) {
    router.push({ name: 'admin-purchase-inbound-application-edit', params: { id: record.purchaseOrderId } })
    return
  }
  if (canCreateInbound(record)) {
    router.push({ name: 'admin-purchase-inbound-create', query: { purchaseOrderId: record.purchaseOrderId, productType: record.remainingTypes[0] } })
    return
  }
  if (canEdit(record)) router.push({ name: 'admin-purchase-inbound-edit', params: { id: record.editableInboundId } })
}

function auditRecord(record) {
  if (!canAuditRecord(record)) return
  const warehouseInbound = record.sourceType === 'warehouse-inbound'
  closeDetail()
  router.push({
    name: 'admin-purchase-order-audit',
    params: { id: warehouseInbound ? record.inboundId || record.id : record.purchaseOrderId || record.id },
    query: warehouseInbound ? { sourceType: 'warehouse-inbound' } : {}
  })
}

function printRecord(record) {
  if (!canPrintRecord(record)) return
  if (isApplicationQueue.value && record.purchaseOrderId) {
    router.push({ name: 'admin-purchase-inbound-application-view', params: { id: record.purchaseOrderId }, query: { print: '1' } })
    return
  }
  if (record.inboundId) {
    router.push({ name: 'admin-purchase-inbound-view', params: { id: record.inboundId }, query: { print: '1' } })
  }
}

function canPrintRecord(record) {
  return userStore.hasPerm('admin.inventory.stock_inbound.print') && isInbound.value && (isApplicationQueue.value
    ? Boolean(record.purchaseOrderId)
    : Boolean(record.inboundId) && ['reviewed', 'posted', 'partial', 'received_pending_review'].includes(record.status))
}

function exportRecords() {
  if (!canExport.value) return
  const rows = filteredRecords.value
  if (!rows.length) { showNotice('当前没有可导出的记录'); return }
  exportDialogVisible.value = true
}

function exportConfiguredRecords(settings) {
  if (!canExport.value) return
  const valueFor = isInbound.value ? {
    documentNo: record => getRecordNo(record),
    type: record => documentTypeFor(record).label,
    date: record => isApplicationQueue.value ? record.purchaseDate : record.documentDate,
    expectedDate: record => record.expectedDate || '',
    creator: record => record.createdBy || record.creator || '',
    waiting: waitingTime,
    supplier: record => record.supplierName,
    purchaseQuantity: record => inboundQuantityLabel(record, 'totalQuantity'),
    inboundQuantity: record => inboundQuantityLabel(record, 'receivedQuantity'),
    amount: record => record.totalAmount,
    status: record => getStatusLabel(queueStatus(record))
  } : {
    documentNo: record => getRecordNo(record),
    type: record => documentTypeFor(record).label,
    date: record => recordDate(record),
    store: record => record.storeName,
    supplier: record => record.supplierName,
    plannedQuantity: record => plannedQuantityLabel(record),
    estimatedAmount: record => record.estimatedAmount,
    currentPayment: record => record.paidAmount ?? record.currentPayment,
    paymentStatus: record => purchasePaymentLabel(record),
    status: record => getStatusLabel(queueStatus(record))
  }
  const columnMap = new Map(exportColumns.value.map(column => [column.key, column]))
  const hidden = new Set(settings.hiddenKeys || [])
  const columns = (settings.columnOrder || [])
    .map(key => columnMap.get(key))
    .filter(column => column && !hidden.has(column.key))
  const data = [
    columns.map(column => column.label),
    ...filteredRecords.value.map(record => columns.map(column => valueFor[column.key](record)))
  ]
  const filename = isApplicationQueue.value ? '采购申请' : isInbound.value ? '采购入库单' : '采购订单'
  exportToExcel({
    filename,
    sheetName: filename,
    data,
    colWidths: columns.map(column => ({ wch: ['supplier', 'documentNo'].includes(column.key) ? 22 : 16 })),
    rowHeights: data.map((_, index) => ({ hpt: index === 0 ? 26 : 22 })),
    styles: { headerRow: 0, headerStyle: HEADER_STYLE, dataRowStart: 1, dataStyle: DATA_STYLE }
  })
  exportDialogVisible.value = false
}

function supplierNamesFor(record) {
  const itemNames = [...new Set((record.items || [])
    .map(item => String(item.supplierName || '').trim())
    .filter(Boolean))]
  if (itemNames.length) return itemNames
  const names = Array.isArray(record.supplierNames) && record.supplierNames.length
    ? record.supplierNames
    : String(record.supplierName || '').split('、')
  return [...new Set(names.map(name => String(name || '').trim()).filter(Boolean))]
}

function warehouseNamesFor(record) {
  const itemNames = [...new Set((record.items || [])
    .map(item => String(item.warehouseName || item.warehouse_name || '').trim())
    .filter(Boolean))]
  if (itemNames.length) return itemNames
  const names = Array.isArray(record.warehouseNames) && record.warehouseNames.length
    ? record.warehouseNames
    : String(record.warehouseName || record.warehouse_name || '').split('、')
  return [...new Set(names.map(name => String(name || '').trim()).filter(Boolean))]
}

function itemNamesFor(record) {
  const names = (record.items || [])
    .map(item => String(item.goodsName || item.productName || '').trim())
    .filter(Boolean)
  return names.length
    ? [...new Set(names)]
    : (record.itemSummary ? [record.itemSummary] : [])
}

function normalizeOrder(record) {
  const items = (record.items || record.orderItems || []).map(item => ({
    ...item,
    goodsName: item.productName || item.goodsName || '',
    quantity: item.orderedQty || 0,
    expectedQty: item.effectivePurchaseQty,
    price: item.unitPrice,
    amount: item.amount
  }))
  const lineSupplierNames = [...new Set(items
    .map(item => String(item.supplierName || '').trim())
    .filter(Boolean))]
  const lineWarehouseNames = [...new Set(items
    .map(item => String(item.warehouseName || item.warehouse_name || '').trim())
    .filter(Boolean))]
  return {
    ...record, id: record.orderId || record.id, orderNo: record.orderNo || '', purchaseDate: record.orderDate || '',
    status: record.status === 'confirmed' ? 'approved' : (record.status || 'draft'),
    supplierName: record.supplierName || lineSupplierNames.join('、'), supplierNames: lineSupplierNames,
    storeName: record.storeName || '',
    warehouseName: record.warehouseName || record.warehouse_name || lineWarehouseNames.join('、'), warehouseNames: lineWarehouseNames,
    contact: record.createdBy || record.creator || '',
    itemSummary: items.map(item => item.goodsName).filter(Boolean).slice(0, 2).join('、') + (items.length > 2 ? ' 等' : ''),
    itemCount: items.length, totalQuantity: Number(record.totalQuantity || 0), receivedQuantity: items.reduce((sum, item) => sum + Number(item.receivedQty || 0), 0),
    totalAmount: Number(record.totalAmount || 0), items
  }
}

function normalizeInbound(record) {
  const items = (record.items || []).map(item => ({ ...item, goodsName: item.productName || item.goodsName || '', quantity: item.receivedQty || 0, price: item.unitPrice, amount: item.totalAmount }))
  const supplierNames = [...new Set(items.map(item => String(item.supplierName || '').trim()).filter(Boolean))]
  const independent = !record.purchaseOrderId && record.documentSource === 'other'
    && record.settlementType === 'pending_supplier'
  const posted = ['reviewed', 'posted'].includes(record.status)
  const status = independent && !record.procurementAuditedAt
    ? (posted ? 'received_pending_review' : record.status === 'draft' ? 'pending_review' : record.status)
    : posted ? 'reviewed' : record.status
  const editableInboundId = !record.procurementAuditedAt && Number(record.payableCount || 0) === 0
    && ['draft', 'rejected'].includes(record.status) ? record.id : null
  return {
    ...record, status, id: record.id, inboundId: record.id, editableInboundId, inboundNo: record.documentNo || '', documentDate: record.documentDate || '', supplierName: record.supplierName || supplierNames.join('、'), supplierNames,
    warehouseName: record.warehouseName || '', inspector: record.inspector || '', qualityNo: record.qualityNo || '', itemSummary: items.map(item => item.goodsName).filter(Boolean).slice(0, 2).join('、') + (items.length > 2 ? ' 等' : ''), itemCount: items.length,
    expectedQuantity: items.reduce((sum, item) => sum + Number(item.expectedQty || 0), 0), receivedQuantity: items.reduce((sum, item) => sum + Number(item.receivedQty || 0), 0), totalAmount: Number(record.totalAmount || 0), items
  }
}

function normalizePurchaseInbound(record, batches) {
  batches = [...batches].sort((a, b) => b.documentDate.localeCompare(a.documentDate) || b.id - a.id)
  const activeBatches = batches.filter(batch => batch.status !== 'cancelled')
  const auditedBatches = activeBatches.filter(batch => ['reviewed', 'posted'].includes(batch.status))
  const draft = activeBatches.find(batch => batch.status === 'draft')
  const latest = auditedBatches[0] || activeBatches[0] || batches[0]
  const order = normalizeOrder(record)
  const items = (record.items || record.orderItems || [])
    .map(item => ({
      ...item,
      goodsName: item.productName || item.goodsName || '',
      expectedQty: Number(item.effectivePurchaseQty ?? item.actualPurchaseQty ?? item.orderedQty ?? 0),
      receivedQty: Number(item.receivedQty || 0),
      remainingQty: Number(item.remainingQty || 0),
      overReceivedQty: Number(item.overReceivedQty || 0),
      quantity: Number(item.receivedQty || 0),
      price: item.unitPrice,
      amount: item.unitPrice == null ? null : Number((Number(item.receivedQty || 0) * Number(item.unitPrice)).toFixed(2))
    }))
  const remainingQuantity = items.reduce((sum, item) => sum + item.remainingQty, 0)
  const remainingTypes = [...new Set(items.filter(item => item.remainingQty > 0.0000001).map(item => item.productType))]
  const supplierNames = [...new Set(items.map(item => String(item.supplierName || '').trim()).filter(Boolean))]
  const warehouseNames = [...new Set(activeBatches.map(batch => batch.warehouseName).filter(Boolean))]
  return {
    ...order,
    id: `purchase-order-${order.id}`,
    inboundId: latest?.id || null,
    editableInboundId: draft?.id || null,
    purchaseOrderId: order.id,
    procurementStatus: order.status,
    inboundNo: latest?.inboundNo || record.orderNo || '',
    documentDate: latest?.documentDate || '',
    warehouseName: warehouseNames.join('、') || order.warehouseName || '待选择入库仓库',
    inspector: latest?.inspector || '',
    qualityNo: latest?.qualityNo || '',
    itemSummary: items.map(item => item.goodsName).filter(Boolean).slice(0, 2).join('、') + (items.length > 2 ? ' 等' : ''),
    itemCount: items.length,
    supplierNames,
    expectedQuantity: items.reduce((sum, item) => sum + item.expectedQty, 0),
    receivedQuantity: items.reduce((sum, item) => sum + item.receivedQty, 0),
    remainingQuantity,
    remainingTypes,
    receiptProgress: getReceiptProgress(items),
    hasOverReceipt: items.some(item => item.overReceivedQty > 0.0000001),
    totalAmount: auditedBatches.length ? auditedBatches.reduce((sum, batch) => sum + batch.totalAmount, 0) : order.totalAmount,
    status: ({
      pending: 'pending_review',
      draft: 'draft',
      approved: draft ? 'draft' : 'awaiting_receipt',
      partial: draft ? 'draft' : 'partial',
      completed: 'reviewed'
    })[order.status] || order.status,
    remark: record.remark || '',
    items,
    batches
  }
}

let refreshVersion = 0

async function refreshData(showMessage = true) {
  const version = ++refreshVersion
  loading.value = true
  try {
    if (isReturn.value) {
      const [options, result] = await Promise.all([
        request.get('/purchase-returns/options'),
        request.get('/purchase-returns')
      ])
      if (version !== refreshVersion) return
      returnOptions.value = options || { stores: [], suppliers: [] }
      returnRecords.value = result?.items || []
      returnError.value = ''
      validateStoreFilter()
      if (showMessage) showNotice('采购退货列表已刷新')
      return
    }
    const inbound = isInbound.value
    const [orderData, inboundData, storeData] = await Promise.all([
      request.get('/purchase-orders', inbound ? { params: { excludeWarehouseInbound: 1 } } : undefined),
      inbound ? request.get('/stock-inbounds', { params: { businessType: 'purchase' } }) : null,
      request.get('/stores').catch(() => null)
    ])
    if (version !== refreshVersion) return
    if (Array.isArray(storeData)) {
      stores.value = storeData
      validateStoreFilter()
    }
    if (!Array.isArray(orderData) || (inbound && !Array.isArray(inboundData))) {
      throw new Error('未获取到完整的采购数据，请重试。')
    }
    listLoadError.value = ''
    const orders = orderData
    if (inbound) {
      const actualRecords = inboundData.map(normalizeInbound)
      const batchesByOrder = new Map()
      for (const record of actualRecords) {
        if (!record.purchaseOrderId) continue
        const key = String(record.purchaseOrderId)
        if (!batchesByOrder.has(key)) batchesByOrder.set(key, [])
        batchesByOrder.get(key).push(record)
      }
      applicationRecords.value = orders
        .filter(order => order.sourceType === 'inbound-application'
          && !order.inboundDeletedAt
          && ['draft', 'pending', 'rejected'].includes(order.status))
        .map(order => normalizePurchaseInbound(order, []))
        .filter(record => record.items.length)
      const receiptOrders = orders
        .filter(order => !order.inboundDeletedAt && ['approved', 'partial', 'completed', 'confirmed'].includes(order.status))
        .map(order => normalizePurchaseInbound(order, batchesByOrder.get(String(order.orderId || order.id)) || []))
      const groupedOrderIds = new Set(receiptOrders.map(row => String(row.purchaseOrderId)))
      inboundRecords.value = [
        ...actualRecords.filter(row => !row.purchaseOrderId || !groupedOrderIds.has(String(row.purchaseOrderId))),
        ...receiptOrders
      ]
    } else {
      orderRecords.value = orders.map(normalizeOrder)
    }
    const availableIds = new Set(filteredRecords.value
      .filter(canSelectForDeletion)
      .map(record => record.id))
    selectedIds.value = new Set([...selectedIds.value].filter(id => availableIds.has(id)))
    if (selectedRecord.value) {
      const refreshed = sourceRecords.value.find(record => record.id === selectedRecord.value.id
        && record.sourceType === selectedRecord.value.sourceType)
      if (refreshed) selectedRecord.value = refreshed
    }
    if (showMessage) showNotice('列表已刷新')
  } catch (error) {
    if (version !== refreshVersion) return
    const message = error?.response?.data?.message || error.message || '列表加载失败'
    if (isReturn.value) {
      returnError.value = message
    } else {
      listLoadError.value = message
      orderRecords.value = []
      inboundRecords.value = []
      applicationRecords.value = []
      selectedIds.value = new Set()
    }
  } finally {
    if (version === refreshVersion) {
      loading.value = false
      if (!route.query.invoiceId && !detailModalOpen.value) openNotifiedOrder()
    }
  }
}

onMounted(() => {
  refreshData(false).then(openLinkedInvoice)
})

onBeforeUnmount(() => {
  refreshVersion += 1
  window.clearTimeout(showNotice.timer)
})
defineExpose({ canExport, exportOrders: exportRecords, handleExport: exportRecords })
</script>

<style scoped src="@/assets/styles/table-row-actions.css"></style>
<style scoped>
.compact-date-range.with-date-type { flex-basis: 350px; }
.compact-date-range select { border: 0; color: #405371; background: transparent; font: inherit; }
.workflow-note { padding: 12px 16px; margin-bottom: 12px; background: #fff8ed; border: 1px solid #fae3c1; border-radius: 8px; }
.workflow-note summary { cursor: pointer; color: #08755e; }
.workflow-note p { margin: 4px 0; line-height: 1.6; overflow-wrap: anywhere; }
.workflow-warning, .records-table .secondary-cell.workflow-warning { color: #b94020; }
.batch-items-table .batch-print { margin-left: 8px; }
.records-panel .pagination { margin-left: auto; }
.records-table .secondary-cell { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
:global(body) {
  background: #f4f6f8;
}

.purchase-list-page {
  --ink: #17202b;
  --muted: #718096;
  --line: #e7ebef;
  --soft-line: #f0f2f5;
  --panel: #ffffff;
  --accent: #1f6f8b;
  --accent-dark: #14536a;
  --green: #24865c;
  --amber: #b8781f;
  --red: #bd5c55;
  min-height: 100%;
  padding: 24px 28px 36px;
  color: var(--ink);
}

.records-table {
  min-width: 1610px !important;
}
.is-inbound .records-table {
  min-width: 1720px !important;
}
.records-table .finance-column {
  width: 130px !important;
  text-align: left !important;
}
.records-panel {
  width: 100%;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 8px;
}

.button,
.icon-button,
.modal-close,
.document-link,
.pagination button,
.selection-summary button {
  border: 0;
  cursor: pointer;
  font: inherit;
}

.button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-height: 38px;
  padding: 0 14px;
  border-radius: 5px;
  white-space: nowrap;
  transition: 0.2s ease;
}

.button svg,
.icon-button svg {
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.button-primary {
  background: var(--accent);
  color: #fff;
}

.button-primary:hover {
  background: var(--accent-dark);
}

.button-secondary {
  background: #edf4f6;
  color: var(--accent-dark);
}

.button-secondary:hover {
  background: #e1edf0;
}

.button-ghost {
  border: 1px solid #dfe5ea;
  background: #fff;
  color: #53606d;
}

.button-ghost:hover {
  border-color: #b7c5cd;
  color: var(--accent-dark);
}

.modal-kicker {
  color: var(--accent);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.13em;
  text-transform: uppercase;
}

.icon-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  height: 36px;
  padding: 0 8px;
  background: transparent;
  color: #6e7b87;
  font-size: 12px;
}

.icon-button:hover {
  color: var(--accent-dark);
}

.notice-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 14px 22px 0;
  padding: 9px 12px;
  border: 1px solid #dbe9ed;
  background: #f3f8f9;
  color: var(--accent-dark);
  font-size: 12px;
}

.notice-bar button {
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
  font-size: 18px;
  line-height: 1;
}

.table-scroll {
  overflow-x: auto;
}

.records-table {
  width: 100%;
  min-width: 1160px;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: 13px;
}

.records-table th {
  height: 43px;
  padding: 0 11px;
  border-bottom: 1px solid var(--line);
  background: #fafbfc;
  color: #87929d;
  font-size: 11px;
  font-weight: 600;
  text-align: left;
  white-space: nowrap;
}

.records-table td {
  height: 70px;
  padding: 10px 11px;
  border-bottom: 1px solid var(--soft-line);
  color: #4e5b67;
  vertical-align: middle;
}

.records-table tbody tr {
  transition: background 0.15s;
}

.records-table tbody tr:not(.skeleton-row):hover {
  background: #fbfcfd;
}

.records-table th:is([data-layout-column-index="2"], :not([data-layout-column-index]):nth-child(2)),
.records-table td:is([data-layout-column-index="2"], :not([data-layout-column-index]):nth-child(2)) {
  width: 145px;
}

.records-table th:is([data-layout-column-index="3"], :not([data-layout-column-index]):nth-child(3)),
.records-table td:is([data-layout-column-index="3"], :not([data-layout-column-index]):nth-child(3)) {
  width: 100px;
}

.records-table th:is([data-layout-column-index="4"], :not([data-layout-column-index]):nth-child(4)),
.records-table td:is([data-layout-column-index="4"], :not([data-layout-column-index]):nth-child(4)) {
  width: 150px;
}

.records-table th:is([data-layout-column-index="5"], :not([data-layout-column-index]):nth-child(5)),
.records-table td:is([data-layout-column-index="5"], :not([data-layout-column-index]):nth-child(5)) {
  width: 180px;
}

.records-table th:is([data-layout-column-index="6"], :not([data-layout-column-index]):nth-child(6)),
.records-table td:is([data-layout-column-index="6"], :not([data-layout-column-index]):nth-child(6)) {
  width: 132px;
}

.records-table th:is([data-layout-column-index="7"], :not([data-layout-column-index]):nth-child(7)),
.records-table td:is([data-layout-column-index="7"], :not([data-layout-column-index]):nth-child(7)) {
  width: 112px;
}

.records-table th:is([data-layout-column-index="8"], :not([data-layout-column-index]):nth-child(8)),
.records-table td:is([data-layout-column-index="8"], :not([data-layout-column-index]):nth-child(8)) {
  width: 105px;
}

.records-table th:is([data-layout-column-index="9"], :not([data-layout-column-index]):nth-child(9)),
.records-table td:is([data-layout-column-index="9"], :not([data-layout-column-index]):nth-child(9)) {
  width: 103px;
}

.records-table th:is([data-layout-column-index="10"], :not([data-layout-column-index]):nth-child(10)),
.records-table td:is([data-layout-column-index="10"], :not([data-layout-column-index]):nth-child(10)) {
  width: 155px;
}

.records-table th:is([data-layout-column-index="11"], :not([data-layout-column-index]):nth-child(11)),
.records-table td:is([data-layout-column-index="11"], :not([data-layout-column-index]):nth-child(11)) {
  width: 92px;
}

.document-link {
  padding: 0;
  background: transparent;
  color: var(--accent-dark);
  font-weight: 650;
  text-align: left;
}

.document-link:hover {
  text-decoration: underline;
}

.primary-cell {
  overflow: hidden;
  color: #34414d;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.secondary-cell {
  margin-top: 4px;
  overflow: hidden;
  color: #96a0a9;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.item-summary {
  font-weight: 500;
}

.date-cell {
  color: #677581;
  white-space: nowrap;
}

.quantity-cell {
  display: flex;
  align-items: baseline;
  gap: 4px;
  color: #3f4d59;
}

.quantity-cell strong {
  font-size: 14px;
}

.quantity-cell span {
  color: #99a3ad;
  font-size: 11px;
}

.progress-cell {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 7px;
}

.progress-track {
  width: 54px;
  height: 4px;
  overflow: hidden;
  border-radius: 3px;
  background: #e8edf0;
}

.progress-track i {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--green);
}

.progress-cell small {
  color: #7d8993;
  font-size: 10px;
}

.detail-item-progress {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
}

.detail-item-progress .progress-track {
  width: 36px;
  flex: 0 1 36px;
}

.detail-item-progress .progress-track i {
  background: #0f9f78;
}

.detail-item-progress small {
  min-width: 26px;
  color: #7d8993;
  font-size: 10px;
  text-align: right;
  white-space: nowrap;
}

.detail-progress-total {
  text-align: center !important;
}

.amount-cell {
  color: #34414d !important;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.status-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #66737e;
  font-size: 12px;
  white-space: nowrap;
}

.status-tag i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: currentColor;
}

.status-pending {
  color: var(--amber);
}

.status-confirmed {
  color: #4d7891;
}

.status-processing {
  color: #996f28;
}

.status-completed {
  color: var(--green);
}

.status-rejected {
  color: var(--red);
}

.remark-cell {
  overflow: hidden;
  color: #8c98a2 !important;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.empty-cell {
  height: 310px !important;
  padding: 0 !important;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  height: 310px;
  color: #8b97a1;
}

.empty-state strong {
  color: #596672;
  font-size: 14px;
}

.empty-state span {
  font-size: 12px;
}

.empty-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 48px;
  height: 48px;
  margin-bottom: 5px;
  border-radius: 50%;
  background: #f2f5f6;
}

.empty-icon svg {
  width: 22px;
  height: 22px;
  fill: none;
  stroke: #9aa6ae;
  stroke-width: 1.5;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.table-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 64px;
  padding: 0 22px;
  color: #8a96a0;
  font-size: 12px;
}

.selection-summary strong {
  color: var(--accent-dark);
}

.selection-summary button {
  margin-left: 8px;
  padding: 0;
  background: transparent;
  color: var(--accent);
  font-size: 12px;
}

.pagination {
  display: flex;
  align-items: center;
  gap: 4px;
}

.pagination > span {
  margin-right: 8px;
}

.pagination button {
  min-width: 28px;
  height: 28px;
  padding: 0 7px;
  border-radius: 4px;
  background: transparent;
  color: #7a8791;
  font-size: 12px;
}

.pagination button:hover:not(:disabled),
.pagination button.active {
  background: #eaf2f4;
  color: var(--accent-dark);
}

.pagination button:disabled {
  cursor: not-allowed;
  opacity: 0.4;
}

.skeleton-row td span {
  display: block;
  width: 70%;
  height: 12px;
  border-radius: 3px;
  background: linear-gradient(90deg, #f0f3f5 25%, #f7f8f9 50%, #f0f3f5 75%);
  background-size: 200% 100%;
  animation: skeleton 1.2s infinite;
}

.detail-modal-layer {
  position: fixed;
  z-index: 1000;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
  background: rgba(21, 31, 40, 0.46);
}

.detail-modal {
  display: flex;
  flex-direction: column;
  width: min(1120px, 100%);
  max-height: min(860px, calc(100vh - 48px));
  overflow: hidden;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 24px 70px rgba(22, 39, 53, 0.2);
}

.detail-modal-header {
  position: relative;
  display: flex;
  justify-content: space-between;
  gap: 20px;
  padding: 24px 28px 19px;
  border-bottom: 1px solid var(--line);
}

.detail-modal-header h2 {
  margin: 6px 0 4px;
  color: #1a2732;
  font-size: 21px;
}

.modal-document-no {
  display: block;
  width: fit-content;
  padding: 0;
  color: var(--accent-dark);
  cursor: default;
  font-size: 12px;
}

.modal-close {
  position: absolute;
  top: 14px;
  right: 20px;
  display: inline-flex;
  align-self: flex-start;
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  align-items: center;
  justify-content: center;
  background: transparent;
  border: 1px solid #d7e0e8;
  border-radius: 5px;
  color: #536176;
  cursor: pointer;
}

.modal-close svg {
  display: block;
  width: 18px;
  height: 18px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-width: 1.8;
}

.modal-close:hover {
  color: #273245;
  background: #f0f3f6;
}

.detail-modal-body {
  overflow-y: auto;
  padding: 22px 28px 30px;
}

.detail-overview {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 18px;
  padding: 16px 18px;
  border: 1px solid #e4ecef;
  background: #f8fbfb;
}

.detail-overview > div {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.detail-label,
.meta-grid span {
  color: #8b98a2;
  font-size: 11px;
}

.detail-overview strong {
  color: #35434f;
  font-size: 14px;
}

.overview-amount {
  color: var(--accent-dark) !important;
  font-size: 17px !important;
}

.status-tag.large {
  font-size: 13px;
}

.detail-section {
  margin-top: 25px;
}

.section-heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 15px;
  margin-bottom: 12px;
}

.section-heading h3 {
  margin: 0;
  color: #34424e;
  font-size: 14px;
}

.section-heading span {
  color: #8c98a2;
  font-size: 11px;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
  padding-bottom: 4px;
}

.meta-grid div {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.meta-grid strong {
  overflow: hidden;
  color: #465561;
  font-size: 13px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-items-scroll {
  overflow-x: auto;
  border: 1px solid var(--line);
}

.detail-items-table {
  width: 100%;
  min-width: 820px;
  border-collapse: collapse;
  table-layout: fixed;
  font-size: 12px;
}

.records-table.resizable-columns-table :is(th, td):not(.checkbox-column, .table-action-column),
.detail-items-table.resizable-columns-table th,
.detail-items-table.resizable-columns-table td {
  overflow: hidden;
  text-overflow: ellipsis;
}

.detail-items-table.resizable-columns-table th {
  white-space: nowrap;
}

.detail-items-table th {
  height: 38px;
  padding: 0 10px;
  background: #fafbfc;
  color: #89959f;
  font-size: 11px;
  font-weight: 600;
  text-align: left;
}

.detail-items-table td {
  height: 43px;
  padding: 0 10px;
  border-top: 1px solid var(--soft-line);
  color: #53616c;
  white-space: nowrap;
}

.remark-section p {
  margin: 0;
  padding: 12px 14px;
  background: #fafbfc;
  color: #65727d;
  font-size: 12px;
  line-height: 1.7;
}

.detail-modal-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 15px;
  padding: 15px 28px;
  border-top: 1px solid var(--line);
}

.footer-actions {
  display: flex;
  gap: 8px;
}

.detail-modal-enter-active,
.detail-modal-leave-active {
  transition: opacity 0.2s ease;
}

.detail-modal-enter-active .detail-modal,
.detail-modal-leave-active .detail-modal {
  transition: transform 0.2s ease;
}

.detail-modal-enter-from,
.detail-modal-leave-to {
  opacity: 0;
}

.detail-modal-enter-from .detail-modal,
.detail-modal-leave-to .detail-modal {
  transform: translateY(12px);
}

@keyframes skeleton {
  to {
    background-position: -200% 0;
  }
}

@media (max-width: 760px) {
  .purchase-list-page {
    padding: 14px 12px 24px;
  }

  .table-footer {
    align-items: flex-start;
    flex-direction: column;
    padding: 12px 16px 16px;
  }

  .detail-modal-layer {
    align-items: flex-end;
    padding: 0;
  }

  .detail-modal {
    max-height: 92vh;
    border-radius: 8px 8px 0 0;
  }

  .detail-modal-header,
  .detail-modal-body,
  .detail-modal-footer {
    padding-right: 18px;
    padding-left: 18px;
  }

  .detail-overview,
  .meta-grid {
    grid-template-columns: 1fr 1fr;
  }
}

/* 采购列表统一使用后台紧凑型列表规范 */
.purchase-list-page {
  --accent: #0f9f78;
  --accent-rgb: 15, 159, 120;
  --accent-dark: #08745a;
  --accent-soft: #e9f8f3;
  --accent-border: #a9e5d2;
  --page-bg: #f4f7f8;
  --panel-bg: #ffffff;
  --border: #e2e8f0;
  --border-strong: #cbd5e1;
  --text: #172033;
  --text-secondary: #596579;
  --text-muted: #8a96a8;
  min-width: 0;
  min-height: calc(100vh - 100px);
  padding: 18px 20px 28px;
  color: var(--text);
  background: var(--page-bg);
  font-size: 14px;
}

.purchase-list-page *,
.purchase-list-page *::before,
.purchase-list-page *::after {
  box-sizing: border-box;
}

.purchase-list-page button:focus-visible,
.purchase-list-page input:focus-visible,
.purchase-list-page select:focus-visible,
.purchase-list-page .record-row:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.purchase-list-page svg {
  stroke-linecap: round;
  stroke-linejoin: round;
}

.records-panel {
  border: 1px solid var(--border);
  border-radius: 7px;
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.035);
}

.button {
  height: 38px;
  min-height: 38px;
  padding: 0 15px;
  border: 1px solid transparent;
  border-radius: 5px;
  font-size: 13px;
  font-weight: 600;
  transition: background 0.18s ease, border-color 0.18s ease, color 0.18s ease, box-shadow 0.18s ease;
}

.button-primary {
  color: #fff;
  background: var(--accent);
  border-color: var(--accent);
  box-shadow: 0 2px 5px rgba(var(--accent-rgb), 0.18);
}

.button-primary:hover {
  background: var(--accent-dark);
  border-color: var(--accent-dark);
}

.button-ghost,
.button-secondary,
.button-export {
  color: #445066;
  background: #fff;
  border: 1px solid var(--border-strong);
}

.button-ghost:hover,
.button-secondary:hover,
.button-export:hover {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.button-danger {
  color: #b4232f;
  background: #fff;
  border-color: #efc4c8;
}

.button-danger:hover:not(:disabled) {
  background: #fff1f2;
}

.button:disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.records-panel {
  margin-top: 14px;
  overflow: hidden;
  background: var(--panel-bg);
}

.count-badge {
  display: inline-flex;
  min-width: 20px;
  height: 20px;
  align-items: center;
  justify-content: center;
  padding: 0 6px;
  color: var(--text-secondary);
  background: rgba(0, 0, 0, 0.06);
  border-radius: 10px;
  font-size: 11px;
  font-weight: 700;
  line-height: 1;
}

.selection-count {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-left: auto;
  padding: 0 4px;
  color: var(--text-secondary);
  font-size: 13px;
  white-space: nowrap;
}

.selection-count strong {
  color: var(--accent-dark);
  font-size: 15px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.icon-button {
  width: 36px;
  height: 36px;
  padding: 0;
  color: #667085;
  background: #fff;
  border: 1px solid var(--border-strong);
  border-radius: 5px;
}

.icon-button:hover {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.page-notice {
  position: fixed;
  top: 24px;
  left: 50%;
  z-index: 3000;
  display: flex;
  min-height: 44px;
  max-width: min(520px, calc(100vw - 32px));
  align-items: center;
  gap: 9px;
  padding: 10px 12px 10px 16px;
  color: var(--text);
  background: #fff;
  border: 1px solid #dfe5ec;
  border-radius: 6px;
  box-shadow: 0 10px 30px rgba(15, 23, 42, 0.16);
  transform: translateX(-50%);
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
}

.page-notice svg {
  width: 19px;
  height: 19px;
  flex: 0 0 19px;
  color: var(--accent);
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
}

.page-notice button {
  width: 24px;
  height: 24px;
  margin-left: 2px;
  color: var(--text-muted);
  background: transparent;
  border: 0;
  cursor: pointer;
  font-size: 20px;
  line-height: 1;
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

.records-table {
  min-width: 1320px;
}

.records-table th {
  height: 45px;
  padding: 0 12px;
  color: #566176;
  background: #f8fafc;
  border-bottom: 1px solid var(--border);
  font-size: 12px;
  font-weight: 650;
}

.records-table td {
  height: 57px;
  padding: 9px 12px;
  color: #344054;
  border-bottom: 1px solid #edf1f5;
}

.records-table tbody tr:last-child td {
  border-bottom: 0;
}

.records-table th:is([data-layout-column-index="2"], :not([data-layout-column-index]):nth-child(2)),
.records-table td:is([data-layout-column-index="2"], :not([data-layout-column-index]):nth-child(2)) {
  width: 140px;
}

.records-table th:is([data-layout-column-index="3"], :not([data-layout-column-index]):nth-child(3)),
.records-table td:is([data-layout-column-index="3"], :not([data-layout-column-index]):nth-child(3)) {
  width: 110px;
}

.records-table th:is([data-layout-column-index="4"], :not([data-layout-column-index]):nth-child(4)),
.records-table td:is([data-layout-column-index="4"], :not([data-layout-column-index]):nth-child(4)) {
  width: 150px;
}

.records-table th:is([data-layout-column-index="5"], :not([data-layout-column-index]):nth-child(5)),
.records-table td:is([data-layout-column-index="5"], :not([data-layout-column-index]):nth-child(5)) {
  width: 170px;
}

.records-table th:is([data-layout-column-index="6"], :not([data-layout-column-index]):nth-child(6)),
.records-table td:is([data-layout-column-index="6"], :not([data-layout-column-index]):nth-child(6)) {
  width: 110px;
  text-align: right;
}

.records-table th:is([data-layout-column-index="7"], :not([data-layout-column-index]):nth-child(7)),
.records-table td:is([data-layout-column-index="7"], :not([data-layout-column-index]):nth-child(7)) {
  width: 120px;
}

.records-table th:is([data-layout-column-index="8"], :not([data-layout-column-index]):nth-child(8)),
.records-table td:is([data-layout-column-index="8"], :not([data-layout-column-index]):nth-child(8)) {
  width: 110px;
  text-align: right;
}

.records-table th:is([data-layout-column-index="9"], :not([data-layout-column-index]):nth-child(9)),
.records-table td:is([data-layout-column-index="9"], :not([data-layout-column-index]):nth-child(9)) {
  width: 110px;
}

.records-table th:is([data-layout-column-index="10"], :not([data-layout-column-index]):nth-child(10)),
.records-table td:is([data-layout-column-index="10"], :not([data-layout-column-index]):nth-child(10)) {
  width: 140px;
}

.records-table th:is([data-layout-column-index="11"], :not([data-layout-column-index]):nth-child(11)),
.records-table td:is([data-layout-column-index="11"], :not([data-layout-column-index]):nth-child(11)) {
  width: 100px;
  text-align: center !important;
}

.records-table .checkbox-column input {
  display: block;
  width: 18px;
  height: 18px;
  margin: 0 auto;
  accent-color: var(--accent);
  cursor: pointer;
}

.records-table .checkbox-column input:disabled {
  cursor: not-allowed;
}

.record-row {
  cursor: pointer;
  transition: background 0.15s ease;
}

.record-row:hover {
  background: rgba(var(--accent-rgb), 0.18) !important;
}

.record-row.selected {
  background: rgba(var(--accent-rgb), 0.12) !important;
}

.record-row.selected:hover {
  background: rgba(var(--accent-rgb), 0.18) !important;
}

.document-link {
  display: inline-flex;
  max-width: 100%;
  align-items: center;
  gap: 4px;
  padding: 3px 0;
  color: var(--accent-dark);
  font-weight: 700;
}

.document-link::after {
  content: '›';
  color: var(--accent);
  font-size: 16px;
  line-height: 1;
}

.primary-cell {
  color: #283548;
  font-size: 13px;
  font-weight: 650;
}

.summary-with-count {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  min-width: 0;
}

.summary-name {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.summary-pill {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  padding: 4px 7px;
  color: #536a83;
  background: #f1f4f7;
  border-radius: 3px;
  font-size: 12px;
  font-weight: 650;
  line-height: 1.3;
  white-space: nowrap;
}

.item-summary-count {
  max-width: 100%;
}

.secondary-cell {
  color: var(--text-muted);
  font-size: 11px;
}

.document-type-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 26px;
  padding: 3px 7px;
  box-sizing: border-box;
  border: 1px solid;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.3;
  white-space: nowrap;
}

.document-type-tag svg {
  flex-shrink: 0;
}

.document-type-tag.type-application {
  color: #2457a6;
  background: #eff5ff;
  border-color: #cadbf5;
}

.document-type-tag.type-inbound {
  color: #15734d;
  background: #edf9f0;
  border-color: #bce2c9;
}

.document-type-tag.type-order {
  color: #086a77;
  background: #eaf7f7;
  border-color: #b9dfe2;
}

.document-type-tag.type-return {
  color: #b4233d;
  background: #fff1f3;
  border-color: #f2c7d0;
}

.date-cell,
.remark-cell,
.secondary-cell {
  color: var(--text-secondary);
}

.quantity-cell {
  justify-content: flex-end;
  font-variant-numeric: tabular-nums;
}

.amount-cell {
  color: #182230 !important;
  font-weight: 750;
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.status-tag {
  min-height: 25px;
  padding: 3px 9px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 650;
}

.status-pending {
  color: #a4510b;
  background: #fff3df;
  border-color: #f3c887;
}

.status-unaudited {
  color: #b4232f;
  background: #fff1f2;
  border-color: #f3bec4;
}

.status-confirmed {
  color: #16647a;
  background: #e7f5f8;
  border-color: #a9dce5;
}

.status-processing {
  color: #1d4ed8;
  background: #dbeafe;
  border-color: #93c5fd;
}

.status-completed {
  color: #13734f;
  background: #eaf8f1;
  border-color: #a7e2c9;
}

.status-rejected {
  color: #b4232f;
  background: #f1f2f4;
  border-color: #d8dce2;
}

.table-row-actions {
  align-items: center;
}

.table-action-button.primary-row-action {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 4px;
  padding: 0 7px;
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
  font-family: inherit;
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}

.table-action-button.primary-row-action:hover:not(:disabled) {
  color: #fff;
  background: var(--accent-dark);
  border-color: var(--accent-dark);
}

.is-inbound .records-table {
  width: 100%;
  min-width: 1620px !important;
  table-layout: fixed;
}

.is-inbound .records-table th {
  width: auto;
  height: 42px;
  text-align: left !important;
}

.is-inbound .records-table td {
  width: auto;
  height: 54px;
  text-align: left !important;
}

.is-inbound .records-table .quantity-cell {
  justify-content: flex-start;
}

.is-inbound .records-table .progress-column {
  text-align: left;
}

.is-inbound .records-table .progress-cell {
  justify-content: flex-start;
}

.is-inbound .detail-overview { grid-template-columns: repeat(5, minmax(0, 1fr)); }
.is-inbound .detail-overview.independent-overview { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.is-inbound .inbound-detail-overview > div:last-child {
  width: max-content;
  align-items: flex-start;
  justify-self: start;
}
.is-inbound .inbound-detail-overview .status-tag {
  align-self: flex-start;
  flex: 0 0 auto;
  width: max-content;
  max-width: max-content;
  white-space: nowrap;
}

.is-inbound .quantity-cell {
  gap: 3px;
  white-space: normal;
  overflow-wrap: anywhere;
}

.receipt-summary {
  display: flex;
  width: 100%;
  max-width: 210px;
  flex-direction: column;
  gap: 6px;
  font-variant-numeric: tabular-nums;
}

.is-inbound .records-table td.receipt-progress-column {
  height: 68px;
}

.receipt-summary-line {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.receipt-quantities {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 3px 8px;
}

.receipt-quantity-pair {
  display: inline-flex;
  align-items: baseline;
  gap: 3px;
  white-space: nowrap;
}

.receipt-quantity-pair strong {
  color: #18314f;
  font-size: 14px;
  font-weight: 700;
}

.receipt-expected,
.receipt-caption,
.receipt-status-cell .secondary-cell {
  color: #8d9cb3;
  font-size: 12px;
  font-weight: 400;
}

.receipt-caption {
  line-height: 1.3;
}

.receipt-indicator,
.receipt-percent {
  flex: 0 0 auto;
  color: #3574d4;
  font-size: 11px;
  font-weight: 400;
  line-height: 16px;
  white-space: nowrap;
}

.receipt-indicator {
  padding: 0 4px;
  border-radius: 3px;
}

.receipt-indicator.is-waiting {
  color: #2563eb;
  background: #eff6ff;
}

.receipt-indicator.is-over {
  color: #00866a;
  background: #d5f1e7;
}

.receipt-progress {
  display: flex;
  color: #3b82f6;
}

.receipt-progress.complete {
  color: #0f9f78;
}

.receipt-progress .progress-track {
  flex: 1 1 auto;
  min-width: 20px;
  height: 4px;
  background: #e0e7f0;
}

.receipt-progress .progress-track i {
  background: currentColor;
}

.status-tag.receipt-status-tag {
  min-height: 22px;
  gap: 5px;
  padding: 2px 9px;
  color: #94a3b8;
  background: #f1f4f8;
  border: 0;
  font-weight: 500;
  line-height: 18px;
}

.receipt-status-tag i {
  width: 5px;
  height: 5px;
}

.status-tag.receipt-status-progress {
  color: #2563eb;
  background: #eff6ff;
}

.status-tag.receipt-status-warning {
  color: #a95b08;
  background: #fef3c7;
}

.status-tag.receipt-status-success {
  color: #00866a;
  background: #d5f1e7;
}

.status-tag.receipt-status-attention {
  color: #e64464;
  background: #fcecf0;
}

.is-inbound .quantity-cell span {
  white-space: nowrap;
}

.is-inbound .progress-column {
  text-align: center;
}

.is-inbound .progress-cell {
  justify-content: center;
  margin-top: 0;
}

.empty-cell {
  height: 290px !important;
  color: var(--text-muted) !important;
}

.empty-state {
  height: 290px;
}

.empty-icon {
  background: #f1f4f7;
}

.table-footer {
  min-height: 58px;
  padding: 10px 16px;
  color: var(--text-secondary);
  background: #fff;
  border-top: 1px solid var(--border);
}

.selection-summary strong {
  color: var(--text);
}

.pagination {
  gap: 8px;
}

.pagination button {
  min-width: 31px;
  height: 31px;
  color: #526074;
  background: #fff;
  border: 1px solid var(--border-strong);
  border-radius: 4px;
}

.pagination button:hover:not(:disabled),
.pagination button.active {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent);
}

.pagination button:disabled {
  opacity: 0.4;
}

.detail-modal-layer {
  --accent: #0f9f78;
  --accent-rgb: 15, 159, 120;
  --accent-dark: #08745a;
  --accent-soft: #e9f8f3;
  --accent-border: #a9e5d2;
  --panel-bg: #fff;
  --border: #dfe5ec;
  --border-strong: #cbd5e1;
  --text: #172033;
  --text-secondary: #596579;
  --text-muted: #8a96a8;
  z-index: 2147482000;
  padding: 16px;
  background: rgba(15, 23, 42, 0.42);
  backdrop-filter: blur(1px);
}

.detail-modal-layer,
.detail-modal-layer *,
.detail-modal-layer *::before,
.detail-modal-layer *::after {
  box-sizing: border-box;
}

.detail-modal {
  width: min(1200px, calc(100vw - 32px));
  max-height: min(880px, calc(100vh - 48px));
  color: var(--text);
  background: #f4f7f9;
  border: 1px solid var(--border);
  border-radius: 7px;
  box-shadow: 0 24px 70px rgba(15, 23, 42, 0.24);
}

.detail-modal-header {
  min-height: 78px;
  padding: 14px 20px;
  background: #fff;
  border-bottom: 1px solid var(--border);
}

.detail-modal-title-wrap {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 12px;
}

.detail-modal-mark {
  display: inline-flex;
  width: 40px;
  height: 40px;
  flex: 0 0 40px;
  align-items: center;
  justify-content: center;
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-radius: 7px;
}

.detail-modal-mark svg {
  width: 21px;
  height: 21px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
}

.detail-modal-header h2 {
  margin: 3px 0 0;
  color: var(--text);
  font-size: 18px;
  letter-spacing: 0;
}

.modal-kicker {
  color: #758195;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.06em;
}

.modal-document-no {
  padding: 0;
  color: var(--accent-dark);
  font-size: 12px;
  font-weight: 600;
}

.detail-modal-body {
  padding: 18px;
  background: #f4f7f9;
}

.detail-tabs { display: flex; flex: none; gap: 20px; padding: 0 20px; background: #fff; border-bottom: 1px solid #dfe5ec; }
.detail-tabs button { padding: 13px 0; border: 0; border-bottom: 2px solid transparent; background: transparent; color: #64748b; font: inherit; font-size: 14px; cursor: pointer; }
.detail-tabs button[aria-selected="true"] { border-bottom-color: #168368; color: #116951; font-weight: 600; }
.detail-tabs button:focus-visible { outline: 2px solid #168368; outline-offset: -2px; }
.detail-modal-body.invoice-detail-body { background: #fff; }

.detail-overview,
.detail-section {
  background: #fff;
  border: 1px solid #dfe5ec;
  border-radius: 7px;
}

.detail-overview {
  padding: 17px;
}

.detail-section {
  margin-top: 15px;
  overflow: hidden;
}

.section-heading {
  min-height: 53px;
  align-items: center;
  padding: 11px 15px;
  border-bottom: 1px solid #e5eaf0;
}

.section-heading h3 {
  color: #263348;
  font-size: 14px;
}

.section-heading span {
  color: #8a96a8;
}

.meta-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px 22px;
  margin: 0;
  padding: 18px 16px;
}

.meta-grid span,
.detail-label {
  color: #8a96a8;
  font-size: 11px;
}

.meta-grid strong,
.detail-overview strong {
  color: #283548;
  font-size: 13px;
}

.overview-amount {
  color: var(--accent-dark) !important;
  font-size: 16px !important;
}

.detail-items-scroll {
  border: 0;
}

.detail-items-table {
  min-width: 820px;
}

.inbound-items-table {
  width: 100%;
  min-width: 1160px;
  table-layout: fixed;
}

.is-inbound .detail-items-table.inbound-items-table th,
.is-inbound .detail-items-table.inbound-items-table td {
  text-align: left;
  font-variant-numeric: tabular-nums;
}

.inbound-items-table .item-remark-cell {
  overflow: hidden;
  text-overflow: ellipsis;
}

.detail-items-table th {
  height: 40px;
  padding: 0 12px;
  color: #566176;
  background: #f8fafc;
  border-bottom: 1px solid #e5eaf0;
  font-size: 12px;
}

.detail-items-table td {
  height: 43px;
  padding: 0 12px;
  border-top: 1px solid #edf1f5;
}

.detail-items-table tfoot td {
  height: 45px;
  background: #f8fafc;
  border-top: 1px solid #dfe5ec;
  color: #283548;
  font-weight: 650;
}

.detail-items-table tfoot .detail-total-label,
.detail-items-table tfoot td:is([data-layout-column-index="3"], :not([data-layout-column-index]):nth-child(3)) {
  text-align: left;
}

.batch-items-table {
  width: 100%;
  min-width: 940px;
  table-layout: fixed;
}

.batch-items-table th,
.batch-items-table td {
  overflow: hidden;
  padding-right: 7px;
  padding-left: 7px;
  text-overflow: ellipsis;
}

.batch-items-table tbody td {
  border-top: 0;
  border-bottom: 1px solid #edf1f5;
  vertical-align: middle;
}

.detail-items-table.batch-items-table thead th,
.detail-items-table.batch-items-table tbody td {
  text-align: left;
}

.detail-items-table.batch-items-table tbody td.batch-quantity {
  text-align: right;
}

.batch-items-table .document-link::after {
  content: none;
}

.detail-items-table th:is([data-layout-column-end-index="1"], [data-layout-column-end-index="2"], [data-layout-column-end-index="3"], :not([data-layout-column-index]):nth-last-child(-n + 3)),
.detail-items-table td:is([data-layout-column-end-index="1"], [data-layout-column-end-index="2"], [data-layout-column-end-index="3"], :not([data-layout-column-index]):nth-last-child(-n + 3)) {
  text-align: right;
  font-variant-numeric: tabular-nums;
}

.remark-section p {
  padding: 15px;
  color: #374151;
  line-height: 1.6;
}

.detail-modal-footer {
  min-height: 68px;
  flex-shrink: 0;
  padding: 13px 18px;
  background: #fff;
  border-top: 1px solid var(--border);
}

.detail-modal-footer .footer-actions {
  min-width: 0;
  max-width: 100%;
  flex-wrap: wrap;
  justify-content: flex-end;
  margin-left: auto;
}

.is-orders {
  background: #fff;
}

.is-orders .detail-modal-header {
  min-height: 64px;
  flex-shrink: 0;
  padding: 10px 16px;
}

.is-orders .detail-modal-title-wrap {
  gap: 10px;
  padding-right: 38px;
}

.is-orders .detail-modal-title-wrap > div {
  min-width: 0;
}

.is-orders .detail-modal-mark {
  width: 34px;
  height: 34px;
  flex-basis: 34px;
  border-radius: 5px;
}

.is-orders .detail-title-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 10px;
}

.is-orders .detail-modal-header h2 {
  margin: 0;
  font-size: 16px;
}

.is-orders .detail-title-line .status-tag {
  flex: none;
  width: auto;
  font-size: 12px;
}

.is-orders .modal-document-no {
  margin-top: 3px;
  overflow-wrap: anywhere;
}

.is-orders .modal-close {
  top: 10px;
  right: 16px;
}

.is-orders .detail-tabs {
  gap: 18px;
  padding: 0 16px;
}

.is-orders .detail-tabs button {
  padding: 9px 0;
  font-size: 13px;
}

.is-orders .detail-modal-body {
  flex: 1 1 auto;
  min-height: 0;
  padding: 12px 16px;
  background: #fff;
}

.order-meta-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px 16px;
  margin: 0;
}

.order-meta-grid > div,
.order-adjustments > div {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}

.order-meta-grid dt,
.order-adjustments dt,
.order-finance-label {
  color: #718096;
  font-size: 12px;
  line-height: 1.6;
}

.order-meta-grid dd,
.order-adjustments dd {
  margin: 0;
  color: #283548;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.is-orders .detail-section {
  margin-top: 12px;
  border: 0;
  border-radius: 0;
}

.is-orders .detail-section.order-settlement {
  padding: 10px 0;
  border-top: 1px solid var(--border);
  border-bottom: 1px solid var(--border);
}

.order-settlement-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px 18px;
}

.order-finance-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.order-finance-item > strong {
  color: #283548;
  font-size: 14px;
  font-weight: 650;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.order-finance-item > .order-gross-amount {
  color: var(--accent-dark);
  font-size: 16px;
}

.order-finance-breakdown {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 10px;
  color: #596579;
  font-size: 12px;
  line-height: 1.5;
}

.order-finance-breakdown span {
  max-width: 100%;
  overflow-wrap: anywhere;
}

.order-adjustments {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 24px;
  margin: 10px 0 0;
  padding-top: 8px;
  border-top: 1px dashed var(--border);
}

.is-orders .section-heading {
  min-height: 36px;
  margin: 0;
  padding: 7px 0;
  gap: 8px 16px;
  flex-wrap: wrap;
}

.is-orders .section-heading h3 {
  font-size: 13px;
}

.is-orders .section-heading > span {
  font-size: 12px;
  overflow-wrap: anywhere;
}

.is-orders .detail-items-table th,
.is-orders .detail-items-table td,
.is-orders .detail-items-table tfoot td {
  height: 36px;
  padding-right: 8px;
  padding-left: 8px;
}

.is-orders .remark-section {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr);
  align-items: baseline;
  gap: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--border);
}

.is-orders .remark-section .section-heading {
  min-height: 0;
  padding: 0;
  border: 0;
}

.is-orders .remark-section p {
  padding: 0;
  background: transparent;
  font-size: 13px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.is-orders .detail-modal-footer {
  min-height: 54px;
  padding: 9px 16px;
  gap: 8px 16px;
}

.is-orders .detail-modal-footer .button {
  height: 34px;
  min-height: 34px;
  padding: 0 12px;
}

.is-return .return-summary {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 9px 14px;
  color: var(--text-secondary);
  background: #fbfcfd;
  border-bottom: 1px solid var(--border);
  font-size: 12px;
}

.is-return .return-summary span {
  display: inline-flex;
  align-items: baseline;
  gap: 8px;
}

.is-return .return-summary strong {
  color: var(--accent-dark);
  font-size: 15px;
  font-variant-numeric: tabular-nums;
}

.is-return .return-error {
  display: flex;
  margin: 14px 16px 0;
}

.is-return .return-records-table {
  width: 100%;
  min-width: 1240px !important;
  table-layout: fixed;
}

.is-return .return-records-table th,
.is-return .return-records-table td {
  padding-right: 8px;
  padding-left: 8px;
}

.is-return .return-records-table th:is([data-layout-column-index="1"], :not([data-layout-column-index]):nth-child(1)),
.is-return .return-records-table td:is([data-layout-column-index="1"], :not([data-layout-column-index]):nth-child(1)) {
  width: 9%;
}

.is-return .return-records-table th:is([data-layout-column-index="2"], :not([data-layout-column-index]):nth-child(2)),
.is-return .return-records-table td:is([data-layout-column-index="2"], :not([data-layout-column-index]):nth-child(2)) {
  width: 10%;
}

.is-return .return-records-table th:is([data-layout-column-index="3"], :not([data-layout-column-index]):nth-child(3)),
.is-return .return-records-table td:is([data-layout-column-index="3"], :not([data-layout-column-index]):nth-child(3)) {
  width: 14%;
}

.is-return .return-records-table th:is([data-layout-column-index="4"], :not([data-layout-column-index]):nth-child(4)),
.is-return .return-records-table td:is([data-layout-column-index="4"], :not([data-layout-column-index]):nth-child(4)) {
  width: 8%;
}

.is-return .return-records-table th:is([data-layout-column-index="5"], :not([data-layout-column-index]):nth-child(5)),
.is-return .return-records-table td:is([data-layout-column-index="5"], :not([data-layout-column-index]):nth-child(5)) {
  width: 5%;
  text-align: center;
}

.is-return .return-records-table th:is([data-layout-column-index="6"], :not([data-layout-column-index]):nth-child(6)),
.is-return .return-records-table td:is([data-layout-column-index="6"], :not([data-layout-column-index]):nth-child(6)) {
  width: 9%;
  display: table-cell;
  text-align: center;
  white-space: nowrap;
}

.is-return .return-records-table th:is([data-layout-column-index="7"], :not([data-layout-column-index]):nth-child(7)),
.is-return .return-records-table td:is([data-layout-column-index="7"], :not([data-layout-column-index]):nth-child(7)),
.is-return .return-records-table th:is([data-layout-column-index="8"], :not([data-layout-column-index]):nth-child(8)),
.is-return .return-records-table td:is([data-layout-column-index="8"], :not([data-layout-column-index]):nth-child(8)) {
  width: 10%;
  text-align: right;
}

.is-return .return-records-table th:is([data-layout-column-index="9"], :not([data-layout-column-index]):nth-child(9)),
.is-return .return-records-table td:is([data-layout-column-index="9"], :not([data-layout-column-index]):nth-child(9)) {
  width: 7%;
}

.is-return .return-records-table th:is([data-layout-column-index="10"], :not([data-layout-column-index]):nth-child(10)),
.is-return .return-records-table td:is([data-layout-column-index="10"], :not([data-layout-column-index]):nth-child(10)) {
  width: 9%;
}

.is-return .return-records-table .primary-cell {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.records-table .skeleton-row td:last-child {
  position: sticky;
  right: 0;
  z-index: 2;
  background: #fff;
}

.records-table td.table-action-column {
  background-color: var(--panel-bg);
}

.records-table .record-row.selected td.table-action-column {
  background-color: #e2f4ef;
}

.records-table .record-row:hover td.table-action-column {
  background-color: #d4eee7;
}

.purchase-list-page .button {
  padding-right: 10px;
  padding-left: 10px;
}

/* Keep the three purchase tables dense horizontally without changing row height. */
.purchase-list-page .records-table th,
.purchase-list-page .records-table td {
  padding-right: 5px;
  padding-left: 5px;
}

.purchase-list-page:not(.is-inbound):not(.is-return) .records-table {
  min-width: 1480px !important;
}

.purchase-list-page:not(.is-inbound):not(.is-return) .records-table :is(th, td):not(.checkbox-column, .table-action-column) {
  width: auto !important;
  padding-right: 4px;
  padding-left: 4px;
  text-align: left !important;
}

.purchase-list-page .records-table :is(th, td).checkbox-column {
  padding: 0;
  text-align: center !important;
  text-overflow: clip;
  cursor: default;
}

.purchase-list-page .records-table :is(th, td).table-action-column {
  padding-inline: 6px;
  text-align: right !important;
  text-overflow: clip;
  cursor: default;
}

.purchase-list-page:not(.is-inbound):not(.is-return) .records-table .payment-status-cell {
  overflow-wrap: anywhere;
}

.purchase-list-page:not(.is-inbound):not(.is-return) .records-table .quantity-cell {
  justify-content: flex-start;
  overflow-wrap: anywhere;
}

.purchase-list-page:not(.is-inbound):not(.is-return) .records-table .quantity-cell strong {
  font-size: 13px;
}

.purchase-list-page:not(.is-inbound):not(.is-return) .records-table .remark-cell {
  white-space: normal;
  overflow-wrap: anywhere;
}

.purchase-list-page .records-table .document-type-column {
  width: 120px;
  text-align: left !important;
}

@media (max-width: 1000px) {
  .order-meta-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .order-settlement-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 780px) {
  .purchase-list-page {
    padding: 12px 12px 20px;
  }

  .detail-modal-layer {
    align-items: flex-end;
    padding: 0;
  }

  .detail-modal {
    width: 100vw;
    height: 100vh;
    max-height: 100vh;
    border-radius: 0;
  }

  .detail-modal-header,
  .detail-modal-body,
  .detail-modal-footer {
    padding-right: 18px;
    padding-left: 18px;
  }

  .detail-modal-footer {
    flex-wrap: wrap;
  }

  .is-orders .detail-modal-header,
  .is-orders .detail-modal-body,
  .is-orders .detail-modal-footer {
    padding-right: 12px;
    padding-left: 12px;
  }

  .is-orders .modal-close {
    right: 12px;
  }

  .is-orders .detail-tabs {
    padding: 0 12px;
  }

  .order-meta-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px 12px;
  }

  .order-meta-grid > div {
    display: flex;
    flex-direction: column;
    gap: 2px;
  }

  .order-settlement-grid {
    gap: 12px;
  }

  .is-orders .detail-items-table td {
    height: 40px;
  }

  .is-orders .detail-modal-footer > .footer-secondary-action {
    margin-right: auto;
  }

  .is-orders .detail-modal-footer .button {
    height: 38px;
    min-height: 38px;
  }

  .detail-overview,
  .meta-grid {
    grid-template-columns: 1fr 1fr;
  }

.is-inbound .detail-overview, .is-inbound .detail-overview.independent-overview { grid-template-columns: 1fr 1fr; }
.is-inbound .inbound-detail-overview > div:last-child { grid-column: 1 / -1; }

  .page-notice {
    top: 12px;
  }

  .is-return .return-summary {
    flex-wrap: wrap;
    gap: 10px 18px;
  }
}

.purchase-page-toolbar {
  position: relative;
  z-index: 2;
  display: flex;
  min-height: 36px;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px 16px;
  margin-bottom: 14px;
}

.purchase-toolbar-identity,
.purchase-page-heading,
.purchase-page-actions {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 8px;
}

.purchase-page-heading {
  gap: 10px;
}

.purchase-page-heading > span {
  color: var(--text-secondary);
  font-size: 12px;
}

.purchase-page-heading h1 {
  margin: 0;
  color: var(--text);
  font-size: 18px;
  font-weight: 650;
}

.purchase-page-actions {
  justify-content: flex-end;
  flex-wrap: wrap;
}

.purchase-page-actions .button {
  min-height: 34px;
  height: 34px;
  padding: 0 14px;
  border-radius: 8px;
  font-weight: 500;
}

.purchase-list-page .purchase-flow-switch {
  display: flex;
  gap: 3px;
  margin: 0;
  padding: 3px;
  border: 0;
  border-radius: 8px;
  background: #e7edf4;
  box-shadow: none;
}

.purchase-list-page .purchase-flow-switch button {
  display: inline-flex;
  min-height: 30px;
  align-items: center;
  gap: 6px;
  padding: 0 11px;
  background: transparent;
  border: 0;
  border-radius: 6px;
  color: #465b74;
  cursor: pointer;
  font: inherit;
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
}

.purchase-list-page .purchase-flow-switch button.active {
  color: #13243b;
  background: #fff;
  box-shadow: 0 1px 3px rgba(15, 23, 42, .1);
  font-weight: 650;
}

.purchase-list-page .purchase-flow-switch button span {
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  border-radius: 50px;
  background: #dce4ee;
  color: #536983;
  font-size: 10px;
  line-height: 18px;
  text-align: center;
}

.purchase-list-page .purchase-flow-switch button.active span {
  background: var(--accent-soft);
  color: var(--accent-dark);
}

.flow-help-button {
  display: inline-flex;
  width: 32px;
  height: 32px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: #8493a8;
  background: transparent;
  border: 0;
  border-radius: 50%;
  cursor: pointer;
}

.flow-help-button:hover,
.flow-help-button[aria-expanded="true"] {
  color: var(--accent-dark);
  background: var(--accent-soft);
}

.purchase-list-page .purchase-flow-note {
  position: absolute;
  top: calc(100% + 5px);
  left: 0;
  z-index: 5;
  display: block;
  width: min(540px, calc(100vw - 48px));
  margin: 0;
  padding: 12px 14px;
  background: #f7faff;
  border: 1px solid #dbe7f4;
  border-radius: 8px;
  box-shadow: 0 8px 24px rgba(15, 23, 42, .11);
}

.purchase-flow-note strong {
  font-size: 13px;
}

.purchase-flow-note p {
  margin: 4px 0 0;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.55;
}

.purchase-filters-panel {
  overflow: hidden;
  background: #fff;
  border: 1px solid var(--border);
  border-bottom: 0;
  border-radius: 10px 10px 0 0;
}

.purchase-status-row {
  display: flex;
  min-width: 0;
  min-height: 45px;
  align-items: center;
  gap: 12px;
  padding: 0 20px;
  border-top: 1px solid #edf0f4;
}

.purchase-status-tabs {
  display: flex;
  min-width: 0;
  flex: 1 1 auto;
  align-items: stretch;
  gap: 20px;
  overflow-x: auto;
  scrollbar-width: thin;
}

.purchase-list-page .purchase-status-row .slider-tab {
  --status-count-color: #52657e;
  --status-count-background: #f1f4f8;
  position: relative;
  display: inline-flex;
  height: 44px;
  flex: 0 0 auto;
  align-items: center;
  gap: 4px;
  padding: 0 2px;
  color: #516985;
  background: transparent;
  border: 0;
  border-radius: 0;
  cursor: pointer;
  font: inherit;
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
}

.purchase-list-page .purchase-status-row .slider-tab.has-divider {
  margin-left: 16px;
}

.purchase-list-page .purchase-status-row .slider-tab.has-divider::before {
  position: absolute;
  top: 50%;
  left: -19px;
  width: 1px;
  height: 14px;
  background: #e2e8f0;
  transform: translateY(-50%);
  content: "";
}

.purchase-list-page .purchase-status-row .status-tone-progress {
  --status-count-color: #2563eb;
  --status-count-background: #eff6ff;
}

.purchase-list-page .purchase-status-row .status-tone-warning {
  --status-count-color: #a16207;
  --status-count-background: #fef3c7;
}

.purchase-list-page .purchase-status-row .status-tone-attention {
  --status-count-color: #be4563;
  --status-count-background: #fcecf0;
}

.purchase-list-page .purchase-status-row .status-tone-success {
  --status-count-color: #087f68;
  --status-count-background: #d5f1e7;
}

.purchase-list-page .purchase-status-row .slider-tab.is-empty {
  --status-count-color: #a6b1c2;
  --status-count-background: #f5f7fa;
  color: #a6b1c2;
}

.purchase-list-page .purchase-status-row .slider-tab:hover {
  color: #078469;
  background: #f8fbfa;
}

.purchase-list-page .purchase-status-row .slider-tab.active {
  color: #078469;
  background: transparent;
  font-weight: 650;
}

.purchase-list-page .purchase-status-row .slider-tab.active::after {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  height: 2px;
  background: #0a9b77;
  border-radius: 2px 2px 0 0;
  content: "";
}

.purchase-list-page .purchase-status-row .count-badge {
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  color: var(--status-count-color);
  background: var(--status-count-background);
  border-radius: 50px;
  font-size: 11px;
  font-weight: 600;
}

.purchase-search-row {
  display: flex;
  min-width: 0;
  min-height: 66px;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 12px 20px;
}

.store-filter-switch {
  display: flex;
  max-width: min(100%, 320px);
  min-height: 34px;
  flex: 0 1 auto;
  align-items: center;
  gap: 2px;
  padding: 3px;
  overflow-x: auto;
  background: #eff3f7;
  border-radius: 8px;
  scrollbar-width: thin;
}

.store-filter-switch button {
  height: 28px;
  flex: 0 0 auto;
  padding: 0 11px;
  background: transparent;
  border: 0;
  border-radius: 6px;
  color: #516985;
  cursor: pointer;
  font: inherit;
  font-size: 12px;
  white-space: nowrap;
}

.store-filter-switch button:hover,
.store-filter-switch button.active {
  color: var(--accent-dark);
}

.store-filter-switch button.active {
  background: #fff;
  box-shadow: 0 1px 3px rgba(15, 23, 42, .08);
  font-weight: 650;
}

.purchase-list-page .store-filter-switch button:focus-visible,
.purchase-list-page .purchase-status-tabs button:focus-visible {
  outline-offset: -2px;
}

.purchase-filter-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
  margin-left: auto;
}

.purchase-filter-actions .button {
  min-height: 34px;
  height: 34px;
  padding: 0 14px;
  border-radius: 8px;
  box-shadow: none;
  font-size: 12px;
  white-space: nowrap;
}

.compact-keyword,
.compact-date-range {
  display: flex;
  height: 34px;
  min-width: 0;
  align-items: center;
  gap: 8px;
  padding: 0 10px;
  color: #8a9ab1;
  background: #fff;
  border: 1px solid #d8e1ec;
  border-radius: 8px;
}

.compact-keyword {
  flex: 0 1 230px;
}

.compact-keyword > svg {
  width: 15px;
  height: 15px;
  flex: 0 0 auto;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.7;
}

.compact-keyword input {
  width: 100%;
  min-width: 0;
  height: 100%;
  padding: 0;
  color: var(--text);
  background: transparent;
  border: 0;
  outline: 0;
  font: inherit;
  font-size: 12px;
}

.compact-keyword:focus-within,
.compact-date-range:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(var(--accent-rgb), .1);
}

.purchase-list-page .compact-keyword input:focus-visible,
.purchase-list-page .compact-date-range input:focus-visible {
  outline: 0;
}

.compact-keyword input::placeholder {
  color: #98a7bd;
}

.compact-date-range {
  flex: 0 1 270px;
  gap: 6px;
  padding: 0 10px;
}

.compact-date-range input {
  width: 0;
  min-width: 0;
  height: 30px;
  flex: 1 1 0;
  padding: 0;
  color: #344b66;
  background: transparent;
  border: 0;
  outline: 0;
  font: inherit;
  font-size: 12px;
}

.compact-date-range > span {
  color: #9aa9bc;
  font-size: 12px;
}

.more-filters-button {
  display: inline-flex;
  height: 34px;
  flex: 0 0 auto;
  align-items: center;
  gap: 5px;
  padding: 0 8px;
  color: #6e7f96;
  background: transparent;
  border: 0;
  border-radius: 7px;
  cursor: pointer;
  font: inherit;
  font-size: 12px;
}

.more-filters-button:hover,
.more-filters-button[aria-expanded="true"] {
  color: var(--accent-dark);
  background: var(--accent-soft);
}

.more-filters-button > svg {
  transition: transform .18s ease;
}

.more-filters-button > svg.is-expanded {
  transform: rotate(180deg);
}

.purchase-search-result {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
  color: #617791;
  font-size: 12px;
  white-space: nowrap;
}

.purchase-search-result .icon-button {
  width: 30px;
  height: 30px;
  color: #8291a8;
  background: transparent;
  border: 0;
  border-radius: 6px;
}

.purchase-search-result .icon-button:hover:not(:disabled) {
  color: var(--accent-dark);
  background: var(--accent-soft);
}

.purchase-search-result .icon-button:disabled {
  cursor: wait;
  opacity: .5;
}

.purchase-advanced-filters {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 12px;
  padding: 13px 16px;
  background: #fbfcfd;
  border-top: 1px solid #edf0f4;
}

.advanced-filter-field {
  display: grid;
  min-width: 170px;
  gap: 5px;
  color: var(--text-secondary);
  font-size: 11px;
}

.advanced-filter-field select {
  height: 34px;
  min-width: 180px;
  padding: 0 9px;
  color: var(--text);
  background: #fff;
  border: 1px solid var(--border-strong);
  border-radius: 7px;
  font: inherit;
  font-size: 12px;
}

.reset-filters-button {
  height: 34px;
  flex: 0 0 auto;
  padding: 0 8px;
  color: #516985;
  background: transparent;
  border: 0;
  border-radius: 7px;
  cursor: pointer;
  font: inherit;
  font-size: 12px;
}

.reset-filters-button:hover:not(:disabled) {
  color: var(--accent-dark);
  background: var(--accent-soft);
}

.reset-filters-button:disabled {
  color: #9ba9bd;
  cursor: default;
}

.purchase-list-page .records-panel {
  margin-top: 0;
  border-radius: 0 0 10px 10px;
}

@media (max-width: 620px) {
  .purchase-page-toolbar {
    gap: 10px;
    margin-bottom: 12px;
  }

  .purchase-page-actions .button {
    padding: 0 9px;
    font-size: 12px;
  }

  .purchase-page-heading h1 {
    font-size: 16px;
  }

  .purchase-list-page .purchase-flow-switch {
    max-width: calc(100% - 40px);
    overflow-x: auto;
  }

  .purchase-list-page .purchase-flow-switch button {
    flex: 0 0 auto;
    padding: 0 9px;
    font-size: 12px;
  }

  .purchase-status-row {
    flex-wrap: wrap;
    justify-content: flex-end;
    gap: 0;
    padding-right: 8px;
    padding-left: 8px;
  }

  .purchase-status-tabs {
    flex-basis: 100%;
    gap: 16px;
  }

  .purchase-list-page .purchase-status-row .slider-tab.has-divider {
    margin-left: 12px;
  }

  .purchase-list-page .purchase-status-row .slider-tab.has-divider::before {
    left: -15px;
  }

  .purchase-search-row {
    gap: 8px;
    padding: 10px;
  }

  .compact-keyword {
    flex: 1 1 100%;
  }

  .compact-date-range {
    flex: 1 1 210px;
  }

  .purchase-filter-actions {
    flex-basis: 100%;
  }

  .purchase-advanced-filters {
    align-items: stretch;
    flex-direction: column;
    gap: 9px;
    padding: 12px;
  }

  .advanced-filter-field,
  .advanced-filter-field select {
    width: 100%;
  }
}

/* 收货详情的可滚动内容区，头部与操作栏保持可见。 */
.detail-modal.is-purchase-receipt {
  --receipt-panel-line: #e8edf4;
  --receipt-panel-subtle: #f6f8fa;
  width: min(960px, calc(100vw - 28px));
  max-height: min(880px, calc(100dvh - 24px));
  border-radius: 16px;
  background: #fff;
}

.is-purchase-receipt .detail-modal-header {
  min-height: 81px;
  flex-shrink: 0;
  align-items: center;
  padding: 14px 62px 14px 24px;
  border-color: var(--receipt-panel-line);
}

.is-purchase-receipt .detail-modal-title-wrap {
  gap: 12px;
}

.is-purchase-receipt .detail-modal-title-wrap > div {
  min-width: 0;
}

.is-purchase-receipt .detail-modal-mark {
  color: var(--accent);
  background: #edfbf6;
  border: 1px solid #a3efcf;
  border-radius: 12px;
}

.is-purchase-receipt .detail-title-line,
.receipt-document-subline {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 9px;
}

.is-purchase-receipt .detail-modal-header h2 {
  margin: 0;
  color: #111827;
  font-size: 16px;
}

.receipt-document-subline {
  margin-top: 3px;
  color: #52627b;
  font-size: 11px;
}

.receipt-document-id {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}

.receipt-document-subline .modal-document-no {
  color: inherit;
  font-size: inherit;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.receipt-header-meta {
  overflow-wrap: anywhere;
}

.receipt-header-meta::before {
  margin-right: 8px;
  color: #98a2b3;
  content: "·";
}

.receipt-copy-number,
.purchase-latest-return button {
  color: inherit;
  background: transparent;
  border: 0;
  cursor: pointer;
  font: inherit;
}

.receipt-copy-number {
  display: inline-grid;
  width: 22px;
  height: 22px;
  place-items: center;
  padding: 0;
  border-radius: 5px;
}

.receipt-copy-number:hover {
  color: var(--accent-dark);
  background: var(--accent-soft);
}

.receipt-copy-status {
  color: var(--accent-dark);
}

.is-purchase-receipt .modal-close {
  top: 50%;
  right: 23px;
  color: #748197;
  border: 0;
  transform: translateY(-50%);
}

.is-purchase-receipt .detail-modal-body {
  min-height: 0;
  padding: 20px 24px;
  overscroll-behavior: contain;
  background: #fff;
}

.is-purchase-receipt .purchase-detail-document,
.is-purchase-receipt .purchase-detail-items-panel {
  display: grid;
  min-width: 0;
  gap: 16px;
}

.is-purchase-receipt .receipt-order-overview {
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
  min-height: 77px;
  padding: 14px 19px 17px;
  background: var(--receipt-panel-subtle);
  border-color: var(--receipt-panel-line);
  border-radius: 12px;
  box-shadow: inset 0 -3px #e3e7ec;
}

.receipt-order-overview > div {
  min-width: 0;
  gap: 5px;
}

.receipt-order-overview .detail-label {
  color: #738198;
  font-size: 12px;
}

.receipt-order-overview > div > strong,
.receipt-order-overview .receipt-detail-quantity strong {
  color: #111827;
  font-size: 16px;
  font-variant-numeric: tabular-nums;
}

.receipt-detail-totals {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 9px;
}

.receipt-detail-quantity {
  display: inline-flex;
  align-items: baseline;
  gap: 4px;
  color: #111827;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.receipt-detail-quantity strong {
  font-weight: 650;
}

.receipt-detail-quantity small,
.receipt-order-overview .receipt-detail-quantity.is-zero strong,
.receipt-order-items-table .receipt-detail-quantity.is-zero strong {
  color: #738198;
  font-weight: 400;
}

.receipt-detail-quantity small {
  font-size: 11px;
}

/* 采购单据共享退回记录页签和时间轴。 */
.purchase-latest-return {
  display: flex;
  min-height: 40px;
  align-items: center;
  gap: 9px;
  margin: 14px 0 0;
  padding: 7px 13px;
  color: #9a4700;
  background: #fffbeb;
  border: 1px solid #fbd66d;
  border-radius: 9px;
  font-size: 12px;
}

.is-purchase-receipt .purchase-latest-return {
  margin: 0;
}

.purchase-latest-return > svg {
  width: 17px;
  height: 17px;
  flex: 0 0 17px;
  fill: none;
  stroke: #e68000;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.purchase-latest-return > span {
  min-width: 0;
  flex: 1 1 auto;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.purchase-latest-return button {
  padding: 3px 0 3px 6px;
  font-weight: 650;
  white-space: nowrap;
}

.purchase-latest-return button:hover {
  text-decoration: underline;
}

.purchase-detail-tabs {
  display: flex;
  gap: 19px;
  margin-top: 10px;
  padding: 0 8px;
  overflow-x: auto;
  border-bottom: 1px solid #e6ebf1;
  scrollbar-width: thin;
}

.is-purchase-receipt .purchase-detail-tabs {
  margin: -2px 0 0;
}

.purchase-detail-tabs button {
  display: inline-flex;
  min-height: 39px;
  flex: 0 0 auto;
  align-items: center;
  gap: 6px;
  padding: 0 6px;
  color: #52627b;
  background: transparent;
  border: 0;
  border-bottom: 2px solid transparent;
  cursor: pointer;
  font: inherit;
  font-size: 12px;
  white-space: nowrap;
}

.purchase-detail-tabs button[aria-selected="true"] {
  color: var(--accent-dark);
  border-bottom-color: var(--accent);
  font-weight: 650;
}

.purchase-detail-tabs button > span {
  display: inline-grid;
  min-width: 18px;
  height: 18px;
  place-items: center;
  padding: 0 5px;
  color: #52627b;
  background: #eef2f6;
  border-radius: 20px;
  font-size: 10px;
  font-weight: 650;
}

.purchase-detail-tabs button:last-child > span {
  color: #995401;
  background: #fef3c7;
}

.is-purchase-detail :is(.receipt-copy-number, .purchase-latest-return button, .purchase-detail-tabs button, .purchase-return-before-details summary):focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.purchase-detail-tabs button:focus-visible {
  outline-offset: -3px !important;
}

.purchase-return-history,
.is-purchase-receipt .detail-section {
  overflow: hidden;
  background: #fff;
  border: 1px solid #e7edf4;
  border-radius: 12px;
}

.purchase-return-history {
  margin-top: 15px;
}

.is-purchase-receipt .purchase-return-history,
.is-purchase-receipt .detail-section,
.is-purchase-receipt .workflow-note {
  margin: 0;
}

.purchase-return-history-header,
.is-purchase-receipt .section-heading {
  display: flex;
  min-height: 44px;
  align-items: center;
  justify-content: space-between;
  gap: 9px;
  margin: 0;
  padding: 10px 15px;
  border-bottom: 1px solid #e8edf4;
}

.purchase-return-history-header > strong,
.is-purchase-receipt .section-heading h3 {
  color: #18283e;
  font-size: 13px;
  font-weight: 650;
}

.purchase-return-history-header > span {
  color: #738198;
  font-size: 11px;
}

.purchase-return-timeline {
  padding: 9px 20px 10px;
}

.purchase-return-event {
  position: relative;
  padding: 7px 0 10px 20px;
}

.purchase-return-event:not(:last-child)::before {
  position: absolute;
  top: 17px;
  bottom: -15px;
  left: 5px;
  width: 1px;
  background: #e0e7f0;
  content: "";
}

.purchase-return-marker {
  position: absolute;
  top: 14px;
  left: 3px;
  width: 5px;
  height: 5px;
  background: #b9c8d8;
  border-radius: 50%;
}

.purchase-return-event.latest .purchase-return-marker {
  background: #ed9a1a;
  box-shadow: 0 0 0 2px #fff, 0 0 0 4px #fdecca;
}

.purchase-return-event-meta {
  display: flex;
  min-height: 18px;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px 8px;
  padding-right: 125px;
  color: #18283e;
  font-size: 12px;
}

.purchase-return-event-meta time {
  color: #738198;
  font-variant-numeric: tabular-nums;
}

.purchase-return-latest {
  padding: 1px 6px;
  color: #995401;
  background: #fef3c7;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 600;
}

.purchase-return-event-main > p {
  margin: 4px 0 0;
  color: #27354a;
  font-size: 12px;
  line-height: 1.6;
  overflow-wrap: anywhere;
  white-space: pre-line;
}

.purchase-return-before-details summary {
  position: absolute;
  top: 8px;
  right: 2px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: #a74700;
  cursor: pointer;
  font-size: 12px;
  list-style: none;
}

.purchase-return-before-details summary::-webkit-details-marker {
  display: none;
}

.purchase-return-before-details[open] summary svg {
  transform: rotate(180deg);
}

.purchase-return-lines,
.purchase-return-empty {
  padding: 10px 13px;
  color: #52627b;
  font-size: 12px;
}

.purchase-return-lines {
  margin: 8px 0 0;
  background: #f8fafc;
  border-radius: 7px;
}

.purchase-return-lines > p {
  margin: 0;
  line-height: 1.65;
  overflow-wrap: anywhere;
}

.purchase-return-empty {
  padding: 25px 14px;
  text-align: center;
}

.detail-items-table.receipt-order-items-table {
  min-width: 680px;
}

.receipt-order-items-table th,
.receipt-order-items-table td {
  overflow: hidden;
  text-overflow: ellipsis;
  font-variant-numeric: tabular-nums;
}

.receipt-order-items-table th {
  color: #738198;
  background: var(--receipt-panel-subtle);
  font-weight: 500;
}

.receipt-order-items-table tbody td {
  height: 64px;
  padding-top: 8px;
  padding-bottom: 8px;
  color: #18283e;
}

.is-purchase-receipt .receipt-order-items-table :is(th, td).receipt-number-cell,
.is-purchase-receipt .receipt-order-items-table :is(th, td).receipt-item-remark {
  text-align: right;
}

.is-purchase-receipt .receipt-order-items-table .receipt-item-remark {
  color: #738198;
}

.is-purchase-receipt .receipt-order-items-table .receipt-item-progress {
  text-align: left;
}

.receipt-order-items-table .receipt-detail-totals {
  justify-content: flex-end;
}

.receipt-product-cell > strong {
  display: block;
  overflow: hidden;
  color: #111827;
  text-overflow: ellipsis;
}

.receipt-product-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 7px;
  margin-top: 4px;
  color: #52627b;
  font-size: 11px;
  overflow-wrap: anywhere;
  white-space: normal;
}

.receipt-product-spec {
  padding: 1px 5px;
  background: #eff3f8;
  border-radius: 4px;
}

.receipt-detail-over {
  display: block;
  margin-top: 3px;
  color: var(--accent-dark);
  font-size: 11px;
}

.receipt-order-items-table .detail-item-progress {
  justify-content: flex-start;
  gap: 8px;
}

.receipt-order-items-table .detail-item-progress .progress-track {
  width: auto;
  max-width: 76px;
  min-width: 18px;
  height: 6px;
  flex: 1 1 auto;
  background: #e4e7ec;
}

.receipt-order-items-table .detail-item-progress .progress-track i {
  background: #4385f5;
}

.receipt-order-items-table .detail-item-progress.complete .progress-track i {
  background: var(--accent);
}

.receipt-order-items-table .detail-item-progress small {
  min-width: 35px;
  color: #52627b;
  font-size: 11px;
}

.receipt-order-items-table tfoot td {
  height: 43px;
  background: var(--receipt-panel-subtle);
}

.receipt-order-remark {
  display: flex;
  min-height: 42px;
  align-items: baseline;
  gap: 10px;
  padding: 10px 14px;
  background: var(--receipt-panel-subtle);
  border: 1px dashed #d5deea;
  border-radius: 10px;
  font-size: 12px;
}

.receipt-order-remark h3,
.receipt-order-remark p {
  margin: 0;
  font-size: inherit;
  line-height: 1.65;
}

.receipt-order-remark h3 {
  flex-shrink: 0;
}

.receipt-order-remark p {
  color: #52627b;
  overflow-wrap: anywhere;
  white-space: pre-line;
}

.receipt-order-remark p.is-empty {
  color: #738198;
}

.detail-modal-footer.purchase-receipt-detail-footer {
  min-height: 65px;
  padding: 12px 24px;
  border-color: var(--receipt-panel-line);
}

.receipt-detail-footer-summary {
  flex: 1 1 auto;
  color: #52627b;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.purchase-receipt-detail-footer .button {
  min-height: 36px;
  height: 36px;
  border-radius: 8px;
  font-size: 12px;
}

@media (max-width: 780px) {
  .detail-modal-layer.receipt-detail-layer {
    padding: 0;
  }

  .detail-modal.is-purchase-receipt {
    width: 100vw;
    height: 100dvh;
    max-height: 100dvh;
    border-radius: 14px 14px 0 0;
  }

  .is-purchase-receipt .detail-modal-header {
    min-height: 74px;
    padding: 11px 46px 11px 14px;
  }

  .is-purchase-receipt .detail-modal-title-wrap {
    gap: 8px;
  }

  .is-purchase-receipt .detail-modal-mark {
    width: 34px;
    height: 34px;
    flex-basis: 34px;
    border-radius: 9px;
  }

  .is-purchase-receipt .detail-modal-header h2 {
    font-size: 14px;
  }

  .is-purchase-receipt .modal-close {
    right: 9px;
  }

  .is-purchase-receipt .detail-modal-body {
    padding: 14px;
  }

  .is-purchase-receipt .purchase-detail-document,
  .is-purchase-receipt .purchase-detail-items-panel {
    gap: 12px;
  }

  .is-purchase-receipt .receipt-order-overview {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    padding: 13px;
  }

  .purchase-latest-return {
    gap: 6px;
    padding: 7px 9px;
  }

  .purchase-latest-return > span {
    display: -webkit-box;
    white-space: normal;
    overflow-wrap: anywhere;
    -webkit-box-orient: vertical;
    -webkit-line-clamp: 2;
  }

  .purchase-return-event-meta {
    padding-right: 0;
  }

  .purchase-return-before-details summary {
    position: static;
    margin-top: 5px;
  }

  .detail-modal-footer.purchase-receipt-detail-footer {
    gap: 7px;
    padding: 9px 14px calc(9px + env(safe-area-inset-bottom));
  }

  .receipt-detail-footer-summary {
    flex-basis: 100%;
  }

  .purchase-receipt-detail-footer .button {
    padding: 0 11px;
  }
}
</style>
