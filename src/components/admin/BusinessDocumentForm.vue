<template>
  <section class="business-document-form" :class="{ 'purchase-document-form': isPurchaseOrder || isPurchaseReturn, 'purchase-application-form': isPurchaseApplication }" :data-document-type="documentType" :data-document-action="action" :aria-label="ui.config.title" :aria-busy="ui.loading">
    <form novalidate @submit.prevent="submitDocument" @wheel="handleNumberWheel">
      <label v-if="isSale && ui.needsStockReview && !ui.readOnly" class="sales-stock-review">
        <input v-model="ui.confirmLegacyStock" type="checkbox" :disabled="ui.saving" />
        <span>旧单待核对。确认商品、发货仓库和数量后勾选，保存时建立库存预占。</span>
      </label>
      <div class="top-info-bar">
        <fieldset class="header-fields" :disabled="fieldsDisabled">
          <h2>{{ ui.config.title }}</h2>
          <label v-if="isPurchase && !ui.purchaseOrderId && !ui.savedDocumentId && ui.inboundTypes.length > 1" class="info-group">
            <span>入库类型</span>
            <select :value="ui.inboundType" @change="ui.changeInboundType($event.target.value)">
              <option v-for="type in ui.inboundTypes" :key="type" :value="type">{{ type === 'finished-product' ? '成品' : '原材料' }}</option>
            </select>
          </label>
          <label class="info-group" :data-tutorial-target="isTutorialCreate ? 'document-store' : undefined">
            <span>{{ isPurchaseOrder ? '申请门店' : '门店' }}<b v-if="isPurchaseOrder || isPurchaseReturn"> *</b></span>
            <select :value="ui.form.storeId" :disabled="fieldsDisabled || ui.lockRequestedItems || (isPurchase && Boolean(ui.purchaseOrderId)) || (isPurchaseReturn && ui.partyLocked)" :ref="element => setFieldRef('storeId', element)" @change="handleStoreChange">
              <option value="">请选择门店</option>
              <option v-if="canRetainStore && selectedStoreUnavailable" :value="ui.form.storeId" disabled>
                {{ ui.selectedStoreName || ui.selectedStore?.name || ui.form.storeName || `门店 ${ui.form.storeId}` }}（当前单据门店）
              </option>
              <option v-for="store in ui.stores" :key="store.id" :value="isSale ? store.id : String(store.id)">{{ store.name }}</option>
              <option v-if="user.hasPerm('admin.system.store.create')" class="create-select-option" value="__create_store__">+新增门店</option>
            </select>
          </label>
          <label v-if="!isPurchaseOrder && (!isPurchase || ui.purchaseOrderId)" class="info-group" :data-tutorial-target="isTutorialCreate && isSale ? 'document-customer' : undefined">
            <span>{{ ui.config.partyLabel }}<b v-if="isPurchaseReturn"> *</b></span>
            <input v-if="isPurchase && ui.purchaseOrderId" type="text" :value="ui.form.supplierName || '供应商详见采购订单'" readonly />
            <select v-else-if="isPurchaseReturn" :value="ui.form.supplierId" :disabled="fieldsDisabled || ui.partyLocked" :ref="element => setFieldRef('supplierId', element)" required @change="handleSupplierSelectChange">
              <option value="">请选择供应商</option>
              <option v-if="ui.form.supplierId && !ui.suppliers.some(supplier => String(supplier.id) === String(ui.form.supplierId))" :value="ui.form.supplierId">{{ ui.form.supplierName || '历史供应商' }}</option>
              <option v-for="supplier in ui.suppliers" :key="supplier.id" :value="String(supplier.id)">{{ supplier.supplierName }}</option>
              <option v-if="user.hasPerm('admin.purchase.supplier.create')" class="create-select-option" value="__create_supplier__">+新增供应商</option>
            </select>
            <input v-else type="text" autocomplete="off" :ref="setCustomerInputRef" :value="ui.customerDropdownOpen ? ui.customerSearch : ui.selectedCustomerName" placeholder="请选择客户" @focus="ui.openCustomerDropdown" @input="ui.handleCustomerSearchInput" @keydown.escape.prevent="ui.closeCustomerDropdown" />
          </label>
          <label v-if="!isPurchaseOrder && !isPurchaseReturn" class="info-group">
            <span>仓库</span>
            <select :value="ui.form.warehouseId" :ref="element => setFieldRef('warehouseId', element)" @change="handleHeaderWarehouseChange">
              <option value="">请选择仓库</option>
              <option v-for="warehouse in ui.filteredWarehouses" :key="warehouse.id" :value="isSale ? warehouse.id : String(warehouse.id)">{{ warehouse.name }}</option>
              <option v-if="user.hasPerm('admin.inventory.warehouse.create') && (!isPurchase || !ui.purchaseOrderId)" class="create-select-option" value="__create_warehouse__">+新增仓库</option>
            </select>
          </label>
          <label class="info-group"><span>{{ ui.config.dateLabel || '单据日期' }}<b v-if="isPurchaseOrder || isPurchaseReturn"> *</b></span><input v-model="ui.form[ui.config.dateField]" :disabled="isWarehouseInboundAudit && ui.lockRequestedItems" :ref="element => setFieldRef('documentDate', element)" type="date" :required="isPurchaseReturn" @change="ui.onDateChange?.($event.target.value); dismissHint('documentDate')" /></label>
          <label v-if="isPurchaseOrder" class="info-group"><span>预计到货日期</span><input v-model="ui.form.expectedDate" :readonly="isWarehouseInboundAudit" type="date" @input="ui.onExpectedDateInput()" /></label>
          <label class="info-group">
            <span>单据编号</span>
            <input v-model.trim="ui.form[ui.config.numberField]" :ref="element => isSale && setFieldRef('documentNumber', element)" type="text" :readonly="!isSale" placeholder="保存时自动生成" @input="ui.onOrderNumberInput?.()" />
          </label>
          <label v-if="isReturn" class="info-group"><span>原订单编号</span><input v-model.trim="ui.form.originalOrderNumber" :ref="element => setFieldRef('originalOrderNumber', element)" type="text" /></label>
        </fieldset>
        <div class="toolbar-actions">
          <label v-if="isPurchaseOrder && !isPurchaseApplication" class="invoice-toggle" :data-tutorial-target="isTutorialCreate ? 'document-invoice' : undefined"><input v-model="ui.form.invoiceRequired" type="checkbox" :disabled="fieldsDisabled" /><span>需要发票</span></label>
          <label v-if="!isPurchaseOrder && !isPurchaseReturn && !hidePurchaseAmounts" class="tax-toggle"><input v-model="ui.taxEnabled" type="checkbox" :disabled="fieldsDisabled" /><span>含税</span></label>
          <button v-if="isPurchaseReturn && !ui.readOnly" class="btn close-button" type="button" title="刷新可退批次" aria-label="刷新可退批次" :disabled="fieldsDisabled || !ui.form.storeId || !ui.form.supplierId" @click="ui.loadSources()"><RefreshCw :size="18" aria-hidden="true" /></button>
          <button type="button" class="btn btn-danger" :disabled="fieldsDisabled || ui.lockRequestedItems" @click="confirmation = 'clear'">清空</button>
          <button type="button" class="btn close-button" :disabled="ui.saving" title="关闭" aria-label="关闭" @click="requestClose"><X :size="18" :stroke-width="1.6" aria-hidden="true" /></button>
        </div>
      </div>
      <aside v-if="isPurchaseApplication || ((isWarehouseInboundAudit || isPurchase) && !ui.readOnly)" class="purchase-flow-callout" role="note">
        <strong>{{ isPurchaseApplication ? '仓库采购申请' : ui.purchaseOrderId ? '采购订单收货' : '独立入库' }}</strong>
        <p v-if="isPurchaseApplication">提交后由采购人员在采购订单中审核，仓库随后在采购执行中按批次收货。</p>
        <p v-else-if="isWarehouseInboundAudit">采购人员补齐结算信息并审核后，系统生成正式采购订单并确认入库。仓库登记的数量和批次已锁定。</p>
        <p v-else-if="ui.purchaseOrderId">按本批到货填写实收数量。未到货的行可留空，后续在采购执行补充收货。</p>
        <p v-else>登记实收数量和批次，提交到采购订单待审。采购审核通过后库存才会增加。</p>
      </aside>
      <aside v-if="latestReview" class="purchase-flow-callout review-note">
        <strong>{{ ui.form.status === 'rejected' ? '退回待修改' : '上次退回' }}</strong>
        <p>{{ latestReview.by }} · {{ latestReview.reason }}
          <span v-for="line in latestReview.lines.filter(row => row.flagged)" :key="line.number">
            （原第 {{ line.number }} 行 {{ line.productName }} {{ line.quantity }}{{ line.unit }} {{ line.batchNo }}）
          </span>
        </p>
      </aside>
      <aside v-if="isPurchase && ui.form.overReceiptReason" class="purchase-flow-callout review-note">
        <strong>超收原因</strong><p>{{ ui.form.overReceiptReason }}</p>
      </aside>
      <fieldset :disabled="fieldsDisabled">
        <div v-if="isSale || isPurchase" class="contact-info-bar">
          <template v-if="isSale">
            <label class="info-group" :data-tutorial-target="isTutorialCreate ? 'document-contact' : undefined">
              <span>联系人</span>
              <input v-model="ui.form.contactPerson" v-bind="history.inputBindings('contactPerson')" :ref="element => setFieldRef('contactPerson', element)" type="text" autocomplete="off" @input="dismissHint('contactPerson')" />
            </label>
            <label class="info-group"><span>联系电话</span><input v-model="ui.form.contactPhone" :ref="element => setFieldRef('contactPhone', element)" type="tel" @input="dismissHint('contactPhone')" /></label>
            <label class="info-group address-field"><span>联系地址</span><input v-model="ui.form.contactAddress" type="text" /></label>
            <label class="info-group"><span>工程项目</span><input v-model="ui.form.projectName" type="text" /></label>
            <label class="info-group logistics-field">
              <span>物流服务</span>
              <input v-model.trim="ui.form.logisticsService" v-bind="history.inputBindings('logisticsService')" type="text" autocomplete="off" @input="dismissHint('logisticsService')" />
            </label>
          </template>
          <template v-else>
            <label class="info-group"><span>单据来源</span><input :value="ui.documentSource" type="text" readonly /></label>
            <label class="info-group"><span>检验员</span><input v-model="ui.form.inspector" type="text" /></label>
            <label class="info-group"><span>质检单号</span><input v-model="ui.form.qualityNo" type="text" /></label>
          </template>
        </div>

        <div v-if="isPurchaseReturn && !ui.readOnly && (ui.sourceLoading || ui.sourceError || (ui.form.storeId && ui.form.supplierId && !ui.sources.length))" class="return-source-state" :class="{ red: ui.sourceError }" :role="ui.sourceError ? 'alert' : 'status'">
          {{ ui.sourceLoading ? '正在读取可退入库批次...' : ui.sourceError || '暂无可退入库批次' }}
        </div>
        <div class="products-table-wrapper">
          <table v-if="isPurchaseReturn" v-table-layout="tableResizeOptions" class="products-table purchase-return-table">
            <colgroup>
              <col style="width: 40px" /><col style="width: 54px" /><col style="width: 270px" /><col style="width: 95px" /><col style="width: 105px" /><col style="width: 55px" />
              <col style="width: 110px" /><col style="width: 100px" /><col style="width: 90px" /><col style="width: 90px" /><col style="width: 100px" /><col style="width: 110px" />
              <col style="width: 110px" /><col style="width: 130px" /><col style="width: 180px" />
            </colgroup>
            <thead><tr>
              <th>序号</th><th>操作</th><th>来源入库 / 物料<b> *</b></th><th>物料编码</th><th>型号编码</th><th>单位</th><th>所属仓库</th><th>批次号</th><th>货位编码</th>
              <th class="right">可退数量</th><th class="right">退货数量<b> *</b></th><th class="right">原单价 (元)</th><th class="right">原成本 (元)</th><th class="right">确认退货金额<b> *</b></th><th>差异原因</th>
            </tr></thead>
            <tbody>
              <tr v-for="(item, index) in ui.form.items" :key="item.key">
                <td class="center">{{ index + 1 }}</td>
                <td class="center"><template v-if="!ui.readOnly">
                  <button class="btn-icon" type="button" title="在下方插入一行" aria-label="在下方插入一行" @click="ui.addRow(index)"><Plus :size="16" aria-hidden="true" /></button>
                  <button class="btn-icon remove" type="button" title="删除此行" aria-label="删除此行" :disabled="ui.form.items.length === 1" @click="ui.removeRow(index)"><Trash2 :size="15" aria-hidden="true" /></button>
                </template></td>
                <td>
                  <input v-if="ui.readOnly" :value="ui.sourceLabel(item)" :title="ui.sourceLabel(item)" type="text" aria-label="来源入库明细" readonly />
                  <select v-else :value="item.inboundItemId" :ref="element => setFieldRef(`item-source-${index}`, element)" class="purchase-cell-select" :aria-label="`第${index + 1}行来源入库明细`" :disabled="!ui.form.supplierId || !ui.form.storeId" @change="ui.selectSource(index, $event.target.value); dismissHint(`item-source-${index}`)">
                    <option value="">请选择来源入库明细</option>
                    <option v-if="item.inboundItemId && !ui.sourceFor(item)" :value="item.inboundItemId" disabled>{{ ui.sourceLabel(item) }}（已不可退）</option>
                    <option v-for="source in ui.sourcesForItem(item)" :key="source.inboundItemId" :value="source.inboundItemId">{{ ui.sourceLabel(source) }}</option>
                  </select>
                </td>
                <td class="muted" :title="item.productCode">{{ item.productCode }}</td>
                <td><input :value="item.specification" type="text" aria-label="型号编码" readonly /></td>
                <td><input :value="item.unit" type="text" aria-label="单位" readonly /></td>
                <td><input :value="item.warehouseName || (item.warehouseId ? `仓库 #${item.warehouseId}` : '')" type="text" aria-label="所属仓库" readonly /></td>
                <td><input :value="item.batchNo" type="text" aria-label="批次号" readonly /></td>
                <td><input :value="item.binCode" type="text" aria-label="货位编码" readonly /></td>
                <td class="right">{{ item.inboundItemId ? (ui.readOnly ? '-' : ui.sourceFor(item)?.availableQuantity ?? '-') : '' }}</td>
                <td><input v-if="item.inboundItemId" v-model.number="item.quantity" :ref="element => setFieldRef(`item-quantity-${index}`, element)" :aria-label="`第${index + 1}行退货数量`" type="number" min="0.0001" :max="ui.readOnly ? undefined : ui.sourceFor(item)?.availableQuantity" step="0.0001" required @input="ui.onQuantityInput(index); dismissHint(`item-quantity-${index}`)" /><span v-else class="blank-cell"></span></td>
                <td class="right">{{ item.inboundItemId ? money(item.originalUnitPrice) : '' }}</td>
                <td class="right">{{ item.inboundItemId ? money(ui.originalCost(item)) : '' }}</td>
                <td><input v-if="item.inboundItemId" v-model.number="item.returnAmount" :ref="element => setFieldRef(`item-return-amount-${index}`, element)" :aria-label="`第${index + 1}行确认退货金额`" type="number" min="0" step="0.01" required @input="dismissHint(`item-return-amount-${index}`)" /><span v-else class="blank-cell"></span></td>
                <td><input v-if="item.inboundItemId" v-model.trim="item.differenceReason" :ref="element => setFieldRef(`item-difference-${index}`, element)" :aria-label="`第${index + 1}行差异原因`" :title="item.differenceReason" type="text" maxlength="500" :required="ui.hasDifference(item)" @input="dismissHint(`item-difference-${index}`)" /><span v-else class="blank-cell"></span></td>
              </tr>
              <tr class="total-row"><td colspan="10" class="center">合计</td><td class="right">{{ money(ui.totalQuantity) }}</td><td></td><td class="right">{{ money(ui.totalOriginalCost) }}</td><td class="right">{{ money(ui.totalReturnAmount) }}</td><td></td></tr>
            </tbody>
          </table>
          <table v-else v-table-layout="tableResizeOptions" class="products-table" :class="{ 'inbound-entry-table': hidePurchaseAmounts, 'purchase-order-tax-table': isPurchaseOrder && showTaxColumns }">
            <colgroup v-memo="[isPurchaseOrder, isPurchaseApplication, isPurchase, isSale, showInboundExpectedQty, showAttributeColumn, hidePurchaseAmounts, showLineAmounts, showTaxColumns]">
              <col style="width: 40px" /><col :style="{ width: isPurchaseOrder || hidePurchaseAmounts ? '72px' : '54px' }" />
              <col v-if="isPurchaseOrder" :style="{ width: isPurchaseApplication ? '145px' : '106px' }" />
              <col v-if="isPurchaseOrder" :style="{ width: isPurchaseApplication ? '108px' : '72px' }" />
              <col :style="{ width: isPurchaseApplication ? '160px' : isPurchaseOrder ? '128px' : '170px' }" />
              <col v-if="isPurchaseApplication" style="width: 120px" />
              <col v-if="isPurchaseOrder" :style="{ width: isPurchaseApplication ? '90px' : '68px' }" />
              <col :style="{ width: isPurchaseApplication ? '150px' : isPurchaseOrder ? '88px' : '105px' }" /><col v-if="showAttributeColumn" style="width: 140px" /><col :style="{ width: isPurchaseApplication ? '70px' : isPurchaseOrder ? '44px' : '55px' }" />
              <template v-if="!isPurchaseOrder"><col style="width: 130px" /><col style="width: 95px" /><col v-if="showInboundExpectedQty" style="width: 90px" /></template>
              <col :style="{ width: isPurchaseApplication ? '80px' : isPurchaseOrder ? '72px' : '88px' }" /><col v-if="isPurchaseOrder && !isPurchaseApplication" style="width: 94px" /><col v-if="isPurchaseOrder && !isPurchaseApplication" style="width: 100px" /><col v-if="showLineAmounts" :style="{ width: isPurchaseOrder ? '98px' : '100px' }" />
              <template v-if="showTaxColumns && isPurchaseOrder"><col style="width: 98px" /><col style="width: 60px" /><col style="width: 106px" /></template>
              <template v-else-if="showTaxColumns"><col style="width: 80px" /><col style="width: 110px" /></template>
              <col v-if="showLineAmounts" :style="{ width: isPurchaseOrder ? '90px' : '110px' }" />
              <template v-if="showTaxColumns && !isPurchaseOrder"><col v-if="!isSale" style="width: 100px" /><col style="width: 110px" /></template>
              <template v-if="isPurchase"><col style="width: 140px" /><col style="width: 110px" /></template>
              <col v-if="isPurchaseOrder || hidePurchaseAmounts" /><col v-else style="width: 110px" />
            </colgroup>
            <thead><tr>
              <th>序号</th><th>操作</th><th v-if="isPurchaseOrder">所属仓库</th><th v-if="isPurchaseOrder">分类</th><th>{{ isPurchaseOrder ? '商品信息' : isMaterial ? '物料信息' : '商品信息' }}<b v-if="isPurchaseOrder"> *</b></th><th v-if="isPurchaseApplication">当前库存</th><th v-if="isPurchaseOrder">编码</th><th>型号编码</th><th v-if="showAttributeColumn">属性/规格</th><th>单位</th>
              <template v-if="!isPurchaseOrder"><th>所属仓库</th><th>{{ isSale ? '可用库存' : '当前库存' }}</th><th v-if="showInboundExpectedQty">{{ isPurchase ? (ui.readOnly ? '应收数量' : '剩余待收') : '件数' }}</th></template>
              <th :class="{ right: isPurchaseOrder && !isPurchaseApplication }">{{ isWarehouseInboundAudit ? '仓库实收数量' : isPurchaseOrder ? '申请数量' : isPurchase ? '实收数量' : '数量' }}<b v-if="isPurchaseOrder"> *</b></th>
              <th v-if="isPurchaseOrder && !isPurchaseApplication" class="right">实际采购数量<b v-if="ui.auditMode"> *</b></th>
              <th v-if="isPurchaseOrder && !isPurchaseApplication">采购供应商<b v-if="ui.auditMode && (!isWarehouseInboundAudit || ui.form.settlementType !== 'none')"> *</b></th><th v-if="showLineAmounts" :class="{ right: isPurchaseOrder }">{{ isPurchaseOrder ? '采购单价 (元)' : '单价 (元)' }}<b v-if="isPurchaseOrder && ui.auditMode && (!isWarehouseInboundAudit || ui.form.settlementType !== 'none')"> *</b></th>
              <template v-if="showTaxColumns && isPurchaseOrder"><th class="right">含税单价 (元)<b v-if="ui.invoiceAmountsRequired"> *</b></th><th class="right">税点 (%)</th><th class="right">含税金额 (元)<b v-if="ui.invoiceAmountsRequired"> *</b></th></template>
              <template v-else-if="showTaxColumns"><th>税率 (%)</th><th>含税单价</th></template>
              <th v-if="showLineAmounts" :class="{ right: isPurchaseOrder }">金额 (元)</th><template v-if="showTaxColumns && !isPurchaseOrder"><th v-if="!isSale">税额</th><th>含税金额</th></template>
              <template v-if="isPurchase"><th>批次号</th><th>货位编码</th></template><th>备注信息</th>
            </tr></thead>
            <tbody>
              <DocumentItemRow
                v-for="(item, index) in ui.form.items"
                :key="(item.key ?? index)"
                v-memo="[item, index, ui.focusedRow === index]"
                :class="{ 'row-focused': ui.focusedRow === index }"
              >
                <td class="center">{{ index + 1 }}</td>
                <td class="center" :class="{ 'row-action-cell': isPurchaseOrder }"><span v-if="!ui.readOnly && !ui.lockRequestedItems && !(isPurchase && ui.purchaseOrderId)" :class="{ 'row-actions': isPurchaseOrder }"><button class="btn-icon" type="button" title="在下方插入一行" aria-label="在下方插入一行" @click="ui.addRow(index)"><Plus :size="16" aria-hidden="true" /></button><button class="btn-icon remove" type="button" title="删除此行" aria-label="删除此行" :disabled="isPurchaseOrder && ui.form.items.length === 1" @click="ui.removeRow(index)"><Trash2 :size="15" aria-hidden="true" /></button></span></td>
                <td v-if="isPurchaseOrder" :data-tutorial-target="isTutorialCreate && index === 0 ? 'document-item-warehouse' : undefined">
                  <select :value="item.warehouseId" :disabled="ui.lockRequestedItems" class="purchase-cell-select" :ref="element => setFieldRef(`item-warehouse-${index}`, element)" aria-label="所属仓库" @focus="activatePurchaseCell(item, 'warehouse')" @blur="activePurchaseCell = ''" @change="handleItemWarehouseChange(item, $event, `item-warehouse-${index}`)">
                    <option value="">{{ purchaseCellPlaceholder(item, 'warehouse', ui.form.storeId ? '请选择仓库' : '请先选择门店') }}</option>
                    <option v-if="item.warehouseId && !ui.filteredWarehouses.some(warehouse => String(warehouse.id) === String(item.warehouseId))" :value="item.warehouseId">{{ item.warehouseName || '历史仓库' }}</option>
                    <option v-for="warehouse in ui.filteredWarehouses" :key="warehouse.id" :value="String(warehouse.id)">{{ warehouse.name }}</option>
                    <option v-if="user.hasPerm('admin.inventory.warehouse.create')" class="create-select-option" value="__create_warehouse__">+新增仓库</option>
                  </select>
                </td>
                <td v-if="isPurchaseOrder">
                  <select v-if="item.warehouseId" v-model="item.categoryId" :disabled="ui.lockRequestedItems" class="purchase-cell-select" :ref="element => setFieldRef(`item-category-${index}`, element)" aria-label="分类" @focus="activatePurchaseCell(item, 'category')" @blur="activePurchaseCell = ''" @change="ui.onCategoryChange(item); dismissHint(`item-category-${index}`)">
                    <option value="">请选择分类</option>
                    <option v-if="item.categoryId && !ui.categoriesForItem(item).some(category => String(category.id) === String(item.categoryId))" :value="item.categoryId">{{ item.categoryName || '历史分类' }}</option>
                    <option v-for="category in ui.categoriesForItem(item)" :key="category.id" :value="String(category.id)">{{ category.name }}</option>
                  </select>
                  <span v-else class="blank-cell"></span>
                </td>
                <td :data-tutorial-target="isTutorialCreate && index === 0 ? 'document-product' : undefined">
                  <input
                    v-if="isPurchaseOrder"
                    v-model="item.goodsName"
                    :readonly="ui.lockRequestedItems"
                    class="purchase-cell-input"
                    :ref="element => setProductInputRef(index, element)"
                    type="text" autocomplete="off" aria-label="商品"
                    :placeholder="purchaseProductPlaceholder(item)"
                    @pointerdown="history.close()"
                    @focus="activatePurchaseCell(item, 'product'); history.close(); ui.showProductDropdown(index)"
                    @blur="activePurchaseCell = ''; ui.hideProductDropdown(index)"
                    @input="handlePurchaseProductInput(index, $event)"
                    @keydown.escape.prevent="ui.closeProductDropdown()"
                  />
                  <input v-else-if="isPurchase && ui.purchaseOrderId" :value="item.goodsName" type="text" readonly aria-label="订单物料" />
                  <select v-else-if="isPurchase" :value="item.productId" class="purchase-cell-select" :ref="element => setProductInputRef(index, element)" :aria-label="isMaterial ? '物料' : '商品'" @focus="activatePurchaseCell(item, 'product')" @blur="activePurchaseCell = ''" @change="handleProductSelectChange(item, $event, `item-product-${index}`)">
                    <option value="">{{ purchaseCellPlaceholder(item, 'product', ui.form.storeId ? `请选择${isMaterial ? '物料' : '商品'}` : '请先选择门店') }}</option>
                    <option v-if="item.productId && !ui.products.some(product => String(product.id) === String(item.productId))" :value="item.productId">{{ item.goodsName }}</option>
                    <option v-for="product in ui.productsForItem(item)" :key="product.id" :value="String(product.id)">{{ product.code ? `${product.code} · ` : '' }}{{ product.name }}</option>
                    <option v-if="canCreateProduct(item)" class="create-select-option" :value="CREATE_PRODUCT_OPTION">+新增商品</option>
                  </select>
                  <input v-else v-model="item.goodsName" :ref="element => setProductInputRef(index, element)" type="text" aria-label="商品" autocomplete="off" @pointerdown="history.close()" @focus="openProductDropdown(index)" @blur="ui.hideProductDropdown(index)" @input="ui.onProductInput(index)" />
                </td>
                <td v-if="isPurchaseApplication" class="purchase-stock-cell">{{ applicationStockLabel(item) }}</td>
                <td v-if="isPurchaseOrder" class="muted" :title="item.productCode">{{ item.productCode }}</td>
                <td><input v-model="item[ui.config.specField]" type="text" aria-label="型号编码" readonly /></td>
                <td v-if="showAttributeColumn">
                  <select
                    v-if="item.productId && supportsVariantSelection && variantsForItem(item).length"
                    :value="item.variantId || ''"
                    :disabled="fieldsDisabled || ui.lockRequestedItems"
                    :ref="element => setFieldRef(`item-spec-${index}`, element)"
                    class="purchase-cell-select"
                    :aria-label="`第${index + 1}行商品属性`"
                    @change="selectItemVariant(item, index, $event); dismissHint(`item-spec-${index}`)"
                  >
                    <option value="">{{ variantRequired(item) ? '请选择属性' : '无' }}</option>
                    <option v-if="item.variantId && !variantsForItem(item).some(variant => String(variant.id) === String(item.variantId))" :value="item.variantId">{{ item.variantName || item[ui.config.specField] }}（历史属性）</option>
                    <option v-for="variant in variantsForItem(item)" :key="variant.id" :value="String(variant.id)">{{ variant.name }}</option>
                  </select>
                  <input v-else :value="item.productId ? (item.variantName || '无') : ''" aria-label="商品属性" type="text" readonly />
                </td>
                <td><input v-model="item.unit" type="text" readonly /></td>
                <template v-if="!isPurchaseOrder">
                  <td><select v-if="item.productId" :value="item.warehouseId" class="purchase-cell-select" :ref="element => setFieldRef(`item-warehouse-${index}`, element)" aria-label="所属仓库" @focus="activatePurchaseCell(item, 'warehouse')" @blur="activePurchaseCell = ''" @change="handleItemWarehouseChange(item, $event, `item-warehouse-${index}`)"><option value="">{{ purchaseCellPlaceholder(item, 'warehouse', ui.form.storeId ? '请选择仓库' : '请先选择门店') }}</option><option v-for="warehouse in ui.filteredWarehouses" :key="warehouse.id" :value="String(warehouse.id)">{{ warehouse.name }}</option><option v-if="user.hasPerm('admin.inventory.warehouse.create')" class="create-select-option" value="__create_warehouse__">+新增仓库</option></select></td>
                  <td class="right">{{ item.productId ? money(item.currentStock) : '' }}</td>
                  <td v-if="showInboundExpectedQty">
                    <template v-if="isPurchase">
                      <input :value="item.expectedQty" readonly :aria-label="ui.readOnly ? '应收数量' : '剩余待收'" type="number" />
                      <button v-if="!ui.readOnly && item.expectedQty > 0" class="fill-remaining" type="button" @click="fillRemaining(item, index)">按剩余填入</button>
                    </template>
                    <input v-else v-model.number="item.packages" aria-label="件数" type="number" min="0" step="0.01" @input="ui.onPackagesInput(index)" />
                  </td>
                </template>
                <td><input v-if="!isPurchaseOrder || item.productId" v-model.number="item.quantity" :readonly="isPurchaseOrder && ui.lockRequestedItems" :ref="element => setFieldRef(`item-quantity-${index}`, element)" :aria-label="isWarehouseInboundAudit || isPurchase ? '实收数量' : isPurchaseOrder ? '申请数量' : '数量'" type="number" :min="isPurchaseOrder ? '0.0001' : '0'" step="0.0001" :required="isPurchaseOrder" @input="ui.onQuantityInput(index); dismissHint(`item-quantity-${index}`); dismissHint(`item-included-amount-${index}`)" /><span v-else class="blank-cell"></span>
                  <small v-if="editingReceipt && differenceFor(item)" class="receipt-delta" :class="{ red: differenceFor(item).remaining < 0 }">
                    {{ differenceFor(item).remaining < 0 ? '超收' : '收后余' }} {{ Math.abs(differenceFor(item).remaining) }}
                  </small>
                </td>
                <td v-if="isPurchaseOrder && !isPurchaseApplication"><input v-if="item.productId" v-model.number="item.actualQuantity" :readonly="isWarehouseInboundAudit" :ref="element => setFieldRef(`item-actual-quantity-${index}`, element)" aria-label="实际采购数量" type="number" min="0.0001" step="0.0001" :required="ui.auditMode" @input="ui.onActualQuantityInput(index); dismissHint(`item-actual-quantity-${index}`); dismissHint(`item-included-amount-${index}`)" /><span v-else class="blank-cell"></span></td>
                <td v-if="isPurchaseOrder && !isPurchaseApplication">
                  <input v-if="item.productId" :value="ui.supplierDropdownOpen && ui.focusedSupplierRow === index ? ui.supplierSearch : item.supplierName" :disabled="isWarehouseInboundAudit && ui.form.settlementType === 'none'" class="purchase-cell-input" :ref="element => setSupplierInputRef(index, element)" type="text" autocomplete="off" :required="ui.auditMode && (!isWarehouseInboundAudit || ui.form.settlementType !== 'none')" aria-label="采购供应商" :placeholder="purchaseCellPlaceholder(item, 'supplier', ui.auditMode ? '请选择采购供应商' : '暂不指定（选填）')" @focus="activatePurchaseCell(item, 'supplier'); ui.openSupplierDropdown(index)" @blur="activePurchaseCell = ''; ui.hideSupplierDropdown(index)" @input="ui.handleSupplierSearchInput(index, $event); dismissHint(`item-supplier-${index}`)" @keydown.escape.prevent="ui.closeSupplierDropdown?.()" />
                  <span v-else class="blank-cell"></span>
                </td>
                <td v-if="showLineAmounts"><input v-if="!isPurchaseOrder || item.productId" v-model.number="item.price" :disabled="isWarehouseInboundAudit && ui.form.settlementType === 'none'" :ref="element => setFieldRef(`item-price-${index}`, element)" :aria-label="isPurchaseOrder ? '采购单价' : '单价'" :required="isPurchaseOrder && ui.auditMode && (!isWarehouseInboundAudit || ui.form.settlementType !== 'none')" type="number" min="0" :step="isPurchase || isPurchaseOrder ? '0.0001' : '0.01'" @input="ui.onPriceInput(index); dismissHint(`item-price-${index}`); dismissHint(`item-included-price-${index}`); dismissHint(`item-included-amount-${index}`)" /><span v-else class="blank-cell"></span></td>
                <template v-if="showTaxColumns && isPurchaseOrder">
                  <td><input v-if="item.productId" v-model.number="item.taxIncludedPrice" :disabled="isWarehouseInboundAudit && ui.form.settlementType === 'none'" :ref="element => setFieldRef(`item-included-price-${index}`, element)" aria-label="含税单价" type="number" min="0" step="0.0001" :required="ui.invoiceAmountsRequired" @input="ui.onIncludedPriceInput(index); dismissHint(`item-price-${index}`); dismissHint(`item-included-price-${index}`); dismissHint(`item-included-amount-${index}`)" /><span v-else class="blank-cell"></span></td>
                  <td><input v-if="item.productId" v-model.number="item.taxRate" :disabled="isWarehouseInboundAudit && ui.form.settlementType === 'none'" :ref="element => setFieldRef(`item-tax-${index}`, element)" aria-label="税点" type="number" min="0" max="100" step="0.01" @input="ui.onTaxRateInput(index); dismissHint(`item-tax-${index}`)" /><span v-else class="blank-cell"></span></td>
                  <td><input v-if="item.productId" :value="item.taxIncludedAmount === '' || item.taxIncludedAmount == null ? '' : money(item.taxIncludedAmount)" :ref="element => setFieldRef(`item-included-amount-${index}`, element)" aria-label="含税金额" type="number" min="0" step="0.01" :required="ui.invoiceAmountsRequired" readonly /><span v-else class="blank-cell"></span></td>
                </template>
                <template v-else-if="showTaxColumns">
                  <td><input v-if="item.productId" v-model.number="item.taxRate" :ref="element => setFieldRef(`item-tax-${index}`, element)" aria-label="税率" type="number" min="0" max="100" step="0.01" @input="ui.onTaxRateInput(index)" /></td>
                  <td><input v-if="item.productId" v-model.number="item.taxIncludedPrice" aria-label="含税单价" type="number" min="0" step="0.01" @input="ui.onIncludedPriceInput(index)" /></td>
                </template>
                <td v-if="showLineAmounts" class="right"><template v-if="isPurchaseOrder"><input v-if="item.productId" :value="item.amount" :ref="element => setFieldRef(`item-amount-${index}`, element)" aria-label="金额" type="number" readonly /><span v-else class="blank-cell"></span></template><template v-else>{{ item.productId ? money(item.amount) : '' }}</template></td>
                <template v-if="showTaxColumns && !isPurchaseOrder"><td v-if="!isSale" class="right">{{ item.productId ? money(item.taxAmount) : '' }}</td><td class="right">{{ item.productId ? money(item[ui.config.includedField]) : '' }}</td></template>
                <template v-if="isPurchase"><td :data-tutorial-target="isTutorialCreate && index === 0 ? 'document-batch' : undefined"><input v-model="item.batchNo" :ref="element => setFieldRef(`item-batch-${index}`, element)" aria-label="批次号" type="text" maxlength="80" /></td><td><input v-model="item.binCode" aria-label="货位编码" type="text" maxlength="80" /></td></template>
                <td><input v-if="!isPurchaseOrder || item.productId" v-model="item.remark" :readonly="isWarehouseInboundAudit" aria-label="行备注" type="text" :maxlength="isPurchaseOrder ? 500 : undefined" /><span v-else class="blank-cell"></span></td>
              </DocumentItemRow>
              <tr class="total-row">
                <td :colspan="isPurchaseOrder ? (isPurchaseApplication ? (showAttributeColumn ? 10 : 9) : (showAttributeColumn ? 9 : 8)) : isPurchase && !showAttributeColumn ? 7 : 8" :class="{ center: !isPurchaseApplication }">合计</td>
                <td v-if="!isPurchaseOrder && showInboundExpectedQty" class="right"><input v-if="isSale" v-model.number="ui.totalPackages" aria-label="总件数" type="number" min="0" @input="ui.onTotalPackagesManualInput" /><span v-else>{{ money(ui.totalPackages) }}</span></td>
                <td :class="{ right: !isPurchaseApplication }">{{ isPurchaseOrder && !hasPurchaseOrderItems ? '' : money(ui.totalQuantity) }}</td>
                <td v-if="isPurchaseOrder && !isPurchaseApplication" class="right">{{ hasPurchaseOrderItems ? money(ui.totalActualQuantity) : '' }}</td>
                <td v-if="showLineAmounts" :colspan="isPurchaseOrder ? 2 : showTaxColumns ? 3 : 1"></td>
                <template v-if="showTaxColumns && isPurchaseOrder"><td colspan="2"></td><td class="right">{{ hasPurchaseOrderItems ? money(ui.totalTaxIncludedAmount) : '' }}</td></template>
                <td v-if="showLineAmounts" class="right">{{ isPurchaseOrder && !hasPurchaseOrderItems ? '' : money(ui.totalAmount) }}</td><template v-if="showTaxColumns && !isPurchaseOrder"><td v-if="!isSale" class="right">{{ money(ui.totalTaxAmount) }}</td><td class="right">{{ money(ui.totalIncludedAmount) }}</td></template><td :colspan="isPurchase ? 3 : 1"></td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="bottom-info-bar">
          <div class="finance-row-full" :class="{ 'has-inbound-settlement': isWarehouseInboundAudit }">
            <label v-if="isSale || (isReturn && (ui.salesPeople.length || ui.form.salesPerson))" class="info-group salesperson-field">
              <span>业务员</span>
              <span class="salesperson-control">
                <span class="salesperson-sizer" aria-hidden="true">{{ salespersonLabel }}</span>
                <select v-model="ui.form.salesPerson" @change="dismissHint('salesPerson')">
                  <option value="">{{ salespersonPlaceholder }}</option>
                  <option v-if="ui.form.salesPerson && !ui.salesPeople.some(employee => employee.displayName === ui.form.salesPerson)" :value="ui.form.salesPerson">{{ ui.form.salesPerson }}（历史记录）</option>
                  <option v-for="employee in ui.salesPeople" :key="employee.id" :value="employee.displayName">{{ employee.displayName }}</option>
                </select>
              </span>
            </label>
            <label v-if="isSalesDocument" class="info-group"><span>制单人</span><input :value="ui.currentCreatorName" :style="ui.creatorNameStyle" type="text" readonly /></label>
            <label v-if="isPurchaseOrder && !isPurchaseApplication" class="info-group purchaser-field purchase-order-purchaser">
              <span>采购人</span>
              <span class="salesperson-control">
                <span class="salesperson-sizer" aria-hidden="true">{{ purchasePersonLabel }}</span>
                <select v-model="ui.form.purchaser">
                  <option value="">{{ purchasePersonPlaceholder }}</option>
                  <option v-if="ui.form.purchaser && !ui.purchasePeople.some(employee => employee.displayName === ui.form.purchaser)" :value="ui.form.purchaser">{{ ui.form.purchaser }}（历史记录）</option>
                  <option v-for="employee in ui.purchasePeople" :key="employee.id" :value="employee.displayName">{{ employee.displayName }}</option>
                </select>
              </span>
            </label>
            <label v-if="isPurchaseOrder || isPurchaseReturn" class="info-group purchase-order-creator"><span>制单人</span><input :value="ui.currentCreatorName" :style="ui.creatorNameStyle" type="text" readonly /></label>
            <label class="info-group wide purchase-order-remark"><span>{{ isPurchaseOrder ? '申请备注' : '备注信息' }}</span><input v-model="ui.form[ui.config.remarkField]" type="text" :maxlength="isPurchaseOrder || isPurchaseReturn ? 500 : isPurchase ? 200 : 1000" :placeholder="isPurchaseOrder ? '申请用途、交期等补充说明' : undefined" /></label>
            <label v-if="isWarehouseInboundAudit" class="info-group purchase-order-settlement">
              <span>结算归属</span>
              <select v-model="ui.form.settlementType">
                <option value="pending_supplier">供应商结算</option>
                <option value="none">无需结算</option>
              </select>
            </label>
            <label v-if="isPurchaseReturn && ui.form.auditedBy" class="info-group"><span>审核人</span><input :value="ui.form.auditedBy" type="text" readonly /></label>
            <label v-if="isSale" class="info-group">
              <span>包装</span>
              <input v-model.trim="ui.form.packaging" v-bind="history.inputBindings('packaging')" type="text" autocomplete="off" />
            </label>
            <label v-else-if="isReturn" class="info-group"><span>包装</span><select v-model="ui.form.packaging"><option v-for="packaging in ui.packagingOptions" :key="packaging" :value="packaging">{{ packaging }}</option></select></label>
            <template v-if="isSale"><label class="info-group"><span>折扣后金额</span><input v-model.number="ui.form.discountAmount" type="number" min="0" step="0.01" /></label><label class="info-group"><span>其他费用</span><input v-model.number="ui.form.otherFees" type="number" min="0" step="0.01" /></label></template>
            <template v-if="isReturn"><label class="info-group"><span>应退金额</span><input v-model.number="ui.form.returnAmount" :ref="element => setFieldRef('returnAmount', element)" type="number" min="0" step="0.01" /></label><label class="info-group"><span>本次退款</span><input v-model.number="ui.form.refundAmount" :ref="element => setFieldRef('refundAmount', element)" type="number" min="0" step="0.01" /></label></template>
            <template v-if="isPurchaseOrder && !isPurchaseApplication">
              <label class="info-group purchase-order-amount"><span>折后金额</span><input v-model.number="ui.form.paymentAmount" :ref="element => setFieldRef('paymentAmount', element)" type="number" min="0" step="0.01" @input="ui.markPaymentAmountManual()" /></label>
              <label class="info-group purchase-order-fees"><span>其它费用</span><input v-model.number="ui.form.otherFees" :ref="element => setFieldRef('otherFees', element)" type="number" min="0" step="0.01" /></label>
              <label class="info-group purchase-order-paid"><span>{{ unconfirmedPayment ? '待确认实付' : '已付金额' }}</span><input v-model.number="ui.form.currentPayment" :ref="element => setFieldRef('currentPayment', element)" type="number" min="0" step="0.01" /></label>
              <div class="purchase-order-payment-row">
                <label class="info-group">
                  <span>付款方式</span>
                  <select v-model="ui.form.paymentMethod" :ref="element => setFieldRef('paymentMethod', element)" @change="ui.onPaymentMethodChange()">
                    <option value="">请选择付款方式</option>
                    <option value="cash">现金</option><option value="wechat">微信</option>
                    <option value="acceptance">承兑</option><option value="bank_transfer">公对公</option><option value="other">其它</option>
                  </select>
                </label>
                <div v-if="ui.form.paymentMethod === 'bank_transfer'" class="info-group payment-account-field">
                  <span>对公账户</span>
                  <div class="payment-account-control">
                    <select v-model="ui.form.paymentAccountId" :ref="element => setFieldRef('paymentAccountId', element)" @change="ui.hidePaymentAccountBalance()">
                      <option value="">请选择账户</option>
                      <option v-for="account in ui.storeBankAccounts" :key="account.id" :value="String(account.id)">{{ account.label }}</option>
                    </select>
                    <button type="button" class="balance-toggle" :disabled="!ui.selectedPaymentAccount || ui.accountBalanceLoading" :title="ui.paymentBalanceVisible ? '隐藏账户余额' : '显示账户余额'" :aria-label="ui.paymentBalanceVisible ? '隐藏账户余额' : '显示账户余额'" :aria-pressed="ui.paymentBalanceVisible" @click="ui.togglePaymentAccountBalance()">
                      <Eye v-if="ui.paymentBalanceVisible" :size="16" aria-hidden="true" />
                      <EyeOff v-else :size="16" aria-hidden="true" />
                    </button>
                    <strong v-if="ui.paymentBalanceVisible" class="account-balance">余额 ¥ {{ formatMoney(ui.selectedPaymentAccount?.balance) }}</strong>
                  </div>
                </div>
                <label v-else-if="ui.form.paymentMethod === 'other'" class="info-group"><span>付款说明</span><input v-model.trim="ui.form.settlementAccount" :ref="element => setFieldRef('settlementAccount', element)" type="text" maxlength="160" /></label>
                <small v-if="unconfirmedPayment && ui.form.paymentMethod === 'bank_transfer'" class="payment-tip">
                  公对公金额在采购审核通过时记入系统账本。保存草稿和提交审核均不扣款。
                  <span v-if="ui.form.paidAmount">原单已记账 ¥ {{ formatMoney(ui.form.paidAmount) }}，审核时核对差额。</span>
                </small>
                <label v-if="isWarehouseInboundAudit" class="info-group wide purchase-order-settlement-remark">
                  <span>结算备注</span>
                  <input v-model.trim="ui.form.settlementRemark" type="text" maxlength="500" />
                </label>
              </div>
            </template>
            <label v-if="isSalesDocument" class="info-group"><span>结算账户</span><select v-model="ui.form.settlementAccount"><option value="">请选择结算账户</option><option v-if="ui.form.settlementAccount && !ui.storeBankAccounts.some(account => (account.value || account.accountName) === ui.form.settlementAccount)" :value="ui.form.settlementAccount">{{ ui.form.settlementAccount }}</option><option v-for="account in ui.storeBankAccounts" :key="account.id" :value="account.value || account.accountName">{{ account.label || account.accountName }}</option></select></label>
          </div>
          <div class="finance-row">
            <template v-if="isSale"><span>客户欠款 <strong>{{ money(ui.customerReceivable) }}</strong></span><span>本单应收 <strong>{{ money(ui.shouldReceive) }}</strong></span><label class="info-group"><span>本次收款</span><input v-model.number="ui.form.currentPayment" type="number" min="0" step="0.01" /></label><span>本单欠款 <strong class="red">{{ money(ui.currentDebt) }}</strong></span></template>
            <template v-else-if="isReturn"><span>商品合计 <strong>{{ money(ui.taxEnabled ? ui.totalIncludedAmount : ui.totalAmount) }}</strong></span><span>核销金额 <strong>{{ money(Number(ui.form.returnAmount || 0) - Number(ui.form.refundAmount || 0)) }}</strong></span><span>本次退款 <strong class="red">{{ money(ui.form.refundAmount) }}</strong></span></template>
            <template v-else-if="isPurchaseOrder"><span class="document-status" :class="`status-${ui.form.status}`">{{ ui.statusLabel }}</span><template v-if="!isPurchaseApplication"><span>本单应付 <strong>{{ formatMoney(ui.purchaseOrderPayable) }}</strong></span><span>{{ unconfirmedPayment ? '待确认实付' : '已付金额' }} <strong>{{ formatMoney(ui.form.currentPayment) }}</strong></span><span v-if="ui.readOnly">已确认应付 <strong>{{ formatMoney(ui.form.confirmedPayable) }}</strong></span><span v-if="ui.readOnly">已核销 <strong>{{ formatMoney(ui.form.allocatedAmount) }}</strong></span><span>{{ unconfirmedPayment ? '预计未付' : '未付应付' }} <strong class="red">{{ formatMoney(ui.currentPayable) }}</strong></span></template></template>
            <template v-else-if="isPurchaseReturn">
              <span class="document-status" :class="`status-${ui.form.status}`">{{ ui.statusLabel }}</span>
              <span>原库存成本 <strong>{{ formatMoney(ui.totalOriginalCost) }}</strong></span><span>确认退货金额 <strong>{{ formatMoney(ui.totalReturnAmount) }}</strong></span><span>价格差异 <strong :class="{ red: ui.totalDifference !== 0 }">{{ formatMoney(ui.totalDifference) }}</strong></span>
              <template v-if="ui.form.status === 'audited'"><span>冲减应付 <strong>{{ formatMoney(ui.totalAppliedPayable) }}</strong></span><span>形成贷项 <strong>{{ formatMoney(ui.totalCreditAmount) }}</strong></span></template>
              <span v-if="ui.form.lockedAt" class="red">已锁期</span>
            </template>
            <template v-else><span>实收数量 <strong>{{ money(ui.totalQuantity) }}</strong></span><template v-if="showLineAmounts"><span>入库金额 <strong>{{ money(ui.totalAmount) }}</strong></span><span v-if="ui.taxEnabled">税额 <strong>{{ money(ui.totalTaxAmount) }}</strong></span><span>价税合计 <strong>{{ money(ui.totalIncludedAmount) }}</strong></span></template></template>
            <div v-if="isPurchaseOrder && !ui.readOnly && canSave" class="document-actions" :data-tutorial-target="isTutorialCreate ? 'document-order-actions' : undefined">
              <button class="btn" type="button" @click="requestClose">取消</button>
              <button v-if="!ui.auditMode" class="btn btn-secondary" type="button" @click="submitDocument($event, 'draft')"><Save :size="16" aria-hidden="true" />保存草稿</button>
              <button class="btn btn-primary" type="submit"><Check v-if="ui.auditMode" :size="16" aria-hidden="true" /><Send v-else :size="16" aria-hidden="true" />{{ ui.saving ? (ui.auditMode ? '审核中...' : '保存中...') : (ui.auditMode ? '补充并审核通过' : '提交审核') }}</button>
            </div>
            <div v-else-if="isPurchaseReturn && !ui.readOnly && canSave" class="document-actions">
              <button class="btn" type="button" @click="requestClose">取消</button>
              <button class="btn btn-primary" type="submit"><Save :size="16" aria-hidden="true" />{{ ui.saving ? '保存中...' : '保存草稿' }}</button>
            </div>
            <button v-else-if="!isPurchaseOrder && !isPurchaseReturn && !ui.readOnly && canSave" class="btn btn-primary save-button" type="submit" :data-tutorial-target="isTutorialCreate ? 'document-save' : undefined">{{ ui.saving ? '保存中...' : isPurchase ? (ui.purchaseOrderId ? '保存并入库' : '提交采购审核') : canPrint ? '保存并打印' : '保存' }}</button>
          </div>
        </div>
      </fieldset>
      <footer v-if="ui.loading || ui.loadFailed || ui.readOnly" class="document-footer">
        <span v-if="ui.loading" role="status">加载中...</span><span v-else-if="ui.loadFailed" class="red" role="alert">加载失败，请刷新后重试</span><span v-else-if="ui.readOnly">只读 · {{ ui.statusLabel || ui.form.status || '单据详情' }}</span>
        <template v-if="isPurchaseReturn && !ui.loading && !ui.loadFailed">
          <button v-if="ui.canEdit" class="btn" type="button" :disabled="ui.saving" @click="ui.edit()"><Pencil :size="16" aria-hidden="true" />编辑</button>
          <button v-if="ui.canAudit" class="btn btn-primary" type="button" :disabled="ui.saving" @click="confirmation = 'audit'"><Check :size="16" aria-hidden="true" />审核退货</button>
          <button v-if="ui.canReverseAudit" class="btn btn-danger" type="button" :disabled="ui.saving" @click="confirmation = 'reverse-audit'"><RotateCcw :size="16" aria-hidden="true" />反审核</button>
        </template>
        <button v-if="isPurchaseOrder || isPurchaseReturn || (isPurchase && ui.readOnly)" class="btn" type="button" :disabled="ui.saving" @click="requestClose">返回列表</button>
        <button v-if="canPrint && ui.config.printType && ui.readOnly && !ui.loading && !ui.loadFailed && (!isPurchase || ui.form.status !== 'draft')" class="btn" type="button" @click="ui.openPrint?.()">打印</button>
      </footer>
    </form>

    <Teleport to="body">
      <div v-if="history.field && !fieldsDisabled" :ref="history.setPanel" class="document-dropdown history-dropdown" :style="history.position" @pointerdown.stop @mousedown.prevent>
        <div class="history-dropdown-heading">{{ history.title }}</div>
        <div v-if="history.loading" class="history-dropdown-status" role="status">正在加载历史记录…</div>
        <div v-else-if="history.error" class="history-dropdown-status" role="status">{{ history.error }}</div>
        <div v-else-if="!history.valueOptions.length" class="history-dropdown-status" role="status">{{ history.emptyLabel }}</div>
        <div :id="history.listId" class="history-option-list" role="listbox" :aria-label="history.title">
          <div class="history-options" role="presentation">
            <button
              v-for="(option, index) in history.valueOptions"
              :id="history.optionId(index)"
              :key="option.key"
              type="button"
              role="option"
              tabindex="-1"
              class="history-option"
              :class="{ 'is-active': index === history.activeIndex, 'is-contact': history.isContact }"
              :aria-selected="index === history.activeIndex"
              @click="history.pick(option)"
            >
              <strong>{{ option.value }}</strong>
              <template v-if="history.isContact">
                <span v-if="option.phone" class="history-phone">{{ option.phone }}</span>
                <span v-if="option.address" class="history-address">{{ option.address }}</span>
              </template>
              <small v-else-if="option.historical" class="history-tag">历史</small>
            </button>
          </div>
          <button
            v-if="history.addPackagingOption"
            :id="history.optionId(history.valueOptions.length)"
            type="button"
            role="option"
            tabindex="-1"
            class="history-option dropdown-create-option"
            :class="{ 'is-active': history.valueOptions.length === history.activeIndex }"
            :aria-selected="history.valueOptions.length === history.activeIndex"
            @click="history.pick(history.addPackagingOption)"
          >
            <strong>{{ history.addPackagingOption.value }}</strong>
          </button>
        </div>
      </div>
      <div v-if="(isSalesDocument || isPurchaseOrder) && ui.activeProductRow && !ui.readOnly" :ref="ui.setProductDropdownRef" class="document-dropdown product-dropdown" :style="ui.productDropdownStyle" @pointerdown.stop @mousedown.prevent>
        <div class="product-dropdown-results">
          <table v-if="productDropdownOptions.length" ref="productPickerTable" v-table-layout="isSale ? productPickerLayoutOptions : false" class="product-picker-table" aria-label="商品选择列表">
            <colgroup>
              <col data-column-key="code" data-min-width="58" style="width: 72px" />
              <col data-column-key="name" data-min-width="80" style="width: 132px" />
              <col data-column-key="specification" data-min-width="72" style="width: 108px" />
              <col data-column-key="attributes" data-min-width="80" style="width: 128px" />
              <col data-column-key="unit" data-min-width="48" style="width: 58px" />
              <col data-column-key="stock" data-min-width="64" style="width: 76px" />
              <col data-column-key="remark" data-min-width="68" style="width: 116px" />
            </colgroup>
            <thead>
              <tr>
                <th scope="col" data-column-key="code">编号</th>
                <th scope="col" data-column-key="name">名称</th>
                <th scope="col" data-column-key="specification">型号编码</th>
                <th scope="col" data-column-key="attributes">属性/规格</th>
                <th scope="col" data-column-key="unit">单位</th>
                <th scope="col" data-column-key="stock">{{ isSale ? '可用' : '库存' }}</th>
                <th scope="col" data-column-key="remark">备注</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="product in productDropdownOptions"
                :key="`${product.productType || ''}:${product.id}`"
                tabindex="0"
                role="button"
                @click="selectProductWithAttributes(ui.focusedRow, product)"
                @keydown.enter.prevent="selectProductWithAttributes(ui.focusedRow, product)"
                @keydown.space.prevent="selectProductWithAttributes(ui.focusedRow, product)"
              >
                <td>{{ product.code || '-' }}</td>
                <td>{{ product.name }}</td>
                <td>{{ product.specification || '-' }}</td>
                <td :title="productAttributesLabel(product)">{{ productAttributesLabel(product) }}</td>
                <td>{{ ui.getUnitName(product.unitId) || product.unit || '-' }}</td>
                <td>{{ money(ui.getProductStock(product, ui.activeProductRow)) }}</td>
                <td :title="product.notes || product.remark">{{ product.notes || product.remark || '-' }}</td>
              </tr>
            </tbody>
          </table>
          <div v-else class="dropdown-empty">暂无匹配商品</div>
        </div>
        <button v-if="canCreateProduct(ui.activeProductRow)" type="button" class="dropdown-create-option" @click="openProductManagement(ui.activeProductRow)">+新增商品</button>
      </div>
      <div v-if="isSalesDocument && ui.customerDropdownOpen && !ui.readOnly" :ref="ui.setCustomerDropdownRef" class="document-dropdown customer-dropdown" :style="ui.customerDropdownStyle" @pointerdown.stop @mousedown.prevent>
        <button v-for="customer in ui.paginatedCustomers" :key="customer.id" type="button" class="customer-option" @click="handleCustomerSelection(customer)"><strong>{{ customer.customerName || customer.name }}</strong><span>{{ customer.contactPerson || '-' }}</span><span>{{ customer.phone || '-' }}</span></button>
        <div v-if="!ui.paginatedCustomers.length" class="dropdown-empty">暂无匹配客户</div>
        <div v-if="ui.customerTotalPages > 1" class="dropdown-pagination"><button type="button" aria-label="上一页客户" :disabled="ui.customerPage <= 1" @click="ui.changeCustomerPage(ui.customerPage - 1)">&lsaquo;</button><span>{{ ui.customerPage }} / {{ ui.customerTotalPages }}</span><button type="button" aria-label="下一页客户" :disabled="ui.customerPage >= ui.customerTotalPages" @click="ui.changeCustomerPage(ui.customerPage + 1)">&rsaquo;</button></div>
        <button v-if="user.hasPerm('admin.sales.customer.create')" type="button" class="dropdown-create-option" @click="openPartyManagement('admin-customers', 'customers')">+新增客户</button>
      </div>
      <div v-if="isPurchaseOrder && ui.supplierDropdownOpen && !ui.readOnly" :ref="ui.setSupplierDropdownRef" class="document-dropdown customer-dropdown" :style="ui.supplierDropdownStyle" @pointerdown.stop @mousedown.prevent>
        <button v-for="supplier in ui.paginatedSuppliers" :key="supplier.id" type="button" class="customer-option" @click="handleSupplierSelection(supplier)"><strong>{{ supplier.supplierName || supplier.name }}</strong><span>{{ supplier.contactPerson || '-' }}</span><span>{{ supplier.phone || '-' }}</span></button>
        <div v-if="!ui.paginatedSuppliers.length" class="dropdown-empty">暂无匹配供应商</div>
        <div v-if="ui.supplierTotalPages > 1" class="dropdown-pagination"><button type="button" aria-label="上一页供应商" :disabled="ui.supplierPage <= 1" @click="ui.changeSupplierPage(ui.supplierPage - 1)">&lsaquo;</button><span>{{ ui.supplierPage }} / {{ ui.supplierTotalPages }}</span><button type="button" aria-label="下一页供应商" :disabled="ui.supplierPage >= ui.supplierTotalPages" @click="ui.changeSupplierPage(ui.supplierPage + 1)">&rsaquo;</button></div>
        <button v-if="user.hasPerm('admin.purchase.supplier.create')" type="button" class="dropdown-create-option" @click="openPartyManagement('admin-purchase-suppliers', 'suppliers')">+新增供应商</button>
      </div>
      <div v-if="ui.validationHint?.key" :ref="ui.setValidationHintRef" class="validation-hint" :class="ui.validationHintPlacement" :style="ui.validationHintStyle" role="alert"><TriangleAlert :size="18" aria-hidden="true" /><span><template v-for="(part, index) in validationMessageParts" :key="index"><strong v-if="part.important">{{ part.text }}</strong><template v-else>{{ part.text }}</template></template></span></div>
      <div v-if="ui.notice?.visible" class="page-notice" :class="{ error: ui.notice.type === 'error', 'purchase-order-notice': isPurchaseOrder || isPurchaseReturn }" :role="ui.notice.type === 'error' ? 'alert' : 'status'"><template v-if="isPurchaseOrder || isPurchaseReturn"><CircleAlert v-if="ui.notice.type === 'error'" :size="19" aria-hidden="true" /><CircleCheck v-else :size="19" aria-hidden="true" /></template>{{ ui.notice.message }}</div>
    </Teleport>
    <CustomModal :visible="Boolean(purchaseConfirmation)" :title="purchaseConfirmation === 'over' ? '确认超收' : '确认采购记账'" message=""
      :confirm-text="purchaseConfirmation === 'over' ? '确认超收入库' : '确认审核并记账'"
      :confirm-disabled="ui.saving || (purchaseConfirmation === 'over' && !overReceiptReason.trim())"
      @cancel="purchaseConfirmation = ''" @confirm="confirmPurchase">
      <template #content>
        <div v-if="purchaseConfirmation === 'over'" class="receipt-confirm">
          <p>本批实收超过待收数量，库存和应付将按实收计算。</p>
          <p v-for="line in excessLines" :key="line.id">
            {{ line.name }} · 待收 {{ line.expected }} · 本次 {{ line.quantity }} · <strong class="red">超收 {{ -line.remaining }}{{ line.unit }}</strong>
          </p>
          <textarea v-model="overReceiptReason" rows="3" maxlength="300" aria-label="超收原因" placeholder="请填写超收原因（必填）" />
        </div>
        <div v-else-if="purchaseConfirmation === 'payment'">
          <p v-if="ui.form.paidAmount">此单已有公对公流水 ¥ {{ formatMoney(ui.form.paidAmount) }}，审核时会冲回已变更的流水，金额与账户均未变时保留原流水。</p>
          <p v-if="ui.form.paymentMethod === 'bank_transfer' && Number(ui.form.currentPayment) > 0">审核后系统账本将记录 {{ ui.selectedPaymentAccount?.label }} 实付 <strong>¥ {{ formatMoney(ui.form.currentPayment) }}</strong>。</p>
          <p>此操作只更新系统账本，不发起银行转账。</p>
        </div>
      </template>
    </CustomModal>
    <CustomModal :visible="Boolean(confirmation)" :title="confirmationContent.title || ''" :message="confirmationContent.message || ''" @confirm="confirmAction" @cancel="confirmation = ''" />
    <CustomModal :visible="Boolean(ui.showModal)" :title="ui.modalTitle || '操作失败'" :message="ui.modalMessage || ''" :show-cancel="false" type="error" @confirm="ui.closeModal?.()" @cancel="ui.closeModal?.()" />
    <PrintTemplateSelector v-if="ui.config.printType" :visible="ui.printTemplateDialogOpen" :business-type="ui.config.printType" :title="`${ui.config.title}打印`" :document-number="ui.printNumber" :variables="ui.printTemplateDialogOpen ? ui.printVariables : undefined" @close="ui.closePrintTemplateDialog" />
  </section>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { Check, CircleAlert, CircleCheck, Eye, EyeOff, Pencil, Plus, RefreshCw, RotateCcw, Save, Send, Trash2, TriangleAlert, X } from '@lucide/vue'
import CustomModal from '@/components/CustomModal.vue'
import DocumentItemRow from './DocumentItemRow.vue'
import { receiptDifferences } from '@/utils/purchaseReceiptProgress'
import PrintTemplateSelector from '@/components/print/PrintTemplateSelector.vue'
import { DOCUMENT_ACTIONS, DOCUMENT_TYPES, money } from '@/composables/documents/documentModels'
import { useBusinessDocument } from '@/composables/documents/useBusinessDocument'
import { useSalesOrderHistory } from '@/composables/documents/useSalesOrderHistory'
import { recordPartySelection } from '@/utils/documentPartyUsage'
import { productVariants, productVariantRequired, productAttributesLabel } from '@/utils/productAttributes'
import { closeTableColumnSettings } from '@/directives/tableLayout'
import { useUserStore } from '@/stores/user'

const props = defineProps({
  documentType: { type: String, required: true, validator: value => Boolean(DOCUMENT_TYPES[value]) },
  action: { type: String, default: 'create', validator: value => DOCUMENT_ACTIONS.includes(value) },
  documentId: { type: Number, default: null },
  purchaseOrderId: { type: Number, default: null },
  supplement: { type: Boolean, default: false },
  applicationMode: { type: Boolean, default: false },
  sourceType: { type: String, default: '' },
  printOnOpen: { type: Boolean, default: false },
  productType: { type: String, default: 'finished-product' }
})
const emit = defineEmits(['close'])
const router = useRouter()
const ui = useBusinessDocument(props)
const user = useUserStore()
const canPrint = computed(() => user.hasPerm(isSale.value ? 'admin.sales.order.print' : isReturn.value ? 'admin.sales.return.print' : 'admin.inventory.stock_inbound.print'))
const canSave = computed(() => {
  const prefix = {
    sale: 'admin.sales.order',
    'sale-return': 'admin.sales.return',
    purchase: 'admin.inventory.stock_inbound',
    'purchase-return': 'admin.purchase.return',
    'purchase-order': 'admin.purchase.order'
  }[props.documentType]
  const action = isPurchaseOrder.value && ui.auditMode ? 'audit' : props.documentId || ui.savedDocumentId || ui.savedReturnId ? 'edit' : 'create'
  return user.hasPerm(`${prefix}.${action}`)
})
const canRetainStore = computed(() => Boolean(props.documentId || ui.savedDocumentId || ui.savedReturnId))
const selectedStoreUnavailable = computed(() => Boolean(ui.form.storeId) &&
  !ui.stores.some(store => String(store.id) === String(ui.form.storeId)))
const CREATE_PRODUCT_OPTION = '__create_product__'
const isSale = computed(() => props.documentType === 'sale')
const isReturn = computed(() => props.documentType === 'sale-return')
const isPurchase = computed(() => props.documentType === 'purchase')
const isPurchaseOrder = computed(() => props.documentType === 'purchase-order')
const isPurchaseApplication = computed(() => isPurchaseOrder.value && props.applicationMode)
const isTutorialCreate = computed(() => props.action === 'create' && !props.applicationMode && !props.purchaseOrderId)
const isWarehouseInboundAudit = computed(() => isPurchaseOrder.value && ui.warehouseInboundMode)
const isPurchaseReturn = computed(() => props.documentType === 'purchase-return')
const showInboundExpectedQty = computed(() => !isPurchase.value || Boolean(ui.purchaseOrderId))
const attributeStockMerged = computed(() => {
  const productWithSetting = ui.products.find(product => typeof product.attributeStockMerged === 'boolean')
  return productWithSetting?.attributeStockMerged !== false
})
const isStockInboundEntry = computed(() => isPurchase.value || isWarehouseInboundAudit.value)
const showAttributeColumn = computed(() => !isStockInboundEntry.value || !attributeStockMerged.value)
const hidePurchaseAmounts = computed(() => isPurchase.value && !ui.readOnly)
const showLineAmounts = computed(() => !isPurchaseApplication.value && !hidePurchaseAmounts.value)
const showTaxColumns = computed(() => showLineAmounts.value && (isPurchaseOrder.value ? ui.form.invoiceRequired : ui.taxEnabled))
const tableResizeOptions = computed(() => ({
  storageKey: `business-document-${props.documentType}${isPurchaseApplication.value ? '-application' : ''}${hidePurchaseAmounts.value ? '-entry' : ''}${isPurchase.value && !showInboundExpectedQty.value ? '-independent' : ''}`,
  minWidth: 40,
  resizeMode: 'fit',
  structureKey: isPurchaseOrder.value ? JSON.stringify([
    showTaxColumns.value, isWarehouseInboundAudit.value, ui.auditMode, ui.invoiceAmountsRequired,
    ui.form.settlementType, ...ui.form.items.map(item => item.key)
  ]) : undefined
}))
const productPickerTable = ref(null)
const productPickerLayoutOptions = computed(() => ({
  storageKey: 'business-document-sales-product-picker-v1',
  minWidth: 48,
  resizeMode: 'fit',
  focusOnOpen: false,
  doubleClickOnly: true,
  structureKey: JSON.stringify(productDropdownOptions.value.map(product => `${product.productType || ''}:${product.id}`))
}))
const hasPurchaseOrderItems = computed(() => isPurchaseOrder.value && ui.form.items.some(item => item.productId))
const applicationStockLabel = item => {
  if (!item.productId) return ''
  const product = ui.selectedProduct(item)
  const stock = product ? ui.getProductStock(product, item) : item.currentStock
  return stock == null ? '' : `${money(stock)}${item.unit ? ` ${item.unit}` : ''}`
}
const activePurchaseCell = ref('')
const activatePurchaseCell = (item, field) => { activePurchaseCell.value = `${item.key}-${field}` }
const purchaseCellPlaceholder = (item, field, message) => activePurchaseCell.value === `${item.key}-${field}` ? message : ''
const purchaseProductPlaceholder = item => {
  if (activePurchaseCell.value !== `${item.key}-product`) return ''
  if (!ui.form.storeId) return '请先选择门店'
  if (!item.warehouseId) return '请先选择仓库'
  if (ui.categoriesForItem?.(item)?.length && !item.categoryId) return '请先选择分类'
  return '搜索或选择商品'
}
const isMaterial = computed(() => isPurchase.value && ui.form.type !== 'finished-product')
const isSalesDocument = computed(() => isSale.value || isReturn.value)
const supportsVariantSelection = computed(() => isSale.value || isPurchase.value || isReturn.value || isPurchaseOrder.value)
const formatMoney = value => Number(value || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const fieldsDisabled = computed(() => ui.loading || ui.loadFailed || ui.readOnly || ui.saving || !canSave.value || (isPurchaseReturn.value && ui.sourceLoading))
const history = reactive(useSalesOrderHistory(ui, computed(() => isSale.value && !fieldsDisabled.value)))
const productDropdownOptions = computed(() => {
  if (isPurchaseOrder.value) return ui.filteredProducts
  const products = ui.activeProductRow?.filteredProducts || []
  const usage = history.productUsage
  if (!isSale.value || !usage) return products

  return [...products].sort((first, second) => (usage[second.id] || 0) - (usage[first.id] || 0))
})
const variantsForItem = item => {
  if (ui.variantsForItem) return ui.variantsForItem(item)
  const candidates = typeof ui.productsForItem === 'function' ? ui.productsForItem(item) : ui.products
  const product = candidates.find(candidate => String(candidate.id) === String(item.productId))
  return productVariants(product, isSale.value ? history.variantUsage : {})
}
const variantRequired = item => {
  if (!isSale.value) return Boolean(item.variantRequired)
  const product = ui.selectedProduct?.(item) || ui.products?.find(candidate => String(candidate.id) === String(item.productId))
  return productVariantRequired(product)
}
const productSelections = new WeakMap()
const selectProductWithAttributes = async (index, product) => {
  const row = ui.form.items[index]
  if (!row || fieldsDisabled.value) return
  const selection = {}
  productSelections.set(row, selection)
  const rowContext = [row.productId, row.goodsName, row.warehouseId, row.categoryId]
  const customerId = ui.form.customerId
  const storeId = ui.form.storeId
  if (isSale.value) await history.load()
  if (productSelections.get(row) !== selection || ui.form.items[index] !== row || fieldsDisabled.value
    || ui.form.customerId !== customerId || ui.form.storeId !== storeId
    || [row.productId, row.goodsName, row.warehouseId, row.categoryId].some((value, key) => value !== rowContext[key])) return
  ui.selectProduct(index, product, isSale.value ? history.variantUsage : {})
}
const selectItemVariant = (item, index, event) => {
  const variantId = event.target.value
  if (isSale.value) {
    ui.selectVariant(index, variantId)
    return
  }
  item.variantId = variantId
  ui.onVariantChange?.(item)
}
const openProductDropdown = index => {
  history.close()
  ui.showProductDropdown(index)
  if (isSale.value && ui.activeProductRow) void history.load()
}
const handlePurchaseProductInput = (index, event) => {
  // v-model commits IME input only after composition ends.
  if (event.isComposing || event.target.composing) return
  ui.onProductInput(index)
  dismissHint(`item-product-${index}`)
}
const salespersonPlaceholder = computed(() => ui.personnelUnavailable ? '加载失败，请刷新'
  : isSale.value && !ui.salesPeople.length ? '暂无可选业务员' : '请选择业务员')
const purchasePersonPlaceholder = computed(() => ui.personnelUnavailable ? '加载失败，请刷新'
  : !ui.purchasePeople.length ? '暂无可选采购人' : '请选择采购人')
const salespersonLabel = computed(() => {
  const name = ui.form.salesPerson
  if (!name) return salespersonPlaceholder.value
  return ui.salesPeople.some(employee => employee.displayName === name) ? name : `${name}（历史记录）`
})
const purchasePersonLabel = computed(() => {
  const name = ui.form.purchaser
  if (!name) return purchasePersonPlaceholder.value
  return ui.purchasePeople.some(employee => employee.displayName === name) ? name : `${name}（历史记录）`
})
const latestReview = computed(() => ui.form.reviewHistory?.at(-1))
const unconfirmedPayment = computed(() => ['draft', 'pending', 'rejected'].includes(ui.form.status))
const editingReceipt = computed(() => isPurchase.value && ui.purchaseOrderId && !ui.readOnly)
const differences = computed(() => receiptDifferences(editingReceipt.value ? ui.form.items : []))
const differenceFor = item => differences.value.get(String(item.purchaseOrderItemId))
const excessLines = computed(() => Array.from(differences.value.values()).filter(line => line.remaining < 0))
const fillRemaining = (item, index) => {
  const line = differenceFor(item)
  if (!line) return
  item.quantity = Math.max(0, Number((line.remaining + Number(item.quantity || 0)).toFixed(4)))
  ui.onQuantityInput(index)
  dismissHint(`item-quantity-${index}`)
}
const purchaseConfirmation = ref('')
const overReceiptReason = ref('')
const confirmPurchase = () => {
  const over = purchaseConfirmation.value === 'over'
  if (over && !overReceiptReason.value.trim()) return
  purchaseConfirmation.value = ''
  ui.save(over ? { confirmOverReceipt: true, overReceiptReason: overReceiptReason.value.trim() } : undefined)
}
const confirmation = ref('')
const confirmationContent = computed(() => ({
  clear: { title: '确认清空', message: '确定清空当前填写的数据？' },
  close: { title: '确认关闭', message: '确定关闭当前单据？' },
  audit: { title: '审核采购退货', message: '确认审核该采购退货？审核后将扣减对应批次库存，并冲减应付或形成供应商贷项。' },
  'reverse-audit': { title: '反审核采购退货', message: '确认反审核该采购退货？系统将冲销对应账务并恢复库存。' }
}[confirmation.value] || {}))
const requestClose = () => {
  if (ui.saving) return
  if (ui.readOnly || ui.loadFailed) emit('close')
  else confirmation.value = 'close'
}
const handleNumberWheel = event => {
  if (event.target instanceof HTMLInputElement && event.target.type === 'number') {
    event.preventDefault()
  }
}
const handleStoreChange = event => {
  if (event.target.value === '__create_store__') {
    event.target.value = String(ui.form.storeId ?? '')
    if (!user.hasPerm('admin.system.store.create')) return
    void router.push({ name: 'admin-stores' })
    return
  }
  ui.form.storeId = event.target.value
  ui.onStoreChange?.()
  dismissHint('storeId')
}
const handleSupplierSelectChange = event => {
  const selectedId = event.target.value
  if (selectedId === '__create_supplier__') {
    event.target.value = String(ui.form.supplierId ?? '')
    if (!user.hasPerm('admin.purchase.supplier.create')) return
    void router.push({ name: 'admin-purchase-suppliers' })
    return
  }
  ui.form.supplierId = selectedId
  const supplier = ui.suppliers.find(item => String(item.id) === String(selectedId))
  if (supplier) recordPartySelection('suppliers', supplier)
  if (isPurchaseReturn.value) ui.onSupplierChange?.()
  dismissHint('supplierId')
}
const handleHeaderWarehouseChange = event => {
  if (event.target.value === '__create_warehouse__') {
    event.target.value = String(ui.form.warehouseId ?? '')
    if (!user.hasPerm('admin.inventory.warehouse.create')) return
    void router.push({ name: 'admin-inventory-warehouse' })
    return
  }
  ui.form.warehouseId = event.target.value
  ui.onWarehouseChange?.()
  dismissHint('warehouseId')
}
const handleItemWarehouseChange = (item, event, hintKey) => {
  if (event.target.value === '__create_warehouse__') {
    event.target.value = String(item.warehouseId ?? '')
    if (!user.hasPerm('admin.inventory.warehouse.create')) return
    void router.push({ name: 'admin-inventory-warehouse' })
    return
  }
  item.warehouseId = event.target.value
  ui.onItemWarehouseChange?.(item)
  dismissHint(hintKey)
}
const canCreateProduct = item => {
  const productType = isReturn.value ? ui.productType
    : isPurchase.value ? item?.productType || ui.inboundType
    : isPurchaseOrder.value ? item?.productType || 'raw-material'
    : 'finished-product'
  return user.hasPerm(`admin.inventory.${productType === 'raw-material' ? 'material' : 'product'}.create`)
}
const openProductManagement = item => {
  if (!canCreateProduct(item)) return
  let productType = 'finished-product'
  if (isReturn.value) productType = ui.productType
  else if (isPurchase.value) productType = item.productType || ui.inboundType
  else if (isPurchaseOrder.value) productType = item.productType || 'raw-material'

  if (ui.activeProductRow === item) {
    if (isPurchaseOrder.value) ui.closeProductDropdown()
    else item.showDropdown = false
  }
  const routeName = productType === 'raw-material' ? 'admin-inventory-materials' : 'admin-inventory'
  void router.push({ name: routeName })
}
const handleProductSelectChange = (item, event, hintKey) => {
  const select = event.currentTarget
  if (select.value === CREATE_PRODUCT_OPTION) {
    select.value = String(item.productId ?? '')
    openProductManagement(item)
    return
  }
  item.productId = select.value
  ui.onProductChange(item)
  dismissHint(hintKey)
}
const handleCustomerSelection = customer => {
  recordPartySelection('customers', customer)
  ui.selectCustomer(customer)
}
const handleSupplierSelection = supplier => {
  recordPartySelection('suppliers', supplier)
  ui.selectSupplier(ui.focusedSupplierRow, supplier)
}
const openPartyManagement = (routeName, type) => {
  if (!user.hasPerm(type === 'suppliers' ? 'admin.purchase.supplier.create' : 'admin.sales.customer.create')) return
  if (type === 'customers') ui.closeCustomerDropdown?.()
  else ui.closeSupplierDropdown?.()
  void router.push({ name: routeName })
}
const validationMessageParts = computed(() => (ui.validationHint?.message || '').split(/(实际采购数量|申请数量|采购数量|采购供应商|采购单价|申请门店|申请日期|实收数量|应收数量|商品数量|原订单编号|单据日期|所属仓库|分类|应退金额|本次退款|总件数|联系(?:人|方式|电话)|供应商|门店|仓库|客户|商品明细|商品|物料|批次号|数量|单价|税率|金额|件数|有效数值|整数|非负数|\d+(?:\.\d+)?)/g).map((text, index) => ({ text, important: index % 2 === 1 })))
const submitDocument = (event, status) => {
  if (fieldsDisabled.value) return
  if (selectedStoreUnavailable.value && !canRetainStore.value) {
    ui.showValidationHint('storeId', '请选择启用的门店。')
    return
  }
  if (!ui.validateForm()) return
  const form = event.currentTarget instanceof HTMLFormElement ? event.currentTarget : event.currentTarget.form
  for (const [index, input] of Array.from(form.elements).entries()) {
    if (!input.willValidate || input.validity.valid) continue
    const label = input.getAttribute('aria-label') || input.closest('label')?.querySelector('span')?.textContent.trim() || '输入值'
    let message = `请输入有效的${label}。`
    if (input.validity.rangeUnderflow) message = `${label}不能小于 ${input.min}。`
    else if (input.validity.rangeOverflow) message = `${label}不能大于 ${input.max}。`
    else if (input.validity.stepMismatch) {
      const step = input.step || '1'
      const decimalPlaces = (step.split('.')[1] || '').length
      message = decimalPlaces ? `${label}最多保留 ${decimalPlaces} 位小数。` : `${label}需为整数。`
    }
    const key = `native-input-${index}`
    ui.setValidationFieldRef(key, input)
    ui.showValidationHint(key, message)
    return
  }
  if (editingReceipt.value && excessLines.value.length) {
    purchaseConfirmation.value = 'over'
    return
  }
  if (isPurchaseOrder.value && ui.auditMode && (Number(ui.form.paidAmount) > 0
    || (ui.form.paymentMethod === 'bank_transfer' && Number(ui.form.currentPayment) > 0))) {
    purchaseConfirmation.value = 'payment'
    return
  }
  ui.save(status)
}
watch(() => ui.loading, loading => {
  if (!loading && props.printOnOpen && canPrint.value && !ui.loadFailed) ui.openPrint?.()
})
watch(() => Boolean(ui.activeProductRow), isOpen => {
  if (!isOpen) closeTableColumnSettings(productPickerTable.value)
})
const setFieldRef = (key, element) => ui.setValidationFieldRef?.(key, element)
const dismissHint = key => ui.dismissValidationHint?.(key)
const setCustomerInputRef = element => {
  ui.setCustomerInputRef?.(element)
  setFieldRef('customerId', element)
}
const setProductInputRef = (index, element) => {
  ui.setProductInputRef?.(index, element)
  setFieldRef(`item-product-${index}`, element)
}
const setSupplierInputRef = (index, element) => {
  ui.setSupplierInputRef?.(index, element)
  setFieldRef(`item-supplier-${index}`, element)
}
const confirmAction = () => {
  const action = confirmation.value
  confirmation.value = ''
  if (action === 'clear') ui.clearForm()
  else if (['audit', 'reverse-audit'].includes(action)) ui.performAction?.(action)
  else {
    ui.discardDraft?.()
    emit('close')
  }
}
defineExpose({ ui })
</script>

<style scoped>
.sales-stock-review { display: flex; align-items: center; gap: 8px; padding: 10px 14px; background: #fff7ed; color: #92400e; border-bottom: 1px solid #fed7aa; }
.sales-stock-review input { flex: none; accent-color: #08755e; }
.fill-remaining, .receipt-delta { display: block; margin: 0 auto 4px; font-size: 12px; line-height: 18px; color: #08755e; }
.fill-remaining { cursor: pointer; background: #ebf8f3; border: 0; border-radius: 4px; padding: 1px 6px; }
.fill-remaining:hover { background: #cfefe2; }
.receipt-delta.red, .review-note strong { color: #b94020; }
.purchase-flow-callout.review-note { background: #fff7ed; border-color: #fed7aa; overflow-wrap: anywhere; }
.payment-tip { color: #52616c; flex-basis: 100%; line-height: 1.6; }
.receipt-confirm { max-height: 50vh; overflow-y: auto; text-align: left; }
.receipt-confirm textarea { box-sizing: border-box; margin-top: 8px; width: 100%; padding: 8px; border: 1px solid #d4dde3; border-radius: 6px; font: inherit; }
.business-document-form, .business-document-form * { box-sizing: border-box; letter-spacing: 0; }
.business-document-form { color: #17212b; background: #fff; border: 1px solid #e3e8ec; border-radius: 6px; font-size: 13px; }
form, fieldset { margin: 0; padding: 0; border: 0; min-width: 0; }
.top-info-bar, .contact-info-bar, .finance-row-full, .finance-row { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; padding: 12px 14px; border-bottom: 1px solid #e3e8ec; }
.purchase-flow-callout { margin: 12px 14px 0; padding: 10px 13px; background: #f7faff; border: 1px solid #dbe7f4; border-left: 3px solid #6c9bd0; border-radius: 6px; }
.purchase-flow-callout strong { color: #243b53; font-size: 13px; }
.purchase-flow-callout p { margin: 4px 0 0; color: #526273; font-size: 12px; line-height: 1.55; }
.top-info-bar h2 { margin: 0 4px 0 0; font-size: 17px; white-space: nowrap; }
.header-fields { display: contents; }
.contact-info-bar { background: #fbfcfc; }
.info-group { display: flex; align-items: center; min-width: 0; gap: 7px; }
.info-group > span { flex: none; color: #5c6975; font-size: 12px; white-space: nowrap; }
input, select, button { font: inherit; }
.info-group input, .info-group select { width: 142px; min-width: 0; height: 34px; padding: 0 9px; border: 1px solid #d4dde3; border-radius: 4px; color: #17212b; background: #fff; }
.top-info-bar .info-group > span, .contact-info-bar .info-group > span, .top-info-bar .tax-toggle, .top-info-bar .invoice-toggle { color: #46535f; font-size: 14px; font-weight: 600; }
.top-info-bar .info-group input, .top-info-bar .info-group select, .contact-info-bar .info-group input, .contact-info-bar .info-group select { width: 160px; height: 38px; padding: 0 11px; font-size: 14px; }
.contact-info-bar .address-field input { width: 192px; }
.contact-info-bar .logistics-field input { width: 220px; }
.info-group.wide { flex: 1 1 230px; }
.info-group.wide input { width: 100%; }
.info-group.salesperson-field, .info-group.purchaser-field { flex: 0 1 auto; max-width: 100%; }
.info-group > .salesperson-control { position: relative; display: inline-block; flex: 0 0 112px; width: 112px; min-width: 112px; max-width: 112px; color: #17212b; font-size: 13px; font-weight: 400; }
.salesperson-sizer { display: block; visibility: hidden; height: 34px; padding: 0 32px 0 11px; white-space: nowrap; }
.info-group .salesperson-control select { position: absolute; inset: 0; width: 100%; min-width: 0; padding: 0 28px 0 9px; }
input[type=number] { -moz-appearance: textfield; appearance: textfield; }
input[type=number]::-webkit-inner-spin-button, input[type=number]::-webkit-outer-spin-button { margin: 0; appearance: none; }
input:focus, select:focus { outline: 2px solid #b5e5d8; outline-offset: -1px; }
input[readonly] { background: #f8fafb; color: #64717c; }
.toolbar-actions { margin-left: auto; display: flex; flex: none; align-items: center; gap: 10px; }
.toolbar-actions .btn { min-height: 38px; font-size: 14px; }
.close-button { width: 38px; padding: 0; }
.tax-toggle { display: flex; align-items: center; gap: 5px; white-space: nowrap; }
.tax-toggle input { accent-color: #159a7c; }
.btn { min-height: 34px; display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 0 13px; border: 1px solid #d4dde3; border-radius: 4px; background: #fff; color: #52616c; cursor: pointer; white-space: nowrap; }
.btn:hover { background: #f3f8f6; }
.btn-primary { color: #fff; background: #159a7c; border-color: #159a7c; }
.btn-primary:hover { background: #08755e; }
.btn-danger { color: #b5363e; background: #fff6f6; border-color: #f1cbd0; }
button:disabled { cursor: default; opacity: .5; }
.products-table-wrapper { overflow-x: auto; }
.products-table { width: 100%; table-layout: fixed; border-collapse: collapse; }
.products-table.inbound-entry-table { min-width: 1280px; }
.inbound-entry-table td:is([data-layout-column-index="2"], :not([data-layout-column-index]):nth-child(2)) { white-space: nowrap; }
.products-table th, .products-table td { height: 43px; padding: 4px 7px; border-bottom: 1px solid #e9eef1; border-right: 1px solid #eef1f3; overflow: hidden; }
.products-table th { font-weight: 600; font-size: 12px; color: #6c7a85; background: #f8fafb; text-align: left; white-space: nowrap; }
.products-table td input, .products-table td select { width: 100%; height: 32px; min-width: 0; border: 1px solid transparent; border-radius: 3px; color: inherit; background: transparent; padding: 0 4px; }
.products-table td { color: #17212b; font-size: 14px; }
.products-table td input[type=number], .products-table td.right { font-weight: 500; font-variant-numeric: tabular-nums; }
.products-table .total-row td { font-weight: 600; }
.products-table td input:hover, .products-table td select:hover { border-color: #d4dde3; }
.products-table td input[type=number] { text-align: right; }
.products-table td input[readonly] { color: #46535f; }
.row-focused { background: #f3fbf8; }
.center { text-align: center; }
.right { text-align: right; font-variant-numeric: tabular-nums; }
.btn-icon { width: 24px; height: 26px; border: 0; border-radius: 3px; color: #08755e; background: transparent; font-size: 20px; cursor: pointer; }
.btn-icon:hover { background: #e6f4ef; }
.btn-icon.remove { color: #b5363e; }
.total-row { background: #f8fafb; font-weight: 600; }
.finance-row-full { border-bottom: 0; }
.finance-row { gap: 22px; background: #fbfcfc; }
.finance-row strong { margin-left: 8px; font-variant-numeric: tabular-nums; color: #08755e; }
.invoice-toggle { display: inline-flex; align-items: center; gap: 8px; white-space: nowrap; color: #46535f; cursor: pointer; }
.top-info-bar .invoice-toggle { min-height: 38px; font-size: 16px; }
.invoice-toggle input { flex: none; width: 20px; height: 20px; margin: 0; accent-color: #159a7c; cursor: inherit; }
.payment-account-field { max-width: 100%; }
.payment-account-control { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; min-width: 0; }
.info-group .payment-account-control select { width: 220px; max-width: 100%; }
.balance-toggle { display: inline-flex; align-items: center; justify-content: center; flex: none; width: 32px; height: 34px; padding: 0; border: 1px solid #d4dde3; border-radius: 4px; color: #08755e; background: #fff; cursor: pointer; }
.balance-toggle:hover:not(:disabled) { background: #eaf7f2; }
.account-balance { color: #08755e; white-space: nowrap; font-variant-numeric: tabular-nums; }
.red, .finance-row .red { color: #b5363e; }
.save-button { margin-left: auto; font-weight: 600; }
.document-footer { display: flex; align-items: center; justify-content: flex-end; gap: 10px; padding: 8px 14px; }
.document-footer > span { margin-right: auto; color: #65727e; }
fieldset:disabled .save-button, fieldset:disabled .btn-icon, fieldset:disabled .btn-danger { visibility: hidden; }
.document-dropdown { position: fixed; z-index: 3200; overflow: auto; max-width: calc(100vw - 24px); border: 1px solid #cdd9df; border-radius: 5px; background: #fff; box-shadow: 0 8px 25px #17212b24; color: #17212b; font-size: 12px; box-sizing: border-box; }
.history-dropdown { display: flex; flex-direction: column; overflow: hidden; border-radius: 8px; }
.history-dropdown-heading { flex: none; padding: 8px 10px; border-bottom: 1px solid #e3ebe9; background: #f5faf8; color: #48635e; font-weight: 600; }
.history-dropdown-status { padding: 7px 10px; color: #5c6975; line-height: 1.5; }
.history-option-list { display: flex; flex-direction: column; min-height: 0; }
.history-options {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  grid-auto-rows: max-content;
  gap: 5px;
  min-height: 0;
  overflow: auto;
  overscroll-behavior: contain;
  padding: 6px;
}
.history-options:empty { padding: 0; }
.history-option {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 4px 10px;
  min-width: 0;
  min-height: 34px;
  padding: 7px 9px;
  border: 1px solid #e3e8ec;
  border-radius: 5px;
  background: #fff;
  color: #17212b;
  font: inherit;
  line-height: 1.4;
  text-align: left;
  cursor: pointer;
  white-space: normal;
  overflow-wrap: anywhere;
}
.history-option:hover, .history-option.is-active { border-color: #9ed9c9; background: #edf8f4; }
.history-option.is-contact { min-height: 42px; }
.history-option strong { min-width: 0; font-size: 13px; font-weight: 600; }
.history-phone, .history-address { color: #536574; }
.history-phone { font-variant-numeric: tabular-nums; }
.history-address { flex: 0 0 100%; }
.history-tag { color: #5c6975; font-size: 11px; }
.product-dropdown { display: flex; flex-direction: column; overflow: hidden; }
.product-dropdown-results { min-height: 0; overflow-y: auto; }
.product-picker-table { width: 100%; min-width: 690px; table-layout: fixed; border-collapse: collapse; font-size: 12px; }
.product-picker-table th, .product-picker-table td { height: 38px; padding: 7px 9px; overflow: hidden; border-bottom: 1px solid #eef1f3; text-align: left; text-overflow: ellipsis; white-space: nowrap; }
.product-picker-table th { color: #6c7a85; background: #eaf6f2; font-size: 12px; font-weight: 600; }
.product-picker-table tbody tr { cursor: pointer; outline: none; }
.product-picker-table tbody tr:hover, .product-picker-table tbody tr:focus-visible { background: #eaf7f2; }
.product-picker-table .product-picker-empty-row td { height: 58px; color: #7b8892; text-align: center; cursor: default; }
.customer-option > span, .customer-option > strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.customer-option:hover { background: #eaf7f2; }
.dropdown-heading { background: #f6f9fa; color: #6c7a85; font-weight: 600; cursor: default; }
.customer-option { display: grid; grid-template-columns: 1.2fr 1fr 1fr; width: 100%; min-height: 38px; padding: 8px 10px; gap: 8px; border: 0; border-bottom: 1px solid #eef1f3; background: #fff; text-align: left; cursor: pointer; font: inherit; }
.create-select-option, .dropdown-create-option { color: #08755e; }
.dropdown-create-option { display: block; width: 100%; min-height: 40px; padding: 8px 10px; border: 0; border-top: 1px solid #dce8e3; background: #f5faf8; text-align: left; cursor: pointer; font: inherit; font-weight: 600; }
.dropdown-create-option:hover { background: #eaf7f2; }
.history-option.dropdown-create-option { flex: none; min-height: 34px; border-radius: 0; color: #08755e; }
.history-option.dropdown-create-option.is-active { background: #eaf7f2; }
.dropdown-empty { padding: 20px; color: #7b8892; text-align: center; }
.dropdown-pagination { display: flex; justify-content: center; align-items: center; gap: 14px; padding: 7px; }
.dropdown-pagination button { width: 28px; height: 28px; border: 1px solid #d4dde3; border-radius: 4px; background: #fff; cursor: pointer; }
.validation-hint { position: fixed; z-index: 4000; display: flex; align-items: center; gap: 8px; max-width: min(360px, calc(100vw - 24px)); padding: 9px 12px; border: 1px solid #cbd2d8; border-radius: 4px; background: #fff; color: #17212b; font-size: 14px; line-height: 1.5; box-shadow: 0 3px 10px #17212b26; box-sizing: border-box; overflow-wrap: anywhere; }
.validation-hint > svg { flex: none; color: #d97706; }
.validation-hint strong { color: #dc2626; font-weight: 600; }
.validation-hint::before { content: ''; position: absolute; left: var(--hint-arrow-left, 20px); width: 10px; height: 10px; background: #fff; transform: translateX(-50%) rotate(45deg); }
.validation-hint.below::before { top: -6px; border-top: 1px solid #cbd2d8; border-left: 1px solid #cbd2d8; }
.validation-hint.above::before { bottom: -6px; border-right: 1px solid #cbd2d8; border-bottom: 1px solid #cbd2d8; }
.page-notice { position: fixed; z-index: 4500; top: 78px; left: 50%; max-width: calc(100vw - 24px); transform: translateX(-50%); padding: 11px 18px; background: #ecf9f3; color: #08755e; border: 1px solid #b5e5d8; border-radius: 5px; box-shadow: 0 6px 20px #17212b18; }
.page-notice.error { background: #fff; color: #b5363e; border-color: #d4dde3; }
.business-document-form.purchase-document-form { min-width: 0; margin: 20px; border-color: #e2e8f0; border-radius: 7px; }
.business-document-form.purchase-document-form .top-info-bar,
.business-document-form.purchase-document-form .finance-row-full,
.business-document-form.purchase-document-form .finance-row { padding: 14px 20px; }
.business-document-form.purchase-document-form b { color: #dc3545; }
.business-document-form.purchase-document-form .products-table { min-width: 0; width: 100%; }
.business-document-form.purchase-document-form .products-table td { font-size: 12px; }
.business-document-form.purchase-document-form .products-table td input,
.business-document-form.purchase-document-form .products-table td select { height: 28px; }
.business-document-form.purchase-document-form .products-table td .purchase-cell-select,
.business-document-form[data-document-type="purchase"] .products-table td .purchase-cell-select { appearance: none; padding-right: 20px; background-image: none; }
.business-document-form.purchase-document-form .products-table td .purchase-cell-select:focus,
.business-document-form[data-document-type="purchase"] .products-table td .purchase-cell-select:focus { border-color: #0f9f78; background-color: #fff; background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath d='M0 0h10L5 6z' fill='%23172033'/%3E%3C/svg%3E"); background-repeat: no-repeat; background-position: right 5px center; background-size: 10px 6px; }
.business-document-form.purchase-document-form .products-table tbody tr:not(.total-row):hover { background: #f4fbf8; }
.business-document-form.purchase-document-form .products-table th.right { text-align: right; }
.business-document-form.purchase-document-form .muted { color: #596579; text-overflow: ellipsis; white-space: nowrap; }
.business-document-form.purchase-document-form .blank-cell { display: block; min-height: 28px; }
.business-document-form.purchase-document-form .info-group input { height: 38px; }
.business-document-form[data-document-type="purchase-order"] .finance-row-full {
  display: grid;
  grid-template-columns: max-content max-content minmax(260px, 1fr) repeat(3, max-content);
  align-items: center;
  column-gap: 10px;
  row-gap: 10px;
}
.business-document-form[data-document-type="purchase-order"] .bottom-info-bar { container-type: inline-size; }
.business-document-form[data-document-type="purchase-order"] .finance-row-full .info-group { gap: 5px; }
.business-document-form[data-document-type="purchase-order"] .finance-row-full.has-inbound-settlement {
  grid-template-columns: max-content max-content minmax(180px, 1fr) max-content repeat(3, max-content);
}
.business-document-form[data-document-type="purchase-order"] .has-inbound-settlement .purchase-order-remark { max-width: 420px; }
.business-document-form[data-document-type="purchase-order"] .purchase-order-settlement-remark { flex: 1 1 280px; max-width: 680px; min-width: 0; }
.business-document-form[data-document-type="purchase-order"] .purchase-order-settlement-remark input { width: 100%; min-width: 0; }
.business-document-form[data-document-type="purchase-order"].purchase-application-form .finance-row-full { display: flex; }
.business-document-form[data-document-type="purchase-order"] .products-table { min-width: 1320px; }
.business-document-form[data-document-type="purchase-order"] .products-table.purchase-order-tax-table { min-width: 1560px; }
.business-document-form[data-document-type="purchase-order"].purchase-application-form .products-table { width: 100%; min-width: 1270px; table-layout: fixed; }
.business-document-form[data-document-type="purchase-order"] .products-table .row-action-cell { padding: 4px 6px; white-space: nowrap; }
.business-document-form[data-document-type="purchase-order"] .row-actions { display: inline-flex; align-items: center; flex-wrap: nowrap; gap: 4px; vertical-align: middle; }
.business-document-form[data-document-type="purchase-order"] .row-actions .btn-icon { flex: none; }
.business-document-form.purchase-application-form .products-table th,
.business-document-form.purchase-application-form .products-table td,
.business-document-form.purchase-application-form .products-table td.right,
.business-document-form.purchase-application-form .products-table th.right { text-align: left; }
.business-document-form.purchase-application-form .products-table td input[type="number"] { text-align: left; }
.business-document-form.purchase-application-form .products-table .purchase-stock-cell { white-space: nowrap; font-variant-numeric: tabular-nums; }
.business-document-form.purchase-application-form .products-table td:is([data-layout-column-index="2"], :not([data-layout-column-index]):nth-child(2)) { white-space: nowrap; }
.business-document-form.purchase-application-form .products-table td:is([data-layout-column-index="2"], :not([data-layout-column-index]):nth-child(2)) .btn-icon { flex: 0 0 24px; }
.business-document-form[data-document-type="purchase-order"] .finance-row-full .info-group input[type="number"] { width: 110px; }
.business-document-form[data-document-type="purchase-order"] .finance-row-full select,
.business-document-form[data-document-type="purchase-order"] .balance-toggle { height: 38px; }
.business-document-form[data-document-type="purchase-order"] .purchase-order-remark { min-width: 0; }
.business-document-form[data-document-type="purchase-order"] .purchase-order-remark input { min-width: 0; width: 100%; }
.business-document-form[data-document-type="purchase-order"] .purchase-order-payment-row {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  min-width: 0;
  width: 100%;
}
.business-document-form[data-document-type="purchase-order"] .purchase-order-payment-row .payment-account-field { flex: 0 1 auto; }
.business-document-form[data-document-type="purchase-order"] .purchase-order-payment-row .payment-account-control { flex-wrap: nowrap; }
.business-document-form.purchase-document-form .btn { min-height: 38px; border-radius: 5px; font-size: 13px; font-weight: 600; }
.business-document-form.purchase-document-form .btn-primary { background: #0f9f78; border-color: #0f9f78; }
.business-document-form.purchase-document-form .btn-primary:hover:not(:disabled) { background: #08745a; border-color: #08745a; }
.business-document-form.purchase-document-form .btn-secondary { color: #08745a; background: #e9f8f3; border-color: #a9e5d2; }
.business-document-form.purchase-document-form button:focus-visible { outline: 2px solid #0f9f78; outline-offset: 2px; }
.business-document-form.purchase-document-form .purchase-return-table { min-width: 1700px; }
@container (max-width: 1450px) {
  .business-document-form[data-document-type="purchase-order"] .finance-row-full.has-inbound-settlement {
    display: flex;
  }
  .business-document-form[data-document-type="purchase-order"] .has-inbound-settlement .purchase-order-remark {
    flex: 1 1 180px;
  }
}
@container (max-width: 1200px) {
  .business-document-form[data-document-type="purchase-order"] .finance-row-full { display: flex; }
}
.return-source-state { padding: 10px 20px; color: #65727e; border-bottom: 1px solid #e3e8ec; }
.return-source-state.red { color: #b5363e; }
.btn-icon { display: inline-flex; align-items: center; justify-content: center; padding: 0; vertical-align: middle; }
.document-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-left: auto; }
.document-status { display: inline-flex; align-items: center; min-height: 25px; padding: 3px 9px; border-radius: 999px; background: #f1f2f4; color: #596579; font-size: 12px; font-weight: 600; }
.business-document-form[data-document-type="purchase-order"] .document-status:is(.status-pending, .status-draft, .status-rejected) { background: #fff1f2; color: #b4232f; }
.document-status:is(.status-approved, .status-partial, .status-completed) { background: #eaf8f1; color: #13734f; }
.document-status.status-audited { background: #e7f5f8; color: #16647a; }
.document-status.status-reversed { background: #fff3df; color: #a4510b; }
.document-status.status-cancelled { color: #b4232f; }
.page-notice.purchase-order-notice { top: 24px; display: flex; align-items: center; gap: 9px; min-height: 44px; max-width: min(520px, calc(100vw - 32px)); color: #172033; background: #fff; border-color: #dfe5ec; border-radius: 6px; font-size: 13px; font-weight: 600; line-height: 1.5; overflow-wrap: anywhere; box-shadow: 0 10px 30px #0f172a29; }
.purchase-order-notice svg { flex: none; color: #0f9f78; }
.purchase-order-notice.error svg { color: #dc3545; }
@media (max-width: 780px) {
  .business-document-form.purchase-document-form { margin: 12px; }
  .business-document-form.purchase-document-form .top-info-bar,
  .business-document-form.purchase-document-form .finance-row-full,
  .business-document-form.purchase-document-form .finance-row { gap: 10px; padding: 12px; }
  .business-document-form.purchase-document-form .top-info-bar h2 { flex-basis: 100%; }
  .business-document-form.purchase-document-form .info-group { flex: 1 1 240px; }
  .business-document-form.purchase-document-form .info-group input,
  .business-document-form.purchase-document-form .info-group select { flex: 1; width: 0; }
  .business-document-form.purchase-document-form .toolbar-actions { width: 100%; justify-content: flex-end; }
  .business-document-form.purchase-document-form .finance-row > .document-status { flex-basis: auto; }
  .business-document-form[data-document-type="purchase-order"] .payment-account-field { flex-direction: column; align-items: stretch; }
  .business-document-form[data-document-type="purchase-order"] .payment-account-control { width: 100%; }
  .business-document-form[data-document-type="purchase-order"] .payment-account-control select { flex: 1 1 180px; width: auto; }
  .business-document-form[data-document-type="purchase-order"] .finance-row-full .info-group input[type="number"] { width: 0; }
  .business-document-form[data-document-type="purchase-order"] .finance-row-full { display: flex; }
  .business-document-form[data-document-type="purchase-order"] .purchase-order-payment-row { flex: 0 0 100%; }
  .document-actions { width: 100%; justify-content: flex-end; }
}
@media (max-width: 700px) {
  .purchase-flow-callout { margin: 10px 10px 0; }
  .top-info-bar, .contact-info-bar, .finance-row-full, .finance-row { gap: 10px; padding: 10px; }
  .top-info-bar h2 { flex-basis: 100%; }
  .info-group { flex: 1 1 240px; }
  .info-group input, .info-group select { flex: 1; width: 0; }
  .top-info-bar .info-group input, .top-info-bar .info-group select, .contact-info-bar .info-group input, .contact-info-bar .info-group select { width: 0; }
  .info-group .salesperson-control select { flex: none; width: 100%; }
  .salesperson-control { max-width: min(280px, calc(100vw - 100px)); }
  .toolbar-actions { width: 100%; justify-content: flex-end; }
  .finance-row > span { flex-basis: 100%; }
  .save-button { width: 100%; }
}
</style>
