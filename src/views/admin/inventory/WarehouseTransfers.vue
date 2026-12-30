<template>
  <div class="transfer-page inventory-document-page">
    <header v-if="!entryOnly" class="inventory-document-heading">
      <div class="inventory-document-intro">
        <h1 id="transfer-title">仓库调拨</h1>
        <p>记录仓库间的库存流转，审核后更新库存。</p>
      </div>
      <div v-if="canCreate" class="inventory-document-heading-actions">
        <button class="inventory-document-button is-primary" type="button" @click="goCreate">
          <Plus :size="16" aria-hidden="true" />新建调拨
        </button>
      </div>
    </header>

    <section v-if="!entryOnly" class="transfer-list inventory-document-panel" aria-labelledby="transfer-title">
      <div class="inventory-document-filters">
        <div class="inventory-document-filter-fields">
          <label class="inventory-document-search">
            <Search :size="16" aria-hidden="true" />
            <input ref="listSearch" v-model.trim="query" type="search" aria-label="搜索调拨单" placeholder="搜索单号、门店或仓库" />
          </label>
          <label class="inventory-document-filter">
            <span>门店</span>
            <select v-model.number="storeFilter" aria-label="筛选门店">
              <option :value="null">全部门店</option>
              <option v-for="store in activeStores" :key="store.id" :value="store.id">{{ store.name }}</option>
            </select>
          </label>
          <label class="inventory-document-filter">
            <span>状态</span>
            <select v-model="statusFilter" aria-label="筛选调拨状态">
              <option value="">全部状态</option>
              <option value="draft">待审核</option>
              <option value="posted">已审核</option>
            </select>
          </label>
        </div>
        <div class="inventory-document-filter-actions">
          <button v-if="hasFilters && (visibleTransfers.length || !transfers.length)" class="inventory-document-button is-quiet" type="button" @click="clearFilters">
            重置筛选
          </button>
          <button class="inventory-document-button" type="button" aria-label="刷新列表" :disabled="loadingHistory || loadingReferences || changingRecords" @click="refreshList">
            <RefreshCw :size="16" aria-hidden="true" />刷新
          </button>
          <button v-if="selectedTransfers.length" class="inventory-document-button is-danger" type="button"
            :disabled="loadingHistory || changingRecords" @click="deleteSelected">
            <Trash2 :size="15" aria-hidden="true" />删除（{{ selectedTransfers.length }}）
          </button>
        </div>
      </div>

      <p v-if="historyError" class="inventory-document-alert is-error" role="alert">{{ historyError }}</p>
      <p v-if="referenceError" class="inventory-document-alert is-error" role="alert">{{ referenceError }}</p>
      <p v-if="successMessage" class="inventory-document-alert is-success" role="status">{{ successMessage }}</p>

      <div class="list-table-wrap inventory-document-table-scroll" tabindex="0" role="region" aria-label="调拨单据表格" :aria-busy="loadingHistory || loadingReferences">
        <table v-table-layout="{ storageKey: 'inventory-warehouse-transfers-list', resizeMode: 'fit', minWidth: 52 }" class="inventory-document-table" aria-label="仓库调拨单据">
          <colgroup>
            <col data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" style="width: 46px" />
            <col data-column-key="document-no" style="width: 156px" />
            <col data-column-key="date" style="width: 112px" />
            <col data-column-key="store" style="width: 104px" />
            <col data-column-key="source-warehouse" style="width: 116px" />
            <col data-column-key="destination-warehouse" style="width: 116px" />
            <col data-column-key="creator" style="width: 88px" />
            <col data-column-key="reviewer" style="width: 88px" />
            <col data-column-key="item-count" style="width: 88px" />
            <col data-column-key="status" style="width: 88px" />
            <col data-column-key="actions" data-column-fixed="end" data-column-hideable="false" data-resizable="false" style="width: 166px" />
          </colgroup>
          <thead>
            <tr>
              <th data-column-key="selection" data-column-fixed="start" data-column-hideable="false" data-resizable="false" class="inventory-document-selection-cell" scope="col">
                <label class="inventory-document-check">
                  <input type="checkbox" aria-label="选择全部可删除调拨单" :checked="allTransfersSelected"
                    :indeterminate="someTransfersSelected" :disabled="changingRecords || !selectableTransfers.length" @change="toggleSelectAll" />
                </label>
              </th>
              <th data-column-key="document-no" scope="col">单据编号</th>
              <th data-column-key="date" scope="col">单据日期</th>
              <th data-column-key="store" scope="col">门店</th>
              <th data-column-key="source-warehouse" scope="col">调出仓库</th>
              <th data-column-key="destination-warehouse" scope="col">调入仓库</th>
              <th data-column-key="creator" scope="col">制单人</th>
              <th data-column-key="reviewer" scope="col">审核人</th>
              <th data-column-key="item-count" class="inventory-document-qty" scope="col">调拨项数</th>
              <th data-column-key="status" scope="col">状态</th>
              <th data-column-key="actions" data-column-fixed="end" data-column-hideable="false" data-resizable="false" scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="transfer in visibleTransfers" :key="transfer.id">
              <td data-column-key="selection" class="inventory-document-selection-cell">
                <label class="inventory-document-check">
                  <input type="checkbox" :aria-label="'选择调拨单 ' + transfer.documentNo" :checked="selectedIds.includes(transfer.id)"
                    :disabled="changingRecords || !canDelete(transfer)"
                    :title="transfer.status === 'posted' ? (canDelete(transfer) ? '删除时保留库存及流水' : '需要审核权限') : '选择此调拨单'"
                    @change="toggleTransfer(transfer.id)" />
                </label>
              </td>
              <td data-column-key="document-no"><button class="inventory-document-link inventory-document-number" type="button" :title="transfer.documentNo" @click="goDetail(transfer.id)">{{ transfer.documentNo }}</button></td>
              <td data-column-key="date" class="transfer-date">{{ transfer.documentDate }}</td>
              <td data-column-key="store" :title="storeName(transfer.storeId)">{{ storeName(transfer.storeId) }}</td>
              <td data-column-key="source-warehouse" :title="warehouseName(transfer.sourceWarehouseId)">{{ warehouseName(transfer.sourceWarehouseId) }}</td>
              <td data-column-key="destination-warehouse" :title="warehouseName(transfer.destinationWarehouseId)">{{ warehouseName(transfer.destinationWarehouseId) }}</td>
              <td data-column-key="creator" :title="transfer.createdBy">{{ transfer.createdBy || '—' }}</td>
              <td data-column-key="reviewer" :title="transfer.status === 'posted' ? transfer.auditedBy : undefined">{{ transfer.status === 'posted' ? (transfer.auditedBy || '—') : '—' }}</td>
              <td data-column-key="item-count" class="inventory-document-qty">{{ transfer.itemCount || 0 }} 项</td>
              <td data-column-key="status"><span class="inventory-document-status" :class="{ 'is-approved': transfer.status === 'posted' }">{{ statusLabel(transfer.status) }}</span></td>
              <td data-column-key="actions">
                <div class="inventory-document-row-actions">
                  <button v-if="canReview && transfer.status === 'draft'" class="inventory-document-link is-emphasized" type="button"
                    :disabled="loadingHistory || changingRecords" @click="reviewTransfer(transfer)">
                    {{ auditBusy === transfer.id ? '审核中…' : '审核' }}
                  </button>
                  <button v-else-if="canReverse && transfer.status === 'posted'" class="inventory-document-link" type="button"
                    :disabled="loadingHistory || changingRecords" @click="reviewTransfer(transfer, true)">
                    {{ auditBusy === transfer.id ? '反审核中…' : '反审核' }}
                  </button>
                  <button class="inventory-document-link" type="button" @click="goDetail(transfer.id)">查看明细</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="!visibleTransfers.length" class="inventory-document-empty">
        <template v-if="loadingHistory || loadingReferences">
          <p role="status">正在读取调拨单据…</p>
        </template>
        <template v-else-if="historyError">
          <strong>调拨单据暂不可用</strong>
          <p>点击「刷新」重新加载。</p>
        </template>
        <template v-else>
          <ArrowLeftRight :size="22" aria-hidden="true" />
          <strong>{{ transfers.length ? '没有符合筛选条件的调拨单' : '暂无调拨单据' }}</strong>
          <template v-if="transfers.length">
            <p>试试其他关键词，或清除当前筛选条件。</p>
            <button class="inventory-document-button" type="button" @click="clearFilters">清除筛选</button>
          </template>
          <p v-else-if="canCreate">点击「新建调拨」录入第一张单据。</p>
        </template>
      </div>
      <footer class="inventory-document-list-footer">
        <span role="status" aria-atomic="true">
          <template v-if="!loadingHistory && !loadingReferences && (!historyError || transfers.length)">
            <template v-if="hasFilters"><strong>{{ visibleTransfers.length }}</strong> / {{ transfers.length }} 张单据</template>
            <template v-else>共 <strong>{{ visibleTransfers.length }}</strong> 张单据</template>
          </template>
        </span>
        <span v-if="visibleTransfers.length" class="inventory-document-scroll-hint">可横向滚动查看全部列</span>
      </footer>
    </section>

    <section v-if="mode || (entryOnly && loadingReferences)" class="transfer-editor" aria-labelledby="transfer-sheet-title">
      <header class="inventory-document-heading">
        <div class="inventory-document-intro">
          <component :is="entryOnly ? 'h1' : 'h2'" id="transfer-sheet-title" ref="entryTitle" tabindex="-1">{{ isNewEntry ? '新建调拨单' : '调拨单明细' }}</component>
          <p v-if="isNewEntry">选择调出与调入仓库并填写调拨数量，保存后在列表审核，审核后才更新库存。</p>
          <p v-else-if="detail?.isDeleted">此单据已从列表移除，库存流水仍可查询。</p>
          <p v-else-if="detail?.status === 'draft'">此单据待审核，可在调拨列表审核。</p>
          <p v-else>查看调拨仓库和商品明细。</p>
        </div>
        <div class="inventory-document-heading-actions">
          <button class="inventory-document-button" type="button" title="返回单据列表" :disabled="saving" @click="closeSheet()">
            <ArrowLeft :size="16" aria-hidden="true" />关闭调拨单
          </button>
        </div>
      </header>
      <form novalidate class="sheet-form inventory-document-panel" :aria-busy="saving || loadingDetail || loadingReferences" @submit.prevent="submitTransfer">
          <p v-if="dialogError" class="inventory-document-alert is-error" role="alert">{{ dialogError }}</p>
          <p v-if="loadingDetail || !mode" class="sheet-empty" role="status">
            {{ loadingReferences ? '正在加载门店和仓库…' : '正在读取单据明细…' }}
          </p>
          <template v-else-if="editing || detail">
            <div class="sheet-section-heading">
              <h2>基本信息</h2>
              <span v-if="detail" class="inventory-document-status" :class="{ 'is-approved': detail.status === 'posted' && !detail.isDeleted }">
                {{ detail.isDeleted ? '已删除' : statusLabel(detail.status) }}
              </span>
            </div>
            <div class="sheet-fields">
              <label class="document-field">
                <span>门店 <b v-if="editing" class="required-marker" aria-hidden="true">*</b></span>
                <select v-if="editing" :value="form.storeId ?? ''" :disabled="saving || loadingReferences" required @change="changeStore">
                  <option value="">请选择</option>
                  <option v-for="store in activeStores" :key="store.id" :value="store.id">{{ store.name }}</option>
                </select>
                <input v-else :value="storeName(detail.storeId)" readonly />
              </label>
              <label class="document-field">
                <span>调出仓库 <b v-if="editing" class="required-marker" aria-hidden="true">*</b></span>
                <select v-if="editing" :value="form.sourceWarehouseId ?? ''" :disabled="saving || !sourceWarehouses.length" required @change="changeSourceWarehouse">
                  <option value="">请选择</option>
                  <option v-for="warehouse in sourceWarehouses" :key="warehouse.id" :value="warehouse.id">{{ warehouse.name }}</option>
                </select>
                <input v-else :value="warehouseName(detail.sourceWarehouseId)" readonly />
              </label>
              <label class="document-field">
                <span>调入仓库 <b v-if="editing" class="required-marker" aria-hidden="true">*</b></span>
                <select v-if="editing" v-model.number="form.destinationWarehouseId" :disabled="saving || !destinationWarehouses.length" required>
                  <option :value="null">请选择</option>
                  <option v-for="warehouse in destinationWarehouses" :key="warehouse.id" :value="warehouse.id">{{ warehouse.name }}</option>
                </select>
                <input v-else :value="warehouseName(detail.destinationWarehouseId)" readonly />
              </label>
              <label class="document-field">
                <span>单据日期 <b v-if="editing" class="required-marker" aria-hidden="true">*</b></span>
                <input v-if="editing" v-model="form.documentDate" type="date" :disabled="saving" required />
                <input v-else :value="detail.documentDate" readonly />
              </label>
              <label class="document-field">
                <span>单据编号</span>
                <input :value="detail?.documentNo || '保存时自动生成'" readonly />
              </label>
            </div>

            <p v-if="editing && referenceError" class="inventory-document-alert is-error" role="alert">{{ referenceError }}</p>
            <p v-else-if="editing && !loadingReferences && !canPick" class="sheet-tip">没有可用的调出范围，请先选择有权限的门店和仓库。</p>
            <p v-else-if="editing && form.sourceWarehouseId && !destinationWarehouses.length" class="sheet-tip">当前门店没有其他可访问的启用仓库。</p>
            <p v-if="editing && staleModeRows.length" class="inventory-document-alert is-error" role="alert">属性库存合并设置已变更，请重新选择标记行的商品并填写调拨数量。</p>

            <div class="sheet-section-heading details-heading">
              <div>
                <h2>商品明细</h2>
                <p v-if="editing">从调出仓库选择商品，调拨数量不得超过在库数量。</p>
              </div>
              <button v-if="editing" class="inventory-document-button" type="button"
                :disabled="saving || !canPick || enteredRows.length >= MAX_LINES"
                aria-haspopup="dialog" @click="pickNextProduct($event.currentTarget)">
                <Plus :size="16" aria-hidden="true" />选择商品
              </button>
            </div>

            <section v-if="editing && pickerTarget != null" id="transfer-product-picker" class="product-picker" :style="pickerStyle" role="dialog" aria-label="选择调拨商品" @keydown.esc.stop.prevent="closePicker(true)">
              <div class="picker-toolbar">
                <div class="picker-types" role="group" aria-label="库存类型">
                  <button v-for="type in stockTypes" :key="type.value" type="button" :class="{ selected: pickerType === type.value }" :aria-pressed="pickerType === type.value" :disabled="saving" @click="pickerType = type.value">
                    {{ type.label }}
                  </button>
                </div>
                <label class="search-field">
                  <Search :size="15" aria-hidden="true" />
                  <input ref="pickerSearch" v-model.trim="pickerQuery" type="search" aria-label="搜索调出库存" :placeholder="showAttributeColumn ? '搜索名称、编码、属性、分类或批次' : '搜索名称、编码、分类或批次'" :disabled="saving" @keydown.enter.prevent />
                </label>
                <button class="inventory-document-button picker-icon-button" type="button" aria-label="刷新调出库存" title="刷新调出库存" :disabled="loadingBalances || saving" @click="loadBalances()">
                  <RefreshCw :size="15" aria-hidden="true" />
                </button>
                <button class="inventory-document-button picker-icon-button" type="button" aria-label="关闭商品选择" title="关闭商品选择" @click="closePicker(true)">
                  <X :size="16" aria-hidden="true" />
                </button>
              </div>
              <p v-if="balancesError" class="inventory-document-alert is-error" role="alert">{{ balancesError }}</p>
              <InventoryProductPickerTable
                :items="pickerBalances" :item-key="balanceKey" :item-disabled="isSelected"
                :loading="loadingBalances" :show-attributes="showAttributeColumn" loading-message="正在读取调出仓库存…"
                :empty-message="balancesError ? '调出仓库存暂不可用' : emptyPickerMessage"
                label="调拨商品选择列表" storage-key="inventory-transfer-product-picker"
                quantity-field="quantity" quantity-label="在库数量" @select="selectProduct"
              />
            </section>

            <div class="grid-wrap" tabindex="0" role="region" aria-label="调拨商品明细表格">
              <table v-table-layout="lineTableLayout" class="products-table" aria-label="调拨商品明细">
                <colgroup>
                  <col data-column-key="index" data-min-width="36" class="sequence-column" /><col v-if="editing" data-column-key="actions" data-min-width="60" class="actions-column" /><col data-column-key="product" data-min-width="96" class="product-column" />
                  <col data-column-key="model-code" class="model-column" /><col v-if="showAttributeColumn" data-column-key="specification" class="spec-column" /><col data-column-key="unit" class="unit-column" />
                  <col data-column-key="warehouse" class="warehouse-column" /><col data-column-key="category" class="category-column" /><col data-column-key="type" class="type-column" />
                  <col data-column-key="batch" class="batch-column" /><col data-column-key="bin" class="bin-column" />
                  <col v-if="editing" data-column-key="available" class="number-column" /><col data-column-key="quantity" class="number-column" />
                  <col data-column-key="line-remark" data-min-width="84" class="line-remark-column" />
                </colgroup>
                <thead>
                  <tr>
                    <th data-column-key="index" scope="col" class="center-cell">序号</th><th v-if="editing" data-column-key="actions" scope="col" class="center-cell" data-column-hideable="false">操作</th><th data-column-key="product" scope="col" data-column-hideable="false">商品信息 <b v-if="editing" class="required-marker" aria-hidden="true">*</b></th>
                    <th data-column-key="model-code" scope="col">型号编码</th><th v-if="showAttributeColumn" data-column-key="specification" scope="col">属性规格</th><th data-column-key="unit" scope="col">单位</th>
                    <th data-column-key="warehouse" scope="col">调出仓库</th><th data-column-key="category" scope="col">分类</th><th data-column-key="type" scope="col">库存类型</th>
                    <th data-column-key="batch" scope="col">批次号</th><th data-column-key="bin" scope="col">库位</th>
                    <th v-if="editing" data-column-key="available" scope="col" class="number-cell">在库数量</th><th data-column-key="quantity" scope="col" data-min-width="76" :data-column-hideable="editing ? 'false' : undefined" class="number-cell">调拨数量 <b v-if="editing" class="required-marker" aria-hidden="true">*</b></th>
                    <th data-column-key="line-remark" scope="col">行内备注</th>
                  </tr>
                </thead>
                <tbody v-if="editing">
                  <tr v-for="(line, index) in rows" :key="line.key" :class="{ 'active-row': pickerTarget === line.key }">
                    <td class="center-cell sequence-cell">{{ index + 1 }}</td>
                    <td class="center-cell actions-cell">
                      <button class="row-button" type="button" :aria-label="'在第 ' + (index + 1) + ' 行下方插入一行'" title="在下方插入一行" :disabled="saving || rows.length >= MAX_LINES" @click="addRow(index)"><Plus :size="16" aria-hidden="true" /></button>
                      <button class="row-button remove-button" type="button" :aria-label="'删除第 ' + (index + 1) + ' 行'" title="删除此行" :disabled="saving" @click="removeRow(index)"><Trash2 :size="15" aria-hidden="true" /></button>
                    </td>
                    <td>
                      <input :id="'transfer-product-' + line.key" class="product-entry" type="text" readonly
                        :value="line.item?.productName || ''" :title="line.item?.productName" :disabled="!canPick || saving"
                        :aria-label="'为第 ' + (index + 1) + ' 行选择商品' + (line.item ? '，当前为 ' + line.item.productName : '')"
                        aria-haspopup="dialog" :aria-expanded="pickerTarget === line.key"
                        :aria-controls="pickerTarget === line.key ? 'transfer-product-picker' : undefined"
                        @click="openPicker(line, $event.currentTarget)"
                        @keydown.enter.prevent="openPicker(line, $event.currentTarget)"
                        @keydown.space.prevent="openPicker(line, $event.currentTarget)"
                        @keydown.down.prevent="openPicker(line, $event.currentTarget)" />
                    </td>
                    <td :title="line.item?.productCode">{{ line.item ? line.item.productCode || '—' : '' }}</td>
                    <td v-if="showAttributeColumn">
                      <select v-if="attributeChoices.get(line.key)?.length"
                        class="attribute-select" :value="line.item.variantId"
                        :disabled="saving || loadingBalances" :aria-label="'第 ' + (index + 1) + ' 行属性规格'"
                        @change="chooseAttribute(line, $event.currentTarget.value)">
                        <option v-for="choice in attributeChoices.get(line.key)" :key="choice.balanceId" :value="choice.variantId">
                          {{ choice.variantId ? attributeLabel(choice) : '无属性库存' }}
                        </option>
                      </select>
                      <span v-else-if="line.item" :title="attributeLabel(line.item)">{{ attributeLabel(line.item) }}</span>
                    </td>
                    <td>{{ line.item?.unit || '' }}</td>
                    <td>{{ line.item ? warehouseName(form.sourceWarehouseId) : '' }}</td>
                    <td :title="line.item?.categoryName">{{ line.item ? line.item.categoryName || '—' : '' }}</td>
                    <td>{{ line.item ? stockTypeLabel(line.item.productType) : '' }}</td>
                    <td>{{ line.item?.batchNo || '' }}</td>
                    <td>{{ line.item?.binCode || '' }}</td>
                    <td class="number-cell" :class="{ 'stale-stock': line.item && !currentBalance(line) && !loadingBalances }">{{ line.item ? (stockModeChanged(line) ? '请重新选择' : formatQuantity(currentQuantity(line))) : '' }}</td>
                    <td>
                      <input v-if="line.item" :ref="element => setQuantityRef(line.key, element)" v-model="line.quantity" type="number" inputmode="decimal" min="0.0000001" step="0.0000001" :max="currentQuantity(line)" :disabled="saving" :aria-label="'第 ' + (index + 1) + ' 行调拨数量'" required placeholder="填写数量" @wheel="blurOnWheel" />
                    </td>
                    <td>
                      <input v-if="line.item" v-model.trim="line.remark" class="line-remark-input" type="text"
                        maxlength="200" :disabled="saving" :aria-label="'第 ' + (index + 1) + ' 行内备注'" :title="line.remark" />
                    </td>
                  </tr>
                </tbody>
                <tbody v-else>
                  <tr v-for="(line, index) in detail.items" :key="line.id">
                    <td class="center-cell sequence-cell">{{ index + 1 }}</td>
                    <td :title="line.productName"><strong>{{ line.productName }}</strong></td>
                    <td :title="line.productCode">{{ line.productCode || '—' }}</td>
                    <td v-if="showAttributeColumn" :title="attributeLabel(line)">{{ attributeLabel(line) }}</td>
                    <td>{{ line.unit || '—' }}</td>
                    <td>{{ warehouseName(detail.sourceWarehouseId) }}</td>
                    <td :title="line.categoryName">{{ line.categoryName || '—' }}</td>
                    <td>{{ stockTypeLabel(line.productType) }}</td>
                    <td>{{ line.batchNo || '—' }}</td>
                    <td>{{ line.binCode || '—' }}</td>
                    <td class="number-cell">{{ formatQuantity(line.quantity) }}</td>
                    <td :title="line.remark">{{ line.remark }}</td>
                  </tr>
                </tbody>
                <tfoot>
                  <tr>
                    <td :colspan="(editing ? 11 : 9) + Number(showAttributeColumn)"><strong>合计</strong><span>已{{ editing ? '选' : '录入' }} {{ itemCount }} 项</span></td>
                    <td class="number-cell" :title="quantitySummary">{{ quantitySummary }}</td>
                    <td></td>
                  </tr>
                </tfoot>
              </table>
            </div>

            <footer class="sheet-footer">
              <label class="document-field creator-field">
                <span>制单人</span><input :value="editing ? (userStore.name || userStore.username) : (detail.createdBy || '—')" readonly />
              </label>
              <label class="document-field remark-field">
                <span>单据备注</span>
                <input v-if="editing" v-model.trim="form.remark" maxlength="500" placeholder="选填" :disabled="saving" />
                <input v-else :value="detail.remark" readonly />
              </label>
              <div v-if="editing" class="sheet-footer-actions">
                <button class="inventory-document-button" type="button" :disabled="saving" @click="closeSheet()">取消</button>
                <button class="inventory-document-button is-primary save-button" type="submit" :disabled="saving || loadingBalances || !itemCount || staleModeRows.length > 0">
                  {{ saving ? '正在保存…' : '保存调拨单' }}
                </button>
              </div>
            </footer>
          </template>
      </form>
    </section>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { ArrowLeft, ArrowLeftRight, Plus, RefreshCw, Search, Trash2, X } from '@lucide/vue'
import { useRoute, useRouter } from 'vue-router'
import request from '@/api/request'
import InventoryProductPickerTable from '@/components/admin/InventoryProductPickerTable.vue'
import { useInventoryProductPickerPosition } from '@/composables/useInventoryProductPickerPosition'
import { useUserStore } from '@/stores/user'
import '@/views/admin/inventory/inventory-document-ui.css'

const MAX_LINES = 300
const stockTypes = [
  { value: 'all', label: '全部库存' },
  { value: 'finished-product', label: '成品库存' },
  { value: 'raw-material', label: '原材料库存' }
]
const userStore = useUserStore()
const route = useRoute()
const router = useRouter()
const stores = ref([])
const warehouses = ref([])
const transfers = ref([])
const storeFilter = ref(null)
const query = ref('')
const listSearch = ref(null)
const loadingHistory = ref(false)
const loadingReferences = ref(true)
const historyError = ref('')
const referenceError = ref('')
const successMessage = ref('')
const entryTitle = ref(null)
const mode = ref('')
const detail = ref(null)
const loadingDetail = ref(false)
const dialogError = ref('')
const saving = ref(false)
const statusFilter = ref('')
const selectedIds = ref([])
const deleting = ref(false)
const auditBusy = ref(null)
const rows = ref([])
const sourceBalances = ref([])
const attributeStockMerged = ref(null)
const loadingBalances = ref(false)
const balancesError = ref('')
const pickerTarget = ref(null)
const pickerSearch = ref(null)
const pickerType = ref('all')
const pickerQuery = ref('')
const { pickerStyle, anchorPicker, detachPicker, updatePickerPosition } = useInventoryProductPickerPosition()
const quantityRefs = new Map()
const form = reactive({
  storeId: null, sourceWarehouseId: null, destinationWarehouseId: null,
  documentDate: '', remark: '', requestKey: ''
})
let nextRowKey = 0
let balanceRequest = 0
let detailRequest = 0
let pickerOpener = null
const balanceKey = item => item.balanceId

const entryOnly = computed(() => route.name === 'admin-inventory-transfer-new' || route.name === 'admin-inventory-transfer-detail')
const editing = computed(() => mode.value === 'create')
const isNewEntry = computed(() => editing.value || route.name === 'admin-inventory-transfer-new')
const showAttributeColumn = computed(() => !editing.value || attributeStockMerged.value === false)
const lineTableLayout = computed(() => ({
  storageKey: editing.value ? 'inventory-transfer-entry-lines' : 'inventory-transfer-detail-lines',
  resizeMode: 'fit',
  minWidth: 48,
  structureKey: JSON.stringify([editing.value, showAttributeColumn.value, editing.value
    ? rows.value.map(line => line.key)
    : detail.value?.items?.map(line => line.id) || []]),
  onResize: updatePickerPosition,
  onReorder: updatePickerPosition
}))
const activeStores = computed(() => stores.value.filter(store => store.status === 'active' &&
  (userStore.isSuperAdmin || userStore.allStores || userStore.storeIds.map(Number).includes(Number(store.id)))))
const sourceWarehouses = computed(() => warehouses.value.filter(warehouse =>
  warehouse.status === 'active' && Number(warehouse.storeId) === form.storeId &&
  (userStore.isSuperAdmin || userStore.allWarehouses || userStore.warehouseIds.map(Number).includes(Number(warehouse.id)))))
const destinationWarehouses = computed(() => sourceWarehouses.value.filter(warehouse => Number(warehouse.id) !== form.sourceWarehouseId))
const hasFilters = computed(() => Boolean(storeFilter.value || statusFilter.value || query.value))
const visibleTransfers = computed(() => {
  const keyword = query.value.toLocaleLowerCase()
  return transfers.value.filter(transfer => (!storeFilter.value || Number(transfer.storeId) === storeFilter.value) &&
    (!statusFilter.value || transfer.status === statusFilter.value) &&
    (!keyword || [transfer.documentNo, storeName(transfer.storeId), warehouseName(transfer.sourceWarehouseId), warehouseName(transfer.destinationWarehouseId)]
      .some(value => String(value || '').toLocaleLowerCase().includes(keyword))))
})
const canReview = computed(() => userStore.hasPerm('admin.inventory.transfer.audit'))
const canReverse = computed(() => userStore.hasPerm('admin.inventory.transfer.reverse_audit'))
const canCreate = computed(() => userStore.hasPerm('admin.inventory.transfer.create'))
const canDeletePermission = computed(() => userStore.hasPerm('admin.inventory.transfer.delete'))
const changingRecords = computed(() => deleting.value || auditBusy.value !== null)
const selectableTransfers = computed(() => visibleTransfers.value.filter(canDelete))
const selectedTransfers = computed(() => selectableTransfers.value.filter(transfer => selectedIds.value.includes(transfer.id)))
const allTransfersSelected = computed(() => selectableTransfers.value.length > 0 &&
  selectedTransfers.value.length === selectableTransfers.value.length)
const someTransfersSelected = computed(() => selectedTransfers.value.length > 0 && !allTransfersSelected.value)
const canPick = computed(() => Boolean(form.storeId && form.sourceWarehouseId && !loadingReferences.value))
const enteredRows = computed(() => rows.value.filter(line => line.item))
const staleModeRows = computed(() => enteredRows.value.filter(stockModeChanged))
const itemCount = computed(() => editing.value ? enteredRows.value.length : detail.value?.items?.length || 0)
const balanceById = computed(() => new Map(sourceBalances.value.map(item => [item.balanceId, item])))
const balancesByLot = computed(() => {
  const result = new Map()
  for (const balance of sourceBalances.value) {
    const key = lotKey(balance)
    if (!result.has(key)) result.set(key, [])
    result.get(key).push(balance)
  }
  return result
})
const attributeChoices = computed(() => {
  const choicesByLine = new Map()
  if (attributeStockMerged.value !== false) return choicesByLine
  const usedBalances = new Set(enteredRows.value.filter(line => !stockModeChanged(line)).map(line => line.item.balanceId))
  for (const line of enteredRows.value) {
    const balance = currentBalance(line)
    if (!balance) continue
    const balances = (balancesByLot.value.get(lotKey(balance)) || [])
      .filter(item => item.balanceId === balance.balanceId || !usedBalances.has(item.balanceId))
    if (balances.some(item => item.variantId)) choicesByLine.set(line.key, balances)
  }
  return choicesByLine
})
const pickerTypeBalances = computed(() => sourceBalances.value.filter(item => pickerType.value === 'all' || item.productType === pickerType.value))
const pickerBalances = computed(() => {
  const keyword = pickerQuery.value.toLocaleLowerCase()
  return pickerTypeBalances.value.filter(item => !keyword || [
    item.productName, item.productCode, item.modelCode, item.specification,
    item.variantName, item.attributeSpecification,
    item.categoryName, item.batchNo, item.binCode
  ].some(value => String(value || '').toLocaleLowerCase().includes(keyword)))
})
const emptyPickerMessage = computed(() => {
  if (pickerTypeBalances.value.length) return '没有匹配的商品或批次。'
  if (pickerType.value === 'all') return '当前调出仓没有可调拨库存。'
  return '当前调出仓没有可调拨的' + stockTypeLabel(pickerType.value) + '库存。'
})
const quantitySummary = computed(() => {
  const totals = new Map()
  const items = editing.value
    ? enteredRows.value.map(line => ({ quantity: Number(line.quantity), unit: line.item.unit }))
    : detail.value?.items || []
  for (const item of items) {
    const quantity = Number(item.quantity)
    if (!Number.isFinite(quantity) || quantity <= 0) continue
    const unit = item.unit || ''
    totals.set(unit, (totals.get(unit) || 0) + quantity)
  }
  return [...totals].map(([unit, amount]) => [formatQuantity(amount), unit].filter(Boolean).join(' ')).join(' / ') || '—'
})

function formatQuantity(value) {
  return Number(value || 0).toLocaleString('zh-CN', { maximumFractionDigits: 7 })
}
function localDate() {
  const now = new Date()
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, '0'), String(now.getDate()).padStart(2, '0')].join('-')
}
function stockTypeLabel(type) {
  return type === 'raw-material' ? '原材料' : '成品'
}
function attributeLabel(item) {
  const variantId = item.selectedVariantId ?? item.variantId
  return item.attributeSpecification || item.variantName || (variantId ? '属性 #' + variantId : '—')
}
function lotKey(item) {
  return JSON.stringify([item.productType, item.productId, item.batchNo, item.binCode])
}
function statusLabel(status) {
  return { posted: '已审核', draft: '待审核', cancelled: '已取消' }[status] || '—'
}
function canDelete(transfer) {
  return canDeletePermission.value && (transfer.status !== 'posted' || canReverse.value)
}
function toggleTransfer(id) {
  selectedIds.value = selectedIds.value.includes(id)
    ? selectedIds.value.filter(value => value !== id)
    : [...selectedIds.value, id]
}
function toggleSelectAll() {
  const ids = selectableTransfers.value.map(transfer => transfer.id)
  selectedIds.value = allTransfersSelected.value
    ? selectedIds.value.filter(id => !ids.includes(id))
    : [...new Set([...selectedIds.value, ...ids])]
}
function clearFilters() {
  storeFilter.value = null
  statusFilter.value = ''
  query.value = ''
  listSearch.value?.focus({ preventScroll: true })
}
function storeName(id) {
  return stores.value.find(item => Number(item.id) === Number(id))?.name || (id ? '门店 #' + id : '—')
}
function warehouseName(id) {
  return warehouses.value.find(item => Number(item.id) === Number(id))?.name || (id ? '仓库 #' + id : '—')
}
function getErrorMessage(error, fallback) {
  return error?.response?.data?.message || fallback
}
function newRow() {
  return { key: ++nextRowKey, item: null, quantity: '', remark: '' }
}
function resetRows() {
  rows.value = Array.from({ length: 6 }, newRow)
}
function addRow(index) {
  if (rows.value.length < MAX_LINES) rows.value.splice(index + 1, 0, newRow())
}
function removeRow(index) {
  if (pickerTarget.value === rows.value[index]?.key) closePicker()
  rows.value.splice(index, 1)
  if (!rows.value.length) addRow(-1)
}
function setQuantityRef(key, element) {
  if (element) quantityRefs.set(key, element)
  else quantityRefs.delete(key)
}
function blurOnWheel(event) {
  if (document.activeElement === event.currentTarget) event.currentTarget.blur()
}
function stockModeChanged(line) {
  return Boolean(line.item && attributeStockMerged.value !== null &&
    line.item.attributeStockMerged !== attributeStockMerged.value)
}
function currentBalance(line) {
  return stockModeChanged(line) ? undefined : balanceById.value.get(line.item?.balanceId)
}
function currentQuantity(line) {
  return currentBalance(line)?.quantity ?? 0
}
function isSelected(item) {
  return enteredRows.value.some(line => line.key !== pickerTarget.value && !stockModeChanged(line) &&
    line.item.balanceId === item.balanceId)
}
function resetDestination() {
  form.destinationWarehouseId = destinationWarehouses.value.length === 1 ? Number(destinationWarehouses.value[0].id) : null
}
function initializeScope() {
  const requestedWarehouse = warehouses.value.find(warehouse => Number(warehouse.id) === Number(route.query.warehouseId))
  const requestedStoreId = Number(storeFilter.value || route.query.storeId || requestedWarehouse?.storeId)
  const store = activeStores.value.find(choice => Number(choice.id) === requestedStoreId) || activeStores.value[0]
  form.storeId = store ? Number(store.id) : null
  const source = sourceWarehouses.value.find(choice => Number(choice.id) === Number(requestedWarehouse?.id)) || sourceWarehouses.value[0]
  form.sourceWarehouseId = source ? Number(source.id) : null
  resetDestination()
  void loadBalances()
}
function clearBalanceState() {
  balanceRequest++
  sourceBalances.value = []
  attributeStockMerged.value = null
  loadingBalances.value = false
  balancesError.value = ''
}
function resetProducts() {
  closePicker()
  resetRows()
  clearBalanceState()
  dialogError.value = ''
}
function confirmScopeChange(event, previous) {
  if (!enteredRows.value.length || window.confirm('更换调出范围会清空已选商品，确定继续吗？')) return true
  event.target.value = previous ?? ''
  return false
}
function changeStore(event) {
  if (!confirmScopeChange(event, form.storeId)) return
  form.storeId = Number(event.target.value) || null
  form.sourceWarehouseId = Number(sourceWarehouses.value[0]?.id) || null
  resetDestination()
  resetProducts()
  void loadBalances()
}
function changeSourceWarehouse(event) {
  if (!confirmScopeChange(event, form.sourceWarehouseId)) return
  form.sourceWarehouseId = Number(event.target.value) || null
  if (!destinationWarehouses.value.some(warehouse => Number(warehouse.id) === form.destinationWarehouseId)) resetDestination()
  resetProducts()
  void loadBalances()
}

async function loadReferences() {
  loadingReferences.value = true
  referenceError.value = ''
  try {
    const [storeResult, warehouseResult] = await Promise.all([request.get('/stores'), request.get('/warehouses')])
    stores.value = Array.isArray(storeResult) ? storeResult : []
    warehouses.value = Array.isArray(warehouseResult) ? warehouseResult : []
    const requested = Number(route.query.storeId)
    if (requested && activeStores.value.some(store => Number(store.id) === requested)) storeFilter.value = requested
    if (editing.value && !form.storeId) initializeScope()
  } catch (error) {
    referenceError.value = getErrorMessage(error, '门店和仓库加载失败，请刷新列表后重试。')
  } finally {
    loadingReferences.value = false
  }
}
async function loadHistory() {
  loadingHistory.value = true
  historyError.value = ''
  try {
    const result = await request.get('/warehouse-transfers')
    transfers.value = Array.isArray(result?.items) ? result.items : []
  } catch (error) {
    historyError.value = getErrorMessage(error, '调拨单据加载失败。')
  } finally {
    loadingHistory.value = false
  }
}
function refreshList() {
  successMessage.value = ''
  selectedIds.value = []
  if (!loadingReferences.value && (!stores.value.length || referenceError.value)) void loadReferences()
  if (!loadingHistory.value) void loadHistory()
}
async function reviewTransfer(transfer, reverse = false) {
  if (!(reverse ? canReverse.value : canReview.value) || loadingHistory.value || changingRecords.value ||
    transfer.status !== (reverse ? 'posted' : 'draft')) return
  if (reverse && !window.confirm(`反审核调拨单「${transfer.documentNo}」？本单的调拨数量将退回调出仓，原流水会保留。`)) return
  auditBusy.value = transfer.id
  historyError.value = ''
  successMessage.value = ''
  const action = reverse ? 'un-audit' : 'audit'
  try {
    const result = await request.post(`/warehouse-transfers/${transfer.id}/${action}`, { version: transfer.version })
    if (result?.transfer) {
      transfers.value = transfers.value.map(item => item.id === transfer.id ? result.transfer : item)
    } else await loadHistory()
    selectedIds.value = selectedIds.value.filter(id => id !== transfer.id)
    successMessage.value = `调拨单 ${transfer.documentNo} ${reverse ? '已反审核，调拨库存已冲回' : '已审核，调拨已过账'}。`
  } catch (error) {
    historyError.value = getErrorMessage(error, `调拨${reverse ? '反审核' : '审核'}失败，请刷新后重试。`)
  } finally {
    auditBusy.value = null
  }
}
async function deleteSelected() {
  const selection = selectedTransfers.value
  if (!selection.length || loadingHistory.value || changingRecords.value) return
  const posted = selection.filter(transfer => transfer.status === 'posted').length
  const warning = posted ? `\n其中 ${posted} 张已审核，删除后保留库存和流水。需要冲回库存时，请先反审核。` : ''
  const ids = selection.map(transfer => transfer.id)
  if (!window.confirm(`确定删除选中的 ${ids.length} 张调拨单吗？${warning}`)) return
  deleting.value = true
  historyError.value = ''
  successMessage.value = ''
  try {
    const versions = Object.fromEntries(selection.map(transfer => [transfer.id, transfer.version]))
    await request.post('/warehouse-transfers/bulk-delete', { ids, versions })
    transfers.value = transfers.value.filter(transfer => !ids.includes(transfer.id))
    selectedIds.value = selectedIds.value.filter(id => !ids.includes(id))
    successMessage.value = `已删除 ${ids.length} 张调拨单。${posted ? '已审核单据的库存和流水已保留。' : ''}`
  } catch (error) {
    historyError.value = getErrorMessage(error, '删除调拨单失败，请刷新后重试。')
  } finally {
    deleting.value = false
  }
}
function goCreate() {
  if (!canCreate.value) return
  router.push({ name: 'admin-inventory-transfer-new', query: {
    storeId: route.query.storeId,
    warehouseId: route.query.warehouseId,
    productType: route.query.productType
  } })
}
function goDetail(id) {
  router.push({ name: 'admin-inventory-transfer-detail', params: { id: String(id) } })
}
async function loadBalances() {
  if (!form.storeId || !form.sourceWarehouseId) return
  const currentRequest = ++balanceRequest
  loadingBalances.value = true
  balancesError.value = ''
  try {
    const result = await request.get('/warehouse-transfer-balances', {
      params: { storeId: form.storeId, warehouseId: form.sourceWarehouseId }
    })
    if (currentRequest !== balanceRequest) return
    if (typeof result?.attributeStockMerged !== 'boolean') {
      balancesError.value = '调出库存未返回属性库存设置，请刷新后重试。'
      return
    }
    attributeStockMerged.value = result.attributeStockMerged
    sourceBalances.value = (Array.isArray(result.items) ? result.items : []).map(item => ({
      ...item, attributeStockMerged: result.attributeStockMerged
    }))
  } catch (error) {
    if (currentRequest === balanceRequest) balancesError.value = getErrorMessage(error, '调出仓库存加载失败，请重试。')
  } finally {
    if (currentRequest === balanceRequest) loadingBalances.value = false
  }
}
async function openPicker(line, trigger) {
  if (!canPick.value || saving.value) return
  pickerOpener = trigger
  pickerTarget.value = line.key
  pickerType.value = line.item?.productType || pickerType.value
  pickerQuery.value = ''
  if (!loadingBalances.value) void loadBalances()
  await nextTick()
  if (pickerTarget.value !== line.key || pickerOpener !== trigger) return
  anchorPicker(trigger)
  pickerSearch.value?.focus({ preventScroll: true })
}
function pickNextProduct(trigger) {
  let line = rows.value.find(row => !row.item)
  if (!line && rows.value.length < MAX_LINES) {
    addRow(rows.value.length - 1)
    line = rows.value[rows.value.length - 1]
  }
  if (line) void openPicker(line, trigger)
}
function closePicker(restoreFocus = false) {
  pickerTarget.value = null
  detachPicker()
  if (restoreFocus && pickerOpener?.isConnected) pickerOpener.focus({ preventScroll: true })
  pickerOpener = null
}
async function selectProduct(item) {
  const line = rows.value.find(row => row.key === pickerTarget.value)
  if (!line || isSelected(item) || saving.value) return
  if (line.item?.balanceId !== item.balanceId || stockModeChanged(line)) {
    line.quantity = ''
    line.remark = ''
  }
  line.item = item
  closePicker()
  dialogError.value = ''
  await nextTick()
  quantityRefs.get(line.key)?.focus()
}
function chooseAttribute(line, value) {
  const choice = attributeChoices.value.get(line.key)?.find(item => item.variantId === Number(value))
  if (!choice || choice.balanceId === line.item.balanceId) return
  line.item = choice
  line.quantity = ''
  dialogError.value = ''
}
async function focusEntryTitle() {
  await nextTick()
  if (entryOnly.value) entryTitle.value?.focus()
}
function openCreate() {
  if (!canCreate.value) return
  successMessage.value = ''
  mode.value = 'create'
  detail.value = null
  form.documentDate = localDate()
  form.remark = ''
  form.requestKey = globalThis.crypto?.randomUUID?.() || 'transfer-' + Date.now() + '-' + Math.random().toString(16).slice(2)
  pickerType.value = route.query.productType === 'raw-material' ? 'raw-material' : 'all'
  resetProducts()
  initializeScope()
  void focusEntryTitle()
}
async function openDetail(id) {
  const currentRequest = ++detailRequest
  mode.value = 'detail'
  dialogError.value = ''
  detail.value = null
  loadingDetail.value = true
  void focusEntryTitle()
  try {
    const result = await request.get('/warehouse-transfers/' + id)
    if (currentRequest === detailRequest) detail.value = result?.transfer || null
  } catch (error) {
    if (currentRequest === detailRequest) dialogError.value = getErrorMessage(error, '调拨明细加载失败。')
  } finally {
    if (currentRequest === detailRequest) loadingDetail.value = false
  }
}
function closeSheet(force = false, savedDocumentNo) {
  if (!force && (saving.value || (editing.value && (enteredRows.value.length || form.remark) &&
    !window.confirm('本次录入尚未保存，确定关闭吗？')))) return
  mode.value = ''
  closePicker()
  clearBalanceState()
  detailRequest++
  loadingDetail.value = false
  if (entryOnly.value) {
    router.push({ name: 'admin-inventory-transfers', query: {
      storeId: form.storeId ? String(form.storeId) : undefined,
      productType: route.query.productType,
      saved: savedDocumentNo
    } })
  }
}
async function submitTransfer() {
  if (!canCreate.value || !editing.value || saving.value || loadingBalances.value || !enteredRows.value.length ||
    attributeStockMerged.value === null || staleModeRows.value.length) return
  dialogError.value = ''
  if (!form.storeId || !form.sourceWarehouseId || !form.destinationWarehouseId || !form.documentDate) {
    dialogError.value = '请选择门店、调出仓库、调入仓库和单据日期。'
    return
  }
  const items = []
  for (const [index, line] of rows.value.entries()) {
    if (!line.item) continue
    const quantity = Number(line.quantity)
    const available = currentQuantity(line)
    if (!Number.isFinite(quantity) || quantity < 0.0000001 || quantity > available) {
      dialogError.value = '第 ' + (index + 1) + ' 行请填写大于 0 且不超过在库数量的调拨数量。'
      quantityRefs.get(line.key)?.focus()
      return
    }
    items.push({ balanceId: line.item.balanceId, quantity, remark: line.remark })
  }
  saving.value = true
  try {
    const result = await request.post('/warehouse-transfers', { ...form, attributeStockMerged: attributeStockMerged.value, items })
    const transfer = result.transfer
    successMessage.value = '调拨单 ' + transfer.documentNo + ' 已保存，待审核。'
    if (storeFilter.value && storeFilter.value !== Number(transfer.storeId)) storeFilter.value = Number(transfer.storeId)
    query.value = ''
    statusFilter.value = ''
    if (entryOnly.value) closeSheet(true, transfer.documentNo)
    else {
      closeSheet(true)
      await loadHistory()
    }
  } catch (error) {
    dialogError.value = getErrorMessage(error, '调拨单保存失败，请核对库存后重试。')
    const issue = error?.response?.data
    if (issue?.code === 'TRANSFER_STOCK_MODE_CHANGED' && typeof issue.attributeStockMerged === 'boolean') {
      attributeStockMerged.value = issue.attributeStockMerged
      sourceBalances.value = []
      dialogError.value = ''
      await loadBalances()
    } else if (error?.response?.status === 400) await loadBalances()
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  await loadReferences()
  if (entryOnly.value) {
    if (route.name === 'admin-inventory-transfer-detail') await openDetail(Number(route.params.id))
    else openCreate()
  } else {
    if (route.query.saved) successMessage.value = `调拨单 ${route.query.saved} 已保存，待审核。`
    await loadHistory()
  }
})

watch(() => route.fullPath, async () => {
  if (route.name === 'admin-inventory-transfers') {
    mode.value = ''
    detail.value = null
    if (route.query.saved) successMessage.value = `调拨单 ${route.query.saved} 已保存，待审核。`
    await loadHistory()
    return
  }
  if (!entryOnly.value) return
  if (route.name === 'admin-inventory-transfer-detail') await openDetail(Number(route.params.id))
  else openCreate()
})
</script>

<style scoped>
.transfer-date { font-variant-numeric: tabular-nums; }
.transfer-editor { min-width: 0; }
.sheet-form { --sheet-gutter: 16px; margin: 0; }
.sheet-section-heading {
  display: flex; align-items: center; justify-content: space-between;
  flex-wrap: wrap; gap: 8px 16px; padding: 14px var(--sheet-gutter) 10px;
}
.sheet-section-heading h2 { margin: 0; font-size: 15px; line-height: 1.5; font-weight: 650; }
.sheet-section-heading p { margin: 3px 0 0; color: var(--inv-muted); font-size: 13px; line-height: 1.5; }
.details-heading { border-top: 1px solid var(--inv-line); }
.sheet-fields {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 145px), 1fr));
  gap: 12px; padding: 0 var(--sheet-gutter) 16px;
}
.document-field {
  display: grid; align-content: start; gap: 5px; min-width: 0;
  color: var(--inv-muted); font-size: 13px; font-weight: 500;
}
.document-field input, .document-field select {
  box-sizing: border-box; width: 100%; min-width: 0; min-height: 36px; padding: 0 9px;
  border: 1px solid var(--inv-entry-border); border-radius: 6px;
  color: var(--inv-text); background: var(--inv-surface); font: inherit; font-weight: 400;
}
.document-field input[readonly] { border-color: var(--inv-border); background: var(--inv-subtle); text-overflow: ellipsis; }
.document-field select:not(:disabled) { cursor: pointer; }
.required-marker { color: var(--inv-danger); }
.sheet-tip, .sheet-empty { margin: 0; padding: 0 var(--sheet-gutter) 12px; color: var(--inv-muted); font-size: 13px; }
.sheet-empty { display: grid; min-height: 132px; place-items: center; padding: 16px var(--sheet-gutter); text-align: center; }
.grid-wrap {
  max-width: 100%; max-height: min(52vh, 480px); margin: 0 var(--sheet-gutter); overflow: auto;
  border: 1px solid var(--inv-border); border-radius: 6px;
}
.products-table { width: 100%; border-collapse: separate; border-spacing: 0; table-layout: fixed; font-size: 13px; }
.products-table th, .products-table td {
  height: 40px; padding: 4px 8px; border-bottom: 1px solid var(--inv-line);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-align: left;
}
.products-table th {
  position: sticky; top: 0; z-index: 1; border-color: var(--inv-border);
  color: var(--inv-muted); background: var(--inv-subtle); font-size: 12px; font-weight: 650;
}
.products-table tfoot td { height: 38px; border-bottom: 0; background: var(--inv-subtle); font-weight: 650; }
.products-table tfoot .number-cell { white-space: normal; overflow-wrap: anywhere; }
.products-table tfoot span { margin-inline-start: 10px; color: var(--inv-muted); font-weight: 400; }
.products-table tbody tr:focus-within, .products-table .active-row { background: var(--inv-tint); }
.sequence-column { width: 42px; }
.actions-column { width: 68px; }
.product-column { width: 174px; }
.model-column, .warehouse-column { width: 96px; }
.spec-column { width: 104px; }
.unit-column { width: 48px; }
.type-column, .category-column, .batch-column { width: 80px; }
.bin-column { width: 64px; }
.number-column { width: 96px; }
.line-remark-column { width: 120px; }
.products-table .center-cell { text-align: center; }
.products-table .number-cell { text-align: right; font-variant-numeric: tabular-nums; }
.sequence-cell { color: var(--inv-muted); font-variant-numeric: tabular-nums; }
.products-table .actions-cell { padding: 2px; }
.row-button {
  width: 28px; height: 28px; display: inline-grid; place-items: center; padding: 0;
  border: 0; border-radius: 4px; color: var(--inv-muted); background: transparent; cursor: pointer;
}
.row-button + .row-button { margin-inline-start: 4px; }
.row-button:hover:not(:disabled) { color: var(--inv-accent-hover); background: var(--inv-tint); }
.row-button.remove-button:hover:not(:disabled), .row-button.remove-button:focus-visible {
  color: var(--inv-danger); background: var(--inv-danger-bg);
}
.product-entry, .attribute-select, .products-table input[type="number"], .line-remark-input {
  box-sizing: border-box; width: 100%; min-width: 0; height: 30px; padding: 0 7px;
  border: 1px solid var(--inv-control-border); border-radius: 4px;
  color: var(--inv-text); background: var(--inv-surface); font: inherit; text-overflow: ellipsis;
}
.product-entry { display: block; color: var(--inv-accent); font-weight: 600; cursor: pointer; }
.product-entry, .products-table input[type="number"] { border-color: var(--inv-entry-border); }
.product-entry:hover:not(:disabled), .attribute-select:hover:not(:disabled) { border-color: var(--inv-accent); }
.attribute-select:not(:disabled) { cursor: pointer; }
.products-table input[type="number"] { appearance: textfield; font-variant-numeric: tabular-nums; text-align: right; }
.products-table input::-webkit-inner-spin-button, .products-table input::-webkit-outer-spin-button { appearance: none; margin: 0; }
.stale-stock { color: var(--inv-danger); }
.sheet-footer {
  display: flex; align-items: end; flex-wrap: wrap; gap: 12px;
  padding: 16px var(--sheet-gutter);
}
.creator-field { flex: 0 1 160px; }
.remark-field { flex: 1 1 225px; }
.sheet-footer-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-inline-start: auto; }
.save-button { min-width: 108px; }

.product-picker {
  position: fixed; z-index: 1000; display: flex; flex-direction: column; box-sizing: border-box;
  max-width: calc(100vw - 24px); max-height: 360px; overflow: hidden;
  border: 1px solid var(--inv-border); border-radius: var(--inv-radius); background: var(--inv-surface);
  box-shadow: 0 8px 24px #202c3a26;
}
.picker-toolbar { display: flex; align-items: center; flex-wrap: wrap; flex-shrink: 0; gap: 8px; padding: 8px; }
.picker-types { display: inline-flex; gap: 2px; max-width: 100%; padding: 3px; border-radius: 6px; background: var(--inv-subtle); }
.picker-types button {
  min-height: 28px; padding: 0 8px; border: 1px solid transparent; border-radius: 4px; white-space: nowrap;
  color: var(--inv-muted); background: transparent; font: inherit; font-size: 12px; cursor: pointer;
}
.picker-types button:not(:disabled):hover { background: var(--inv-tint); }
.picker-types .selected { color: var(--inv-accent); border-color: var(--inv-border); background: var(--inv-surface); font-weight: 650; }
.search-field {
  display: flex; align-items: center; flex: 1 1 180px; min-width: 0; min-height: 36px; gap: 6px;
  padding: 0 8px; border: 1px solid var(--inv-control-border); border-radius: 6px; color: var(--inv-muted);
}
.search-field input {
  width: 100%; min-width: 0; padding: 0; border: 0;
  color: var(--inv-text); background: transparent; font: inherit; font-size: 13px;
}
.search-field:focus-within { outline: 2px solid var(--inv-accent); outline-offset: 1px; }
.search-field input:focus { outline: none; }
.picker-icon-button { width: 36px; padding: 0; }
.sheet-form :is(button, input, select):disabled { opacity: .55; cursor: not-allowed; }
.sheet-form :where(.grid-wrap, .picker-types button, .row-button, input, select):focus-visible {
  outline: 2px solid var(--inv-accent); outline-offset: -2px;
}
.search-field input:focus-visible { outline: none; }

@media (max-width: 760px) {
  .sheet-form { --sheet-gutter: 12px; }
  .sheet-section-heading { gap: 8px; }
  .sheet-fields { gap: 8px; }
}
@media (max-width: 480px) {
  .creator-field { flex-grow: 1; }
  .remark-field, .sheet-footer-actions { flex-basis: 100%; }
  .sheet-footer-actions { justify-content: flex-end; }
  .document-field input, .document-field select, .search-field input { font-size: 16px; }
  .document-field input, .document-field select, .search-field { min-height: 44px; }
  .picker-icon-button { width: 44px; }
}
</style>
