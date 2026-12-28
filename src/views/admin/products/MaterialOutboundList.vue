<template>
  <div class="outbound-page">
    <section class="stats-grid" aria-label="原材料出库概览">
      <article>
        <span>全部出库单</span>
        <strong>{{ records.length }}</strong>
        <small>员工触屏端提交记录</small>
      </article>
      <article>
        <span>待审核</span>
        <strong class="warning-text">{{ statusCount.draft }}</strong>
        <small>尚未扣减实际库存</small>
      </article>
      <article>
        <span>已审核</span>
        <strong class="success-text">{{ statusCount.reviewed }}</strong>
        <small>已写入库存出库流水</small>
      </article>
      <article>
        <span>已审核成品入库量</span>
        <strong>{{ formatNumber(reviewedProducedQuantity) }}</strong>
        <small>只统计已审核的成品入库单（kg）</small>
      </article>
    </section>

    <section class="records-panel" aria-label="原材料出库单列表">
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
              placeholder="搜索单号、原材料、备注或录入人"
            />
            <button v-if="filters.keyword" type="button" class="clear-search" aria-label="清除搜索" @click="clearSearch">
              <X :size="15" aria-hidden="true" />
            </button>
          </div>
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
            <button type="button" class="button secondary icon-button" title="刷新列表" aria-label="刷新列表" :disabled="loading || actionLoading" @click="loadData">
              <RefreshCw :size="16" aria-hidden="true" />
            </button>
            <button type="button" class="button secondary" :class="{ 'is-filtered': hasActiveFilters }" @click="resetFilters">
              <RotateCcw :size="16" aria-hidden="true" />重置筛选
            </button>
            <button v-if="canSettings" type="button" class="button secondary" @click="openSettings">
              <Settings2 :size="16" aria-hidden="true" />触屏录入设置
            </button>
            <button v-if="canCreate" type="button" class="button primary" @click="openCreateOutbound">
              <Plus :size="16" aria-hidden="true" />录入出库单
            </button>
          </div>
        </div>

        <div class="filter-row secondary-filter-row">
          <div class="record-filters">
            <div class="filter-field">
              <span>门店</span>
              <div class="filter-tabs" role="group" aria-label="按门店筛选">
                <button type="button" :class="{ active: filters.storeId === null }" :aria-pressed="filters.storeId === null" @click="filters.storeId = null">
                  全部门店 <small>{{ records.length }}</small>
                </button>
                <button
                  v-for="store in storeFilterTabs"
                  :key="store.id"
                  type="button"
                  :class="{ active: filters.storeId === store.id }"
                  :aria-pressed="filters.storeId === store.id"
                  @click="filters.storeId = store.id"
                >
                  {{ store.name }} <small>{{ store.count }}</small>
                </button>
              </div>
            </div>
            <div class="filter-field">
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
                  {{ tab.label }} <small>{{ tab.count }}</small>
                </button>
              </div>
            </div>
          </div>
          <div class="batch-toolbar" role="group" aria-label="批量操作" :class="{ 'has-selection': selectedRecords.length }">
            <span class="selection-count" role="status" aria-live="polite">{{ selectionLabel }}</span>
            <button
              type="button"
              :class="['button', batchMode === 'approve' ? 'primary' : 'danger']"
              :disabled="!batchMode || loading || actionLoading"
              @click="requestBatchAction"
            >
              {{ batchMode === 'approve' ? '批量审核' : '批量删除' }}
            </button>
            <button type="button" class="button secondary" :disabled="actionLoading" @click="selectedIds = []">
              取消选择
            </button>
          </div>
        </div>
      </header>

      <div v-if="loadError" class="load-error" role="alert">{{ loadError }}</div>
      <div v-if="actionNotice" class="action-notice" role="status">{{ actionNotice }}</div>

      <div class="table-scroll">
        <table>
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
              <th>出库单号</th>
              <th>录入时间</th>
              <th>原材料</th>
              <th>门店 / 仓库</th>
              <th class="number">出库数量</th>
              <th class="number">成品数量</th>
              <th>备注</th>
              <th>录入人</th>
              <th>状态</th>
              <th>审核信息</th>
              <th class="actions-column">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="12" class="empty-cell">正在加载原材料出库记录...</td>
            </tr>
            <tr v-else-if="filteredRecords.length === 0">
              <td colspan="12" class="empty-cell">暂无匹配的原材料出库记录</td>
            </tr>
            <tr
              v-for="record in filteredRecords"
              v-else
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
                <button type="button" class="document-link" @click.stop="openDetail(record)">
                  {{ record.documentNo }}
                </button>
              </td>
              <td class="muted">{{ record.createdAt || record.documentDate }}</td>
              <td>
                <div class="material-cell">
                  <strong>{{ record.primaryItem?.productName || '-' }}</strong>
                  <small>
                    {{ record.primaryItem?.productCode || '' }}
                    {{ record.primaryItem?.specification || '' }}
                  </small>
                </div>
              </td>
              <td>
                <div class="location-cell">
                  <strong>{{ record.storeName || '-' }}</strong>
                  <small>{{ record.warehouseName || '-' }}</small>
                </div>
              </td>
              <td class="number quantity">
                {{ formatNumber(record.totalQuantity) }}
                <small>{{ record.primaryItem?.unit || '' }}</small>
              </td>
              <td class="number">
                <div class="finished-cell">
                  <strong>
                    {{ formatNumber(displayedProducedQuantity(record)) }}
                    {{ record.finishedProductUnit || 'kg' }}
                  </strong>
                  <small>
                    {{ record.finishedProductName || '待审核补充成品' }}
                    <template v-if="record.finishedLinked !== false">
                      （{{ ['reviewed', 'posted'].includes(record.finishedInboundStatus)
                        ? '已入库'
                        : (record.finishedInboundStatus === 'cancelled' ? '入库已撤回，原申报量' : '待入库预估') }}）
                    </template>
                  </small>
                </div>
              </td>
              <td class="remark-cell" :title="record.remark">{{ record.remark || '-' }}</td>
              <td>{{ record.createdBy || '-' }}</td>
              <td>
                <span :class="['status-badge', `status-${displayStatus(record)}`]">
                  {{ statusLabel(displayStatus(record)) }}
                </span>
              </td>
              <td class="muted">
                <template v-if="record.auditedAt">
                  {{ record.auditedBy || '-' }}<br />
                  <small>{{ record.auditedAt }}</small>
                </template>
                <span v-else>-</span>
              </td>
              <td class="actions-column">
                <div class="row-actions" @click.stop>
                  <template v-if="record.deleteRequestedAt">
                    <button
                      v-if="record.canApproveDeletion"
                      type="button"
                      class="approve-action"
                      @click="requestAction('approve-deletion', record)"
                    >同意删除</button>
                    <button
                      v-if="record.canWithdrawDeletion"
                      type="button"
                      @click="requestAction('withdraw-deletion', record)"
                    >撤销删除</button>
                    <span v-if="!record.canApproveDeletion && !record.canWithdrawDeletion" class="muted">—</span>
                  </template>
                  <template v-else>
                    <button v-if="record.status === 'draft' && canEdit" type="button" @click="requestAction('edit', record)">
                      修改
                    </button>
                    <button
                      v-else-if="record.status === 'reviewed' && canReverse"
                      type="button"
                      @click="requestAction('reverse', record)"
                    >反审核</button>
                    <button
                      v-else-if="record.status === 'cancelled' && canRestart"
                      type="button"
                      @click="requestAction('restart', record)"
                    >重新启用</button>
                    <button v-if="isSelectable(record)" type="button" class="delete-action" @click="requestAction('delete', record)">
                      {{ record.status === 'reviewed' ? '申请删除' : '删除' }}
                    </button>
                  </template>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <MaterialOutboundAuditModal
      :visible="Boolean(auditRecord)"
      :record="auditRecord"
      :mode="auditMode"
      @close="closeAuditModal"
      @updated="handleEditSuccess"
    />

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

      <div v-if="detailRecord" class="modal-layer" @click.self="detailRecord = null">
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
            <div class="detail-status-line">
              <span :class="['status-badge', `status-${displayStatus(detailRecord)}`]">
                {{ statusLabel(displayStatus(detailRecord)) }}
              </span>
              <span v-if="detailRecord.deleteRequestedAt">等待管理员审批，库存尚未回退</span>
              <span v-else-if="detailRecord?.finishedLinked === false">原材料出库审核后扣减原料库存，不关联成品入库。</span>
              <span v-else-if="['reviewed', 'posted'].includes(detailRecord?.finishedInboundStatus)">原材料出库与关联成品入库均已审核。</span>
              <span v-else-if="detailRecord?.finishedInboundStatus === 'cancelled'">原材料出库已审核；关联成品入库已作废。</span>
              <span v-else>原材料出库审核后扣减原料库存，并生成待审核成品入库单。</span>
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
              <div>
                <dt>成品数量</dt>
                <dd>{{ finishedQuantitySummary(detailRecord) }}</dd>
              </div>
              <div><dt>成品商品</dt><dd>{{ finishedProductSummary(detailRecord) }}</dd></div>
              <div><dt>成品仓库</dt><dd>{{ finishedWarehouseSummary(detailRecord) }}</dd></div>
              <div class="wide"><dt>备注标签</dt><dd>{{ detailRecord.remark || '无' }}</dd></div>
              <div class="wide">
                <dt>审核信息</dt>
                <dd>
                  {{ detailRecord.auditedAt
                    ? `${detailRecord.auditedBy || '-'} · ${detailRecord.auditedAt}`
                    : '尚未审核' }}
                </dd>
              </div>
            </dl>
          </div>
          <footer class="modal-footer detail-footer">
            <button
              v-if="detailRecord.status === 'draft' && canCancel"
              type="button"
              class="button danger"
              @click="requestAction('cancel', detailRecord)"
            >
              作废草稿
            </button>
            <div class="modal-footer-actions">
              <button type="button" class="button secondary" @click="closeDetail">关闭</button>
              <button
                v-if="detailRecord.status === 'draft' && canEdit"
                type="button"
                class="button secondary"
                @click="requestAction('edit', detailRecord)"
              >
                修改
              </button>
              <template v-if="detailRecord.status === 'draft' && canAuditOutbound">
                <button
                  v-if="!auditSlideVisible"
                  type="button"
                  class="button primary"
                  :disabled="auditLoading"
                  @click="handleAuditOrder"
                >
                  审核并扣减库存
                </button>
                <div v-else class="audit-slide-row">
                  <div
                    class="audit-slide-track"
                    :class="{ loading: auditLoading }"
                    :style="{ '--audit-slide-progress': auditSlideValue }"
                  >
                    <div class="audit-slide-progress" aria-hidden="true"></div>
                    <span class="audit-slide-label">
                      {{ auditLoading ? '审核中...' : '滑动以审核' }}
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
                      :disabled="auditLoading"
                      @change="handleAuditSlideRelease"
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
                >同意删除</button>
              </template>
              <button
                v-else-if="detailRecord.status === 'reviewed' && canReverse"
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
        <section class="confirm-modal" role="alertdialog" aria-modal="true">
          <div :class="['confirm-icon', { danger: destructiveAction }]">!</div>
          <h3>{{ actionCopy.title }}</h3>
          <p>{{ actionCopy.message }}</p>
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
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { Plus, RefreshCw, RotateCcw, Search, Settings2, X } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import request from '@/api/request'
import MaterialOutboundAuditModal from '@/components/admin/MaterialOutboundAuditModal.vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const loading = ref(false)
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
const auditRecord = ref(null)
const auditMode = ref('edit')
const pendingAction = ref(null)
const actionLoading = ref(false)
const actionError = ref('')
const actionNotice = ref('')
const selectedIds = ref([])
const auditSlideVisible = ref(false)
const auditSlideValue = ref(0)
const auditSlideInput = ref(null)
const auditLoading = ref(false)
const detailActionError = ref('')

const canAuditOutbound = computed(() => (
  userStore.canAccessAdmin && userStore.hasPerm('admin.inventory.material_outbound.audit')
))
const canCreate = computed(() => userStore.hasPerm('admin.inventory.material_outbound.create'))
const canEdit = computed(() => userStore.hasPerm('admin.inventory.material_outbound.edit'))
const canCancel = computed(() => userStore.hasPerm('admin.inventory.material_outbound.cancel'))
const canRestart = computed(() => userStore.hasPerm('admin.inventory.material_outbound.restart'))
const canReverse = computed(() => userStore.hasPerm('admin.inventory.material_outbound.reverse_audit'))
const canSettings = computed(() => userStore.hasPerm('admin.inventory.material_outbound.settings'))
const actionAllowed = type => userStore.hasPerm(`admin.inventory.material_outbound.${({ reverse: 'reverse_audit', 'withdraw-deletion': 'delete', 'approve-deletion': 'delete_approve' })[type] || type}`)
const displayStatus = record => record.deleteRequestedAt ? 'delete-pending' : record.status
const isSelectable = record => record.deleteRequestedAt
  ? record.canApproveDeletion
  : record.canRequestDeletion && ['draft', 'reviewed', 'cancelled'].includes(record.status)

const recordsForSelectedStore = computed(() => records.value.filter(record => (
  filters.storeId === null
  || String(record.storeId) === String(filters.storeId)
)))

const statusCount = computed(() => ({
  draft: recordsForSelectedStore.value.filter(item => item.status === 'draft').length,
  reviewed: recordsForSelectedStore.value.filter(item => item.status === 'reviewed' && !item.deleteRequestedAt).length,
  deletePending: recordsForSelectedStore.value.filter(item => item.deleteRequestedAt).length,
  cancelled: recordsForSelectedStore.value.filter(item => item.status === 'cancelled').length
}))

const reviewedProducedQuantity = computed(() => records.value
  .filter(item => item.status === 'reviewed' && item.finishedLinked !== false)
  .reduce((sum, item) => sum + Number(item.actualProducedQuantity ?? item.producedQuantity ?? 0), 0))

const statusTabs = computed(() => [
  { value: 'all', label: '全部', count: recordsForSelectedStore.value.length },
  { value: 'draft', label: '待审核', count: statusCount.value.draft },
  { value: 'reviewed', label: '已审核', count: statusCount.value.reviewed },
  { value: 'delete-pending', label: '删除审核中', count: statusCount.value.deletePending },
  { value: 'cancelled', label: '已作废', count: statusCount.value.cancelled }
])

const storeFilterTabs = computed(() => settings.value.stores.map(store => ({
    id: store.id,
    name: store.name || store.storeName || `门店 ${store.id}`,
    count: records.value.filter(record => String(record.storeId) === String(store.id)).length
})))

watch(storeFilterTabs, tabs => {
  if (filters.storeId !== null && !tabs.some(store => String(store.id) === String(filters.storeId))) {
    filters.storeId = null
  }
})

const filteredRecords = computed(() => {
  const keyword = filters.keyword.trim().toLowerCase()
  return recordsForSelectedStore.value.filter(record => {
    const matchesStatus = filters.status === 'all' || displayStatus(record) === filters.status
    const matchesStart = !filters.startDate || record.documentDate >= filters.startDate
    const matchesEnd = !filters.endDate || record.documentDate <= filters.endDate
    const matchesKeyword = !keyword || [
      record.documentNo,
      record.primaryItem?.productName,
      record.primaryItem?.productCode,
      record.remark,
      record.createdBy,
      record.storeName,
      record.warehouseName
    ].some(value => String(value || '').toLowerCase().includes(keyword))
    return matchesStatus && matchesStart && matchesEnd && matchesKeyword
  })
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
const selectionLabel = computed(() => !batchMode.value && selectedRecords.value.length
  ? '请分开选择待审批单据'
  : `已选 ${selectedRecords.value.length} 项`)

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
  const reviewedCount = targets.filter(item => item.status === 'reviewed').length
  const directCount = targets.length - reviewedCount
  const copies = {
    audit: {
      title: '确认审核原材料出库单？',
      message: `审核后将从“${record?.warehouseName || '-'}”按先进先出扣减 ${formatNumber(record?.totalQuantity)} ${record?.primaryItem?.unit || ''}，操作会写入库存流水。`,
      confirm: '确认审核'
    },
    reverse: {
      title: '确认反审核？',
      message: '系统会按照原出库流水，将数量回补到此前扣减的批次与库位。',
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
        directCount ? `${directCount} 张未审核单据将直接删除，此操作不可撤回。` : '',
        reviewedCount ? `${reviewedCount} 张已审核单据将通知管理员审批，审批前库存保持不变。` : ''
      ].join(''),
      confirm: directCount ? '确认删除' : '提交申请'
    },
    'approve-deletion': {
      title: '同意删除所选单据？',
      message: `将回补 ${targets.length} 张单据的原材料库存，并撤回关联的成品入库，然后删除单据。若任一单据无法回退，整批都不会删除。`,
      confirm: '同意删除'
    },
    'withdraw-deletion': {
      title: '撤销删除申请？',
      message: '单据会恢复显示为已审核，库存不会变化。',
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

const detailItems = record => (
  Array.isArray(record?.items)
    ? record.items.filter(item => item?.productId || item?.productName)
    : []
)

const detailFinishedItems = record => detailItems(record).filter(item => (
  item.finishedProductId
  || item.finishedProductName
  || Number(item.finishedQuantity || 0) > 0
))

const detailSummary = (values, fallback = '-') => {
  const uniqueValues = [...new Set(values.map(value => String(value || '').trim()).filter(Boolean))]
  return uniqueValues.length ? uniqueValues.join('、') : fallback
}

const materialSummary = record => detailSummary(
  detailItems(record).map(item => item.productName),
  record?.primaryItem?.productName || '-'
)

const materialSpecificationSummary = record => detailSummary(
  detailItems(record).map(item => item.specification),
  record?.primaryItem?.specification || '-'
)

const finishedProductSummary = record => detailSummary(
  detailFinishedItems(record).map(item => (
    item.finishedVariantName
      ? `${item.finishedProductName}（${item.finishedVariantName}）`
      : item.finishedProductName
  )),
  record?.finishedProductName || '尚未补充'
)

const finishedWarehouseSummary = record => detailSummary(
  detailFinishedItems(record).map(item => item.finishedWarehouseName),
  record?.finishedWarehouseName || '尚未补充'
)

const finishedQuantitySummary = record => {
  if (record?.finishedLinked === false) return '未关联成品入库'
  if (['reviewed', 'posted'].includes(record?.finishedInboundStatus)) {
    return `${formatNumber(record.actualProducedQuantity ?? record.producedQuantity)} ${record?.finishedProductUnit || 'kg'}（已入库）`
  }
  const declaredQuantity = record?.declaredProducedQuantity ?? record?.producedQuantity ?? 0
  const items = detailFinishedItems(record)
  const label = record?.finishedInboundStatus === 'cancelled' ? '（入库已撤回，原申报量）' : '（待入库预估）'
  if (!items.length) {
    return `${formatNumber(declaredQuantity)} ${record?.finishedProductUnit || 'kg'}${label}`
  }
  return items.map(item => (
    `${formatNumber(item.finishedQuantity)} ${item.finishedProductUnit || ''}`.trim()
  )).join('、') + label
}

const displayedProducedQuantity = record => (
  ['reviewed', 'posted'].includes(record?.finishedInboundStatus)
    ? (record.actualProducedQuantity ?? record.producedQuantity)
    : (record.declaredProducedQuantity ?? record.producedQuantity)
)

const resetFilters = () => {
  filters.keyword = ''
  filters.startDate = ''
  filters.endDate = ''
  filters.status = 'all'
  filters.storeId = null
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
  } else {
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

const openDetail = record => {
  closeAuditSlider()
  detailActionError.value = ''
  detailRecord.value = record
}

const openCreateOutbound = () => {
  if (!canCreate.value) return
  closeAuditSlider()
  detailActionError.value = ''
  pendingAction.value = null
  detailRecord.value = null
  auditMode.value = 'create'
  auditRecord.value = { source: 'admin' }
}

const requestAction = (type, record) => {
  if (!actionAllowed(type) || actionLoading.value) return
  if (type === 'audit') {
    pendingAction.value = null
    detailRecord.value = record
    handleAuditOrder()
    return
  }
  if (type === 'edit') {
    closeAuditSlider()
    detailRecord.value = null
    pendingAction.value = null
    auditMode.value = 'edit'
    auditRecord.value = record
    return
  }
  actionError.value = ''
  pendingAction.value = { type, record, records: [record] }
}

const requestBatchAction = () => {
  if (!batchMode.value || actionLoading.value || loading.value) return
  actionError.value = ''
  pendingAction.value = {
    type: batchMode.value === 'approve' ? 'approve-deletion' : 'delete',
    records: [...selectedRecords.value]
  }
}

const closeAuditModal = () => {
  auditRecord.value = null
  auditMode.value = 'edit'
}

const closeDetail = () => {
  if (auditLoading.value) return
  closeAuditSlider()
  detailActionError.value = ''
  detailRecord.value = null
  if (route.name === 'admin-inventory-material-outbounds' && route.query.documentId) {
    const { documentId, documentNo, ...query } = route.query
    router.replace({ query })
  }
}

const handleEditSuccess = async response => {
  closeAuditModal()
  const updatedRecord = response?.materialOutbound || response
  await loadData()
  if (updatedRecord?.id) {
    detailRecord.value = records.value.find(
      record => String(record.id) === String(updatedRecord.id)
    ) || updatedRecord
  } else {
    detailRecord.value = null
  }
  window.dispatchEvent(new CustomEvent('refresh-material-outbounds'))
}

const handleAuditOrder = () => {
  if (!detailRecord.value || auditLoading.value) return
  detailActionError.value = ''
  auditSlideValue.value = 0
  auditSlideVisible.value = true
  nextTick(() => {
    auditSlideInput.value?.focus()
  })
}

const closeAuditSlider = () => {
  if (auditLoading.value) return
  auditSlideValue.value = 0
  auditSlideVisible.value = false
}

const handleAuditSlideRelease = async () => {
  if (auditSlideValue.value < 95) {
    auditSlideValue.value = 0
    return
  }

  auditSlideValue.value = 100
  const record = detailRecord.value
  if (!record) {
    closeAuditSlider()
    return
  }
  const rawItems = detailItems(record)
  const finishedLinked = record.finishedLinked !== false
  let itemPayload
  if (finishedLinked) {
    const hasPerRowFinished = rawItems.some(item => (
      item.finishedProductId
      || item.finishedWarehouseId
      || Number(item.finishedQuantity || 0) > 0
    ))
    const legacyFinishedReady = (
      record.finishedWarehouseId
      && record.finishedProductId
      && Number(record.producedQuantity || 0) > 0
    )
    if (hasPerRowFinished) {
      const incompleteIndex = rawItems.findIndex(item => (
        !item.finishedWarehouseId
        || !item.finishedProductId
        || Number(item.finishedQuantity || 0) <= 0
      ))
      if (incompleteIndex >= 0) {
        auditSlideValue.value = 0
        detailActionError.value = `请先点击“修改”补充第 ${incompleteIndex + 1} 行的成品商品、入库仓库和入库数量。`
        return
      }
      itemPayload = rawItems.map(item => ({
        finishedProductId: item.finishedProductId,
        finishedWarehouseId: item.finishedWarehouseId,
        finishedQuantity: item.finishedQuantity,
        finishedRemark: item.finishedRemark || item.remark || record.finishedRemark || record.remark || ''
      }))
    } else if (!legacyFinishedReady || rawItems.length > 1) {
      auditSlideValue.value = 0
      detailActionError.value = '请先点击“修改”补充每一行的成品商品、入库仓库和入库数量。'
      return
    }
  }

  auditLoading.value = true
  detailActionError.value = ''
  try {
    const response = await request({
      url: `/material-outbounds/${record.id}/audit`,
      method: 'POST',
      data: {
        finishedLinked,
        ...(itemPayload ? { items: itemPayload } : {}),
        finishedWarehouseId: record.finishedWarehouseId,
        finishedProductId: record.finishedProductId,
        finishedQuantity: record.producedQuantity,
        finishedRemark: record.finishedRemark || record.remark || ''
      }
    })
    await loadData()
    const updatedRecord = response?.materialOutbound || response
    detailRecord.value = records.value.find(
      item => String(item.id) === String(record.id)
    ) || updatedRecord
    auditSlideVisible.value = false
    auditSlideValue.value = 0
    window.dispatchEvent(new CustomEvent('refresh-material-outbounds'))
  } catch (error) {
    auditSlideValue.value = 0
    detailActionError.value = error?.response?.data?.message || '审核失败，请检查库存和成品入库信息。'
  } finally {
    auditLoading.value = false
  }
}

const executeAction = async () => {
  const action = pendingAction.value
  if (!action || !actionAllowed(action.type) || actionLoading.value) return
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
        data: { ids, reviewedIds: action.records.filter(record => record.status === 'reviewed').map(record => record.id) }
      },
      'withdraw-deletion': { url: `/material-outbounds/${id}/deletion-request`, method: 'DELETE' },
      'approve-deletion': { url: '/material-outbounds/deletion-approvals', method: 'POST', data: { ids } }
    }
    const response = await request(requests[action.type])
    const handledIds = new Set(ids)
    selectedIds.value = selectedIds.value.filter(selectedId => !handledIds.has(selectedId))
    pendingAction.value = null
    closeDetail()
    actionNotice.value = [
      response?.deletedCount ? `已删除 ${response.deletedCount} 张单据` : '',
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
const openNotifiedDocument = async id => {
  const requestNumber = ++notificationLoad
  if (route.name !== 'admin-inventory-material-outbounds' || !/^\d+$/.test(String(id))) return
  try {
    const record = await request({ url: `/material-outbounds/${id}`, method: 'GET', params: { view: 'admin' } })
    if (requestNumber !== notificationLoad) return
    records.value = records.value.map(item => item.id === record.id ? record : item)
    openDetail(record)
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
  loadData()
  openNotifiedDocument(route.query.documentId)
})

defineExpose({ reload: loadData })
</script>

<style scoped>
.outbound-page {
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
  --muted: #7a8698;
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

.records-panel,
.stats-grid article {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 7px;
}

.filter-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--border);
}

.secondary-filter-row {
  min-height: 48px;
  padding-block: 7px;
  background: #f8fafc;
}

.date-filters,
.toolbar-actions,
.record-filters,
.row-actions,
.modal-footer,
.modal-footer > div,
.confirm-actions {
  display: flex;
  align-items: center;
  gap: 9px;
}

.date-filters,
.record-filters {
  min-width: 0;
  flex-wrap: wrap;
}

.record-filters {
  flex: 1 1 auto;
  gap: 8px 12px;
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
  gap: 2px;
  overflow-x: auto;
  padding: 2px;
  background: #f1f5f9;
  border: 1px solid var(--border);
  border-radius: 7px;
  scrollbar-width: thin;
}

.filter-tabs button {
  display: inline-flex;
  min-height: 28px;
  flex: 0 0 auto;
  align-items: center;
  gap: 5px;
  padding: 0 8px;
  color: var(--text-secondary);
  background: transparent;
  border: 1px solid transparent;
  border-radius: 5px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 650;
  white-space: nowrap;
}

.filter-tabs button:hover {
  color: var(--accent-dark);
}

.filter-tabs button.active {
  color: var(--accent-dark);
  background: var(--panel-bg);
  border-color: var(--border);
  box-shadow: 0 1px 2px #19283e16;
}

.filter-tabs small {
  min-width: 19px;
  padding: 2px 5px;
  background: #e6ecf2;
  border-radius: 999px;
  font-size: 10px;
  font-variant-numeric: tabular-nums;
  text-align: center;
}

.filter-tabs button.active small {
  background: var(--accent-soft);
}

.search-field {
  display: flex;
  height: 34px;
  flex: 1 1 235px;
  min-width: min(190px, 100%);
  max-width: 300px;
  align-items: center;
  gap: 8px;
  padding: 0 8px 0 10px;
  color: var(--text-muted);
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
  color: var(--text-muted);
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
  width: 23px;
  height: 23px;
  flex: 0 0 23px;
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

.settings-modal select {
  height: 38px;
  color: #344054;
  background: #fff;
  border: 1px solid #cbd5e1;
  border-radius: 5px;
  outline: none;
}

.filter-row .button {
  height: 32px;
  gap: 5px;
  padding-inline: 9px;
  font-size: 12px;
}

.filter-row .icon-button {
  width: 32px;
  padding: 0;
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
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
}

.stats-grid article {
  padding: 17px 19px;
}

.stats-grid span,
.stats-grid small {
  display: block;
  color: var(--muted);
  font-size: 12px;
}

.stats-grid strong {
  display: block;
  margin: 8px 0 5px;
  font-size: 26px;
}

.warning-text {
  color: #b45309;
}

.success-text {
  color: var(--accent-dark);
}

.records-panel {
  margin-top: 12px;
  overflow: hidden;
}

.batch-toolbar {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 6px;
  margin-inline-start: auto;
  visibility: hidden;
}

.batch-toolbar.has-selection {
  visibility: visible;
}

.selection-count {
  width: 114px;
  color: var(--text-secondary);
  font-size: 12px;
  text-align: right;
}

.action-notice {
  padding: 8px 12px;
  color: #08745a;
  background: #f1faf7;
  border-bottom: 1px solid var(--border);
  font-size: 13px;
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

.table-scroll {
  overflow-x: auto;
}

table {
  width: 100%;
  min-width: 1296px;
  border-collapse: collapse;
  table-layout: fixed;
}

th {
  height: 44px;
  padding: 0 11px;
  color: #667085;
  background: #f8fafc;
  border-bottom: 1px solid var(--border);
  font-size: 12px;
  font-weight: 650;
  text-align: left;
}

td {
  height: 56px;
  padding: 7px 11px;
  overflow: hidden;
  color: #344054;
  border-bottom: 1px solid #edf1f5;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

tbody tr:hover {
  background: #fbfcfd;
}

th:nth-child(2) { width: 145px; }
th:nth-child(3) { width: 140px; }
th:nth-child(4) { width: 145px; }
th:nth-child(5) { width: 126px; }
th:nth-child(6),
th:nth-child(7) { width: 87px; }
th:nth-child(9) { width: 76px; }
th:nth-child(10) { width: 95px; }
th:nth-child(11) { width: 132px; }
th.actions-column { width: 154px; }

.selection-column {
  width: 40px;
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

.number {
  text-align: right;
}

.quantity {
  color: #172033;
  font-weight: 750;
}

.quantity small {
  color: #7a8698;
  font-weight: 500;
}

.finished-cell {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
}

.finished-cell strong,
.finished-cell small {
  overflow: hidden;
  text-overflow: ellipsis;
}

.finished-cell small {
  color: #7a8698;
  font-size: 11px;
  text-align: right;
}

.muted,
.muted small {
  color: #7a8698;
}

.material-cell,
.location-cell {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 4px;
}

.material-cell strong,
.location-cell strong {
  overflow: hidden;
  color: #283548;
  text-overflow: ellipsis;
}

.material-cell small,
.location-cell small {
  overflow: hidden;
  color: #8a96a8;
  font-size: 11px;
  text-overflow: ellipsis;
}

.document-link {
  padding: 0;
  color: var(--accent-dark);
  background: transparent;
  border: 0;
  cursor: pointer;
  font-weight: 750;
}

.remark-cell {
  max-width: 120px;
}

.status-badge {
  display: inline-flex;
  min-height: 25px;
  align-items: center;
  padding: 0 9px;
  border-radius: 999px;
  font-size: 12px;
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
  color: #983b0e;
  background: #fff0e6;
}

.status-cancelled {
  color: #b4232f;
  background: #f1f2f4;
}

.actions-column {
  text-align: center;
}

.record-row {
  cursor: pointer;
  transition: background-color 0.16s ease;
}

.record-row:hover td {
  background: #f7fbfa;
}

.record-row.is-selected td {
  background: #edf9f5;
}

.row-actions {
  justify-content: center;
}

.row-actions button {
  height: 29px;
  padding: 0 9px;
  color: #526074;
  background: #fff;
  border: 1px solid #d9e0e8;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  white-space: nowrap;
}

.row-actions .approve-action {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.row-actions .audit-action {
  color: #fff;
  background: var(--accent);
  border-color: var(--accent);
}

.row-actions .delete-action {
  color: #b4232f;
  border-color: #f0b8bf;
}

.row-actions .delete-action:hover {
  background: #fff1f2;
}

.empty-cell {
  height: 260px;
  color: #8a96a8;
  text-align: center;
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

.detail-status-line > span:last-child {
  color: #7a8698;
  font-size: 12px;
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

@media (max-width: 1100px) {
  .stats-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 700px) {
  .stats-grid article {
    min-width: 0;
    padding: 11px 12px;
  }

  .stats-grid strong {
    margin-block: 5px 3px;
    font-size: 22px;
  }

  .search-field {
    flex-basis: 100%;
    max-width: none;
  }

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

  .form-grid,
  .product-options,
  .detail-grid {
    grid-template-columns: 1fr;
  }

  .detail-grid > div,
  .detail-grid > div:nth-child(2n) {
    border-right: 0;
  }

  .record-filters {
    width: 100%;
  }

  .record-filters .filter-field {
    width: 100%;
    align-items: center;
  }

  .batch-toolbar { flex: 1 1 100%; }

  .selection-count {
    width: auto;
    flex: 1;
    line-height: 1.2;
    text-align: left;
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
</style>
