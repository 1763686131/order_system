<template>
  <div class="outbound-page inventory-workbench">
    <InventoryWorkbenchHeader
      title="原材料出库"
      description="录入与审核原材料出库单，跟踪关联成品入库进度。"
      direction="outbound"
    >
      <template #actions>
        <button v-if="canSettings" type="button" class="workbench-heading-action" @click="openSettings">
          <Settings2 :size="16" aria-hidden="true" />触屏录入设置
        </button>
        <button v-if="canCreate" type="button" class="workbench-heading-action is-primary" @click="openCreateOutbound">
          <Plus :size="16" aria-hidden="true" />录入出库单
        </button>
      </template>
    </InventoryWorkbenchHeader>

    <section class="stats-grid" aria-label="原材料出库概览">
      <div class="stats-scope">
        <strong>出库概览</strong>
        <span :title="storeScopeLabel">{{ storeScopeLabel }}</span>
      </div>
      <dl>
        <div>
          <dt>出库单</dt>
          <dd>{{ recordsLoaded ? recordsForSelectedStore.length : '—' }}</dd>
        </div>
        <div>
          <dt>待审核</dt>
          <dd class="warning-text">{{ recordsLoaded ? statusCount.draft : '—' }}</dd>
        </div>
        <div>
          <dt>已审核</dt>
          <dd class="success-text">{{ recordsLoaded ? statusCount.reviewed : '—' }}</dd>
        </div>
        <div>
          <dt>待补齐成品单</dt>
          <dd>{{ recordsLoaded ? awaitingCompletionCount : '—' }}</dd>
        </div>
      </dl>
    </section>

    <section class="records-panel workbench-card" aria-label="原材料出库单列表">
      <header>
        <div class="filter-row primary-filter-row">
          <div class="search-field" role="search">
            <Search :size="16" aria-hidden="true" />
            <input
              ref="searchInput"
              v-model="filters.keyword"
              type="search"
              autocomplete="off"
              aria-label="搜索原材料出库单"
              placeholder="搜索出库单号、成品单号、原材料或备注"
            />
            <button v-if="filters.keyword" type="button" class="clear-search" aria-label="清除搜索" @click="clearSearch">
              <X :size="15" aria-hidden="true" />
            </button>
          </div>
          <label class="filter-field store-filter">
            <span>门店</span>
            <select v-model="filters.storeId" aria-label="门店">
              <option :value="null">全部门店（{{ records.length }}）</option>
              <option v-for="store in storeFilterTabs" :key="store.id" :value="store.id">
                {{ store.name }}（{{ store.count }}）
              </option>
            </select>
          </label>
          <div class="date-filters">
            <label class="filter-field">
              <span>开始日期</span>
              <input v-model="filters.startDate" type="date" />
            </label>
            <label class="filter-field">
              <span>结束日期</span>
              <input v-model="filters.endDate" type="date" />
            </label>
          </div>
          <div class="toolbar-actions">
            <button type="button" class="button secondary" aria-label="刷新列表" :disabled="loading || actionLoading" @click="loadData">
              <RefreshCw :size="15" aria-hidden="true" />刷新
            </button>
            <button type="button" class="button secondary" :class="{ 'is-filtered': hasActiveFilters }" :disabled="!hasActiveFilters" @click="resetFilters">
              <RotateCcw :size="15" aria-hidden="true" />重置筛选
            </button>
          </div>
        </div>

        <div class="filter-row secondary-filter-row">
          <div class="filter-field status-filter">
            <span>状态</span>
            <div class="filter-tabs" role="group" aria-label="按出库单状态筛选">
              <button
                v-for="tab in statusTabs"
                :key="tab.value"
                type="button"
                :class="{ active: filters.status === tab.value }"
                :aria-pressed="filters.status === tab.value"
                @click="filters.status = tab.value"
              >
                {{ tab.label }} <small>{{ recordsLoaded ? tab.count : '—' }}</small>
              </button>
            </div>
          </div>
        </div>
        <div v-if="selectedRecords.length" class="batch-toolbar has-selection" role="group" aria-label="批量操作">
          <div class="selection-copy" role="status">
            <strong class="selection-count">已选 {{ selectedRecords.length }} 项</strong>
            <span v-if="!batchMode">删除与删除审批请分开勾选。</span>
          </div>
          <div class="batch-actions">
            <button
              v-if="batchMode"
              type="button"
              class="button danger"
              :disabled="loading || actionLoading"
              @click="requestBatchAction"
            >
              {{ batchMode === 'approve' ? '批量批准作废' : '批量删除' }}
            </button>
            <button type="button" class="button secondary" :disabled="actionLoading" @click="selectedIds = []">
              取消选择
            </button>
          </div>
        </div>
      </header>

      <div v-if="loadError" class="load-error">
        <span role="alert">{{ loadError }}</span>
        <button type="button" class="button secondary" :disabled="loading || actionLoading" @click="loadData">重试</button>
      </div>
      <div v-if="actionNotice" class="action-notice" role="status">{{ actionNotice }}</div>
      <div v-if="saveNotice && !detailRecord" class="outbound-save-notice" role="status">
        <strong>{{ saveNotice.title }}</strong>
        <span>{{ saveNotice.message }}</span>
      </div>

      <div v-if="loading || !filteredRecords.length" class="list-feedback workbench-feedback" role="status">
        <strong>{{ listFeedbackTitle }}</strong>
        <span v-if="!loading && recordsLoaded && hasActiveFilters">试试其他关键词、门店、日期或状态。</span>
        <span v-else-if="!loading && recordsLoaded && !records.length && canCreate">可点击「录入出库单」创建第一张出库单。</span>
        <button v-if="!loading && recordsLoaded && hasActiveFilters" type="button" class="button secondary" @click="resetFilters">
          清除筛选
        </button>
      </div>
      <p v-if="!loading && filteredRecords.length" class="workbench-scroll-hint">
        <MoveHorizontal :size="14" aria-hidden="true" />横向滑动查看完整表格
      </p>

      <div v-if="!loading && filteredRecords.length" class="table-scroll workbench-table-scroll" role="region" aria-label="原材料出库记录表格" tabindex="0">
        <table v-table-layout="recordTableLayout" class="workbench-table" aria-label="原材料出库记录">
          <colgroup>
            <col data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" />
            <col data-column-key="document" data-column-hideable="false" data-min-width="110" />
            <col data-column-key="material" data-column-hideable="false" data-min-width="80" />
            <col data-column-key="location" data-column-hideable="false" data-min-width="80" />
            <col data-column-key="quantity" data-column-hideable="false" />
            <col data-column-key="finished-inbound" data-column-hideable="false" data-min-width="94" />
            <col data-column-key="remark" data-column-hideable="false" data-min-width="44" />
            <col data-column-key="status" data-column-hideable="false" data-min-width="84" />
            <col data-column-key="actions" data-column-fixed="end" data-column-hideable="false" data-resizable="false" />
          </colgroup>
          <thead>
            <tr>
              <th class="selection-column" scope="col">
                <input
                  type="checkbox"
                  :checked="allSelected"
                  :indeterminate.prop="partlySelected"
                  :disabled="!selectableRecords.length || loading || actionLoading"
                  aria-label="选择当前筛选结果中的可操作单据"
                  @change="toggleAll($event.target.checked)"
                />
              </th>
              <th scope="col">出库单号 / 录入</th>
              <th scope="col">原材料</th>
              <th scope="col">门店 / 仓库</th>
              <th class="number" scope="col">出库数量</th>
              <th scope="col">成品入库进度</th>
              <th scope="col">备注</th>
              <th scope="col">状态 / 审核</th>
              <th class="actions-column" scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="record in filteredRecords"
              :key="record.id"
              class="record-row"
              :class="{ 'is-selected': selectedIdSet.has(record.id) }"
              @click="openDetail(record)"
            >
              <td class="selection-column" @click.stop>
                <input
                  v-model="selectedIds"
                  type="checkbox"
                  :value="record.id"
                  :disabled="!isSelectable(record) || actionLoading"
                  :aria-label="`选择出库单 ${record.documentNo}`"
                />
              </td>
              <td>
                <div class="document-cell">
                  <button type="button" class="document-link" :title="record.documentNo" @click.stop="openDetail(record)">
                    {{ record.documentNo }}
                  </button>
                  <small :title="record.createdAt || record.documentDate">{{ record.createdAt || record.documentDate || '—' }}</small>
                  <small v-if="record.createdBy" :title="record.createdBy">{{ record.createdBy }}</small>
                </div>
              </td>
              <td>
                <div class="material-cell">
                  <strong :title="record.primaryItem?.productName">{{ record.primaryItem?.productName || '-' }}</strong>
                  <small :title="[record.primaryItem?.productCode, record.primaryItem?.specification].filter(Boolean).join(' ')">
                    {{ record.primaryItem?.productCode || '' }}
                    {{ record.primaryItem?.specification || '' }}
                  </small>
                </div>
              </td>
              <td>
                <div class="location-cell">
                  <strong :title="record.storeName">{{ record.storeName || '-' }}</strong>
                  <small :title="record.warehouseName">{{ record.warehouseName || '-' }}</small>
                </div>
              </td>
              <td class="number quantity">
                {{ formatNumber(record.totalQuantity) }}
                <small>{{ record.primaryItem?.unit || '' }}</small>
              </td>
              <td>
                <div class="finished-cell">
                  <strong>{{ finishedInboundProgress(record) }}</strong>
                  <small v-if="relatedFinishedInboundNo(record)" :title="relatedFinishedInboundNo(record)">{{ relatedFinishedInboundNo(record) }}</small>
                </div>
              </td>
              <td class="remark-cell" :title="outboundRemarks(record)">{{ outboundRemarks(record) }}</td>
              <td>
                <span :class="['status-badge', `status-${displayStatus(record)}`]">
                  {{ statusLabel(displayStatus(record)) }}
                </span>
                <div v-if="record.voidedAt" class="review-cell">
                  <small :title="record.voidedBy">{{ record.voidedBy || '—' }}</small>
                  <small :title="record.voidedAt">{{ record.voidedAt }}</small>
                </div>
                <div v-else-if="record.auditedAt" class="review-cell">
                  <small :title="record.auditedBy">{{ record.auditedBy || '—' }}</small>
                  <small :title="record.auditedAt">{{ record.auditedAt }}</small>
                </div>
                <div v-else-if="record.status === 'draft'" class="review-cell">
                  <small>{{ outboundPurposeLabel(record) }}</small>
                </div>
              </td>
              <td class="actions-column">
                <div class="row-actions" @click.stop>
                  <template v-if="record.deleteRequestedAt">
                    <button
                      v-if="record.canApproveDeletion"
                      type="button"
                      class="approve-action"
                      @click="requestAction('approve-deletion', record)"
                    >批准作废</button>
                    <button
                      v-if="canRejectDeletion(record)"
                      type="button"
                      @click="requestAction('reject-deletion', record)"
                    >驳回删除</button>
                    <button
                      v-if="record.canWithdrawDeletion"
                      type="button"
                      @click="requestAction('withdraw-deletion', record)"
                    >撤销删除</button>
                    <span v-if="!record.canApproveDeletion && !canRejectDeletion(record) && !record.canWithdrawDeletion" class="muted">—</span>
                  </template>
                  <template v-else>
                    <button
                      v-if="canStartAudit(record)"
                      type="button"
                      class="audit-action"
                      :aria-label="`审核出库单 ${record.documentNo}`"
                      :disabled="actionLoading || auditLoading || auditPreparing"
                      @click="requestAction('audit', record)"
                    >审核</button>
                    <button v-if="record.status === 'draft' && canEdit" type="button" @click="requestAction('edit', record)">
                      修改
                    </button>
                    <button
                      v-else-if="isPostedOutbound(record) && canReverse"
                      type="button"
                      @click="requestAction('reverse', record)"
                    >反审核</button>
                    <button
                      v-else-if="record.status === 'cancelled' && !record.voidedAt && canRestart"
                      type="button"
                      @click="requestAction('restart', record)"
                    >重新启用</button>
                    <button v-if="isSelectable(record)" type="button" class="delete-action" @click="requestAction('delete', record)">
                      {{ isPostedOutbound(record) ? '申请删除' : '删除' }}
                    </button>
                    <span v-if="!hasRowActions(record)" class="muted">—</span>
                  </template>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <footer class="workbench-footer records-footer" role="status">
        <span v-if="loading">正在加载出库记录…</span>
        <span v-else-if="!recordsLoaded">出库记录尚未加载</span>
        <span v-else>
          当前显示 <strong>{{ filteredRecords.length }}</strong> 张 · 可访问 {{ records.length }} 张
          <span v-if="recordsLoadFailed">（上次加载）</span>
        </span>
      </footer>
    </section>

    <teleport to="body">
      <div v-if="settingsVisible" class="modal-layer" @click.self="settingsVisible = false">
        <section class="settings-modal" role="dialog" aria-modal="true" aria-labelledby="outboundSettingsTitle">
          <header class="modal-header">
            <div class="modal-title-wrap">
              <span class="modal-title-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24">
                  <rect x="5" y="2.5" width="14" height="19" rx="2"></rect>
                  <path d="M9 6h6M9 10h6M9 14h3M10 18h4"></path>
                </svg>
              </span>
              <div class="modal-title-copy">
                <span class="modal-eyebrow">原材料出库</span>
                <h2 id="outboundSettingsTitle">触屏端录入设置</h2>
                <p>配置员工触屏机默认使用的门店、仓库与原材料</p>
              </div>
            </div>
            <button class="modal-close-button" type="button" aria-label="关闭" @click="settingsVisible = false">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="m6 6 12 12M18 6 6 18"></path>
              </svg>
            </button>
          </header>

          <div class="settings-body">
            <section class="settings-section">
              <div class="section-heading">
                <h3>默认出库位置</h3>
                <p>员工提交草稿时自动保存当前门店和仓库快照</p>
              </div>
              <div class="form-grid">
                <label>
                  <span>默认门店</span>
                  <select v-model="settingsForm.defaultStoreId">
                    <option :value="null">请选择门店</option>
                    <option v-for="store in settings.stores" :key="store.id" :value="store.id">
                      {{ store.name }}
                    </option>
                  </select>
                </label>
                <label>
                  <span>默认仓库</span>
                  <select v-model="settingsForm.defaultWarehouseId">
                    <option :value="null">请选择仓库</option>
                    <option
                      v-for="warehouse in availableWarehouses"
                      :key="warehouse.id"
                      :value="warehouse.id"
                    >
                      {{ warehouse.name }}
                    </option>
                  </select>
                </label>
              </div>
            </section>

            <section class="settings-section">
              <div class="section-heading">
                <h3>触屏端可操作原材料</h3>
                <p>目前只展示默认原材料；保留多选范围，方便以后扩展大按钮切换</p>
              </div>
              <div class="product-options">
                <label v-for="product in settings.products" :key="product.id">
                  <input
                    v-model="settingsForm.allowedProductIds"
                    type="checkbox"
                    :value="product.id"
                  />
                  <span class="checkbox-mark"></span>
                  <span>
                    <strong>{{ product.name }}</strong>
                    <small>
                      {{ product.code || '无编号' }} · {{ product.specification || '无型号编码' }}
                      · 库存 {{ formatNumber(product.currentStock) }} {{ product.unit }}
                    </small>
                  </span>
                </label>
                <div v-if="settings.products.length === 0" class="products-empty">
                  请先在原材料库存中建立原材料档案
                </div>
              </div>
              <label class="default-product-field">
                <span>默认原材料</span>
                <select v-model="settingsForm.defaultProductId">
                  <option :value="null">请选择默认原材料</option>
                  <option
                    v-for="product in selectedProducts"
                    :key="product.id"
                    :value="product.id"
                  >
                    {{ product.name }}（{{ product.unit || '未设置单位' }}）
                  </option>
                </select>
              </label>
            </section>

            <section class="settings-section compact-section">
              <div class="section-heading">
                <h3>提交与库存提示</h3>
                <p>审核按系统设置中的「允许原材料负库存」决定是否拦截库存不足</p>
              </div>
              <label class="switch-line">
                <input v-model="settingsForm.showCurrentStock" type="checkbox" />
                <span class="switch-control"></span>
                <span>
                  <strong>触屏端显示当前库存</strong>
                  <small>方便员工录入前了解大致可用数量</small>
                </span>
              </label>
              <label class="switch-line">
                <input v-model="settingsForm.allowInsufficientDraft" type="checkbox" />
                <span class="switch-control"></span>
                <span>
                  <strong>库存不足时仍允许提交草稿</strong>
                  <small>关闭原材料负库存时，仅允许保存草稿，库存不足仍不能审核出库</small>
                </span>
              </label>
              <div class="readonly-line">
                <span>库存扣减策略</span>
                <strong>先进先出（FIFO）</strong>
              </div>
            </section>

            <div v-if="settingsError" class="form-error">{{ settingsError }}</div>
          </div>

          <footer class="modal-footer settings-footer">
            <p class="footer-hint">保存后，员工触屏端将立即使用这套默认配置</p>
            <div class="modal-footer-actions">
              <button type="button" class="button secondary" @click="settingsVisible = false">取消</button>
              <button
                type="button"
                class="button primary"
                :disabled="settingsSaving"
                @click="saveSettings"
              >
                {{ settingsSaving ? '正在保存...' : '保存触屏设置' }}
              </button>
            </div>
          </footer>
        </section>
      </div>

      <div v-if="detailRecord" class="modal-layer" @click.self="closeDetail">
        <section class="detail-modal" role="dialog" aria-modal="true" aria-labelledby="outboundDetailTitle">
          <header class="modal-header">
            <div class="modal-title-wrap">
              <span class="modal-title-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24">
                  <path d="M5 3h11l3 3v15H5z"></path>
                  <path d="M16 3v4h4M8 12h8M8 16h6"></path>
                </svg>
              </span>
              <div class="modal-title-copy">
                <span class="modal-eyebrow">原材料出库详情</span>
                <h2 id="outboundDetailTitle">{{ detailRecord.documentNo }}</h2>
                <p>{{ detailRecord.createdAt }} · {{ detailRecord.createdBy || '未记录录入人' }}</p>
              </div>
            </div>
            <button class="modal-close-button" type="button" aria-label="关闭" @click="closeDetail">
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="m6 6 12 12M18 6 6 18"></path>
              </svg>
            </button>
          </header>
          <div class="detail-body">
            <div v-if="saveNoticeForDetail" class="outbound-save-notice detail-save-notice" role="status">
              <strong>{{ saveNotice.title }}</strong>
              <span>{{ saveNotice.message }}</span>
            </div>
            <div class="detail-status-line">
              <span :class="['status-badge', `status-${displayStatus(detailRecord)}`]">
                {{ statusLabel(displayStatus(detailRecord)) }}
              </span>
              <span v-if="detailRecord.deleteRequestedAt">原料尚未回补；成品可补齐、提交，暂不能审核入库。</span>
              <span v-else-if="detailRecord.voidedAt">原单已作废留档，不可重新启用。</span>
              <span v-else-if="detailRecord.status === 'draft'">审核人确认用途；审核通过才扣减原料库存。</span>
              <span v-else-if="isPostedOutbound(detailRecord)">
                {{ detailRecord.finishedLinked === false ? '原材料库存已扣减，本次不生成成品入库单。' : '原材料库存已扣减，关联成品单在「产成品入库」中处理。' }}
              </span>
            </div>
            <dl class="detail-grid">
              <div><dt>门店</dt><dd>{{ detailRecord.storeName || '-' }}</dd></div>
              <div><dt>仓库</dt><dd>{{ detailRecord.warehouseName || '-' }}</dd></div>
              <div><dt>原材料</dt><dd>{{ materialSummary(detailRecord) }}</dd></div>
              <div><dt>型号编码</dt><dd>{{ materialSpecificationSummary(detailRecord) }}</dd></div>
              <div>
                <dt>出库数量</dt>
                <dd>{{ formatNumber(detailRecord.totalQuantity) }} {{ detailRecord.primaryItem?.unit }}</dd>
              </div>
              <div><dt>出库用途</dt><dd>{{ outboundPurposeLabel(detailRecord) }}</dd></div>
              <div><dt>成品入库进度</dt><dd>{{ finishedInboundProgress(detailRecord) }}</dd></div>
              <div v-if="relatedFinishedInboundNo(detailRecord)">
                <dt>关联成品入库单号</dt>
                <dd>
                  <RouterLink
                    v-if="canReadInbound && detailRecord.finishedInboundId"
                    class="inbound-record-link"
                    :to="{ name: 'admin-inventory-finished-product-inbounds', query: { documentId: String(detailRecord.finishedInboundId) } }"
                  >{{ relatedFinishedInboundNo(detailRecord) }}</RouterLink>
                  <template v-else>{{ relatedFinishedInboundNo(detailRecord) }}</template>
                </dd>
              </div>
              <div class="wide"><dt>出库备注</dt><dd>{{ outboundRemarks(detailRecord, '无') }}</dd></div>
              <div class="wide">
                <dt>审核信息</dt>
                <dd>
                  {{ detailRecord.auditedAt
                    ? `${detailRecord.auditedBy || '-'} · ${detailRecord.auditedAt}`
                    : '尚未审核' }}
                </dd>
              </div>
              <div v-if="detailRecord.deletionRejectionReason" class="wide">
                <dt>删除申请驳回原因</dt><dd>{{ detailRecord.deletionRejectionReason }}</dd>
              </div>
              <div v-if="detailRecord.voidedAt" class="wide">
                <dt>作废留档</dt><dd>{{ detailRecord.voidedBy || '—' }} · {{ detailRecord.voidedAt }}</dd>
              </div>
            </dl>
            <details v-if="detailRecord.workflowEvents?.length" class="workflow-history">
              <summary>流转记录（{{ detailRecord.workflowEvents.length }}）</summary>
              <ol>
                <li v-for="event in detailRecord.workflowEvents" :key="event.id">
                  <strong>{{ workflowEventLabel(event.action) }}</strong>
                  <span>{{ event.actor || '—' }} · {{ event.createdAt }}</span>
                  <p v-if="event.reason">{{ event.reason }}</p>
                </li>
              </ol>
            </details>
            <fieldset v-if="auditSlideVisible" ref="auditChoicePanel" class="audit-choice" :disabled="auditLoading"
              @keydown.esc.prevent="closeAuditSlider">
              <legend>确认本次出库用途</legend>
              <label v-for="purpose in outboundPurposes" :key="purpose.value">
                <input v-model="auditPurpose" type="radio" name="outbound-audit-purpose" :value="purpose.value" />
                <span>{{ purpose.label }}<small>{{ purpose.description }}</small></span>
              </label>
            </fieldset>
          </div>
          <footer class="modal-footer detail-footer">
            <button
              v-if="detailRecord.status === 'draft' && canCancel && !auditSlideVisible"
              type="button"
              class="button danger"
              @click="requestAction('cancel', detailRecord)"
            >
              作废草稿
            </button>
            <div class="modal-footer-actions">
              <button type="button" class="button secondary" @click="closeDetail">关闭</button>
              <button
                v-if="detailRecord.status === 'draft' && canEdit && !auditSlideVisible"
                type="button"
                class="button secondary"
                @click="requestAction('edit', detailRecord)"
              >
                修改
              </button>
              <template v-if="detailRecord.status === 'draft' && canAuditOutbound">
                <button
                  v-if="!auditSlideVisible"
                  ref="auditStartButton"
                  type="button"
                  class="button primary"
                  :disabled="auditLoading || auditPreparing"
                  @click="handleAuditOrder"
                >
                  {{ auditPreparing ? '正在核对最新单据…' : '审核并扣减库存' }}
                </button>
                <div v-else class="audit-slide-row">
                  <div
                    class="audit-slide-track"
                    :class="{ loading: auditLoading }"
                    :style="{ '--audit-slide-progress': auditSlideValue }"
                  >
                    <div class="audit-slide-progress" aria-hidden="true"></div>
                    <span class="audit-slide-label">
                      {{ auditLoading ? '审核中...' : auditPurpose ? '滑动以审核出库' : '请先选择出库用途' }}
                    </span>
                    <input
                      v-model.number="auditSlideValue"
                      class="audit-slide-input"
                      type="range"
                      min="0"
                      max="100"
                      step="1"
                      aria-label="向右滑动或按回车确认审核"
                      :aria-valuetext="`${auditSlideValue}%`"
                      :disabled="auditLoading || !auditPurpose"
                      @change="handleAuditSlideRelease"
                      @keydown.enter.prevent="confirmAuditByKeyboard"
                      @keydown.esc.prevent="closeAuditSlider"
                    />
                  </div>
                  <button
                    type="button"
                    class="audit-slide-cancel"
                    title="取消审核"
                    aria-label="取消审核"
                    :disabled="auditLoading"
                    @click="closeAuditSlider"
                  >
                    <svg aria-hidden="true" viewBox="0 0 24 24">
                      <path d="m6 6 12 12M18 6 6 18"></path>
                    </svg>
                  </button>
                </div>
              </template>
              <template v-else-if="detailRecord.deleteRequestedAt">
                <button
                  v-if="detailRecord.canWithdrawDeletion"
                  type="button"
                  class="button secondary"
                  @click="requestAction('withdraw-deletion', detailRecord)"
                >撤销删除</button>
                <button
                  v-if="detailRecord.canApproveDeletion"
                  type="button"
                  class="button danger"
                  @click="requestAction('approve-deletion', detailRecord)"
                >批准作废</button>
                <button
                  v-if="canRejectDeletion(detailRecord)"
                  type="button"
                  class="button secondary"
                  @click="requestAction('reject-deletion', detailRecord)"
                >驳回删除</button>
              </template>
              <button
                v-else-if="isPostedOutbound(detailRecord) && canReverse"
                type="button"
                class="button secondary"
                @click="requestAction('reverse', detailRecord)"
              >
                反审核并回补库存
              </button>
            </div>
          </footer>
          <div v-if="detailActionError" class="detail-action-error" role="alert">
            {{ detailActionError }}
          </div>
        </section>
      </div>

      <div v-if="pendingAction" class="modal-layer confirm-layer">
        <section class="confirm-modal" role="alertdialog" aria-modal="true" aria-labelledby="outboundConfirmTitle" aria-describedby="outboundConfirmMessage">
          <div :class="['confirm-icon', { danger: destructiveAction }]">!</div>
          <h3 id="outboundConfirmTitle">{{ actionCopy.title }}</h3>
          <p id="outboundConfirmMessage">{{ actionCopy.message }}</p>
          <label v-if="pendingAction.type === 'reject-deletion'" class="action-reason">
            <span>驳回原因 <em aria-hidden="true">*</em></span>
            <textarea ref="actionReasonInput" v-model="actionReason" rows="3" maxlength="500" aria-required="true"
              :disabled="actionLoading" @input="actionError = ''" />
          </label>
          <p v-if="actionError" class="confirm-error" role="alert">{{ actionError }}</p>
          <div class="confirm-actions">
            <button type="button" class="button secondary" :disabled="actionLoading" @click="pendingAction = null">
              取消
            </button>
            <button
              type="button"
              :class="[
                'button',
                destructiveAction ? 'danger' : 'primary'
              ]"
              :disabled="actionLoading"
              @click="executeAction"
            >
              {{ actionLoading ? '正在处理...' : actionCopy.confirm }}
            </button>
          </div>
        </section>
      </div>
    </teleport>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { MoveHorizontal, Plus, RefreshCw, RotateCcw, Search, Settings2, X } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import request from '@/api/request'
import InventoryWorkbenchHeader from '@/components/admin/inventory/InventoryWorkbenchHeader.vue'
import vTableLayout from '@/directives/tableLayout'
import { useUserStore } from '@/stores/user'
import { touchProducedQuantityRemark } from '@/utils/materialOutboundRemark'
import { finishedInboundProgress, isOutboundPurpose, isPostedOutbound, outboundPurposeLabel, outboundPurposes, relatedFinishedInboundNo } from '@/utils/materialOutboundStatus'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const loading = ref(true)
const recordsLoaded = ref(false)
const recordsLoadFailed = ref(false)
const settingsLoaded = ref(false)
const loadError = ref('')
const records = ref([])
const settings = ref({
  configured: false,
  stores: [],
  warehouses: [],
  products: [],
  allowedProductIds: []
})
const filters = reactive({
  keyword: '',
  startDate: '',
  endDate: '',
  status: 'all',
  storeId: null
})
const searchInput = ref(null)
const hasActiveFilters = computed(() => Boolean(
  filters.keyword.trim() || filters.startDate || filters.endDate
  || filters.storeId !== null || filters.status !== 'all'
))

const settingsVisible = ref(false)
const settingsSaving = ref(false)
const settingsError = ref('')
const settingsForm = reactive({
  defaultStoreId: null,
  defaultWarehouseId: null,
  allowedProductIds: [],
  defaultProductId: null,
  showCurrentStock: true,
  allowInsufficientDraft: true
})
const detailRecord = ref(null)
const pendingAction = ref(null)
const actionLoading = ref(false)
const actionError = ref('')
const actionReason = ref('')
const actionReasonInput = ref(null)
const actionNotice = ref('')
const saveNotice = ref(null)
let saveNoticeTimer
const selectedIds = ref([])
const auditSlideVisible = ref(false)
const auditSlideValue = ref(0)
const auditChoicePanel = ref(null)
const auditStartButton = ref(null)
const auditPurpose = ref('')
const auditVersion = ref(null)
const auditLoading = ref(false)
const auditPreparing = ref(false)
const detailActionError = ref('')
let detailLoad = 0
let auditPreparation = 0
const saveNoticeForDetail = computed(() => (
  saveNotice.value && detailRecord.value
  && String(detailRecord.value.id) === saveNotice.value.id
))

const canAuditOutbound = computed(() => (
  userStore.canAccessAdmin && userStore.hasPerm('admin.inventory.material_outbound.audit')
))
const canCreate = computed(() => userStore.hasPerm('admin.inventory.material_outbound.create'))
const canEdit = computed(() => userStore.hasPerm('admin.inventory.material_outbound.edit'))
const canCancel = computed(() => userStore.hasPerm('admin.inventory.material_outbound.cancel'))
const canRestart = computed(() => userStore.hasPerm('admin.inventory.material_outbound.restart'))
const canReverse = computed(() => userStore.hasPerm('admin.inventory.material_outbound.reverse_audit'))
const canSettings = computed(() => userStore.hasPerm('admin.inventory.material_outbound.settings'))
const canReadInbound = computed(() => userStore.hasPerm('admin.route.inventory.stock_in'))
const actionAllowed = type => userStore.hasPerm(`admin.inventory.material_outbound.${({
  reverse: 'reverse_audit', 'withdraw-deletion': 'delete', 'approve-deletion': 'delete_approve', 'reject-deletion': 'delete_approve'
})[type] || type}`)
const displayStatus = record => record.deleteRequestedAt ? 'delete-pending' : isPostedOutbound(record) ? 'reviewed' : record.status
const canRejectDeletion = record => Boolean(record?.canRejectDeletion ?? record?.canApproveDeletion)
const isSelectable = record => !record.voidedAt && (record.deleteRequestedAt
  ? record.canApproveDeletion
  : record.canRequestDeletion && (isPostedOutbound(record) || ['draft', 'cancelled'].includes(record.status)))

const recordsForSelectedStore = computed(() => records.value.filter(record => (
  filters.storeId === null
  || String(record.storeId) === String(filters.storeId)
)))

const countStatuses = list => {
  const counts = { draft: 0, reviewed: 0, 'delete-pending': 0, cancelled: 0 }
  for (const record of list) {
    const status = displayStatus(record)
    if (Object.hasOwn(counts, status)) counts[status] += 1
  }
  return counts
}

const statusCount = computed(() => countStatuses(recordsForSelectedStore.value))
const awaitingCompletionCount = computed(() => recordsForSelectedStore.value.filter(record => (
  isPostedOutbound(record) && record.finishedLinked !== false
  && record.finishedInboundStatus === 'draft' && record.finishedInboundNeedsCompletion
)).length)

const storeFilterTabs = computed(() => settings.value.stores.map(store => ({
  id: store.id,
  name: store.name || store.storeName || `门店 ${store.id}`,
  count: records.value.filter(record => String(record.storeId) === String(store.id)).length
})))
const storeScopeLabel = computed(() => (
  storeFilterTabs.value.find(store => String(store.id) === String(filters.storeId))?.name || '全部门店'
))

watch(storeFilterTabs, tabs => {
  if (filters.storeId !== null && !tabs.some(store => String(store.id) === String(filters.storeId))) {
    filters.storeId = null
  }
})

const recordsMatchingFilters = computed(() => {
  const keyword = filters.keyword.trim().toLowerCase()
  return recordsForSelectedStore.value.filter(record => {
    const matchesStart = !filters.startDate || record.documentDate >= filters.startDate
    const matchesEnd = !filters.endDate || record.documentDate <= filters.endDate
    const matchesKeyword = !keyword || [
      record.documentNo,
      relatedFinishedInboundNo(record),
      record.primaryItem?.productName,
      record.primaryItem?.productCode,
      record.remark,
      outboundPurposeLabel(record),
      record.source === 'touch' ? touchProducedQuantityRemark(record.touchProducedQuantity) : '',
      record.createdBy,
      record.storeName,
      record.warehouseName,
      ...detailItems(record).map(item => item.remark)
    ].some(value => String(value || '').toLowerCase().includes(keyword))
    return matchesStart && matchesEnd && matchesKeyword
  })
})
const statusTabs = computed(() => {
  const matches = recordsMatchingFilters.value
  const counts = countStatuses(matches)
  return [
    { value: 'all', label: '全部', count: matches.length },
    ...Object.keys(counts).map(value => ({ value, label: statusLabel(value), count: counts[value] }))
  ]
})
const filteredRecords = computed(() => (
  filters.status === 'all'
    ? recordsMatchingFilters.value
    : recordsMatchingFilters.value.filter(record => displayStatus(record) === filters.status)
))
const recordTableLayout = computed(() => ({
  storageKey: 'inventory-material-outbound-list',
  resizeMode: 'fit',
  minWidth: 64,
  structureKey: JSON.stringify(filteredRecords.value.map(record => record.id))
}))
const listFeedbackTitle = computed(() => {
  if (loading.value) return '正在加载原材料出库记录…'
  if (!recordsLoaded.value) return '未能加载原材料出库记录'
  return hasActiveFilters.value ? '暂无匹配的原材料出库记录' : '暂无原材料出库记录'
})

const selectableRecords = computed(() => filteredRecords.value.filter(isSelectable))
const selectedIdSet = computed(() => new Set(selectedIds.value))
const selectedRecords = computed(() => selectableRecords.value.filter(record => selectedIdSet.value.has(record.id)))
const allSelected = computed(() => (
  selectableRecords.value.length > 0 && selectedRecords.value.length === selectableRecords.value.length
))
const partlySelected = computed(() => selectedRecords.value.length > 0 && !allSelected.value)
const batchMode = computed(() => {
  if (!selectedRecords.value.length) return ''
  if (selectedRecords.value.every(record => record.deleteRequestedAt)) return 'approve'
  if (selectedRecords.value.every(record => !record.deleteRequestedAt)) return 'delete'
  return ''
})
const toggleAll = checked => {
  selectedIds.value = checked ? selectableRecords.value.map(record => record.id) : []
}

watch(selectableRecords, current => {
  const visibleIds = new Set(current.map(record => record.id))
  selectedIds.value = selectedIds.value.filter(id => visibleIds.has(id))
})

const availableWarehouses = computed(() => settings.value.warehouses.filter(warehouse => (
  !settingsForm.defaultStoreId
  || String(warehouse.storeId) === String(settingsForm.defaultStoreId)
)))

const selectedProducts = computed(() => settings.value.products.filter(product => (
  settingsForm.allowedProductIds.some(id => String(id) === String(product.id))
)))

const actionCopy = computed(() => {
  const action = pendingAction.value
  const record = action?.record
  const targets = action?.records || []
  const reviewedCount = targets.filter(isPostedOutbound).length
  const directCount = targets.length - reviewedCount
  const copies = {
    audit: {
      title: '确认审核原材料出库单？',
      message: `审核后将从“${record?.warehouseName || '-'}”按先进先出扣减 ${formatNumber(record?.totalQuantity)} ${record?.primaryItem?.unit || ''}，操作会写入库存流水。`,
      confirm: '确认审核'
    },
    reverse: {
      title: '确认反审核？',
      message: '原材料库存将按原流水回补；关联的未过账成品单将撤回。已审核的成品单须先在「产成品入库」反审核。',
      confirm: '确认反审核'
    },
    cancel: {
      title: '确认作废草稿？',
      message: '草稿尚未扣减库存，作废后可在已作废列表中重新启用。',
      confirm: '确认作废'
    },
    delete: {
      title: reviewedCount === targets.length ? '提交删除申请？' : '确认删除所选单据？',
      message: [
        directCount ? `${directCount} 张当前未审核的单据将处理：从未过账的直接删除，曾过账的作废留档。` : '',
        reviewedCount ? `${reviewedCount} 张已审核单据将提交审批；审批期间成品可提交、不可审核入库。` : ''
      ].join(''),
      confirm: directCount ? '确认删除' : '提交申请'
    },
    'approve-deletion': {
      title: '批准作废所选出库单？',
      message: `将回补 ${targets.length} 张单据的原材料库存，两边原单留档。关联成品单将撤回；已审核的成品单须先反审核。任一单据无法回退时，整批都不会作废。`,
      confirm: '批准作废'
    },
    'reject-deletion': {
      title: '驳回这张出库单的删除申请？',
      message: '库存不变。关联成品单解除审核暂停，已提交的单据不用重提。',
      confirm: '确认驳回'
    },
    'withdraw-deletion': {
      title: '撤销删除申请？',
      message: '单据恢复为已审核，库存不变。关联成品单可继续审核，不用重提。',
      confirm: '撤销删除'
    },
    restart: {
      title: '确认重新启用？',
      message: '单据会恢复为待审核状态，库存不会发生变化。',
      confirm: '重新启用'
    }
  }
  return copies[pendingAction.value?.type] || { title: '', message: '', confirm: '确认' }
})

const destructiveAction = computed(() => (
  ['cancel', 'delete', 'approve-deletion'].includes(pendingAction.value?.type)
))

const formatNumber = value => Number(value || 0).toLocaleString('zh-CN', {
  maximumFractionDigits: 3
})

const statusLabel = status => ({
  draft: '待审核',
  reviewed: '已审核',
  'delete-pending': '删除审核中',
  cancelled: '已作废'
}[status] || status)

function detailItems(record) {
  return Array.isArray(record?.items)
    ? record.items.filter(item => item?.productId || item?.productName)
    : []
}

const detailSummary = (values, fallback = '-') => {
  const uniqueValues = [...new Set(values.map(value => String(value || '').trim()).filter(Boolean))]
  return uniqueValues.length ? uniqueValues.join('、') : fallback
}

const canStartAudit = record => (
  canAuditOutbound.value && record?.status === 'draft' && !record.deleteRequestedAt
)
const hasRowActions = record => (
  canStartAudit(record) || isSelectable(record)
  || (record.status === 'draft' && canEdit.value)
  || (isPostedOutbound(record) && canReverse.value)
  || (record.status === 'cancelled' && !record.voidedAt && canRestart.value)
)

const workflowEventLabel = action => ({
  audited: '审核出库',
  reversed: '反审核',
  deletion_requested: '申请删除',
  deletion_withdrawn: '撤销删除申请',
  deletion_rejected: '驳回删除申请',
  voided: '作废留档'
}[action] || '单据更新')

const outboundRemarks = (record, fallback = '-') => {
  const remark = detailSummary([record?.remark, ...detailItems(record).map(item => item.remark)], '')
  const produced = record?.source === 'touch' ? touchProducedQuantityRemark(record.touchProducedQuantity) : ''
  return [remark, produced].filter(Boolean).join('｜') || fallback
}

const materialSummary = record => detailSummary(
  detailItems(record).map(item => item.productName),
  record?.primaryItem?.productName || '-'
)

const materialSpecificationSummary = record => detailSummary(
  detailItems(record).map(item => item.specification),
  record?.primaryItem?.specification || '-'
)

const resetFilters = () => {
  filters.keyword = ''
  filters.startDate = ''
  filters.endDate = ''
  filters.status = 'all'
  filters.storeId = null
  searchInput.value?.focus()
}

const clearSearch = () => {
  filters.keyword = ''
  searchInput.value?.focus()
}

const loadData = async () => {
  loading.value = true
  loadError.value = ''
  const results = await Promise.allSettled([
    request({ url: '/material-outbounds', method: 'GET', params: { limit: 1000, view: 'admin' } }),
    request({ url: '/material-outbound-settings', method: 'GET' })
  ])
  if (results[0].status === 'fulfilled') {
    records.value = Array.isArray(results[0].value) ? results[0].value : []
    recordsLoaded.value = true
    recordsLoadFailed.value = false
  } else {
    recordsLoadFailed.value = true
    loadError.value = results[0].reason?.response?.data?.message || '原材料出库记录加载失败。'
  }
  if (results[1].status === 'fulfilled') {
    settings.value = results[1].value || settings.value
    settingsLoaded.value = true
  } else if (!loadError.value) {
    loadError.value = results[1].reason?.response?.data?.message || '触屏端配置加载失败。'
  }
  loading.value = false
}

const openSettings = () => {
  if (!canSettings.value) return
  const store = settings.value.stores.find(store => String(store.id) === String(settings.value.defaultStoreId))
  settingsForm.defaultStoreId = store?.id ?? null
  settingsForm.defaultWarehouseId = store ? settings.value.defaultWarehouseId ?? null : null
  settingsForm.allowedProductIds = [...(settings.value.allowedProductIds || [])]
  settingsForm.defaultProductId = settings.value.defaultProductId ?? null
  settingsForm.showCurrentStock = settings.value.showCurrentStock !== false
  settingsForm.allowInsufficientDraft = settings.value.allowInsufficientDraft !== false
  settingsError.value = ''
  settingsVisible.value = true
}

const saveSettings = async () => {
  if (!canSettings.value) return
  settingsError.value = ''
  if (!settingsForm.defaultStoreId || !settingsForm.defaultWarehouseId) {
    settingsError.value = '请选择默认门店和默认仓库。'
    return
  }
  if (settingsForm.allowedProductIds.length === 0) {
    settingsError.value = '请至少选择一种触屏端可操作原材料。'
    return
  }
  if (!settingsForm.defaultProductId) {
    settingsError.value = '请选择默认原材料。'
    return
  }

  settingsSaving.value = true
  try {
    const response = await request({
      url: '/material-outbound-settings',
      method: 'PUT',
      data: {
        ...settingsForm,
        deductionStrategy: 'fifo'
      }
    })
    settings.value = response.settings || settings.value
    settingsVisible.value = false
    window.dispatchEvent(new CustomEvent('refresh-material-outbounds'))
  } catch (error) {
    settingsError.value = error?.response?.data?.message || '触屏端设置保存失败。'
  } finally {
    settingsSaving.value = false
  }
}

const refreshDetail = async record => {
  const currentLoad = ++detailLoad
  const id = String(record.id)
  const latest = await request.get(`/material-outbounds/${id}`, { params: { view: 'admin' } })
  if (currentLoad !== detailLoad || String(detailRecord.value?.id) !== id) return null
  if (!latest || String(latest.id) !== id) throw new Error('未能读取最新出库单。')
  detailRecord.value = latest
  records.value = records.value.map(item => String(item.id) === id ? latest : item)
  return latest
}

const openDetail = (record, fetchLatest = true) => {
  if (auditLoading.value) return
  detailLoad += 1
  closeAuditSlider()
  detailActionError.value = ''
  detailRecord.value = record
  if (fetchLatest && record.id) {
    // The row snapshot remains readable if the extra history cannot be loaded.
    void refreshDetail(record).catch(() => {})
  }
}

const openCreateOutbound = () => {
  if (canCreate.value) router.push({ name: 'admin-inventory-material-outbound-new' })
}

const requestAction = (type, record) => {
  if (!actionAllowed(type) || actionLoading.value) return
  if (type === 'audit') {
    if (!canStartAudit(record) || auditLoading.value || auditPreparing.value) return
    pendingAction.value = null
    openDetail(record, false)
    void handleAuditOrder()
    return
  }
  if (type === 'edit') {
    if (record.status === 'draft' && !record.deleteRequestedAt) {
      router.push({ name: 'admin-inventory-material-outbound-edit', params: { id: record.id } })
    }
    return
  }
  if (type === 'reject-deletion' && (!record.deleteRequestedAt || !canRejectDeletion(record))) return
  if (type === 'restart' && record.voidedAt) return
  actionError.value = ''
  actionReason.value = ''
  pendingAction.value = { type, record, records: [record] }
  if (type === 'reject-deletion') nextTick(() => actionReasonInput.value?.focus())
}

const requestBatchAction = () => {
  if (!batchMode.value || actionLoading.value || loading.value) return
  actionError.value = ''
  pendingAction.value = {
    type: batchMode.value === 'approve' ? 'approve-deletion' : 'delete',
    records: [...selectedRecords.value]
  }
}

const closeDetail = () => {
  if (auditLoading.value) return
  detailLoad += 1
  closeAuditSlider()
  detailActionError.value = ''
  detailRecord.value = null
  if (route.name === 'admin-inventory-material-outbounds' && route.query.documentId) {
    const { documentId, documentNo, ...query } = route.query
    router.replace({ query })
  }
}

const hasAuditVersion = record => Number.isSafeInteger(record?.version) && record.version >= 0

const handleAuditOrder = async () => {
  const record = detailRecord.value
  if (!canStartAudit(record) || auditLoading.value || auditPreparing.value) return
  detailActionError.value = ''
  const currentPreparation = ++auditPreparation
  auditPreparing.value = true
  try {
    const latest = await refreshDetail(record)
    if (currentPreparation !== auditPreparation || !latest) return
    if (!canStartAudit(latest)) {
      detailActionError.value = '单据已更新，当前状态不能审核。'
      return
    }
    if (!hasAuditVersion(latest)) {
      detailActionError.value = '未能取得出库单版本，请刷新后重新审核。'
      return
    }
    auditVersion.value = latest.version
    auditPurpose.value = isOutboundPurpose(latest.purpose) ? latest.purpose : ''
    auditSlideValue.value = 0
    auditSlideVisible.value = true
    void nextTick(() => auditChoicePanel.value?.querySelector(auditPurpose.value ? 'input:checked' : 'input')?.focus())
  } catch (error) {
    if (currentPreparation === auditPreparation) {
      detailActionError.value = error?.response?.data?.message || '未能核对最新单据，请重试。'
    }
  } finally {
    if (currentPreparation === auditPreparation) auditPreparing.value = false
  }
}

const resetAuditSelection = () => {
  auditSlideValue.value = 0
  auditSlideVisible.value = false
  auditPurpose.value = ''
  auditVersion.value = null
}

const closeAuditSlider = () => {
  if (auditLoading.value) return
  auditPreparation += 1
  auditPreparing.value = false
  resetAuditSelection()
}

const handleAuditSlideRelease = async () => {
  if (auditLoading.value || !auditSlideVisible.value || !isOutboundPurpose(auditPurpose.value)) return
  if (auditSlideValue.value < 95) {
    auditSlideValue.value = 0
    return
  }

  auditSlideValue.value = 100
  const record = detailRecord.value
  if (!canStartAudit(record) || !hasAuditVersion(record) || record.version !== auditVersion.value) {
    closeAuditSlider()
    detailActionError.value = '单据已更新，请重新核对审核内容。'
    return
  }

  auditLoading.value = true
  detailLoad += 1
  detailActionError.value = ''
  try {
    const response = await request({
      url: `/material-outbounds/${record.id}/audit`,
      method: 'POST',
      data: { purpose: auditPurpose.value, version: auditVersion.value }
    })
    await loadData()
    const updatedRecord = response?.materialOutbound || response
    detailRecord.value = updatedRecord?.id ? updatedRecord : records.value.find(
      item => String(item.id) === String(record.id)
    ) || record
    resetAuditSelection()
    actionNotice.value = response?.message || '原材料出库审核完成。'
    window.dispatchEvent(new CustomEvent('refresh-material-outbounds'))
  } catch (error) {
    if (error?.response?.data?.code === 'OUTBOUND_VERSION_CONFLICT') {
      resetAuditSelection()
      try {
        const latest = await refreshDetail(record)
        detailActionError.value = canStartAudit(latest)
          ? '单据已更新，请核对最新内容后重新审核。' : '单据已更新，当前状态不能审核。'
      } catch {
        detailActionError.value = '单据已更新，暂未能刷新详情，请重新打开核对。'
      }
      void nextTick(() => auditStartButton.value?.focus())
    } else {
      auditSlideValue.value = 0
      detailActionError.value = error?.response?.data?.message || '审核失败，请检查原材料库存后重试。'
    }
  } finally {
    auditLoading.value = false
  }
}

const confirmAuditByKeyboard = () => {
  if (!isOutboundPurpose(auditPurpose.value)) return
  auditSlideValue.value = 100
  return handleAuditSlideRelease()
}

const executeAction = async () => {
  const action = pendingAction.value
  if (!action || !actionAllowed(action.type) || actionLoading.value) return
  if (action.type === 'reject-deletion' && !actionReason.value.trim()) {
    actionError.value = '请填写驳回原因。'
    actionReasonInput.value?.focus()
    return
  }
  actionLoading.value = true
  actionError.value = ''
  actionNotice.value = ''
  try {
    const ids = action.records.map(record => record.id)
    const id = action.record?.id
    const requests = {
      reverse: { url: `/material-outbounds/${id}/audit`, method: 'DELETE' },
      cancel: { url: `/material-outbounds/${id}`, method: 'DELETE' },
      restart: { url: `/material-outbounds/${id}/restart`, method: 'POST' },
      delete: {
        url: '/material-outbounds/deletion-requests',
        method: 'POST',
        data: { ids, reviewedIds: action.records.filter(isPostedOutbound).map(record => record.id) }
      },
      'withdraw-deletion': { url: `/material-outbounds/${id}/deletion-request`, method: 'DELETE' },
      'reject-deletion': { url: `/material-outbounds/${id}/deletion-rejection`, method: 'POST', data: { reason: actionReason.value.trim() } },
      'approve-deletion': { url: '/material-outbounds/deletion-approvals', method: 'POST', data: { ids } }
    }
    const response = await request(requests[action.type])
    const handledIds = new Set(ids)
    selectedIds.value = selectedIds.value.filter(selectedId => !handledIds.has(selectedId))
    pendingAction.value = null
    closeDetail()
    actionNotice.value = [
      response?.deletedCount ? `已删除 ${response.deletedCount} 张单据` : '',
      response?.voidedCount ? `已作废留档 ${response.voidedCount} 张单据` : '',
      response?.requestedCount ? `已提交 ${response.requestedCount} 张删除申请` : ''
    ].filter(Boolean).join('，') || response?.message || ''
    await loadData()
    window.dispatchEvent(new CustomEvent('refresh-material-outbounds'))
  } catch (error) {
    actionError.value = error?.response?.data?.message || '操作失败，请重试。'
  } finally {
    actionLoading.value = false
  }
}

watch(
  () => settingsForm.defaultStoreId,
  () => {
    if (
      settingsForm.defaultWarehouseId
      && !availableWarehouses.value.some(
        item => String(item.id) === String(settingsForm.defaultWarehouseId)
      )
    ) {
      settingsForm.defaultWarehouseId = null
    }
  }
)

watch(
  () => [...settingsForm.allowedProductIds],
  () => {
    if (
      settingsForm.defaultProductId
      && !settingsForm.allowedProductIds.some(
        id => String(id) === String(settingsForm.defaultProductId)
      )
    ) {
      settingsForm.defaultProductId = settingsForm.allowedProductIds[0] ?? null
    }
  }
)

let notificationLoad = 0
const savedHandoffKinds = new Set(['created', 'updated'])
const savedHandoffIdPattern = /^[1-9]\d*$/

const consumeSavedHandoff = () => {
  if (route.name !== 'admin-inventory-material-outbounds' || typeof window === 'undefined') return null
  const currentState = window.history?.state
  const kind = currentState?.materialOutboundSaved
  const id = String(currentState?.materialOutboundSavedId || '')
  if (!savedHandoffKinds.has(kind) || !savedHandoffIdPattern.test(id)) return null

  const remainingState = { ...currentState }
  delete remainingState.materialOutboundSaved
  delete remainingState.materialOutboundSavedId
  try {
    window.history.replaceState(remainingState, '', window.location.href)
  } catch {
    return null
  }
  return { kind, id }
}

const applySavedHandoff = handoff => {
  if (!handoff || String(route.query.documentId || '') !== handoff.id) return
  saveNotice.value = {
    id: handoff.id,
    title: handoff.kind === 'created' ? '出库草稿已保存' : '草稿修改已保存',
    message: '等待审核，库存尚未扣减。'
  }
  window.clearTimeout(saveNoticeTimer)
  saveNoticeTimer = window.setTimeout(() => { saveNotice.value = null }, 6500)
}

const openNotifiedDocument = async id => {
  const requestNumber = ++notificationLoad
  if (route.name !== 'admin-inventory-material-outbounds' || !/^\d+$/.test(String(id))) return
  try {
    const record = await request({ url: `/material-outbounds/${id}`, method: 'GET', params: { view: 'admin' } })
    if (requestNumber !== notificationLoad) return
    records.value = records.value.map(item => item.id === record.id ? record : item)
    openDetail(record, false)
  } catch (error) {
    if (requestNumber === notificationLoad) {
      actionNotice.value = error?.response?.data?.message || '无法打开通知对应的单据。'
    }
  }
}

watch(() => route.query.documentId, openNotifiedDocument)
watch([() => route.query.settings, settingsLoaded], ([target, loaded]) => {
  if (route.name === 'admin-inventory-material-outbounds' && loaded && target === 'touch') openSettings()
})
onMounted(() => {
  applySavedHandoff(consumeSavedHandoff())
  loadData()
  openNotifiedDocument(route.query.documentId)
})

onBeforeUnmount(() => window.clearTimeout(saveNoticeTimer))

defineExpose({ reload: loadData })
</script>

<style scoped>
.outbound-page {
  --accent: #0d6954;
  --accent-rgb: 13, 105, 84;
  --accent-dark: #095744;
  --accent-soft: #e8f5ef;
  --accent-border: #a9d8c6;
  --panel-bg: #fff;
  --border: #d7e4de;
  --border-strong: #bacbc3;
  --text: #183128;
  --text-secondary: #526578;
  color: var(--text);
}

* {
  box-sizing: border-box;
}

button,
input,
select {
  font: inherit;
}

svg {
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.filter-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px 9px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--border);
}

.secondary-filter-row {
  min-height: 42px;
  padding-block: 5px;
}

.date-filters,
.toolbar-actions,
.row-actions,
.modal-footer,
.modal-footer > div,
.confirm-actions {
  display: flex;
  align-items: center;
  gap: 9px;
}

.date-filters {
  min-width: 0;
}

.toolbar-actions {
  flex-wrap: wrap;
  gap: 6px;
  margin-inline-start: auto;
}

.filter-field {
  display: flex;
  min-width: 0;
  max-width: 100%;
  align-items: center;
  gap: 7px;
}

.filter-field > span {
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}

.filter-tabs {
  display: flex;
  min-width: 0;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
}

.filter-tabs button {
  display: inline-flex;
  min-height: 28px;
  flex: 0 0 auto;
  align-items: center;
  gap: 5px;
  padding: 0 7px;
  color: var(--text-secondary);
  background: transparent;
  border: 1px solid transparent;
  border-radius: 5px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 650;
  white-space: nowrap;
}

.filter-tabs button:hover,
.filter-tabs button.active {
  color: var(--accent-dark);
  background: var(--accent-soft);
}

.filter-tabs button.active {
  border-color: var(--accent-border);
}

.filter-tabs small {
  min-width: 19px;
  padding: 2px 5px;
  background: #edf2ef;
  border-radius: 999px;
  font-size: 10px;
  font-variant-numeric: tabular-nums;
  text-align: center;
}

.filter-tabs button.active small {
  background: #d5ecdf;
}

.search-field {
  display: flex;
  height: 34px;
  flex: 1 1 194px;
  min-width: min(174px, 100%);
  max-width: 460px;
  align-items: center;
  gap: 8px;
  padding: 0 8px 0 10px;
  color: var(--text-secondary);
  background: var(--panel-bg);
  border: 1px solid var(--border-strong);
  border-radius: 6px;
}

.search-field > svg {
  flex: 0 0 auto;
  pointer-events: none;
}

.search-field input {
  flex: 1;
  min-width: 0;
  padding: 0;
  color: var(--text);
  background: transparent;
  border: 0;
  outline: none;
  font-size: 13px;
}

.search-field input::placeholder {
  color: var(--text-secondary);
}

.search-field input::-webkit-search-cancel-button {
  appearance: none;
}

.search-field:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 2px var(--accent-soft);
}

.search-field input:focus-visible {
  outline: none;
}

.clear-search {
  display: grid;
  width: 26px;
  height: 26px;
  flex: 0 0 26px;
  place-items: center;
  padding: 0;
  color: var(--text-secondary);
  background: transparent;
  border: 0;
  border-radius: 4px;
  cursor: pointer;
}

.clear-search:hover {
  background: #eef2f6;
}

.store-filter {
  flex: 0 1 184px;
}

.store-filter select,
.date-filters input {
  height: 34px;
  min-width: 0;
  padding: 0 7px;
  color: var(--text);
  background: var(--panel-bg);
  border: 1px solid var(--border-strong);
  border-radius: 6px;
  font-size: 13px;
}

.store-filter select {
  width: 100%;
  text-overflow: ellipsis;
}

.date-filters input { width: 116px; }

.settings-modal select {
  height: 38px;
  color: #344054;
  background: #fff;
  border: 1px solid #cbd5e1;
  border-radius: 5px;
  outline: none;
}

.filter-row .button,
.batch-actions .button,
.list-feedback .button,
.load-error .button {
  height: 34px;
  gap: 5px;
  padding-inline: 9px;
  font-size: 12px;
}

.filter-row .button.is-filtered {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.button {
  display: inline-flex;
  height: 38px;
  align-items: center;
  justify-content: center;
  padding: 0 15px;
  border: 1px solid transparent;
  border-radius: 5px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 650;
  white-space: nowrap;
  transition: background 0.18s ease, border-color 0.18s ease,
    color 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease;
}

.button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.button.primary {
  color: #fff;
  background: var(--accent, #0f9f78);
  border-color: var(--accent, #0f9f78);
  box-shadow: 0 2px 5px rgba(var(--accent-rgb, 15, 159, 120), 0.18);
}

.button.primary:hover:not(:disabled) {
  background: var(--accent-dark, #08745a);
  border-color: var(--accent-dark, #08745a);
  box-shadow: 0 4px 12px rgba(var(--accent-rgb, 15, 159, 120), 0.24);
  transform: translateY(-1px);
}

.button.secondary {
  color: #475569;
  background: #fff;
  border-color: #cbd5e1;
}

.button.secondary:hover:not(:disabled) {
  color: var(--accent-dark, #08745a);
  background: var(--accent-soft, #e9f8f3);
  border-color: var(--accent-border, #a9e5d2);
}

.button.danger {
  color: #fff;
  background: #ef4444;
  border-color: #ef4444;
}

.button.danger:hover:not(:disabled) {
  background: #dc2626;
  border-color: #dc2626;
  box-shadow: 0 4px 12px rgba(239, 68, 68, 0.24);
}

button:focus-visible,
input:focus-visible,
select:focus-visible {
  outline: 2px solid var(--accent, #0f9f78);
  outline-offset: 2px;
}

.stats-grid {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px 12px;
  color: var(--text);
  background: #f5faf7;
  border: 1px solid var(--border);
  border-radius: 9px;
}

.stats-scope {
  display: flex;
  max-width: min(28%, 210px);
  align-items: center;
  gap: 6px;
}

.stats-scope strong {
  flex: none;
  font-size: 13px;
}

.stats-scope span {
  overflow: hidden;
  color: var(--text-secondary);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stats-grid dl {
  display: grid;
  min-width: 0;
  flex: 1;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin: 0;
}

.stats-grid dl > div {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 10px;
  padding: 0 12px;
  border-inline-start: 1px solid var(--border);
}

.stats-grid dt {
  color: var(--text-secondary);
  font-size: 12px;
}

.stats-grid dd {
  margin: 0;
  font-size: 19px;
  font-variant-numeric: tabular-nums;
  font-weight: 750;
}

.warning-text {
  color: #b45309;
}

.success-text {
  color: var(--accent-dark);
}

.batch-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 7px 12px;
  padding: 6px 12px;
  background: #f2faf6;
  border-bottom: 1px solid var(--border);
}

.selection-copy,
.batch-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 9px;
}

.selection-copy {
  color: var(--text-secondary);
  font-size: 12px;
}

.selection-count {
  color: var(--accent-dark);
}

.batch-actions .button.danger {
  color: #a02c24;
  background: #fff;
  border-color: #edc5c0;
  box-shadow: none;
}

.batch-actions .button.danger:hover:not(:disabled) {
  background: #fff0ee;
  border-color: #e0a69f;
}

.action-notice {
  padding: 8px 12px;
  color: #08745a;
  background: #f1faf7;
  border-bottom: 1px solid var(--border);
  font-size: 13px;
}

.outbound-save-notice {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 3px 9px;
  padding: 8px 12px;
  color: var(--accent-dark);
  background: #eef9f4;
  border-bottom: 1px solid var(--accent-border);
  font-size: 13px;
  line-height: 1.45;
}

.outbound-save-notice strong { font-weight: 750; }
.outbound-save-notice span { color: #3d6757; }

.detail-save-notice {
  margin: -4px -2px 10px;
  border: 1px solid var(--accent-border);
  border-radius: 7px;
}

.confirm-modal .confirm-error {
  color: #b42318;
}

.load-error,
.form-error {
  padding: 10px 13px;
  color: #b42318;
  background: #fff1f0;
  border-bottom: 1px solid #fecaca;
  font-size: 12px;
}

.load-error {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px 12px;
  padding-block: 6px;
}

.load-error > span,
.action-notice { overflow-wrap: anywhere; }

.list-feedback {
  flex: 1 0 auto;
}

.records-footer strong { color: var(--text); }

.workbench-table {
  min-width: 920px;
  table-layout: fixed;
}

.workbench-table th {
  font-size: 12px;
  font-weight: 650;
  text-align: left;
}

.workbench-table td {
  overflow: hidden;
  color: #344b43;
  border-bottom: 1px solid #edf2ef;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workbench-table col[data-column-key='selection'] { width: 36px; }
.workbench-table col[data-column-key='document'] { width: 16%; }
.workbench-table col[data-column-key='material'] { width: 13%; }
.workbench-table col[data-column-key='location'] { width: 10.5%; }
.workbench-table col[data-column-key='quantity'] { width: 8.5%; }
.workbench-table col[data-column-key='finished-inbound'] { width: 13%; }
.workbench-table col[data-column-key='status'] { width: 13.5%; }
.workbench-table col[data-column-key='actions'] { width: 150px; }

.workbench-table .selection-column {
  padding: 0;
  text-align: center;
}

.selection-column input {
  display: block;
  width: 18px;
  height: 18px;
  margin: auto;
  accent-color: var(--accent-dark);
  cursor: pointer;
}

.selection-column input:disabled {
  cursor: not-allowed;
}

.workbench-table .number {
  font-variant-numeric: tabular-nums;
  text-align: right;
}

.workbench-table .quantity {
  color: var(--text);
  font-weight: 750;
}

.quantity small {
  color: var(--text-secondary);
  font-weight: 500;
}

.document-cell,
.finished-cell,
.material-cell,
.location-cell,
.review-cell {
  display: flex;
  min-width: 0;
  flex-direction: column;
  align-items: flex-start;
  gap: 2px;
  line-height: 1.25;
}

.document-cell small,
.finished-cell strong,
.finished-cell small,
.material-cell strong,
.material-cell small,
.location-cell strong,
.location-cell small,
.review-cell small {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
}

.document-cell small,
.finished-cell small,
.material-cell small,
.location-cell small,
.review-cell small:not(.warning-text) {
  color: var(--text-secondary);
  font-size: 11px;
}

.review-cell { margin-top: 2px; }
.review-cell small { font-size: 11px; }
.finished-cell strong { font-weight: 650; }
.muted { color: var(--text-secondary); }

.document-link {
  max-width: 100%;
  padding: 0;
  overflow: hidden;
  color: var(--accent-dark);
  background: transparent;
  border: 0;
  cursor: pointer;
  font-weight: 750;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.document-link:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
}

.workbench-table .remark-cell {
  color: var(--text-secondary);
}

.status-badge {
  display: inline-flex;
  min-height: 22px;
  align-items: center;
  padding: 0 7px;
  color: #465c54;
  background: #edf2ef;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 700;
}

.status-draft {
  color: #a4510b;
  background: #fff3df;
}

.status-reviewed {
  color: var(--accent-dark);
  background: var(--accent-soft);
}

.status-delete-pending {
  color: #a02c24;
  background: #fff0ee;
}

.status-cancelled {
  color: #526073;
  background: #f1f2f4;
}

.workbench-table .actions-column {
  text-align: center;
}

.record-row {
  cursor: pointer;
}

.row-actions {
  justify-content: center;
  gap: 4px;
}

.row-actions button {
  min-height: 30px;
  padding: 0 5px;
  color: #41574d;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 5px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 650;
  white-space: nowrap;
}

.row-actions button:hover:not(:disabled) { background: #edf2ef; }
.row-actions button:disabled { opacity: .55; cursor: not-allowed; }

.row-actions .audit-action {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.row-actions .audit-action:hover:not(:disabled) { background: #d5ecdf; }

.row-actions .approve-action,
.row-actions .delete-action {
  color: #a02c24;
}

.row-actions .approve-action {
  background: #fff0ee;
  border-color: #edc5c0;
}

.row-actions .approve-action:hover:not(:disabled),
.row-actions .delete-action:hover:not(:disabled) {
  background: #ffebe8;
}

.modal-layer {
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
  position: fixed;
  inset: 0;
  z-index: 2147482500;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  color: var(--text);
  background: rgba(15, 23, 42, 0.46);
  backdrop-filter: blur(1px);
  animation: outbound-modal-fade 0.18s ease;
}

.settings-modal,
.detail-modal {
  display: flex;
  width: min(780px, calc(100vw - 48px));
  max-height: calc(100vh - 48px);
  flex-direction: column;
  overflow: hidden;
  color: var(--text);
  background: #f4f7f8;
  border: 1px solid #dbe3ea;
  border-radius: 8px;
  box-shadow: 0 24px 70px rgba(15, 23, 42, 0.24);
  animation: outbound-modal-enter 0.2s ease;
}

.detail-modal {
  width: min(680px, calc(100vw - 48px));
}

.modal-header {
  display: flex;
  min-height: 78px;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 14px 20px;
  background: #fff;
  border-bottom: 1px solid #dfe5ec;
}

.modal-title-wrap {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 12px;
}

.modal-title-icon {
  display: inline-flex;
  width: 40px;
  height: 40px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-radius: 7px;
}

.modal-title-icon svg {
  width: 21px;
  height: 21px;
}

.modal-title-copy {
  min-width: 0;
}

.modal-eyebrow {
  color: var(--accent-dark);
  font-size: 11px;
  font-weight: 750;
}

.modal-header h2 {
  margin: 3px 0 2px;
  overflow: hidden;
  color: var(--text);
  font-size: 18px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.modal-header p {
  margin: 0;
  overflow: hidden;
  color: var(--text-secondary);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.modal-close-button {
  display: inline-flex;
  width: 34px;
  height: 34px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: #68758a;
  background: transparent;
  border: 0;
  border-radius: 5px;
  cursor: pointer;
  transition: color 0.18s ease, background 0.18s ease;
}

.modal-close-button:hover {
  color: #273245;
  background: #f0f3f6;
}

.modal-close-button svg {
  width: 20px;
  height: 20px;
}

.settings-body,
.detail-body {
  min-height: 0;
  flex: 1;
  overflow-y: auto;
  padding: 16px;
}

.settings-section {
  overflow: hidden;
  background: #fff;
  border: 1px solid #dfe5ec;
  border-radius: 7px;
}

.settings-section + .settings-section {
  margin-top: 13px;
}

.section-heading {
  padding: 12px 14px;
  border-bottom: 1px solid #e5eaf0;
}

.section-heading h3 {
  margin: 0;
  font-size: 14px;
}

.section-heading p {
  margin: 4px 0 0;
  color: #8a96a8;
  font-size: 11px;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  padding: 14px;
}

.form-grid label,
.default-product-field {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 7px;
}

.form-grid label > span,
.default-product-field > span {
  color: #596579;
  font-size: 12px;
  font-weight: 650;
}

.settings-modal select {
  width: 100%;
  padding: 0 10px;
}

.product-options {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 9px;
  max-height: 230px;
  overflow-y: auto;
  padding: 14px;
}

.product-options label {
  position: relative;
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 9px;
  padding: 11px;
  background: #f8fafc;
  border: 1px solid #dfe5ec;
  border-radius: 6px;
  cursor: pointer;
}

.product-options input {
  position: absolute;
  opacity: 0;
}

.checkbox-mark {
  width: 17px;
  height: 17px;
  flex: 0 0 auto;
  background: #fff;
  border: 1.5px solid #aeb9c7;
  border-radius: 4px;
}

.product-options input:checked + .checkbox-mark {
  background: var(--accent, #0f9f78);
  border-color: var(--accent, #0f9f78);
  box-shadow: inset 0 0 0 3px #fff;
}

.product-options input:focus-visible + .checkbox-mark,
.switch-line input:focus-visible + .switch-control {
  outline: 2px solid var(--accent, #0f9f78);
  outline-offset: 2px;
}

.product-options label > span:last-child {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}

.product-options strong,
.product-options small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.product-options strong {
  font-size: 13px;
}

.product-options small {
  color: #7a8698;
  font-size: 11px;
}

.products-empty {
  grid-column: 1 / -1;
  padding: 28px;
  color: #8a96a8;
  text-align: center;
}

.default-product-field {
  padding: 0 14px 14px;
}

.compact-section {
  padding-bottom: 3px;
}

.switch-line,
.readonly-line {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border-bottom: 1px solid #edf1f5;
}

.switch-line {
  cursor: pointer;
}

.switch-line input {
  position: absolute;
  opacity: 0;
}

.switch-control {
  position: relative;
  width: 35px;
  height: 20px;
  flex: 0 0 auto;
  background: #cbd5e1;
  border-radius: 999px;
}

.switch-control::after {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 14px;
  height: 14px;
  content: '';
  background: #fff;
  border-radius: 50%;
  transition: transform 0.18s ease;
}

.switch-line input:checked + .switch-control {
  background: var(--accent, #0f9f78);
}

.switch-line input:checked + .switch-control::after {
  transform: translateX(15px);
}

.switch-line > span:last-child {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.switch-line strong,
.readonly-line strong {
  font-size: 12px;
}

.switch-line small,
.readonly-line span {
  color: #7a8698;
  font-size: 11px;
}

.readonly-line {
  justify-content: space-between;
}

.form-error {
  margin-top: 13px;
  border: 1px solid #fecaca;
  border-radius: 6px;
}

.modal-footer {
  justify-content: flex-end;
  min-height: 68px;
  padding: 13px 18px;
  background: #fff;
  border-top: 1px solid #dfe5ec;
}

.settings-footer {
  justify-content: space-between;
}

.footer-hint {
  margin: 0;
  color: var(--text-muted);
  font-size: 12px;
}

.modal-footer-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 9px;
  margin-left: auto;
}

.modal-footer-actions .button,
.confirm-actions .button {
  min-width: 106px;
}

.detail-status-line {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 13px 14px;
  background: #fff;
  border: 1px solid #dfe5ec;
  border-radius: 7px;
}

.detail-status-line > span:not(.status-badge) {
  color: #7a8698;
  font-size: 12px;
}

.detail-status-line > span.warning-text {
  color: #b45309;
}

.detail-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  margin: 13px 0 0;
  overflow: hidden;
  background: #fff;
  border: 1px solid #dfe5ec;
  border-radius: 7px;
}

.detail-grid > div {
  min-width: 0;
  padding: 13px 15px;
  border-right: 1px solid #edf1f5;
  border-bottom: 1px solid #edf1f5;
}

.detail-grid > div:nth-child(2n) {
  border-right: 0;
}

.detail-grid .wide {
  grid-column: 1 / -1;
  border-right: 0;
}

.detail-grid dt {
  margin-bottom: 5px;
  color: #8a96a8;
  font-size: 11px;
}

.detail-grid dd {
  margin: 0;
  color: #283548;
  font-size: 13px;
  font-weight: 650;
}

.inbound-record-link {
  color: var(--accent-dark);
  text-decoration: underline;
  overflow-wrap: anywhere;
}

.workflow-history {
  margin-top: 13px;
  padding: 10px 13px;
  border: 1px solid #dfe5ec;
  border-radius: 7px;
  background: #fff;
  color: #283548;
  font-size: 12px;
}

.workflow-history summary { cursor: pointer; font-weight: 650; }
.workflow-history ol { margin: 8px 0 0; padding-inline-start: 20px; }
.workflow-history li + li { margin-top: 5px; }
.workflow-history span { margin-inline-start: 6px; color: #526372; }
.workflow-history p { margin: 2px 0 0; overflow-wrap: anywhere; }

.audit-choice {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 14px 0 0;
  padding: 9px;
  border: 1px solid #dfe5ec;
  border-radius: 7px;
}

.audit-choice legend {
  padding: 0 5px;
  color: #283548;
  font-size: 13px;
  font-weight: 650;
}

.audit-choice label {
  display: flex;
  flex: 1 1 225px;
  gap: 8px;
  align-items: flex-start;
  padding: 8px;
  color: #283548;
  background: #fff;
  border: 1px solid #dfe5ec;
  border-radius: 5px;
  cursor: pointer;
}

.audit-choice label:has(:checked) {
  background: #e9f8f3;
  border-color: #95c8b8;
}

.audit-choice input { accent-color: var(--accent-dark); }
.audit-choice small { display: block; margin-top: 3px; color: #526372; }

.detail-footer {
  justify-content: space-between;
}

.detail-action-error {
  margin: 0 18px 12px;
  padding: 9px 11px;
  color: #b42318;
  background: #fff6f6;
  border: 1px solid #fecaca;
  border-radius: 6px;
  font-size: 12px;
}

.audit-slide-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.audit-slide-track {
  --audit-slide-progress: 0;
  position: relative;
  width: 250px;
  max-width: calc(100vw - 150px);
  height: 42px;
  overflow: hidden;
  background: #eef2f3;
  border: 1px solid #cbd5e1;
  border-radius: 7px;
  box-shadow: inset 0 1px 3px rgba(15, 23, 42, 0.1);
}

.audit-slide-progress {
  position: absolute;
  inset: 0 auto 0 0;
  width: calc(var(--audit-slide-progress) * 1%);
  background: linear-gradient(90deg, #a9e5d2, #0f9f78);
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
  color: #596579;
  font-size: 12px;
  font-weight: 650;
  letter-spacing: 0;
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
  height: 36px;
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
  height: 36px;
  background: transparent;
}

.audit-slide-input::-webkit-slider-thumb {
  width: 36px;
  height: 36px;
  margin-top: 0;
  appearance: none;
  -webkit-appearance: none;
  background: #fff;
  border: 1px solid #c7d0da;
  border-radius: 6px;
  box-shadow: 0 2px 7px rgba(15, 23, 42, 0.24);
}

.audit-slide-input::-moz-range-track {
  height: 36px;
  background: transparent;
  border: 0;
}

.audit-slide-input::-moz-range-progress {
  height: 36px;
  background: transparent;
}

.audit-slide-input::-moz-range-thumb {
  width: 34px;
  height: 34px;
  background: #fff;
  border: 1px solid #c7d0da;
  border-radius: 6px;
  box-shadow: 0 2px 7px rgba(15, 23, 42, 0.24);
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
  border-radius: 5px;
  cursor: pointer;
}

.audit-slide-cancel:hover:not(:disabled) {
  color: #dc3545;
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

.confirm-layer {
  z-index: 2147483000;
}

.confirm-modal {
  width: min(400px, calc(100vw - 40px));
  padding: 26px;
  color: var(--text);
  text-align: center;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 7px;
  box-shadow: 0 24px 70px rgba(15, 23, 42, 0.25);
  animation: outbound-modal-enter 0.2s ease;
}

.confirm-icon {
  display: inline-flex;
  width: 46px;
  height: 46px;
  align-items: center;
  justify-content: center;
  color: #fff;
  background: #f59e0b;
  border-radius: 50%;
  font-size: 23px;
  font-weight: 850;
}

.confirm-icon.danger {
  background: #dc2626;
}

.confirm-modal h3 {
  margin: 14px 0 8px;
  font-size: 18px;
}

.confirm-modal p {
  margin: 0;
  color: #667085;
  line-height: 1.7;
  font-size: 13px;
}

.action-reason { display: grid; gap: 6px; margin-top: 14px; text-align: left; font-size: 13px; font-weight: 650; }
.action-reason em { color: #b4232c; font-style: normal; }
.action-reason textarea {
  width: 100%;
  min-height: 66px;
  padding: 7px 9px;
  border: 1px solid #b8c8cf;
  border-radius: 5px;
  color: #253544;
  font: inherit;
  font-weight: 400;
  resize: vertical;
}
.action-reason textarea:focus-visible { outline: 2px solid #0d6954; outline-offset: 1px; }

.confirm-actions {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  margin-top: 20px;
}

@keyframes outbound-modal-fade {
  from { opacity: 0; }
  to { opacity: 1; }
}

@keyframes outbound-modal-enter {
  from {
    opacity: 0;
    transform: translateY(12px) scale(0.985);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

@media (max-width: 700px) {
  .stats-grid {
    align-items: stretch;
    flex-direction: column;
    gap: 6px;
    padding: 8px 10px;
  }

  .stats-scope { max-width: none; }

  .stats-grid dl {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    row-gap: 5px;
  }

  .stats-grid dl > div { justify-content: space-between; gap: 6px; padding-inline: 8px; }
  .stats-grid dl > div:nth-child(odd) { border-inline-start: 0; padding-inline-start: 0; }
  .stats-grid dd { font-size: 17px; }

  .filter-row { padding-inline: 10px; }

  .search-field {
    flex-basis: 100%;
  }

  .store-filter { flex: 1 1 100%; }

  .date-filters {
    display: grid;
    width: 100%;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .date-filters .filter-field {
    display: grid;
    gap: 4px;
  }

  .date-filters input {
    width: 100%;
  }

  .status-filter { align-items: flex-start; }
  .status-filter > span { padding-block-start: 9px; }

  .search-field,
  .store-filter select,
  .date-filters input,
  .filter-row .button,
  .filter-tabs button,
  .batch-actions .button,
  .load-error .button,
  .list-feedback .button { min-height: 36px; }

  .row-actions button { min-height: 36px; }

  .form-grid,
  .product-options,
  .detail-grid {
    grid-template-columns: 1fr;
  }

  .detail-grid > div,
  .detail-grid > div:nth-child(2n) {
    border-right: 0;
  }

  .settings-modal,
  .detail-modal {
    width: calc(100vw - 20px);
    max-height: calc(100vh - 20px);
  }

  .settings-footer {
    align-items: stretch;
    flex-direction: column;
  }

  .footer-hint {
    text-align: center;
  }

  .modal-footer-actions {
    width: 100%;
    margin-left: 0;
  }

  .modal-footer-actions .button {
    flex: 1;
  }

  .audit-slide-row {
    flex: 1 1 auto;
    min-width: 0;
  }

  .audit-slide-track {
    width: 100%;
    max-width: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .modal-layer,
  .settings-modal,
  .detail-modal,
  .confirm-modal {
    animation: none;
  }
}

@media (pointer: coarse) {
  .search-field,
  .store-filter select,
  .date-filters input,
  .filter-row .button,
  .filter-tabs button,
  .batch-actions .button,
  .load-error .button,
  .list-feedback .button,
  .row-actions button { min-height: 44px; }

  .clear-search { width: 36px; min-height: 40px; flex-basis: 36px; }
}
</style>
