<template>
  <div v-if="visible" class="modal-overlay" @click="handleOverlayClick">
    <div class="modal-container" role="dialog" aria-modal="true" aria-labelledby="product-form-title" @click.stop>
      <!-- 弹窗头部 -->
      <div class="modal-header">
        <div class="modal-heading">
          <h3 id="product-form-title" class="modal-title">{{ isEdit ? `编辑${entityLabel}` : `新增${entityLabel}` }}</h3>
          <span v-if="formData.code" class="product-code">{{ formData.code }}</span>
        </div>
        <button type="button" class="btn-close" :aria-label="`关闭${entityLabel}弹窗`" @click="handleClose"><X :size="18" /></button>
      </div>

      <!-- 固定分区导航：只滚动内容区，不切换或隐藏表单 -->
      <nav ref="sectionNavigation" class="modal-navigation" :aria-label="`${entityLabel}表单分区导航`">
        <button
          v-for="(section, index) in sections"
          :key="index"
          :data-section-link="index"
          type="button"
          :aria-current="activeSection === index ? 'location' : undefined"
          :aria-controls="`product-section-${index}`"
          :class="['section-link', { active: activeSection === index }]"
          @click="navigateToSection(index)"
        >
          {{ section }}
          <span v-if="index === 1 && formData.enableAttributes" class="section-count">{{ selectedAttributes.length }}组</span>
          <span v-if="index === 2 && formData.enableAttributes" class="section-count">{{ selectedAttributeCombinations.length }}条</span>
          <span v-if="index === 3 && formData.enableAttributes && variantUnitConversionEnabled" class="section-count">{{ variantUnitConversionRows.length }}项</span>
          <span v-if="index === 4 && formData.enableAttributes && variantBarcodeEnabled" class="section-count">{{ variantBarcodeRows.length }}项</span>
        </button>
      </nav>

      <!-- 弹窗内容 -->
      <div
        ref="modalBody"
        class="modal-body"
        @scroll.passive="syncActiveSection"
        @scrollend="finishSectionNavigation"
        @wheel.passive="finishSectionNavigation"
        @touchstart.passive="finishSectionNavigation"
        @pointerdown="finishSectionNavigation"
        @keydown="handleScrollKeydown"
      >
        <!-- 基本信息与单位设置 -->
        <div id="product-section-0" class="form-section" role="region" aria-labelledby="product-basic-title" data-product-section="0">
          <section class="form-card basic-info-card" aria-label="基本信息">
          <h4 id="product-basic-title" class="form-section-title">基本信息</h4>
          <div class="store-status-row">
            <div class="store-field" :data-tutorial-target="!isEdit ? 'product-stores' : undefined">
              <span id="product-stores-label" class="field-label required">门店</span>
              <div class="checkbox-group" role="group" aria-labelledby="product-stores-label">
                <label v-for="store in stores" :key="store.id" :class="['checkbox-item', { selected: formData.storeIds.includes(store.id) }]">
                  <input
                    type="checkbox"
                    :value="store.id"
                    v-model="formData.storeIds"
                  />
                  <span class="checkbox-label">{{ store.name }}</span>
                </label>
              </div>
            </div>
            <div :class="['status-field', { enabled: formData.enabled }]">
              <span class="field-label">状态</span>
              <button
                type="button"
                class="product-status-switch"
                role="switch"
                :aria-checked="formData.enabled"
                :aria-label="`${entityLabel}状态`"
                @click="formData.enabled = !formData.enabled"
              ><span></span></button>
              <span class="status-badge">{{ formData.enabled ? '启用中' : '已停用' }}</span>
            </div>
          </div>

          <div class="basic-fields">
          <div class="form-row" :data-tutorial-target="!isEdit ? 'product-name' : undefined">
            <div class="form-group half">
              <label for="product-name" class="required">{{ entityLabel }}名称</label>
              <input
                id="product-name"
                v-model="formData.name"
                type="text"
                :placeholder="`请输入${entityLabel}名称`"
                class="form-input"
              />
            </div>
            <div class="form-group half">
              <label for="product-code">编号</label>
              <input id="product-code" v-model="formData.code" type="text" placeholder="请输入编号" class="form-input" />
            </div>
          </div>

          <div class="form-row" :data-tutorial-target="!isEdit ? 'product-warehouse' : undefined">
            <div class="form-group half">
              <label for="product-warehouse" class="required">仓库</label>
              <select
                id="product-warehouse"
                v-model="formData.warehouse"
                class="form-select"
                :disabled="!formData.storeIds || formData.storeIds.length === 0"
              >
                <option
                  v-for="warehouse in filteredWarehouses"
                  :key="warehouse.id"
                  :value="warehouse.id"
                >
                  {{ warehouse.name }}
                </option>
              </select>
            </div>
            <div class="form-group half">
              <label for="product-category" class="required">分类</label>
              <select
                id="product-category"
                v-model="formData.category"
                class="form-select"
                :disabled="!formData.warehouse"
              >
                <option
                  v-for="category in filteredCategories"
                  :key="category.id"
                  :value="category.id"
                >
                  {{ category.name }}
                </option>
              </select>
            </div>
          </div>

          <div class="form-row">
            <div class="form-group half">
              <label for="product-specification">规格型号</label>
              <input
                id="product-specification"
                v-model="formData.specification"
                type="text"
                placeholder="请输入规格型号"
                class="form-input"
              />
            </div>
            <div class="form-group half">
              <label for="product-notes">备注</label>
              <input
                id="product-notes"
                v-model="formData.notes"
                type="text"
                placeholder="请输入备注"
                class="form-input"
              />
            </div>
          </div>
          </div>
          </section>

          <section class="form-card units-card" aria-label="单位设置">
            <h4 class="form-section-title">单位设置</h4>
            <div class="base-unit-section" :data-tutorial-target="!isEdit ? 'product-unit' : undefined">
              <div class="card-section-heading">
                <h4 id="product-unit-label" class="card-section-title required">基本单位</h4>
                <span v-if="formData.unitId" class="base-unit-badge">当前基准：{{ getUnitName(formData.unitId) }}</span>
              </div>
              <div class="unit-options" role="group" aria-labelledby="product-unit-label">
                <button
                  v-for="unit in units"
                  :key="unit.id"
                  type="button"
                  :aria-pressed="formData.unitId === unit.id"
                  :class="['unit-tag', { active: formData.unitId === unit.id }]"
                  @click="formData.unitId = unit.id"
                >
                  {{ unit.name }}
                </button>
                <button type="button" class="btn-add-unit" @click="handleAddUnit()"><Plus :size="14" /> 新增</button>
              </div>
            </div>

            <div class="conversion-section">
              <div class="card-section-heading">
                <h4 class="card-section-title">多单位换算</h4>
                <button
                  type="button"
                  class="btn-add-conversion"
                  @click="addUnitConversion"
                  :disabled="!formData.unitId"
                ><Plus :size="14" /> 继续添加单位</button>
              </div>
              <div class="conversion-list">
                <div
                  v-for="(conversion, index) in formData.unitConversions"
                  :key="index"
                  class="conversion-card"
                  :data-conversion-index="index"
                >
                  <div class="conversion-row">
                    <span class="conversion-one">1</span>
                    <select v-model.number="conversion.fromUnitId" class="form-select conversion-unit" :aria-label="`第${index + 1}组换算单位`">
                      <option value="">请选择单位</option>
                      <option v-for="unit in conversionUnits" :key="unit.id" :value="unit.id">{{ unit.name }}</option>
                    </select>
                    <span class="conversion-equals">=</span>
                    <input
                      v-model="conversion.value"
                      type="number"
                      step="0.01"
                      placeholder="数量"
                      :aria-label="`第${index + 1}组换算数量`"
                      class="form-input conversion-value"
                    />
                    <span class="conversion-base-unit">{{ getUnitName(formData.unitId) }}</span>
                    <span v-if="conversion.fromUnitId && conversion.value" class="conversion-summary">1{{ getUnitName(conversion.fromUnitId) }} = {{ conversion.value }}{{ getUnitName(formData.unitId) }}</span>
                    <button type="button" class="btn-delete-conversion" @click="removeUnitConversion(index)" :aria-label="`删除第${index + 1}组单位换算`" title="删除单位换算"><Trash2 :size="15" /></button>
                  </div>
                </div>

                <p v-if="formData.unitConversions.length === 0" class="conversion-empty">{{ formData.unitId ? '添加换算单位，设置不同单位之间的数量关系' : '请先选择基本单位，再添加换算单位' }}</p>
              </div>
            </div>
          </section>

        </div>

        <!-- 属性与规格 -->
        <div id="product-section-1" class="form-section" role="region" aria-labelledby="product-attributes-title" data-product-section="1">
          <section class="form-card attributes-card" aria-label="属性设置">
            <div class="form-group full">
              <div class="attributes-section">
                <div class="card-section-heading attribute-heading">
                  <h4 id="product-attributes-title" class="form-section-title">属性设置</h4>
                  <label class="attribute-enable-toggle">
                    <input id="enableAttr" type="checkbox" v-model="formData.enableAttributes" class="checkbox-green" />
                    <span>启用属性</span>
                  </label>
                </div>

                <div class="attributes-content">
                  <p v-if="!formData.enableAttributes" class="attribute-empty">启用属性后，可配置不同属性选项及对应的规格价格、条码和单位换算。</p>
                  <div v-else>
                    <div class="attribute-editor">
                      <!-- 左侧：属性名称 -->
                      <div>
                        <div style="font-size: 13px; color: #6b7280; font-weight: 600; margin-bottom: 12px;">
                          属性名称
                        </div>
                        <div class="attribute-name-list">
                          <div
                            v-for="attr in attributesList"
                            :key="attr.id"
                            :class="['attribute-checkbox-item', { checked: attr.selected }]"
                          >
                            <input type="checkbox" v-model="attr.selected" class="checkbox-green" :aria-label="`选择${attr.name}属性`" />
                            <span
                              @dblclick="editAttributeName(attr)"
                              style="flex: 1; cursor: text;"
                              :title="'双击编辑'"
                            >{{ attr.name }}</span>
                            <button
                              type="button"
                              class="btn-delete-attr"
                              @click="deleteAttributeById(attr.id)"
                              title="删除属性"
                            >×</button>
                          </div>
                          <button type="button" class="attribute-action-tag attribute-name-add-tag" @click="addNewAttribute">
                            <Plus :size="16" /> 新增属性
                          </button>
                        </div>
                      </div>

                      <!-- 右侧：属性选项 -->
                      <div>
                        <div class="attribute-options-heading">
                          <span>属性选项</span>
                        </div>

                        <!-- 显示已选属性的选项 -->
                        <div v-if="selectedAttributes.length === 0" style="color: #9ca3af; font-size: 13px; padding: 40px 20px; text-align: center; background: #f9fafb; border: 1px dashed #d1d5db; border-radius: 6px;">
                          请先在左侧选择属性名称
                        </div>
                        <div v-else style="display: flex; flex-direction: column; gap: 16px;">
                          <div
                            v-for="attr in selectedAttributes"
                            :key="attr.id"
                            style="display: flex; flex-direction: column; gap: 8px;"
                          >
                            <div style="font-size: 13px; font-weight: 600; color: #374151;">{{ attr.name }}</div>
                            <div class="attribute-option-list">
                              <label
                                v-for="option in attr.options"
                                :key="option.id"
                                :class="['option-checkbox-tag', { checked: option.selected }]"
                              >
                                <input type="checkbox" v-model="option.selected" style="display: none;" />
                                <span
                                  @dblclick="editAttributeOption(attr, option)"
                                  :title="'双击编辑'"
                                >{{ option.name }}</span>
                                <button
                                  type="button"
                                  class="btn-delete-option"
                                  @click.stop="deleteAttributeOption(attr.id, option.id)"
                                  title="删除选项"
                                >×</button>
                              </label>
                              <button type="button" class="attribute-action-tag" @click="addAttributeOption(attr)">
                                <Plus :size="13" /> 新增
                              </button>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>

                    <div class="attribute-summary">
                      <span>已生成 {{ selectedAttributeCombinations.length }} 个规格组合</span>
                      <button type="button" class="btn-add-conversion" :disabled="selectedAttributeCombinations.length === 0" @click="navigateToSection(2)">设置价格</button>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </section>
        </div>

        <!-- 价格设置 -->
        <div id="product-section-2" class="form-section" role="region" aria-labelledby="product-prices-title" data-product-section="2">
          <section class="form-card prices-card" aria-label="价格设置">
            <div class="card-section-heading">
              <h4 id="product-prices-title" class="form-section-title">价格设置</h4>
              <button
                v-if="formData.enableAttributes && selectedAttributeCombinations.length > 0"
                type="button"
                class="btn-text-link-add"
                :aria-expanded="!priceListCollapsed"
                aria-controls="product-price-list"
                @click="priceListCollapsed = !priceListCollapsed"
              >{{ priceListCollapsed ? '展开列表' : '折叠列表' }}</button>
            </div>
            <p v-if="!formData.enableAttributes" class="attribute-empty">启用属性后，可为不同规格分别设置价格。</p>
            <p v-else-if="selectedAttributeCombinations.length === 0" class="attribute-empty">请先在“属性与规格”中选择属性和选项，生成规格组合。</p>
            <p v-else-if="priceListCollapsed" class="price-list-collapsed">价格列表已折叠，点击“展开列表”查看。</p>
            <div v-else id="product-price-list" class="price-table-scroll" role="region" aria-label="规格价格表，可横向滚动" tabindex="0">
              <table class="attribute-price-table">
                <thead>
                  <tr>
                    <th style="min-width: 180px;">属性名称</th>
                    <th style="min-width: 140px;">进货价 <button type="button" class="btn-batch-link" @click="openBatchPriceDialog('purchasePrice', '进货价')">批量</button></th>
                    <th style="min-width: 140px;">批发价 <button type="button" class="btn-batch-link" @click="openBatchPriceDialog('wholesalePrice', '批发价')">批量</button></th>
                    <th style="min-width: 140px;">零售价 <button type="button" class="btn-batch-link" @click="openBatchPriceDialog('retailPrice', '零售价')">批量</button></th>
                    <th style="width: 80px;">启用</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="combo in selectedAttributeCombinations" :key="combo.id" :data-combination-id="combo.id">
                    <td>{{ combo.name }}</td>
                    <td><input v-model="combo.purchasePrice" type="number" step="0.01" placeholder="进货价" :aria-label="`${combo.name}进货价`" class="table-input" /></td>
                    <td><input v-model="combo.wholesalePrice" type="number" step="0.01" placeholder="批发价" :aria-label="`${combo.name}批发价`" class="table-input" /></td>
                    <td><input v-model="combo.retailPrice" type="number" step="0.01" placeholder="零售价" :aria-label="`${combo.name}零售价`" class="table-input" /></td>
                    <td style="text-align: center;"><input type="checkbox" v-model="combo.enabled" class="checkbox-green" :aria-label="`启用${combo.name}规格`" /></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>

        <!-- 属性单位换算 -->
        <div id="product-section-3" class="form-section" role="region" aria-labelledby="product-conversions-title" data-product-section="3">
          <section class="form-card variant-settings-card" aria-label="属性单位换算">
            <div class="card-section-heading variant-settings-heading">
              <h4 id="product-conversions-title" class="form-section-title">属性单位换算</h4>
              <label class="attribute-enable-toggle">
                <input type="checkbox" v-model="variantUnitConversionEnabled" class="checkbox-green" :disabled="!formData.enableAttributes" @change="setVariantUnitConversionEnabled(variantUnitConversionEnabled)" />
                <span>启用单位换算</span>
              </label>
              <button type="button" class="btn-text-link-add" :disabled="!formData.enableAttributes || !variantUnitConversionEnabled || variantUnitConversionRows.length >= selectedAttributeCombinations.length" @click="addVariantUnitConversionRow">+ 添加属性</button>
            </div>
            <p v-if="!formData.enableAttributes" class="attribute-empty">启用属性后，可为指定属性设置单位换算。</p>
            <p v-else-if="!variantUnitConversionEnabled" class="attribute-empty">开启后可按属性设置单位换算。</p>
            <p v-else-if="variantUnitConversionRows.length === 0" class="attribute-empty">点击“添加属性”，选择一个属性并设置单位换算。</p>
            <div v-else class="variant-settings-table-wrap" role="region" aria-label="属性单位换算表，可横向滚动" tabindex="0">
              <table class="variant-settings-table variant-conversions-table">
                <thead><tr><th>属性名称</th><th>单位换算（相对基本单位）</th><th class="operation-column">操作</th></tr></thead>
                <tbody>
                  <tr v-for="(row, rowIndex) in variantUnitConversionRows" :key="`conversion-row-${rowIndex}-${row.comboId || 'empty'}`" :data-variant-row-index="rowIndex">
                    <td>
                      <select class="form-select variant-attribute-select" :value="row.comboId || ''" :aria-label="`第${rowIndex + 1}行单位换算属性`" @change="selectVariantUnitConversion(rowIndex, $event.target.value)">
                        <option value="">请选择属性</option>
                        <option v-for="combo in selectedAttributeCombinations" :key="combo.id" :value="combo.id" :disabled="isVariantUnitConversionUsed(combo.id, rowIndex)">{{ combo.name }}</option>
                      </select>
                    </td>
                    <td>
                      <div v-if="row.combo" class="variant-conversions">
                        <div v-for="(conversion, conversionIndex) in row.combo.unitConversions" :key="`${row.combo.id}-${conversionIndex}`" class="variant-conversion-row" :data-conversion-index="conversionIndex">
                          <span>1</span>
                          <select v-model.number="conversion.fromUnitId" class="form-select variant-conversion-unit" :aria-label="`${row.combo.name}换算单位`">
                            <option value="">单位</option>
                            <option v-for="unit in conversionUnits" :key="unit.id" :value="unit.id">{{ unit.name }}</option>
                          </select>
                          <span>=</span>
                          <input v-model="conversion.value" type="number" min="0" step="0.01" class="form-input variant-conversion-value" :aria-label="`${row.combo.name}换算数量`" />
                          <span>{{ getUnitName(formData.unitId) }}</span>
                          <button type="button" class="btn-delete-conversion" :aria-label="`删除${row.combo.name}的单位换算`" @click="removeVariantUnitConversion(row.combo, conversionIndex)"><Trash2 :size="14" /></button>
                        </div>
                        <button type="button" class="variant-conversion-add" @click="addVariantUnitConversion(row.combo)"><Plus :size="13" /> 添加换算</button>
                        <span v-if="row.combo.unitConversions.length === 0" class="variant-conversion-hint">请添加一条换算关系</span>
                      </div>
                      <span v-else class="variant-settings-placeholder">请选择属性后设置单位换算</span>
                    </td>
                    <td class="operation-column"><button type="button" class="variant-row-delete" @click="removeVariantUnitConversionRow(rowIndex)"><Trash2 :size="15" /> 删除</button></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>

        <!-- 属性条码 -->
        <div id="product-section-4" class="form-section" role="region" aria-labelledby="product-barcodes-title" data-product-section="4">
          <section class="form-card variant-settings-card" aria-label="属性条码">
            <div class="card-section-heading variant-settings-heading">
              <h4 id="product-barcodes-title" class="form-section-title">属性条码</h4>
              <label class="attribute-enable-toggle">
                <input type="checkbox" v-model="variantBarcodeEnabled" class="checkbox-green" :disabled="!formData.enableAttributes" @change="setVariantBarcodeEnabled(variantBarcodeEnabled)" />
                <span>启用条码</span>
              </label>
              <button type="button" class="btn-text-link-add" :disabled="!formData.enableAttributes || !variantBarcodeEnabled || variantBarcodeRows.length >= selectedAttributeCombinations.length" @click="addVariantBarcodeRow">+ 添加属性</button>
            </div>
            <p v-if="!formData.enableAttributes" class="attribute-empty">启用属性后，可为指定属性设置条码。</p>
            <p v-else-if="!variantBarcodeEnabled" class="attribute-empty">开启后可按属性设置条码。</p>
            <p v-else-if="variantBarcodeRows.length === 0" class="attribute-empty">点击“添加属性”，选择一个属性并录入条码。</p>
            <div v-else class="variant-settings-table-wrap" role="region" aria-label="属性条码表，可横向滚动" tabindex="0">
              <table class="variant-settings-table variant-barcodes-table">
                <thead><tr><th>属性名称</th><th>条码</th><th class="operation-column">操作</th></tr></thead>
                <tbody>
                  <tr v-for="(row, rowIndex) in variantBarcodeRows" :key="`barcode-row-${rowIndex}-${row.comboId || 'empty'}`" :data-variant-row-index="rowIndex">
                    <td>
                      <select class="form-select variant-attribute-select" :value="row.comboId || ''" :aria-label="`第${rowIndex + 1}行条码属性`" @change="selectVariantBarcode(rowIndex, $event.target.value)">
                        <option value="">请选择属性</option>
                        <option v-for="combo in selectedAttributeCombinations" :key="combo.id" :value="combo.id" :disabled="isVariantBarcodeUsed(combo.id, rowIndex)">{{ combo.name }}</option>
                      </select>
                    </td>
                    <td><input v-if="row.combo" v-model="row.combo.barcode" type="text" class="table-input" placeholder="请输入条码" :aria-label="`${row.combo.name}条码`" /><span v-else class="variant-settings-placeholder">请选择属性后录入条码</span></td>
                    <td class="operation-column"><button type="button" class="variant-row-delete" @click="removeVariantBarcodeRow(rowIndex)"><Trash2 :size="15" /> 删除</button></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>

      </div>

      <!-- 弹窗底部 -->
      <div class="modal-footer">
        <span :class="['form-completion', { complete: requiredFieldsComplete }]" role="status">{{ requiredFieldsComplete ? '基础必填项已填写' : '请完善基础必填信息' }}</span>
        <div class="footer-actions">
        <button class="btn-cancel" @click="handleClose">取消</button>
        <button class="btn-save-continue" @click="handleSaveAndContinue">保存并继续新增</button>
        <button class="btn-save" :data-tutorial-target="!isEdit ? 'product-save' : undefined" @click="handleSave">保存</button>
        </div>
      </div>
    </div>
  </div>
  <CustomModal
    :visible="!!feedback"
    :type="feedback?.type || 'warning'"
    :title="feedback?.title || '提示'"
    :message="feedback?.message || ''"
    :show-cancel="false"
    @confirm="dismissFeedback"
    @cancel="dismissFeedback"
  />
  <CustomModal
    :visible="batchPriceDialogVisible"
    :title="`批量设置${batchPriceLabel}`"
    :message="''"
    confirm-text="填充"
    cancel-text="取消"
    :show-cancel="true"
    @confirm="applyBatchPrice"
    @cancel="closeBatchPriceDialog"
  >
    <template #content>
      <div class="batch-price-dialog">
        <label for="batch-price-value">请输入统一的{{ batchPriceLabel }}</label>
        <input
          id="batch-price-value"
          v-model="batchPriceValue"
          class="batch-price-input"
          type="number"
          min="0"
          step="0.01"
          inputmode="decimal"
          autofocus
          @keydown.enter.prevent="applyBatchPrice"
        />
        <p>将填充当前 {{ selectedAttributeCombinations.length }} 个属性规格。</p>
        <span v-if="batchPriceError" class="batch-price-error" role="alert">{{ batchPriceError }}</span>
      </div>
    </template>
  </CustomModal>
</template>

<script setup>
import { ref, reactive, onMounted, onBeforeUnmount, computed, watch, nextTick } from 'vue'
import { useRoute } from 'vue-router'
import { X, Plus, Trash2 } from '@lucide/vue'
import request from '@/api/request'
import CustomModal from '@/components/CustomModal.vue'
import { getMeasurementUnits } from '@/utils/unitHelper'
import {
  hasVariantUnitConversionConfig,
  hasVariantBarcodeConfig,
  restoreProductVariantSettings,
  serializeProductVariantSettings
} from '@/utils/productVariantSettings'

const props = defineProps({
  mode: {
    type: String,
    default: ''
  }
})

const route = useRoute()
const visible = ref(false)
const feedback = ref(null)
const modalBody = ref(null)
const sectionNavigation = ref(null)
const activeSection = ref(0)
const validationField = ref('')
const priceListCollapsed = ref(false)
const batchPriceDialogVisible = ref(false)
const batchPriceField = ref('')
const batchPriceLabel = ref('')
const batchPriceValue = ref('')
const batchPriceError = ref('')
const variantUnitConversionEnabled = ref(false)
const variantBarcodeEnabled = ref(false)
const variantUnitConversionCombinationIds = ref([])
const variantBarcodeCombinationIds = ref([])
const sections = ['基本信息', '属性与规格', '价格设置', '单位换算', '条码设置']
let navigationTarget = null
let navigationTimer = null
let sectionResizeObserver = null

const finishSectionNavigation = () => {
  navigationTarget = null
  clearTimeout(navigationTimer)
  navigationTimer = null
}

const handleScrollKeydown = (event) => {
  if (['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(event.key)) {
    finishSectionNavigation()
  }
}

// 只计算弹窗内容区内的位置，避免锚点或 scrollIntoView 带动背景页面。
const getSectionScrollTop = (body, section) => Math.max(0, Math.min(
  body.scrollTop + section.getBoundingClientRect().top - body.getBoundingClientRect().top - 16,
  body.scrollHeight - body.clientHeight
))

const navigateToSection = async (index, { behavior = 'smooth' } = {}) => {
  if (!Number.isInteger(index) || index < 0 || index >= sections.length) return
  await nextTick()
  const body = modalBody.value
  const section = body?.querySelector(`#product-section-${index}`)
  if (!visible.value || !section) return

  finishSectionNavigation()
  activeSection.value = index
  // 平滑滚动经过其它区域时，导航保持在用户点击的目标；手动滚动可随时接管。
  navigationTarget = index
  navigationTimer = setTimeout(finishSectionNavigation, 1200)
  body.scrollTo({
    top: getSectionScrollTop(body, section),
    behavior: globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'instant' : behavior
  })
}

const syncActiveSection = () => {
  const body = modalBody.value
  if (!visible.value || !body || navigationTarget !== null) return

  const maxScrollTop = body.scrollHeight - body.clientHeight
  if (maxScrollTop <= 2 || body.scrollTop <= 2) {
    activeSection.value = 0
    return
  }
  // 最后一个区域可能不够高，无法滚到顶部；到底时仍正确选中最后一项。
  if (body.scrollTop >= maxScrollTop - 2) {
    activeSection.value = sections.length - 1
    return
  }
  const threshold = body.getBoundingClientRect().top + 32
  let index = 0
  body.querySelectorAll('[data-product-section]').forEach(section => {
    if (section.getBoundingClientRect().top <= threshold) {
      index = Number(section.dataset.productSection)
    }
  })
  activeSection.value = index
}

const resetSectionNavigation = async () => {
  finishSectionNavigation()
  activeSection.value = 0
  await nextTick()
  modalBody.value?.scrollTo({ top: 0, behavior: 'instant' })
  sectionNavigation.value?.scrollTo({ left: 0, behavior: 'instant' })
}

watch(activeSection, async index => {
  await nextTick()
  const navigation = sectionNavigation.value
  const link = navigation?.querySelector(`[data-section-link="${index}"]`)
  if (!link) return

  const bounds = navigation.getBoundingClientRect()
  const linkBounds = link.getBoundingClientRect()
  if (linkBounds.left < bounds.left) {
    navigation.scrollTo({ left: navigation.scrollLeft + linkBounds.left - bounds.left, behavior: 'instant' })
  } else if (linkBounds.right > bounds.right) {
    navigation.scrollTo({ left: navigation.scrollLeft + linkBounds.right - bounds.right, behavior: 'instant' })
  }
})

// 属性启停、组合生成和仓库分类展开都会改变高度，因此实时观察布局而不缓存 offset。
watch(modalBody, body => {
  finishSectionNavigation()
  sectionResizeObserver?.disconnect()
  sectionResizeObserver = null
  if (!body) return

  if (typeof ResizeObserver !== 'undefined') {
    sectionResizeObserver = new ResizeObserver(syncActiveSection)
    sectionResizeObserver.observe(body)
    body.querySelectorAll('[data-product-section]').forEach(section => sectionResizeObserver.observe(section))
  }
  syncActiveSection()
}, { flush: 'post' })

onBeforeUnmount(() => {
  finishSectionNavigation()
  sectionResizeObserver?.disconnect()
})

const showAlert = (message, type = 'warning') => {
  validationField.value = ''
  feedback.value = {
    message,
    type,
    title: type === 'success' ? '操作成功' : type === 'error' ? '操作失败' : '提示'
  }
}

const openBatchPriceDialog = (field, label) => {
  if (!['purchasePrice', 'wholesalePrice', 'retailPrice'].includes(field)) return
  batchPriceField.value = field
  batchPriceLabel.value = label
  batchPriceValue.value = ''
  batchPriceError.value = ''
  batchPriceDialogVisible.value = true
}

const closeBatchPriceDialog = () => {
  batchPriceDialogVisible.value = false
  batchPriceError.value = ''
}

const applyBatchPrice = () => {
  const text = String(batchPriceValue.value ?? '').trim()
  const value = Number(text)
  if (!text || !Number.isFinite(value) || value < 0) {
    batchPriceError.value = '请输入不小于 0 的有效数字'
    return
  }

  const combinations = selectedAttributeCombinations.value
  if (!combinations.length) {
    batchPriceError.value = '当前没有可填充的属性规格'
    return
  }

  combinations.forEach(combo => {
    combo[batchPriceField.value] = value
  })
  closeBatchPriceDialog()
}

const showValidationError = (message, sectionIndex, selector) => {
  navigateToSection(sectionIndex, { behavior: 'instant' })
  showAlert(message)
  validationField.value = selector
}
const dismissFeedback = async () => {
  feedback.value = null
  if (!validationField.value) return

  await nextTick()
  const body = modalBody.value
  const field = body?.querySelector(validationField.value)
  validationField.value = ''
  if (!field) return

  const fieldBounds = field.getBoundingClientRect()
  body.scrollTo({
    top: Math.max(0, body.scrollTop + fieldBounds.top - body.getBoundingClientRect().top - (body.clientHeight - fieldBounds.height) / 2),
    behavior: 'instant'
  })
  // 规格换算位于宽表格右侧，定位时也要避开左侧固定的属性列。
  const tableViewport = field.closest('.price-table-scroll')
  if (tableViewport) {
    const viewportBounds = tableViewport.getBoundingClientRect()
    const fixedColumnWidth = tableViewport.querySelector('tbody td:first-child')?.getBoundingClientRect().width || 0
    const left = viewportBounds.left + fixedColumnWidth + 8
    const right = viewportBounds.right - 8
    if (fieldBounds.left < left) {
      tableViewport.scrollLeft += fieldBounds.left - left
    } else if (fieldBounds.right > right) {
      tableViewport.scrollLeft += fieldBounds.right - right
    }
  }
  field.focus({ preventScroll: true })
}
const isEdit = ref(false)
const stores = ref([])
const allWarehouses = ref([]) // 所有仓库数据
const units = ref([]) // 单位列表
const packagingUnits = ref([]) // 包装单位列表
const attributesList = ref([]) // 属性列表（从数据库加载）
const attributesLoaded = ref(false)

const isRawMaterial = computed(() => (
  props.mode
    ? props.mode === 'raw-material'
    : route.name === 'admin-materials' || route.meta?.productType === 'raw-material'
))

const entityLabel = computed(() => isRawMaterial.value ? '原材料' : '商品')
const apiPrefix = computed(() => isRawMaterial.value ? '/raw-material-products' : '/products')
const conversionUnits = computed(() => [...units.value, ...packagingUnits.value])

const formData = reactive({
  code: '',
  name: '',
  specification: '',
  category: '',
  unitId: null,
  enableMultiUnit: false,
  notes: '',
  enabled: true,
  warehouse: '',
  storeIds: [],
  warehouseCategories: {}, // 格式: { 仓库ID: [分类ID数组] }
  unitConversions: [], // 单位换算关系: [{ fromUnitId: 1, value: 10 }] 表示 1个fromUnit = 10个baseUnit
  enableAttributes: false, // 是否启用属性
  attributes: [], // 选中的属性和选项
  attributeCombinations: []
})

const emit = defineEmits(['save', 'refresh'])

const requiredFieldsComplete = computed(() => Boolean(
  formData.storeIds.length && formData.warehouse && formData.category && formData.name.trim() && formData.unitId
))

// 根据选择的门店筛选仓库
const filteredWarehouses = computed(() => {
  if (!formData.storeIds || formData.storeIds.length === 0) {
    return []
  }

  // 筛选属于选中门店的仓库
  return allWarehouses.value.filter(warehouse =>
    formData.storeIds.includes(warehouse.storeId)
  )
})

// 根据选择的仓库获取分类列表
const filteredCategories = computed(() => {
  if (!formData.warehouse) {
    return []
  }

  // 找到选中的仓库
  const selectedWarehouse = allWarehouses.value.find(w => w.id === formData.warehouse)
  return selectedWarehouse?.categories || []
})

// 保留已有仓库数据映射，兼容表单中保存的仓库分类配置。
const warehouses = computed(() => filteredWarehouses.value)

// 已选中的属性
const selectedAttributes = computed(() => {
  return attributesList.value.filter(attr => attr.selected)
})

// 生成当前选中的属性组合名称
const selectedAttributeCombinationNames = computed(() => {
  const selected = selectedAttributes.value
  if (selected.length === 0) return []

  // 获取所有已选中的属性选项
  const selectedOptions = selected.map(attr => {
    return attr.options.filter(opt => opt.selected)
  })

  // 如果有任何属性没有选中选项，返回空
  if (selectedOptions.some(opts => opts.length === 0)) return []

  // 生成笛卡尔积组合
  return cartesianProduct(selectedOptions).map(combo => combo.map(opt => opt.name).join(' / '))
})

// 把当前组合物化到表单数据，确保价格、条码和换算编辑都能响应并保存。
watch(selectedAttributeCombinationNames, names => {
  const existing = Array.isArray(formData.attributeCombinations) ? formData.attributeCombinations : []
  const existingByName = new Map(existing.map(combo => [combo.name, combo]))
  const validIds = existing.map(combo => Number(combo?.id)).filter(id => Number.isInteger(id) && id > 0)
  let nextId = Math.max(0, ...validIds) + 1
  const usedIds = new Set()

  const current = [...existing]
  names.forEach(name => {
    const combo = existingByName.get(name)
    let id = Number(combo?.id)
    if (!Number.isInteger(id) || id <= 0 || usedIds.has(id)) {
      while (usedIds.has(nextId)) nextId += 1
      id = nextId
      nextId += 1
    }
    usedIds.add(id)

    if (combo) {
      combo.id = id
      if (!Array.isArray(combo.unitConversions)) combo.unitConversions = []
      return
    }

    const newCombo = {
      id,
      name,
      purchasePrice: '',
      wholesalePrice: '',
      retailPrice: '',
      barcode: '',
      enabled: true,
      unitConversions: [],
      unitConversionsEnabled: false,
      barcodeEnabled: false
    }
    current.push(newCombo)
    existingByName.set(name, newCombo)
  })
  if (current.length !== existing.length || existing.some(combo => !Number.isInteger(Number(combo?.id)) || Number(combo.id) <= 0)) {
    formData.attributeCombinations = current
  }
}, { immediate: true })

// 属性组合直接使用表单中的响应式对象，改动会保留在单据提交数据中。
const selectedAttributeCombinations = computed(() => {
  const byName = new Map(formData.attributeCombinations.map(combo => [combo.name, combo]))
  return selectedAttributeCombinationNames.value.map(name => byName.get(name)).filter(Boolean)
})

const findSelectedCombination = combinationId => selectedAttributeCombinations.value.find(
  combo => String(combo.id) === String(combinationId)
)

// 独立的单位换算和条码区域只保存属性组合 ID，实际编辑仍直接作用于同一份组合对象。
const variantUnitConversionRows = computed(() => variantUnitConversionCombinationIds.value.map(comboId => ({
  comboId,
  combo: findSelectedCombination(comboId)
})))
const variantBarcodeRows = computed(() => variantBarcodeCombinationIds.value.map(comboId => ({
  comboId,
  combo: findSelectedCombination(comboId)
})))

watch(selectedAttributeCombinations, combinations => {
  const availableIds = new Set(combinations.map(combo => String(combo.id)))
  const unitIds = variantUnitConversionCombinationIds.value.filter(
    id => id === '' || availableIds.has(String(id))
  )
  const barcodeIds = variantBarcodeCombinationIds.value.filter(
    id => id === '' || availableIds.has(String(id))
  )
  combinations.forEach(combo => {
    if (hasVariantUnitConversionConfig(combo) && !unitIds.some(id => String(id) === String(combo.id))) {
      unitIds.push(combo.id)
    }
    if (hasVariantBarcodeConfig(combo) && !barcodeIds.some(id => String(id) === String(combo.id))) {
      barcodeIds.push(combo.id)
    }
  })
  variantUnitConversionCombinationIds.value = unitIds
  variantBarcodeCombinationIds.value = barcodeIds
}, { flush: 'post' })

const restoreVariantSectionState = combinations => {
  const state = restoreProductVariantSettings(combinations)
  variantUnitConversionEnabled.value = state.unitConversionEnabled
  variantBarcodeEnabled.value = state.barcodeEnabled
  variantUnitConversionCombinationIds.value = state.unitCombinationIds
  variantBarcodeCombinationIds.value = state.barcodeCombinationIds
  formData.attributeCombinations = state.combinations
}

const setVariantUnitConversionEnabled = enabled => {
  variantUnitConversionEnabled.value = Boolean(enabled)
  if (!variantUnitConversionEnabled.value) {
    formData.attributeCombinations.forEach(combo => { combo.unitConversionsEnabled = false })
  } else {
    variantUnitConversionCombinationIds.value.forEach(comboId => {
      const combo = findSelectedCombination(comboId)
      if (combo) combo.unitConversionsEnabled = true
    })
  }
}

const setVariantBarcodeEnabled = enabled => {
  variantBarcodeEnabled.value = Boolean(enabled)
  if (!variantBarcodeEnabled.value) {
    formData.attributeCombinations.forEach(combo => { combo.barcodeEnabled = false })
  } else {
    variantBarcodeCombinationIds.value.forEach(comboId => {
      const combo = findSelectedCombination(comboId)
      if (combo) combo.barcodeEnabled = true
    })
  }
}

const isVariantUnitConversionUsed = (comboId, rowIndex) => variantUnitConversionCombinationIds.value.some(
  (id, index) => index !== rowIndex && String(id) === String(comboId)
)

const isVariantBarcodeUsed = (comboId, rowIndex) => variantBarcodeCombinationIds.value.some(
  (id, index) => index !== rowIndex && String(id) === String(comboId)
)

const addVariantUnitConversionRow = () => {
  if (!formData.enableAttributes || variantUnitConversionCombinationIds.value.length >= selectedAttributeCombinations.value.length) return
  setVariantUnitConversionEnabled(true)
  variantUnitConversionCombinationIds.value.push('')
}

const selectVariantUnitConversion = (rowIndex, combinationId) => {
  if (combinationId && isVariantUnitConversionUsed(combinationId, rowIndex)) {
    showAlert('同一个属性只能添加一次单位换算')
    return
  }
  const previousId = variantUnitConversionCombinationIds.value[rowIndex]
  if (String(previousId) !== String(combinationId || '')) {
    const previousCombo = findSelectedCombination(previousId)
    if (previousCombo) {
      previousCombo.unitConversions = []
      previousCombo.unitConversionsEnabled = false
      delete previousCombo.unitConversionsDraft
    }
  }
  variantUnitConversionCombinationIds.value[rowIndex] = combinationId ? Number(combinationId) : ''
  const combo = findSelectedCombination(combinationId)
  if (combo) {
    combo.unitConversionsEnabled = true
    if (combo.unitConversions.length === 0) addVariantUnitConversion(combo)
  }
}

const removeVariantUnitConversionRow = rowIndex => {
  const combo = findSelectedCombination(variantUnitConversionCombinationIds.value[rowIndex])
  if (combo) {
    combo.unitConversions = []
    combo.unitConversionsEnabled = false
    delete combo.unitConversionsDraft
  }
  variantUnitConversionCombinationIds.value.splice(rowIndex, 1)
}

const addVariantBarcodeRow = () => {
  if (!formData.enableAttributes || variantBarcodeCombinationIds.value.length >= selectedAttributeCombinations.value.length) return
  setVariantBarcodeEnabled(true)
  variantBarcodeCombinationIds.value.push('')
}

const selectVariantBarcode = (rowIndex, combinationId) => {
  if (combinationId && isVariantBarcodeUsed(combinationId, rowIndex)) {
    showAlert('同一个属性只能添加一次条码')
    return
  }
  const previousId = variantBarcodeCombinationIds.value[rowIndex]
  if (String(previousId) !== String(combinationId || '')) {
    const previousCombo = findSelectedCombination(previousId)
    if (previousCombo) {
      previousCombo.barcode = ''
      previousCombo.barcodeEnabled = false
      delete previousCombo.barcodeDraft
    }
  }
  variantBarcodeCombinationIds.value[rowIndex] = combinationId ? Number(combinationId) : ''
  const combo = findSelectedCombination(combinationId)
  if (combo) combo.barcodeEnabled = true
}

const removeVariantBarcodeRow = rowIndex => {
  const combo = findSelectedCombination(variantBarcodeCombinationIds.value[rowIndex])
  if (combo) {
    combo.barcode = ''
    combo.barcodeEnabled = false
    delete combo.barcodeDraft
  }
  variantBarcodeCombinationIds.value.splice(rowIndex, 1)
}

// 笛卡尔积辅助函数
const cartesianProduct = (arrays) => {
  if (arrays.length === 0) return []
  if (arrays.length === 1) return arrays[0].map(item => [item])

  const result = []
  const restProduct = cartesianProduct(arrays.slice(1))

  for (const item of arrays[0]) {
    for (const rest of restProduct) {
      result.push([item, ...rest])
    }
  }

  return result
}

// 监听门店选择变化，清空仓库选择
watch(() => formData.storeIds, (newStoreIds, oldStoreIds) => {
  if (JSON.stringify(newStoreIds) !== JSON.stringify(oldStoreIds)) {
    // 门店变化时，如果当前选择的仓库不在新的筛选结果中，则清空
    const filteredIds = filteredWarehouses.value.map(w => w.id)
    if (formData.warehouse && !filteredIds.includes(formData.warehouse)) {
      formData.warehouse = ''
      formData.category = ''
    }
    // 仅在新增模式下，如果仓库为空且有可选仓库，自动选择第一个
    if (!isEdit.value && !formData.warehouse && filteredWarehouses.value.length > 0) {
      formData.warehouse = filteredWarehouses.value[0].id
    }
  }
})

// 监听仓库选择变化，清空分类选择
watch(() => formData.warehouse, (newWarehouse, oldWarehouse) => {
  if (newWarehouse !== oldWarehouse && oldWarehouse !== undefined) {
    // 仅在用户主动切换仓库时才清空分类
    const newCategories = filteredCategories.value.map(c => c.id)
    // 如果当前分类不在新仓库的分类列表中，才清空
    if (formData.category && !newCategories.includes(formData.category)) {
      formData.category = ''
      // 仅在新增模式下，如果分类为空且有可选分类，自动选择第一个
      if (!isEdit.value && filteredCategories.value.length > 0) {
        formData.category = filteredCategories.value[0].id
      }
    }
  }
})

// 加载门店数据
const loadStores = async () => {
  try {
    const response = await request({
      url: '/stores',
      method: 'GET'
    })
    if (response && Array.isArray(response)) {
      stores.value = response.filter(s => s.status === 'active')
    }
  } catch (error) {
    console.error('加载门店失败:', error)
  }
}

// 加载仓库数据
const loadWarehouses = async () => {
  try {
    const response = await request({
      url: '/warehouses',
      method: 'GET'
    })
    if (response && Array.isArray(response)) {
      allWarehouses.value = response
    }
  } catch (error) {
    console.error('加载仓库失败:', error)
  }
}

// 加载单位数据
const loadUnits = async () => {
  try {
    const [measurementResponse, packagingResponse] = await Promise.all([
      request({ url: '/products/units/measurements', method: 'GET' }),
      request({ url: '/products/units/packagings', method: 'GET' })
    ])
    if (Array.isArray(measurementResponse)) units.value = measurementResponse
    if (Array.isArray(packagingResponse)) packagingUnits.value = packagingResponse
  } catch (error) {
    console.error('加载单位失败:', error)
  }
}

// 加载属性数据
const loadAttributes = async () => {
  try {
    const response = await request({
      url: '/products/attributes',
      method: 'GET'
    })
    if (response && Array.isArray(response)) {
      const previous = new Map(attributesList.value.map(attr => [String(attr.id), attr]))
      const restoreSavedCombinations = !attributesLoaded.value
      attributesList.value = response.map(attr => ({
        ...attr,
        selected: previous.get(String(attr.id))?.selected || false,
        options: attr.options.map(opt => ({
          ...opt,
          selected: previous.get(String(attr.id))?.options.some(option => String(option.id) === String(opt.id) && option.selected) || false
        }))
      }))
      attributesLoaded.value = true
      if (restoreSavedCombinations) {
        restoreAttributeSelections(formData.attributeCombinations)
      }
    }
  } catch (error) {
    console.error('加载属性失败:', error)
  }
}

// 新增单位
const handleAddUnit = async (unitType = 'measurement') => {
  const unitName = prompt('请输入新单位名称：')
  if (!unitName || !unitName.trim()) return

  try {
    const response = await request({
      url: '/products/units',
      method: 'POST',
      data: { name: unitName.trim(), type: unitType }
    })
    if (response.success) {
      showAlert('单位添加成功', 'success')
      await loadUnits()
    }
  } catch (error) {
    showAlert('添加单位失败：' + (error.response?.data?.message || error.message), 'error')
  }
}

// 获取单位名称
const getUnitName = (unitId) => {
  const unit = conversionUnits.value.find(u => String(u.id) === String(unitId))
  return unit ? unit.name : ''
}

// 添加单位换算
const addUnitConversion = () => {
  if (!formData.unitId) {
    showAlert('请先选择基础单位')
    return
  }
  formData.unitConversions.push({
    fromUnitId: null,
    value: ''
  })
}

// 删除单位换算
const removeUnitConversion = (index) => {
  formData.unitConversions.splice(index, 1)
}

const addVariantUnitConversion = (combo) => {
  if (!Array.isArray(combo.unitConversions)) combo.unitConversions = []
  combo.unitConversions.push({ fromUnitId: null, value: '' })
}

const removeVariantUnitConversion = (combo, index) => {
  combo.unitConversions?.splice(index, 1)
}

// 清空所有属性选择
const clearAllAttributes = () => {
  attributesList.value.forEach(attr => {
    attr.selected = false
    attr.options.forEach(opt => {
      opt.selected = false
    })
  })
}

// 清空选中的属性选项
const clearSelectedOptions = () => {
  attributesList.value.forEach(attr => {
    attr.options.forEach(opt => {
      opt.selected = false
    })
  })
}

// 双击编辑属性选项
const editAttributeOption = async (attr, option) => {
  const newName = prompt('修改选项名称：', option.name)
  if (!newName || !newName.trim() || newName === option.name) return

  try {
    // 更新选项列表
    const updatedOptions = attr.options.map(opt =>
      opt.id === option.id ? { ...opt, name: newName.trim() } : opt
    )

    const response = await request({
      url: `/products/attributes/${attr.id}`,
      method: 'PUT',
      data: { options: updatedOptions }
    })
    if (response.success) {
      option.name = newName.trim()
    }
  } catch (error) {
    showAlert('修改失败：' + (error.response?.data?.message || error.message), 'error')
  }
}

// 删除属性选项
const deleteAttributeOption = async (attrId, optionId) => {
  if (!confirm('确定要删除这个选项吗？')) return

  try {
    const response = await request({
      url: `/products/attributes/${attrId}/options/${optionId}`,
      method: 'DELETE'
    })
    if (response.success) {
      await loadAttributes()
    }
  } catch (error) {
    showAlert('删除失败：' + (error.response?.data?.message || error.message), 'error')
  }
}

// 双击编辑属性名称
const editAttributeName = async (attr) => {
  const newName = prompt('修改属性名称：', attr.name)
  if (!newName || !newName.trim() || newName === attr.name) return

  try {
    const response = await request({
      url: `/products/attributes/${attr.id}`,
      method: 'PUT',
      data: { name: newName.trim() }
    })
    if (response.success) {
      attr.name = newName.trim()
    }
  } catch (error) {
    showAlert('修改失败：' + (error.response?.data?.message || error.message), 'error')
  }
}

// 删除属性（通过ID）
const deleteAttributeById = async (attrId) => {
  const attr = attributesList.value.find(a => a.id === attrId)
  if (!attr) return

  if (!confirm(`确定要删除属性"${attr.name}"吗？`)) return

  try {
    const response = await request({
      url: `/products/attributes/${attrId}`,
      method: 'DELETE'
    })
    if (response.success) {
      await loadAttributes()
    }
  } catch (error) {
    showAlert('删除失败：' + (error.response?.data?.message || error.message), 'error')
  }
}

// 刷新属性（重新加载）
const deleteAttribute = async () => {
  if (confirm('确定要刷新属性列表吗？这将重新加载所有属性数据。')) {
    await loadAttributes()
  }
}

// 新增属性选项
const addAttributeOption = async (attr) => {
  if (!attr || !selectedAttributes.value.some(item => String(item.id) === String(attr.id))) {
    showAlert('请先选择一个属性')
    return
  }
  const optionName = prompt(`为"${attr.name}"添加新选项：`)
  if (!optionName || !optionName.trim()) return

  try {
    const response = await request({
      url: `/products/attributes/${attr.id}/options`,
      method: 'POST',
      data: { name: optionName.trim() }
    })
    if (response.success) {
      showAlert('选项添加成功', 'success')
      await loadAttributes()
    }
  } catch (error) {
    showAlert('添加选项失败：' + (error.response?.data?.message || error.message), 'error')
  }
}

// 新增属性
const addNewAttribute = async () => {
  const attrName = prompt('请输入新属性名称：')
  if (!attrName || !attrName.trim()) return

  try {
    const response = await request({
      url: '/products/attributes',
      method: 'POST',
      data: { name: attrName.trim() }
    })
    if (response.success) {
      showAlert('属性添加成功', 'success')
      await loadAttributes()
    }
  } catch (error) {
    showAlert('添加属性失败：' + (error.response?.data?.message || error.message), 'error')
  }
}

onMounted(() => {
  loadStores()
  loadWarehouses()
  loadUnits()
  loadAttributes()
})

// 打开弹窗
const open = (product = null) => {
  feedback.value = null
  validationField.value = ''
  visible.value = true
  resetSectionNavigation()
  resetForm()

  if (product) {
    // 判断是编辑还是复制：有ID则为编辑，无ID则为复制（新增）
    isEdit.value = !!product.id

    // 填充表单数据
    formData.id = product.id || null
    formData.code = product.code || ''
    formData.name = product.name || ''
    formData.specification = product.specification || ''
    formData.notes = product.notes || ''
    formData.enabled = product.enabled !== false
    formData.storeIds = [...(product.storeIds || [])]
    formData.warehouseCategories = JSON.parse(JSON.stringify(product.warehouseCategories || {}))
    formData.unitConversions = JSON.parse(JSON.stringify(product.unitConversions || []))
    formData.enableAttributes = product.enableAttributes || false
    formData.unitId = product.unitId || null
    formData.enableMultiUnit = Boolean(product.enableMultiUnit)
    formData.attributeCombinations = JSON.parse(JSON.stringify(product.attributeCombinations || []))
    restoreVariantSectionState(formData.attributeCombinations)
    if (attributesLoaded.value) {
      restoreAttributeSelections(formData.attributeCombinations)
    }

    // 延迟设置仓库和分类，等待数据加载完成
    setTimeout(() => {
      formData.warehouse = product.warehouse || product.warehouseId || ''
      // 再延迟设置分类，确保仓库已设置
      setTimeout(() => {
        formData.category = product.category || product.categoryId || ''

      }, 50)
    }, 50)
  } else {
    isEdit.value = false
    resetForm()
  }
}

// 恢复属性选择状态
const restoreAttributeSelections = (combinations) => {
  if (!combinations || combinations.length === 0) return

  // 从属性组合中提取所有使用的属性和选项
  const usedAttributes = new Set()
  const usedOptions = new Set()

  combinations.forEach(combo => {
    // 属性组合名称格式：颜色 / 尺寸
    const parts = combo.name.split(' / ')
    parts.forEach(part => {
      usedOptions.add(part.trim())
    })
  })

  // 遍历属性列表，标记选中状态
  attributesList.value.forEach(attr => {
    let hasSelectedOption = false

    attr.options.forEach(option => {
      if (usedOptions.has(option.name)) {
        option.selected = true
        hasSelectedOption = true
      }
    })

    // 如果该属性有选中的选项，则选中该属性
    if (hasSelectedOption) {
      attr.selected = true
    }
  })
}

// 关闭弹窗
const handleClose = () => {
  finishSectionNavigation()
  visible.value = false
  // 清除属性选择状态
  clearAttributeSelections()
}

// 点击遮罩层关闭
const handleOverlayClick = () => {
  handleClose()
}

// 重置表单
const resetForm = () => {
  Object.assign(formData, {
    id: null,
    code: '',
    name: '',
    specification: '',
    category: '',
    unit: '',
    unitId: null,
    enableMultiUnit: false,
    notes: '',
    enabled: true,
    warehouse: '',
    storeIds: [],
    warehouseCategories: {},
    unitConversions: [],
    enableAttributes: false,
    attributeCombinations: []
  })
  variantUnitConversionEnabled.value = false
  variantBarcodeEnabled.value = false
  variantUnitConversionCombinationIds.value = []
  variantBarcodeCombinationIds.value = []
  priceListCollapsed.value = false
  closeBatchPriceDialog()
  // 清除属性选择状态
  clearAttributeSelections()
}

// 清除所有属性选择状态
const clearAttributeSelections = () => {
  attributesList.value.forEach(attr => {
    attr.selected = false
    attr.options.forEach(opt => {
      opt.selected = false
    })
  })
}

// 新增分类
const handleNewCategory = () => {
  console.log('新增分类')
}

// 处理仓库选择
const handleWarehouseChange = (warehouseId, checked) => {
  if (checked) {
    // 选中仓库时，初始化为空数组
    if (!formData.warehouseCategories[warehouseId]) {
      formData.warehouseCategories[warehouseId] = []
    }
  } else {
    // 取消选中时，删除该仓库的分类数据
    delete formData.warehouseCategories[warehouseId]
  }
}

// 判断仓库是否被选中
const isWarehouseSelected = (warehouseId) => {
  return warehouseId in formData.warehouseCategories
}

// 新增仓库
const handleAddWarehouse = () => {
  const name = prompt('请输入仓库名称:')
  if (!name || !name.trim()) return

  const newId = Math.max(...warehouses.value.map(w => w.id), 0) + 1
  warehouses.value.push({
    id: newId,
    name: name.trim(),
    categories: []
  })
}

// 修改仓库
const handleEditWarehouse = (warehouse) => {
  const newName = prompt('请输入新的仓库名称:', warehouse.name)
  if (!newName || !newName.trim()) return

  warehouse.name = newName.trim()
}

// 删除仓库
const handleDeleteWarehouse = (warehouseId) => {
  if (!confirm('确定要删除该仓库吗？删除后将无法恢复。')) return

  const index = warehouses.value.findIndex(w => w.id === warehouseId)
  if (index > -1) {
    warehouses.value.splice(index, 1)
    // 同时删除该仓库的选择数据
    delete formData.warehouseCategories[warehouseId]
  }
}

// 新增分类
const handleAddCategory = (warehouseId) => {
  const name = prompt('请输入分类名称:')
  if (!name || !name.trim()) return

  const warehouse = warehouses.value.find(w => w.id === warehouseId)
  if (!warehouse) return

  const newId = Math.max(...warehouse.categories.map(c => c.id), warehouseId * 100) + 1
  warehouse.categories.push({
    id: newId,
    name: name.trim()
  })
}

// 修改分类
const handleEditCategory = (warehouseId, category) => {
  const newName = prompt('请输入新的分类名称:', category.name)
  if (!newName || !newName.trim()) return

  category.name = newName.trim()
}

// 删除分类
const handleDeleteCategory = (warehouseId, categoryId) => {
  if (!confirm('确定要删除该分类吗？')) return

  const warehouse = warehouses.value.find(w => w.id === warehouseId)
  if (!warehouse) return

  const index = warehouse.categories.findIndex(c => c.id === categoryId)
  if (index > -1) {
    warehouse.categories.splice(index, 1)
    // 如果该分类被选中，从选择中移除
    if (formData.warehouseCategories[warehouseId]) {
      const catIndex = formData.warehouseCategories[warehouseId].indexOf(categoryId)
      if (catIndex > -1) {
        formData.warehouseCategories[warehouseId].splice(catIndex, 1)
      }
    }
  }
}

const validateUnitConversions = () => {
  if (formData.enableAttributes && !attributesLoaded.value) {
    showValidationError('属性数据尚未加载完成，请稍后保存', 1, '#enableAttr')
    return false
  }
  if (formData.enableAttributes && selectedAttributeCombinations.value.length === 0) {
    showValidationError('请至少选择一个属性及属性选项', 1, '.attribute-editor input[type="checkbox"], .attribute-name-list .attribute-action-tag')
    return false
  }
  if (formData.enableAttributes && variantUnitConversionEnabled.value) {
    const emptyRowIndex = variantUnitConversionRows.value.findIndex(row => !row.combo)
    if (emptyRowIndex >= 0) {
      showValidationError('请选择单位换算对应的属性', 3, `.variant-conversions-table [data-variant-row-index="${emptyRowIndex}"] select`)
      return false
    }
    const missingConversionIndex = variantUnitConversionRows.value.findIndex(row => row.combo.unitConversions.length === 0)
    if (missingConversionIndex >= 0) {
      showValidationError('请添加单位换算关系，或删除该属性行', 3, `.variant-conversions-table [data-variant-row-index="${missingConversionIndex}"] .variant-conversion-add`)
      return false
    }
  }
  if (formData.enableAttributes && variantBarcodeEnabled.value) {
    const emptyRowIndex = variantBarcodeRows.value.findIndex(row => !row.combo)
    if (emptyRowIndex >= 0) {
      showValidationError('请选择条码对应的属性', 4, `.variant-barcodes-table [data-variant-row-index="${emptyRowIndex}"] select`)
      return false
    }
    const missingBarcodeIndex = variantBarcodeRows.value.findIndex(row => !String(row.combo.barcode || '').trim())
    if (missingBarcodeIndex >= 0) {
      showValidationError('请输入条码，或删除该属性行', 4, `.variant-barcodes-table [data-variant-row-index="${missingBarcodeIndex}"] input`)
      return false
    }
  }
  const groups = [{ name: '商品默认换算', rows: formData.unitConversions, sectionIndex: 0, selector: '.conversion-list' }]
  if (formData.enableAttributes && variantUnitConversionEnabled.value) {
    variantUnitConversionRows.value.forEach((row, rowIndex) => {
      const combo = row.combo
      if (!combo) return
      groups.push({
        name: `规格“${combo.name}”`,
        rows: combo.unitConversions || [],
        sectionIndex: 3,
        selector: `.variant-conversions-table [data-variant-row-index="${rowIndex}"]`
      })
    })
  }
  for (const group of groups) {
    const usedUnits = new Set()
    for (const [index, conversion] of group.rows.entries()) {
      const rowSelector = `${group.selector} [data-conversion-index="${index}"]`
      const unitId = Number(conversion.fromUnitId)
      const value = Number(conversion.value)
      if (!conversionUnits.value.some(unit => Number(unit.id) === unitId)) {
        showValidationError(`${group.name}：请选择换算单位`, group.sectionIndex, `${rowSelector} select`)
        return false
      }
      if (unitId === Number(formData.unitId)) {
        showValidationError(`${group.name}：换算单位不能与基本单位相同`, group.sectionIndex, `${rowSelector} select`)
        return false
      }
      if (!Number.isFinite(value) || value <= 0) {
        showValidationError(`${group.name}：换算数量必须大于 0`, group.sectionIndex, `${rowSelector} input[type="number"]`)
        return false
      }
      if (usedUnits.has(unitId)) {
        showValidationError(`${group.name}：同一单位只能设置一次换算`, group.sectionIndex, `${rowSelector} select`)
        return false
      }
      usedUnits.add(unitId)
    }
  }
  return true
}

const validateForm = () => {
  if (!formData.storeIds || formData.storeIds.length === 0) {
    showValidationError('请至少选择一个门店', 0, '.store-field input')
    return false
  }

  if (!formData.warehouse) {
    showValidationError('请选择仓库', 0, '#product-warehouse')
    return false
  }

  if (!formData.category) {
    showValidationError('请选择分类', 0, '#product-category')
    return false
  }

  if (!formData.name.trim()) {
    showValidationError(`请输入${entityLabel.value}名称`, 0, '#product-name')
    return false
  }

  if (!formData.unitId) {
    showValidationError('请选择单位', 0, '.unit-options button')
    return false
  }

  return validateUnitConversions()
}

const getAttributeCombinationsForSubmit = () => {
  const source = formData.enableAttributes
    ? selectedAttributeCombinations.value
    : formData.attributeCombinations
  return serializeProductVariantSettings(source, {
    unitConversionEnabled: variantUnitConversionEnabled.value,
    barcodeEnabled: variantBarcodeEnabled.value,
    unitCombinationIds: variantUnitConversionCombinationIds.value,
    barcodeCombinationIds: variantBarcodeCombinationIds.value
  })
}

// 保存
const handleSave = async () => {
  if (!validateForm()) return

  try {
    // 准备提交数据
    const submitData = {
      storeIds: formData.storeIds,
      warehouseId: formData.warehouse,
      categoryId: formData.category,  // 修改：保存仓库分类ID
      name: formData.name,
      code: formData.code,
      specification: formData.specification,
      notes: formData.notes,
      unitId: formData.unitId,
      enableMultiUnit: formData.enableMultiUnit,
      warehouseCategories: formData.warehouseCategories,
      unitConversions: formData.unitConversions,
      enableAttributes: formData.enableAttributes,
      attributeCombinations: getAttributeCombinationsForSubmit(),
      enabled: formData.enabled
    }

    // 调用API保存
    const url = isEdit.value
      ? `${apiPrefix.value}/${formData.id}`
      : apiPrefix.value
    const method = isEdit.value ? 'PUT' : 'POST'

    const response = await request({
      url,
      method,
      data: submitData
    })

    if (response.success) {
      showAlert(isEdit.value ? '更新成功' : '添加成功', 'success')
      emit('save', response.product || response.rawMaterialProduct)
      handleClose()
    }
  } catch (error) {
    showAlert('保存失败：' + (error.response?.data?.message || error.message), 'error')
  }
}

// 保存并继续新增
const handleSaveAndContinue = async () => {
  if (!validateForm()) return

  try {
    // 准备提交数据
    const submitData = {
      storeIds: formData.storeIds,
      warehouseId: formData.warehouse,
      categoryId: formData.category,  // 修改：保存仓库分类ID
      name: formData.name,
      code: formData.code,
      specification: formData.specification,
      notes: formData.notes,
      unitId: formData.unitId,
      enableMultiUnit: formData.enableMultiUnit,
      warehouseCategories: formData.warehouseCategories,
      unitConversions: formData.unitConversions,
      enableAttributes: formData.enableAttributes,
      attributeCombinations: getAttributeCombinationsForSubmit(),
      enabled: formData.enabled
    }

    // 调用API保存
    const response = await request({
      url: apiPrefix.value,
      method: 'POST',
      data: submitData
    })

    if (response.success) {
      showAlert('添加成功', 'success')
      emit('save', response.product || response.rawMaterialProduct)
      resetForm()
      isEdit.value = false
      await resetSectionNavigation()
    }
  } catch (error) {
    showAlert('保存失败：' + (error.response?.data?.message || error.message), 'error')
  }
}

defineExpose({
  open
})
</script>

<style scoped>
.modal-overlay {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  background: rgba(25, 37, 56, 0.38);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
}

.modal-container {
  --product-accent: #2aab8f;
  --product-accent-dark: #147c69;
  --product-mint: #e5f7f1;
  --product-border: #e1e8f3;
  --product-muted: #7183a2;
  width: min(1180px, calc(100vw - 48px));
  height: min(960px, calc(100dvh - 48px));
  max-height: calc(100dvh - 48px);
  background: #f4f6f9;
  border-radius: 20px;
  box-shadow: 0 24px 80px rgba(23, 38, 58, 0.24);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  color: #24324a;
  font-size: 14px;
  text-align: left;
}

.modal-container,
.modal-container :deep(*) {
  box-sizing: border-box;
}

.modal-container button,
.modal-container input,
.modal-container select {
  font-family: inherit;
}

.modal-container button:focus-visible,
.modal-container input:focus-visible,
.modal-container select:focus-visible {
  outline: 2px solid var(--product-accent);
  outline-offset: 3px;
}

/* 头部 */
.modal-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px;
  flex-shrink: 0;
}

.modal-heading {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.modal-title {
  font-size: 18px;
  font-weight: 650;
  color: #172033;
  margin: 0;
}

.product-code {
  max-width: 200px;
  padding: 3px 11px;
  border: 1px solid #b9e8db;
  border-radius: 999px;
  background: var(--product-mint);
  color: #177a66;
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.btn-close {
  color: var(--product-muted);
  background: none;
  border: none;
  cursor: pointer;
  padding: 0;
  width: 32px;
  height: 32px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  transition: background 0.2s, color 0.2s;
}

.btn-close:hover {
  background: #f3f4f6;
  color: #1f2937;
}

/* 固定分区导航，表单滚动时始终可见 */
.modal-navigation {
  display: flex;
  align-self: flex-start;
  flex-shrink: 0;
  max-width: calc(100% - 32px);
  gap: 4px;
  margin: 0 16px 16px;
  padding: 4px;
  border: 1px solid #e6ebf3;
  border-radius: 24px;
  background: #edf2f7;
  overflow-x: auto;
  scrollbar-width: thin;
}

.section-link {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  flex: 0 0 auto;
  padding: 8px 16px;
  text-align: center;
  font-size: 14px;
  line-height: 18px;
  color: var(--product-muted);
  cursor: pointer;
  border: none;
  border-radius: 18px;
  background: transparent;
  white-space: nowrap;
  transition: background 0.2s, color 0.2s, box-shadow 0.2s;
}

.section-link:hover {
  color: var(--product-accent-dark);
  background: rgba(255, 255, 255, 0.6);
}

.section-link.active {
  color: #202c43;
  font-weight: 500;
  background: white;
  box-shadow: 0 2px 5px rgba(43, 63, 92, 0.08);
}

.section-count {
  padding: 0 5px;
  border-radius: 5px;
  background: var(--product-mint);
  color: var(--product-accent-dark);
  font-size: 11px;
  line-height: 18px;
}

/* 内容区 */
.modal-body {
  flex: 1;
  min-height: 0;
  padding: 20px 16px;
  border-top: 1px solid #e5ebf3;
  overflow-y: auto;
  overflow-anchor: none;
  scroll-padding-block: 16px;
  scrollbar-width: thin;
  scrollbar-color: #d2dbe7 transparent;
  overscroll-behavior: contain;
}

.form-section {
  display: flex;
  flex-direction: column;
  gap: 18px;
  scroll-margin-top: 16px;
}

.form-section + .form-section {
  margin-top: 18px;
}

.form-section-title {
  margin: 0 0 16px;
  color: #24324a;
  font-size: 15px;
  font-weight: 600;
  line-height: 22px;
}

.card-section-heading > .form-section-title {
  margin: 0;
}

.form-card {
  min-width: 0;
  padding: 20px;
  border: 1px solid rgba(36, 52, 77, 0.06);
  border-radius: 18px;
  background: white;
  box-shadow: 0 2px 6px rgba(28, 45, 71, 0.035);
}

.store-status-row,
.store-field,
.status-field {
  display: flex;
  align-items: center;
  gap: 12px;
}

.store-status-row {
  justify-content: space-between;
  padding-bottom: 16px;
  border-bottom: 1px dashed var(--product-border);
}

.store-field {
  min-width: 0;
}

.field-label {
  flex-shrink: 0;
  font-size: 13px;
  line-height: 20px;
  color: var(--product-muted);
}

.status-field {
  flex-shrink: 0;
  gap: 10px;
}

.product-status-switch {
  position: relative;
  width: 44px;
  height: 24px;
  padding: 0;
  border: none;
  border-radius: 24px;
  background: #cbd5e1;
  cursor: pointer;
  transition: background 0.2s;
}

.enabled .product-status-switch {
  background: var(--product-accent);
}

.product-status-switch span {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: white;
  transition: transform 0.2s;
}

.enabled .product-status-switch span {
  transform: translateX(20px);
}

.status-badge,
.base-unit-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12px;
  line-height: 16px;
  white-space: nowrap;
}

.status-badge {
  background: #edf1f6;
  color: var(--product-muted);
}

.status-badge::before,
.base-unit-badge::before,
.form-completion::before {
  content: '';
  width: 6px;
  height: 6px;
  flex-shrink: 0;
  border-radius: 50%;
  background: currentColor;
}

.status-field.enabled .status-badge {
  background: #d5f0e6;
  color: #199a7e;
}

.basic-fields {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-top: 16px;
}

.form-row {
  display: flex;
  gap: 20px;
}

.form-group {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  min-width: 0;
}

.form-group.half {
  flex: 1 1 0;
}

.form-group.full {
  flex: 1;
  width: 100%;
}

.form-group > label {
  font-size: 13px;
  line-height: 18px;
  color: var(--product-muted);
  text-align: left;
}

.required::before {
  content: '*';
  color: #fa6c85;
  margin-right: 2px;
}

.form-input,
.form-select,
.form-textarea {
  width: 100%;
  min-width: 0;
  height: 40px;
  padding: 8px 14px;
  border: 1px solid var(--product-border);
  border-radius: 11px;
  background: #f6f8fb;
  color: #24324a;
  font-size: 14px;
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s;
  font-family: inherit;
}

.form-input:focus,
.form-select:focus,
.form-textarea:focus {
  border-color: var(--product-accent);
  box-shadow: 0 0 0 3px rgba(42, 171, 143, 0.09);
}

.form-input::placeholder,
.form-textarea::placeholder {
  color: #9aa8bb;
}

.form-select {
  appearance: none;
  padding-right: 34px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='%238596af' stroke-width='1.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m7 10 5 5 5-5'/%3E%3C/svg%3E");
  background-position: right 12px center;
  background-repeat: no-repeat;
  cursor: pointer;
}

.form-select:disabled {
  color: #9aa8bb;
  cursor: not-allowed;
  opacity: 0.7;
}

.form-textarea {
  resize: vertical;
  min-height: 80px;
}

/* 复选框组 */
.checkbox-group {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.checkbox-item {
  display: flex;
  position: relative;
  align-items: center;
  gap: 6px;
  padding: 7px 12px;
  min-height: 32px;
  border: 1px solid var(--product-border);
  border-radius: 999px;
  background: #f7f9fc;
  cursor: pointer;
  font-size: 13px;
  color: #50617f;
  user-select: none;
  transition: background 0.2s, border-color 0.2s;
}

.checkbox-item input[type="checkbox"] {
  width: 16px;
  height: 16px;
  cursor: pointer;
  appearance: none;
  margin: 0;
  border: 1px solid #c8d5e6;
  border-radius: 50%;
  background: white;
  display: grid;
  place-content: center;
}

.checkbox-item input:checked {
  background: var(--product-accent);
  border-color: var(--product-accent);
}

.checkbox-item input:checked::after {
  content: '';
  width: 7px;
  height: 4px;
  border-left: 1.5px solid white;
  border-bottom: 1.5px solid white;
  transform: translateY(-1px) rotate(-45deg);
}

.checkbox-item.selected {
  border-color: #62ccb1;
  background: #d9f2e9;
  color: #147c69;
}

.checkbox-label {
  cursor: pointer;
}

.checkbox-item:hover .checkbox-label {
  color: var(--product-accent-dark);
}

.input-with-link {
  flex: 1;
  display: flex;
  gap: 8px;
  align-items: center;
}

.link-new {
  color: #10b981;
  text-decoration: none;
  font-size: 14px;
  white-space: nowrap;
  cursor: pointer;
}

.link-new:hover {
  text-decoration: underline;
}

.unit-group {
  flex: 1;
  display: flex;
  gap: 12px;
  align-items: center;
}

.checkbox-inline {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  color: #6b7280;
  cursor: pointer;
  white-space: nowrap;
}

.checkbox-inline input[type="checkbox"] {
  cursor: pointer;
  accent-color: #10b981;
}

.empty-tip {
  text-align: center;
  color: #9ca3af;
  padding: 40px 0;
  font-size: 14px;
}

/* 仓库分类设置 */
.warehouse-section {
  padding: 16px 0;
}

.section-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 20px;
}

.section-title {
  font-size: 16px;
  font-weight: 600;
  color: #1f2937;
  margin: 0 0 8px 0;
}

.section-desc {
  font-size: 13px;
  color: #6b7280;
  margin: 0;
}

.btn-add-warehouse {
  padding: 8px 16px;
  background: #10b981;
  color: white;
  border: none;
  border-radius: 6px;
  font-size: 14px;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
  transition: all 0.3s;
  font-weight: 500;
}

.btn-add-warehouse:hover {
  background: #059669;
  transform: translateY(-1px);
  box-shadow: 0 4px 8px rgba(16, 185, 129, 0.3);
}

.btn-add-warehouse span {
  font-size: 18px;
}

.warehouse-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.warehouse-item {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 16px;
  background: #f9fafb;
  transition: all 0.3s;
}

.warehouse-item:hover {
  border-color: #10b981;
  box-shadow: 0 2px 8px rgba(16, 185, 129, 0.1);
}

.warehouse-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
}

.warehouse-checkbox {
  display: flex;
  align-items: center;
  gap: 10px;
  cursor: pointer;
  user-select: none;
}

.warehouse-checkbox input[type="checkbox"] {
  width: 18px;
  height: 18px;
  cursor: pointer;
  accent-color: #10b981;
}

.warehouse-name {
  font-size: 15px;
  font-weight: 600;
  color: #374151;
}

.warehouse-actions {
  display: flex;
  gap: 8px;
}

.btn-icon {
  padding: 6px 10px;
  background: white;
  border: 1px solid #d1d5db;
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.2s;
  font-size: 14px;
}

.btn-icon:hover {
  background: #f3f4f6;
  border-color: #9ca3af;
  transform: scale(1.05);
}

.btn-icon.btn-danger:hover {
  background: #fee2e2;
  border-color: #ef4444;
}

.category-section {
  padding: 12px;
  background: white;
  border-radius: 6px;
  border: 1px solid #e5e7eb;
}

.category-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  padding-bottom: 8px;
  border-bottom: 1px solid #e5e7eb;
}

.category-title {
  font-size: 13px;
  font-weight: 600;
  color: #6b7280;
}

.btn-add-category {
  padding: 4px 12px;
  background: #3b82f6;
  color: white;
  border: none;
  border-radius: 4px;
  font-size: 13px;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 4px;
  transition: all 0.2s;
}

.btn-add-category:hover {
  background: #2563eb;
}

.category-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 8px;
}

.category-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 12px;
  border-radius: 4px;
  border: 1px solid #e5e7eb;
  transition: all 0.2s;
  background: #f9fafb;
}

.category-item:hover {
  background: #f3f4f6;
  border-color: #10b981;
}

.category-checkbox {
  display: flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  user-select: none;
  flex: 1;
}

.category-checkbox input[type="checkbox"] {
  width: 16px;
  height: 16px;
  cursor: pointer;
  accent-color: #10b981;
}

.category-label {
  font-size: 14px;
  color: #374151;
}

.category-actions {
  display: flex;
  gap: 4px;
  margin-left: 8px;
}

.btn-icon-sm {
  padding: 2px 6px;
  background: transparent;
  border: none;
  cursor: pointer;
  font-size: 14px;
  color: #6b7280;
  border-radius: 3px;
  transition: all 0.2s;
}

.btn-icon-sm:hover {
  background: #e5e7eb;
  color: #374151;
}

.btn-icon-sm.btn-danger {
  font-size: 18px;
  font-weight: bold;
}

.btn-icon-sm.btn-danger:hover {
  background: #fee2e2;
  color: #ef4444;
}

/* 底部 */
.modal-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
  gap: 16px;
  padding: 16px;
  border-top: 1px solid #e5ebf3;
  background: #f4f6f9;
}

.form-completion {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--product-muted);
  font-size: 13px;
  line-height: 20px;
}

.form-completion.complete::before {
  background: var(--product-accent);
}

.footer-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.btn-cancel,
.btn-save,
.btn-save-continue {
  min-height: 36px;
  padding: 8px 20px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: 14px;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.2s, border-color 0.2s;
}

.btn-cancel {
  background: white;
  color: #52627f;
  border-color: var(--product-border);
}

.btn-cancel:hover {
  background: #f3f4f6;
  border-color: #c6d2e3;
}

.btn-save {
  min-width: 74px;
  background: var(--product-accent);
  color: white;
  box-shadow: 0 3px 8px rgba(42, 171, 143, 0.2);
}

.btn-save:hover {
  background: #239a80;
}

.btn-save-continue {
  border-color: #b8e9db;
  background: var(--product-mint);
  color: #229d82;
}

.btn-save-continue:hover {
  background: #d6f2e8;
  border-color: #80d5bd;
}

/* 单位标签样式 */
.card-section-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.card-section-title {
  margin: 0;
  color: #24324a;
  font-size: 13px;
  font-weight: 600;
  line-height: 20px;
}

.base-unit-badge {
  border: 1px solid #d0efe4;
  background: var(--product-mint);
  color: var(--product-accent-dark);
}

.base-unit-badge::before {
  background: var(--product-accent);
}

.unit-options {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.unit-tag {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 32px;
  padding: 6px 14px;
  border: 1px solid var(--product-border);
  border-radius: 999px;
  font-size: 13px;
  line-height: 18px;
  color: #50617f;
  background: #f6f8fc;
  cursor: pointer;
  transition: border-color 0.2s, background 0.2s, color 0.2s;
  user-select: none;
}

.unit-tag:hover {
  border-color: #77cfb9;
  color: var(--product-accent-dark);
  background: #effaf6;
}

.unit-tag.active {
  border-color: #4ec6a7;
  background: #d7f0e6;
  color: #13785f;
  font-weight: 600;
}

.btn-add-unit {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-height: 32px;
  padding: 6px 12px;
  border: 1px dashed #c6d4e6;
  border-radius: 999px;
  background: white;
  color: var(--product-muted);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.3s;
}

.btn-add-unit:hover {
  border-color: var(--product-accent);
  color: var(--product-accent-dark);
  background: #effaf6;
}

/* 多单位换算样式 */
.conversion-section {
  margin-top: 20px;
  padding-top: 20px;
  border-top: 1px solid #edf1f6;
}

.conversion-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.conversion-card {
  padding: 16px;
  border: 1px solid #e4ecf7;
  border-radius: 16px;
  background: #f7f9fc;
}

.conversion-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.conversion-one,
.conversion-equals,
.conversion-base-unit,
.conversion-summary {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.conversion-one {
  width: 30px;
  height: 32px;
  border: 1px solid #e5ecf5;
  border-radius: 50%;
  background: white;
  color: #52627f;
}

.conversion-unit {
  width: 82px;
  height: 32px;
  padding: 5px 28px 5px 10px;
  background-color: white;
}

.conversion-equals {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #e9eef6;
  color: var(--product-muted);
}

.conversion-value {
  width: 80px;
  height: 32px;
  padding: 5px 8px;
  background: white;
  text-align: center;
}

.conversion-base-unit {
  min-height: 32px;
  padding: 5px 12px;
  border-radius: 999px;
  background: var(--product-mint);
  color: var(--product-accent-dark);
  font-size: 13px;
}

.conversion-summary {
  margin-left: auto;
  padding: 5px 10px;
  border: 1px solid #e5ecf5;
  border-radius: 999px;
  background: white;
  color: var(--product-muted);
  font-size: 12px;
}

.conversion-empty {
  margin: 0;
  padding: 16px;
  border: 1px dashed var(--product-border);
  border-radius: 12px;
  color: #8b9ab0;
  font-size: 13px;
  line-height: 20px;
  text-align: center;
}

.btn-add-conversion {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-height: 32px;
  padding: 6px 12px;
  border: 1px solid #b5e9da;
  border-radius: 999px;
  background: var(--product-mint);
  color: #249e84;
  font-size: 13px;
  white-space: nowrap;
  cursor: pointer;
  transition: all 0.3s;
}

.btn-add-conversion:hover:not(:disabled) {
  border-color: #80d5bd;
  color: var(--product-accent-dark);
  background: #d6f2e8;
}

.btn-add-conversion:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-delete-conversion {
  width: 28px;
  height: 28px;
  margin-left: auto;
  flex-shrink: 0;
  border: none;
  border-radius: 8px;
  background: transparent;
  color: #92a4bf;
  cursor: pointer;
  transition: all 0.3s;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  line-height: 1;
}

.conversion-summary + .btn-delete-conversion {
  margin-left: 0;
}

.btn-delete-conversion:hover {
  background: #fff0f1;
  color: #e56677;
}

/* 属性区域样式 */
.attributes-section {
  width: 100%;
}

.attribute-heading {
  flex-wrap: wrap;
}

.attribute-enable-toggle {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-right: auto;
  color: var(--product-accent-dark);
  font-size: 13px;
  cursor: pointer;
}

.attributes-content {
  margin-top: 16px;
  padding: 20px 0 0;
  background: white;
  border-top: 1px solid var(--product-border);
}

.attribute-editor {
  display: grid;
  grid-template-columns: minmax(150px, 190px) minmax(0, 1fr);
  gap: 24px;
  margin-bottom: 20px;
}

.attribute-name-list {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}

.attribute-name-list > .attribute-checkbox-item {
  width: 100%;
}

.attribute-name-add-tag {
  width: 100%;
  justify-content: flex-start;
  gap: 8px;
  padding: 8px 12px;
  font-size: 14px;
}

.attribute-options-heading {
  margin-bottom: 12px;
  color: #6b7280;
  font-size: 13px;
  font-weight: 600;
}

.attribute-option-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.attribute-action-tag {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 6px 14px;
  border: 1px dashed #a8daca;
  border-radius: 6px;
  background: #f3fbf7;
  color: var(--product-accent-dark);
  font-size: 13px;
  white-space: nowrap;
  cursor: pointer;
  transition: background 0.2s, border-color 0.2s, color 0.2s;
}

.attribute-action-tag:hover {
  border-color: var(--product-accent);
  background: var(--product-mint);
  color: var(--product-accent-dark);
}

.attribute-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 16px;
  border-top: 1px solid var(--product-border);
  color: var(--product-muted);
  font-size: 13px;
}

.attribute-empty {
  margin: 0;
  padding: 28px 18px;
  border: 1px dashed var(--product-border);
  border-radius: 10px;
  background: #f8fafc;
  color: var(--product-muted);
  font-size: 13px;
  line-height: 1.7;
  text-align: center;
}

.prices-card > .attribute-empty {
  margin-top: 16px;
}

.price-list-collapsed {
  margin: 0;
  padding: 12px 14px;
  border: 1px dashed var(--product-border);
  border-radius: 8px;
  background: #f8fafc;
  color: var(--product-muted);
  font-size: 13px;
}

.batch-price-dialog {
  text-align: left;
}

.batch-price-dialog > label {
  display: block;
  color: #374151;
  font-size: 14px;
  font-weight: 600;
}

.batch-price-input {
  width: 100%;
  height: 40px;
  margin-top: 10px;
  padding: 0 12px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  background: white;
  color: #24324a;
  font-size: 15px;
}

.batch-price-input:focus {
  border-color: var(--product-accent);
  outline: 2px solid rgba(42, 171, 143, 0.16);
}

.batch-price-dialog > p {
  margin-top: 10px;
}

.batch-price-dialog > .batch-price-error {
  display: block;
  margin-top: 8px;
  color: #c83d51;
  font-size: 13px;
}

.checkbox-green {
  width: 16px;
  height: 16px;
  cursor: pointer;
  accent-color: #10b981;
}

.attribute-checkbox-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: white;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  transition: all 0.3s;
  font-size: 14px;
  color: #374151;
}

.attribute-checkbox-item:hover {
  border-color: #10b981;
  background: #f0fdf4;
}

.attribute-checkbox-item.checked {
  border-color: #10b981;
  background: #f0fdf4;
}

.btn-delete-attr {
  width: 20px;
  height: 20px;
  border: none;
  background: none;
  color: #ef4444;
  font-size: 18px;
  cursor: pointer;
  transition: all 0.3s;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  line-height: 1;
  opacity: 0;
}

.attribute-checkbox-item:hover .btn-delete-attr {
  opacity: 1;
}

.btn-delete-attr:hover {
  color: #dc2626;
  transform: scale(1.2);
}

.option-checkbox-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 14px;
  background: white;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.3s;
  font-size: 13px;
  color: #374151;
  user-select: none;
  position: relative;
}

.option-checkbox-tag:hover {
  border-color: #10b981;
  background: #f0fdf4;
}

.option-checkbox-tag.checked {
  border-color: #10b981;
  background: #10b981;
  color: white;
  font-weight: 500;
}

.btn-delete-option {
  position: absolute;
  top: -6px;
  right: -6px;
  width: 18px;
  height: 18px;
  border: none;
  background: #ef4444;
  color: white;
  font-size: 14px;
  border-radius: 50%;
  cursor: pointer;
  transition: all 0.3s;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  line-height: 1;
  opacity: 0;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
}

.option-checkbox-tag:hover .btn-delete-option {
  opacity: 1;
}

.btn-delete-option:hover {
  background: #dc2626;
  transform: scale(1.1);
}

.btn-text-link-refresh {
  padding: 0;
  border: none;
  background: none;
  color: #3b82f6;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.3s;
}

.btn-text-link-refresh:hover {
  color: #2563eb;
}

.btn-text-link-add {
  padding: 0;
  border: none;
  background: none;
  color: #3b82f6;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.3s;
}

.btn-text-link-add:hover {
  color: #2563eb;
}

/* 价格表格样式 */
.price-table-scroll {
  margin-top: 16px;
  overflow-x: auto;
  border-radius: 8px;
  scrollbar-width: thin;
}

.attribute-price-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  background: white;
  border: 1px solid var(--product-border);
  border-radius: 8px;
}

.attribute-price-table thead {
  background: #f9fafb;
}

.attribute-price-table th {
  padding: 12px;
  text-align: left;
  font-size: 13px;
  font-weight: 600;
  color: #374151;
  border-bottom: 1px solid #e5e7eb;
  border-right: 1px solid var(--product-border);
}

.attribute-price-table td {
  padding: 10px 12px;
  border-bottom: 1px solid #f3f4f6;
  font-size: 13px;
  color: #374151;
  border-right: 1px solid var(--product-border);
}

.attribute-price-table th:first-child,
.attribute-price-table td:first-child {
  position: sticky;
  left: 0;
  z-index: 1;
  background: white;
  overflow-wrap: anywhere;
}

.attribute-price-table th:first-child {
  background: #f9fafb;
}

.attribute-price-table th:last-child,
.attribute-price-table td:last-child {
  border-right: none;
}

.attribute-price-table tbody tr:last-child td {
  border-bottom: none;
}

.attribute-price-table tbody tr:hover {
  background: #f9fafb;
}

.variant-settings-card {
  min-width: 0;
}

.variant-settings-heading {
  flex-wrap: wrap;
}

.variant-settings-heading .attribute-enable-toggle {
  margin-left: auto;
  margin-right: 0;
}

.variant-settings-heading .btn-text-link-add:disabled {
  color: #aab6c8;
  cursor: not-allowed;
}

.variant-settings-table-wrap {
  margin-top: 16px;
  overflow-x: auto;
  border: 1px solid var(--product-border);
  border-radius: 8px;
}

.variant-settings-table {
  width: 100%;
  min-width: 700px;
  border-collapse: separate;
  border-spacing: 0;
  background: white;
}

.variant-settings-table th,
.variant-settings-table td {
  padding: 12px;
  border-right: 1px solid var(--product-border);
  border-bottom: 1px solid var(--product-border);
  color: #374151;
  font-size: 13px;
  text-align: left;
  vertical-align: middle;
}

.variant-settings-table th {
  background: #f7f9fc;
  color: #52627f;
  font-weight: 600;
}

.variant-settings-table th:last-child,
.variant-settings-table td:last-child {
  border-right: none;
}

.variant-settings-table tbody tr:last-child td {
  border-bottom: none;
}

.variant-settings-table tbody tr:hover {
  background: #fbfdfd;
}

.variant-settings-table .variant-attribute-select {
  width: 100%;
  min-width: 180px;
}

.variant-settings-table .variant-conversions {
  min-width: 330px;
}

.variant-settings-table .table-input {
  min-width: 220px;
}

.operation-column {
  width: 100px;
  min-width: 100px;
  text-align: center !important;
}

.variant-row-delete {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  padding: 5px 8px;
  border: 1px solid #f0c7ce;
  border-radius: 6px;
  background: #fff7f8;
  color: #d34c61;
  font-size: 12px;
  cursor: pointer;
}

.variant-row-delete:hover {
  border-color: #df7b8b;
  background: #fff0f2;
}

.variant-settings-placeholder {
  color: #9aa8bc;
  font-size: 13px;
}

.table-input {
  width: 100%;
  padding: 6px 10px;
  border: 1px solid #d1d5db;
  border-radius: 4px;
  font-size: 13px;
  transition: all 0.3s;
}

.table-input:focus {
  outline: none;
  border-color: #10b981;
  box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.1);
}

.variant-conversions {
  display: flex;
  min-width: 230px;
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
}

.variant-conversion-row {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 5px;
  white-space: nowrap;
}

.variant-conversion-unit {
  width: 76px;
  min-width: 76px;
  height: 30px;
  padding: 4px 20px 4px 7px;
  background: #fff;
}

.variant-conversion-value {
  width: 66px;
  min-width: 66px;
  height: 30px;
  padding: 4px 6px;
  text-align: center;
}

.variant-conversion-row .btn-delete-conversion {
  width: 24px;
  height: 24px;
  margin-left: 0;
}

.variant-conversion-add {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 2px 0;
  border: 0;
  background: transparent;
  color: #248b76;
  font-size: 12px;
  cursor: pointer;
}

.variant-conversion-hint {
  color: #8b9ab0;
  font-size: 11px;
  white-space: normal;
}

.btn-batch-link {
  padding: 2px 8px;
  margin-left: 6px;
  border: none;
  background: none;
  color: #3b82f6;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.3s;
}

.btn-batch-link:hover {
  color: #2563eb;
  text-decoration: underline;
}

.btn-text-link {
  padding: 0;
  border: none;
  background: none;
  color: #6b7280;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.3s;
}

.btn-text-link:hover {
  color: #374151;
}

.btn-text-link-primary {
  padding: 0;
  border: none;
  background: none;
  color: #3b82f6;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.3s;
}

.btn-text-link-primary:hover {
  color: #2563eb;
}

.btn-refresh {
  padding: 4px 10px;
  border: 1px solid #d1d5db;
  border-radius: 4px;
  background: white;
  color: #6b7280;
  font-size: 12px;
  cursor: pointer;
  transition: all 0.3s;
}

.btn-refresh:hover {
  border-color: #10b981;
  color: #10b981;
  background: #f0fdf4;
}

.btn-link-sm {
  padding: 4px 10px;
  border: none;
  background: none;
  color: #3b82f6;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.3s;
  text-decoration: none;
}

.btn-link-sm:hover {
  color: #2563eb;
  text-decoration: underline;
}

@media (max-width: 600px) {
  .modal-container {
    width: calc(100vw - 20px);
    height: calc(100dvh - 24px);
    max-height: calc(100dvh - 24px);
    border-radius: 16px;
  }

  .modal-header {
    padding: 12px;
  }

  .modal-title {
    font-size: 17px;
  }

  .product-code {
    max-width: 100px;
  }

  .modal-navigation {
    max-width: calc(100% - 24px);
    margin: 0 12px 12px;
    gap: 0;
  }

  .section-link {
    padding: 7px 10px;
    font-size: 12px;
  }

  .modal-body {
    padding: 12px;
  }

  .form-card {
    padding: 16px;
    border-radius: 14px;
  }

  .attribute-editor {
    grid-template-columns: minmax(0, 1fr);
    gap: 20px;
  }

  .store-status-row {
    flex-wrap: wrap;
    gap: 12px;
  }

  .store-field {
    align-items: flex-start;
    width: 100%;
  }

  .store-field > .field-label {
    padding-top: 6px;
  }

  .status-field {
    margin-left: auto;
  }

  .basic-fields .form-row {
    flex-direction: column;
    gap: 16px;
  }

  .form-group.half {
    flex-basis: auto;
  }

  .form-group {
    align-items: stretch;
  }

  .conversion-card {
    padding: 12px;
  }

  .conversion-row {
    gap: 6px;
  }

  .conversion-unit {
    width: 76px;
  }

  .conversion-value {
    width: 64px;
  }

  .conversion-base-unit {
    padding-inline: 8px;
  }

  .conversion-summary {
    order: 1;
    margin-left: 0;
  }

  .conversion-summary + .btn-delete-conversion {
    margin-left: auto;
  }

  .modal-footer {
    flex-wrap: wrap;
    gap: 10px;
    padding: 12px;
  }

  .form-completion {
    font-size: 12px;
  }

  .footer-actions {
    width: 100%;
    justify-content: flex-end;
    gap: 8px;
  }

  .btn-cancel,
  .btn-save,
  .btn-save-continue {
    padding: 8px 14px;
    font-size: 13px;
  }

  .section-header,
  .warehouse-header {
    flex-wrap: wrap;
    gap: 12px;
  }

  .category-list {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
