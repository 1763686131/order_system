<template>
  <teleport to="body">
    <div
      v-if="visible"
      id="shippedOrderActionModal"
      class="modal-overlay"
      @click.self="isReceiptMode && closeShippedActionModal()"
    >
        <section
          class="action-modal"
          :class="{
            'is-dragging': isDragging,
            'is-logistics-modal': isLogisticsMode
          }"
          :style="modalStyle"
          role="dialog"
          aria-modal="true"
          aria-labelledby="actionModalTitle"
          aria-describedby="actionModalSubtitle"
          @mousedown="handleMouseDown"
        >
          <header class="modal-header">
            <div class="modal-heading">
              <div class="modal-heading-icon" aria-hidden="true">
                <svg v-if="isReceiptMode" viewBox="0 0 24 24">
                  <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3h11A2.5 2.5 0 0 1 20 5.5v13a2.5 2.5 0 0 1-2.5 2.5h-11A2.5 2.5 0 0 1 4 18.5z"></path>
                  <path d="m7.5 16 3.2-3.5 2.4 2.4 1.8-2 2.1 3.1"></path>
                  <circle cx="15.5" cy="8" r="1.5"></circle>
                </svg>
                <svg v-else viewBox="0 0 24 24">
                  <path d="M3 6h11v11H3zM14 10h3.5l3.5 4v3h-7z"></path>
                  <circle cx="7" cy="18" r="2"></circle>
                  <circle cx="18" cy="18" r="2"></circle>
                </svg>
              </div>
              <div class="modal-heading-copy">
                <span v-if="isReceiptMode" class="modal-eyebrow">回单管理</span>
                <div class="modal-title-line">
                  <h2 id="actionModalTitle">{{ modalTitle }}</h2>
                  <button
                    v-if="isLogisticsMode && documentNumber"
                    ref="documentNumberButton"
                    class="document-number-badge"
                    type="button"
                    :aria-label="`复制编号 ${documentNumber}`"
                    title="复制编号"
                    @mousedown.stop
                    @click="copyDocumentNumber"
                  >
                    {{ documentNumber }}
                    <Copy :size="13" aria-hidden="true" />
                  </button>
                  <span v-else-if="currentMode === 'create'" class="document-number-badge">保存时生成编号</span>
                </div>
                <p id="actionModalSubtitle">{{ modalSubtitle }}</p>
                <span v-if="shipmentNumberError" class="shipment-number-error" role="alert">{{ shipmentNumberError }}</span>
              </div>
            </div>
            <div class="modal-header-actions">
              <button v-if="isLogisticsEntryMode" class="clear-logistics-button" type="button" title="清空表单" aria-label="清空表单" :disabled="logisticsSaving" @mousedown.stop @click="clearConfirmVisible = true">
                <Eraser :size="13" aria-hidden="true" />
                <span>清空表单</span>
              </button>
              <button
                type="button"
                class="modal-close-button"
                title="关闭"
                aria-label="关闭弹窗"
                :disabled="receiptBusy || logisticsSaving"
                @mousedown.stop
                @click="closeShippedActionModal"
              >
                <X :size="18" aria-hidden="true" />
              </button>
            </div>
          </header>

          <div
            :class="[
              'action-modal-body',
              { 'logistics-modal-body': isLogisticsMode }
            ]"
            :inert="logisticsSaving"
          >
            <input id="actionTargetOrderId" type="hidden" :value="targetOrderId" />

            <div
              v-if="isLogisticsMode"
              id="auditContent"
              class="logistics-layout"
              aria-label="物流与费用信息"
            >
              <section class="content-card logistics-contact-card" aria-labelledby="logisticsContactTitle">
                <div class="card-header">
                  <h3 id="logisticsContactTitle">{{ isStandaloneLogistics ? '发货与收货信息' : '订单与收货信息' }}</h3>
                  <label v-if="isStandaloneLogistics" class="shipment-date-field">
                    <span>发货日期</span>
                    <input
                      v-model="shipmentForm.shipped_date"
                      class="modern-input"
                      type="date"
                      form="standaloneShipmentForm"
                      required
                    />
                  </label>
                </div>

                <form v-if="isStandaloneLogistics" id="standaloneShipmentForm" ref="shipmentFormElement" class="contact-card-body shipment-form" @submit.prevent="submitEditShipOrder">
                  <section class="contact-group" aria-labelledby="shipmentSenderTitle">
                    <header class="contact-group-header">
                      <h4 id="shipmentSenderTitle"><span class="contact-mark" aria-hidden="true">发</span>发货方</h4>
                      <span v-if="currentMode === 'create' && currentSenderDefaults" class="field-note">可沿用上次发货信息</span>
                    </header>
                    <div class="contact-fields">
                      <label class="form-item">
                        <span class="form-label">所属门店 <span class="required-mark" aria-hidden="true">*</span></span>
                        <select v-model="shipmentForm.store_id" class="modern-input" required @change="fillShipmentSender">
                          <option disabled value="">请选择门店</option>
                          <option v-for="store in shipmentStores" :key="store.id" :value="store.id" :disabled="store.status === 'inactive'">{{ store.name }}</option>
                        </select>
                      </label>
                      <label class="form-item">
                        <span class="form-label">发货人</span>
                        <input v-model.trim="shipmentForm.sender_name" class="modern-input" maxlength="120" required />
                      </label>
                      <label class="form-item full-width">
                        <span class="form-label">发货地址</span>
                        <input v-model.trim="shipmentForm.sender_address" class="modern-input" maxlength="500" required />
                      </label>
                    </div>
                  </section>

                  <section class="contact-group" aria-labelledby="shipmentRecipientTitle">
                    <header class="contact-group-header">
                      <h4 id="shipmentRecipientTitle"><span class="contact-mark recipient-mark" aria-hidden="true">收</span>收货方</h4>
                    </header>
                    <div class="contact-fields">
                      <label class="form-item">
                        <span class="form-label">收货人</span>
                        <input v-model.trim="shipmentForm.receiver_name" class="modern-input" maxlength="120" required />
                      </label>
                      <label class="form-item">
                        <span class="form-label">收货电话 <small class="optional-text">（选填）</small></span>
                        <input v-model.trim="shipmentForm.receiver_phone" class="modern-input" type="tel" autocomplete="tel" maxlength="40" />
                      </label>
                      <label class="form-item full-width">
                        <span class="form-label">收货地址</span>
                        <input v-model.trim="shipmentForm.receiver_address" class="modern-input" maxlength="500" required />
                      </label>
                    </div>
                  </section>

                  <div class="contact-fields">
                    <label class="form-item">
                      <span class="form-label">物品信息</span>
                      <textarea v-model.trim="shipmentForm.goods_description" class="modern-input" rows="2" maxlength="2000" placeholder="填写物品名称、规格或件数" required></textarea>
                    </label>
                    <label class="form-item">
                      <span class="form-label">备注 <small class="optional-text">（选填）</small></span>
                      <textarea v-model.trim="shipmentForm.remark" class="modern-input" rows="2" maxlength="1000"></textarea>
                    </label>
                  </div>
                </form>

                <div v-else class="contact-card-body logistics-display-column">
                  <section class="contact-group" aria-labelledby="logisticsSaleTitle">
                    <header class="contact-group-header">
                      <h4 id="logisticsSaleTitle"><span class="contact-mark" aria-hidden="true">单</span>订单信息</h4>
                    </header>
                    <dl class="contact-fields">
                      <div class="contact-value">
                        <dt class="form-label">所属门店</dt>
                        <dd>{{ currentOrderInfo.store || '—' }}</dd>
                      </div>
                      <div class="contact-value">
                        <dt class="form-label">客户名称</dt>
                        <dd>{{ currentOrderInfo.customer || '—' }}</dd>
                      </div>
                    </dl>
                  </section>

                  <section class="contact-group" aria-labelledby="saleRecipientTitle">
                    <header class="contact-group-header">
                      <h4 id="saleRecipientTitle"><span class="contact-mark recipient-mark" aria-hidden="true">收</span>收货方</h4>
                    </header>
                    <dl class="contact-fields">
                      <div class="contact-value">
                        <dt class="form-label">收货人</dt>
                        <dd>{{ currentOrderInfo.receiverName || '—' }}</dd>
                      </div>
                      <div class="contact-value">
                        <dt class="form-label">收货电话</dt>
                        <dd>{{ currentOrderInfo.receiverPhone || '—' }}</dd>
                      </div>
                      <div class="contact-value full-width">
                        <dt class="form-label">收货地址</dt>
                        <dd>{{ currentOrderInfo.receiverAddress || '—' }}</dd>
                      </div>
                    </dl>
                  </section>

                  <section v-if="currentOrderInfo.goodsPreview" class="order-goods-summary" aria-labelledby="logisticsGoodsTitle">
                    <header class="contact-group-header">
                      <h4 id="logisticsGoodsTitle">订单商品信息</h4>
                      <button
                        v-if="shouldShowGoodsToggle"
                        type="button"
                        class="goods-toggle-button"
                        :aria-expanded="goodsExpanded"
                        aria-controls="logisticsGoodsSummary"
                        @click="goodsExpanded = !goodsExpanded"
                      >
                        {{ goodsExpanded ? '收起' : `展开全部（${currentOrderInfo.goodsItemCount}种）` }}
                        <ChevronDown :size="14" aria-hidden="true" :class="{ expanded: goodsExpanded }" />
                      </button>
                    </header>
                    <pre id="logisticsGoodsSummary" class="goods-summary">{{ displayedGoodsInfo }}</pre>
                  </section>
                </div>
              </section>

              <section class="content-card logistics-input-card" aria-labelledby="logisticsEntryTitle">
                <div class="card-header">
                  <h3 id="logisticsEntryTitle">物流与费用录入</h3>
                </div>

                <form ref="logisticsFormElement" class="logistics-input-body" @submit.prevent="isLogisticsEntryMode && submitEditShipOrder()">
                  <div class="form-item">
                    <span class="form-label" id="shippingMethodLabel">发货方式</span>
                    <div class="shipping-method-options" role="radiogroup" aria-labelledby="shippingMethodLabel">
                      <label
                        v-for="option in shippingMethodOptions"
                        :key="option.value"
                        class="shipping-method-option"
                        :class="{ selected: shippingMethod === option.value }"
                      >
                        <input v-model="shippingMethod" type="radio" name="shippingMethod" :value="option.value" />
                        <span class="shipping-method-radio" aria-hidden="true"></span>
                        <span>{{ option.label }}</span>
                      </label>
                    </div>
                  </div>

                  <div v-if="shippingMethod === '4'" class="form-item">
                    <label for="shippingCustom" class="form-label">自定义发货方式</label>
                    <input
                      id="shippingCustom"
                      v-model="shippingCustom"
                      class="modern-input"
                      :maxlength="isStandaloneLogistics ? 120 : undefined"
                      placeholder="请输入发货方式名称"
                    />
                  </div>

                  <div class="contact-fields logistics-carrier-fields">
                    <div class="form-item">
                      <label for="auditCarrierName" class="form-label">物流公司 / 承运车队</label>
                      <input
                        id="auditCarrierName"
                        v-model="carrierName"
                        class="modern-input"
                        :maxlength="isStandaloneLogistics ? 120 : undefined"
                        placeholder="如三志物流、顺丰快递"
                      />
                    </div>
                    <div class="form-item">
                      <label for="auditLogisticsNo" class="form-label">
                        物流单号 / 运输凭证 <small class="optional-text">（选填）</small>
                      </label>
                      <input
                        id="auditLogisticsNo"
                        v-model="logisticsNo"
                        class="modern-input"
                        :maxlength="isStandaloneLogistics ? 160 : undefined"
                        placeholder="输入运单号、司机电话等"
                      />
                    </div>
                  </div>

                  <div v-if="sortedCarrierTags.length" id="auditCarrierTags" class="form-item">
                    <span class="form-label">常用承运商</span>
                    <div class="carrier-tags">
                      <button
                        v-for="tag in sortedCarrierTags"
                        :key="tag"
                        type="button"
                        class="carrier-tag"
                        :class="{ active: carrierName.trim() === tag }"
                        :aria-pressed="carrierName.trim() === tag"
                        @click="carrierName = tag"
                      >
                        <Check v-if="carrierName.trim() === tag" :size="12" aria-hidden="true" />
                        {{ tag }}
                      </button>
                    </div>
                  </div>

                  <section class="cost-section" aria-label="费用">
                    <div class="cost-entry">
                      <div class="form-item">
                        <label for="freightCost" class="form-label">基础运费</label>
                        <div class="money-input">
                          <span aria-hidden="true">¥</span>
                          <input
                            id="freightCost"
                            v-model.number="freightCost"
                            type="number"
                            class="modern-input"
                            placeholder="0.00"
                            step="0.01"
                            min="0"
                            @focus="selectZeroFreight"
                          />
                        </div>
                      </div>
                      <div class="form-item">
                        <span class="form-label">快捷添加附加费</span>
                        <div class="quick-cost-actions">
                          <button v-for="name in quickCostNames" :key="name" type="button" class="quick-cost-button" :disabled="costLimitReached" @click="addOtherCost(name)">
                            <Plus :size="12" aria-hidden="true" />{{ name }}
                          </button>
                          <button type="button" class="quick-cost-button custom-cost-button" :disabled="costLimitReached" @click="addOtherCost()">
                            <Plus :size="12" aria-hidden="true" />自定义费用
                          </button>
                        </div>
                      </div>
                    </div>

                    <div class="other-costs">
                      <div class="cost-heading">
                        <span class="form-label">其它费用</span>
                        <span v-if="otherCosts.length" class="field-note">共 {{ otherCosts.length }} 项</span>
                      </div>
                      <div v-if="otherCosts.length" ref="costListElement" class="cost-list">
                        <div v-for="(item, index) in otherCosts" :key="item.id" class="cost-row">
                          <input
                            v-model="item.note"
                            type="text"
                            class="modern-input cost-note"
                            placeholder="费用说明"
                            :maxlength="isStandaloneLogistics ? 120 : undefined"
                            :aria-label="`第 ${index + 1} 项其它费用说明`"
                          />
                          <div class="money-input">
                            <span aria-hidden="true">¥</span>
                            <input
                              v-model.number="item.amount"
                              type="number"
                              class="modern-input"
                              placeholder="0.00"
                              step="0.01"
                              min="0"
                              :aria-label="`第 ${index + 1} 项其它费用金额`"
                            />
                          </div>
                          <button type="button" class="remove-cost-button" title="删除该费用" :aria-label="`删除第 ${index + 1} 项其它费用`" @click="removeOtherCost(index)">
                            <X :size="14" aria-hidden="true" />
                          </button>
                        </div>
                      </div>
                      <span v-else class="field-note">暂无附加费用</span>
                    </div>
                  </section>
                </form>
              </section>
            </div>

            <section
              v-if="isReceiptMode"
              class="content-card receipt-card"
              aria-label="回单凭证"
            >
              <div class="card-header">
                <div>
                  <h3>{{ currentMode === 'view_receipt' ? '回单图片' : '上传回单' }}</h3>
                  <p>
                    {{ currentMode === 'view_receipt'
                      ? '点击图片可放大查看'
                      : '支持点击选择或将图片拖入下方区域' }}
                  </p>
                </div>
                <span class="file-type-label">JPG / PNG</span>
              </div>

              <div class="receipt-card-body">
                <div
                  id="receiptContent"
                  class="receipt-uploader"
                  :class="{ 'is-drag-over': receiptDragOver }"
                  :style="{ '--receipt-rotation': receiptRotation + 'deg' }"
                  @dragenter.prevent="handleDragEnter"
                  @dragover.prevent="handleDragEnter"
                  @dragleave.prevent="receiptDragOver = false"
                  @drop.prevent="handleDrop"
                >
                  <input
                    v-if="currentMode === 'receipt'"
                    id="receiptImageInput"
                    ref="receiptInput"
                    type="file"
                    accept="image/*"
                    class="visually-hidden"
                    :disabled="receiptBusy"
                    @change="previewReceiptImage"
                  />

                  <button
                    v-if="currentMode === 'receipt' && !receiptPreviewSrc"
                    id="receiptUploadPrompt"
                    type="button"
                    class="receipt-upload-prompt"
                    :disabled="receiptBusy"
                    @click="triggerFileInput"
                  >
                    <span class="upload-icon" aria-hidden="true">
                      <svg viewBox="0 0 24 24">
                        <path d="M12 16V4M7 9l5-5 5 5"></path>
                        <path d="M5 14v4a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-4"></path>
                      </svg>
                    </span>
                    <strong>选择或拖入回单图片</strong>
                    <span>建议上传清晰、完整的回单凭证</span>
                  </button>

                  <img
                    v-if="receiptPreviewSrc"
                    :key="receiptPreviewSrc"
                    id="receiptImagePreview"
                    ref="receiptPreviewImageRef"
                    :src="receiptPreviewSrc"
                    class="receipt-image-preview"
                    :class="{ 'is-quarter-turn': receiptRotation % 180 !== 0 }"
                    alt="回单图片预览"
                    decoding="async"
                    @load="receiptPreviewStatus = 'loaded'"
                    @error="handleReceiptPreviewError"
                    @click="openLargeImagePreview"
                  />
                  <p v-if="receiptPreviewStatus === 'loading'" class="receipt-preview-status" role="status">
                    图片加载中…
                  </p>
                  <p v-else-if="receiptPreviewStatus === 'error'" class="receipt-preview-status" role="status">
                    回单图片加载失败
                  </p>

                  <button
                    v-if="selectedReceiptFile && receiptPreviewStatus === 'loaded'"
                    id="receiptRotateBtn"
                    type="button"
                    class="receipt-rotate-button"
                    title="顺时针旋转图片"
                    aria-label="顺时针旋转图片"
                    :disabled="receiptBusy"
                    @click.stop="rotateReceiptImage"
                  >
                    <svg viewBox="0 0 24 24" aria-hidden="true">
                      <path d="M21 2v6h-6"></path>
                      <path d="M21 13a9 9 0 1 1-3-7.7L21 8"></path>
                    </svg>
                  </button>
                </div>
              </div>
            </section>
          </div>

          <footer class="action-modal-footer" :class="{ 'logistics-footer': isLogisticsMode }">
            <div v-if="isLogisticsMode" class="logistics-total">
              <span>费用合计</span>
              <strong>¥ {{ totalCost.toFixed(2) }}</strong>
              <small>（基础运费 ¥{{ baseFreight.toFixed(2) }} + 其它费用 ¥{{ additionalCost.toFixed(2) }}）</small>
            </div>
            <button
              v-else
              type="button"
              class="button button-secondary"
              :disabled="receiptBusy || logisticsSaving"
              @click="closeShippedActionModal"
            >
              关闭
            </button>
            <div class="footer-actions">
              <button v-if="isLogisticsMode" class="button button-secondary" type="button" :disabled="logisticsSaving" @click="closeShippedActionModal">
                取消
              </button>
              <button
                v-if="currentMode === 'audit'"
                id="btnAuditRevoke"
                type="button"
                class="button button-danger"
                @click="submitRevokeShipOrder"
              >
                撤销出库
              </button>
              <button
                v-if="currentMode === 'audit'"
                id="btnAuditConfirm"
                type="button"
                class="button button-primary"
                @click="submitAuditShipOrder"
              >
                确认审核
              </button>
              <button
                v-if="isLogisticsEntryMode"
                id="btnEditConfirm"
                type="button"
                class="button button-primary"
                :disabled="logisticsSaving"
                @click="submitEditShipOrder"
              >
                <Check v-if="!logisticsSaving" :size="15" aria-hidden="true" />
                {{ logisticsSaving ? '正在保存…' : logisticsSubmitText }}
              </button>
              <button
                v-if="currentMode === 'receipt'"
                id="btnReceiptDelete"
                type="button"
                class="button button-secondary"
                :disabled="receiptBusy || !receiptPreviewSrc"
                @click="clearReceiptImage"
              >
                清除图片
              </button>
              <button
                v-if="currentMode === 'receipt'"
                id="btnReceiptUpload"
                type="button"
                class="button button-primary"
                :disabled="receiptBusy || !selectedReceiptFile || receiptPreviewStatus !== 'loaded'"
                @click="submitReceiptImage"
              >
                {{ receiptUploading ? receiptUploadLabel : '确认上传' }}
              </button>
              <button
                v-if="canDeleteReceipt"
                id="btnRealDeleteReceipt"
                type="button"
                class="button button-danger"
                :disabled="receiptBusy"
                @click="deleteRealReceiptImage"
              >
                {{ receiptDeleting ? '删除中…' : '删除凭证' }}
              </button>
              <button
                v-if="currentMode === 'view_receipt'"
                id="btnDownloadReceipt"
                type="button"
                class="button button-primary"
                :disabled="receiptBusy || !receiptOriginalUrl"
                @click="downloadReceiptImage"
              >
                下载凭证
              </button>
            </div>
          </footer>
        </section>
    </div>

    <!-- 大图预览模态框 -->
    <div
      v-if="showLargePreview"
      class="large-preview"
      @click="closeLargePreview"
    >
      <button
        type="button"
        class="large-preview-close"
        title="关闭预览"
        aria-label="关闭图片预览"
        @click="closeLargePreview"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="m6 6 12 12M18 6 6 18"></path>
        </svg>
      </button>
      <img
        :src="largePreviewSrc"
        :class="{ 'is-quarter-turn': receiptRotation % 180 !== 0 }"
        :style="{ transform: 'rotate(' + receiptRotation + 'deg)' }"
        alt="回单图片大图预览"
        decoding="async"
        @click.stop
      />
    </div>

    <!-- 顶部消息提示 -->
    <Transition name="notice">
      <div
        v-if="messageVisible"
        class="page-notice"
        :class="`notice-${messageType}`"
        role="status"
        aria-live="polite"
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="9"></circle>
          <path v-if="messageType === 'success'" d="m8 12 2.7 2.7L16.5 9"></path>
          <path v-else d="M12 8v5M12 17h.01"></path>
        </svg>
        {{ messageText }}
      </div>
    </Transition>
  </teleport>

  <CustomModal
    v-model:visible="clearConfirmVisible"
    title="清空表单"
    message="确定清空本次填写的内容吗？"
    confirm-text="清空"
    danger
    @confirm="clearLogisticsForm"
  />
  <CustomModal
    v-model:visible="deleteConfirmVisible"
    type="warning"
    title="删除回单凭证"
    message="确定要彻底删除这张回单图片吗？此操作会同时删除数据库记录和图片文件，且无法恢复。"
    confirm-text="确定删除"
    cancel-text="取消"
    danger
    @confirm="confirmDeleteReceiptImage"
  />
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onUnmounted } from 'vue'
import { Check, ChevronDown, Copy, Eraser, Plus, X } from '@lucide/vue'
import { useUserStore } from '@/stores/user'
import { useOrderStore } from '@/stores/order'
import request from '@/api/request'
import CustomModal from '@/components/CustomModal.vue'
import { currentBusinessDate, documentNumberProblem } from '@/utils/documentNumbers'
import { copyToClipboard } from '@/utils/tools'

const userStore = useUserStore()
const orderStore = useOrderStore()

const emit = defineEmits(['refresh', 'receipt-changed', 'shipment-saved'])

const visible = ref(false)
const targetOrderId = ref(null)
const targetStockRevision = ref(null)
const targetShipmentId = ref(null)
const shipmentFormElement = ref(null)
const logisticsFormElement = ref(null)
const shipmentStores = ref([])
const shipmentSenderDefaults = ref({})
const shipmentForm = ref({})
const documentNumberButton = ref(null)
const shipmentNumberError = ref('')
let appliedSenderDefaults = {}
let originalShipmentStoreId = null
let shipmentRequestKey = ''
const logisticsSaving = ref(false)
const modalTitle = ref('已出库订单管理')
const modalSubtitle = ref('请选择对当前出库订单的操作指令')
const logisticsSubmitText = ref('修改完成')
const currentMode = ref('entry')
const deleteConfirmVisible = ref(false)
const clearConfirmVisible = ref(false)
const goodsExpanded = ref(false)

const isLogisticsEntryMode = computed(() =>
  ['create', 'entry', 'edit'].includes(currentMode.value)
)
const isLogisticsMode = computed(() => currentMode.value === 'audit' || isLogisticsEntryMode.value)
const isStandaloneLogistics = computed(() => currentMode.value === 'create' || targetShipmentId.value !== null)
const documentNumber = computed(() => isStandaloneLogistics.value ? shipmentForm.value.shipment_no : currentOrderInfo.value.orderNumber)
const currentSenderDefaults = computed(() => shipmentSenderDefaults.value[shipmentForm.value.store_id])
const documentEndpoint = computed(() => targetShipmentId.value === null
  ? `/orders/${targetOrderId.value}`
  : `/logistics-shipments/${targetShipmentId.value}`)
const isReceiptMode = computed(() =>
  ['receipt', 'view_receipt'].includes(currentMode.value)
)
const canDeleteReceipt = computed(() =>
  currentMode.value === 'view_receipt' && userStore.hasPerm('touch.receipt.delete')
)
const shouldShowGoodsToggle = computed(() =>
  currentOrderInfo.value.goodsItemCount > 2
)
const displayedGoodsInfo = computed(() => {
  if (goodsExpanded.value && shouldShowGoodsToggle.value && currentGoodsOrder) {
    return getGoodsDisplayData(currentGoodsOrder, true).fullText
  }
  return currentOrderInfo.value.goodsPreview
})

// 当前订单信息
const currentOrderInfo = ref({
  orderNumber: '',
  store: '',
  customer: '',
  receiverName: '',
  receiverPhone: '',
  receiverAddress: '',
  goodsPreview: '',
  goodsItemCount: 0
})
let currentGoodsOrder = null

// 消息提示状态
const messageVisible = ref(false)
const messageText = ref('')
const messageType = ref('success')

// 拖动相关状态
const isDragging = ref(false)
const dragStartX = ref(0)
const dragStartY = ref(0)
const modalX = ref(0)
const modalY = ref(0)

const modalStyle = computed(() => ({
  transform: `translate(${modalX.value}px, ${modalY.value}px)`
}))

// 显示顶部消息提示
const showMessage = (text, type = 'success') => {
  messageText.value = text
  messageType.value = type
  messageVisible.value = true

  setTimeout(() => {
    messageVisible.value = false
  }, 3000)
}

// 从本地存储加载弹窗位置
const loadModalPosition = () => {
  try {
    const savedPosition = localStorage.getItem('shippedActionModalPosition')
    if (savedPosition) {
      const { x, y } = JSON.parse(savedPosition)
      modalX.value = x
      modalY.value = y
    } else {
      // 默认居中
      modalX.value = 0
      modalY.value = 0
    }
  } catch (e) {
    console.error('加载弹窗位置失败', e)
    modalX.value = 0
    modalY.value = 0
  }
}

// 保存弹窗位置到本地存储
const saveModalPosition = () => {
  try {
    localStorage.setItem('shippedActionModalPosition', JSON.stringify({
      x: modalX.value,
      y: modalY.value
    }))
  } catch (e) {
    console.error('保存弹窗位置失败', e)
  }
}

// 开始拖动
const handleMouseDown = (event) => {
  // 只允许点击头部区域拖动
  if (!event.target.closest('.modal-header')) return

  isDragging.value = true
  dragStartX.value = event.clientX - modalX.value
  dragStartY.value = event.clientY - modalY.value

  document.addEventListener('mousemove', handleMouseMove)
  document.addEventListener('mouseup', handleMouseUp)

  event.preventDefault()
}

// 拖动中
const handleMouseMove = (event) => {
  if (!isDragging.value) return

  modalX.value = event.clientX - dragStartX.value
  modalY.value = event.clientY - dragStartY.value

  event.preventDefault()
}

// 结束拖动
const handleMouseUp = () => {
  if (isDragging.value) {
    isDragging.value = false
    saveModalPosition()

    document.removeEventListener('mousemove', handleMouseMove)
    document.removeEventListener('mouseup', handleMouseUp)
  }
}

// 审核相关
const carrierName = ref('')
const logisticsNo = ref('')
const carrierTags = ref([])
const shippingMethod = ref('0')
const shippingCustom = ref('')
const shippingMethodOptions = [
  { value: '0', label: '物流' },
  { value: '1', label: '零担快运' },
  { value: '2', label: '快递' },
  { value: '3', label: '专车' },
  { value: '4', label: '其它' }
]
const carrierNamePatterns = [
  /物流|货运|专线|运输/,
  /零担|快运|安能|德邦/,
  /快递|速递|速运|顺丰|邮政|中通|圆通|申通|韵达|极兔|京东/
]
const sortedCarrierTags = computed(() => {
  const preferred = carrierNamePatterns[shippingMethod.value]
  if (!preferred) return carrierTags.value
  return [...carrierTags.value].sort((a, b) => Number(preferred.test(b)) - Number(preferred.test(a)))
})

const freightCost = ref(0)
const otherCosts = ref([])
const quickCostNames = ['装卸费', '送货费', '保价费']
const costListElement = ref(null)
const costLimitReached = computed(() => isStandaloneLogistics.value && otherCosts.value.length >= 49)
let nextCostId = 0
const newCost = (note, amount) => ({ id: ++nextCostId, note, amount })
const selectZeroFreight = event => {
  if (event.target.value && Number(event.target.value) === 0) event.target.select()
}
const addOtherCost = async (note = '') => {
  if (costLimitReached.value) return
  otherCosts.value.push(newCost(note, ''))
  await nextTick()
  const row = costListElement.value?.lastElementChild
  row?.querySelector(note ? '.money-input input' : '.cost-note')?.focus()
}
const removeOtherCost = (index) => {
  otherCosts.value.splice(index, 1)
}

const baseFreight = computed(() => Number(freightCost.value) || 0)
const additionalCost = computed(() => otherCosts.value.reduce((sum, item) => sum + (Number(item.amount) || 0), 0))
const totalCost = computed(() => baseFreight.value + additionalCost.value)

const buildFreightCosts = (includeInvalid = false) => [
  { type: 'freight', note: '运费', amount: Number(freightCost.value || 0) },
  ...otherCosts.value.map(item => ({
    type: 'other',
    note: item.note.trim() || '其它费用',
    amount: Number(item.amount || 0)
  }))
].filter(item => includeInvalid ? item.amount !== 0 : item.amount > 0)

const saveCarrierTag = async (method, carrier) => {
  if (!['0', '1', '2'].includes(method) || !carrier) return
  try {
    await request.post('/carrier_tags', { tag: carrier })
  } catch (error) {
    console.error('保存承运商快捷标签失败:', error)
  }
}

// 回单相关
const receiptInput = ref(null)
const receiptPreviewImageRef = ref(null)
const receiptOriginalUrl = ref('')
const receiptPreviewSrc = ref('')
const receiptPreviewStatus = ref('')
const selectedReceiptFile = ref(null)
const receiptDragOver = ref(false)
const receiptUploading = ref(false)
const receiptDeleting = ref(false)
const receiptRotation = ref(0)
const receiptUploadLabel = ref('')
const receiptBusy = computed(() => receiptUploading.value || receiptDeleting.value)
const showLargePreview = ref(false)
const largePreviewSrc = ref('')
let originalReceiptBlobUrl = ''

// 仅保留当前操作订单，避免弹窗长期持有整份订单列表。
let targetOrderLocal = null

// 获取商品摘要（兼容新旧订单）
const getGoodsDisplayData = (order, includeFullText = false) => {
  if (!order) {
    return {
      fullText: '',
      previewText: '',
      itemCount: 0
    }
  }

  if (Array.isArray(order.order_goods) && order.order_goods.length > 0) {
    const formatLine = (item, index) =>
      `${index + 1}. ${item.goods_name || '—'}${item.spec ? ` ${item.spec}` : ''} × ${item.quantity ?? 0}${item.unit || ''}（${item.packages ?? 0}件）`
    const items = order.order_goods
    const totalPkg = order.total_packages ?? items.reduce((sum, item) => sum + (Number(item.packages) || 0), 0)
    const units = new Set()
    let totalQty = 0
    for (const item of items) {
      units.add(item.unit || '')
      totalQty += Number(item.quantity) || 0
    }
    const totalLine = units.size === 1
      ? `总计：${totalQty}${items[0].unit || ''}，${totalPkg}件`
      : `共 ${items.length} 种商品，${totalPkg}件`
    const previewLines = items.slice(0, 2).map(formatLine)
    return {
      fullText: includeFullText ? [...items.map(formatLine), totalLine].join('\n') : '',
      previewText: [...previewLines, totalLine].join('\n'),
      itemCount: items.length
    }
  }

  const legacyText = `商品：${order.goods_name || '-'}\n重量：${order.goods_weight || '-'}\n件数：${order.goods_quantity || '-'}`
  return {
    fullText: legacyText,
    previewText: legacyText,
    itemCount: 1
  }
}

// 加载物流公司标签
const fetchCarrierTags = async () => {
  try {
    const response = await request({ url: '/carrier_tags', method: 'GET' })
    carrierTags.value = Array.isArray(response)
      ? [...new Set(response.filter(tag => typeof tag === 'string').map(tag => tag.trim()).filter(Boolean))]
      : []
  } catch (error) {
    carrierTags.value = []
  }
}

// 清除回单图片
const clearReceiptImage = () => {
  if (receiptInput.value) receiptInput.value.value = ''
  if (originalReceiptBlobUrl) URL.revokeObjectURL(originalReceiptBlobUrl)

  originalReceiptBlobUrl = ''
  receiptRotation.value = 0
  selectedReceiptFile.value = null
  receiptPreviewSrc.value = ''
  receiptPreviewStatus.value = ''
  receiptDragOver.value = false
  showLargePreview.value = false
  largePreviewSrc.value = ''
}

const loadOrderLogistics = (order) => {
  if (!order) return

  let fullNo = order.logistics_no || ''
  if (['暂未录入单号', '无单号记录', '暂无记录'].includes(fullNo)) {
    fullNo = ''
  }

  if (targetShipmentId.value !== null) {
    carrierName.value = order.carrier_name || ''
    logisticsNo.value = order.tracking_number || ''
  } else if (fullNo.includes('-')) {
    const parts = fullNo.split('-')
    carrierName.value = parts[0] || ''
    logisticsNo.value = parts.slice(1).join('-') || ''
  } else {
    carrierName.value = ''
    logisticsNo.value = fullNo
  }

  if (!Array.isArray(order.freight_costs)) return

  order.freight_costs.forEach(item => {
    if (item.type === 'freight') {
      freightCost.value = item.amount || 0
    } else if (item.type === 'other') {
      otherCosts.value.push(newCost(item.note || '', item.amount || 0))
    }
  })
}

const fillShipmentSender = () => {
  if (currentMode.value !== 'create') return
  const fields = shipmentForm.value
  const defaults = currentSenderDefaults.value || {}
  for (const key of ['sender_name', 'sender_address']) {
    if (!fields[key] || fields[key] === appliedSenderDefaults[key]) fields[key] = defaults[key] || ''
  }
  appliedSenderDefaults = defaults
}

const resetLogisticsFields = () => {
  carrierName.value = ''
  logisticsNo.value = ''
  freightCost.value = 0
  otherCosts.value = []
  shippingMethod.value = '0'
  shippingCustom.value = ''
}

const clearLogisticsForm = () => {
  if (logisticsSaving.value || !isLogisticsEntryMode.value) return
  resetLogisticsFields()
  if (isStandaloneLogistics.value) {
    Object.assign(shipmentForm.value, {
      sender_name: '',
      sender_address: '',
      receiver_name: '',
      receiver_phone: '',
      receiver_address: '',
      goods_description: '',
      remark: ''
    })
    fillShipmentSender()
  }
}

const copyDocumentNumber = async () => {
  const copied = await copyToClipboard(documentNumber.value)
  showMessage(copied ? '编号已复制' : '复制失败，请手动复制', copied ? 'success' : 'error')
}

const fillShipmentNumber = async form => {
  try {
    const result = await request.get('/logistics-shipments/next-number')
    if (visible.value && currentMode.value === 'create' && shipmentForm.value === form && !shipmentNumberError.value) {
      form.shipment_no = result?.number || ''
    }
  } catch {
    // Let the server assign the number on submit if a preview is unavailable.
  }
}

// 打开弹窗
const open = (orderId, mode, selectedOrder) => {
  if (receiptBusy.value || logisticsSaving.value) return
  clearReceiptImage()
  receiptOriginalUrl.value = ''
  currentGoodsOrder = null
  targetOrderId.value = orderId
  currentMode.value = mode
  deleteConfirmVisible.value = false
  clearConfirmVisible.value = false
  shipmentNumberError.value = ''

  const order = mode === 'create' ? null : (
    selectedOrder ?? orderStore.allOrders.find(o => String(o.id) === String(orderId))
  )
  targetOrderLocal = order || null
  currentGoodsOrder = order
  targetStockRevision.value = order?.stock_revision ?? null
  targetShipmentId.value = order?.shipmentId ?? null
  if (isStandaloneLogistics.value && isLogisticsEntryMode.value) {
    shipmentStores.value = selectedOrder?.stores || []
    shipmentSenderDefaults.value = mode === 'create' ? selectedOrder?.senderDefaults || {} : {}
    appliedSenderDefaults = {}
    originalShipmentStoreId = order?.store_id ?? null
    shipmentRequestKey = mode === 'create'
      ? Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('')
      : ''
    shipmentForm.value = {
      store_id: order?.store_id ?? selectedOrder?.store_id ?? '',
      shipment_no: order?.shipment_no || order?.order_number || '',
      shipped_date: order?.shipped_date || order?.created_at?.slice(0, 10) || currentBusinessDate(),
      sender_name: order?.sender_name || '',
      sender_address: order?.sender_address || '',
      receiver_name: order?.receiver_name || '',
      receiver_phone: order?.receiver_phone || '',
      receiver_address: order?.receiver_address || '',
      goods_description: order?.goods_description || '',
      remark: order?.remark || ''
    }
    fillShipmentSender()
  }

  if (isReceiptMode.value) {
    const viewing = mode === 'view_receipt'
    modalTitle.value = viewing ? '回单凭证详情' : '回单凭证管理'
    modalSubtitle.value = viewing
      ? '查看、下载或删除该订单的回单凭证'
      : '上传或替换该订单的发货回单图片'
    receiptOriginalUrl.value = String(order?.receipt_img_url || '').trim()
    receiptPreviewSrc.value = receiptOriginalUrl.value
    if (receiptPreviewSrc.value) receiptPreviewStatus.value = 'loading'

    loadModalPosition()
    visible.value = true
    return
  }

  resetLogisticsFields()
  goodsExpanded.value = false
  const goodsDisplayData = getGoodsDisplayData(order)
  currentOrderInfo.value = {
    orderNumber: order?.order_number || '',
    store: order?.store_name || (order?.store_id ? `门店 #${order.store_id}` : ''),
    customer: order?.order_client || '',
    receiverName: order?.contact_person || order?.receiver_name || '',
    receiverPhone: order?.contact_phone || order?.receiver_phone || '',
    receiverAddress: order?.contact_address || order?.receiver_address || '',
    goodsPreview: goodsDisplayData.previewText,
    goodsItemCount: goodsDisplayData.itemCount
  }

  if (order) {
    const existingMethod = String(order.shipping_method ?? '')
    shippingMethod.value = shippingMethodOptions.some(option => option.value === existingMethod)
      ? existingMethod
      : '0'
    shippingCustom.value = order.shipping_custom || ''
  }

  if (mode === 'audit') {
    modalTitle.value = '已出库订单管理'
    modalSubtitle.value = '核对物流与费用信息，并选择审核或撤销出库'
  } else if (isLogisticsEntryMode.value) {
    const isEntryMode = mode !== 'edit'
    modalTitle.value = isEntryMode ? '录入物流与运费信息' : '修改物流与运费信息'
    modalSubtitle.value = isEntryMode
      ? '物流管理 · 补充承运、单号与费用信息'
      : '更新该订单已有的物流与费用信息'
    logisticsSubmitText.value = isEntryMode ? '录入完成' : '修改完成'
  }

  if (isLogisticsMode.value) {
    loadOrderLogistics(order)
    fetchCarrierTags()
  }

  loadModalPosition()
  visible.value = true
  if (mode === 'create') void fillShipmentNumber(shipmentForm.value)
}

// 关闭弹窗
const closeShippedActionModal = () => {
  if (receiptBusy.value || logisticsSaving.value) return
  visible.value = false
  deleteConfirmVisible.value = false
  clearConfirmVisible.value = false
  clearReceiptImage()
  receiptOriginalUrl.value = ''
  targetOrderLocal = null
  currentGoodsOrder = null
}

// 1. 撤销出库：已出库订单按流程退回已完成，不直接回到未完成
const submitRevokeShipOrder = async () => {
  const id = targetOrderId.value
  try {
    await request({
      url: `/orders/${id}`,
      method: 'PUT',
      data: { status: 'completed', stockRevision: targetStockRevision.value }
    })
    showMessage('已撤销出库，订单已恢复为已完成状态', 'success')
    closeShippedActionModal()
    emit('refresh')
  } catch (e) {
    showMessage(e?.response?.data?.message || '撤销出库失败，请重试', 'error')
  }
}

// 2. 确认审核
const submitAuditShipOrder = async () => {
  if (!logisticsFormElement.value?.reportValidity()) return
  const id = targetOrderId.value

  const carrier = carrierName.value.trim()
  const no = logisticsNo.value.trim()

  let finalLogisticsNo = ''
  const shouldPersistCarrier = !['3', '4'].includes(shippingMethod.value)
  if (carrier && no && shouldPersistCarrier) {
    finalLogisticsNo = `${carrier}-${no}`
  } else if (no) {
    finalLogisticsNo = no
  } else {
    finalLogisticsNo = '无单号记录'
  }

  const freightData = buildFreightCosts()

  // 保存历史标签。专车和其它属于临时信息，不进入快捷标签库。
  const order = targetOrderLocal
  await saveCarrierTag(shippingMethod.value, carrier)

  const isAccountOrder = Boolean(
    String(order?.order_number || '').trim() &&
    Array.isArray(order?.order_goods) &&
    order.order_goods.length > 0
  )

  // 新结构销售订单先保存物流，再通过独立审核请求生成客户账户流水。
  // 旧结构订单保留原来的审核状态写入方式。
  try {
    const logisticsPayload = {
      status: 'shipped',
      stockRevision: targetStockRevision.value,
      audit_state: isAccountOrder ? 0 : 1,
      shipping_method: Number(shippingMethod.value),
      shipping_custom: shippingMethod.value === '4' ? shippingCustom.value.trim() : '',
      logistics_no: finalLogisticsNo,
      freight_costs: freightData
    }

    await request({
      url: `/orders/${id}`,
      method: 'PUT',
      data: logisticsPayload
    })

    if (isAccountOrder) {
      await request({
        url: `/orders/${id}`,
        method: 'PUT',
        data: { audit_state: 1 }
      })
    }

    showMessage(
      isAccountOrder ? '物流信息已保存，订单审核入账成功！' : '物流信息录入成功！',
      'success'
    )
    closeShippedActionModal()
    emit('refresh')
  } catch (e) {
    showMessage(
      e?.response?.data?.message || '网络通信异常，未能成功完成审核',
      'error'
    )
  }
}

// 3. 修改物流和运费信息
const submitEditShipOrder = async () => {
  if (logisticsSaving.value) return
  const standalone = isStandaloneLogistics.value
  const creating = currentMode.value === 'create'
  if (standalone && !shipmentFormElement.value?.reportValidity()) return
  if (!logisticsFormElement.value?.reportValidity()) return
  const carrier = carrierName.value.trim()
  const no = logisticsNo.value.trim()
  const method = shippingMethod.value
  // 已审核销售单录物流时仅更新物流字段，保留原订单状态和审核状态。
  const recording = creating || (
    currentMode.value === 'entry' && Number(targetOrderLocal?.audit_state) !== 1
  )
  const payload = {
    shipping_method: Number(method),
    shipping_custom: method === '4' ? shippingCustom.value.trim() : '',
    freight_costs: buildFreightCosts(standalone)
  }
  logisticsSaving.value = true
  let response
  try {
    if (standalone) {
      const { shipment_no: shipmentNumber, store_id: storeId, ...shipmentDetails } = shipmentForm.value
      const data = {
        ...payload, ...shipmentDetails, carrier_name: carrier, tracking_number: no,
        ...(creating || storeId !== originalShipmentStoreId ? { store_id: storeId } : {})
      }
      response = creating
        ? await request.post('/logistics-shipments', { ...data, shipment_no: shipmentNumber, request_key: shipmentRequestKey })
        : await request.put(documentEndpoint.value, data)
      if (!response?.data?.id) throw new Error('服务端未返回物流单')
    } else {
      const finalLogisticsNo = carrier && no && !['3', '4'].includes(method)
        ? `${carrier}-${no}`
        : no || '无单号记录'
      response = await request.put(documentEndpoint.value, {
        ...payload,
        logistics_no: finalLogisticsNo,
        ...(recording ? { status: 'shipped', stockRevision: targetStockRevision.value } : {})
      })
    }
  } catch (error) {
    const problem = creating && documentNumberProblem(error)
    if (problem) {
      shipmentForm.value.shipment_no = problem.suggestedNumber || ''
      const duplicate = error.response?.data?.code === 'duplicate_document_number'
      shipmentNumberError.value = problem.suggestedNumber
        ? duplicate
          ? '物流单编号重复，已更新编号，请确认后再次提交。'
          : '物流单编号已更新，请确认后再次提交。'
        : error.response.data.message
      logisticsSaving.value = false
      await nextTick()
      documentNumberButton.value?.focus()
      return
    }
    showMessage(error.response?.data?.message || '保存物流与运费信息失败，请重试', 'error')
    return
  } finally {
    logisticsSaving.value = false
  }

  closeShippedActionModal()
  if (standalone) {
    emit('shipment-saved', { shipment: response.data, created: creating })
  } else {
    emit('refresh')
  }
  showMessage(`物流与运费信息${recording ? '录入' : '修改'}成功！`)
  void saveCarrierTag(method, carrier)
}

const triggerFileInput = () => {
  if (!receiptBusy.value) receiptInput.value?.click()
}

const handleDragEnter = () => {
  if (currentMode.value === 'receipt' && !receiptBusy.value) receiptDragOver.value = true
}

const selectReceiptFile = (file) => {
  if (currentMode.value !== 'receipt' || receiptBusy.value || !file) return
  if (!file.type.startsWith('image/')) {
    showMessage('请选择有效的图片文件（如 JPG、PNG）', 'error')
    return
  }

  clearReceiptImage()
  selectedReceiptFile.value = file
  originalReceiptBlobUrl = URL.createObjectURL(file)
  receiptPreviewSrc.value = originalReceiptBlobUrl
  receiptPreviewStatus.value = 'loading'
}

const handleDrop = (event) => {
  receiptDragOver.value = false
  selectReceiptFile(event.dataTransfer.files[0])
}

const previewReceiptImage = (event) => selectReceiptFile(event.target.files[0])

const handleReceiptPreviewError = () => {
  if (selectedReceiptFile.value) {
    clearReceiptImage()
    showMessage('图片加载失败，请重新选择', 'error')
  } else {
    receiptPreviewStatus.value = 'error'
  }
}

const rotateReceiptImage = () => {
  if (!receiptBusy.value) receiptRotation.value = (receiptRotation.value + 90) % 360
}

const prepareReceiptFile = async (file) => {
  const rotation = receiptRotation.value
  if (!rotation) return file

  const image = receiptPreviewImageRef.value
  if (!image?.naturalWidth || !image.naturalHeight) throw new Error('图片尚未加载完成')
  const canvas = document.createElement('canvas')
  const quarterTurn = rotation % 180 !== 0
  canvas.width = quarterTurn ? image.naturalHeight : image.naturalWidth
  canvas.height = quarterTurn ? image.naturalWidth : image.naturalHeight
  const context = canvas.getContext('2d')
  if (!context) throw new Error('无法旋转图片')

  context.translate(canvas.width / 2, canvas.height / 2)
  context.rotate(rotation * Math.PI / 180)
  context.drawImage(image, -image.naturalWidth / 2, -image.naturalHeight / 2)

  const isJpeg = file.type === 'image/jpeg'
  const blob = await new Promise(resolve => canvas.toBlob(resolve, isJpeg ? 'image/jpeg' : 'image/png', 0.95))
  if (!blob) throw new Error('无法保存旋转后的图片')
  return new File([blob], `receipt.${isJpeg ? 'jpg' : 'png'}`, { type: blob.type })
}

const applyReceiptChange = (orderId, imageUrl) => {
  if (targetShipmentId.value === null) {
    const order = orderStore.allOrders.find(item => String(item.id) === String(orderId))
    if (order) order.receipt_img_url = imageUrl
  }
  emit('receipt-changed', { orderId, imageUrl })
}

const submitReceiptImage = async () => {
  const file = selectedReceiptFile.value
  if (!file || receiptBusy.value || receiptPreviewStatus.value !== 'loaded') return

  const orderId = targetOrderId.value
  let saved = false
  receiptUploading.value = true
  receiptUploadLabel.value = receiptRotation.value ? '正在处理图片…' : '上传中…'
  try {
    const formData = new FormData()
    formData.append('receipt_image', await prepareReceiptFile(file))
    receiptUploadLabel.value = '上传中…'
    const response = await request({
      url: `${documentEndpoint.value}/upload_receipt`,
      method: 'POST',
      data: formData,
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
      onUploadProgress: ({ loaded, total }) => {
        if (!total) return
        receiptUploadLabel.value = loaded >= total
          ? '正在保存…'
          : `上传中 ${Math.floor(loaded / total * 100)}%`
      }
    })

    if (!response.success || !response.image_url) throw new Error(response.message || '上传失败')
    applyReceiptChange(orderId, response.image_url)
    saved = true
    showMessage('回单上传成功', 'success')
  } catch (error) {
    showMessage(error.response?.data?.message || error.message || '上传失败', 'error')
  } finally {
    receiptUploading.value = false
    if (saved) closeShippedActionModal()
  }
}

const deleteRealReceiptImage = () => {
  if (!receiptBusy.value) deleteConfirmVisible.value = true
}

const confirmDeleteReceiptImage = async () => {
  if (receiptBusy.value) return

  const orderId = targetOrderId.value
  let deleted = false
  receiptDeleting.value = true
  try {
    const response = await request.delete(`${documentEndpoint.value}/receipt`)
    if (!response.success) throw new Error(response.message || '删除失败')

    applyReceiptChange(orderId, '')
    deleted = true
    showMessage('回单图片已彻底删除', 'success')
  } catch (error) {
    showMessage(error.response?.data?.message || error.message || '删除失败', 'error')
  } finally {
    receiptDeleting.value = false
    if (deleted) closeShippedActionModal()
  }
}

const downloadReceiptImage = () => {
  if (!receiptOriginalUrl.value) return
  const link = document.createElement('a')
  link.href = receiptOriginalUrl.value
  link.download = ''
  document.body.appendChild(link)
  link.click()
  link.remove()
}

const openLargeImagePreview = () => {
  if (receiptPreviewStatus.value !== 'loaded') return
  largePreviewSrc.value = receiptPreviewSrc.value
  showLargePreview.value = true
}

const closeLargePreview = () => {
  showLargePreview.value = false
  largePreviewSrc.value = ''
}

// 暴露方法
defineExpose({
  open
})

// 监听来自UnifiedOrderList的编辑事件
const handleEditEvent = (event) => {
  const { orderId, mode, order } = event.detail
  open(orderId, mode, order)
}

onMounted(() => {
  window.addEventListener('open-shipped-action-modal', handleEditEvent)
})

onUnmounted(() => {
  clearReceiptImage()
  window.removeEventListener('open-shipped-action-modal', handleEditEvent)
  document.removeEventListener('mousemove', handleMouseMove)
  document.removeEventListener('mouseup', handleMouseUp)
})
</script>

<style scoped>
.modal-overlay {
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
  position: fixed;
  inset: 0;
  z-index: 10000;
  display: grid;
  place-items: center;
  padding: 24px;
  color: var(--text);
  background: rgba(15, 23, 42, 0.42);
  box-sizing: border-box;
}

.action-modal {
  display: grid;
  width: min(680px, calc(100vw - 48px));
  height: auto;
  max-height: 880px;
  min-height: 0;
  grid-template-rows: auto minmax(0, 1fr) auto;
  overflow: hidden;
  background: var(--page-bg);
  border: 1px solid var(--border);
  border-radius: 7px;
  box-shadow: 0 18px 48px rgba(15, 23, 42, 0.2);
  box-sizing: border-box;
  font-size: 14px;
  animation: none !important;
}

.action-modal.is-logistics-modal {
  width: min(1120px, calc(100vw - 48px));
  max-height: min(880px, calc(100vh - 40px));
  max-height: min(880px, calc(100dvh - 40px));
  border-radius: 14px;
}

.action-modal.is-dragging {
  box-shadow: 0 24px 58px rgba(15, 23, 42, 0.28);
}

.modal-header {
  display: flex;
  min-height: 78px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 16px 14px 18px;
  background: var(--panel-bg);
  border-bottom: 1px solid var(--border);
  box-sizing: border-box;
  cursor: grab;
  user-select: none;
}

.modal-header:active {
  cursor: grabbing;
}

.is-logistics-modal .modal-header {
  min-height: 66px;
  padding: 12px 18px 12px 20px;
}

.modal-heading {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 12px;
}

.modal-heading-icon {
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

.modal-heading-icon svg,
.modal-close-button svg,
.remove-cost-button svg,
.upload-icon svg,
.receipt-rotate-button svg,
.large-preview-close svg,
.page-notice svg {
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
}

.modal-heading-icon svg {
  width: 22px;
  height: 22px;
}

.modal-heading-copy {
  min-width: 0;
}

.is-logistics-modal .modal-heading-icon {
  color: var(--accent);
  border: 1px solid var(--accent-border);
  border-radius: 11px;
  box-sizing: border-box;
}

.modal-title-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
}

.is-logistics-modal .modal-heading-copy h2 {
  font-size: 17px;
}

.document-number-badge {
  display: inline-flex;
  min-width: 0;
  min-height: 22px;
  align-items: center;
  gap: 5px;
  padding: 2px 9px;
  color: #475569;
  background: #f1f5f9;
  border: 1px solid var(--border);
  border-radius: 999px;
  font-family: ui-monospace, Consolas, monospace;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
  overflow-wrap: anywhere;
}

button.document-number-badge {
  cursor: pointer;
}

.document-number-badge svg {
  flex: 0 0 auto;
  color: var(--text-muted);
}

button.document-number-badge:hover {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.shipment-number-error {
  display: block;
  margin-top: 4px;
  color: #b42318;
  font-size: 12px;
}

.modal-eyebrow {
  display: block;
  margin-bottom: 2px;
  color: var(--accent-dark);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
}

.modal-heading-copy h2 {
  margin: 0;
  color: var(--text);
  font-size: 18px;
  font-weight: 650;
  line-height: 1.3;
}

.modal-heading-copy p {
  margin: 3px 0 0;
  overflow: hidden;
  color: var(--text-secondary);
  font-size: 12px;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.modal-header-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
}

.clear-logistics-button {
  display: inline-flex;
  height: 32px;
  align-items: center;
  gap: 6px;
  padding: 0 11px;
  color: #475569;
  background: #f1f5f9;
  border: 1px solid transparent;
  border-radius: 999px;
  cursor: pointer;
  font-size: 12px;
  white-space: nowrap;
}

.clear-logistics-button:hover:not(:disabled) {
  border-color: var(--border-strong);
}

.modal-close-button {
  display: inline-flex;
  width: 34px;
  height: 34px;
  flex: 0 0 34px;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: var(--text-secondary);
  background: transparent;
  border: 1px solid transparent;
  border-radius: 5px;
  cursor: pointer;
  transition: color 0.18s ease, background 0.18s ease, border-color 0.18s ease;
}

.modal-close-button:hover {
  color: var(--text);
  background: #f8fafc;
  border-color: var(--border);
}

.modal-close-button svg {
  width: 19px;
  height: 19px;
}

.action-modal-body {
  display: flex;
  height: 100%;
  min-height: 0;
  flex-direction: column;
  gap: 14px;
  padding: 16px;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-gutter: stable;
  scrollbar-color: #cbd5e1 transparent;
  box-sizing: border-box;
}

.action-modal-body.logistics-modal-body {
  height: auto;
  display: block;
  padding: 20px;
  scrollbar-gutter: auto;
}

.logistics-layout {
  display: grid;
  grid-template-columns: minmax(0, 0.93fr) minmax(0, 1.07fr);
  gap: 16px;
}

.logistics-layout .content-card {
  min-width: 0;
  border-radius: 11px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}

.logistics-layout .card-header {
  min-height: 44px;
  padding: 7px 15px;
}

.logistics-contact-card .card-header {
  flex-wrap: wrap;
  gap: 4px 8px;
}

.shipment-date-field {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-inline-start: auto;
  color: var(--text-muted);
  font-size: 12px;
  white-space: nowrap;
}

.shipment-date-field .modern-input {
  width: 126px;
  height: 28px;
  padding-inline: 6px;
  font-variant-numeric: tabular-nums;
}

.action-modal-body::-webkit-scrollbar {
  width: 10px;
}

.action-modal-body::-webkit-scrollbar-thumb {
  background: #cbd5e1;
  border: 3px solid transparent;
  border-radius: 999px;
  background-clip: content-box;
}

.action-modal-body::-webkit-scrollbar-thumb:hover {
  background-color: #94a3b8;
}

.content-card {
  flex: 0 0 auto;
  overflow: hidden;
  background: var(--panel-bg);
  border: 1px solid #dfe5ec;
  border-radius: 7px;
}

.card-header {
  display: flex;
  min-height: 58px;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 11px 15px;
  border-bottom: 1px solid var(--border);
  box-sizing: border-box;
}

.card-header h3 {
  margin: 0;
  color: var(--text);
  font-size: 14px;
  font-weight: 650;
  line-height: 1.4;
}

.card-header p {
  margin: 2px 0 0;
  color: var(--text-muted);
  font-size: 12px;
  line-height: 1.4;
}

.contact-card-body,
.logistics-input-body {
  display: grid;
  align-content: start;
  gap: 11px;
  padding: 15px;
}

.contact-group {
  display: grid;
  gap: 7px;
  padding: 11px 12px;
  background: #f7f9fb;
  border: 1px solid var(--border);
  border-radius: 8px;
}

.contact-group-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.contact-group-header h4 {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 0;
  color: var(--text);
  font-size: 13px;
  font-weight: 650;
}

.contact-mark {
  display: grid;
  width: 20px;
  height: 20px;
  flex: 0 0 20px;
  place-items: center;
  color: #fff;
  background: var(--accent);
  border-radius: 50%;
  font-size: 11px;
  line-height: 1;
}

.recipient-mark {
  background: #0891bc;
}

.contact-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 10px;
  margin: 0;
}

.contact-fields .full-width {
  grid-column: 1 / -1;
}

.contact-value {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
}

.contact-value dd {
  min-height: 35px;
  margin: 0;
  padding: 8px 9px;
  color: var(--text);
  background: var(--panel-bg);
  border: 1px solid var(--border);
  border-radius: 6px;
  box-sizing: border-box;
  font-size: 13px;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.form-item {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 3px;
  margin: 0;
}

.form-label {
  display: flex;
  min-height: 22px;
  align-items: center;
  gap: 3px;
  margin: 0;
  color: #475569;
  font-size: 12px;
  font-weight: 400;
  line-height: 1.35;
}

.required-mark {
  color: #dc2626;
}

.shipping-method-options {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 7px;
}

.shipping-method-option {
  display: inline-flex;
  min-height: 36px;
  align-items: center;
  justify-content: center;
  gap: 5px;
  margin: 0;
  padding: 0 5px;
  color: var(--text-secondary);
  background: var(--panel-bg);
  border: 1px solid var(--border);
  border-radius: 7px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 400;
  line-height: 1;
  white-space: nowrap;
  transition: color 0.18s ease, background-color 0.18s ease, border-color 0.18s ease;
  user-select: none;
}

.shipping-method-option:hover {
  border-color: var(--accent);
  color: var(--accent);
}

.shipping-method-option.selected {
  color: var(--accent-dark);
  background: rgba(var(--accent-rgb), 0.07);
  border-color: var(--accent);
  font-weight: 650;
}

.shipping-method-option input {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
  clip-path: inset(50%);
}

.shipping-method-radio {
  width: 14px;
  height: 14px;
  flex: 0 0 14px;
  border: 1px solid var(--border-strong);
  border-radius: 50%;
  box-sizing: border-box;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}

.shipping-method-option.selected .shipping-method-radio {
  border: 4px solid var(--accent);
}

.shipping-method-option:has(input:focus-visible) {
  outline: 2px solid rgba(var(--accent-rgb), 0.35);
  outline-offset: 2px;
}

.modern-input {
  width: 100%;
  min-width: 0;
  height: 36px;
  padding: 0 10px;
  color: var(--text);
  background: var(--panel-bg);
  border: 1px solid var(--border-strong);
  border-radius: 7px;
  outline: none;
  box-sizing: border-box;
  font: inherit;
  font-size: 13px;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}

.modern-input:focus {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px rgba(var(--accent-rgb), 0.1);
}

.modern-input::placeholder {
  color: var(--text-muted);
}

.shipment-form textarea.modern-input {
  display: block;
  height: auto;
  min-height: 54px;
  padding-block: 7px;
  line-height: 1.45;
  resize: vertical;
}

.order-goods-summary {
  min-width: 0;
  padding: 0 2px;
}

.goods-summary {
  margin: 6px 0 0;
  color: var(--text-secondary);
  font-family: inherit;
  font-size: 12px;
  line-height: 1.65;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.goods-toggle-button {
  display: inline-flex;
  height: 30px;
  flex: 0 0 auto;
  align-items: center;
  gap: 4px;
  padding: 0 8px 0 10px;
  color: var(--accent-dark);
  background: var(--panel-bg);
  border: 1px solid var(--accent-border);
  border-radius: 5px;
  cursor: pointer;
  font-size: 12px;
  font-weight: 650;
  white-space: nowrap;
  transition: background 0.18s ease, border-color 0.18s ease;
}

.goods-toggle-button:hover {
  background: var(--accent-soft);
}

.goods-toggle-button svg {
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.8;
  transition: transform 0.18s ease;
}

.goods-toggle-button svg.expanded {
  transform: rotate(180deg);
}

.carrier-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.carrier-tag {
  display: inline-flex;
  min-height: 27px;
  max-width: 100%;
  align-items: center;
  gap: 3px;
  padding: 3px 9px;
  color: #475569;
  background: #f1f5f9;
  border: 1px solid transparent;
  border-radius: 999px;
  cursor: pointer;
  font-size: 12px;
  line-height: 1.3;
  overflow-wrap: anywhere;
  transition: color 0.18s ease, background 0.18s ease, border-color 0.18s ease;
}

.carrier-tag:hover {
  background: #e8edf2;
}

.carrier-tag.active {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent);
}

.carrier-tag svg {
  flex: 0 0 auto;
}

.optional-text,
.field-note {
  color: #68788f;
  font-size: 11px;
  font-weight: 400;
}

.optional-text {
  white-space: nowrap;
}

.cost-section {
  display: grid;
  gap: 10px;
  margin-top: 3px;
  padding-top: 11px;
  border-top: 1px solid var(--border);
}

.cost-entry {
  display: grid;
  grid-template-columns: minmax(100px, 1fr) minmax(0, 2fr);
  gap: 10px 12px;
}

.money-input {
  position: relative;
  min-width: 0;
}

.money-input > span {
  position: absolute;
  z-index: 1;
  top: 50%;
  left: 9px;
  color: #68788f;
  font-size: 12px;
  transform: translateY(-50%);
  pointer-events: none;
}

.money-input .modern-input {
  padding-left: 24px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.quick-cost-actions {
  display: flex;
  min-height: 36px;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
}

.quick-cost-button {
  display: inline-flex;
  min-height: 32px;
  align-items: center;
  gap: 2px;
  padding: 0 6px;
  color: #475569;
  background: #f1f5f9;
  border: 1px solid var(--border);
  border-radius: 7px;
  cursor: pointer;
  font-size: 11px;
  white-space: nowrap;
  transition: color 0.18s ease, background 0.18s ease, border-color 0.18s ease;
}

.quick-cost-button:hover:not(:disabled) {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.custom-cost-button {
  color: var(--accent-dark);
  background: var(--panel-bg);
  border: 1px dashed #79cdb5;
}

.other-costs {
  display: grid;
  gap: 4px;
}

.cost-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.cost-list {
  display: grid;
  gap: 6px;
}

.cost-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(84px, 0.32fr) 24px;
  align-items: center;
  gap: 7px;
  padding: 5px 7px;
  background: #f7f9fb;
  border: 1px solid var(--border);
  border-radius: 8px;
}

.cost-row .modern-input {
  height: 29px;
  border-color: var(--border);
  border-radius: 6px;
  font-size: 12px;
}

.cost-row .modern-input:focus {
  border-color: var(--accent);
}

.remove-cost-button {
  display: inline-flex;
  width: 24px;
  height: 27px;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: #68788f;
  background: transparent;
  border: 0;
  border-radius: 5px;
  cursor: pointer;
  transition: color 0.18s ease, background 0.18s ease;
}

.remove-cost-button:hover {
  color: #b4232f;
  background: #fff1f2;
}

.file-type-label {
  display: inline-flex;
  min-height: 25px;
  align-items: center;
  padding: 3px 9px;
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}

.receipt-card-body {
  padding: 15px;
}

.receipt-uploader {
  position: relative;
  width: 100%;
  height: 280px;
  container-type: size;
  overflow: hidden;
  background: #fff;
  border: 1px dashed var(--accent-border);
  border-radius: 7px;
  box-sizing: border-box;
  transition: background 0.18s ease, border-color 0.18s ease;
}

.receipt-uploader.is-drag-over {
  background: var(--accent-soft);
  border-color: var(--accent);
}

.receipt-preview-status {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  margin: 0;
  color: var(--text-secondary);
  pointer-events: none;
}

.receipt-upload-prompt {
  position: absolute;
  inset: 0;
  display: flex;
  width: 100%;
  height: 100%;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 7px;
  padding: 20px;
  color: var(--text-secondary);
  background: transparent;
  border: 0;
  cursor: pointer;
}

.receipt-upload-prompt:hover {
  background: var(--accent-soft);
}

.receipt-upload-prompt strong {
  color: var(--text);
  font-size: 14px;
  font-weight: 650;
}

.receipt-upload-prompt > span:last-child {
  color: var(--text-muted);
  font-size: 12px;
}

.upload-icon {
  display: inline-flex;
  width: 44px;
  height: 44px;
  align-items: center;
  justify-content: center;
  margin-bottom: 3px;
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-radius: 50%;
}

.upload-icon svg {
  width: 22px;
  height: 22px;
}

.receipt-image-preview {
  position: absolute;
  top: 50%;
  left: 50%;
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  background: #f8fafc;
  cursor: zoom-in;
  transform: translate(-50%, -50%) rotate(var(--receipt-rotation));
}

.receipt-image-preview.is-quarter-turn {
  width: 100cqh;
  height: 100cqw;
}

.receipt-rotate-button {
  position: absolute;
  top: 50%;
  left: 50%;
  z-index: 2;
  display: flex;
  width: 52px;
  height: 52px;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: var(--accent-dark);
  background: rgba(255, 255, 255, 0.88);
  border: 1px solid rgba(255, 255, 255, 0.96);
  border-radius: 50%;
  box-shadow: 0 8px 24px rgba(15, 23, 42, 0.18);
  transform: translate(-50%, -50%);
  cursor: pointer;
  transition: background 0.18s ease, transform 0.18s ease;
}

.receipt-rotate-button:hover {
  background: #fff;
  transform: translate(-50%, -50%) scale(1.06);
}

.receipt-rotate-button svg {
  width: 25px;
  height: 25px;
}

.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.action-modal-footer {
  display: flex;
  min-height: 68px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 16px;
  background: var(--panel-bg);
  border-top: 1px solid var(--border);
  box-sizing: border-box;
}

.action-modal-footer.logistics-footer {
  min-height: 64px;
  padding: 12px 20px;
}

.logistics-total {
  display: flex;
  min-width: 0;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 10px;
}

.logistics-total span {
  color: var(--text);
  font-size: 12px;
  font-weight: 650;
}

.logistics-total strong {
  color: var(--accent);
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.logistics-total small {
  color: #68788f;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.footer-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
}

.button {
  display: inline-flex;
  height: 38px;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-width: 96px;
  padding: 0 15px;
  border: 1px solid transparent;
  border-radius: 5px;
  cursor: pointer;
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  transition: color 0.18s ease, background 0.18s ease, border-color 0.18s ease,
    box-shadow 0.18s ease, transform 0.18s ease;
}

.logistics-footer .button {
  height: 36px;
  min-width: 0;
  padding-inline: 15px;
  border-radius: 8px;
}

.logistics-footer .button-primary {
  min-width: 108px;
}

.logistics-footer .button:disabled,
.modal-header-actions button:disabled,
.quick-cost-button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.button-primary {
  color: #fff;
  background: var(--accent);
  border-color: var(--accent);
}

.button-primary:hover {
  background: var(--accent-dark);
  border-color: var(--accent-dark);
  box-shadow: 0 4px 12px rgba(var(--accent-rgb), 0.22);
  transform: translateY(-1px);
}

.button-secondary {
  color: var(--text-secondary);
  background: var(--panel-bg);
  border-color: var(--border-strong);
}

.button-secondary:hover {
  color: var(--accent-dark);
  background: var(--accent-soft);
  border-color: var(--accent-border);
}

.button-danger {
  color: #fff;
  background: #ef4444;
  border-color: #ef4444;
}

.button-danger:hover {
  background: #dc2626;
  border-color: #dc2626;
  box-shadow: 0 4px 12px rgba(239, 68, 68, 0.22);
  transform: translateY(-1px);
}

button:focus-visible,
input:focus-visible,
select:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 2px;
}

.large-preview {
  position: fixed;
  inset: 0;
  z-index: 100001;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  background: rgba(15, 23, 42, 0.92);
  box-sizing: border-box;
  cursor: zoom-out;
}

.large-preview img {
  max-width: 92%;
  max-height: 92%;
  object-fit: contain;
  cursor: default;
}

.large-preview img.is-quarter-turn {
  max-width: 90vh;
  max-height: 90vw;
}

.large-preview-close {
  position: absolute;
  top: 20px;
  right: 20px;
  display: inline-flex;
  width: 38px;
  height: 38px;
  align-items: center;
  justify-content: center;
  padding: 0;
  color: #fff;
  background: rgba(255, 255, 255, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.24);
  border-radius: 5px;
  cursor: pointer;
}

.large-preview-close:hover {
  background: rgba(255, 255, 255, 0.2);
}

.large-preview-close svg {
  width: 20px;
  height: 20px;
}

.page-notice {
  position: fixed;
  top: 24px;
  left: 50%;
  z-index: 100002;
  display: flex;
  min-width: 0;
  max-width: min(520px, calc(100vw - 32px));
  min-height: 44px;
  align-items: center;
  gap: 9px;
  padding: 10px 16px;
  color: #172033;
  background: #fff;
  border: 1px solid #dfe5ec;
  border-radius: 6px;
  box-shadow: 0 10px 30px rgba(15, 23, 42, 0.16);
  transform: translateX(-50%);
  box-sizing: border-box;
  font-size: 13px;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.page-notice svg {
  width: 19px;
  height: 19px;
  flex: 0 0 19px;
}

.notice-success svg {
  color: #0f9f78;
}

.notice-error svg {
  color: #dc3545;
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

@media (max-width: 780px) {
  .modal-overlay {
    padding: 16px;
  }

  .action-modal {
    width: calc(100vw - 32px);
    height: auto;
    max-height: calc(100vh - 32px);
  }

  .modal-header {
    padding-right: 12px;
    padding-left: 14px;
  }

  .modal-heading-copy p {
    white-space: normal;
  }

  .action-modal-body {
    padding: 12px;
  }

  .receipt-uploader {
    height: 230px;
  }

  .action-modal-footer {
    align-items: stretch;
    flex-direction: column-reverse;
  }

  .footer-actions,
  .action-modal-footer > .button {
    width: 100%;
  }

  .footer-actions .button {
    min-width: 0;
    flex: 1 1 120px;
  }

  .page-notice {
    top: 12px;
  }
}

@media (max-width: 860px) {
  .logistics-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 780px) {
  .action-modal.is-logistics-modal {
    width: calc(100vw - 32px);
    max-height: calc(100vh - 32px);
    max-height: calc(100dvh - 32px);
  }

  .action-modal-body.logistics-modal-body {
    padding: 12px;
  }

  .action-modal-footer.logistics-footer {
    align-items: center;
    flex-direction: row;
    flex-wrap: wrap;
    gap: 8px;
    padding: 10px 12px;
  }

  .logistics-footer .footer-actions {
    width: auto;
    margin-left: auto;
    gap: 8px;
  }

  .logistics-footer .footer-actions .button {
    flex: 0 0 auto;
  }
}

@media (max-width: 520px) {
  .action-modal.is-logistics-modal {
    width: calc(100vw - 20px);
    max-height: calc(100vh - 20px);
    max-height: calc(100dvh - 20px);
  }

  .is-logistics-modal .modal-header {
    gap: 8px;
    padding: 10px 10px 10px 12px;
  }

  .is-logistics-modal .modal-heading {
    gap: 8px;
  }

  .is-logistics-modal .modal-heading-icon {
    width: 34px;
    height: 34px;
    flex-basis: 34px;
  }

  .is-logistics-modal .modal-heading-copy h2 {
    font-size: 15px;
  }

  .modal-header-actions {
    gap: 4px;
  }

  .clear-logistics-button {
    width: 32px;
    justify-content: center;
    padding: 0;
  }

  .clear-logistics-button span {
    display: none;
  }

  .logistics-layout {
    gap: 12px;
  }

  .contact-card-body,
  .logistics-input-body {
    padding: 12px;
  }

  .contact-group {
    padding: 9px;
  }

  .shipping-method-options {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .logistics-carrier-fields .form-label {
    min-height: 31px;
    flex-wrap: wrap;
    align-content: center;
    gap: 0 3px;
  }

  .cost-entry {
    grid-template-columns: 1fr;
    gap: 5px;
  }

  .logistics-total strong {
    font-size: 20px;
  }
}


@media (prefers-reduced-motion: reduce) {
  .notice-enter-active,
  .notice-leave-active {
    transition: none;
  }
}
</style>
