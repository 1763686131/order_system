<template>
  <div v-if="visible" class="modal-overlay" @click="handleOverlayClick">
    <div class="modal-container" role="dialog" aria-modal="true" aria-labelledby="product-form-title" @click.stop>
      <!-- 弹窗头部 -->
      <div class="modal-header">
        <div class="modal-heading">
          <span class="modal-icon-badge" aria-hidden="true"><Package :size="20" /></span>
          <div class="modal-title-group">
            <div class="modal-title-row">
              <h3 id="product-form-title" class="modal-title">{{ isEdit ? `编辑${entityLabel}` : `新增${entityLabel}` }}</h3>
              <span v-if="formData.code" class="product-code">{{ formData.code }}</span>
            </div>
            <p class="modal-subtitle">左侧快速定位分区，右侧实时联动规格、价格与单位换算</p>
          </div>
        </div>
        <button type="button" class="btn-close" :aria-label="`关闭${entityLabel}弹窗`" @click="handleClose"><X :size="18" /></button>
      </div>

      <div class="modal-workspace">
        <aside class="modal-sidebar">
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
              <span class="section-link-icon" aria-hidden="true"><component :is="sectionIcons[index]" :size="15" /></span>
              <span class="section-link-label">{{ section }}</span>
              <span
                v-if="index === 0"
                :class="['section-dot', { done: requiredFieldsComplete }]"
                :title="requiredFieldsComplete ? '必填已完成' : '待完善必填'"
              ></span>
              <span v-if="index === 1 && formData.enableAttributes" class="section-count">{{ selectedAttributes.length }}组</span>
              <span v-if="index === 2 && formData.enableAttributes" class="section-count">{{ selectedAttributeCombinations.length }}条</span>
              <span v-if="index === 3 && formData.enableAttributes && variantUnitConversionEnabled" class="section-count">{{ variantUnitConversionRows.length }}项</span>
              <span v-if="index === 4 && formData.enableAttributes && variantBarcodeEnabled" class="section-count">{{ variantBarcodeRows.length }}项</span>
            </button>
          </nav>

          <div class="sidebar-summary" aria-label="表单填写摘要">
            <div class="summary-title">
              <span>必填完成度</span>
              <span class="summary-progress-value">{{ completionProgress }}%</span>
            </div>
            <div class="summary-progress-bar" aria-hidden="true">
              <div class="summary-progress-fill" :style="{ width: `${completionProgress}%` }"></div>
            </div>
            <div class="summary-metrics">
              <div class="summary-metric">
                <div class="summary-metric-label">适用门店</div>
                <div class="summary-metric-value">{{ formData.storeIds.length }} 家</div>
              </div>
              <div class="summary-metric">
                <div class="summary-metric-label">基本单位</div>
                <div class="summary-metric-value">{{ getUnitName(formData.unitId) || '未选' }}</div>
              </div>
              <div class="summary-metric">
                <div class="summary-metric-label">属性/规格组合</div>
                <div class="summary-metric-value">{{ formData.enableAttributes ? `${selectedAttributeCombinations.length} 条` : '单规格' }}</div>
              </div>
              <div class="summary-metric">
                <div class="summary-metric-label">启用状态</div>
                <div class="summary-metric-value" :class="{ 'summary-value-active': formData.enabled }">{{ formData.enabled ? '启用中' : '已停用' }}</div>
              </div>
            </div>
          </div>
        </aside>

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
            <div class="card-header">
              <div class="card-header-left">
                <span class="card-title-accent" aria-hidden="true"></span>
                <h4 id="product-basic-title" class="form-section-title">基本信息</h4>
              </div>
              <span class="card-header-desc">带 * 为保存必填项</span>
            </div>
            <div class="store-status-row">
              <div class="store-field" :data-tutorial-target="!isEdit ? 'product-stores' : undefined">
                <div class="store-field-header">
                  <span id="product-stores-label" class="field-label required">适用门店</span>
                  <button type="button" class="quick-link-btn" @click="toggleAllStores">{{ allStoresSelected ? '清空' : '全选' }}</button>
                </div>
                <div class="checkbox-group" role="group" aria-labelledby="product-stores-label">
                  <label v-for="store in stores" :key="store.id" :class="['checkbox-item', { selected: formData.storeIds.includes(store.id) }]">
                    <input
                      type="checkbox"
                      :value="store.id"
                      v-model="formData.storeIds"
                      @change="syncWarehouseSelection"
                    />
                    <span class="check-circle" aria-hidden="true"><Check v-if="formData.storeIds.includes(store.id)" :size="11" :stroke-width="3" /></span>
                    <span>{{ store.name }}</span>
                  </label>
                </div>
              </div>
              <div class="status-field">
                <span class="field-label">状态</span>
                <button
                  type="button"
                  :class="['ui-switch', { checked: formData.enabled }]"
                  role="switch"
                  :aria-checked="formData.enabled"
                  :aria-label="`${entityLabel}状态`"
                  @click="formData.enabled = !formData.enabled"
                ><span class="ui-switch-thumb"></span></button>
                <span :class="['status-pill', { active: formData.enabled }]">{{ formData.enabled ? '启用中' : '已停用' }}</span>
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
                  <label for="product-warehouse" class="required">所属仓库</label>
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
                  <label for="product-category" class="required">{{ entityLabel }}分类</label>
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
                  <label for="product-specification">型号编码</label>
                  <input
                    id="product-specification"
                    v-model="formData.specification"
                    type="text"
                    placeholder="请输入型号编码"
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
            <div class="card-header">
              <div class="card-header-left">
                <span class="card-title-accent" aria-hidden="true"></span>
                <h4 class="form-section-title">单位设置</h4>
              </div>
              <span v-if="formData.unitId" class="base-unit-badge">当前基准：{{ getUnitName(formData.unitId) }}</span>
              <span v-else class="card-header-desc">选择最小计量单位</span>
            </div>
            <div class="base-unit-section" :data-tutorial-target="!isEdit ? 'product-unit' : undefined">
              <div class="sub-section-header">
                <h5 id="product-unit-label" class="sub-section-title required">基本单位</h5>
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
                  <Check v-if="formData.unitId === unit.id" :size="13" :stroke-width="2.5" />
                  {{ unit.name }}
                </button>
                <button v-if="canCreateUnit" type="button" class="btn-add-unit" @click="handleAddUnit()"><Plus :size="14" /> 新增单位</button>
              </div>
            </div>

            <div class="conversion-section divider-section">
              <div class="sub-section-header">
                <h5 class="sub-section-title">多单位换算</h5>
                <button
                  type="button"
                  class="btn-soft-accent"
                  @click="addUnitConversion"
                  :disabled="!formData.unitId"
                ><Plus :size="14" /> 添加换算关系</button>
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
            <div class="card-header">
              <div class="card-header-left">
                <span class="card-title-accent" aria-hidden="true"></span>
                <h4 id="product-attributes-title" class="form-section-title">属性/规格</h4>
              </div>
              <div class="card-header-actions">
                <label class="switch-toggle-group">
                  <button
                    id="enableAttr"
                    type="button"
                    :class="['ui-switch', { checked: formData.enableAttributes }]"
                    role="switch"
                    :aria-checked="formData.enableAttributes"
                    aria-label="启用多规格属性"
                    @click="formData.enableAttributes = !formData.enableAttributes"
                  ><span class="ui-switch-thumb"></span></button>
                  <span>启用多规格属性</span>
                </label>
              </div>
            </div>

            <div v-if="!formData.enableAttributes" class="empty-state">
              <div class="empty-state-icon"><Layers :size="17" /></div>
              <div>开启后可配置多维度属性（如烘焙度、净含量），自动生成规格组合并分别设置价格、条码与单位换算</div>
              <button type="button" class="btn-soft-accent" @click="formData.enableAttributes = true">立即启用属性</button>
            </div>
            <div v-else>
              <div class="attribute-editor">
                <div class="attr-panel">
                  <div class="attr-panel-title">
                    <span>属性维度</span>
                    <span>{{ selectedAttributes.length }} / {{ attributesList.length }}</span>
                  </div>
                  <div class="attr-name-list">
                    <label v-for="attr in attributesList" :key="attr.id" :class="['attr-item', { checked: attr.selected }]">
                      <input v-model="attr.selected" type="checkbox" class="visually-hidden-checkbox" :aria-label="`选择${attr.name}属性`" />
                      <span class="attr-item-check"><Check v-if="attr.selected" :size="12" :stroke-width="2.5" /></span>
                      <span class="attr-item-name" :title="'双击编辑'" @dblclick="editAttributeName(attr)">{{ attr.name }}</span>
                      <span class="attr-item-actions">
                        <button v-if="canDeleteAttribute" type="button" class="micro-btn danger" :aria-label="`删除${attr.name}属性`" title="删除属性" @click.prevent="deleteAttributeById(attr.id)"><X :size="13" /></button>
                      </span>
                    </label>
                    <button v-if="canCreateAttribute" type="button" class="btn-dashed-add attr-add-button" @click="addNewAttribute"><Plus :size="14" /> 新增属性</button>
                  </div>
                </div>

                <div class="attr-panel">
                  <div class="attr-panel-title">
                    <span>属性选项</span>
                    <span>点击标签选中或取消</span>
                  </div>
                  <div v-if="selectedAttributes.length === 0" class="empty-state attr-empty-state">
                    请在左侧勾选至少一个属性维度
                  </div>
                  <div v-else class="attr-option-groups">
                    <div v-for="attr in selectedAttributes" :key="attr.id" class="attr-group-card">
                      <div class="attr-group-header">
                        <span>{{ attr.name }}</span>
                        <span class="attr-group-count">已选 {{ attr.options.filter(option => option.selected).length }} / {{ attr.options.length }}</span>
                      </div>
                      <div class="option-list">
                        <label v-for="option in attr.options" :key="option.id" :class="['option-tag', { checked: option.selected }]">
                          <input v-model="option.selected" type="checkbox" class="visually-hidden-checkbox" :aria-label="`选择${attr.name}${option.name}`" />
                          <Check v-if="option.selected" :size="13" :stroke-width="2.7" />
                          <span :title="'双击编辑'" @dblclick="editAttributeOption(attr, option)">{{ option.name }}</span>
                          <button v-if="canDeleteAttribute" type="button" class="option-del-btn" :aria-label="`删除${option.name}`" title="删除选项" @click.prevent="deleteAttributeOption(attr.id, option.id)">×</button>
                        </label>
                        <button v-if="canCreateAttribute" type="button" class="btn-dashed-add option-add-button" @click="addAttributeOption(attr)"><Plus :size="13" /> 新增选项</button>
                      </div>
                    </div>
                  </div>
                  <p v-if="legacyAttributeSelectionWarning" class="attribute-restore-warning" role="status">
                    该商品的旧规格未记录属性维度，无法准确自动恢复。请核对并重新勾选属性后保存。
                  </p>
                </div>
              </div>

              <div class="attribute-summary-bar">
                <div class="summary-bar-text">
                  <Sparkles :size="15" />
                  <span>当前已自动生成 <strong>{{ selectedAttributeCombinations.length }}</strong> 个规格组合</span>
                </div>
                <button type="button" class="btn-soft-accent" :disabled="selectedAttributeCombinations.length === 0" @click="navigateToSection(2)">
                  前往设置价格 <ArrowRight :size="14" />
                </button>
              </div>
            </div>
          </section>
        </div>

        <!-- 价格设置 -->
        <div id="product-section-2" class="form-section" role="region" aria-labelledby="product-prices-title" data-product-section="2">
          <section class="form-card prices-card" aria-label="价格设置">
            <div class="card-header">
              <div class="card-header-left">
                <span class="card-title-accent" aria-hidden="true"></span>
                <h4 id="product-prices-title" class="form-section-title">价格设置</h4>
                <span v-if="formData.enableAttributes && selectedAttributeCombinations.length" class="section-count">{{ selectedAttributeCombinations.length }} 个规格</span>
              </div>
              <button
                v-if="formData.enableAttributes && selectedAttributeCombinations.length > 0"
                type="button"
                class="btn-ghost-sm"
                :aria-expanded="!priceListCollapsed"
                aria-controls="product-price-list"
                @click="priceListCollapsed = !priceListCollapsed"
              >
                <component :is="priceListCollapsed ? ChevronDown : ChevronUp" :size="14" />
                {{ priceListCollapsed ? '展开列表' : '折叠列表' }}
              </button>
            </div>
            <div v-if="!formData.enableAttributes" class="empty-state">
              <div class="empty-state-icon"><Tag :size="16" /></div>
              <div>启用多规格属性后，可按规格分别配置进货价、批发价与零售价</div>
            </div>
            <div v-else-if="selectedAttributeCombinations.length === 0" class="empty-state">
              <div class="empty-state-icon"><Tag :size="16" /></div>
              <div>请先在“属性/规格”中勾选属性与选项以生成规格组合</div>
            </div>
            <div v-else-if="priceListCollapsed" class="empty-state price-list-collapsed">
              价格表已折叠（共 {{ selectedAttributeCombinations.length }} 条规格），点击右上角“展开列表”查看与编辑
            </div>
            <div v-else id="product-price-list" class="table-scroll" role="region" aria-label="属性/规格价格表，可横向滚动" tabindex="0">
              <table class="data-table">
                <thead>
                  <tr>
                    <th class="sticky-col" style="min-width: 170px;">属性/规格组合</th>
                    <th style="min-width: 145px;">进货价 <button type="button" class="btn-batch-pill" @click="openBatchPriceDialog('purchasePrice', '进货价')">批量</button></th>
                    <th style="min-width: 145px;">批发价 <button type="button" class="btn-batch-pill" @click="openBatchPriceDialog('wholesalePrice', '批发价')">批量</button></th>
                    <th style="min-width: 145px;">零售价 <button type="button" class="btn-batch-pill" @click="openBatchPriceDialog('retailPrice', '零售价')">批量</button></th>
                    <th style="width: 80px; text-align: center;">启用</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="combo in selectedAttributeCombinations" :key="combo.id" :class="{ 'row-disabled': !combo.enabled }" :data-combination-id="combo.id">
                    <td class="sticky-col"><span class="sku-name-chip"><span class="sku-dot"></span>{{ combo.name }}</span></td>
                    <td><div class="currency-input-wrap"><span class="currency-prefix">¥</span><input v-model="combo.purchasePrice" type="number" min="0" step="0.01" placeholder="0.00" :aria-label="`${combo.name}进货价`" class="table-input" /></div></td>
                    <td><div class="currency-input-wrap"><span class="currency-prefix">¥</span><input v-model="combo.wholesalePrice" type="number" min="0" step="0.01" placeholder="0.00" :aria-label="`${combo.name}批发价`" class="table-input" /></div></td>
                    <td><div class="currency-input-wrap"><span class="currency-prefix">¥</span><input v-model="combo.retailPrice" type="number" min="0" step="0.01" placeholder="0.00" :aria-label="`${combo.name}零售价`" class="table-input" /></div></td>
                    <td class="table-switch-cell">
                      <button type="button" :class="['ui-switch', 'ui-switch-sm', { checked: combo.enabled }]" role="switch" :aria-checked="combo.enabled" :aria-label="`启用${combo.name}规格`" @click="combo.enabled = !combo.enabled">
                        <span class="ui-switch-thumb"></span>
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>

        <!-- 属性单位换算 -->
        <div id="product-section-3" class="form-section" role="region" aria-labelledby="product-conversions-title" data-product-section="3">
          <section class="form-card variant-settings-card" aria-label="属性单位换算">
            <div class="card-header">
              <div class="card-header-left">
                <span class="card-title-accent" aria-hidden="true"></span>
                <h4 id="product-conversions-title" class="form-section-title">属性单位换算</h4>
              </div>
              <div class="card-header-actions">
                <label class="switch-toggle-group">
                  <button type="button" :class="['ui-switch', { checked: variantUnitConversionEnabled }]" :disabled="!formData.enableAttributes" role="switch" :aria-checked="variantUnitConversionEnabled" aria-label="按属性单独换算" @click="setVariantUnitConversionEnabled(!variantUnitConversionEnabled)"><span class="ui-switch-thumb"></span></button>
                  <span>按属性单独换算</span>
                </label>
                <button type="button" class="btn-soft-accent" :disabled="!formData.enableAttributes || !variantUnitConversionEnabled || variantUnitConversionRows.length >= selectedAttributeCombinations.length" @click="addVariantUnitConversionRow"><Plus :size="14" /> 添加属性</button>
              </div>
            </div>
            <div v-if="!formData.enableAttributes" class="empty-state">启用属性后，可为指定规格设置专属的单位换算</div>
            <div v-else-if="!variantUnitConversionEnabled" class="empty-state">未开启时，所有规格默认继承上方“单位设置”中的换算关系</div>
            <div v-else-if="variantUnitConversionRows.length === 0" class="empty-state">点击右上角“添加属性”，为特定规格设置独立换算</div>
            <div v-else class="table-scroll" role="region" aria-label="属性单位换算表，可横向滚动" tabindex="0">
              <table class="data-table variant-data-table">
                <thead><tr><th style="width: 220px;">属性/规格组合</th><th>换算关系（相对基本单位：{{ getUnitName(formData.unitId) || '基本单位' }}）</th><th class="operation-column">操作</th></tr></thead>
                <tbody>
                  <tr v-for="(row, rowIndex) in variantUnitConversionRows" :key="`conversion-row-${rowIndex}-${row.comboId || 'empty'}`" :data-variant-row-index="rowIndex">
                    <td><select class="form-select variant-attribute-select" :value="row.comboId || ''" :aria-label="`第${rowIndex + 1}行单位换算属性`" @change="selectVariantUnitConversion(rowIndex, $event.target.value)">
                      <option value="">请选择规格</option>
                      <option v-for="combo in selectedAttributeCombinations" :key="combo.id" :value="combo.id" :disabled="isVariantUnitConversionUsed(combo.id, rowIndex)">{{ combo.name }}</option>
                    </select></td>
                    <td>
                      <div v-if="row.combo" class="variant-conversions">
                        <div v-for="(conversion, conversionIndex) in row.combo.unitConversions" :key="`${row.combo.id}-${conversionIndex}`" class="variant-conversion-row" :data-conversion-index="conversionIndex">
                          <span class="eq-badge">1</span>
                          <select v-model.number="conversion.fromUnitId" class="form-select variant-conversion-unit" :aria-label="`${row.combo.name}换算单位`">
                            <option value="">单位</option>
                            <option v-for="unit in conversionUnits" :key="unit.id" :value="unit.id">{{ unit.name }}</option>
                          </select>
                          <span class="eq-symbol">=</span>
                          <input v-model="conversion.value" type="number" min="0" step="0.01" class="form-input variant-conversion-value" :aria-label="`${row.combo.name}换算数量`" />
                          <span class="conversion-base-unit">{{ getUnitName(formData.unitId) || '基本单位' }}</span>
                          <button type="button" class="btn-delete-conversion variant-conversion-delete" :aria-label="`删除${row.combo.name}的单位换算`" title="删除换算" @click="removeVariantUnitConversion(row.combo, conversionIndex)"><Trash2 :size="14" /></button>
                        </div>
                        <button type="button" class="quick-link-btn" @click="addVariantUnitConversion(row.combo)"><Plus :size="13" /> 添加换算</button>
                        <span v-if="row.combo.unitConversions.length === 0" class="variant-conversion-inherit-hint">未添加属性专属换算，默认继承初始单位换算</span>
                      </div>
                      <span v-else class="variant-settings-placeholder">请选择属性后设置单位换算</span>
                    </td>
                    <td class="operation-column"><button type="button" class="btn-row-delete" @click="removeVariantUnitConversionRow(rowIndex)"><Trash2 :size="14" /> 删除</button></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>

        <!-- 属性条码 -->
        <div id="product-section-4" class="form-section" role="region" aria-labelledby="product-barcodes-title" data-product-section="4">
          <section class="form-card variant-settings-card" aria-label="属性条码">
            <div class="card-header">
              <div class="card-header-left">
                <span class="card-title-accent" aria-hidden="true"></span>
                <h4 id="product-barcodes-title" class="form-section-title">属性条码</h4>
              </div>
              <div class="card-header-actions">
                <label class="switch-toggle-group">
                  <button type="button" :class="['ui-switch', { checked: variantBarcodeEnabled }]" :disabled="!formData.enableAttributes" role="switch" :aria-checked="variantBarcodeEnabled" aria-label="按属性设置条码" @click="setVariantBarcodeEnabled(!variantBarcodeEnabled)"><span class="ui-switch-thumb"></span></button>
                  <span>按属性设置条码</span>
                </label>
                <button type="button" class="btn-soft-accent" :disabled="!formData.enableAttributes || !variantBarcodeEnabled || variantBarcodeRows.length >= selectedAttributeCombinations.length" @click="addVariantBarcodeRow"><Plus :size="14" /> 添加属性</button>
              </div>
            </div>
            <div v-if="!formData.enableAttributes" class="empty-state">启用属性后，可为不同规格分别录入独立商品条码</div>
            <div v-else-if="!variantBarcodeEnabled" class="empty-state">开启后可按规格录入条码，便于扫码入库与收银识别</div>
            <div v-else-if="variantBarcodeRows.length === 0" class="empty-state">点击右上角“添加属性”，选择规格并录入条码</div>
            <div v-else class="table-scroll" role="region" aria-label="属性条码表，可横向滚动" tabindex="0">
              <table class="data-table variant-data-table">
                <thead><tr><th style="width: 220px;">属性/规格组合</th><th>条码</th><th class="operation-column">操作</th></tr></thead>
                <tbody>
                  <tr v-for="(row, rowIndex) in variantBarcodeRows" :key="`barcode-row-${rowIndex}-${row.comboId || 'empty'}`" :data-variant-row-index="rowIndex">
                    <td><select class="form-select variant-attribute-select" :value="row.comboId || ''" :aria-label="`第${rowIndex + 1}行条码属性`" @change="selectVariantBarcode(rowIndex, $event.target.value)">
                      <option value="">请选择规格</option>
                      <option v-for="combo in selectedAttributeCombinations" :key="combo.id" :value="combo.id" :disabled="isVariantBarcodeUsed(combo.id, rowIndex)">{{ combo.name }}</option>
                    </select></td>
                    <td><input v-if="row.combo" v-model="row.combo.barcode" type="text" class="table-input" placeholder="请输入或扫码录入条码" :aria-label="`${row.combo.name}条码`" /><span v-else class="variant-settings-placeholder">请选择规格后录入条码</span></td>
                    <td class="operation-column"><button type="button" class="btn-row-delete" @click="removeVariantBarcodeRow(rowIndex)"><Trash2 :size="14" /> 删除</button></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </div>

        </div>
      </div>

      <!-- 弹窗底部 -->
      <div class="modal-footer">
        <span :class="['form-completion', { complete: requiredFieldsComplete }]" role="status">
          <Check v-if="requiredFieldsComplete" :size="14" :stroke-width="2.5" />
          <span>{{ requiredFieldsComplete ? '基础必填项已完善' : '请完善基础必填信息' }}</span>
        </span>
        <div class="footer-actions">
          <button class="btn-cancel" @click="handleClose">取消</button>
          <button v-if="canSave && canCreateProduct" class="btn-save-continue" :disabled="!requiredFieldsComplete" @click="handleSaveAndContinue">保存并继续新增</button>
          <button v-if="canSave" class="btn-save" :disabled="!requiredFieldsComplete" :data-tutorial-target="!isEdit ? 'product-save' : undefined" @click="handleSave">保存</button>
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
import { useUserStore } from '@/stores/user'
import { X, Plus, Trash2, Package, FileText, Layers, Tag, Scale, Barcode, Check, Sparkles, ArrowRight, ChevronUp, ChevronDown } from '@lucide/vue'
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
const userStore = useUserStore()
const canCreateUnit = computed(() => userStore.hasPerm('admin.inventory.unit.create'))
const canCreateAttribute = computed(() => userStore.hasPerm('admin.inventory.attribute.create'))
const canEditAttribute = computed(() => userStore.hasPerm('admin.inventory.attribute.edit'))
const canDeleteAttribute = computed(() => userStore.hasPerm('admin.inventory.attribute.delete'))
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
const sections = ['基本信息', '属性/规格', '价格设置', '单位换算', '条码设置']
const sectionIcons = [FileText, Layers, Tag, Scale, Barcode]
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
  sectionNavigation.value?.scrollTo({ top: 0, left: 0, behavior: 'instant' })
}

watch(activeSection, async index => {
  await nextTick()
  const navigation = sectionNavigation.value
  const link = navigation?.querySelector(`[data-section-link="${index}"]`)
  if (!link) return

  const bounds = navigation.getBoundingClientRect()
  const linkBounds = link.getBoundingClientRect()
  const isVertical = navigation.scrollHeight > navigation.clientHeight && navigation.scrollWidth <= navigation.clientWidth + 1
  if (isVertical) {
    if (linkBounds.top < bounds.top) {
      navigation.scrollTo({ top: navigation.scrollTop + linkBounds.top - bounds.top, behavior: 'instant' })
    } else if (linkBounds.bottom > bounds.bottom) {
      navigation.scrollTo({ top: navigation.scrollTop + linkBounds.bottom - bounds.bottom, behavior: 'instant' })
    }
  } else if (linkBounds.left < bounds.left) {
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
const permissionPrefix = computed(() => isRawMaterial.value ? 'admin.inventory.material' : 'admin.inventory.product')
const canCreateProduct = computed(() => userStore.hasPerm(`${permissionPrefix.value}.create`))
const canSave = computed(() => userStore.hasPerm(`${permissionPrefix.value}.${isEdit.value ? 'edit' : 'create'}`))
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

const completionProgress = computed(() => {
  const completed = [
    formData.storeIds.length > 0,
    Boolean(formData.name.trim()),
    Boolean(formData.warehouse),
    Boolean(formData.category),
    Boolean(formData.unitId)
  ].filter(Boolean).length

  return Math.round((completed / 5) * 100)
})

const allStoresSelected = computed(() => stores.value.length > 0 && stores.value.every(
  store => formData.storeIds.includes(store.id)
))

const toggleAllStores = () => {
  if (allStoresSelected.value) {
    formData.storeIds = []
    formData.warehouse = ''
    formData.category = ''
    return
  }

  formData.storeIds = stores.value.map(store => store.id)
  const availableWarehouses = filteredWarehouses.value
  if (!availableWarehouses.some(warehouse => String(warehouse.id) === String(formData.warehouse))) {
    formData.warehouse = availableWarehouses[0]?.id || ''
    formData.category = availableWarehouses[0]?.categories?.[0]?.id || ''
  }
}

const syncWarehouseSelection = () => {
  const availableWarehouses = filteredWarehouses.value
  if (!availableWarehouses.some(warehouse => String(warehouse.id) === String(formData.warehouse))) {
    formData.warehouse = availableWarehouses[0]?.id || ''
    formData.category = availableWarehouses[0]?.categories?.[0]?.id || ''
    return
  }

  if (!filteredCategories.value.some(category => String(category.id) === String(formData.category))) {
    formData.category = filteredCategories.value[0]?.id || ''
  }
}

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

const legacyAttributeSelectionWarning = ref(false)

// 规格名称用于展示，维度和选项 ID 用于准确匹配，避免跨维度同名选项混淆。
const selectedAttributeCombinationDefinitions = computed(() => {
  const selected = selectedAttributes.value
  if (selected.length === 0) return []

  // 获取所有已选中的属性选项
  const selectedOptions = selected.map(attr => {
    return attr.options.filter(opt => opt.selected)
  })

  // 如果有任何属性没有选中选项，返回空
  if (selectedOptions.some(opts => opts.length === 0)) return []

  return cartesianProduct(selectedOptions).map(combo => ({
    name: combo.map(opt => opt.name).join(' / '),
    attributeSelections: combo.map((option, index) => ({
      attributeId: Number(selected[index].id),
      optionId: Number(option.id)
    }))
  }))
})

const attributeSelectionKey = selections => (Array.isArray(selections) ? selections : [])
  .map(selection => ({
    attributeId: Number(selection?.attributeId),
    optionId: Number(selection?.optionId)
  }))
  .filter(selection => Number.isInteger(selection.attributeId) && selection.attributeId > 0
    && Number.isInteger(selection.optionId) && selection.optionId > 0)
  .sort((left, right) => left.attributeId - right.attributeId)
  .map(selection => `${selection.attributeId}:${selection.optionId}`)
  .join('|')

// 把当前组合物化到表单数据，确保价格、条码和换算编辑都能响应并保存。
watch(selectedAttributeCombinationDefinitions, definitions => {
  const existing = Array.isArray(formData.attributeCombinations) ? formData.attributeCombinations : []
  const existingBySelection = new Map()
  const legacyByName = new Map()
  const duplicateLegacyNames = new Set()
  existing.forEach(combo => {
    const key = attributeSelectionKey(combo?.attributeSelections)
    if (key) existingBySelection.set(key, combo)
    else if (legacyByName.has(combo?.name)) duplicateLegacyNames.add(combo?.name)
    else legacyByName.set(combo?.name, combo)
  })
  duplicateLegacyNames.forEach(name => legacyByName.delete(name))
  const validIds = existing.map(combo => Number(combo?.id)).filter(id => Number.isInteger(id) && id > 0)
  let nextId = Math.max(0, ...validIds) + 1
  const usedIds = new Set()

  const current = [...existing]
  let addedCombination = false
  definitions.forEach(definition => {
    const { name, attributeSelections } = definition
    const key = attributeSelectionKey(attributeSelections)
    const combo = existingBySelection.get(key) || legacyByName.get(name)
    let id = Number(combo?.id)
    if (!Number.isInteger(id) || id <= 0 || usedIds.has(id)) {
      while (usedIds.has(nextId)) nextId += 1
      id = nextId
      nextId += 1
    }
    usedIds.add(id)

    if (combo) {
      combo.id = id
      combo.name = name
      combo.attributeSelections = attributeSelections.map(selection => ({ ...selection }))
      if (!Array.isArray(combo.unitConversions)) combo.unitConversions = []
      return
    }

    const newCombo = {
      id,
      name,
      attributeSelections: attributeSelections.map(selection => ({ ...selection })),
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
    existingBySelection.set(key, newCombo)
    addedCombination = true
  })
  if (addedCombination || existing.some(combo => !Number.isInteger(Number(combo?.id)) || Number(combo.id) <= 0)) {
    formData.attributeCombinations = current
  }
}, { immediate: true })

// 属性组合直接使用表单中的响应式对象，改动会保留在单据提交数据中。
const selectedAttributeCombinations = computed(() => {
  const bySelection = new Map(formData.attributeCombinations.map(combo => [
    attributeSelectionKey(combo?.attributeSelections), combo
  ]).filter(([key]) => key))
  return selectedAttributeCombinationDefinitions.value.map(definition => {
    const key = attributeSelectionKey(definition.attributeSelections)
    return bySelection.get(key) || formData.attributeCombinations.find(combo => (
      !attributeSelectionKey(combo?.attributeSelections) && combo?.name === definition.name
    ))
  }).filter(Boolean)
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
  if (!canCreateUnit.value) return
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
  if (!canEditAttribute.value) return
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
  if (!canDeleteAttribute.value) return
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
  if (!canEditAttribute.value) return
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
  if (!canDeleteAttribute.value) return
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
  if (!canCreateAttribute.value) return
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
  if (!canCreateAttribute.value) return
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
  if (!userStore.hasPerm(`${permissionPrefix.value}.${product?.id ? 'edit' : 'create'}`)) return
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

  attributesList.value.forEach(attr => {
    attr.selected = false
    attr.options.forEach(option => { option.selected = false })
  })
  legacyAttributeSelectionWarning.value = false

  const restoreSelection = selection => {
    const attribute = attributesList.value.find(attr => String(attr.id) === String(selection?.attributeId))
    const option = attribute?.options.find(item => String(item.id) === String(selection?.optionId))
    if (!attribute || !option) return false
    attribute.selected = true
    option.selected = true
    return true
  }

  const legacyCombinations = []
  combinations.forEach(combo => {
    const selections = Array.isArray(combo?.attributeSelections) ? combo.attributeSelections : []
    if (selections.length) {
      selections.forEach(restoreSelection)
      return
    }
    legacyCombinations.push(combo)
  })
  if (!legacyCombinations.length) return

  // 旧数据只有拼接名称。只有当所有组合能唯一对应到一组维度时才自动恢复。
  const rows = legacyCombinations.map(combo => String(combo?.name || '').split(' / ').map(part => part.trim()))
  const columnCount = rows[0]?.length || 0
  if (!columnCount || rows.some(row => row.length !== columnCount || row.some(part => !part))) {
    legacyAttributeSelectionWarning.value = true
    return
  }

  const candidatesByPosition = Array.from({ length: columnCount }, (_, position) => (
    attributesList.value
      .map((attribute, index) => ({ attribute, index }))
      .filter(({ attribute }) => rows.every(row => (
        attribute.options.some(option => option.name === row[position])
      )))
  ))
  const mappings = []
  const findMappings = (position, lastIndex, selected) => {
    if (mappings.length > 1) return
    if (position === columnCount) {
      mappings.push([...selected])
      return
    }
    candidatesByPosition[position].forEach(candidate => {
      if (candidate.index <= lastIndex) return
      findMappings(position + 1, candidate.index, [...selected, candidate.attribute])
    })
  }
  findMappings(0, -1, [])

  if (mappings.length !== 1) {
    legacyAttributeSelectionWarning.value = true
    return
  }

  mappings[0].forEach((attribute, position) => {
    attribute.selected = true
    const names = new Set(rows.map(row => row[position]))
    attribute.options.forEach(option => { option.selected = names.has(option.name) })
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
  if (!canSave.value) return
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
  if (!canSave.value || !canCreateProduct.value) return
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
  inset: 0;
  padding: 0;
  background: rgba(15, 23, 42, 0.42);
  backdrop-filter: blur(6px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 1000;
  animation: product-modal-fade-in 0.24s ease-out;
}

.modal-container {
  --product-accent: #0f9f84;
  --product-accent-dark: #0b6e5b;
  --product-mint: #ecfdf7;
  --product-mint-strong: #d1fae5;
  --product-border: #e2e8f0;
  --product-border-strong: #cbd5e1;
  --product-muted: #64748b;
  --product-text: #0f172a;
  width: min(1160px, 100%);
  height: min(860px, 100dvh);
  max-height: 100dvh;
  background: #f1f5f9;
  border-radius: 0;
  box-shadow: 0 28px 80px -12px rgba(15, 23, 42, 0.28), 0 0 0 1px rgba(15, 23, 42, 0.06);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  color: var(--product-text);
  font-size: 14px;
  text-align: left;
  animation: product-modal-slide-in 0.28s cubic-bezier(0.22, 1, 0.36, 1);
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
  gap: 16px;
  padding: 12px 18px;
  background: #ffffff;
  border-bottom: 1px solid var(--product-border);
  flex-shrink: 0;
}

.modal-heading {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.modal-icon-badge {
  width: 38px;
  height: 38px;
  border-radius: 12px;
  background: linear-gradient(135deg, #10b981 0%, #0f9f84 100%);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 6px 14px rgba(15, 159, 132, 0.25);
}

.modal-title-group {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.modal-title-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.modal-title {
  font-size: 17px;
  font-weight: 700;
  color: var(--product-text);
  letter-spacing: -0.01em;
  margin: 0;
}

.modal-subtitle {
  margin: 0;
  color: var(--product-muted);
  font-size: 12px;
}

.product-code {
  max-width: 180px;
  padding: 2px 10px;
  border: 1px solid var(--product-mint-strong);
  border-radius: 999px;
  background: var(--product-mint);
  color: var(--product-accent-dark);
  font-size: 12px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.btn-close {
  color: var(--product-muted);
  background: #f8fafc;
  border: 1px solid transparent;
  cursor: pointer;
  padding: 0;
  width: 34px;
  height: 34px;
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  transition: all 0.2s cubic-bezier(0.22, 1, 0.36, 1);
}

.btn-close:hover {
  background: #fee2e2;
  color: #e11d48;
  transform: rotate(90deg);
}

/* 双栏工作区：左侧导航固定，右侧表单独立滚动 */
.modal-workspace {
  flex: 1;
  min-height: 0;
  display: flex;
  overflow: hidden;
}

.modal-sidebar {
  width: 220px;
  flex-shrink: 0;
  padding: 16px 8px;
  background: #ffffff;
  border-right: 1px solid var(--product-border);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 16px;
  overflow-y: auto;
}

.modal-navigation {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.section-link {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 10px 12px;
  text-align: left;
  font-size: 13.5px;
  line-height: 20px;
  color: var(--product-muted);
  cursor: pointer;
  border: none;
  border-radius: 12px;
  background: transparent;
  white-space: nowrap;
  transition: all 0.2s cubic-bezier(0.22, 1, 0.36, 1);
}

.section-link:hover {
  color: var(--product-text);
  background: #f8fafc;
}

.section-link.active {
  color: var(--product-accent-dark);
  font-weight: 600;
  background: var(--product-mint);
}

.section-link.active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 9px;
  bottom: 9px;
  width: 3.5px;
  border-radius: 0 4px 4px 0;
  background: var(--product-accent);
}

.section-link-icon {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: #f8fafc;
  color: var(--product-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  font-size: 11px;
  font-weight: 700;
  transition: all 0.2s cubic-bezier(0.22, 1, 0.36, 1);
}

.section-link.active .section-link-icon {
  background: #ffffff;
  color: var(--product-accent);
  box-shadow: 0 2px 6px rgba(15, 159, 132, 0.16);
}

.section-link-label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.section-count {
  padding: 1px 7px;
  border-radius: 999px;
  background: #e2e8f0;
  color: #334155;
  font-size: 11px;
  font-weight: 600;
  line-height: 18px;
  flex-shrink: 0;
}

.section-link.active .section-count {
  background: var(--product-accent);
  color: #ffffff;
}

.section-dot {
  width: 7px;
  height: 7px;
  flex-shrink: 0;
  border-radius: 50%;
  background: #cbd5e1;
}

.section-dot.done {
  background: var(--product-accent);
  box-shadow: 0 0 0 3px var(--product-mint-strong);
}

.sidebar-summary {
  padding: 14px;
  border-radius: 14px;
  background: linear-gradient(160deg, #f8fafc 0%, #f1f5f9 100%);
  border: 1px solid var(--product-border);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.summary-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: var(--product-muted);
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.03em;
}

.summary-progress-value {
  color: var(--product-accent-dark);
}

.summary-progress-bar {
  height: 5px;
  border-radius: 999px;
  background: #e2e8f0;
  overflow: hidden;
}

.summary-progress-fill {
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #10b981, #0f9f84);
  transition: width 0.35s cubic-bezier(0.22, 1, 0.36, 1);
}

.summary-metrics {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}

.summary-metric {
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid rgba(226, 232, 240, 0.8);
  border-radius: 10px;
  background: #ffffff;
}

.summary-metric-label {
  margin-bottom: 2px;
  color: var(--product-muted);
  font-size: 11px;
}

.summary-metric-value {
  overflow: hidden;
  color: var(--product-text);
  font-size: 14px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.summary-value-active {
  color: var(--product-accent-dark);
}

/* 内容区 */
.modal-body {
  flex: 1;
  min-width: 0;
  min-height: 0;
  padding: 22px 24px 36px;
  overflow-y: auto;
  overflow-anchor: none;
  scroll-padding-block: 20px;
  scrollbar-width: thin;
  scrollbar-color: #cbd5e1 transparent;
  overscroll-behavior: contain;
}

.form-section {
  display: flex;
  flex-direction: column;
  gap: 16px;
  scroll-margin-top: 20px;
}

.form-section + .form-section {
  margin-top: 18px;
}

.form-section-title {
  margin: 0;
  color: var(--product-text);
  font-size: 15px;
  font-weight: 700;
  line-height: 22px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 18px;
}

.card-header-left {
  display: flex;
  align-items: center;
  gap: 10px;
}

.card-title-accent {
  width: 4px;
  height: 16px;
  flex-shrink: 0;
  border-radius: 999px;
  background: var(--product-accent);
}

.card-header-desc {
  color: #94a3b8;
  font-size: 12px;
}

.card-header-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}

.card-section-heading > .form-section-title {
  margin: 0;
}

.card-section-heading > .form-section-title::before {
  content: '';
  display: inline-block;
  width: 4px;
  height: 16px;
  margin-right: 10px;
  border-radius: 999px;
  background: var(--product-accent);
  vertical-align: -2px;
}

.form-card {
  min-width: 0;
  padding: 22px 24px;
  border: 1px solid rgba(226, 232, 240, 0.9);
  border-radius: 16px;
  background: #ffffff;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04), 0 4px 14px rgba(15, 23, 42, 0.025);
  transition: border-color 0.2s, box-shadow 0.2s;
}

.form-card:hover {
  border-color: var(--product-border-strong);
}

.store-status-row,
.store-field,
.status-field {
  display: flex;
  align-items: center;
  gap: 12px;
}

.store-status-row {
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 16px;
  margin-bottom: 18px;
  border: 1px solid var(--product-border);
  border-radius: 12px;
  background: #f8fafc;
}

.store-field {
  min-width: 0;
  flex: 1;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}

.store-field-header {
  display: flex;
  align-items: center;
  gap: 10px;
}

.field-label {
  flex-shrink: 0;
  font-size: 12.5px;
  font-weight: 600;
  line-height: 20px;
  color: #334155;
}

.quick-link-btn {
  padding: 0;
  border: none;
  background: transparent;
  color: var(--product-accent);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
}

.quick-link-btn:hover {
  color: var(--product-accent-dark);
  text-decoration: underline;
}

.status-field {
  flex-shrink: 0;
  gap: 10px;
  padding: 6px 10px 6px 12px;
  border: 1px solid var(--product-border);
  border-radius: 999px;
  background: #ffffff;
}

.ui-switch {
  position: relative;
  width: 40px;
  height: 22px;
  padding: 0;
  border: none;
  border-radius: 999px;
  background: #cbd5e1;
  cursor: pointer;
  transition: background 0.22s cubic-bezier(0.22, 1, 0.36, 1);
  flex-shrink: 0;
}

.ui-switch.checked {
  background: var(--product-accent);
}

.ui-switch-thumb {
  position: absolute;
  top: 2.5px;
  left: 2.5px;
  width: 17px;
  height: 17px;
  border-radius: 50%;
  background: #ffffff;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.2);
  transition: transform 0.22s cubic-bezier(0.34, 1.56, 0.64, 1);
}

.ui-switch.checked .ui-switch-thumb {
  transform: translateX(18px);
}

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

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--product-muted);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}

.status-pill::before {
  content: '';
  width: 6px;
  height: 6px;
  flex-shrink: 0;
  border-radius: 50%;
  background: currentColor;
}

.status-pill.active {
  color: var(--product-accent-dark);
}

.basic-fields {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-top: 0;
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
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12.5px;
  font-weight: 600;
  line-height: 18px;
  color: #334155;
  text-align: left;
}

.required::after {
  content: '*';
  color: #e11d48;
  font-weight: 700;
}

.form-input,
.form-select,
.form-textarea {
  width: 100%;
  min-width: 0;
  height: 40px;
  padding: 0 13px;
  border: 1px solid var(--product-border);
  border-radius: 10px;
  background: #f8fafc;
  color: var(--product-text);
  font-size: 13.5px;
  outline: none;
  transition: border-color 0.2s, box-shadow 0.2s;
  font-family: inherit;
}

.form-input:hover:not(:disabled),
.form-select:hover:not(:disabled) {
  border-color: var(--product-border-strong);
  background: #ffffff;
}

.form-input:focus,
.form-select:focus,
.form-textarea:focus {
  border-color: var(--product-accent);
  background: #ffffff;
  box-shadow: 0 0 0 3.5px rgba(15, 159, 132, 0.16);
}

.form-input::placeholder,
.form-textarea::placeholder {
  color: #94a3b8;
}

.form-select {
  appearance: none;
  padding-right: 34px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='15' height='15' viewBox='0 0 24 24' fill='none' stroke='%2364748b' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");
  background-position: right 11px center;
  background-repeat: no-repeat;
  cursor: pointer;
}

.form-select:disabled {
  color: #94a3b8;
  cursor: not-allowed;
  opacity: 0.6;
  background-color: #f1f5f9;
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
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 6px 13px;
  border: 1px solid var(--product-border);
  border-radius: 999px;
  background: #ffffff;
  cursor: pointer;
  font-size: 13px;
  font-weight: 500;
  color: #334155;
  user-select: none;
  transition: all 0.18s cubic-bezier(0.22, 1, 0.36, 1);
}

.checkbox-item input[type="checkbox"] {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  padding: 0;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

.checkbox-item:hover {
  border-color: var(--product-accent);
  color: var(--product-accent-dark);
  transform: translateY(-1px);
}

.checkbox-item.selected {
  border-color: var(--product-accent);
  background: var(--product-mint);
  color: var(--product-accent-dark);
  box-shadow: 0 2px 6px rgba(15, 159, 132, 0.12);
}

.check-circle {
  width: 15px;
  height: 15px;
  border: 1.5px solid #cbd5e1;
  border-radius: 50%;
  background: #ffffff;
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: all 0.18s cubic-bezier(0.22, 1, 0.36, 1);
}

.checkbox-item.selected .check-circle {
  border-color: var(--product-accent);
  background: var(--product-accent);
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
  padding: 14px 18px 6px;
  border-top: 1px solid var(--product-border);
  background: #ffffff;
}

.form-completion {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  border-radius: 999px;
  background: #fffbeb;
  color: #d97706;
  font-size: 12.5px;
  font-weight: 600;
  line-height: 15px;
  white-space: nowrap;
}

.form-completion.complete {
  background: var(--product-mint);
  color: var(--product-accent-dark);
}

.footer-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.btn-cancel,
.btn-save,
.btn-save-continue {
  height: 38px;
  padding: 0 18px;
  border: 1px solid transparent;
  border-radius: 10px;
  font-size: 13.5px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: background 0.2s, border-color 0.2s;
}

.btn-cancel {
  background: #ffffff;
  color: #334155;
  border-color: var(--product-border-strong);
}

.btn-cancel:hover {
  background: #f8fafc;
  color: var(--product-text);
}

.btn-save {
  min-width: 92px;
  background: linear-gradient(135deg, #10b981 0%, #0f9f84 100%);
  color: white;
  box-shadow: 0 4px 12px rgba(15, 159, 132, 0.28);
}

.btn-save:hover {
  background: linear-gradient(135deg, #10b981 0%, #0c8870 100%);
  transform: translateY(-1px);
  box-shadow: 0 6px 16px rgba(15, 159, 132, 0.36);
}

.btn-save-continue {
  border-color: var(--product-mint-strong);
  background: var(--product-mint);
  color: var(--product-accent-dark);
}

.btn-save-continue:hover {
  background: var(--product-mint-strong);
  border-color: #86efac;
}

.btn-save:disabled,
.btn-save-continue:disabled {
  border-color: #e2e8f0;
  background: #e2e8f0;
  color: #94a3b8;
  box-shadow: none;
  cursor: not-allowed;
  transform: none;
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
  background: var(--product-mint);
  color: var(--product-accent-dark);
  border: 1px solid var(--product-mint-strong);
  font-weight: 600;
}

.sub-section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.sub-section-title {
  margin: 0;
  color: #334155;
  font-size: 13px;
  font-weight: 600;
}

.unit-options {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.unit-tag {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-height: 34px;
  padding: 6px 15px;
  border: 1px solid var(--product-border);
  border-radius: 10px;
  font-size: 13px;
  line-height: 18px;
  font-weight: 500;
  color: #334155;
  background: #f8fafc;
  cursor: pointer;
  transition: all 0.18s cubic-bezier(0.22, 1, 0.36, 1);
  user-select: none;
}

.unit-tag:hover {
  border-color: var(--product-accent);
  color: var(--product-accent-dark);
  background: #ffffff;
  transform: translateY(-1px);
}

.unit-tag.active {
  border-color: var(--product-accent);
  background: var(--product-accent);
  color: #ffffff;
  font-weight: 600;
  box-shadow: 0 4px 10px rgba(15, 159, 132, 0.24);
}

.btn-add-unit {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  min-height: 34px;
  padding: 6px 13px;
  border: 1.5px dashed var(--product-border-strong);
  border-radius: 10px;
  background: transparent;
  color: var(--product-muted);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.18s cubic-bezier(0.22, 1, 0.36, 1);
}

.btn-add-unit:hover {
  border-color: var(--product-accent);
  color: var(--product-accent-dark);
  background: var(--product-mint);
}

/* 多单位换算样式 */
.conversion-section,
.divider-section {
  margin-top: 20px;
  padding-top: 20px;
  border-top: 1px dashed var(--product-border);
}

.conversion-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.conversion-card {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  border: 1px solid var(--product-border);
  border-radius: 12px;
  background: #f8fafc;
  transition: all 0.18s cubic-bezier(0.22, 1, 0.36, 1);
}

.conversion-card:hover {
  border-color: var(--product-border-strong);
  background: #ffffff;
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
  width: 28px;
  height: 28px;
  border: 1px solid var(--product-border);
  border-radius: 8px;
  background: #ffffff;
  color: #334155;
  font-size: 13px;
  font-weight: 700;
}

.conversion-unit {
  width: 110px;
  height: 34px;
  padding: 0 28px 0 13px;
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
  width: 88px;
  height: 34px;
  padding: 0 8px;
  background: white;
  text-align: center;
  font-variant-numeric: tabular-nums;
}

.conversion-base-unit {
  padding: 5px 12px;
  border-radius: 8px;
  background: var(--product-mint);
  color: var(--product-accent-dark);
  font-size: 13px;
  font-weight: 600;
}

.conversion-summary {
  margin-left: auto;
  padding: 4px 10px;
  border: 1px solid var(--product-border);
  border-radius: 999px;
  background: #ffffff;
  color: var(--product-muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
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

.btn-soft-accent {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 32px;
  padding: 0 13px;
  border: 1px solid var(--product-mint-strong);
  border-radius: 999px;
  background: var(--product-mint);
  color: var(--product-accent-dark);
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.18s cubic-bezier(0.22, 1, 0.36, 1);
  white-space: nowrap;
}

.btn-soft-accent:hover:not(:disabled) {
  border-color: #86efac;
  background: var(--product-mint-strong);
  transform: translateY(-1px);
}

.btn-soft-accent:disabled {
  opacity: 0.45;
  cursor: not-allowed;
  transform: none;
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

.variant-conversion-row .variant-conversion-delete {
  display: inline-flex;
  width: 28px;
  min-width: 28px;
  height: 28px;
  margin-left: 0;
  padding: 0;
  align-items: center;
  justify-content: center;
  border: 1px solid #fecdd3;
  border-radius: 8px;
  background: #fff1f2;
  color: #e11d48;
}

.variant-conversion-row .variant-conversion-delete:hover {
  border-color: #e11d48;
  background: #e11d48;
  color: #fff;
}

.variant-conversion-inherit-hint {
  color: #8b9ab0;
  font-size: 11px;
  white-space: nowrap;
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

.visually-hidden-checkbox {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  padding: 0;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}

.switch-toggle-group {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: #334155;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  user-select: none;
}

.ui-switch:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.ui-switch-sm {
  width: 34px;
  height: 19px;
}

.ui-switch-sm .ui-switch-thumb {
  top: 2.5px;
  left: 2.5px;
  width: 14px;
  height: 14px;
}

.ui-switch-sm.checked .ui-switch-thumb {
  transform: translateX(15px);
}

.btn-ghost-sm {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 10px;
  border: 1px solid var(--product-border);
  border-radius: 8px;
  background: #ffffff;
  color: #475569;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.18s cubic-bezier(0.22, 1, 0.36, 1);
}

.btn-ghost-sm:hover {
  border-color: var(--product-border-strong);
  background: #f8fafc;
  color: var(--product-text);
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 28px 20px;
  border: 1.5px dashed var(--product-border);
  border-radius: 12px;
  background: #f8fafc;
  color: var(--product-muted);
  font-size: 13px;
  text-align: center;
}

.empty-state-icon {
  display: flex;
  width: 38px;
  height: 38px;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--product-border);
  border-radius: 12px;
  background: #ffffff;
  color: #94a3b8;
}

.attr-empty-state {
  flex: 1;
  background: #ffffff;
}

.attribute-editor {
  display: grid;
  grid-template-columns: 210px minmax(0, 1fr);
  gap: 18px;
  margin: 0;
}

.attr-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--product-border);
  border-radius: 12px;
  background: #f8fafc;
}

.attr-panel-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--product-muted);
  font-size: 12px;
  font-weight: 600;
}

.attr-name-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.attr-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--product-border);
  border-radius: 10px;
  background: #ffffff;
  color: #334155;
  font-size: 13.5px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.16s cubic-bezier(0.22, 1, 0.36, 1);
}

.attr-item:hover {
  border-color: var(--product-accent);
}

.attr-item.checked {
  border-color: var(--product-accent);
  background: var(--product-mint);
  color: var(--product-accent-dark);
  font-weight: 600;
}

.attr-item-check {
  display: inline-flex;
  width: 16px;
  height: 16px;
  flex: 0 0 16px;
  align-items: center;
  justify-content: center;
  border: 1.5px solid var(--product-border-strong);
  border-radius: 5px;
  background: #ffffff;
  color: #ffffff;
}

.attr-item.checked .attr-item-check {
  border-color: var(--product-accent);
  background: var(--product-accent);
}

.attr-item-name {
  overflow: hidden;
  flex: 1;
  min-width: 0;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: text;
}

.attr-item-actions {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  opacity: 0;
  transition: opacity 0.15s;
}

.attr-item:hover .attr-item-actions,
.attr-item:focus-within .attr-item-actions {
  opacity: 1;
}

.micro-btn {
  display: inline-flex;
  width: 22px;
  height: 22px;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--product-muted);
  cursor: pointer;
  transition: all 0.15s;
}

.micro-btn:hover {
  background: rgba(15, 23, 42, 0.08);
  color: var(--product-text);
}

.micro-btn.danger:hover {
  background: #fff1f2;
  color: #e11d48;
}

.attr-option-groups {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.attribute-restore-warning {
  margin: 10px 0 0;
  padding: 9px 11px;
  border: 1px solid #f2d49a;
  border-radius: 8px;
  background: #fff9eb;
  color: #8a5a12;
  font-size: 12px;
  line-height: 1.5;
}

.attr-group-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  padding: 12px 14px;
  border: 1px solid var(--product-border);
  border-radius: 10px;
  background: #ffffff;
}

.attr-group-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  color: var(--product-text);
  font-size: 13px;
  font-weight: 600;
}

.attr-group-count {
  color: var(--product-muted);
  font-size: 11.5px;
  font-weight: 500;
}

.option-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.option-tag {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border: 1px solid var(--product-border);
  border-radius: 9px;
  background: #f8fafc;
  color: #334155;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  user-select: none;
  transition: all 0.16s cubic-bezier(0.22, 1, 0.36, 1);
}

.option-tag:hover {
  border-color: var(--product-accent);
  background: #ffffff;
}

.option-tag.checked {
  border-color: var(--product-accent);
  background: var(--product-accent);
  color: #ffffff;
  box-shadow: 0 3px 8px rgba(15, 159, 132, 0.22);
}

.option-del-btn {
  position: absolute;
  top: -6px;
  right: -6px;
  display: inline-flex;
  width: 17px;
  height: 17px;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 1.5px solid #ffffff;
  border-radius: 50%;
  background: #e11d48;
  color: #ffffff;
  font-size: 11px;
  opacity: 0;
  transform: scale(0.8);
  cursor: pointer;
  transition: all 0.16s;
}

.option-tag:hover .option-del-btn,
.option-tag:focus-within .option-del-btn {
  opacity: 1;
  transform: scale(1);
}

.btn-dashed-add {
  display: inline-flex;
  min-height: 34px;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 6px 13px;
  border: 1.5px dashed var(--product-border-strong);
  border-radius: 10px;
  background: transparent;
  color: var(--product-muted);
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  transition: all 0.18s cubic-bezier(0.22, 1, 0.36, 1);
}

.btn-dashed-add:hover {
  border-color: var(--product-accent);
  background: var(--product-mint);
  color: var(--product-accent-dark);
}

.option-add-button {
  min-height: 30px;
  padding: 4px 10px;
  font-size: 12.5px;
}

.attribute-summary-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 16px;
  padding: 12px 16px;
  border: 1px solid var(--product-mint-strong);
  border-radius: 12px;
  background: linear-gradient(90deg, var(--product-mint) 0%, #f8fafc 100%);
}

.summary-bar-text {
  display: flex;
  align-items: center;
  gap: 8px;
  color: #334155;
  font-size: 13px;
}

.summary-bar-text > svg {
  color: var(--product-accent);
}

.summary-bar-text strong {
  color: var(--product-accent-dark);
  font-size: 15px;
  font-variant-numeric: tabular-nums;
}

.btn-soft-accent {
  display: inline-flex;
  height: 32px;
  align-items: center;
  gap: 5px;
  padding: 0 13px;
  border: 1px solid var(--product-mint-strong);
  border-radius: 999px;
  background: var(--product-mint);
  color: var(--product-accent-dark);
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
  transition: all 0.18s cubic-bezier(0.22, 1, 0.36, 1);
}

.btn-soft-accent:hover:not(:disabled) {
  border-color: #86efac;
  background: var(--product-mint-strong);
  transform: translateY(-1px);
}

.btn-soft-accent:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.table-scroll {
  overflow-x: auto;
  border: 1px solid var(--product-border);
  border-radius: 12px;
  background: #ffffff;
  scrollbar-width: thin;
}

.data-table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 13px;
}

.data-table thead th {
  padding: 11px 14px;
  border-bottom: 1px solid var(--product-border);
  background: #f8fafc;
  color: var(--product-muted);
  font-size: 12px;
  font-weight: 600;
  text-align: left;
  white-space: nowrap;
}

.data-table tbody td {
  padding: 10px 14px;
  border-bottom: 1px solid #f1f5f9;
  color: var(--product-text);
  vertical-align: middle;
  transition: background 0.15s;
}

.data-table tbody tr:last-child td {
  border-bottom: 0;
}

.data-table tbody tr:hover td {
  background: #f8fafc;
}

.data-table tbody tr.row-disabled td {
  background: #fafafa;
  opacity: 0.52;
}

.data-table th.sticky-col,
.data-table td.sticky-col {
  position: sticky;
  left: 0;
  z-index: 2;
  border-right: 1px solid var(--product-border);
  background: #ffffff;
}

.data-table thead th.sticky-col {
  z-index: 3;
  background: #f8fafc;
}

.data-table tbody tr:hover td.sticky-col {
  background: #f8fafc;
}

.sku-name-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--product-text);
  font-weight: 600;
}

.sku-dot {
  width: 7px;
  height: 7px;
  flex: 0 0 7px;
  border-radius: 50%;
  background: var(--product-accent);
}

.row-disabled .sku-dot {
  background: var(--product-border-strong);
}

.btn-batch-pill {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-left: 6px;
  padding: 2px 8px;
  border: 1px solid var(--product-mint-strong);
  border-radius: 999px;
  background: var(--product-mint);
  color: var(--product-accent-dark);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.15s;
}

.btn-batch-pill:hover {
  border-color: var(--product-accent);
  background: var(--product-accent);
  color: #ffffff;
}

.currency-input-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.currency-prefix {
  position: absolute;
  left: 10px;
  color: #94a3b8;
  font-size: 12px;
  font-weight: 600;
  pointer-events: none;
}

.table-input {
  width: 100%;
  height: 34px;
  padding: 0 10px;
  border: 1px solid var(--product-border);
  border-radius: 8px;
  outline: none;
  background: #f8fafc;
  color: var(--product-text);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  transition: all 0.16s;
}

.currency-input-wrap .table-input {
  padding-left: 24px;
}

.table-input:hover {
  border-color: var(--product-border-strong);
  background: #ffffff;
}

.table-input:focus {
  border-color: var(--product-accent);
  background: #ffffff;
  box-shadow: 0 0 0 3px rgba(15, 159, 132, 0.16);
}

.table-switch-cell {
  text-align: center;
}

.variant-data-table {
  min-width: 620px;
}

.variant-attribute-select {
  width: 100%;
  min-width: 180px;
}

.variant-data-table .variant-attribute-select {
  min-width: 180px;
}

.variant-data-table .operation-column {
  width: 96px;
  min-width: 96px;
  text-align: center;
}

.variant-conversions {
  display: flex;
  min-width: 320px;
  flex-direction: column;
  align-items: flex-start;
  gap: 8px;
}

.variant-conversion-row {
  display: flex;
  flex-wrap: nowrap;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
}

.variant-conversion-row .eq-badge {
  width: 24px;
  height: 24px;
  font-size: 12px;
}

.variant-conversion-row .form-select {
  width: 86px;
  min-width: 86px;
  height: 32px;
  padding: 0 24px 0 8px;
  background-color: #ffffff;
  font-size: 12.5px;
}

.variant-conversion-row .form-input {
  width: 72px;
  min-width: 72px;
  height: 32px;
  padding: 0 6px;
  background: #ffffff;
  font-size: 12.5px;
  text-align: center;
}

.variant-settings-placeholder {
  color: #94a3b8;
  font-size: 13px;
}

.btn-row-delete {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  border: 1px solid #fecdd3;
  border-radius: 8px;
  background: #fff1f2;
  color: #e11d48;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.16s;
}

.btn-row-delete:hover {
  border-color: #e11d48;
  background: #e11d48;
  color: #ffffff;
}

@keyframes product-modal-fade-in {
  from { opacity: 0; }
  to { opacity: 1; }
}

@keyframes product-modal-slide-in {
  from { opacity: 0; transform: translateY(14px) scale(0.985); }
  to { opacity: 1; transform: translateY(0) scale(1); }
}

@media (max-width: 900px) {
  .modal-workspace {
    flex-direction: column;
  }

  .modal-sidebar {
    width: 100%;
    padding: 10px 14px;
    border-right: none;
    border-bottom: 1px solid var(--product-border);
    flex-direction: row;
    overflow-x: auto;
    overflow-y: hidden;
  }

  .modal-navigation {
    flex-direction: row;
    flex: 0 0 auto;
    gap: 6px;
    overflow: visible;
  }

  .section-link {
    width: auto;
    padding: 7px 12px;
  }

  .section-link.active::before,
  .section-link-icon {
    display: none;
  }

  .sidebar-summary {
    display: none;
  }

  .modal-body {
    padding: 16px;
  }
}

@media (max-width: 600px) {
  .modal-container {
    width: 100%;
    height: 100dvh;
    max-height: 100dvh;
    border-radius: 0;
  }

  .modal-header {
    padding: 12px 14px;
  }

  .modal-title {
    font-size: 17px;
  }

  .product-code {
    max-width: 100px;
  }

  .modal-navigation {
    gap: 4px;
  }

  .section-link {
    padding: 7px 10px;
    font-size: 12px;
  }

  .modal-body {
    padding: 16px;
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
    height: 36px;
    padding: 0 14px;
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
