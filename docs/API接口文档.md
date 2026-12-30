# API 接口文档

## 基础信息

- **Base URL**: `/api`
- **数据格式**: JSON
- **字符编码**: UTF-8
- **数据库**: SQLite 3
- **后端框架**: Flask + Python 3

### 通用请求约定

| Header | 必填 | 说明 |
|---|---|---|
| `Content-Type: application/json` | 是（JSON 请求） | 请求体编码 |
| `Cookie` | 浏览器自动携带 | 登录成功后由服务端 session 设置，前端不得自行构造身份 |
| `X-Client-Surface` | 否 | 客户端来源提示，如 `admin`、`touch`、`web`；仅用于操作日志归类 |
| `X-Client-Page` | 否 | 发起请求的前端页面路径；仅用于日志来源归类 |
| `X-Request-ID` | 否 | 调用方提供的请求关联编号；未提供时由服务端生成 |

`Username`、`Role` 请求头已停用，不能再作为身份或权限依据。业务单据中的
审核人、操作人和上传人统一从服务端 session 解析。前端请求需开启
`withCredentials`，同源部署无需额外配置；开发跨域来源通过 `CORS_ORIGINS`
环境变量声明。上述来源和关联请求头不是身份凭据，不参与登录认证或权限判断。

公司资质的游客读取接口 `GET /api/hr/qualifications/share/{token}` 是本模块的匿名例外：只按随机分享标识和数据库开关返回单个文件，游客页面不携带登录 Cookie。目录、文件管理及分享设置接口仍使用上述 Session 和后台权限校验，详见[第 21 章](#21-公司资质自定义文件与二维码分享)。

业务请求和返回默认使用 JSON。文件上传、下载和事件流使用各接口标注的内容类型。常见错误响应包含 `message` 或 `error`，前端可显示服务端返回的信息。

### 服务健康检查

`GET /api/health` 返回 `status`、`message` 和 `serverDate`。服务可用时 `status` 为 `ok`，`serverDate` 是服务端日期，格式为 `YYYY-MM-DD`。

### 公共单据表单调用约定

销售订单、销售退货、采购申请和采购进货页面统一使用
`src/components/admin/BusinessDocumentForm.vue`，由
`src/composables/documents/useBusinessDocument.js` 选择业务模块。界面复用不改变各单据的后端接口契约。

| `documentType` | 业务模块 | 新增/修改接口 | 主体与金额字段 | 打印模板业务类型 |
| --- | --- | --- | --- | --- |
| `sale` | `useSalesDocument.js` | `POST /api/orders`、`PUT /api/orders/{id}` | 客户；`discountAmount` 为折扣后金额，另有 `otherFees`、`currentPayment` | `sale` |
| `sale-return` | `useReturnDocument.js` | `POST /api/returns`、`PUT /api/returns/{id}` | 客户；`returnAmount`、`refundAmount`，核销金额为两者差额 | `return` |
| `purchase-order` | `usePurchaseOrderDocument.js` | `POST /api/purchase-orders`、`PUT /api/purchase-orders/{id}`、`POST /api/purchase-orders/{id}/audit` | 门店、申请日期、预计到货日期、逐行供应商；折后金额、其它费用、已付金额、付款方式、对公账户及需发票标记 | 仓库申请模式使用 `purchase`；采购订单页不提供打印入口 |
| `purchase` | `usePurchaseDocument.js` | `POST /api/stock-inbounds`、`PUT /api/stock-inbounds/{id}` | 按 `type` 切换商品、数量、单价和税额；关联采购单按明细供应商确认应付，独立入库使用结算类型 | `purchase` |

公共组件的 `action`（`create`、`edit`、`copy`、`view`）和 `documentId` 是前端路由参数，不是提交给这些业务接口的通用字段。销售复制使用 `/admin/sales/create?copyFrom=<id>`，读取源订单后按新增接口保存；新增/编辑/复制/查看不能代替服务端的审核状态或权限校验。

采购申请路由为 `/admin/purchase/orders/create`、`/admin/purchase/orders/edit/:id`、`/admin/purchase/orders/audit/:id` 和 `/admin/purchase/orders/:id`，对应本节的 `/api/purchase-orders` 接口。审核通过后，前端通过 `/api/purchase-orders/{id}/available-inbound` 读取可入库明细，再使用带 `purchaseOrderId`、`purchaseOrderItemId` 的入库请求创建采购入库单。

采购订单审核页统一处理普通采购订单、采购申请和独立入库待审核单。独立入库通过 `sourceType=warehouse-inbound` 读取 `GET /api/purchase-orders/inbound/{id}`，提交 `POST /api/purchase-orders/inbound/{id}/audit`。采购人员补齐供应商、价格和结算归属后审核，审核成功才写入库存并生成正式采购订单。退回时填写原因，仓库可按原单号修正独立单或采购申请后重提。

独立入库的采购审核请求支持 `purchaser`、`remark`、`paymentAmount`、`otherFees`、`currentPayment`、`invoiceRequired`、`paymentMethod`、`paymentAccountId`、`settlementAccount`。新单由仓库登记实收，审核前不产生库存、应付或银行流水。审核时 `settlementType: none` 只写库存，`pending_supplier` 按实收数量、供应商、单价和税额生成应付。公对公付款在审核事务内以 `purchase_order_payment` 为来源记账。付款余额不足整笔回滚，重复提交不重复入库。

采购入库申请列表每行提供打印入口，无入库批次的记录使用 `/admin/purchase/inbound/application/:id?print=1`，通过 `GET /api/purchase-orders/{id}` 读取申请单并以仓库申请模式只读打印，复用 `purchase` 模板；有入库批次时继续打印实际入库单。打印不保存、审核或新增入库数据。仓库可在实收入库列表点「登记收货」或「补充收货」，按次打印使用该批的 `/admin/purchase/inbound/:id?print=1`。

采购进货路由为 `/admin/purchase/inbound/create`、`/admin/purchase/inbound/edit/:id`、`/admin/purchase/inbound/:id`。采购入库列表的“新增独立入库”直接创建独立入库，不要求关联采购申请；独立其他入库由仓库先录入实收数量，供应商和采购单价在采购审核时补齐，也可继续通过采购订单关联入库。表单显示“单据来源”，采购订单关联单据保存为 `purchase-order` 并显示“采购订单”，独立采购入库保存为 `other` 并显示“其他入库”。独立入库可通过 `?productType=raw-material` 或 `?productType=finished-product` 指定商品类型；关联采购申请入库时，一张入库单载入所有仍有剩余数量的明细，明细可同时包含原材料和成品，并按每行 `productType` 校验和过账。查看路由带 `?print=1` 时，数据加载成功后打开打印模板选择器。采购入库列表读取 `GET /api/stock-inbounds?businessType=purchase`，按单据来源展示采购订单入库与其他入库，不混入生产完工入库。采购申请和采购入库是两类独立单据，不能互相替代接口。

「库存 → 产成品入库」入口为 `/admin/inventory/finished-product-inbounds`，编辑路径为 `/admin/inventory/finished-product-inbounds/:id/edit`，旧的列表及编辑链接继续跳转。`FinishedProductInboundList.vue` 复用 `StockRecordList.vue`，不向接口追加业务类型筛选，仍展示权限范围内的原材料及成品入库记录。按单据来源、商品类型和采购申请关联显示业务名称。

`documentModels.js` 的 `purchasePayload()` 根据表单 `type` 提交单据默认类型、`documentSource` 和每条明细的 `productType`。独立进货单以 `draft` 提交，由仓库登记实收量和批号，进入采购订单待审列表。采购审核通过时关联正式采购订单并入库。关联采购订单入库在保存时直接过账并更新采购明细实收数量，不再进入库存记录页二次审核。独立入库仍要求明细类型与表头一致；界面的 `quantity`、`goodsName` 分别转换为 `receivedQty`、`name`。原材料商品与库存来源分别为 `/api/raw-material-products`、`/api/stock-balances?type=raw-material`；成品对应 `/api/products`、`/api/stock-balances?type=finished-product`。保存入库成功后表单只读并清除会话草稿，幂等重试不重复创建单据或增加库存。

普通采购订单审核不产生供应商应付，审核通过时确认公对公实付。关联入库保存过账后，按实际数量、明细供应商、单价和税额确认应付，自动核销已付金额。独立入库须先由采购审核，选择 `none` 只增加库存，选择 `pending_supplier` 则需填写供应商和单价，审核时同时确认应付。

### 财务共用页面调用约定

供应商财务只保留 `/admin/finance/payables`（应付欠款）和 `/admin/finance/supplier-payments`（付款历史）两个主入口。页面复用不合并账务实体或权限：

| 页面组件/模式 | 主要读取接口 | 详情/录单 |
| --- | --- | --- |
| `Receivables.vue` / `receivable` | `GET /api/customers/receivables` | 客户欠款详情调用 `GET /api/customers/{id}/debt-details` |
| `Receivables.vue` / `payable` | `GET /api/suppliers/payables`、`GET /api/supplier-finance/options` | 供应商欠款详情调用 `GET /api/suppliers/{id}/debt-details` |
| `PaymentHistory.vue` / `receipt` | `GET /api/payment-receipts` | 原有收款单新增、修改、审核和反审核接口 |
| `PaymentHistory.vue` / `payment` | `GET /api/supplier-payments`、`GET /api/supplier-finance/options` | 供应商付款新增、修改、审核和反审核接口 |

欠款详情统一由 `views/admin/finance/DebtDetails.vue` 独立页面显示，路由为 `/admin/finance/debt-details/{type}/{id}`，`type` 为 `receivable/payable`；可通过 `name/storeId` 传入名称和门店范围，直接刷新或返回对应欠款列表。页面继续调用原客户/供应商对账接口，筛选、分页、排序、打印和导出契约不变。从欠款行发起录单，通过 `create=1`、`customerId/supplierId` 和 `storeId` 带入往来单位。供应商期初和预付款/贷项核销仍在应付欠款内处理。付款历史的 `tab=refund` 内嵌供应商退款，应付欠款的 `tab=reconciliation` 及供应商对账页面内嵌正式对账；分别调用原 `/api/supplier-refunds` 和 `/api/supplier-reconciliations` 接口。

旧前端地址 `/admin/finance/supplier-refunds`、`/admin/finance/supplier-reconciliations` 跳转到上述页签；`/admin/finance/supplier-statement/{id}` 及欠款列表的 `statementId` 链接转到共用欠款详情页面，不再打开弹窗。供应商详情继续要求应付页面权限及 `admin.finance.supplier_statement.read`，导出另需 `admin.finance.supplier_statement.export`；退款和正式对账沿用独立的查看/操作权限，仅有对应权限的账号可访问对应页签，但不能读取应付或付款数据。此次页面调整未新增或修改后端接口、数据库表，也不迁移历史余额或删除账务流水，所有财务写入仍执行版本、幂等和门店校验。

## 版本历史

- **v5.20** (2026-12-16，业务单号规则配置) - 系统设置支持自定义 12 类单据的字母前缀、日期组成、尾号位数及随机/总序号/当天序号方式；新建单据即时使用规则，历史编号不变
- **v5.19** (2026-10-28，公司资质自定义文件与二维码分享) - 新增资质目录、自定义标题/字段文件、分享设置与只读游客接口；明确默认关闭、稳定二维码链接、后台权限和数据库升级规则
- **v5.18** (2026-10-17，固固助手 AI 订单草稿修订) - 新增 `POST /api/ai/order-draft/revise`；摘要阶段将当前草稿和最近修改上下文交给 AI 理解，支持追问及白名单字段更新，服务端校验结果，仍由用户检查并保存订单
- **v5.17** (2026-10-17，固固助手（GuGu）服务器历史聊天与对话式订单整理) - 新增按用户隔离的历史聊天列表、读取、保存和删除接口；前端聊天自动保存、恢复后继续上下文；新增订单文字解析接口及字段确认流程，最终仍由用户在原订单页面检查并保存
- **v5.16** (2026-10-16，固固助手（GuGu）只读订单工具) - 聊天支持按权限调用订单列表和详情查询，复用原订单接口的门店范围；增加组合筛选、分页、后端汇总、工具调用次数限制及 `orderQueryUsed` 返回字段
- **v5.15** (2026-10-16，固固助手（GuGu）后台聊天与多服务商配置) - 新增 AI 状态、文字聊天、服务商配置读取、连接验证与启用、密钥清除接口；支持七类服务商预设和自定义 OpenAI 兼容接口，各服务商独立加密保存密钥，兼容旧 DeepSeek 配置
- **v5.14** (2026-10-11，供应商财务入口合并) - 应收/应付与收款/付款共用页面；应付汇总增加联系人字段，对账支持时间排序，付款响应补充锁期标记，统一退款账户选项字段；现有财务写入接口与权限编码保持不变
- **v5.13** (2026-10-07，采购第三阶段闭环) - 新增采购退货、供应商退款、正式对账快照与期间锁定；退货与销售退货保持独立
- **v5.12** (2026-10-06，采购第二阶段闭环) - 新增供应商付款草稿/审核/反审核、银行流水、独立预付款/贷项核销、采购发票登记与多来源分配、见票付款规则和私有附件接口
- **v5.11** (2026-10-06，采购第一阶段闭环) - 新增实际入库应付、独立入库供应商归属、采购费用归属、应付汇总/内部对账/期初/基础开票状态接口；增加版本、幂等和数据范围校验；不迁移旧 `suppliers.payable`
- **v5.10** (2026-10-06，独立入库供应商规则) - 独立其他入库不再选择供应商；有供应商的入库须关联采购订单，前后端均校验
- **v5.9** (2026-10-06，独立采购入库来源) - 新增持久化单据来源，采购入库列表开放独立入库并与生产完工入库分开筛选，库存台账按来源显示业务类型
- **v5.8** (2026-10-06，混合类型采购入库) - 关联采购入库一次载入全部未完成明细，支持同一单据混合原材料和成品并按行类型过账
- **v5.7** (2026-10-06，采购成品入库适配) - 采购进货表单按入库类型切换原材料/成品商品、库存和请求体；采购申请关联入库支持成品明细；入库列表同时展示两类入库记录
- **v5.6** (2026-10-05，采购申请与付款字段) - 新增采购订单查询、新建、编辑、删除、审核、反审核和可入库明细接口；采购明细支持逐行供应商、仓库、采购数量、可选单价和金额；新增采购人、制单人、付款金额、其它费用、结算账户、本次付款及应付汇总字段；明确采购申请、采购入库和库存审核的边界
- **v5.5** (2026-10-03，原材料出库流程完善) - 新增后台完整录入出库单接口；原材料出库草稿支持多行原材料和成品入库明细；后台修改不受触屏端原材料白名单限制；审核接口按明细批量扣减原材料库存并批量创建成品入库；补充触屏辅助输入与后台审核边界
- **v5.4** (2026-09-30，文档修订) - 补充公共录入组件与业务适配器的 API 对应关系；按当前实现修正入库草稿/审核、红冲、退货退款核销规则，无新增业务接口
- **v5.3** (2026-09-26) - 物流复制模板新增复制入口和账号头像绑定，订单详情新增订单信息复制入口
- **v5.2** (2026-09-26) - 物流复制字段配置新增服务器模板列表、模板新增/删除草稿和统一保存接口
- **v5.1** (2026-09-26) - 物流复制字段配置迁移到 SQLite，新增后台鉴权的配置读取和保存接口
- **v5.0** (2026-09-23) - 新增操作日志 API、筛选与清空权限；记录账号安全、角色权限及指定业务写操作，销售单日志使用单据编号
- **v4.9** (2026-09-23) - 页面访问权限归入对应业务权限栏目，销售订单访问并入订单操作，新增物流管理权限栏目
- **v4.8** (2026-09-22) - 后台路由权限细分到侧栏分支，按分支控制菜单显示和直接访问
- **v4.7** (2026-09-20) - 新增局域网 WebRTC 文件直传信令、确认和状态接口
- **v4.6** (2026-09-20) - 新增后台留言与审核通知 SSE 实时变化事件
- **v4.5** (2026-09-20) - 新增一对一留言、10MB 私有附件、未读状态和单据审核通知接口
- **v4.4** (2026-09-19) - 新增员工头像文件上传、替换和删除接口，历史 Base64 头像自动迁移为文件路径
- **v4.3** (2026-09-20) - 新增后台只读通讯录接口、部门折叠员工列表及最近活动在线状态
- **v4.2** (2026-09-19) - 新增部门配置接口、员工多部门关联、部门员工维护及最近活跃设备字段
- **v4.1** (2026-09-19) - 新增后台路由权限、登录设备会话、角色门店/仓库数据范围及前后端集中访问控制
- **v4.0** (2026-09-18) - 重构 session 登录、首次超级管理员初始化、账号、员工档案、权限组和触屏端后端鉴权
- **v3.4** (2026-09-17) - 新增打印模板数据库、模板 CRUD、默认模板和旧 localStorage 模板迁移接口
- **v3.3** (2026-09-16) - 下线旧 `/api/materials` 使用/生产流水接口并删除 `material_records`、旧 `remark_tags` 表
- **v3.2** (2026-09-16) - 新增库存流水查询接口，支持按物料、门店和仓库查询已审核入库与出库明细
- **v3.1** (2026-09-16) - 补充销售订单审核/反审核接口、审核人姓名解析及审核字段说明
- **v3.0** (2026-09-14) - 客户期初欠款与储值字段优化，新增 `initial_receivable_at` 和 `balance_at` 时间戳字段
- **v2.8** (2026-09-14) - 新增客户应收对账单详情接口，复用审核流水并支持商品级欠款分摊
- **v2.7** (2026-09-14) - 新增银行账户、银行卡图片上传及结算账户动态关联接口
- **v2.6** (2026-09-14) - 新增退货单草稿、修改、审核、反审核及客户应收和库存联动接口
- **v2.5** (2026-09-11) - 新增服务器路径配置、目录浏览和 NAS 检测报告动态扫描接口
- **v2.4** (2026-09-10) - 新增收款单、审核入账、反审核和客户应收联动接口
- **v2.3** (2026-09-08) - 新增供应商、入库单、库存余额与事务过账接口
- **v2.2** (2026-09-08) - 新增原材料商品档案接口，补充单位分组接口
- **v2.1** (2026-09-07) - 补充人事检测报告文件管理接口文档
- **v2.0** (2026-09-06) - 迁移至 SQLite 数据库，优化性能和并发支持
- **v1.0** (2026-08-30) - 初始版本，使用 JSON 文件存储

---

## 目录

1. [认证、账号、权限组与员工管理](#1-认证账号权限组与员工管理)
2. [门店管理](#2-门店管理)
3. [仓库管理](#3-仓库管理)
4. [商品管理](#4-商品管理)
5. [订单管理](#5-订单管理)
6. [运营商标签管理](#6-运营商标签管理)
7. [客户管理](#7-客户管理)
8. [原材料触屏出库](#8-原材料触屏出库)
9. [运费记录管理](#9-运费记录管理已移除)
10. [人事检测报告文件管理](#10-人事检测报告文件管理)
11. [供应商与入库管理](#11-供应商与入库管理)
12. [收款单与应收核销](#12-收款单与应收核销)
13. [退货单与客户应收、库存联动](#13-退货单与客户应收库存联动)
14. [银行账户与结算账户](#14-银行账户与结算账户)
15. [系统设置与服务器路径](#15-系统设置与服务器路径)
16. [打印模板管理](#16-打印模板管理)
17. [留言、附件与审核通知](#17-留言附件与审核通知)
18. [操作日志](#18-操作日志)
19. [物流复制字段配置](#19-物流复制字段配置)
20. [固固助手（GuGu）与 AI 配置](#20-固固助手gugu与-ai-配置)
21. [公司资质自定义文件与二维码分享](#21-公司资质自定义文件与二维码分享)
22. [Excel 导出模板与导出设置](#22-excel-导出模板与导出设置)

---

## 数据库性能优势

迁移至 SQLite 后的性能提升：

| 操作 | JSON 文件 | SQLite 数据库 | 提升倍数 |
|------|----------|--------------|---------|
| 订单查询 | ~200ms | ~10ms | **20x** |
| 按客户筛选 | ~500ms | ~5ms | **100x** |
| 按日期范围查询 | ~300ms | ~8ms | **37x** |
| 商品库存更新 | ~150ms | ~3ms | **50x** |
| 并发支持 | ❌ 不支持 | ✅ 支持 | ∞ |

**数据库索引**：
- `orders.status` - 按状态查询优化
- `orders.customer_id` - 按客户查询优化
- `orders.date` - 按日期查询优化
- `products.code` - 按商品编码查询优化
- `products.name` - 按商品名称查询优化
- `raw_material_products.code` - 按原材料编号查询优化
- `raw_material_products.name` - 按原材料名称查询优化
- `suppliers.supplier_code` - 供应商编号唯一索引
- `stock_inbounds.receipt_type/status/document_date` - 入库单列表筛选优化
- `stock_balances.product_type/product_id/warehouse_id` - 库存余额查询优化
- `stock_movements.product_type/product_id/warehouse_id/created_at` - 库存流水查询优化
- `bank_accounts.store_id/account_number` - 按门店查询并保证门店内账号唯一
- `print_templates.business_type/is_default` - 按业务类型加载默认打印模板

---

## 1. 认证、账号、权限组与员工管理

### 1.1 初始化状态
- **URL**: `/api/auth/bootstrap-status`
- **Method**: `GET`
- **权限**: 公开

系统判断是否存在“启用账号 + 启用权限组 + `full_access = 1`”的有效超级管理员。
只要不存在有效超级管理员，`setupRequired` 就返回 `true`，即使数据库中仍有普通
用户也允许重新创建超级管理员。

```json
{
  "success": true,
  "setupRequired": true,
  "reason": "missing_super_admin"
}
```

### 1.2 创建超级管理员
- **URL**: `/api/auth/bootstrap`
- **Method**: `POST`
- **权限**: 仅在没有有效超级管理员时开放

```json
{
  "displayName": "系统管理员",
  "username": "admin",
  "password": "至少8位密码",
  "confirmPassword": "至少8位密码"
}
```

接口在事务内再次检查有效超级管理员，防止并发创建多个初始超管。创建成功后
会同步创建一条同名空白员工档案并绑定账号，然后关闭初始化入口；如果最后一个
超级管理员被直接从数据库删除，入口会重新开放。

### 1.3 登录、退出和当前账号

| Method | URL | 说明 |
|---|---|---|
| `POST` | `/api/auth/login` | 使用账号密码登录并建立 session |
| `POST` | `/api/auth/logout` | 销毁当前 session |
| `GET` | `/api/auth/me` | 获取当前账号、权限组和权限快照 |
| `PUT` | `/api/auth/profile` | 修改当前账号姓名和头像地址 |
| `PUT` | `/api/auth/password` | 校验当前密码后修改密码 |

登录请求：

```json
{
  "username": "zhangsan",
  "password": "至少8位密码",
  "device": {
    "id": "浏览器本地生成的设备ID",
    "name": "Windows · Chrome",
    "timezone": "Asia/Shanghai"
  }
}
```

`device` 可省略。未提交设备名称时，后端会根据 `User-Agent` 生成浏览器和操作系统名称；IP 地址由服务端读取，启用可信代理头需要设置 `TRUST_PROXY_HEADERS=1`。

`GET /api/auth/me` 和登录成功响应中的 `user` 包含当前权限快照：

```json
{
  "id": 2,
  "employeeId": 1,
  "employeeNo": "E-0001",
  "username": "zhangsan",
  "displayName": "张三",
  "roleIds": [4, 7],
  "roles": [],
  "permissions": [
    "touch.order.read",
    "admin.route.sales.orders"
  ],
  "isSuperAdmin": false,
  "canAccessAdmin": true,
  "longSession": true,
  "allStores": false,
  "allWarehouses": false,
  "storeIds": [1, 2],
  "warehouseIds": [1, 3]
}
```

普通会话采用 7 天滑动有效期，具有任一 `longSession` 角色时采用 365 天滑动有效期。服务端最多每 5 分钟刷新一次 `last_seen_at` 和到期时间。角色、权限、账号状态或密码发生变更时会增加 `permission_version`；执行变更的当前会话会同步新版本，其他仍持有旧版本的会话在下一次请求时失效。

密码只保存 Werkzeug 哈希，任何列表和详情接口均不返回明文密码或密码哈希。

### 1.4 后台账号管理

| Method | URL | 说明 |
|---|---|---|
| `GET` | `/api/admin/users` | 查询账号列表 |
| `POST` | `/api/admin/users` | 创建账号、同步员工档案并绑定权限组 |
| `PUT` | `/api/admin/users/<user_id>` | 修改资料、状态并更新员工角色组 |
| `PUT` | `/api/admin/users/<user_id>/password` | 重置账号密码 |

以上接口仅允许超级管理员。系统禁止通过后台停用或移除最后一个有效超级管理员。
账号不再直接保存权限数组，实际权限通过账号绑定的员工档案，从
`employee_roles -> role_permissions` 汇总。

后台界面应优先通过员工档案接口开通账号，`/api/admin/users` 保留给账号级管理和兼容调用。创建账号时如果没有对应员工档案，服务端会自动创建同名员工档案。

### 1.5 权限目录与权限组

| Method | URL | 说明 |
|---|---|---|
| `GET` | `/api/admin/permissions` | 获取触屏端、后台路由、业务操作和操作日志权限目录 |
| `GET` | `/api/admin/roles` | 获取权限组、成员数和权限编码 |
| `POST` | `/api/admin/roles` | 创建权限组 |
| `PUT` | `/api/admin/roles/<role_id>` | 修改权限组、数据范围和权限 |
| `PUT` | `/api/admin/roles/<role_id>/members` | 使用员工 ID 更新角色组成员 |

内置 `super_admin` 权限组拥有 `full_access = 1`，不允许通过普通编辑接口修改。
权限组创建和修改请求支持 `canAccessAdmin` 与 `longSession` 两个布尔字段：
前者只控制是否允许进入后台，后者控制登录会话采用 365 天还是 7 天滑动续期。
两者均不改变 `full_access`，因此行政办公人员可以进入后台但不会成为超级管理员。
角色组成员来自员工档案。未开通账号的员工也可以先加入角色组；后续在员工档案中
开通账号后，会直接继承该员工已有的角色组和权限。
门店和仓库范围分别保存在 `role_stores`、`role_warehouses`。

创建或修改角色组的请求体：

```json
{
  "code": "sales_office",
  "name": "销售内勤",
  "description": "销售订单和客户资料维护",
  "status": "active",
  "canAccessAdmin": true,
  "longSession": false,
  "dataScope": "custom",
  "permissionCodes": [
    "admin.route.sales.orders",
    "touch.order.read",
    "admin.sales.order.create",
    "admin.sales.order.edit"
  ],
  "storeIds": [1, 2],
  "warehouseIds": [1]
}
```

`code` 仅在创建时使用，必须以小写字母开头且只能包含小写字母、数字和下划线。当前实际门店、仓库授权以 `storeIds`、`warehouseIds` 关联表为准；`dataScope` 作为范围策略元数据保留，不能单独替代范围 ID。

角色组成员更新：

```json
{
  "employeeIds": [1, 3, 8]
}
```

更新角色权限、范围或成员后，受影响账号的 `permission_version` 会增加，使其他旧会话中的权限快照失效。超级管理员组必须至少保留一名启用账号成员。

### 1.6 员工档案和可选登录账号

| Method | URL | 说明 |
|---|---|---|
| `GET` | `/api/admin/employees` | 查询员工列表和基础概览 |
| `GET` | `/api/admin/employees/<employee_id>` | 查询单个员工的完整档案和账号详情 |
| `GET` | `/api/admin/employees/export` | 按当前筛选条件导出完整员工档案 CSV |
| `POST` | `/api/admin/employees` | 创建员工档案，可同时开通账号 |
| `PUT` | `/api/admin/employees/<employee_id>` | 修改档案、密码和账号状态 |
| `DELETE` | `/api/admin/employees/<employee_id>` | 删除员工档案、登录账号、角色绑定和头像 |
| `POST` | `/api/admin/employees/<employee_id>/avatar` | 上传或替换员工头像 |
| `DELETE` | `/api/admin/employees/<employee_id>/avatar` | 删除员工头像及物理文件 |
| `DELETE` | `/api/admin/employees/<employee_id>/account` | 解绑并删除登录账号，保留员工档案 |

员工接口按 `admin.employee.*` 权限控制：查询员工列表使用 `admin.employee.read`；查询员工完整详情和导出使用
`admin.employee.detail`；创建使用 `admin.employee.create`；修改档案、账号、密码和头像使用 `admin.employee.edit`；删除员工、解绑账号和删除头像使用
`admin.employee.delete`。员工抽屉不配置权限组，角色组关系统一在“角色组管理”页面维护。没有填写
登录账号时只创建员工档案，账号状态为 `pending`。账号是员工档案的可选能力，
系统会保证每个账号都绑定一条员工档案，但允许员工档案没有账号。

员工档案创建和修改请求支持 `phone` 字段，用于保存员工手机号；员工列表响应会
返回 `phone`。绑定账号的员工还会返回 `lastLoginAt`、`lastActiveAt` 和
`lastActiveDevice`，未登录或未开通账号时为 `null`。`lastLoginAt` 表示最近一次
成功登录，`lastActiveAt` 表示最近一次被服务端记录的会话活动（最多每 5 分钟写入一次），员工列表应优先展示
最近活跃时间和设备信息。`position` 当前是员工档案级字段；员工属于多个部门时，
部门管理页修改职位会更新该员工的统一职位，不会为每个部门分别保存职位。

密码仅在创建账号或修改密码时通过 `password` 提交，服务端只保存不可逆哈希。
任何员工和账号查询接口都不会返回明文密码或密码哈希；需要修改密码时直接提交
新密码。

员工创建或修改请求的核心字段：

```json
{
  "displayName": "张三",
  "employeeNo": "E-0008",
  "phone": "13800001024",
  "departmentIds": [2, 3],
  "position": "销售内勤",
  "employmentStatus": "active",
  "employmentType": "正式",
  "hireDate": "2026-09-19",
  "username": "zhangsan",
  "password": "至少8位密码",
  "accountStatus": "active"
}
```

员工档案还支持页面“员工基本资料”中使用的完整字段。以下字段同时适用于
`POST` 和 `PUT`（服务端会按字段长度截断，空值保存为空字符串；日期字段使用
`YYYY-MM-DD`）：

| JSON 字段 | 含义 | 最大长度/格式 |
| --- | --- | --- |
| `displayName` | 姓名（必填） | 80 个字符 |
| `employeeNo` | 工号 | 40 个字符；留空时自动生成 `E-XXXX` |
| `phone` | 联系电话 | 30 个字符 |
| `idCard` | 身份证号码 | 40 个字符 |
| `gender` | 性别 | 20 个字符 |
| `nation` | 民族 | 30 个字符 |
| `birthDate` | 出生日期 | `YYYY-MM-DD` |
| `politicalStatus` | 政治面貌 | 40 个字符 |
| `maritalStatus` | 婚姻状况 | 30 个字符 |
| `healthStatus` | 身体状况 | 80 个字符 |
| `nativePlace` | 籍贯 | 120 个字符 |
| `educationLevel` | 文化水平 | 50 个字符 |
| `major` | 专业 | 100 个字符 |
| `graduationSchool` | 毕业学校 | 120 个字符 |
| `graduationDate` | 毕业时间 | `YYYY-MM-DD` |
| `workYears` | 工作年限 | 30 个字符 |
| `email` | 邮箱 | 120 个字符 |
| `currentAddress` | 家庭住址 | 300 个字符 |
| `residentialAddress` | 现住地址 | 300 个字符 |
| `emergencyContact` | 紧急联系人 | 80 个字符 |
| `emergencyPhone` | 紧急联系电话 | 30 个字符 |
| `employmentStatus` | 在职状态 | `active`、`probation`、`leave`、`resigned` |
| `employmentType` | 用工类型 | 30 个字符，默认“正式” |
| `hireDate` | 入职日期 | `YYYY-MM-DD` |

响应中的同名字段可直接用于详情页展示。兼容旧客户端时，服务端仍接受
`ethnicity`、`birthday`、`politicalOutlook`、`marital`、`health`、`education`、
`school` 和 `graduationTime`，新代码应使用上表中的标准字段名。

员工导出接口示例：

```text
GET /api/admin/employees/export?keyword=张三&departmentId=2&employmentStatus=active&accountStatus=active
```

所有查询参数均可省略；`keyword` 匹配姓名、工号、登录账号、手机号和部门名称，
`departmentId` 按员工任一部门匹配，两个状态参数按精确值筛选。接口返回带 UTF-8
BOM 的 `text/csv` 文件，列包含页面展示字段以及基本身份、教育背景、联系与紧急信息；
不会返回密码或密码哈希。

`departmentIds` 是员工部门关系的写入字段，数组第一项为主部门，其余为兼任部门；
传入空数组表示清空部门归属。响应中的 `departmentId` 是主部门 ID，`departments`
是完整部门对象数组，`department` 仅用于兼容旧页面的拼接显示文本，不应作为新的
写入字段。`departmentId` 仍可作为旧客户端的单部门兼容参数，但新客户端应统一使用
`departmentIds`。

`username` 留空时只保存员工档案。已有账号修改时，`password` 留空表示保持原密码；
提交非空 `password` 会重新生成密码哈希。解绑账号会删除 `users` 中的账号及其会话，
但不会删除员工档案、部门关系或角色组成员关系；解绑当前登录账号和最后一个有效
超级管理员账号会被拒绝。

头像不再通过员工 JSON 请求提交 Base64 数据。新建员工后，使用
`multipart/form-data` 调用头像接口，文件字段名为 `avatar`；支持 JPG、PNG、WebP、
GIF，最大 5MB。文件保存到 `uploads/employee-avatars/YYYY-MM/`，数据库中的
`employees.avatar_url` 和绑定账号的 `users.avatar_url` 只保存
`/uploads/employee-avatars/YYYY-MM/文件名` 路径。替换和删除头像时会同步清理旧的
物理文件；服务启动时会把历史 Base64 头像迁移到该目录。

上传头像响应示例：

```json
{
  "success": true,
  "message": "头像上传成功，旧头像已清理",
  "avatarUrl": "/uploads/employee-avatars/2026-09/employee_8_xxx.jpg",
  "employee": {}
}
```

员工列表中与登录状态相关的字段示例：

```json
{
  "phone": "13800001024",
  "lastLoginAt": "2026-09-19 09:04:00",
  "lastActiveAt": "2026-09-19 09:19:00",
  "lastActiveDevice": {
    "deviceName": "Windows · Chrome",
    "sessionKind": "admin",
    "browser": "Chrome",
    "operatingSystem": "Windows",
    "ipAddress": "172.17.0.1",
    "status": "active"
  }
}
```

### 1.6.1 部门配置与员工多部门关系

部门配置通过 `admin.department.*` 权限控制。员工可以同时属于多个部门，
部门关系与角色组关系相互独立；员工是否能访问后台、能看到哪些页面和数据，仍由
角色组权限及门店/仓库范围决定。

| Method | URL | 说明 |
|---|---|---|
| `GET` | `/api/admin/departments` | 查询部门列表及员工数量 |
| `POST` | `/api/admin/departments` | 新增部门 |
| `PUT` | `/api/admin/departments/<department_id>` | 修改部门名称、上级、状态和排序 |
| `DELETE` | `/api/admin/departments/<department_id>` | 删除没有员工且没有下级部门的部门 |

部门接口按 `admin.department.*` 权限控制：查询部门列表使用 `admin.department.read`；
新增、修改和删除分别使用 `admin.department.create`、`admin.department.edit` 和
`admin.department.delete`。为兼容员工管理页的部门筛选，拥有 `admin.employee.read`
的账号也可读取部门列表。部门页中为员工分配部门、移出部门或修改职位仍通过员工接口完成，
需要 `admin.employee.edit`。

新增或修改部门请求体：

```json
{
  "name": "财务部",
  "parentId": null,
  "status": "active",
  "sortOrder": 2
}
```

部门列表响应示例：

```json
{
  "success": true,
  "departments": [
    {
      "id": 2,
      "name": "财务部",
      "parentId": null,
      "status": "active",
      "sortOrder": 2,
      "employeeCount": 3,
      "createdAt": "2026-09-19 09:00:00",
      "updatedAt": "2026-09-19 09:00:00"
    }
  ]
}
```

部门状态只有 `active` 和 `disabled`。停用部门不能新分配员工，但修改已有员工时可以
暂时保留其原有停用部门；删除部门前必须同时满足没有员工、没有下级部门。部门管理页
向员工添加部门、从当前部门移除员工或修改员工职位，最终都通过
`PUT /api/admin/employees/<employee_id>` 提交完整的 `departmentIds`。

### 1.6.2 后台通讯录

- **URL**: `/api/admin/directory`
- **Method**: `GET`
- **权限**: 已登录且拥有后台访问能力

该接口用于后台顶栏通讯录，只返回启用部门以及在职、试用期或休假员工的公开联系
信息，不返回身份证、家庭住址、紧急联系人、账号权限等人事或安全字段。员工属于多个
部门时会出现在对应的多个部门中；没有有效部门归属的员工由前端归入“未分配部门”。

```json
{
  "success": true,
  "onlineWindowMinutes": 10,
  "departments": [
    {
      "id": 2,
      "name": "财务部",
      "parentId": null,
      "sortOrder": 2,
      "employeeCount": 3
    }
  ],
  "employees": [
    {
      "id": 8,
      "displayName": "张三",
      "avatarUrl": "",
      "phone": "13800001024",
      "position": "销售内勤",
      "departmentIds": [2, 3],
      "employmentStatus": "active",
      "online": true,
      "lastActiveAt": "2026-09-19 09:19:00"
    }
  ]
}
```

`online` 表示员工存在未撤销、未过期的登录会话，并且最近 10 分钟内有服务端记录的
活动。服务端最多每 5 分钟更新一次会话活动时间；没有登录账号、会话已失效或超过
在线窗口的员工返回 `false`。

### 1.7 登录设备和会话

| Method | URL | 说明 |
|---|---|---|
| `GET` | `/api/settings/login-devices` | 查询全部设备会话 |
| `POST` | `/api/settings/login-devices/<session_id>/revoke` | 撤销指定会话 |
| `DELETE` | `/api/settings/login-devices/<session_id>` | 删除会话历史记录 |

以上接口仅允许超级管理员。设备记录包含 `deviceName`、`sessionKind`、`browser`、`operatingSystem`、`timezone`、`ipAddress`、`createdAt`、`lastSeenAt`、`expiresAt`、`status` 和 `currentSession`。

`revoke` 保留审计记录并使会话失效；`DELETE` 会永久删除记录。撤销当前浏览器会话后，下一次需要认证的请求会返回 `401`。

查询响应示例：

```json
{
  "success": true,
  "data": [
    {
      "id": 12,
      "deviceName": "Windows · Chrome",
      "sessionKind": "admin",
      "browser": "Chrome",
      "operatingSystem": "Windows",
      "timezone": "Asia/Shanghai",
      "ipAddress": "172.17.0.1",
      "createdAt": "2026-09-19 13:38:00",
      "lastSeenAt": "2026-09-19 13:38:00",
      "expiresAt": "2027-09-19 13:38:00",
      "status": "active",
      "currentSession": true,
      "username": "zhangsan",
      "displayName": "张三"
    }
  ],
  "activeCount": 1
}
```

登录时建议为每台浏览器或触屏设备持久化唯一的 `device.id`。同一账号使用相同
`device.id` 再次登录时，服务端会更新原设备记录、替换 session token、刷新登录时间和
到期时间，不会重复新增一行；未提交 `device.id` 时，每次登录都会创建新的会话记录。
`sessionKind` 由当前账号是否拥有 `canAccessAdmin` 决定：有后台访问能力为 `admin`，否则为
`touch`，与当前打开的路由无关。角色或权限变化会通过 `permission_version` 让旧权限快照
失效；会话在重新登录或活动刷新时按最新能力更新类型和续期策略。`status` 可能为
`active`、`revoked` 或 `expired`。

### 1.8 权限和数据范围规则

权限能力分为三层：

1. `full_access`：仅内置超级管理员角色使用，拥有全部权限和全部数据范围。
2. `canAccessAdmin` + `admin.route.*`：前者允许进入后台，后者按业务权限栏目控制具体页面访问，侧栏大类在存在可访问分支时显示。
3. `touch.*`：控制触屏端按钮及对应后端操作接口。

同一员工加入多个启用角色组时：

- 权限编码取并集。
- 门店 ID、仓库 ID 分别取并集。
- 任一角色启用 `canAccessAdmin`，账号即可进入后台。
- 任一角色启用 `longSession`，账号使用 365 天滑动会话。
- 任一角色为 `full_access`，账号成为超级管理员且数据范围不受限制。

员工属于多个部门不会产生权限叠加或冲突；部门只描述组织归属，权限仍按员工加入的
角色组计算。一个角色组没有门店范围时不会覆盖另一个角色组已经授予的门店范围。

非超级管理员没有配置门店或仓库范围时，对应授权集合为空，不应回退为全部数据。

当前 `GET /api/orders` 和 `GET /api/orders/<id>` 已在后端按登录用户的门店范围过滤。前端销售列表只展示授权门店，授权门店数量大于 1 时显示门店滑块，等于 1 时隐藏滑块并直接展示该门店数据。

订单写操作、订单 SSE 事件和其他业务模块尚未全部接入门店/仓库范围强制校验。继续接入时必须在后端使用 `backend/utils/access_scope.py` 校验目标记录或查询结果，不能只依赖前端隐藏。

前端公共规则位于：

- `src/utils/accessControl.js`：权限判断、角色并集、门店/仓库选项和记录过滤。
- `src/utils/adminAccess.js`：后台大类权限与路由映射。

后端公共规则位于：

- `backend/utils/auth.py`：Session、当前用户、权限装饰器和权限版本。
- `backend/utils/access_scope.py`：角色范围读取、并集合并和查询结果过滤。
- `backend/utils/permission_catalog.py`：权限模块和权限编码目录。

### 1.9 已下线旧接口

旧 `/api/login`、`/api/users`、`/api/users/<username>/permissions` 等接口不再
注册。旧 `users.password`、`users.role`、`users.permissions` 表结构在 v4.0
迁移时直接删除，不保留旧用户数据。

---

## 2. 门店管理

### 2.1 获取所有门店
- **URL**: `/api/stores`
- **Method**: `GET`
- **说明**: 获取所有门店列表

**响应示例**:
```json
[
  {
    "id": 1,
    "code": "JY",
    "name": "绝缘",
    "status": "active",
    "remark": "",
    "color": "#FFF4D9",
    "textColor": "#333333",
    "created_at": "2026-08-30",
    "updated_at": "2026-08-30"
  }
]
```

### 2.2 获取单个门店
- **URL**: `/api/stores/<int:store_id>`
- **Method**: `GET`
- **说明**: 获取单个门店详情

**响应示例**:
```json
{
  "id": 1,
  "code": "JY",
  "name": "绝缘",
  "status": "active",
  "remark": "",
  "color": "#FFF4D9",
  "textColor": "#333333",
  "created_at": "2026-08-30",
  "updated_at": "2026-08-30"
}
```

### 2.3 创建门店
- **URL**: `/api/stores`
- **Method**: `POST`

**请求参数**:
```json
{
  "code": "ZG",
  "name": "中固",
  "status": "active",
  "remark": "备注信息",
  "color": "#E3F2FD",
  "textColor": "#1976D2"
}
```

**响应示例**:
```json
{
  "success": true,
  "store": {
    "id": 2,
    "code": "ZG",
    "name": "中固",
    "status": "active",
    "remark": "备注信息",
    "color": "#E3F2FD",
    "textColor": "#1976D2",
    "created_at": "2026-08-30",
    "updated_at": "2026-08-30"
  }
}
```

### 2.4 更新门店
- **URL**: `/api/stores/<int:store_id>`
- **Method**: `PUT`

**请求参数**:
```json
{
  "code": "ZG",
  "name": "中固新名称",
  "status": "inactive",
  "color": "#E3F2FD",
  "textColor": "#1976D2",
  "remark": "更新后的备注"
}
```

**响应示例**:
```json
{
  "success": true,
  "store": {
    "id": 2,
    "code": "ZG",
    "name": "中固新名称",
    "status": "inactive",
    "color": "#E3F2FD",
    "textColor": "#1976D2",
    "remark": "更新后的备注",
    "created_at": "2026-08-30",
    "updated_at": "2026-08-30"
  }
}
```

### 2.5 删除门店
- **URL**: `/api/stores/<int:store_id>`
- **Method**: `DELETE`

门店不存在时返回 `404`。门店关联了订单、客户或仓库时返回 `409`，响应中包含关联数量；其他业务数据的外键引用也会阻止删除并返回 `409`。不再使用的门店可通过更新接口将 `status` 设置为 `inactive`，保留历史数据。

**冲突响应示例（409）**:
```json
{
  "error": "门店已关联8条订单、9个客户、1个仓库，不能删除。如不再使用，请停用该门店。"
}
```

**响应示例**:
```json
{
  "success": true,
  "message": "删除成功"
}
```

---

## 3. 仓库管理

### 3.1 获取所有仓库
- **URL**: `/api/warehouses`
- **Method**: `GET`
- **Query参数**: `storeId` (可选) - 按门店ID筛选

分类的 `productCount` 统计关联的成品和原材料档案数，包括商品在库存设置中添加的分类关联。同一档案在同一仓库分类只计一次，空分类为 `0`。

**响应示例**:
```json
[
  {
    "id": 1,
    "code": "CK001",
    "name": "主仓库",
    "storeId": 1,
    "remark": "备注",
    "status": "active",
    "created_at": "2026-08-30",
    "updated_at": "2026-08-30",
    "categories": [
      {
        "id": 101,
        "name": "胶类",
        "code": "CAT101",
        "created_at": "2026-08-30",
        "productCount": 12
      }
    ]
  }
]
```

### 3.2 获取单个仓库
- **URL**: `/api/warehouses/<int:warehouse_id>`
- **Method**: `GET`

**响应示例**: 同上

### 3.3 新增仓库
- **URL**: `/api/warehouses`
- **Method**: `POST`

**请求参数**:
```json
{
  "code": "CK002",
  "name": "副仓库",
  "storeId": 1,
  "remark": "备注信息"
}
```

**响应示例**:
```json
{
  "id": 2,
  "code": "CK002",
  "name": "副仓库",
  "storeId": 1,
  "remark": "备注信息",
  "status": "active",
  "created_at": "2026-08-30",
  "updated_at": "2026-08-30",
  "categories": []
}
```

### 3.4 更新仓库
- **URL**: `/api/warehouses/<int:warehouse_id>`
- **Method**: `PUT`

**请求参数**:
```json
{
  "code": "CK002",
  "name": "副仓库更新",
  "storeId": 1,
  "remark": "更新备注",
  "status": "active"
}
```

**响应示例**: 返回更新后的仓库对象

### 3.5 删除仓库
- **URL**: `/api/warehouses/<int:warehouse_id>`
- **Method**: `DELETE`

仓库被订单、商品等业务数据通过外键引用时，返回 `409` 和 `error` 提示，保留仓库及其关联数据。

**响应示例**:
```json
{
  "message": "删除成功"
}
```

### 3.6 新增仓库分类
- **URL**: `/api/warehouses/<int:warehouse_id>/categories`
- **Method**: `POST`

新增成功返回 `201`。分类保存在仓库的 `categories` 中，新增、修改和删除分类会更新现有仓库记录，保留仓库 ID、创建时间及已有订单、商品的引用。

**请求参数**:
```json
{
  "name": "胶类",
  "code": "CAT101"
}
```

**响应示例**:
```json
{
  "id": 101,
  "name": "胶类",
  "code": "CAT101",
  "created_at": "2026-08-30",
  "productCount": 0
}
```

### 3.7 更新仓库分类
- **URL**: `/api/warehouses/<int:warehouse_id>/categories/<int:category_id>`
- **Method**: `PUT`

**请求参数**:
```json
{
  "name": "胶类更新",
  "code": "CAT102"
}
```

**响应示例**: 返回更新后的分类对象

### 3.8 删除仓库分类
- **URL**: `/api/warehouses/<int:warehouse_id>/categories/<int:category_id>`
- **Method**: `DELETE`

**响应示例**:
```json
{
  "message": "删除成功"
}
```

---

## 4. 商品管理

### 4.1 单位管理

单位统一存储在 `units` 表中，通过 `unit_type` 字段分为两组：

- `measurement`：计量单位，例如公斤、吨、件
- `packaging`：包装，例如无、桶装、纸箱、托盘、袋装

#### 4.1.1 获取全部单位分组
- **URL**: `/api/products/units`
- **Method**: `GET`
- **说明**: 同时返回计量单位和包装，两个数组相互独立

**响应示例**:
```json
{
  "measurements": [
    {
      "id": 1,
      "name": "公斤",
      "createdAt": "2026-08-30 12:00:00"
    }
  ],
  "packagings": [
    {
      "id": 20,
      "name": "桶装",
      "createdAt": "2026-09-08 09:00:00"
    }
  ]
}
```

#### 4.1.2 获取计量单位
- **URL**: `/api/products/units/measurements`
- **Method**: `GET`
- **说明**: 只返回 `unit_type=measurement` 的单位数组，商品与原材料录入弹窗使用此接口

**响应示例**:
```json
[
  {
    "id": 1,
    "name": "公斤",
    "createdAt": "2026-08-30 12:00:00"
  }
]
```

#### 4.1.3 获取包装列表
- **URL**: `/api/products/units/packagings`
- **Method**: `GET`
- **说明**: 只返回 `unit_type=packaging` 的包装数组

**响应示例**:
```json
[
  {
    "id": 20,
    "name": "无",
    "createdAt": "2026-09-08 09:00:00"
  },
  {
    "id": 21,
    "name": "桶装",
    "createdAt": "2026-09-08 09:00:00"
  }
]
```

#### 4.1.4 新增单位或包装
- **URL**: `/api/products/units`
- **Method**: `POST`

**请求参数**:
```json
{
  "name": "吨",
  "type": "measurement"
}
```

`type` 支持 `measurement` 和 `packaging`，未传时默认使用 `measurement`。

**响应示例**:
```json
{
  "success": true,
  "unit": {
    "id": 10,
    "name": "吨",
    "unit_type": "measurement",
    "createdAt": "2026-08-30 12:00:00"
  }
}
```

#### 4.1.5 删除单位或包装
- **URL**: `/api/products/units/<int:unit_id>`
- **Method**: `DELETE`

**响应示例**:
```json
{
  "success": true,
  "message": "删除成功"
}
```

### 4.2 属性管理

#### 4.2.1 获取所有属性
- **URL**: `/api/products/attributes`
- **Method**: `GET`

**响应示例**:
```json
[
  {
    "id": 1,
    "name": "颜色",
    "options": [
      {
        "id": 101,
        "name": "红色"
      },
      {
        "id": 102,
        "name": "蓝色"
      }
    ],
    "createdAt": "2026-08-30 12:00:00"
  }
]
```

#### 4.2.2 新增属性
- **URL**: `/api/products/attributes`
- **Method**: `POST`

**请求参数**:
```json
{
  "name": "尺寸"
}
```

**响应示例**:
```json
{
  "success": true,
  "attribute": {
    "id": 2,
    "name": "尺寸",
    "options": [],
    "createdAt": "2026-08-30 12:00:00"
  }
}
```

#### 4.2.3 更新属性
- **URL**: `/api/products/attributes/<int:attr_id>`
- **Method**: `PUT`

**请求参数**:
```json
{
  "name": "颜色更新",
  "options": [
    {
      "id": 101,
      "name": "红色"
    }
  ]
}
```

**响应示例**:
```json
{
  "success": true
}
```

#### 4.2.4 删除属性
- **URL**: `/api/products/attributes/<int:attr_id>`
- **Method**: `DELETE`

**响应示例**:
```json
{
  "success": true,
  "message": "删除成功"
}
```

#### 4.2.5 新增属性选项
- **URL**: `/api/products/attributes/<int:attr_id>/options`
- **Method**: `POST`

**请求参数**:
```json
{
  "name": "绿色"
}
```

**响应示例**:
```json
{
  "success": true,
  "option": {
    "id": 103,
    "name": "绿色"
  }
}
```

#### 4.2.6 删除属性选项
- **URL**: `/api/products/attributes/<int:attr_id>/options/<int:option_id>`
- **Method**: `DELETE`

**响应示例**:
```json
{
  "success": true,
  "message": "删除成功"
}
```

### 4.3 商品管理

#### 4.3.1 获取所有商品
- **URL**: `/api/products`
- **Method**: `GET`

**响应示例**:
```json
[
  {
    "id": 1,
    "code": "01",
    "name": "粘钢胶",
    "specification": "40kg/组",
    "category": 202,
    "unitId": 1,
    "enableMultiUnit": false,
    "notes": "",
    "enabled": true,
    "warehouseId": 2,
    "storeIds": [1],
    "warehouseCategories": {},
    "unitConversions": [],
    "enableAttributes": false,
    "attributeCombinations": [],
    "createdAt": "2026-08-30 08:32:03"
  }
]
```

#### 4.3.2 新增商品
- **URL**: `/api/products`
- **Method**: `POST`

**请求参数**:
```json
{
  "storeIds": [1, 2],
  "warehouseId": 1,
  "categoryId": 101,
  "name": "绝缘胶",
  "code": "001",
  "specification": "01",
  "notes": "备注",
  "unitId": 1,
  "enabled": true,
  "unitConversions": [
    {
      "fromUnitId": 2,
      "value": 10,
      "splits": []
    }
  ],
  "enableAttributes": true,
  "attributeCombinations": [
    {
      "id": 0,
      "name": "红色 / L码",
      "purchasePrice": 50,
      "wholesalePrice": 80,
      "retailPrice": 100,
      "barcode": "6901234567890",
      "enabled": true
    }
  ]
}
```

**响应示例**:
```json
{
  "success": true,
  "product": {
    "id": 2,
    "code": "001",
    "name": "绝缘胶",
    "specification": "01",
    "category": "",
    "unitId": 1,
    "notes": "备注",
    "enabled": true,
    "warehouseId": 1,
    "storeIds": [1, 2],
    "unitConversions": [],
    "enableAttributes": true,
    "attributeCombinations": [],
    "createdAt": "2026-08-30 12:00:00"
  }
}
```

#### 4.3.3 更新商品
- **URL**: `/api/products/<int:product_id>`
- **Method**: `PUT`

**请求参数**: 同新增商品

**响应示例**:
```json
{
  "success": true
}
```

#### 4.3.4 删除商品
- **URL**: `/api/products/<int:product_id>`
- **Method**: `DELETE`

**响应示例**:
```json
{
  "success": true,
  "message": "删除成功"
}
```

### 4.4 库存管理

#### 4.4.1 获取库存列表
- **URL**: `/api/products/inventory`
- **Method**: `GET`
- **说明**: 按登录账号的门店、仓库范围获取商品及正式库存。可以通过 `storeId`、`warehouseId` 缩小查询范围，也可以用 `activeStoresOnly=1` 只查询启用门店。
- `stock` 为兼容字段，和 `onHandQuantity` 一样表示在库量。`availableQuantity` 为在库量减去预占量。`stockByWarehouse` 返回第 11.10 节定义的分仓余额。

**响应示例**:
```json
[
  {
    "id": 1,
    "code": "01",
    "name": "粘钢胶",
    "specification": "40kg/组",
    "category": 202,
    "unitId": 1,
    "enableMultiUnit": false,
    "notes": "",
    "enabled": true,
    "warehouseId": 2,
    "storeIds": [1],
    "warehouseCategories": {},
    "unitConversions": [],
    "enableAttributes": false,
    "attributeCombinations": [],
    "createdAt": "2026-08-30 08:32:03",
    "stock": 100,
    "onHandQuantity": 100,
    "reservedQuantity": 10,
    "availableQuantity": 90,
    "stockByWarehouse": [
      {
        "productType": "finished-product",
        "productId": 1,
        "storeId": 1,
        "warehouseId": 2,
        "quantity": 100,
        "reservedQuantity": 10,
        "availableQuantity": 90
      }
    ],
    "minStock": 50,
    "maxStock": 1000,
    "inventoryUpdatedAt": "2026-08-30 12:00:00"
  }
]
```

#### 4.4.2 更新商品库存预警设置
- **URL**: `/api/products/inventory/<int:product_id>`
- **Method**: `PUT`
- **说明**: 保存最低和最高库存阈值。请求带 `stock` 时返回 `400`。实际库存通过业务单据更新。

**请求参数**:
```json
{
  "minStock": 50,
  "maxStock": 1000
}
```

**响应示例**:
```json
{
  "success": true,
  "message": "库存预警设置已保存"
}
```

#### 4.4.3 批量更新库存预警设置
- **URL**: `/api/products/inventory/batch`
- **Method**: `PUT`

**请求参数**:
```json
{
  "updates": [
    {
      "productId": 1,
      "minStock": 50,
      "maxStock": 1000
    },
    {
      "productId": 2,
      "minStock": 100,
      "maxStock": 2000
    }
  ]
}
```

**响应示例**:
```json
{
  "success": true,
  "message": "已更新 2 条库存预警设置"
}
```

#### 4.4.4 重置库存预警设置
- **URL**: `/api/products/inventory/<int:product_id>`
- **Method**: `DELETE`
- **说明**: 把商品的预警阈值设为零。

**响应示例**:
```json
{
  "success": true,
  "message": "库存预警设置已重置"
}
```

### 4.5 原材料商品档案

原材料商品档案与成品商品使用基本相同的字段结构，但存储在独立的
`raw_material_products` 表中。

> `/api/raw-material-products` 管理原材料的名称、编号、规格、单位等档案。
> 原材料数量由入库、出库审核和库存流水统一管理，不允许直接修改历史汇总值。

#### 4.5.1 获取原材料商品列表
- **URL**: `/api/raw-material-products`
- **Method**: `GET`
- **说明**: 按 ID 倒序返回全部原材料商品档案

**响应示例**:
```json
[
  {
    "id": 1,
    "code": "RM-001",
    "name": "环氧树脂",
    "specification": "E-44 / 20kg",
    "category": 101,
    "unitId": 1,
    "enableMultiUnit": false,
    "notes": "液体原料",
    "enabled": true,
    "warehouseId": 1,
    "storeIds": [1, 2],
    "warehouseCategories": {},
    "unitConversions": [],
    "enableAttributes": false,
    "attributeCombinations": [],
    "createdAt": "2026-09-08 09:00:00",
    "updatedAt": null
  }
]
```

#### 4.5.2 新增原材料商品
- **URL**: `/api/raw-material-products`
- **Method**: `POST`
- **说明**: 新建原材料商品档案，`name` 不能为空

**请求参数**:
```json
{
  "storeIds": [1, 2],
  "warehouseId": 1,
  "categoryId": 101,
  "name": "环氧树脂",
  "code": "RM-001",
  "specification": "E-44 / 20kg",
  "notes": "液体原料",
  "unitId": 1,
  "enableMultiUnit": false,
  "enabled": true,
  "warehouseCategories": {},
  "unitConversions": [
    {
      "fromUnitId": 2,
      "value": 20,
      "splits": []
    }
  ],
  "enableAttributes": false,
  "attributeCombinations": []
}
```

**响应示例（字段已精简）**:
```json
{
  "success": true,
  "product": {
    "id": 1,
    "code": "RM-001",
    "name": "环氧树脂",
    "specification": "E-44 / 20kg",
    "category": 101,
    "unitId": 1,
    "enableMultiUnit": false,
    "notes": "液体原料",
    "enabled": true,
    "warehouseId": 1,
    "storeIds": [1, 2],
    "warehouseCategories": {},
    "unitConversions": [],
    "enableAttributes": false,
    "attributeCombinations": [],
    "createdAt": "2026-09-08 09:00:00",
    "updatedAt": null
  },
  "rawMaterialProduct": {
    "id": 1,
    "name": "环氧树脂"
  }
}
```

`product` 和 `rawMaterialProduct` 指向同一条新建记录，实际两个字段都会返回完整对象；
上例仅为避免重复展示而精简 `rawMaterialProduct`。保留两个字段是为了兼容公共商品弹窗和原材料页面。

#### 4.5.3 更新原材料商品
- **URL**: `/api/raw-material-products/<int:product_id>`
- **Method**: `PUT`
- **说明**: 更新指定原材料商品，提交结构与新增接口相同

**响应示例（字段已精简）**:
```json
{
  "success": true,
  "product": {
    "id": 1,
    "name": "环氧树脂 E-44",
    "updatedAt": "2026-09-08 10:30:00"
  },
  "rawMaterialProduct": {
    "id": 1,
    "name": "环氧树脂 E-44"
  }
}
```

`product` 和 `rawMaterialProduct` 在更新接口中同样是同一条记录的完整对象。

#### 4.5.4 删除原材料商品
- **URL**: `/api/raw-material-products/<int:product_id>`
- **Method**: `DELETE`

**响应示例**:
```json
{
  "success": true,
  "message": "删除成功"
}
```

#### 4.5.5 字段说明

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `name` | string | 是 | 原材料名称 |
| `code` | string | 否 | 原材料编号 |
| `specification` | string | 否 | 规格型号 |
| `categoryId` / `category` | integer | 否 | 仓库分类 ID |
| `unitId` | integer | 否 | 计量单位 ID，关联 `units` 表 |
| `warehouseId` | integer | 否 | 默认仓库 ID |
| `storeIds` | array | 否 | 所属门店 ID 数组 |
| `enabled` | boolean | 否 | 是否启用，默认 `true` |
| `enableMultiUnit` | boolean | 否 | 是否启用多单位 |
| `unitConversions` | array | 否 | 多单位换算关系 |
| `warehouseCategories` | object | 否 | 仓库与分类的关联配置 |
| `enableAttributes` | boolean | 否 | 是否启用属性 |
| `attributeCombinations` | array | 否 | 属性、价格和条码组合 |
| `notes` | string | 否 | 备注 |

**前端调用关系**:

| 页面或组件 | 路由/模式 | 接口 |
|------------|-----------|------|
| `InventoryList.vue` | `/admin/inventory`、`finished-product`；旧 `/admin/products` 跳转至此 | `/api/products/inventory` 查询库存与档案；`/api/products` 新增、修改和删除档案 |
| `ProductFormModal.vue` | 根据路由或 `mode` 自动切换 | 上述对应接口 |
| `InventoryList.vue` | `/admin/inventory/materials`、`raw-material`；旧 `/admin/materials` 跳转至此 | `/api/raw-material-products` 维护档案；`/api/stock-balances`、`/api/stock-movements` 查询库存与流水 |
| `InventoryMovementModal.vue` | 原材料、成品模式的流水详情 | 库存列表通过 `/api/stock-movements` 分页查询，默认 20 条，可选 30、50 条 |

成品和原材料库存路由共用 `InventoryList.vue`，分别传入 `mode="finished-product"` 和 `mode="raw-material"`；
共用 `ProductFormModal.vue` 维护各自档案，不再提供独立入库按钮。成品模式保留商品属性及零售价格，
原材料模式按门店、仓库汇总真实余额和库存金额，并展示已审核出入库流水。
两个模式共用筛选、排序、分页、导出及单条/批量档案操作，切换模式时重置界面状态并隔离异步请求。
新增商品或原材料只保存档案，不增加库存；采购入库及原材料出库审核生成成品入库的接口保持不变。
成品库存页兼容原商品列表和成品库存任一访问权限，档案写操作仍要求 `admin.route.products.list`。
原材料库存页兼容 `admin.route.products.materials` 和 `admin.route.inventory.materials` 任一访问权限，
原材料档案写操作仍要求 `admin.route.products.materials`；仅有库存权限的账号保持只读。

---

### 4.6 库存盘点与仓库调拨审核

盘点与调拨采用“保存草稿、列表审核过账”的两步流程。创建或编辑只保存单据，不改变库存余额、不写库存流水；只有具备库存审核权限的用户在列表点击“审核”后才实际调整库存。审核与反审核都需提交当前 `version`。单据记录的 `attributeStockMerged` 用于固定属性库存合并口径，审核时服务端校验该口径仍有效。

| 模块 | 页面权限 | 审核/反审核权限 |
| --- | --- | --- |
| 库存盘点 | `admin.route.inventory.stocktakes` | `admin.inventory.stock_inbound.audit` |
| 仓库调拨 | `admin.route.inventory.transfers` | `admin.inventory.stock_inbound.audit` |

#### 4.6.1 库存盘点

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/inventory-stocktakes` | 查询当前数据范围内、未软删除的盘点单列表 |
| `GET` | `/api/inventory-stocktakes/options?storeId={id}&warehouseId={id}` | 查询指定仓库的成品/原材料库存选项及零库存商品，返回当前 `attributeStockMerged` |
| `POST` | `/api/inventory-stocktakes` | 创建待审核盘点单及选中明细；不调整库存 |
| `GET` | `/api/inventory-stocktakes/{id}` | 获取单据和完整明细；按 ID 读取时可查看已软删除单据 |
| `PUT` | `/api/inventory-stocktakes/{id}/items` | 保存待审核单的实盘数量、备注或追加明细；不调整库存 |
| `POST` | `/api/inventory-stocktakes/{id}/audit` | 审核并过账盘点差异 |
| `POST` | `/api/inventory-stocktakes/{id}/un-audit` | 反审核，按本单已过账差异追加冲回流水 |
| `POST` | `/api/inventory-stocktakes/bulk-delete` | 批量软删除；已审核单据需审核权限，删除不冲回库存 |

创建请求示例：

```json
{
  "storeId": 1,
  "warehouseId": 11,
  "documentDate": "2026-12-26",
  "remark": "月末抽盘",
  "requestKey": "unique-stocktake-save-key",
  "attributeStockMerged": false,
  "items": [
    { "productType": "finished-product", "productId": 30, "variantId": 2, "countedQuantity": 4, "bookQuantity": 3 }
  ]
}
```

`items` 为本次选中的盘点行；每行必须提供 `productType`、`productId`、`countedQuantity` 和录入时的 `bookQuantity`，分属性库存时按实际 `variantId` 定位。`requestKey` 用于安全重试，重复提交同一凭据和内容返回原单。创建响应为 `{ "success": true, "stocktake": ..., "created": true }`，新单状态为 `draft`。传 `postStock: true` 的旧式保存请求返回 `409`，须改为保存后再审核。

修改明细请求可包含 `version`、`attributeStockMerged`、`items`、`newItems` 和 `remark`。`items` 中用 `itemId` 指向现有行并提交 `countedQuantity`、可选 `bookQuantity`、`recount` 和 `remark`；`newItems` 使用与创建行相同的商品及数量字段。实盘数量可以为零。审核请求示例：

```json
{ "version": 1, "attributeStockMerged": false }
```

审核前要求所有行均有实盘数量。服务端按录入快照期间的库存移动计算差异，并拒绝与另一张后续已审核盘点单重叠的旧盘点。成功状态为 `audited`，明细返回 `appliedDifference`。反审核请求为 `{ "version": 2 }`；成功将状态恢复为 `draft`，清除当前应用差异值供重新审核，但原审核流水保留，并为非零差异追加 `source_type=stocktake_reversal` 的反向流水。库存不足等校验失败返回 `409`，事务不提交部分冲回。

批量删除请求：

```json
{ "ids": [21], "versions": { "21": 2 } }
```

`ids` 为 1～500 个盘点单 ID；可附版本映射用于并发检查。删除通过 `deleted_at/deleted_by` 隐藏列表记录，不删除明细或原/冲回库存流水，不改变当前库存。需要撤销库存时应先反审核，再删除。

#### 4.6.2 仓库调拨

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/warehouse-transfer-balances?storeId={id}&warehouseId={id}` | 查询指定调出仓库存及属性口径 |
| `GET` | `/api/warehouse-transfers` | 查询当前数据范围内、未软删除的调拨单列表；可用 `storeId` 缩小范围 |
| `GET` | `/api/warehouse-transfers/{id}` | 获取调拨单和明细；按 ID 读取时可查看已软删除单据 |
| `POST` | `/api/warehouse-transfers` | 创建待审核调拨单；只校验并保存来源库存快照，不改库存 |
| `POST` | `/api/warehouse-transfers/{id}/audit` | 审核，将库存从调出仓移至调入仓 |
| `POST` | `/api/warehouse-transfers/{id}/un-audit` | 反审核，按本单明细追加反向调拨流水 |
| `POST` | `/api/warehouse-transfers/{id}/delete` | 软删除单张单据 |
| `POST` | `/api/warehouse-transfers/bulk-delete` | 批量软删除，最多 200 张 |

创建请求包含 `storeId`、不同的 `sourceWarehouseId` 与 `destinationWarehouseId`、`documentDate`、唯一 `requestKey`、可选 `remark`、`attributeStockMerged` 和非空 `items`。明细使用来源库存 `balanceId`、正数 `quantity` 和可选 `remark`。服务端固定并保存所选属性库存口径及分配批次。新单返回 `status: "draft"` 和 `version`；保存不会弹出过账确认，也不会产生库存流水。

审核与反审核分别提交 `{ "version": 1 }`。审核仅处理 `draft` 单据；成功状态为 `posted`，在一个事务内更新调出/调入仓余额并写入两侧流水。反审核只冲回本调拨的明细，状态恢复为 `draft`；原调拨流水保留，同时追加 `source_type=warehouse_transfer_reversal` 的反向流水。重复的相同版本审核/反审核请求按幂等规则返回已处理结果。库存口径或余额发生冲突返回 `409`。

批量删除请求同样使用 `{ "ids": [2], "versions": { "2": 2 } }`。删除已审核调拨单须有审核权限，但只设置删除标记，从列表隐藏单据；调出/调入库存及所有历史流水保持不变。需撤销调拨库存时先反审核，再删除。

#### 4.6.3 审核流水与库存历史

审核单据写入 `stock_movements`；反审核不会改写或删除原流水，而是追加独立的冲回流水。删除单据不会删除任一流水，因此商品库存流水仍能查询原审核和冲回记录。相关查询见第 11.11 节。盘点数据表为 `inventory_stocktakes`、`inventory_stocktake_items`；调拨数据表为 `warehouse_transfers`、`warehouse_transfer_items`，由后端首次访问时自动建立或升级。

## 5. 订单管理

### 5.0 获取客户商品最近成交价

- **URL**: `/api/orders/history-price`
- **Method**: `GET`
- **权限**: `touch.order.read`
- **说明**: 按客户和商品查询销售订单中最近一次有效成交单价。接口按订单日期、订单 ID 倒序检查订单明细；没有历史成交价时返回 `price: null`。

**Query 参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `customerId` | integer | 是 | 客户 ID |
| `productId` | integer | 是 | 商品 ID |

**成功响应（找到历史价格）**:

```json
{
  "success": true,
  "price": 12.5,
  "orderNumber": "ZG20260923001",
  "orderDate": "2026-09-23 10:30"
}
```

**成功响应（没有历史价格）**:

```json
{
  "success": true,
  "price": null,
  "orderNumber": "",
  "orderDate": ""
}
```

销售订单录入组件选择商品后会自动调用此接口。若没有历史成交价，继续使用商品档案中的默认价格，不阻止录单。

### 5.1 获取所有订单
- **URL**: `/api/orders`
- **Method**: `GET`
- **权限**: 登录账号必须拥有 `touch.order.read`，超级管理员直接通过
- **数据范围**: 服务端只返回当前账号授权门店内的订单
- **说明**: 获取可见订单列表，新旧订单格式共存；返回结果包含订单包装和物流服务字段

门店范围来自当前账号所有启用角色组的 `storeIds` 并集。超级管理员不受限制；非超级管理员没有配置任何门店时返回空数组。历史订单优先读取 `store_id`，缺失时兼容使用旧 `type` 字段映射门店。

**响应示例（旧订单）**:
```json
[
  {
    "id": 11,
    "title": "",
    "status": "shipped",
    "type": 0,
    "store_id": 2,
    "date": "2026-07-14 14:41",
    "completed_date": "2026-07-20 17:56",
    "shipped_date": "2026-07-20 17:56",
    "order_client": "张杰订单",
    "receiver_name": "段洪强",
    "receiver_phone": "15527382584",
    "receiver_address": "湖北省武汉市江夏区光谷芯中心二期E区9栋",
    "goods_name": "碳纤维胶5公斤",
    "goods_weight": "5kg",
    "goods_quantity": "1件",
    "goods_packaging": "桶装",
    "logistics_service": ["送货上门+回单拍照回传"],
    "logistics_no": "无单号记录",
    "shipping_method": 0,
    "shipping_custom": "",
    "audit_state": 1,
    "remark": ""
  }
]
```

**响应示例（新订单 - 销售单）**:
```json
[
  {
    "id": 123,
    "type": 1,
    "status": "shipped",
    "audit_state": 1,
    "audit_by": "系统超管",
    "audit_date": "2026-09-16T10:30:00",
    "store_id": 1,
    "customer_id": 5,
    "warehouse_id": 2,
    "order_number": "ZG20260902001",
    "order_date": "2026-09-02",
    "date": "2026-09-02 10:30:00",
    
    "order_client": "武汉海威船舶",
    "contact_person": "段洪强",
    "contact_phone": "15527382584",
    "contact_address": "湖北省武汉市江夏区光谷芯中心二期E区9栋",
    "project_name": "海洋工程项目",
    "sales_person": "李四",
    "creator": "张三",
    
    "order_goods": [
      {
        "product_id": 10,
        "goods_name": "碳纤维胶",
        "spec": "5kg/桶",
        "unit": "桶",
        "warehouse_id": 2,
        "warehouse_name": "小仓库",
        "packages": 2,
        "quantity": 10,
        "price": 100.00,
        "tax_rate": 13,
        "tax_included_price": 113.00,
        "amount": 1000.00,
        "total_amount": 1130.00,
        "remark": "送客户做实验"
      },
      {
        "product_id": 15,
        "goods_name": "环氧树脂",
        "spec": "25kg/桶",
        "unit": "桶",
        "warehouse_id": 2,
        "warehouse_name": "小仓库",
        "packages": 1,
        "quantity": 25,
        "price": 50.00,
        "tax_rate": 13,
        "tax_included_price": 56.50,
        "amount": 1250.00,
        "total_amount": 1412.50,
        "remark": ""
      }
    ],
    
    "subtotal_amount": 2250.00,
    "tax_amount": 292.50,
    "total_amount": 2542.50,
    "discount_amount": 2542.50,
    "other_fees": 0,
    "should_receive": 2542.50,
    "current_payment": 2542.50,
    "current_debt": 0,
    "settlement_account": "武汉门店",
    
    "goods_name": "碳纤维胶 5kg/桶 x10、环氧树脂 25kg/桶 x25",
    "goods_weight": "35kg",
    "goods_quantity": "3件",
    "goods_packaging": "桶装",
    "logistics_service": "送货上门+回单拍照回传",
    "receiver_name": "段洪强",
    "receiver_phone": "15527382584",
    "receiver_address": "湖北省武汉市江夏区光谷芯中心二期E区9栋",
    
    "remark": "订单备注"
}
]
```

**包装和物流服务字段**:

- `goods_packaging`: 订单包装字符串，默认值为 `"无"`，可使用单位接口中的 `unit_type=packaging` 数据
- `logistics_service`: 物流服务字符串，默认值为 `"送货上门+回单拍照回传"`
- 为兼容历史数据，旧订单的 `logistics_service` 可能是数组，新订单保存为字符串

包装默认选项为：`无`、`桶装`、`纸箱`、`托盘`、`袋装`，也可以通过
`POST /api/products/units` 以 `type=packaging` 新增包装。

物流服务选项为：

1. `送货上门+回单拍照回传`
2. `送货上门+回单邮回`
3. `送货上门`
4. `用户自提`
5. `无`

订单表中对应的 SQLite 字段为 `goods_packaging TEXT` 和
`logistics_service TEXT`，两者保存的是字符值。

#### 5.1.1 订单实时事件
- **URL**: `/api/orders/events`
- **Method**: `GET`
- **响应类型**: `text/event-stream`
- **权限**: `touch.order.read`
- **说明**: 建立 SSE 长连接；订单变化时推送 `order-change` 事件，连接空闲时发送保活注释，断线后浏览器按 3 秒间隔自动重连

事件只用于通知客户端订单发生变化，页面应重新请求 `GET /api/orders` 获取经过门店范围过滤的最新列表。当前 SSE 连接已校验查看订单权限，但事件载荷尚未按门店范围拆分，不能把事件中的订单内容直接作为越权数据展示。

### 5.2 获取单个订单详情
- **URL**: `/api/orders/<int:order_id>`
- **Method**: `GET`
- **权限**: `touch.order.read`
- **数据范围**: 订单必须属于当前账号授权门店
- **说明**: 获取订单详细信息，用于订单编辑

**响应示例**: 同 5.1，返回单个订单对象。订单不存在或超出门店数据范围时统一返回 `404`，避免通过 ID 判断无权访问的数据是否存在。

### 5.3 创建订单（新销售单）
- **URL**: `/api/orders`
- **Method**: `POST`
- **权限**: 当前账号必须启用 `canAccessAdmin`，并拥有 `admin.sales.order.create`
- **说明**: 创建新订单（type=1），包含完整商品明细和财务信息

**请求参数**:
```json
{
  "type": 1,
  "storeId": 1,
  "customerId": 5,
  "warehouseId": 2,
  "orderNumber": "ZG20260902001",
  "orderDate": "2026-09-02",
  "contactPerson": "段洪强",
  "contactPhone": "15527382584",
  "contactAddress": "湖北省武汉市江夏区光谷芯中心二期E区9栋",
  "projectName": "海洋工程项目",
  "goodsPackaging": "桶装",
  "logisticsService": "送货上门+回单拍照回传",
  "salesPerson": "李四",
  "creator": "张三",
  "orderRemark": "订单备注",
  "taxRate": 13,
  "discountAmount": 2542.50,
  "otherFees": 0,
  "settlementAccount": "武汉门店",
  "currentPayment": 2542.50,
  "totalPackages": 3,
  
  "items": [
    {
      "productId": 10,
      "productName": "碳纤维胶",
      "spec": "5kg/桶",
      "unit": "桶",
      "warehouseId": 2,
      "packages": 2,
      "quantity": 10,
      "price": 100.00,
      "taxRate": 13,
      "taxIncludedPrice": 113.00,
      "amount": 1000.00,
      "totalAmount": 1130.00,
      "remark": "送客户做实验"
    },
    {
      "productId": 15,
      "productName": "环氧树脂",
      "spec": "25kg/桶",
      "unit": "桶",
      "warehouseId": 2,
      "packages": 1,
      "quantity": 25,
      "price": 50.00,
      "taxRate": 13,
      "taxIncludedPrice": 56.50,
      "amount": 1250.00,
      "totalAmount": 1412.50,
      "remark": ""
    }
  ]
}
```

**响应示例**:
```json
{
  "success": true,
  "data": {
    "id": 123,
    "order_number": "ZG20260902001",
    "type": 1,
    "status": "pending",
    "stock_state": "reserved",
    "stock_revision": 0,
    "date": "2026-09-02 10:30:00"
  },
  "message": "订单保存成功"
}
```

**注意事项**:
- 保存时会同时填充新旧字段，确保兼容性
- 自动计算 `subtotal_amount`、`tax_amount`、`total_amount`、`should_receive`、`current_debt`
- 自动生成冗余字段 `goods_name`、`goods_weight`、`goods_quantity`
- 保存时按商品明细的门店、仓库和数量建立预占，不扣减在库量。允许成品负库存（默认开启）时，可用量可以为负；关闭时新增或增加预占如果可用量不足，则返回 `409`（`insufficient_stock`），整单提交回退。
- 可以在请求体附上 `idempotencyKey`。同一账号持相同凭据重试同一请求时，返回已创建的原单。
- **总件数字段 `totalPackages`**：前端录入时默认自动累加各商品的 `packages`，用户可手动修改此值，以用户最终修改的值为准保存到数据库的 `total_packages` 字段

### 5.4 更新订单（编辑销售单）
- **URL**: `/api/orders/<int:order_id>`
- **Method**: `PUT`
- **权限**:
  - 完整编辑订单内容需要 `canAccessAdmin` 和 `admin.sales.order.edit`
  - `status=completed` 需要 `touch.order.complete`，或后台账号拥有 `admin.sales.order.complete`
  - 已发货单据撤销发货时，提交 `status=completed` 并使用 `touch.shipment.audit`
  - `status=pending` 需要 `touch.order.reopen`，或后台账号拥有 `admin.sales.order.reopen`
  - 发货和物流录入需要 `touch.shipment.audit`
  - `audit_state` 审核与反审核权限见 5.5
- **说明**: 更新订单信息，支持编辑商品明细、财务信息等

编辑未发货销售单时，数量和仓库的修改与预占更新在同一个事务中执行。待发货历史单的 `stock_state` 为 `needs_review`。确认商品、仓库和数量后，用完整编辑请求提交 `confirmLegacyStock: true` 建立预占。

**请求参数（完整订单更新）**:
```json
{
  "storeId": 1,
  "customerId": 5,
  "warehouseId": 2,
  "orderDate": "2026-09-02",
  "contactPerson": "段洪强（修改）",
  "contactPhone": "15527382584",
  "contactAddress": "新地址",
  "projectName": "海洋工程项目",
  "goodsPackaging": "纸箱",
  "logisticsService": "送货上门",
  "salesPerson": "李四",
  "creator": "张三",
  "orderRemark": "修改后的备注",
  "discountAmount": 2500.00,
  "otherFees": 100,
  "currentPayment": 2600.00,
  "totalPackages": 5,
  
  "items": [
    {
      "productId": 10,
      "quantity": 15,
      "price": 100.00
    }
  ]
}
```

编辑订单时也可以单独更新包装和物流服务：

```json
{
  "goodsPackaging": "纸箱",
  "logisticsService": "送货上门"
}
```

新订单表单使用驼峰字段 `goodsPackaging`、`logisticsService`；后端同时兼容
下划线字段 `goods_packaging`、`logistics_service`。

**或者仅更新订单状态**:
```json
{
  "status": "completed"
}
```

**或者仅更新物流信息**:
```json
{
  "logistics_no": "三志物流-SF123456",
  "freight_costs": [
    {
      "type": "freight",
      "note": "运费",
      "amount": 150.00
    },
    {
      "type": "other",
      "note": "货拉拉",
      "amount": 50.00
    }
  ]
}
```

**确认发货（整单出库）**:
```json
{
  "status": "shipped",
  "stockRevision": 0,
  "shipping_method": 0,
  "shipped_date": "2026-09-02 14:00:00"
}
```

确认发货会扣减分仓在库量、生成出库流水并释放预占。允许成品负库存时，先扣有库存的批次，缺口在同一门店和仓库按无货位、无批次余额记负；关闭时发货会重新检查库存，即使订单此前已预占，库存不足也返回 `409`（`insufficient_stock`），不会部分出库。撤销发货按原流水回补并重新预占，不受开关影响。前端发货和撤销时携带列表或详情返回的 `stock_revision`，写作请求字段 `stockRevision`。同一状态变更的连续重试只记一次库存，发货状态再次变化后，过期请求返回 `409`。

**响应示例**:
```json
{
  "success": true,
  "data": {
    "id": 123,
    "status": "shipped",
    "stock_state": "shipped",
    "stock_revision": 1
  }
}
```

### 5.5 审核与反审核销售订单

- **URL**: `/api/orders/<int:order_id>`
- **Method**: `PUT`
- **身份**: 服务端 Session 中的当前登录账号
- **权限**:
  - 触屏端审核或反审核使用 `touch.shipment.audit`
  - 后台审核使用 `admin.sales.order.audit`
  - 后台反审核使用 `admin.sales.order.reverse_audit`
- **适用范围**: 有订单编号和商品明细、且 `status` 为 `shipped` 的销售订单。此操作处理财务过账，库存出库在确认发货时完成。

**审核请求**:

```json
{
  "audit_state": 1
}
```

**反审核请求**:

```json
{
  "audit_state": 0
}
```

审核在同一个 SQLite 事务中完成：

1. 从服务端 Session 读取当前用户姓名，写入 `orders.audit_by`。
2. 写入 `audit_date`，并将 `audit_state` 更新为 `1`。
3. 根据应收金额、本次收款和客户储值更新客户欠款与储值。
4. 写入一条有效的 `order_audit` 客户账户流水。
5. 本次有收款且结算账户有效时，同步增加银行账户余额。

反审核会撤销原审核流水，恢复客户储值与应收数据，并清空订单的
`audit_by`、`audit_date`。如果本单欠款已被后续收款核销，则返回 `409`，
避免账务数据被破坏。

**审核成功响应示例**:

```json
{
  "success": true,
  "message": "审核成功，客户应收已更新",
  "data": {
    "id": 244,
    "status": "shipped",
    "audit_state": 1,
    "audit_by": "系统超管",
    "audit_date": "2026-09-16T10:30:00"
  },
  "account": {
    "customerId": 4,
    "storedBalanceApplied": 0,
    "receivableChange": 0,
    "balanceAfter": 22750,
    "receivableAfter": 0
  }
}
```

**审核字段**:

| 字段 | 类型 | 说明 |
|---|---|---|
| `audit_state` | integer | `0` 未审核，`1` 已审核/已过账 |
| `audit_by` | string | 审核人姓名；由服务端 Session 中的当前账号解析 |
| `audit_date` | string | 审核时间，ISO 8601 格式 |
| `balance_applied` | number | 本单使用的客户储值 |
| `current_debt` | number | 审核后本单实际增加的应收欠款 |

**常见状态码**:

| 状态码 | 场景 |
|---|---|
| `404` | 订单不存在 |
| `409` | 订单状态不允许审核、客户不存在、重复审核或无法反审核 |
| `500` | 数据库或服务端异常；不会提交部分账务变更 |

### 5.6 删除订单
- **URL**: `/api/orders/<int:order_id>`
- **Method**: `DELETE`
- **权限**: `touch.order.delete`，或后台账号拥有 `admin.sales.order.delete`
- **说明**: 删除订单，释放其实际预占。

**响应示例**:
```json
{
  "success": true,
  "message": "删除成功"
}
```

**注意事项**:
- 已发货订单需要先撤销发货。已过账订单同时需要先反审核。
- 已发货且缺少正式出库记录的历史订单需要核对库存记录。

### 5.7 上传回单图片
- **URL**: `/api/orders/<int:order_id>/upload_receipt`
- **Method**: `POST`
- **权限**: `touch.receipt.upload`
- **Content-Type**: `multipart/form-data`
- **说明**: 上传订单的发货回单图片

**请求参数**:
```
receipt_image: File (图片文件)
```

**响应示例**:
```json
{
  "success": true,
  "image_url": "/uploads/2026-09/uuid.jpg",
  "message": "新图片上传并保存成功，旧图片已清理"
}
```

### 5.8 删除回单图片
- **URL**: `/api/orders/<int:order_id>/receipt`
- **Method**: `DELETE`
- **权限**: `touch.receipt.delete`
- **说明**: 删除订单的回单图片（从数据库和硬盘中彻底删除）

**响应示例**:
```json
{
  "success": true,
  "message": "回单图片已删除"
}
```

### 5.9 批量删除订单
- **说明**: 前端通过并发调用 DELETE 接口实现批量删除
- **逻辑**: 使用 `Promise.allSettled()` 确保所有请求完成，统计成功和失败数量

---

## 6. 运营商标签管理

### 6.1 获取运营商标签
- **URL**: `/api/carrier_tags`
- **Method**: `GET`
- **说明**: 获取历史物流公司快捷标签（最多20个）

**响应示例**:
```json
["三志物流", "顺丰快递", "安能快运", "中通快递"]
```

### 6.2 添加运营商标签
- **URL**: `/api/carrier_tags`
- **Method**: `POST`
- **说明**: 添加新的物流公司标签到历史记录

**请求参数**:
```json
{
  "tag": "韵达快递"
}
```

**响应示例**:
```json
{
  "success": true,
  "tags": ["韵达快递", "三志物流", "顺丰快递", "安能快运"]
}
```

**注意事项**:
- 新标签会插入到列表开头
- 如果标签已存在，不会重复添加
- 最多保留20个标签

---

## 7. 客户管理

### 7.1 获取客户列表
- **URL**: `/api/customers`
- **Method**: `GET`

**查询参数**:
- `customerName`: 客户名称（模糊搜索）
- `phone`: 联系电话（模糊搜索）
- `storeId`: 门店ID
- `status`: 客户状态（active/inactive）

**响应示例**:
```json
[
  {
    "id": 1,
    "customerCode": "001",
    "customerName": "锦州森源",
    "storeId": 1,
    "contactPerson": "张三",
    "phone": "17554354236",
    "address": "北京天安门",
    "balance": 0,
    "balanceAt": null,
    "initialReceivable": 5000,
    "initialReceivableAt": "2026-09-01T12:58:31",
    "receivable": 5000,
    "bankName": "",
    "bankAccount": "",
    "bankCode": "",
    "taxNumber": "",
    "remark": "",
    "status": "active",
    "createdAt": "2026-09-01T12:58:31",
    "updatedAt": "2026-09-01T14:46:38"
  }
]
```

### 7.2 获取单个客户详情
- **URL**: `/api/customers/<int:customer_id>`
- **Method**: `GET`

**响应示例**:
```json
{
  "id": 1,
  "customerCode": "001",
  "customerName": "锦州森源",
  "storeId": 1,
  "contactPerson": "张三",
  "phone": "17554354236",
  "address": "北京天安门",
  "balance": 0,
  "balanceAt": null,
  "initialReceivable": 5000,
  "initialReceivableAt": "2026-09-01T12:58:31",
  "receivable": 5000,
  "bankName": "",
  "bankAccount": "",
  "bankCode": "",
  "taxNumber": "",
  "remark": "",
  "status": "active",
  "createdAt": "2026-09-01T12:58:31",
  "updatedAt": "2026-09-01T14:46:38"
}
```

**字段说明**:
- `customerCode`: 客户编号
- `customerName`: 客户名称
- `storeId`: 所属门店ID
- `contactPerson`: 联系人
- `phone`: 联系电话
- `address`: 客户地址
- `balance`: 当前储值余额（客户预付款，可用于抵扣订单）
- `balanceAt`: 储值余额最近一次录入/修改时间；储值为 0 时为 `null`
- `initialReceivable`: 期初欠款金额（客户的历史欠款，作为应收起点）
- `initialReceivableAt`: 期初欠款最近一次录入/修改时间；期初欠款为 0 时为 `null`
- `receivable`: 当前应收欠款（期初欠款 + 审核订单新增欠款 - 已收回欠款 - 优惠）
- `bankName`: 开户行
- `bankAccount`: 银行账号
- `bankCode`: 银行代码
- `taxNumber`: 税号
- `remark`: 备注
- `status`: 客户状态（active/inactive）

**储值与期初欠款业务规则**:
1. **录入新客户时**：
   - 填入 `balance` 大于 0：自动生成 `balanceAt` 为当前时间
   - 填入 `initialDebt` 大于 0：自动生成 `initialReceivableAt` 为当前时间，同时设置 `receivable = initialDebt`
   - 留空或为 0：对应的金额和时间字段均为 `null`

2. **修改客户时**：
   - 修改 `balance` 为新值：更新 `balanceAt` 为当前时间
   - 修改 `initialDebt` 为新值：更新 `initialReceivableAt` 为当前时间，并重新计算 `receivable = 旧receivable - 旧initialDebt + 新initialDebt`
   - 输入 0 或留空：清空对应的金额字段和时间戳字段
   - 如果修改期初欠款导致 `receivable < 0`，接口返回 400 错误

3. **对账单显示**：
   - 期初欠款和储值会在对账单接口中作为独立记录返回
   - 期初欠款的 `businessType` 为 `INITIAL`，储值的 `businessType` 为 `BALANCE`
   - 按时间排序时使用对应的时间戳字段

### 7.3 创建客户
- **URL**: `/api/customers`
- **Method**: `POST`

**请求参数**:
```json
{
  "customerName": "新客户名称",
  "customerCode": "005",
  "storeId": 1,
  "contactPerson": "联系人",
  "phone": "13800138000",
  "address": "客户地址",
  "balance": 0,
  "initialDebt": 0,
  "bankName": "工商银行",
  "bankAccount": "6222021234567890",
  "bankCode": "102100099996",
  "taxNumber": "91440101MA5CQ1234",
  "remark": "重点客户"
}
```

**响应示例**:
```json
{
  "success": true,
  "customer": {
    "id": 5,
    "customerCode": "005",
    "customerName": "新客户名称",
    "storeId": 1,
    "contactPerson": "联系人",
    "phone": "13800138000",
    "address": "客户地址",
    "balance": 0,
    "balanceAt": null,
    "initialReceivable": 0,
    "initialReceivableAt": null,
    "receivable": 0,
    "status": "active",
    "createdAt": "2026-09-06T10:30:00"
  }
}
```

`balance` 表示储值余额，`initialDebt` 表示期初欠款。服务端会在金额大于 0 时自动记录对应的 `balanceAt` 或 `initialReceivableAt` 时间戳。

**数据类型转换说明**：
- 前端传递的 `balance` 和 `initialDebt` 会被后端转换为 float 类型
- 所有财务计算使用 Decimal 类型确保精度，但在执行 SQL 前会显式转换为 float
- 这样可以避免 SQLite 参数绑定的类型错误

**示例场景**：
1. 新增客户，期初欠款 5000 元，储值 0 元：
   - `initialDebt: 5000` → `initialReceivable: 5000`, `initialReceivableAt: "2026-09-14T10:30:00"`, `receivable: 5000`
   - `balance: 0` → `balance: 0`, `balanceAt: null`

2. 客户充值 1000 元储值：
   - `balance: 1000` → `balance: 1000`, `balanceAt: "2026-09-14T11:00:00"`

### 7.4 更新客户信息
- **URL**: `/api/customers/<int:customer_id>`
- **Method**: `PUT`

**请求参数**:
```json
{
  "customerName": "更新客户名称",
  "customerCode": "005",
  "storeId": 1,
  "contactPerson": "新联系人",
  "phone": "13900139000",
  "address": "新地址",
  "balance": 1000,
  "initialDebt": 8000,
  "remark": "更新备注"
}
```

更新客户时，`balance` 和 `initialDebt` 都是覆盖写入：
- 传入新的正数：覆盖原金额并更新时间戳为当前时间
- 传入 `0`、空字符串或 `null`：清除对应金额字段和时间戳字段
- 修改期初欠款：自动调整当前应收欠款 = `旧receivable - 旧initialDebt + 新initialDebt`
- 若调整后当前应收小于 0：接口返回 `400` 错误并拒绝保存

**数据库字段映射**：
| 前端字段 | 后端字段 | 数据库字段 | 类型 | 说明 |
|---------|---------|-----------|------|------|
| balance | balance | balance | REAL | 储值余额 |
| - | balanceAt | balance_at | TEXT | 储值调整时间 |
| initialDebt | initial_receivable | initial_receivable | REAL | 期初欠款 |
| - | initialReceivableAt | initial_receivable_at | TEXT | 期初欠款时间 |

**修改示例**：
1. 修改期初欠款从 5000 元到 8000 元：
   - 旧数据：`receivable: 12000`, `initialReceivable: 5000`
   - 新数据：`initialDebt: 8000`
   - 结果：`receivable: 15000`, `initialReceivable: 8000`, `initialReceivableAt: "2026-09-14T14:30:00"`

2. 清空期初欠款（输入 0）：
   - 旧数据：`receivable: 12000`, `initialReceivable: 5000`
   - 新数据：`initialDebt: 0`
   - 结果：`receivable: 7000`, `initialReceivable: 0`, `initialReceivableAt: null`

3. 修改储值从 0 到 2000 元：
   - 旧数据：`balance: 0`, `balanceAt: null`
   - 新数据：`balance: 2000`
   - 结果：`balance: 2000`, `balanceAt: "2026-09-14T15:00:00"`

**响应示例**:
```json
{
  "success": true,
  "message": "客户更新成功"
}
```

### 7.5 删除客户
- **URL**: `/api/customers/<int:customer_id>`
- **Method**: `DELETE`

**响应示例**:
```json
{
  "success": true,
  "message": "客户删除成功"
}
```

### 7.6 获取应收欠款汇总

- **URL**: `/api/customers/receivables`
- **Method**: `GET`
- **说明**: 获取客户期初欠款、订单/退货产生的净应收变动、收回欠款、优惠和当前净应收欠款。储值/预收仍单独保存，但列表中的 `receivable` 按“实际应收 - 储值余额”计算；收款超过应收时保留负数，表示客户储值信用。反审核按原流水撤销。

**响应示例**:

```json
{
  "items": [
    {
      "customerId": 1,
      "customerCode": "001",
      "customerName": "李超",
      "contactPerson": "李超",
      "phone": "13800138000",
      "storedBalance": 0,
      "initialDebt": 0,
      "receivableIncrease": 5000,
      "debtRecovered": 3000,
      "discountAmount": 0,
      "receivable": 2000
    }
  ],
  "total": 1,
  "summary": {
    "initialDebt": 0,
    "receivableIncrease": 5000,
    "debtRecovered": 3000,
    "discountAmount": 0,
    "receivable": 2000
  }
}
```

### 7.7 获取客户应收欠款详情（对账单）

- **URL**: `/api/customers/<int:customer_id>/debt-details`
- **Method**: `GET`
- **说明**: 获取指定客户的应收对账单，统一展示已审核且仍有效的销售订单、退货单和收款单流水，并将当前期初欠款、储值作为虚拟记录加入同一账单。接口直接读取 `customer_account_transactions`，并关联原业务单据及商品明细，不新增重复账务表，也不会单独生成“优惠调整”记录。

**Query 参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `startDate` | string | 否 | 开始日期，格式 `YYYY-MM-DD`，只过滤列表 |
| `endDate` | string | 否 | 结束日期，格式 `YYYY-MM-DD`，只过滤列表 |
| `businessType` | string | 否 | `ORDER` 销售订单、`RETURN` 退货单、`PAYMENT` 收款单、`INITIAL` 期初欠款、`BALANCE` 储值调整；为空表示全部 |
| `expandProducts` | boolean | 否 | 是否返回商品级明细及分摊欠款，默认 `false`；详情页应传 `true` |

**响应示例**:

```json
{
  "customerId": 5,
  "customerCode": "001",
  "customerName": "武汉海威船舶",
  "storeId": 1,
  "storeName": "总部店",
  "initialDebt": 5000.00,
  "initialDebtAt": "2026-09-01T12:58:31",
  "storedBalance": 800.00,
  "balanceAt": "2026-09-12T09:30:00",
  "totalReceivable": 7742.50,
  "summary": {
    "initialDebt": 5000.00,
    "storedBalance": 800.00,
    "receivableIncrease": 5542.50,
    "debtRecovered": 2800.00,
    "discountAmount": 0.00,
    "receivable": 7742.50
  },
  "records": [
    {
      "id": "tx-123",
      "transactionId": 123,
      "businessDate": "2026-09-10",
      "docNumber": "SO20260910001",
      "businessType": "ORDER",
      "orderAmount": 2542.50,
      "paidAmount": 1000.00,
      "storedBalanceApplied": 0.00,
      "debtAmount": 1542.50,
      "currentDebt": 6542.50,
      "hasMultipleProducts": true,
      "productCount": 2,
      "products": [
        {
          "productId": 10,
          "name": "碳纤维胶",
          "quantity": 10,
          "unit": "桶",
          "price": 100.00,
          "subtotal": 1000.00,
          "allocatedDebt": 685.56,
          "cumulativeDebt": 5685.56
        },
        {
          "productId": 15,
          "name": "环氧树脂",
          "quantity": 25,
          "unit": "桶",
          "price": 50.00,
          "subtotal": 1250.00,
          "allocatedDebt": 856.94,
          "cumulativeDebt": 6542.50
        }
      ]
    }
  ],
  "total": 1
}
```

**计算与状态规则**:

1. 只纳入 `customer_account_transactions.status = 'active'` 的 `order_audit`、`customer_return`、`customer_payment` 流水；已反审核流水及反向流水不展示。当前期初欠款会生成一条 `INITIAL` 记录，当前储值会生成一条 `BALANCE` 记录。

2. **期初欠款记录格式**（businessType: INITIAL）：
   ```json
   {
     "id": "initial-5",
     "businessDate": "2026-09-01T12:58:31",
     "docNumber": "期初欠款",
     "businessType": "INITIAL",
     "orderAmount": 5000.00,
     "paidAmount": 0.00,
     "debtAmount": 5000.00,
     "currentDebt": 5000.00,
     "products": [],
     "hasMultipleProducts": false,
     "productCount": 0,
     "remark": "客户期初欠款"
   }
   ```

3. **储值记录格式**（businessType: BALANCE）：
   ```json
   {
     "id": "balance-5",
     "businessDate": "2026-09-12T09:30:00",
     "docNumber": "储值调整",
     "businessType": "BALANCE",
     "balanceAmount": 800.00,
     "debtAmount": 0.00,
     "currentDebt": 5000.00,
     "products": [],
     "hasMultipleProducts": false,
     "productCount": 0,
     "remark": "客户储值余额"
   }
   ```

4. `debtAmount` 使用净应收变动：销售订单会加上本单使用的储值抵扣，退货按实际核销金额减少应收，收款会把本次预收一并计入负数，因此收款超过应收时可显示为负数。期初欠款的 `debtAmount` 为正数，已由付款流水覆盖的储值记录不重复计入。

5. `currentDebt` 按业务日期、流水 ID 顺序累计净应收变动，`INITIAL` 记录作为累计起点，`BALANCE` 只补记未被付款流水覆盖的手工储值。接口内部按时间正序计算后返回，前端默认按最新时间倒序展示（时间近的在上面），因此修改期初欠款或储值后会显示在最新发生时间的位置。日期或业务类型筛选只影响列表，不改变累计欠款结果。

6. `expandProducts=true` 时，商品按小计占比拆分 `debtAmount`；商品金额合计为 0 时平均分摊，最后一项用差额修正，确保分摊合计与本单欠款精确到分。

7. 收款单不包含商品明细；优惠金额保留在原订单/收款流水字段中，接口不生成独立优惠调整行。

8. **前端视觉标识**：期初欠款记录使用黄色标签（#d97706 背景），储值记录使用蓝色标签（#0891b2 背景），与普通订单和收款记录明确区分。

### 7.8 获取指定客户的当前应收

`GET /api/customers/{id}/receivable` 返回 `{ "receivable": 0 }`。`receivable` 取客户当前应收，缺省值为 `0`。客户不存在时返回 `404`。

---

## 8. 原材料触屏出库

> 原材料商品档案请参阅 [4.5 原材料商品档案](#45-原材料商品档案)。
> 原材料库存以 `stock_balances` 为余额来源，只有审核后的入库单和出库单能够改变库存。

### 8.0 业务入口与状态规则

原材料出库有两种录入入口，二者都先保存为 `draft`，不会在保存或修改时改变库存：

| 入口 | 接口 | 用途 | 原材料范围 | 明细能力 |
| --- | --- | --- | --- | --- |
| 触屏端辅助输入 | `POST /api/material-outbounds` | 员工快速提交现场输入 | 受 `allowedProductIds` 触屏白名单约束 | 单行原材料出库；预计成品数量（kg）留空按 0，不选择出库用途 |
| 后台录入 | `POST /api/material-outbounds/admin` | 后台填写原材料出库单 | 不受触屏白名单约束，但商品、门店和仓库仍需有效且启用 | 多行原材料出库，必选出库用途，不填写成品明细或预计量 |

后台修改草稿使用 `PUT /api/material-outbounds/{id}`，支持多行原材料明细，不受触屏白名单约束。原材料出库审核只扣减原材料；选择关联成品入库时，同时自动生成待补齐的成品入库单，完工入库由「库存 → 产成品入库」另行补齐及审核。已审核单据不能直接修改。

### 8.1 获取原材料出库触屏设置
- **URL**: `/api/material-outbound-settings`
- **Method**: `GET`
- **说明**: 获取默认门店、默认仓库、可操作原材料、默认原材料、库存提示和备注标签

主要响应字段：

- `configured`: 是否已经完成触屏端配置
- `defaultStoreId`: 默认门店 ID
- `defaultWarehouseId`: 默认仓库 ID
- `allowedProductIds`: 触屏端可操作原材料 ID
- `defaultProductId`: 当前默认原材料 ID
- `showCurrentStock`: 是否在触屏端显示当前库存
- `allowInsufficientDraft`: 关闭「允许原材料负库存」时，库存不足是否仍允许提交草稿；开启原材料负库存时，不因库存不足拦截提交。
- `deductionStrategy`: 库存扣减策略，当前固定为 `fifo`
- `remarkTags`: 常用备注标签

### 8.2 保存原材料出库触屏设置
- **URL**: `/api/material-outbound-settings`
- **Method**: `PUT`

```json
{
  "defaultStoreId": 2,
  "defaultWarehouseId": 1,
  "allowedProductIds": [3],
  "defaultProductId": 3,
  "showCurrentStock": true,
  "allowInsufficientDraft": true,
  "deductionStrategy": "fifo"
}
```

默认原材料必须包含在 `allowedProductIds` 中，仓库必须属于所选门店。

### 8.3 查询原材料出库单
- **URL**: `/api/material-outbounds`
- **Method**: `GET`
- **查询参数**:
  - `status`: `draft`、`reviewed` 或 `cancelled`
  - `startDate`: 开始日期
  - `endDate`: 结束日期
  - `limit`: 返回数量，最大 1000

每张单据包含门店、原材料出库仓库、原材料快照、出库数量、原始自由备注 `remark`、录入人、审核人与审核时间。`touchProducedQuantity` 为触屏申报数量（kg），非触屏单或没有可靠录入值的旧单返回 `null`。客户端可将备注和申报量组合显示，不需要修改原始备注。

关联成品入库时返回 `finishedInboundId` 和 `finishedInboundStatus`。`declaredProducedQuantity` 保留出库预计量的兼容字段；`actualProducedQuantity` 仅在关联成品入库已审核时返回实收合计，其他情况为 `0`；兼容字段 `producedQuantity` 在出库草稿阶段返回预计量，出库审核后按已审核成品入库的实收量返回。`finishedInboundZeroProduction` 区分正式审核的零实收和未入库。后台详情 `GET /api/material-outbounds/{id}?view=admin` 返回 `workflowEvents` 及最近一次删除申请的驳回原因 `deletionRejectionReason`（如有）。

`items[]` 和 `primaryItem` 中的 `stockBefore`、`stockAfter` 为该明细审核扣减前、扣减后的原材料库存快照，按原材料、出库仓库和门店汇总全部批次与库位。快照在审核事务内逐行保存；同单据多行使用相同原材料时，后一行以前一行扣减后的库存为起点。后续入库、出库、反审核其他单据都不会改写已审核明细的快照。

草稿及升级前未保存快照的已审核明细返回 `null`；`0` 表示已知的零库存。触屏端已审核卡片只显示 `stockAfter`，缺失时提示“历史库存未记录”，不使用实时总库存补齐。未审核卡片仍按实时库存计算预计余额。反审核会清除本单快照，再次审核时按新的实际库存重新保存。

#### 8.3.1 原材料出库实时事件
- **URL**: `/api/material-outbounds/events`
- **Method**: `GET`
- **响应类型**: `text/event-stream`
- **权限**: `touch.material.read`
- **说明**: 建立 SSE 长连接；原材料出库单新增、修改、审核、反审核、作废、删除或重新启用时推送 `material-outbound-change` 事件，连接空闲时发送保活注释，断线后浏览器按 3 秒间隔自动重连。

事件只用于通知客户端原材料出库记录发生变化。页面收到事件后应重新请求 `GET /api/material-outbounds` 获取最新列表，不直接将事件载荷作为页面数据展示。

### 8.4 员工提交原材料出库草稿（触屏辅助输入）
- **URL**: `/api/material-outbounds`
- **Method**: `POST`
- **权限**: `touch.material.create`
- **说明**: 创建 `draft` 状态的出库单，不立即扣减库存

```json
{
  "productId": 3,
  "quantity": 50,
  "producedQuantity": 25.5,
  "remark": "白管"
}
```

门店和仓库以提交时的触屏设置为准，并保存名称快照。`producedQuantity` 可省略或留空，按 `0` 处理；负数、非有限数值和无效格式返回 HTTP `400`。该数量仅作预计参考，不自动填入成品实收。`remark` 选填，可填写成品名称和其他说明；非空自由备注会自动进入出库备注标签表，预计数量不作为标签保存。
该接口的原材料必须属于当前触屏设置的 `allowedProductIds`，后台完整录入和后台修改不使用这项白名单校验。

### 8.4.1 后台录入原材料出库草稿
- **URL**: `/api/material-outbounds/admin`
- **Method**: `POST`
- **权限**: 管理员
- **说明**: 后台录入原材料出库草稿，必选用途 `purpose`：`production`（生产领料）或 `material-only`（仅原材料出库）。兼容旧客户端显式发送的布尔值 `finishedLinked`，不提供默认值。每一行填写原材料和出库数量。接口只保存草稿，不改变库存。

```json
{
  "documentDate": "2026-10-03",
  "storeId": 1,
  "warehouseId": 2,
  "remark": "",
  "purpose": "production",
  "items": [
    {
      "productId": 8,
      "quantity": 30,
      "remark": ""
    },
    {
      "productId": 9,
      "quantity": 20,
      "remark": ""
    }
  ]
}
```

- `items` 支持多行原材料；关联成品的明细在「库存 → 产成品入库」中录入。
- 后台录入的单据来源保存为 `admin`；触屏端提交的单据来源保存为 `touch`。前端传入的来源文字不替代服务端来源判断。

### 8.4.2 修改原材料出库草稿
- **URL**: `/api/material-outbounds/<int:outbound_id>`
- **Method**: `PUT`
- **权限**: `admin.inventory.material_outbound.edit`
- **说明**: 仅允许修改 `draft` 状态的原材料出库单；修改只更新单据和明细快照，不扣减原材料库存，也不创建成品入库。审核仍需通过 `8.5` 接口完成。
- **请求体**:

```json
{
  "documentDate": "2026-10-03",
  "storeId": 1,
  "warehouseId": 2,
  "remark": "白管",
  "producedQuantity": 25.5,
  "items": [
    {
      "productId": 8,
      "quantity": 30,
      "remark": "白管"
    }
  ]
}
```

- `items` 为原材料明细数组。`productId`、`quantity` 仍可放在请求顶层以兼容旧版单行请求。
- 仅触屏来源草稿可用表头 `producedQuantity` 修正预计量。传空值按 `0` 处理，省略时保留原值。后台来源草稿可修改 `purpose`。
- 后台修改会重新读取所选原材料的编码、规格、单位和当前仓库库存；关闭「允许原材料负库存」且配置不允许保存库存不足草稿时，库存校验按同一原材料、门店和仓库汇总本次所有明细数量，审核时还会再次按当前负库存开关实时校验。
- **返回**: 返回更新后的 `materialOutbound`，字段结构与 `8.3` 查询接口中的单据结构一致。

### 8.5 审核原材料出库单
- **URL**: `/api/material-outbounds/<int:outbound_id>/audit`
- **Method**: `POST`
- **请求体**:

```json
{
  "purpose": "production",
  "version": 0
}
```

- **权限**: `touch.material.audit` 或 `admin.inventory.material_outbound.audit`
- **说明**: 审核请求须明确提交 `purpose` 或旧字段 `finishedLinked` 布尔值。后台草稿的用途由审核人确认，触屏草稿的用途由审核人决定。后台同时传本次查看的 `version`，版本变更后返回 `409 OUTBOUND_VERSION_CONFLICT`，须重新核对。不在本接口录入成品数量或明细。
- 后端在同一事务内按 FIFO 扣减原材料、写入出库流水，并为每条原材料明细保存 `stockBefore`、`stockAfter`。选 `production` 时会创建一张 `finished-product` 入库草稿（`needsCompletion: true`），沿用出库日期及配置的入库单号规则。首次生成时，触屏预计量与自由备注填入入库单 `remark`，例如 `白管｜预计成品数量：25.5 kg`，不预填仓库或明细。重新审核沿用原关联入库单及其备注（包括已清空的值）。选 `material-only` 不生成成品入库单。

原材料仓库和数量仍须有效。「允许原材料负库存」默认开启，先按 FIFO 扣除实际批次，缺口在同一门店、仓库的无货位、无批次余额记负，并生成对应出库流水。关闭时按净库存校验，已有的负余额也计入可用量；原材料库存不足返回 `409`。关联成品单已审核（包括零入库）时，必须先反审核成品单，再反审核或作废原料单。单独反审核成品单不回补原材料。

### 8.6 反审核原材料出库单
- **URL**: `/api/material-outbounds/<int:outbound_id>/audit`
- **Method**: `DELETE`
- **说明**: 先撤回尚未入库的关联成品单，再按原出库流水回补原料的原批次和库位。原流水保留，并追加 `material_outbound_reversal` 反向流水。审核时的库存快照留在历史中，原料单恢复为 `draft`。关联成品单已审核或原料单正在删除审批中时返回 `409`。

### 8.7 作废、删除与重新启用

- `DELETE /api/material-outbounds/{id}`：将草稿置为 `cancelled`；从未过账的已撤回单可物理删除。有历史过账的单据保留归档。
- `POST /api/material-outbounds/deletion-requests`：发送 `{ "ids": [1], "reviewedIds": [1] }`；已审核单进入删除审批。在此期间关联成品单可保存和提交，不可审核入库。
- `DELETE /api/material-outbounds/{id}/deletion-request`：申请人撤销申请；`POST /api/material-outbounds/{id}/deletion-rejection`：审批人提交 `{ "reason": "…" }` 驳回。两者均解除入库暂停，无需重提成品单。
- `POST /api/material-outbounds/deletion-approvals`：有删除审批权限的人员发送 `{ "ids": [1] }`；回补原料库存，原单以 `cancelled` 和 `voidedAt`、`voidedBy` 作废留档，关联的未入库成品单撤回留档。已过账的成品单须先反审核。
- `POST /api/material-outbounds/{id}/restart`：仅未归档的已撤回单可重新启用；已作废留档的单不能删除或重新启用。

---

## 9. 运费记录管理（已移除）

员工费用原型、物流/专车对账和快运/快递对账已于 2026-10-29 移除。运费对账、备用金及对账专用的已支付运费更新接口同步停用。订单发货时的运费录入、订单运费展示和物流订单导出继续保留。

对应专用表 `freight_records`、`reserve_funds`（含其记录和索引）及已移除模块的权限、角色授权关联，在后端首次数据库访问时自动清理。执行升级前应备份数据库；订单的 `freight_costs` 字段及其他业务数据继续保留。

---

## 10. 人事检测报告文件管理

> 模块前缀：`/api/hr/reports`
>
> 用于管理人事检测报告及其他相关文件，支持多级文件夹、文件上传、同步扫描、下载/预览、分享、移动和删除。

### 10.1 同步文件目录
- **URL**: `/api/hr/reports/sync`
- **Method**: `POST`
- **Content-Type**: 无请求体
- **说明**: 递归扫描当前系统配置的检测报告目录，将允许类型的文件同步到 `hr_reports` 数据表。扫描路径由 `reports.path` 系统设置决定；未设置时使用部署环境的默认目录。

**支持的文件扩展名**:

| 扩展名 | 文件类型 |
|--------|----------|
| `pdf` | PDF 文档 |
| `jpg`、`jpeg`、`png`、`gif` | 图片 |
| `xls`、`xlsx` | Excel 文件 |
| `doc`、`docx` | Word 文件 |

**响应示例**:
```json
{
  "success": true,
  "message": "同步完成: 新增 2 个，更新 1 个，删除 0 个",
  "stats": {
    "new": 2,
    "updated": 1,
    "deleted": 0,
    "total": 8
  }
}
```

**说明**:
- 扫描包含多级子文件夹。
- 只同步上述允许类型的文件。
- 根据文件路径和 MD5 哈希判断新增、修改和删除。
- 如果物理文件已经不存在，对应的数据库记录会被删除。
- 每次调用同步接口时都会重新读取服务器中的路径配置，无需重启服务。
- 配置目录不存在、不是文件夹或当前后端进程没有读取权限时，同步失败并返回路径不可用信息。
- 修改检测报告根目录后，建议立即执行一次同步。旧目录对应的数据库记录会根据新目录的扫描结果清理。

### 10.2 获取文件列表
- **URL**: `/api/hr/reports/list`
- **Method**: `GET`
- **说明**: 获取所有报告文件，以树形结构返回文件夹和文件。

**响应示例**:
```json
{
  "success": true,
  "data": {
    "folders": [
      {
        "name": "2026",
        "path": "2026",
        "folders": [],
        "files": [
          {
            "id": "2a0e6a7b-3a90-4b5f-9f4a-123456789abc",
            "name": "检测报告.pdf",
            "path": "2026/检测报告.pdf",
            "size": 245760,
            "type": "pdf",
            "createdAt": "2026-09-07 10:00:00",
            "updatedAt": "2026-09-07 10:00:00"
          }
        ]
      }
    ],
    "files": []
  }
}
```

**文件对象字段**:

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | string | 文件唯一 ID |
| `name` | string | 文件名 |
| `path` | string | 相对于报告存储目录的文件路径，使用 `/` 分隔 |
| `size` | integer | 文件大小，单位为字节 |
| `type` | string | `pdf`、`image`、`excel`、`word` 或 `other` |
| `createdAt` | string | 创建时间 |
| `updatedAt` | string | 更新时间 |

### 10.3 上传文件
- **URL**: `/api/hr/reports/upload`
- **Method**: `POST`
- **Content-Type**: `multipart/form-data`
- **上传人**: 从服务端 Session 获取；未登录时记录为 `unknown`

**请求参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `file` | File | 是 | 待上传文件 |
| `folder_path` | string | 否 | 目标文件夹相对路径，例如 `2026/09`，为空时上传到根目录 |

**请求示例**:
```bash
curl -X POST "http://localhost:5000/api/hr/reports/upload" `
  -F "file=@D:\reports\检测报告.pdf" `
  -F "folder_path=2026/09"
```

**响应示例**:
```json
{
  "success": true,
  "message": "上传成功",
  "file": {
    "id": "2a0e6a7b-3a90-4b5f-9f4a-123456789abc",
    "name": "检测报告.pdf",
    "path": "2026/09/检测报告.pdf",
    "size": 245760,
    "type": "pdf"
  }
}
```

**常见错误**:
- 未提供 `file`：HTTP `400`，返回 `没有文件`。
- 文件名为空：HTTP `400`，返回 `文件名为空`。
- 扩展名不在允许列表中：HTTP `400`，返回 `不支持的文件类型`。

### 10.4 下载或预览文件
- **URL**: `/api/hr/reports/download/<file_id>`
- **Method**: `GET`
- **说明**: 根据文件 ID 返回文件流。

**返回规则**:
- PDF 和图片使用浏览器内联预览（`Content-Disposition: inline`）。
- Excel、Word 等其他允许类型以附件形式下载（`Content-Disposition: attachment`）。
- 成功时返回文件流，不是 JSON。

**错误响应示例**:
```json
{
  "success": false,
  "message": "文件不存在"
}
```

### 10.5 创建文件分享链接
- **URL**: `/api/hr/reports/share/<file_id>`
- **Method**: `POST`
- **Content-Type**: `application/json`
- **说明**: 为指定文件生成一个分享 Token。同一个文件再次生成分享链接时，旧 Token 会被覆盖。

**请求参数**:
```json
{
  "expire_days": 7
}
```

| 参数 | 类型 | 必填 | 默认值 | 说明 |
|------|------|------|--------|------|
| `expire_days` | number | 否 | `7` | 分享有效天数 |

**响应示例**:
```json
{
  "success": true,
  "share_token": "6d6f4c5e-1be1-4f91-b6e6-123456789abc",
  "expire_at": "2026-09-14 10:30:00"
}
```

### 10.6 通过分享链接下载或预览文件
- **URL**: `/api/hr/reports/share/<share_token>`
- **Method**: `GET`
- **说明**: 通过分享 Token 访问文件。PDF 和图片会尝试在浏览器中预览，其他文件直接下载。

**请求示例**:
```text
GET /api/hr/reports/share/6d6f4c5e-1be1-4f91-b6e6-123456789abc
```

**错误响应**:
```json
{
  "success": false,
  "message": "分享链接已过期"
}
```

**可能的 HTTP 状态码**:
- `403`：分享链接已过期。
- `404`：分享链接无效或文件已丢失。
- `500`：下载处理失败。

### 10.7 删除文件
- **URL**: `/api/hr/reports/delete/<file_id>`
- **Method**: `DELETE`
- **说明**: 同时删除物理文件和数据库记录。

**响应示例**:
```json
{
  "success": true,
  "message": "删除成功"
}
```

### 10.8 重命名文件夹
- **URL**: `/api/hr/reports/folder/rename`
- **Method**: `POST`
- **Content-Type**: `application/json`
- **说明**: 重命名物理文件夹，并同步更新该文件夹下所有文件的数据库路径。

**请求参数**:
```json
{
  "old_path": "2026/09",
  "new_name": "2026年09月"
}
```

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `old_path` | string | 是 | 原文件夹相对路径 |
| `new_name` | string | 是 | 新文件夹名称，不是完整路径 |

**响应示例**:
```json
{
  "success": true,
  "message": "重命名成功"
}
```

**常见错误**:
- 参数缺失：HTTP `400`，返回 `参数不完整`。
- 原文件夹不存在：HTTP `404`，返回 `文件夹不存在`。
- 目标文件夹已存在：HTTP `400`，返回 `目标文件夹已存在`。

### 10.9 删除文件夹
- **URL**: `/api/hr/reports/folder/delete`
- **Method**: `DELETE`
- **Content-Type**: `application/json`
- **说明**: 递归删除物理文件夹及其内容，并删除数据库中该路径下的所有文件记录。

**请求参数**:
```json
{
  "folder_path": "2026/09"
}
```

**响应示例**:
```json
{
  "success": true,
  "message": "删除成功，共删除 3 个文件"
}
```

**常见错误**:
- 参数缺失：HTTP `400`，返回 `参数不完整`。
- 文件夹不存在：HTTP `404`，返回 `文件夹不存在`。

### 10.10 移动文件
- **URL**: `/api/hr/reports/move`
- **Method**: `POST`
- **Content-Type**: `application/json`
- **说明**: 将文件移动到指定文件夹，并同步更新数据库中的相对路径。

**请求参数**:
```json
{
  "file_id": "2a0e6a7b-3a90-4b5f-9f4a-123456789abc",
  "target_folder": "2026/10"
}
```

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `file_id` | string | 是 | 文件唯一 ID |
| `target_folder` | string | 否 | 目标文件夹相对路径，为空时移动到根目录 |

**响应示例**:
```json
{
  "success": true,
  "message": "移动成功"
}
```

**常见错误**:
- `file_id` 缺失：HTTP `400`，返回 `参数不完整`。
- 文件不存在：HTTP `404`，返回 `文件不存在`。
- 目标位置存在同名文件：HTTP `400`，返回 `目标位置已存在同名文件`。

### 10.11 人事报告文件字段和存储说明

`hr_reports` 表的主要字段如下：

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | TEXT | 文件唯一 ID |
| `filename` | TEXT | 原始安全文件名 |
| `file_path` | TEXT | 文件相对路径，唯一 |
| `file_hash` | TEXT | 文件 MD5 哈希 |
| `file_size` | INTEGER | 文件大小，单位为字节 |
| `file_type` | TEXT | 文件类型：`pdf`、`image`、`excel`、`word` |
| `uploader` | TEXT | 上传人，由服务端 Session 中的当前用户写入 |
| `share_token` | TEXT | 分享 Token |
| `share_expire` | TEXT | 分享过期时间 |
| `created_at` | TEXT | 创建时间 |
| `updated_at` | TEXT | 更新时间 |

文件根目录由系统设置键 `reports.path` 决定。未配置时：

- Docker/Linux 生产环境默认使用 `/app/uploads/hr_reports`。
- 本地开发环境默认使用项目根目录下的 `uploads/hr_reports`。

数据库中的 `file_path` 始终保存相对于当前报告根目录的路径，不保存 NAS 主机路径。上传、下载、预览、移动、重命名和删除操作都会在每次请求时读取当前配置，并限制文件操作不能越过报告根目录。

如需使用 NAS 目录，必须先将 NAS 主机目录挂载到 Docker 容器，再通过第 13 章的路径配置接口保存“容器内路径”。例如：

```yaml
volumes:
  - /vol2/1000/检测报告:/mnt/nas/reports
```

系统中应保存 `/mnt/nas/reports`，而不是主机侧的 `/vol2/1000/检测报告`。

---

## 11. 供应商与入库管理

采购订单申请接口由 `backend/routes/purchase_orders.py` 提供，采购入库和库存过账接口由
`backend/routes/stock_inbounds.py` 提供。本模块覆盖原材料/成品采购申请、采购入库和成品生产完工入库，
其中采购订单申请接口详见上方 11.0，以下接口负责供应商档案、入库单和库存流水。

入库单有以下两种类型：

- `raw-material`：原材料采购入库，审核时必须关联有效供应商或已审核采购申请
- `finished-product`：成品采购或生产完工入库，生产车间/班组为选填字段；采购入库通过采购申请明细关联供应商

入库单状态由保存草稿、审核和红冲等动作决定：

- `draft`：待审核草稿，只保存单据头与明细，不改变库存
- `rejected` 表示独立入库已退回，等待仓库修改后重提
- `reviewed`：已审核，写入库存余额与库存流水
- `posted`：历史兼容状态，按已审核处理
- `cancelled`：已红冲/作废，未审核单据可红冲，已红冲单据可重新启用

新建和修改接口仍拒绝直接传入 `reviewed` 或 `posted`。独立进货提交后等待采购审核，旧客户端传 `postOnSave: true` 也不会自动过账。关联已审核采购订单的入库在保存时自动过账，并在同一事务内更新库存、入库流水、采购明细实收数量及应付；无需再调用库存记录页的审核/反审核接口。其他普通草稿仍通过 `POST /api/stock-inbounds/{id}/audit` 审核。

### 11.0 采购订单申请、审核与关联入库

采购订单由 `backend/routes/purchase_orders.py` 提供，表示“申请采购什么物料”，
采购入库由本节后续的 `stock-inbounds` 接口提供，表示“实际收到多少并写入哪个仓库”。
两类单据分开保存、分开审核，采购申请保存或审核都不会直接增加库存。

采购订单状态如下：

| 状态 | 页面含义 | 可执行操作 |
| --- | --- | --- |
| `draft` | 草稿 | 编辑、提交待审核、删除 |
| `pending` | 待审核 | 审核、编辑、删除 |
| `approved` | 已审核，尚未完成入库 | 发起采购入库、反审核（没有入库数量时） |
| `partial` | 部分入库 | 继续采购入库 |
| `completed` | 已完成入库 | 只读 |
| `cancelled` | 已取消 | 只读 |
| `rejected` | 已驳回（兼容状态） | 由业务页面按权限处理 |

推荐业务流程为：员工填写采购申请并保存为 `draft` 或 `pending` →
审核人补齐每行供应商和采购单价并调用审核接口 →
从已审核订单打开采购入库，补充仓库、应收数量和实收数量 →
入库单审核后写入库存，并同步采购订单的已入库数量和状态。

#### 采购订单接口一览

| 方法 | 地址 | 说明 | 权限 |
| --- | --- | --- | --- |
| `GET` | `/api/purchase-orders?status=<status>` | 查询采购订单列表，可按状态筛选 | 登录会话 |
| `GET` | `/api/purchase-orders/{id}` | 查询采购订单详情和明细 | 登录会话 |
| `GET` | `/api/purchase-orders/{id}/available-inbound` | 查询可关联入库的已审核订单 | `admin.route.purchase.inbound` |
| `POST` | `/api/purchase-orders` | 新建采购申请 | `admin.purchase.order.create` |
| `PUT` | `/api/purchase-orders/{id}` | 修改 `draft`、`pending` 或 `rejected` 的普通订单 | `admin.purchase.order.edit` |
| `DELETE` | `/api/purchase-orders/{id}` | 删除未审核订单 | `admin.purchase.order.delete` |
| `POST` | `/api/purchase-orders/{id}/audit` | 审核待审核订单 | `admin.purchase.order.audit` |
| `POST` | `/api/purchase-orders/inbound/{id}/audit` | 采购审核独立入库并转正式订单，使用入库 ID | 采购订单与采购审核 |
| `POST` | `/api/purchase-orders/{id}/reject` | 退回待审核采购订单或采购申请 | 采购订单与采购审核 |
| `POST` | `/api/purchase-orders/inbound/{id}/reject` | 退回尚未入库的独立单，使用入库 ID | 采购订单与采购审核 |
| `POST` | `/api/purchase-orders/{id}/short-close` | 仓库申请、采购处理短收结案 | 按操作分别检查采购执行或采购订单与采购审核 |
| `DELETE` | `/api/purchase-orders/{id}/audit` | 反审核尚未入库的已审核订单 | `admin.purchase.order.reverse_audit` |

仓库端申请使用 `POST /api/purchase-inbound-applications` 和
`PUT /api/purchase-inbound-applications/{id}`，权限为 `admin.route.purchase.inbound`。
修改接口允许尚未被入库的 `draft`、`pending`、`rejected` 申请调整物料和申请数量，
并校验 `version`。新建和修改共用申请字段，忽略仓库端提交的采购和付款字段。
修改时保留原单号及退回记录，按新申请重新计算数量。反审核后残留的实际采购数量、
供应商、价格、发票和付款设置会在保存时重置，仓库无需填写含税单价。
采购端可审核或退回已提交的仓库申请，物料和申请数量由仓库通过申请接口修改。

`status` 只能传 `draft`、`pending`、`approved`、`partial`、`completed`、
`cancelled` 或 `rejected`。新建和编辑接口只允许保存 `draft` 或 `pending`；
`approved`、`partial`、`completed` 由审核和采购入库流程自动产生。

#### 新建或修改采购申请

- **URL**：`POST /api/purchase-orders` 或 `PUT /api/purchase-orders/{id}`
- **请求格式**：JSON
- **说明**：明细中的供应商、单价和金额可以在申请阶段留空，审核时必须补齐供应商和单价。
  采购数量必须大于 `0`；空白行会被忽略，但至少要保留一条有效明细。

**请求示例**：

```json
{
  "orderNo": "",
  "orderDate": "2026-10-05",
  "expectedDate": "2026-10-12",
  "storeId": 1,
  "purchaser": "采购员",
  "creator": "当前账户",
  "paymentAmount": 10000,
  "otherFees": 0,
  "settlementAccount": "",
  "currentPayment": 5000,
  "invoiceRequired": true,
  "paymentMethod": "bank_transfer",
  "paymentAccountId": 3,
  "remark": "门店原材料申请",
  "status": "pending",
  "items": [
    {
      "productId": 12,
      "productCode": "RM-012",
      "productName": "果糖原浆",
      "warehouseId": 2,
      "specification": "25kg/桶",
      "unit": "桶",
      "orderedQty": 10,
      "supplierId": null,
      "unitPrice": 100,
      "taxRate": 13,
      "amount": 1000,
      "remark": ""
    }
  ]
}
```

**表头字段**：

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `orderNo` | string | 否 | 为空时由后端按 `CG + 日期 + ID` 生成 |
| `orderDate` | string | 是 | 申请日期，格式为 `YYYY-MM-DD` |
| `expectedDate` | string | 否 | 预计到货日期；前端默认申请日期后 7 天 |
| `storeId` | integer | 是 | 申请门店 ID；明细仓库和对公账户必须属于该门店 |
| `purchaser` | string | 否 | 采购人；申请阶段可先留空 |
| `creator` | string | 否 | 制单人名称快照 |
| `paymentAmount` | number/null | 否 | 折后金额；省略时使用明细金额合计，前端默认随合计填充 |
| `otherFees` | number | 否 | 其它费用，默认 `0`，不能为负数 |
| `settlementAccount` | string | 条件 | 其它付款方式的说明；对公账户名称由后端写入快照 |
| `currentPayment` | number | 否 | 录入的实付金额，审核通过时确认，默认 `0`；允许超过折后金额与其它费用合计，超出部分计为预付款 |
| `invoiceRequired` | boolean | 否 | 需要发票，默认 `false`；关联入库应付继承此标记 |
| `paymentMethod` | string | 条件 | 已付金额大于零时必填：`cash`、`wechat`、`acceptance`、`bank_transfer`、`other` |
| `paymentAccountId` | integer/null | 条件 | 公对公付款时选择本门店银行账户 ID |
| `remark` | string | 否 | 单据备注，最多 500 字符 |
| `status` | string | 否 | 默认 `draft`；提交审核使用 `pending` |
| `items` | array | 是 | 至少一条有效采购明细 |

**明细字段**：

| 字段 | 类型 | 申请阶段 | 审核阶段 | 说明 |
| --- | --- | --- | --- | --- |
| `productType` | string | 否 | 否 | `raw-material`（默认）或 `finished-product`，决定商品 ID 所属档案表 |
| `productId` | integer | 否* | 否* | 原材料或成品 ID；填写后由后端补全名称、编码、规格和单位 |
| `productName` | string | 是* | 是* | 商品名称快照；`productId` 和名称至少填写一个 |
| `warehouseId` | integer | 否 | 否 | 申请阶段可预填仓库，入库前仍可调整 |
| `orderedQty` | number | 是 | 是 | 采购数量，必须大于 `0` |
| `supplierId` | integer | 否 | 是 | 逐行采购供应商，必须为启用供应商 |
| `unitPrice` | number | 条件 | 条件 | 未税采购单价，不能为负数；需要发票或审核时必须有单价，可由 `taxIncludedPrice` 反算。由含税单价反算时允许提交高于界面显示精度的值，服务端按实际单价精度计算行金额和税额 |
| `taxIncludedPrice` | number/null | 否 | 否 | 含税价录入时提交原始含税单价，服务端用该值反算未税单价，并按有效数量乘含税单价计算含税金额；`null` 表示以未税单价计价 |
| `taxRate` | number | 否 | 否 | 税点百分数，范围 0–100；`invoiceRequired: true` 时新明细缺省为 13，否则按 0 计算；已保存的 0 税点保留 |
| `amount` | number | 否 | 否 | 行金额；省略时由 `orderedQty × unitPrice` 计算 |
| `receivedQty` | number | 否 | 否 | 已入库数量，范围为 `0` 到采购数量 |
| `remark` | string | 否 | 否 | 明细备注 |

带 `*` 的两个物料字段至少填写一个。供应商是明细级字段，同一采购订单可以包含多个供应商。
`supplierId` 全部相同且全部填写时，响应中的主 `supplierId` 会同步为该供应商；供应商不一致时主字段为空，
以明细供应商为准。

**应付字段计算**：

```text
estimatedAmount = paymentAmount + otherFees
未确认入库应付时：currentPayable = max(0, estimatedAmount - currentPayment)
已确认入库应付时：currentPayable = max(0, confirmedPayable - allocatedAmount)
orderPayable = confirmedPayable
采购订单列表展示使用 estimatedAmount 作为应付金额，currentPayment 作为付款金额。
estimatedUnpaidAmount = max(0, estimatedAmount - currentPayment)
prepaidAmount = max(0, currentPayment - estimatedAmount)
purchasePaymentStatus = prepaid / paid / partial / unpaid
supplierPayable = 所选明细供应商在 supplier_account_transactions 中的应付余额合计
```

明细响应包含 `taxRate`、`taxAmount`、`taxIncludedPrice`、`taxIncludedAmount`，表头增加 `totalTaxAmount`、`totalTaxIncludedAmount`；`totalAmount` 仍为不含税合计。`paymentAmount` 缺省使用含税合计，客户端手动填写的折后金额仍优先；税额由后端按有效采购数量（实际采购数量优先）和单价计算，不信任客户端传入的税额。关联入库继承已审核采购明细税点，按本批实收数量重算税额。

采购订单新增、编辑、补齐审核和详情的“需要发票”统一位于顶部第一排；前端新增及首次补齐未定价的仓库单据默认勾选，已保存的开票选择和税点保留。勾选后在采购单价右侧依次展示含税单价、税点及含税金额，含税单价及自动计算的含税金额必填。从含税价录入时，客户端提交未舍入的未税 `unitPrice`、原始 `taxIncludedPrice` 和 `taxRate`；服务端以原始含税单价为准重新计算：含税金额为有效数量乘含税单价，未税金额由完整精度反算，税额为两者差额，均按分四舍五入。计价来源存入明细的 `tax_included_price`，响应 `priceBasis: included`，编辑、审核、直接入库补价和关联入库均保留该口径。未税价录入时提交 `taxIncludedPrice: null`，响应 `priceBasis: exclusive`，仍按未税单价计算税额。服务端不信任客户端行金额。仓库申请和直接入库无需结算流程不要求采购金额。底部仍保留完整财务字段，直接入库单的结算归属仍位于申请备注右侧。

保存或修改草稿、提交审核仅记录付款信息。`pendingPayment` 表示有待确认付款，`paidAmount` 为已确认金额，允许预付。采购审核时公对公付款生成 `purchase_order_payment` 银行流水，余额不足返回 `409` 并回滚审核。旧单已有同门店、同账户、同金额的有效流水时直接沿用，变更后审核则冲销原流水再记账。现金、微信、承兑、其它不改变银行账户。关联入库按实际应付自动核销，后续供应商付款仍使用付款接口。

对公账户选项使用 `GET /api/bank-accounts/options?storeId={id}`，按登录账号的门店范围过滤。默认响应不含余额；点击眼睛图标时附加 `includeBalance=1` 获取各账户的最新 `balance`。

**成功响应**：新建返回 HTTP `201`，修改返回 HTTP `200`。

```json
{
  "success": true,
  "id": 18,
  "purchaseOrder": {
    "orderId": 18,
    "orderNo": "CG202610050018",
    "orderDate": "2026-10-05",
    "expectedDate": "2026-10-12",
    "storeId": 1,
    "storeName": "总部店",
    "status": "pending",
    "purchaser": "采购员",
    "creator": "当前账户",
    "paymentAmount": 10000,
    "otherFees": 0,
    "settlementAccount": "对公账户名称",
    "currentPayment": 5000,
    "paidAmount": 5000,
    "invoiceRequired": true,
    "paymentMethod": "bank_transfer",
    "paymentAccountId": 3,
    "totalQuantity": 10,
    "totalAmount": 0,
    "orderPayable": 0,
    "estimatedAmount": 10000,
    "estimatedUnpaidAmount": 5000,
    "prepaidAmount": 0,
    "purchasePaymentStatus": "partial",
    "currentPayable": 5000,
    "supplierPayable": 0,
    "items": []
  }
}
```

列表接口返回采购订单数组，详情接口直接返回单个采购订单对象；每条明细还会返回
`orderItemId`、`warehouseName`、`supplierName`、`remainingQty` 和 `receivedQty`。

#### 审核、反审核和关联入库

- `POST /api/purchase-orders/{id}/audit` 只接受 `pending` 订单。可以不带请求体，审核已保存的明细；
  如果需要在审核时修改表头或明细，应提交包含 `items` 的完整请求，以补齐供应商、单价、仓库或付款信息。
- 审核会重新校验每行采购数量、启用供应商和采购单价，成功后状态变为 `approved`，并记录审核人和审核时间。
- `DELETE /api/purchase-orders/{id}/audit` 只允许反审核 `approved` 订单；已有入库单（含草稿）或入库数量时返回 HTTP `409`。
- `GET /api/purchase-orders/{id}/available-inbound` 只允许没有待审短收申请的 `approved` 或 `partial` 订单。响应含订单 `version` 与首批单号 `inboundDocumentNo`。提交关联入库应传 `purchaseOrderId`、`purchaseOrderVersion`，明细传 `purchaseOrderItemId`。
- 服务端按同一采购明细汇总本次数量，再用最新待收量校验。超收须提供最新订单版本、`confirmOverReceipt: true` 和 1 至 300 字的 `overReceiptReason`，缺少确认或版本过期返回 `409`。入库后按实收累计，`remainingQty` 最低为 0。
- 退回接口接收 `version`、`reason` 和可选的明细 `itemId`。退回状态为 `rejected`，`reviewHistory` 保留原因、经办人和退回时的明细。按原 ID 修改并重提。
- 短收接口接收 `version`、`action`。仓库对已部分入库且无入库草稿的订单提交 `request` 和 `reason`，`shortClosure.status` 变为 `pending` 并暂停收货。采购提交 `decline` 和原因后恢复补收，提交 `approve` 后订单状态为 `completed` 且 `shortClosure.status` 为 `closed`。尚有待匹配的提前开票金额时不能结案。结案保留实际数量和进度。
- 同一采购订单的各入库批次共用 `documentNo`，每批保留独立的 `id`、`documentDate`、`createdAt` 和审核状态。默认列表接口及全部入库台账仍返回每批记录。
- 采购订单响应增加 `inboundDeletedAt`：采购入库整组删除后设置此时间，采购入库列表不再生成该订单的待入库占位行；从采购订单重新创建入库时清空此标记。

常见错误状态码：订单不存在 `404`；状态不允许当前操作 `409`；字段校验失败 `400`；
缺少对应后台权限 `403`。

### 11.1 获取供应商列表

- **URL**: `/api/suppliers`
- **Method**: `GET`
- **说明**: 获取供应商基础资料，默认返回所有状态的记录

**Query 参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `storeId` | integer | 否 | 返回该门店及未指定门店的供应商 |
| `status` | string | 否 | 按状态筛选：`active` 或 `inactive` |

**响应示例**:

```json
[
  {
    "id": 1,
    "supplierCode": "SUP-001",
    "supplierName": "华中原料供应有限公司",
    "storeId": 1,
    "contactPerson": "王经理",
    "phone": "13800000000",
    "address": "湖北省武汉市",
    "taxNumber": "91420100XXXXXXXX",
    "bankName": "中国银行武汉分行",
    "bankAccount": "1234567890",
    "remark": "月结供应商",
    "status": "active",
    "createdAt": "2026-09-08 10:00:00",
    "updatedAt": "2026-09-08 10:00:00"
  }
]
```

### 11.2 新增供应商

- **URL**: `/api/suppliers`
- **Method**: `POST`

**请求参数**:

```json
{
  "supplierCode": "SUP-001",
  "supplierName": "华中原料供应有限公司",
  "storeId": 1,
  "contactPerson": "王经理",
  "phone": "13800000000",
  "address": "湖北省武汉市",
  "taxNumber": "91420100XXXXXXXX",
  "bankName": "中国银行武汉分行",
  "bankAccount": "1234567890",
  "remark": "月结供应商",
  "status": "active"
}
```

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `supplierName` | string | 是 | 供应商名称；兼容别名 `name` |
| `supplierCode` | string | 否 | 供应商编号；兼容别名 `code`，非空时全局唯一 |
| `storeId` | integer | 否 | 所属门店 ID |
| `contactPerson` | string | 否 | 联系人 |
| `phone` | string | 否 | 联系电话 |
| `address` | string | 否 | 联系地址 |
| `taxNumber` | string | 否 | 税号 |
| `bankName` | string | 否 | 开户银行 |
| `bankAccount` | string | 否 | 银行账号 |
| `remark` | string | 否 | 备注 |
| `status` | string | 否 | 默认 `active` |

**成功响应**: HTTP `201`

```json
{
  "success": true,
  "supplier": {
    "id": 1,
    "supplierCode": "SUP-001",
    "supplierName": "华中原料供应有限公司",
    "status": "active"
  }
}
```

供应商编号重复时返回 HTTP `409`；名称为空或字段格式错误时返回 HTTP `400`。

### 11.3 更新供应商

- **URL**: `/api/suppliers/<int:supplier_id>`
- **Method**: `PUT`
- **说明**: 支持只传需要修改的字段，字段定义与新增供应商相同

**请求示例**:

```json
{
  "contactPerson": "李经理",
  "phone": "13900000000",
  "remark": "联系人已更新"
}
```

**成功响应**:

```json
{
  "success": true,
  "supplier": {
    "id": 1,
    "supplierCode": "SUP-001",
    "supplierName": "华中原料供应有限公司",
    "contactPerson": "李经理",
    "phone": "13900000000",
    "status": "active"
  }
}
```

供应商不存在时返回 HTTP `404`，编号冲突时返回 HTTP `409`。

### 11.4 删除或停用供应商

- **URL**: `/api/suppliers/<int:supplier_id>`
- **Method**: `DELETE`
- **说明**: 未被入库单引用时物理删除；已被引用时保留历史资料并把状态改为 `inactive`

**成功响应示例**:

```json
{
  "success": true,
  "message": "供应商已停用"
}
```

供应商不存在时返回 HTTP `404`。

### 11.5 获取入库单列表

- **URL**: `/api/stock-inbounds`
- **Method**: `GET`
- **说明**: 按 ID 倒序返回入库单；每张单据包含 `items` 明细数组

**Query 参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `type` | string | 否 | 按入库单表头默认类型筛选：`raw-material` 或 `finished-product`；关联采购入库的商品行另有各自的 `productType` |
| `businessType` | string | 否 | `purchase`（原材料采购及关联采购申请的成品采购入库）或 `production`（未关联采购申请的成品生产完工入库）；不传时返回全部入库记录 |
| `status` | string | 否 | `draft`、`reviewed`、历史兼容 `posted` 或 `cancelled` |

**响应示例**:

```json
[
  {
    "id": 12,
    "documentNo": "RK20260908012",
    "documentDate": "2026-09-08",
    "type": "raw-material",
    "storeId": 1,
    "warehouseId": 2,
    "supplierId": 1,
    "workshop": "",
    "status": "reviewed",
    "totalQuantity": 98.5,
    "totalTax": 158.09,
    "totalAmount": 1374.13,
    "postedAt": "2026-09-08 14:30:00",
    "createdAt": "2026-09-08 14:25:00",
    "updatedAt": "2026-09-08 14:30:00",
    "items": [
      {
        "id": 28,
        "inbound_id": 12,
        "line_no": 1,
        "productType": "raw-material",
        "productId": 3,
        "productCode": "RM-003",
        "productName": "轻质碳酸钙",
        "receivedQty": 98.5,
        "batchNo": "20260908-A",
        "unitPrice": 12.3456,
        "taxRate": 13,
        "taxAmount": 158.09,
        "totalAmount": 1374.13
      }
    ]
  }
]
```

### 11.6 获取入库单详情

- **URL**: `/api/stock-inbounds/<int:inbound_id>`
- **Method**: `GET`
- **说明**: 返回指定入库单的表头、汇总和全部明细

入库单不存在时返回 HTTP `404`：

```json
{
  "success": false,
  "message": "入库单不存在"
}
```

### 11.7 新建入库单

- **URL**: `/api/stock-inbounds`
- **Method**: `POST`
- 独立进货单保存后等待采购审核。关联已审核采购订单的入库在保存时直接过账并累计采购实收数量。

**请求参数**:

```json
{
  "documentNo": "RK20260908012",
  "documentDate": "2026-09-08",
  "type": "raw-material",
  "storeId": 1,
  "warehouseId": 2,
  "supplierId": 1,
  "workshop": null,
  "inspector": "张质检",
  "qualityNo": "QJ-20260908-001",
  "remark": "采购到货",
  "attachments": [
    {
      "name": "送货单.pdf",
      "size": 128000,
      "type": "application/pdf"
    }
  ],
  "status": "draft",
  "items": [
    {
      "productId": 3,
      "productCode": "RM-003",
      "productName": "轻质碳酸钙",
      "specification": "1250目 / 40kg",
      "unit": "公斤",
      "expectedQty": 100,
      "receivedQty": 98.5,
      "binCode": "A-01-03",
      "batchNo": "20260908-A",
      "unitPrice": 12.3456,
      "taxRate": 13,
      "remark": "抽检合格"
    }
  ]
}
```

**表头字段**:

| 参数 | 类型 | 草稿必填 | 审核必填 | 说明 |
|------|------|------|------|------|
| `documentNo` | string | 否 | 否 | 首批为空时按系统「单号规则设置」生成；同一采购订单后续批次由后端沿用首批单号，其他采购单/独立入库不得重号 |
| `documentDate` | string | 是 | 是 | 本批入库日期，使用 `YYYY-MM-DD`；补充入库默认当天并独立保存，`createdAt` 记录服务端保存时间 |
| `type` | string | 是 | 是 | `raw-material` 或 `finished-product` |
| `documentSource` | string | 否 | 否 | `purchase-order`、`other` 或 `production`；关联采购订单时由后端固定为 `purchase-order`。独立采购入库传 `other`；未指定的原材料入库按 `other`、成品入库按 `production` 处理 |
| `storeId` | integer | 否 | 否 | 门店 ID |
| `warehouseId` | integer | 是 | 是 | 默认目标仓库 ID，必须存在；未指定明细仓库时使用此仓库 |
| `supplierId` | integer | 否 | 否 | 供应商 ID；仅允许关联采购订单的入库使用，独立入库不能填写供应商 |
| `purchaseOrderId` | integer | 否 | 否 | 关联已审核采购订单；原材料和成品采购入库均保留此关联，保存过账后回写采购明细的已入库数量 |
| `workshop` | string | 否 | 否 | 成品生产车间/班组，当前为选填 |
| `inspector` | string | 否 | 否 | 检验员 |
| `qualityNo` | string | 否 | 否 | 质检单号 |
| `remark` | string | 否 | 否 | 备注，最多保存 200 字符 |
| `attachments` | array | 否 | 否 | 附件元数据数组，见下方说明 |
| `status` | string | 否 | 否 | 默认 `draft`；审核接口自动设为 `reviewed`，新建/修改不能直接传 `reviewed` 或 `posted` |
| `postOnSave` | boolean | 否 | 否 | 仅兼容旧独立入库请求，不能触发入库 |
| `purchaseOrderVersion` | integer | 否 | 否 | 关联采购订单的最新版本，超收必填 |
| `confirmOverReceipt` | boolean | 否 | 否 | 超收时须显式传 `true` |
| `overReceiptReason` | string | 否 | 否 | 超收时填写 1 至 300 字的原因 |
| `idempotencyKey` | string | 否 | 否 | 保存并入库时前端提交唯一幂等键，同一请求重试返回原结果，不重复入库；也可使用 `Idempotency-Key` 请求头 |
| `items` | array | 否 | 是 | 草稿允许空数组；审核时必须至少一条有效明细 |

**明细字段**:

| 参数 | 类型 | 审核必填 | 说明 |
|------|------|----------|------|
| `productId` | integer | 业务必填 | 物料 ID；按入库类型关联 `products` 或 `raw_material_products` |
| `productType` | string | 关联采购时是 | `raw-material` 或 `finished-product`；独立入库省略时使用表头 `type`，关联采购时按对应采购明细类型校验并入账 |
| `purchaseOrderItemId` | integer | 关联入库时必填 | 关联采购订单明细 ID；保存时校验物料、类型和余量，超收须确认并填写原因 |
| `productCode` | string | 否 | 物料编码；请求也兼容 `code` |
| `productName` | string | 否 | 物料名称快照；请求也兼容 `name`，前端选择物料后自动填充 |
| `warehouseId` | integer | 否 | 该行目标仓库 ID，必须存在；省略时继承单据的 `warehouseId`，响应也返回此字段；审核按各行仓库写入库存和流水 |
| `specification` | string | 否 | 规格型号 |
| `unit` | string | 否 | 基本计量单位文本 |
| `expectedQty` | number | 否 | 本批应收数量；补充入库表单默认采购明细剩余数量，关联订单时前端只读 |
| `receivedQty` | number | 是 | 实收数量，必须大于 `0` |
| `binCode` | string | 否 | 货位编码 |
| `batchNo` | string | 是 | 批次号 |
| `unitPrice` | number | 否 | 未税单价；前端显示 4 位小数，含税反算值提交完整精度 |
| `taxIncludedPrice` | number/null | 否 | 原始含税单价；非空时以该价格计算含税金额，关联入库继承采购明细的计价来源 |
| `taxRate` | number | 否 | 百分数，例如 `13` 代表 13%，不是 `0.13` |
| `remark` | string | 否 | 行备注 |

> 审核时必须提供 `productId`。当前接口兼容只带 `productName` 的历史草稿明细，但没有 `productId` 的明细不能通过审核，不会更新库存余额，也不会生成库存流水。

金额字段由服务端重新计算，不信任客户端传入值：

```text
未税价录入：
amount = round(receivedQty × unitPrice, 2)
taxAmount = round(receivedQty × unitPrice × taxRate ÷ 100, 2)
totalAmount = amount + taxAmount

含税价录入：
unitPrice = taxIncludedPrice ÷ (1 + taxRate ÷ 100)
amount = round(receivedQty × unitPrice, 2)
totalAmount = round(receivedQty × taxIncludedPrice, 2)
taxAmount = totalAmount - amount
```

行税额、行价税合计和单据汇总均使用十进制定点计算，金额保留 2 位小数。

**成功响应**: HTTP `201`

```json
{
  "success": true,
  "message": "入库单保存成功",
  "id": 12,
  "stockIn": {
    "id": 12,
    "documentNo": "RK20260908012",
    "documentDate": "2026-09-08",
    "type": "raw-material",
    "status": "draft",
    "purchaseOrderId": 18,
    "totalQuantity": 98.5,
    "totalTax": 158.09,
    "totalAmount": 1374.13,
    "postedAt": null,
    "items": [
      {
        "id": 28,
        "inbound_id": 12,
        "line_no": 1,
        "product_type": "raw-material",
         "purchaseOrderItemId": 42,
        "productId": 3,
        "productCode": "RM-003",
        "productName": "轻质碳酸钙",
        "receivedQty": 98.5,
        "batchNo": "20260908-A",
        "unitPrice": 12.3456,
        "taxRate": 13,
        "taxAmount": 158.09,
        "totalAmount": 1374.13
      }
    ]
  }
}
```

> `attachments` 当前只把文件名、大小、MIME 类型等 JSON 元数据写入入库单，尚未提供附件二进制上传接口。

直接传 `reviewed` 或 `posted` 仍返回 HTTP `400`。当前公共进货表单校验门店、仓库、日期、商品、正数实收数量和批次号；独立进货无需提前填写供应商或单价，采购审核时再补齐。首次创建成功返回 `201`，同一幂等请求重放返回 `200`。

### 11.8 修改未采购审核的入库单

- **URL**: `/api/stock-inbounds/<int:inbound_id>`
- **Method**: `PUT`
- 可修改未审核或退回的独立单，重提后等待采购审核。关联采购订单的入库草稿保存时自动过账。

请求字段与“新建入库单”相同。保存时会替换该单据的全部明细，不是局部合并明细。

原材料出库自动生成的待补齐成品入库单通过此接口补齐仓库及成品明细；入库人员可以修改或清空表头 `remark`。此类关联入库单的 `remark` 最长 500 字符，其他入库单保持 200 字符；补齐保存不增加成品库存。

已入库（`reviewed` 或 `posted`）的进货单不能直接改写，返回 HTTP `409`。修改未入库单据时应提交最新 `version` 和幂等键。

**成功响应**:

```json
{
  "success": true,
  "message": "入库单更新成功",
  "stockIn": {
    "id": 12,
    "documentNo": "RK20260908012",
    "status": "draft"
  }
}
```

请求直接传入 `reviewed` 或 `posted` 返回 HTTP `400`，消息为“请通过审核接口变更审核状态”。除上述独立进货单外，已入库单据不可再次修改，返回 HTTP `409`：

```json
{
  "success": false,
  "message": "已审核单据不可修改"
}
```

### 11.9 作废入库单

- **URL**: `/api/stock-inbounds/<int:inbound_id>`
- **Method**: `DELETE`
- **说明**: 未审核单据调用后变为 `cancelled`，不物理删除记录；对已红冲单据再次调用，会物理删除单据头及明细

**成功响应**:

```json
{
  "success": true,
  "message": "入库单已作废"
}
```

已审核单据不能直接红冲，返回 HTTP `409`，消息为“已审核单据不能直接删除，请先反审核”；入库单不存在时返回 HTTP `404`。

再次删除已红冲单据时，成功响应增加 `deleted: true`，消息为“已红冲入库单已删除”。重新启用使用 `POST /api/stock-inbounds/{id}/restart`，将 `cancelled` 恢复为 `draft`，返回更新后的 `stockIn`；其他状态返回 HTTP `409`。

#### 采购入库批量删除

- **URL**: `/api/purchase-inbounds/bulk-delete`
- **Method**: `POST`
- **权限**: `admin.purchase.order.delete`；涉及已审核批次还需 `admin.inventory.stock_inbound.audit`

```json
{
  "purchaseOrderIds": [12, 13],
  "inboundIds": [20]
}
```

`purchaseOrderIds` 删除整条采购入库及其所有批次，保留采购订单并设置 `inboundDeletedAt`；采购订单审核通过后不可删除关联入库；`inboundIds` 用于没有关联采购订单的其他入库，包括原材料和成品。两个数组分别最多 500 项，不允许删除生产完工入库或单独删除关联采购订单的一批。

已审核批次同步回退库存余额、成品库存、库存流水和采购明细累计数量，未审核批次不影响库存。全部删除在同一事务内完成，库存已消耗不足以回退时返回 HTTP `409`，不会部分删除；权限不足返回 `403`。

成功返回 `{ "success": true, "message": "采购入库记录已删除", "deletedCount": 3 }`，其中 `deletedCount` 为删除的实际入库批次数。

### 11.10 获取库存余额

- **URL**: `/api/stock-balances`
- **Method**: `GET`
- **说明**: 按登录账号的数据范围汇总在库量、预占量、可用量和库存金额，结果按物料类型、物料、仓库和门店分组。

**Query 参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `type` | string | 否 | `raw-material` 或 `finished-product` |
| `storeId` | integer | 否 | 门店 ID |
| `warehouseId` | integer | 否 | 仓库 ID |
| `activeStoresOnly` | integer | 否 | 设为 `1` 只查询启用门店 |

**响应示例**:

```json
[
  {
    "productType": "raw-material",
    "productId": 3,
    "warehouseId": 2,
    "storeId": 1,
    "quantity": 98.5,
    "reservedQuantity": 0,
    "availableQuantity": 98.5,
    "averageUnitCost": 12.3456,
    "inventoryAmount": 1215.04,
    "updatedAt": "2026-09-08 14:30:00"
  }
]
```

`averageUnitCost` 按同一物料、仓库、门店、货位和批次的有效入库流水进行加权计算，
`inventoryAmount` 为当前库存余额乘以对应加权入库单价后的汇总金额（不含税）。没有单价的历史余额按 `0` 计价。
成品预占量来自未发货销售单。可用量等于 `quantity` 减 `reservedQuantity`。

### 11.10.1 后台首页库存概览

- **URL**: `/api/admin/dashboard/inventory`
- **Method**: `GET`
- **权限**: 登录账号具有后台访问能力及 `admin.route.dashboard`，同时具有
  `admin.route.inventory.products`（成品）或 `admin.route.inventory.materials`（原材料）；超级管理员直接通过。
- **数据范围**: 服务端仅汇总有对应库存权限的物料类型，并同时按账号授权门店和仓库过滤。
  只具备原材料权限时，不读取、返回成品商品档案数量。

**响应结构**:

```json
{
  "success": true,
  "inventoryAmount": 0,
  "productTypes": ["finished-product", "raw-material"],
  "products": {
    "total": 0,
    "enabled": 0,
    "disabled": 0,
    "lowStock": 0
  },
  "updatedAt": "2026-10-21 12:00:00"
}
```

示例中的 `0` 仅表示空数据；实际值从数据库查询，不是固定默认值。`inventoryAmount` 复用
第 11.10 节的库存成本口径（不含税），只包括有权限类型的已入账库存，不按零售价估值。
没有单价的历史库存按零计价。成品档案和可用量采用第 4.4.1 节的库存口径，默认统计启用门店，
支持 `storeId` 和 `warehouseId` 筛选。`enabled`/`disabled` 按商品档案启用状态统计。
`lowStock` 统计已启用且可用量不大于零或低于最低库存的商品。没有成品读取权限时 `products` 为 `null`。
接口仅返回汇总，不返回订单、员工资料或库存明细。未登录返回 `401`，权限不足返回 `403`。

#### 首页其他数据与展示口径

`src/views/admin/Dashboard.vue` 同时复用以下已存在接口，不新增权限代码：

| 区域 | 数据来源 | 口径 |
|------|----------|------|
| 今日订单与日/周/月趋势 | `GET /api/orders`，要求 `touch.order.read` | 只统计服务端返回的授权门店订单；优先按 `order_date/orderDate`，否则按 `date` |
| 今日订单额和趋势订单金额 | 同上 | 优先使用 `should_receive`，保留显式零金额；兼容旧单的折后金额、价税合计或未税小计及其它费用，缺失财务信息的历史单不贡献金额 |
| 本月完成订单额 | 同上 | `completed`/`shipped` 且 `completed_date`（缺失时 `shipped_date`）在本月截至今日的订单应收金额，不等同现金收入；后续发货会更新完成日期，沿用现有订单状态口径 |
| 订单待办 | 同上 | 未完成为 `pending`，待补充物流为 `completed`；待过账销售单为 `shipped`、`audit_state=0`，且同时具备订单编号及商品明细的销售单 |
| 商品概览与库存成本 | `GET /api/admin/dashboard/inventory` | 使用本节的服务端授权汇总 |
| 员工概览 | `GET /api/admin/employees`，要求 `admin.employee.read` | 员工档案总数；`active`/`probation` 在职人数；`accountStatus=active` 启用账号人数 |

“日”展示今日 24 小时，“周”展示周一至今日，“月”展示月初至今日，缺少订单的日期补零；
页面日期按浏览器本地时间计算，金额不代表已审核收入或现金收款。每次进入首页或手动刷新
会重新读取各区域接口，部分请求失败不影响其他区域；失败/无权限显示不可用，不用虚假零值替代。
旧占位中的“待跟进客户订单”“检验制单项目”和“广告管理”没有对应业务接口/页面，已移除；
快捷入口按现有业务路由与账号权限展示。

### 11.11 获取库存流水

- **URL**: `/api/stock-movements`
- **Method**: `GET`
- **说明**: 查询已经实际影响库存的入库与出库流水。结果按来源单据、物料、门店和仓库聚合。原材料、成品库存明细均使用后端分页，默认每页 20 条，按来源单据的业务日期倒序展示。未审核草稿不会生成库存流水；盘点和调拨反审核会保留原审核流水并追加独立冲回流水，这两类记录均可在历史中查询。已审核单据即使软删除，商品历史仍保留原流水和冲回流水。

**Query 参数**:

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `productId` | integer | 是 | 商品或原材料 ID |
| `type` | string | 否 | `raw-material` 或 `finished-product`，默认 `raw-material` |
| `storeId` | integer | 否 | 按门店 ID 筛选 |
| `warehouseId` | integer | 否 | 按仓库 ID 筛选 |
| `page` | integer | 否 | 页码，从 `1` 开始；传入 `page` 或 `pageSize` 启用分页响应 |
| `pageSize` | integer | 否 | 每页条数，默认 `20`，可选 `20`、`30`、`50` |
| `keyword` | string | 否 | 在全部符合权限及门店、仓库条件的单据中搜索编号、用途、单据日期、类型或仓库名称 |
| `movementType` | string | 否 | `all`（默认）、`in`、`out`、`produced`（关联成品产出的原材料出库） |
| `sortDirection` | string | 否 | 按业务日期 `desc`（默认）或 `asc` 排序；同日按原单据创建时间、单据 ID 与编号排序，同一单据的多次发货/撤销再按流水 ID 排序 |
| `limit` | integer | 否 | 兼容旧调用：未传分页参数时返回数组，仍按业务日期排序，默认 `200` 条，范围 `1-500`；分页时忽略 |

**请求示例**:

```http
GET /api/stock-movements?type=raw-material&productId=3&storeId=2&warehouseId=1&page=1&pageSize=20
```

**响应示例**:

```json
{
  "pagination": { "page": 1, "pageSize": 20, "total": 2, "totalPages": 1 },
  "summary": {
    "totalCount": 2,
    "inCount": 1, "inQuantity": 200,
    "outCount": 1, "outQuantity": 800,
    "producedCount": 1, "producedQuantity": 800
  },
  "records": [
    {
      "movementType": "out",
      "receiptType": "raw-material",
      "sourceDocumentId": 5,
      "documentNo": "YLCK202609160005",
      "productType": "raw-material",
      "productId": 3,
      "warehouseId": 1,
      "storeId": 2,
      "quantity": 800.0,
      "balanceAfter": 100,
      "unitPrice": null,
      "totalAmount": null,
      "createdAt": "2026-09-16 08:21:30",
      "documentDate": "2026-09-16",
      "storeName": "中固",
      "warehouseName": "中固车间",
      "remark": "灌缝胶",
      "producedQuantity": 800.0,
      "batchNos": "2026-09-09"
    },
    {
      "movementType": "in",
      "receiptType": "raw-material",
      "sourceDocumentId": 11,
      "documentNo": "RK20260909349",
      "productType": "raw-material",
      "productId": 3,
      "warehouseId": 1,
      "storeId": 2,
      "quantity": 200.0,
      "balanceAfter": 900,
      "unitPrice": 15.0,
      "totalAmount": 3390.0,
      "createdAt": "2026-09-16 08:06:58",
      "documentDate": "2026-09-09",
      "storeName": "中固",
      "warehouseName": "中固车间",
      "remark": "",
      "producedQuantity": null,
      "batchNos": "2026-09-09"
    }
  ]
}
```

**字段说明**:

| 字段 | 类型 | 说明 |
|------|------|------|
| `movementType` | string | `in` 入库，`out` 出库 |
| `documentDate` | string | 原单据业务日期：入库日期、原材料使用日期、销售订单日期或退货日期；业务日期为空时取原单据创建时间，来源单据不存在时才回退到流水时间 |
| `createdAt` | string | 实际记账时间，仅在展开详情中查看，不作为明细默认显示及分页排序日期 |
| `balanceAfter` | number | 同一门店、仓库中，按业务日期及原单据创建顺序累计到本单后的结存；先合并同一单据的批次，再在全部有效流水上计算，切换正倒序、翻页或搜索不会重算成当前可见记录的合计 |
| `documentNo` | string | 来源入库单或原材料出库单编号 |
| `quantity` | number | 本单实际入库或出库数量，始终返回正数，由 `movementType` 表示方向 |
| `remark` | string | 对应来源单据的备注，包括入库、原材料出库、销售订单及退货单 |
| `producedQuantity` | number/null | 原材料出库单的成品数量；入库流水返回 `null` |
| `unitPrice` | number/null | 入库加权单价；出库流水返回 `null` |
| `totalAmount` | number/null | 入库金额合计；出库流水返回 `null` |
| `batchNos` | string | 本单涉及的库存批次，多个批次使用逗号连接 |

`pagination.total` 为搜索及类型筛选后的单据总数；`summary` 为当前权限、商品、门店及仓库范围内的全部累计统计，不随翻页或关键词、类型筛选变化。表格底部标明“本页合计”，CSV 按钮标明“导出本页 CSV”。搜索采用 250ms 防抖，切换查询或关闭弹窗会取消旧请求。

结存以“当前实际库存 − 全部有效单据的净变动”还原期初，再按单据业务日期从早到晚逐笔累计；最后一笔与对应门店、仓库当前库存一致。同日排序时，将销售订单的 UTC 创建时间换算到与其他单据一致的服务器本地时区。补录早期单据、修改业务日期或撤销过账后，后续业务日期的展示结存随有效流水重新计算。该查询不修改实际库存余额和单据审核时保存的库存快照。

原材料库存明细页面将 `remark` 单独显示在“用途”列，并将大于 0 的 `producedQuantity` 显示在“成品数量”列；为 0 时不显示数量。由于 FIFO 出库可能从多个批次扣减，
本接口会把同一出库单产生的多条批次流水聚合为一条，避免页面重复显示同一单据。

`productId` 缺失、`type` 无效，或页码、每页条数、排序方向及类型筛选参数无效时返回 HTTP `400`。空结果仍返回分页信息和累计统计，`records` 为空数组。

### 11.12 审核规则与数据写入

关联订单的采购入库在保存时自动过账，调用库存审核或反审核接口均返回 HTTP `409`。独立采购入库由采购订单审核，库存审核接口只处理生产等其他入库。

单据头和明细先由新建/修改接口保存。调用 `POST /api/stock-inbounds/{id}/audit` 审核已有入库单时，后端在同一个 SQLite 事务中执行：

1. 检查单据存在、状态为 `draft` 且没有已写入的库存流水。
2. 重新校验供应商、物料、正数实收数量和批次，更新 `stock_inbounds.status` 为 `reviewed`，记录 `postedAt`。
3. 按物料、仓库、门店、货位和批次增量更新 `stock_balances`。
4. 为每条有效明细写入一条 `stock_movements` 库存流水。
5. 成品入库额外增量同步旧版 `inventory` 表，保证现有成品库存页面兼容。

成功响应为 `{ "success": true, "message": "入库单审核成功，库存已更新", "stockIn": { ... } }`。重复审核或非 `draft` 状态返回 HTTP `409`；审核校验失败返回 HTTP `400`。

反审核调用 `DELETE /api/stock-inbounds/{id}/audit`，按本单入库流水回退库存，删除本单流水，将状态恢复为 `draft` 并清空 `postedAt`。当前库存不足以回退时返回 HTTP `409`，不会提交部分变更。

审核权限为 `admin.inventory.stock_inbound.audit`，反审核权限为 `admin.inventory.stock_inbound.reverse_audit`。原材料库存使用独立 `stock_balances` 余额，不写入旧的成品 `inventory` 表。待审核单据不会执行第 3 至第 5 步；进货表单的保存和打印不会自动调用审核接口。

#### 11.12.1 原料联动的成品入库

- 待补齐和待审核共用 `status: "draft"`，由 `needsCompletion` 区分。`PUT /api/stock-inbounds/{id}` 携带 `version`，指定 `saveDraft: true` 暂存未填完的内容，否则提交审核。响应返回最新版本、`draftSavedBy`、`draftSavedAt`、`submittedAt`，旧版本写入返回 `409`。有权查看本入库单即可在详情中查看只读 `sourceMaterialOutbound` 来源明细；查看原出库单仍需要原料出库权限及仓库范围。
- 提交后锁定编辑。`POST /api/stock-inbounds/{id}/withdraw-submission` 由提交人携带 `version` 撤回；`POST /api/stock-inbounds/{id}/return-for-completion` 由审核人携带 `version` 和必填 `reason` 退回。两者均保留原单号、明细和附件。
- 提交时要求目标仓库、商品和明确的 `receivedQty`；空白不等于 0。正数行须填批次；整单为 0 时须填 `zeroReason`，不要求批次。审核后返回 `zeroProduction: true`，不写库存流水，不改变余额。`sourceDeletionPending` 为真时不允许新增审核入库。
- 审核和反审核也须携带 `version`。反审核返回待补齐，保留原流水并追加 `stock_inbound_reversal`；零入库只撤销审核结论。若原批次余额不足且系统允许负库存，接口返回 `409`、`code: "NEGATIVE_STOCK_CONFIRMATION_REQUIRED"`、`shortages` 及 `confirmation`；复核后再传 `forceNegativeStock: true`、`reason` 和该 `confirmation`。若预览余额变动须重新确认；不能绕过销售预占或缺失流水校验。流水、审核、撤回、退回等事件留档，表单可从 `workflowHistory` 显示流转记录。

---

## 12. 收款单与应收核销

收款单采用“先保存、后审核”的单据模式。保存草稿只写入 `payment_receipts`，不会修改客户欠款和储值；审核时才在同一个 SQLite 事务中更新客户账户并写入可追溯流水。

### 12.1 获取收款单列表

- **URL**: `/api/payment-receipts`
- **Method**: `GET`
- **Query 参数**:
  - `storeId` - 可选，按门店 ID 筛选
  - `status` - 可选，`draft` 或 `audited`
  - `keyword` - 可选，匹配单据编号、客户、制单人或备注

**响应示例**:

```json
{
  "items": [
    {
      "id": 1,
      "documentNo": "SK20260910001",
      "documentDate": "2026-09-10",
      "storeId": 1,
      "storeName": "绝缘",
      "customerId": 2,
      "customerCode": "002",
      "customerName": "雷安电器",
      "settlementAccount": "绝缘结算账户",
      "paymentMethod": "银行转账",
      "paymentAmount": 2200.0,
      "discountAmount": 100.0,
      "totalAmount": 2300.0,
      "writeoffAmount": 2000.0,
      "advanceAmount": 300.0,
      "creator": "王醒",
      "remark": "",
      "attachmentUrl": "",
      "status": "audited",
      "auditedBy": "admin",
      "auditedAt": "2026-09-10T10:00:00"
    }
  ],
  "total": 1
}
```

### 12.2 获取下一收款单号

- **URL**: `/api/payment-receipts/next-number`
- **Method**: `GET`
- **Query 参数**:
  - `date` - 单据日期，格式 `YYYY-MM-DD`

单据编号格式为 `SK + YYYYMMDD + 三位流水号`。预览编号仅供录入界面展示，最终编号在保存事务内重新生成，防止并发重复。

### 12.2.1 查询可核销的客户欠款单据

`GET /api/customers/{id}/receivable-documents` 返回 `customerId`、`customerName`、`receivable`、`items` 和 `total`。客户不存在时返回 `404`。

`items` 仅包含尚有余额的期初欠款、销售订单及兼容流水，按单据日期从早到晚排序。每项包含 `sourceType`、`sourceId`、`documentNo`、`documentDate`、`amount` 和 `outstandingAmount`。手动核销提交选中的来源标识和分配金额，审核时后端重新校验余额。

### 12.3 上传收款附件

- **URL**: `/api/payment-receipts/attachments`
- **Method**: `POST`
- **Content-Type**: `multipart/form-data`
- **文件字段**: `attachment`
- **限制**: 支持 JPG、JPEG、PNG、WebP、GIF，整个 multipart 请求体上限为 10 MiB

接口把图片保存到路径配置 `receiptAttachmentPath` 对应目录下的 `YYYY-MM/` 子目录，默认 `uploads/payment-receipts/YYYY-MM/`。响应 `attachmentUrl` 为 `/api/payment-receipts/attachments/{token}`，数据库保存访问地址和上传时的实际存储目录；目录配置变更后历史附件仍可访问。

### 12.3.1 读取收款附件

- **URL**: `/api/payment-receipts/attachments/{token}`
- **Method**: `GET`

使用上传响应中的不透明令牌读取图片；收款单草稿删除或附件替换后，不再被单据引用的文件会同步清理。

### 12.4 新增收款单草稿

- **URL**: `/api/payment-receipts`
- **Method**: `POST`

**请求示例**:

```json
{
  "documentDate": "2026-09-10",
  "customerId": 2,
  "paymentMethod": "银行转账",
  "paymentAmount": 2200,
  "discountAmount": 100,
  "creator": "王醒",
  "remark": "9月货款",
  "attachmentUrl": "/api/payment-receipts/attachments/{token}"
}
```

后端根据客户所属门店生成结算账户，并保存预计核销金额与预计预收金额。此时状态为 `draft`，客户的 `receivable` 和 `balance` 保持不变。

### 12.5 修改或删除草稿

- **修改 URL**: `/api/payment-receipts/<id>`
- **修改 Method**: `PUT`
- **删除 URL**: `/api/payment-receipts/<id>`
- **删除 Method**: `DELETE`

只有 `draft` 状态可以修改或删除。已审核单据必须先反审核；删除草稿时会同时清理该单据关联的附件图片。

### 12.6 审核收款单

- **URL**: `/api/payment-receipts/<id>/audit`
- **Method**: `POST`
- **操作人**: 从服务端 Session 获取当前用户姓名，作为审核人和账户流水操作人

审核时按客户实时账户计算：

1. 优惠金额先抵减客户应收欠款。
2. 实际收款再抵减剩余欠款。
3. 实际收款超过剩余欠款的部分计入 `advanceAmount`，增加客户 `balance` 储值。
4. 核销总额写入 `writeoffAmount`，客户 `receivable` 按该金额减少。
5. 写入一条 `customer_payment` 客户账户流水，并把流水 ID 回写收款单。

例如客户欠款 2000 元，收款 2200 元，优惠 100 元：核销欠款 2000 元，本次预收 300 元。

### 12.7 反审核收款单

- **URL**: `/api/payment-receipts/<id>/audit`
- **Method**: `DELETE`
- **操作人**: 从服务端 Session 获取当前用户姓名，作为反审核操作人

反审核会恢复本单核销的客户欠款，撤回本单产生的预收储值，将原入账流水标记为 `reversed`，并写入 `customer_payment_reverse` 反向流水。

如果本单产生的预收储值已经被后续订单使用，当前储值不足以撤回，接口返回 `409`，必须先处理后续关联业务，避免客户账户出现错误负数。

---

## 13. 退货单与客户应收、库存联动

退货单使用“保存草稿、审核入账”的状态模型。保存和修改只写入退货单及商品明细，不改变客户应收、客户储值或库存；审核时才在同一个 SQLite 事务中核销客户应收并返还库存。接口前缀为 `/api/returns`，成品和原材料通过 `productType` 区分。

### 13.1 状态与可执行操作

| 数据库状态 | 页面显示 | 客户流水/库存 | 可执行操作 |
| --- | --- | --- | --- |
| `draft` | 待审核 | 不影响 | 修改、审核、删除、查看 |
| `audited` | 已审核 | 已核销并返还库存 | 反审核、查看 |
| `completed` | 已审核（历史兼容） | 视历史数据而定 | 反审核、查看 |

已审核单据不能直接修改或删除，必须先反审核。反审核成功后单据恢复为 `draft`，客户应收和库存回到审核前状态。

### 13.2 获取退货单列表

- **URL**: `/api/returns`
- **Method**: `GET`
- **Query 参数**:
  - `storeId`：可选，按门店 ID 筛选
  - `customerId`：可选，按客户 ID 筛选
  - `status`：可选，按 `draft`、`audited` 或历史状态筛选

列表返回数组。每条记录包含 `returnNumber`、`originalOrderNumber`、`returnDate`、门店/客户信息、`totalQuantity`、`totalAmount`（实退货金额）、`refundAmount`、`writeoffAmount`、`status`、`remark` 等字段，并额外提供 `goodsName` 和 `units` 用于列表摘要。

### 13.3 获取退货单详情

- **URL**: `/api/returns/<id>`
- **Method**: `GET`

除列表字段外，详情响应包含 `items` 明细数组。明细字段包括 `productId`、`goodsName`、`specification`、`unit`、`warehouseId`、`packages`、`quantity`、`price`、`amount`、`taxRate`、`taxIncludedPrice`、`taxAmount`、`taxIncludedAmount` 和 `remark`。

### 13.4 新增退货单草稿

- **URL**: `/api/returns`
- **Method**: `POST`
- **响应状态**: `201`

**请求示例**:

```json
{
  "productType": "finished-product",
  "storeId": 1,
  "customerId": 2,
  "returnDate": "2026-09-14",
  "originalOrderNumber": "ZG20260912001",
  "taxEnabled": false,
  "returnAmount": 500,
  "refundAmount": 0,
  "settlementAccount": "绝缘结算账户",
  "salesPerson": "王醒",
  "creator": "制单员",
  "packaging": "无",
  "remark": "包装破损",
  "items": [
    {
      "productId": 1,
      "productCode": "DA-Z",
      "goodsName": "粘钢胶",
      "specification": "40kg/组",
      "unit": "组",
      "warehouseId": 2,
      "packages": 1,
      "quantity": 1,
      "price": 500,
      "amount": 500,
      "taxRate": 0,
      "taxIncludedPrice": 0,
      "remark": ""
    }
  ]
}
```

`productType` 只能是 `finished-product` 或 `raw-material`。`returnAmount` 为实退货金额，未传或为空时按明细金额合计，显式传入 `0` 会保留；`returnAmount` 不能小于 `0`。`refundAmount` 为本次实际退款，必须满足 `0 <= refundAmount <= returnAmount`。保存成功后返回 `returnId`、`returnNumber` 和 `returnOrder`，状态为 `draft`。此时不会写入客户账户流水，也不会增加库存。

**成功响应示例**:

```json
{
  "success": true,
  "message": "退货单草稿保存成功，请审核后计入客户流水和库存",
  "returnId": 12,
  "returnNumber": "TH202609140001",
  "returnOrder": {
    "id": 12,
    "returnNumber": "TH202609140001",
    "storeId": 1,
    "customerId": 2,
    "productType": "finished-product",
    "totalQuantity": 1,
    "totalAmount": 500.0,
    "refundAmount": 0.0,
    "writeoffAmount": 500.0,
    "status": "draft",
    "accountTransactionId": null
  }
}
```

### 13.5 修改退货单草稿

- **URL**: `/api/returns/<id>`
- **Method**: `PUT`

请求结构与新增接口相同。只有 `draft`（以及未入账的历史待处理状态）可以修改；后端会替换单据头和全部明细，保留原退货单号。已审核单据返回 `409`，需先调用反审核接口。

### 13.6 审核退货单

- **URL**: `/api/returns/<id>/audit`
- **Method**: `POST`
- **操作人**: 从服务端 Session 获取当前用户姓名，作为客户流水操作人

审核在一个数据库事务中完成：

1. 校验门店、客户归属、应退金额和本次退款，要求 `0 <= refundAmount <= returnAmount`；核销金额 `returnAmount - refundAmount` 不能超过客户当前应收欠款。
2. 按每条明细的门店、仓库、商品和数量增加 `stock_balances`，并写入 `stock_movements` 入库流水；成品同时兼容更新旧版 `inventory` 表。
3. 客户 `receivable` 减少 `writeoffAmount = returnAmount - refundAmount`；`refundAmount` 作为实际退款，从结算账户扣减并记录银行账户流水。
4. 写入一条 `customer_return` 客户账户流水，并把流水 ID 写回退货单。
5. 单据状态更新为 `audited`，记录 `debtBefore` 和 `debtAfter`。

例如客户当前应收 5000 元，实退金额 500 元、本次退款 0 元：审核后客户应收为 4500 元，500 元全部作为核销金额；不会产生现金退款。

如果同样应退 500 元、实际退款 200 元，则核销金额为 300 元，客户应收变为 4700 元，结算账户实际支出 200 元。

### 13.7 反审核退货单

- **URL**: `/api/returns/<id>/reverse-audit`
- **Method**: `POST`

仅 `audited` 或历史 `completed` 且存在有效客户流水的单据可以反审核。接口会删除本单库存流水、扣回本单返还的库存、恢复客户 `receivable`，并将原客户流水标记为 `reversed`；单据恢复为 `draft`。如果库存不足或审核流水不存在，返回 `409`，不会提交部分变更。

### 13.8 删除退货单草稿

- **URL**: `/api/returns/<id>`
- **Method**: `DELETE`

只有未审核草稿可以删除。删除会同时删除退货商品明细，不会操作客户应收或库存。已审核单据返回 `409`，必须先反审核。

### 13.9 退货单错误响应

```json
{
  "success": false,
  "message": "已审核单据不能修改，请先反审核"
}
```

常见状态码：`400` 参数或业务校验失败，`404` 单据不存在，`409` 状态冲突、客户欠款不足、库存不足或无法反审核，`500` 服务端异常。

---

## 14. 银行账户与结算账户

银行账户数据保存在 `bank_accounts` 表中，按门店维护。订单、收款单和退货单保存时会优先使用所选门店下的真实账户名称；没有配置账户时继续兼容历史的“门店结算账户”文字。

### 14.1 获取银行账户列表

- **URL**: `/api/bank-accounts`
- **Method**: `GET`
- **Query 参数**: `storeId`（可选，按门店筛选）

响应同时提供 `data`、`items` 字段，便于列表页和下拉框使用：

```json
{
  "success": true,
  "data": [
    {
      "id": 1,
      "storeId": 1,
      "storeName": "总店",
      "accountName": "深圳某某科技有限公司",
      "accountNumber": "6222021234567890123",
      "bankName": "中国工商银行深圳分行",
      "bankCode": "102584000012",
      "balance": 125680.5,
      "isDefault": true,
      "cardColor": "#1a1a1a",
      "cardBgImage": "/uploads/bank-cards/backgrounds/bank_card_bg_20260914120000_x.jpg",
      "bankIcon": "/uploads/bank-cards/icons/bank_icon_20260914120000_x.png",
      "createdAt": "2026-09-14T12:00:00",
      "updatedAt": "2026-09-14T12:00:00"
    }
  ],
  "total": 1
}
```

### 14.2 获取结算账户下拉选项

- **URL**: `/api/bank-accounts/options`
- **Method**: `GET`
- **Query 参数**: `storeId`（可选）

返回精简字段 `id`、`storeId`、`accountName`、`accountNumber`、`bankName`、`label` 和 `value`。订单、收款单和退货单页面按门店过滤此列表，`value` 默认是账户名称。

### 14.3 新增银行账户

- **URL**: `/api/bank-accounts`
- **Method**: `POST`
- **响应状态**: `201`

必填字段为 `storeId`、`accountName`、`accountNumber` 和 `bankName`。可选字段包括 `bankCode`、`balance`、`cardColor`、`cardBgImage` 和 `bankIcon`。同一门店下银行账号不能重复。

```json
{
  "storeId": 1,
  "accountName": "深圳某某科技有限公司",
  "accountNumber": "6222021234567890123",
  "bankName": "中国工商银行深圳分行",
  "bankCode": "102584000012",
  "balance": 0,
  "cardColor": "#1a1a1a",
  "cardBgImage": "",
  "bankIcon": "",
  "isDefault": true
}
```

### 14.4 修改和删除银行账户

- **修改**：`PUT /api/bank-accounts/<id>`，请求字段与新增相同，未传字段沿用原值。
- **删除**：`DELETE /api/bank-accounts/<id>`。

已被订单、收款单、退货单、供应商付款或银行流水使用的账户不能删除，接口返回 `409`；已有供应商付款流水的账户不能换门店、银行账号或直接改余额。修改或删除账户时，系统会清理不再使用的本系统银行卡图片文件；外部 URL 和历史自由文本不会被删除。

### 14.5 上传银行卡背景图

- **URL**: `/api/upload/bank-card-background`
- **Method**: `POST`
- **Content-Type**: `multipart/form-data`
- **字段**: `file`（兼容 `image` 字段）
- **限制**: 仅支持 JPG、PNG、WEBP、GIF，建议不超过 5 MB

文件保存到系统设置 `bank_cards.bg_path` 指定的目录，返回的路径保存到 `bank_accounts.card_bg_image`：

```json
{
  "success": true,
  "message": "图片上传成功",
  "data": {
    "path": "/uploads/bank-cards/backgrounds/bank_card_bg_20260914120000_x.jpg",
    "url": "/uploads/bank-cards/backgrounds/bank_card_bg_20260914120000_x.jpg"
  }
}
```

### 14.6 上传银行图标

- **URL**: `/api/upload/bank-icon`
- **Method**: `POST`
- **Content-Type**: `multipart/form-data`
- **字段**: `file`（兼容 `image` 字段）
- **限制**: 仅支持 JPG、PNG、WEBP、GIF，建议不超过 2 MB

文件保存到 `bank_cards.icon_path` 指定的目录，返回格式与背景图上传一致，访问前缀为 `/uploads/bank-cards/icons/`。

### 14.7 账户余额与业务单据

`balance` 使用两位小数保存账户余额。销售、采购和独立财务单据审核时产生余额变化。

| 业务动作 | 账户余额变化 |
| --- | --- |
| 销售订单审核，存在本次收款 | 增加 `currentPayment` |
| 收款单审核 | 增加 `paymentAmount` |
| 收款单反审核 | 减少原 `paymentAmount` |
| 退货单审核 | 减少 `refundAmount`，实退金额核销不产生现金变化 |
| 退货单反审核 | 加回原 `refundAmount` |
| 保存或修改采购草稿、提交审核或退回 | 不变 |
| 审核采购单，公对公实付大于零 | 核对有效流水后登记实付，余额不足则审核回滚 |
| 撤销采购审核或删除有旧扣款的未审核单 | 冲销有效的公对公付款 |

例如客户应收 5000 元，退货实退金额 500 元、本次退款 0 元：客户应收核销为 4500 元，银行账户余额不变化。

`isDefault` 表示门店默认结算账户。每个门店最多一个默认账户，新增或修改时提交
`isDefault: true` 会在同一事务内取消旧默认标记；接口按默认账户优先返回。订单录入、
收款历史和退货单录入选择门店后会自动带出默认账户，没有默认账户时回退到该门店第一条账户。

---

## 15. 系统设置与服务器路径

模块前缀：`/api/settings`

后台「设置 → 系统设置」按栏目加载数据。默认打开「参数开关」；「路径参数设置」「固固助手 AI 配置」「单号规则设置」和超级管理员的「登录设备」分别支持 `?section=path`、`?section=nomi`、`?section=numbering`、`?section=devices` 直达。
7 项存储路径都支持手动填写或通过「选择目录」浏览服务器目录，选中后点击「保存路径配置」才生效。
「业务规则设置」支持单据人员部门绑定，复用供应商见票付款规则、门店管理与原材料触屏录入设置；「系统安全设置」支持配置操作日志保留期限，保留内置登录与密码规则的只读展示；「消息通知设置」提供已有通知入口。「模板与复制」中的入口沿用对应功能的权限。

系统路径配置保存在 SQLite 的 `system_settings` 表中。检测报告模块使用键 `reports.path` 保存报告根目录；银行卡背景图和银行图标分别使用 `bank_cards.bg_path`、`bank_cards.icon_path`；收款单附件和供应商付款单附件分别使用 `payment_receipts.attachment_path`、`supplier_payments.attachment_path`。相关上传接口读取当前目录，附件记录保留各文件原存储目录，因此修改配置不影响历史附件访问。默认目录分别为 `uploads/payment-receipts` 和 `uploads/supplier-payments`。

固固助手服务商配置的读取和写入均要求 `admin.route.system.settings` 权限。见[第 20 章](#20-固固助手gugu与-ai-配置)。

### 15.1 获取路径配置

- **URL**: `/api/settings/paths`
- **Method**: `GET`
- **说明**: 获取当前检测报告、公司资料、回单、收款单附件、供应商付款单附件、银行卡背景图和银行图标上传路径。

**响应示例**:

```json
{
  "success": true,
  "data": {
    "reportPath": "/mnt/nas/reports",
    "documentPath": "/var/data/documents",
    "receiptPath": "/var/data/receipts",
    "receiptAttachmentPath": "/app/uploads/payment-receipts",
    "paymentAttachmentPath": "/app/uploads/supplier-payments",
    "bankCardBgPath": "/app/uploads/bank-cards/backgrounds",
    "bankIconPath": "/app/uploads/bank-cards/icons",
    "reportPathConfigured": true,
    "reportPathDefault": "/app/uploads/hr_reports",
    "reportStatus": {
      "path": "/mnt/nas/reports",
      "exists": true,
      "is_directory": true,
      "readable": true,
      "writable": true,
      "message": "路径可用"
    }
  }
}
```

`reportPathConfigured` 为 `false` 时，表示尚未保存自定义路径，当前使用 `reportPathDefault`。

### 15.2 保存路径配置

- **URL**: `/api/settings/paths`
- **Method**: `PUT`
- **Content-Type**: `application/json`
- **说明**: 保存系统路径配置。收款/付款附件目录保存时自动创建；两个附件路径、银行卡图片路径必须可读写。`reportPath` 必须是后端服务器可访问的已存在文件夹，并且至少具有读取权限。

**请求示例**:

```json
{
  "reportPath": "/mnt/nas/reports",
  "documentPath": "/var/data/documents",
  "receiptPath": "/var/data/receipts",
  "receiptAttachmentPath": "/app/uploads/payment-receipts",
  "paymentAttachmentPath": "/app/uploads/supplier-payments",
  "bankCardBgPath": "/app/uploads/bank-cards/backgrounds",
  "bankIconPath": "/app/uploads/bank-cards/icons"
}
```

**响应示例**:

```json
{
  "success": true,
  "message": "路径配置已保存",
  "data": {
    "reportPath": "/mnt/nas/reports",
    "documentPath": "/var/data/documents",
    "receiptPath": "/var/data/receipts",
    "receiptAttachmentPath": "/app/uploads/payment-receipts",
    "paymentAttachmentPath": "/app/uploads/supplier-payments",
    "bankCardBgPath": "/app/uploads/bank-cards/backgrounds",
    "bankIconPath": "/app/uploads/bank-cards/icons",
    "bankCardBgStatus": {
      "path": "/app/uploads/bank-cards/backgrounds",
      "exists": true,
      "is_directory": true,
      "readable": true,
      "writable": true,
      "message": "路径可用"
    },
    "bankIconStatus": {
      "path": "/app/uploads/bank-cards/icons",
      "exists": true,
      "is_directory": true,
      "readable": true,
      "writable": true,
      "message": "路径可用"
    },
    "reportStatus": {
      "path": "/mnt/nas/reports",
      "exists": true,
      "is_directory": true,
      "readable": true,
      "writable": true,
      "message": "路径可用"
    }
  }
}
```

`bankCardBgPath` 和 `bankIconPath` 保存时会自动创建目录并检查读写权限；路径不可用返回 HTTP `400`。将 `reportPath` 传为空字符串会清除自定义配置，恢复使用部署环境默认路径。

### 15.3 测试服务器路径

- **URL**: `/api/settings/paths/test`
- **Method**: `POST`
- **Content-Type**: `application/json`
- **说明**: 只检查路径，不修改系统配置。

**请求示例**:

```json
{
  "path": "/mnt/nas/reports"
}
```

**响应示例**:

```json
{
  "success": true,
  "message": "路径可用",
  "data": {
    "path": "/mnt/nas/reports",
    "exists": true,
    "is_directory": true,
    "readable": true,
    "writable": true,
    "message": "路径可用"
  }
}
```

### 15.4 浏览服务器目录

- **URL**: `/api/settings/directories`
- **Method**: `GET`
- **说明**: 返回后端进程可以读取的服务器目录，用于系统设置页的“获取文件夹”功能。此接口浏览的是 Docker 容器内路径，不是访问者电脑的本地路径。

首次打开时不带查询参数，返回由 `REPORTS_BROWSE_ROOTS` 环境变量配置的可浏览根目录：

```text
GET /api/settings/directories
```

浏览某个目录时传入 `path`：

```text
GET /api/settings/directories?path=/mnt/nas
```

**响应示例**:

```json
{
  "success": true,
  "data": {
    "path": "/mnt/nas",
    "parent_path": "/mnt",
    "directories": [
      {
        "name": "reports",
        "path": "/mnt/nas/reports"
      }
    ],
    "message": "读取成功"
  }
}
```

如果 NAS 挂载点不在目录浏览器的初始根目录中，仍可在弹窗中直接输入容器内绝对路径，然后点击“打开”或使用“测试路径”按钮确认。

### 15.5 NAS/Docker 路径配置规则

NAS 主机目录必须先挂载到后端容器，应用只能使用容器内可见的路径。例如：

```yaml
services:
  order-board:
    volumes:
      - /vol2/1000/检测报告:/mnt/nas/reports
```

挂载完成并重启容器后，在系统设置中保存：

```text
/mnt/nas/reports
```

不能直接保存 NAS 主机侧的 `/vol2/1000/检测报告`，除非该路径本身也是后端运行环境可见的路径。挂载目录需要根据实际功能授予权限：

- 只扫描和预览：后端进程需要读取权限；
- 上传、移动、重命名和删除：后端进程还需要写入权限；
- 修改路径后建议立即调用 `POST /api/hr/reports/sync`，让 `hr_reports` 表与新目录内容同步。

### 15.6 参数开关

- **URL**: `/api/settings/parameters`
- **Method**: `GET` / `PUT`
- **权限**: `admin.route.system.settings`
- **入口**: 系统设置 → 参数开关

读取或保存两个独立参数，均保存在 `system_settings`，未配置时默认为 `true`：

- `allowNegativeStock`：允许成品负库存，键为 `inventory.allow_negative_stock`，控制成品销售预占、发货及原料联动成品入库的强制冲销。强制冲销仍保护已有销售预占。
- `allowNegativeRawMaterial`：允许原材料负库存，键为 `inventory.allow_negative_raw_material`，控制原材料出库的提交和审核。

`PUT` 支持只提交其中一个开关，未提交的开关保留原值。例如 `{"allowNegativeRawMaterial": false}` 只关闭原材料负库存。参数必须为 JSON 布尔值，空请求或无效参数返回 `400`；提交多个开关时统一校验，在同一事务内保存。两个方法都返回完整参数，例如 `{"success": true, "data": {"allowNegativeStock": true, "allowNegativeRawMaterial": false}}`。

开关保存后立即生效，不修改已有余额和单据。同仓后续入库会增加该仓的净库存。关闭开关不会清零历史负库存，原材料出库反审核仍可按原流水回补；入库反审核、采购退货等动作保留各自的库存规则。

### 15.7 单号规则

单号规则保存在 `system_settings` 的 `document_numbers.rules` 键中；运行序号保存在 `document_number_counters`，并在创建单据的数据库事务内推进。配置包括英文字母前缀、日期组成、尾号位数和尾号排列方式；位数是序号的最小展示宽度，不足时补零，超过时保留完整序号。随机模式生成数字尾号并检查重复；总序号模式跨日期递增；当天序号模式按单据日期递增，并要求编号显示完整年月日。规则接口只预览、不占用序号；只有成功保存单据时才提交对应序号。修改规则只影响之后新建的单据，既有单号不会重写。

当前覆盖销售订单、物流发货单、采购订单、采购申请、采购入库/独立入库、原材料出库、库存盘点单、仓库调拨单、销售退货、采购退货、收款单、供应商付款单、供应商退款单和供应商对账单，共 14 类。盘点单（`inventory_stocktake`）和调拨单（`warehouse_transfer`）默认分别使用 `PDYYYYMMDD-NNNNNN` 和 `DBTYYYYMMDDNNNNNN`，均按总序号排列。盘点单保留尾号前的横线，规则接口通过 `suffixSeparator` 返回该固定分隔符。采购订单/申请、入库和原材料出库沿用全局单据序号，销售、退货及往来款单据沿用按日序号。

#### 获取单号规则

- **URL**: `/api/settings/document-numbers`
- **Method**: `GET`
- **权限**: `admin.route.system.settings`
- **响应**: `{ "success": true, "data": { "rules": [{ "type", "label", "prefix", "dateParts", "digits", "mode" }] } }`
- `dateParts` 可选 `year`、`month`、`day`；`mode` 为 `random`、`total` 或 `daily`。

#### 保存单号规则

- **URL**: `/api/settings/document-numbers`
- **Method**: `PUT`
- **权限**: `admin.route.system.settings`
- **请求**: `{ "rules": [{ "type", "prefix", "dateParts", "digits", "mode" }] }`，可提交一项或多项规则。服务端在同一事务内合并所提交的规则。
- **响应**: 保存成功后返回 `success`、`message` 和 `data.rules`，其中 `data.rules` 为最新的完整规则列表。
- 前缀限制为 1 至 12 位英文字母，位数限制为 1 至 12 的整数。

在规则列表中点击「编辑」，在弹窗内点击「保存单号规则」即可提交当前规则。保存成功后，弹窗关闭，列表显示新规则，页面顶部提示服务端返回的消息。

### 15.8 单据人员部门绑定

后台「设置 → 系统设置 → 业务规则设置」可分别设置销售订单业务员和采购订单采购人的候选部门。默认均为全部员工（不含离职员工）。绑定的是部门 ID，主部门或兼任部门命中均可选；不包含只属于下级部门的员工。部门停用或删除后不自动扩大候选范围，可重新选部门或解除绑定。此设置不改变权限或历史单据已记录的人员。

| 方法与路径 | 权限 | 数据 |
| --- | --- | --- |
| `GET /api/settings/document-personnel` | `admin.route.system.settings` | `data` 含 `salesDepartmentId`、`purchaseDepartmentId` 和启用部门列表 `departments: [{ id, name }]` |
| `PUT /api/settings/document-personnel` | `admin.route.system.settings` | 提交一个或两个部门字段；传启用部门的整数 ID 或 `null`（解除绑定）；响应含 `message` 和更新后的 `data` |
| `GET /api/admin/directory/document-personnel?role=sales` | 后台访问权限 | `role` 为 `sales` 或 `purchase`；按当前配置返回 `employees: [{ id, displayName }]` |

---

### 15.9 操作日志保留期限

- **URL**: `/api/settings/security`
- **Method**: `GET` / `PUT`
- **权限**: `admin.route.system.settings`
- **入口**: 系统配置中心 → 系统安全设置
- **配置键**: `system_settings` 中的 `security.operation_log_retention_days`。

`GET` 返回 `{"success":true,"data":{"operationLogRetentionDays":null}}`，默认 `null`，界面显示「无（不自动清除）」。响应禁止缓存；读取配置不修改保留策略。

`PUT` 请求为 `{"operationLogRetentionDays":30}`，只允许整数 `30`、`90`、`180`、`365` 或 `null`。例如 `30` 表示保留最近 30 天的操作日志，仅清理发生在 30 天以前的记录；`null` 表示不自动清除。界面显示「保留 30 天」「保留 90 天」等选项。接口不接受 `0`、字符串、布尔值、空请求或其他字段，校验失败返回 `400`，原配置保持不变。成功返回 `success`、服务端 `message` 和确认后的 `data.operationLogRetentionDays`，前端保存成功后再显示提示。

后台在服务收到首个 API 请求后启动独立清理线程，随后每小时检查一次，不依赖继续访问操作日志页。保存策略后立即唤醒检查；服务停机时不执行清理，恢复启动后补清已过期日志。每批最多删除 1000 条，积压时每秒继续一批，每批重新读取当前策略并单独提交事务。

到期按 `operation_logs.occurred_at` 的 UTC 时间计算，仅删除发生时间早于「当前时间减去所选保留期限」的记录。默认或无效配置均不自动删除；设置为「无」后后续批次不再清理，已经清理的日志不会恢复。自动清理仅处理操作日志，每次实际删除后保留一条「系统自动清理」记录，包含保留天数、截止时间和本批删除条数。修改保留策略也会记入账号安全日志。

## 16. 打印模板管理

模块前缀：`/api/print-templates`

打印模板的名称、业务类型、纸张尺寸、默认状态、启用状态和设计器 JSON 保存在 SQLite 的 `print_templates` 表中。浏览器打印或 C-Lodop 的协议、主机、端口和本地打印机名称不通过本模块上传，它们只保存在每台客户端浏览器的 `localStorage`。

前端调用文件：

```text
src/api/printTemplate.js
```

后端路由文件：

```text
backend/routes/print_templates.py
```

完整的设计器、变量渲染和打印流程见：

```text
docs/打印机项目实现.md
```

### 16.1 模板字段

数据库和 GET 接口响应使用下划线字段：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | integer | 模板主键 |
| `name` | string | 模板名称 |
| `business_type` | string | 业务类型，例如 `sale`、`purchase` |
| `paper_type` | string/null | 纸张名称，例如三联单、A4、自定义 |
| `page_width` | number | 纸张宽度，单位 mm |
| `page_height` | number | 纸张高度，单位 mm |
| `is_default` | integer | `1` 为默认模板，`0` 为非默认模板 |
| `enabled` | integer | `1` 为启用，`0` 为停用 |
| `content` | object/null | `vue-print-designer` 设计 JSON |
| `created_at` | string | 创建时间 |
| `updated_at` | string/null | 最后更新时间 |

创建和更新请求使用驼峰字段：

| 请求字段 | 响应/数据库字段 |
| --- | --- |
| `businessType` | `business_type` |
| `paperType` | `paper_type` |
| `pageWidth` | `page_width` |
| `pageHeight` | `page_height` |
| `isDefault` | `is_default` |
| `createdAt` | `created_at` |
| `updatedAt` | `updated_at` |

前端 `normalizePrintTemplate()` 会把 GET 响应转换为驼峰字段，并把 `is_default`、`enabled` 转换为 boolean。直接调用 HTTP 接口的客户端必须自行处理这种字段差异。

当前设计器支持以下业务类型：

| 值 | 名称 |
| --- | --- |
| `sale` | 销售 |
| `purchase` | 采购 |
| `return` | 退货 |
| `transfer` | 调拨 |
| `inventory` | 盘点 |
| `receipt` | 收款 |
| `payment` | 付款 |

后端当前没有对 `businessType` 做固定枚举校验，只要求创建时该字段非空。

`content` 典型结构：

```json
{
  "canvasSize": {
    "width": 794,
    "height": 529
  },
  "pages": [
    {
      "id": "sale-page",
      "elements": []
    }
  ],
  "unit": "mm",
  "testData": {},
  "ext": {
    "availableVariables": []
  }
}
```

`content` 在 SQLite 中以 JSON 字符串保存，读取接口会在返回前解析成对象。解析失败时接口将该字段返回为 `null`。

### 16.2 获取模板列表

- **URL**: `/api/print-templates`
- **Method**: `GET`
- **说明**: 获取全部模板，可按业务类型和启用状态筛选

**查询参数**:

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `businessType` | string | 否 | 空 | 按业务类型过滤 |
| `enabledOnly` | string/boolean | 否 | `false` | 值转成小写后等于 `true` 时只返回启用模板 |

**请求示例**:

```text
GET /api/print-templates?businessType=sale&enabledOnly=true
```

**响应示例**:

```json
{
  "success": true,
  "data": [
    {
      "id": 1,
      "name": "销售出库单",
      "business_type": "sale",
      "paper_type": "三联单",
      "page_width": 210,
      "page_height": 140,
      "is_default": 1,
      "enabled": 1,
      "content": {
        "canvasSize": {
          "width": 794,
          "height": 529
        },
        "pages": [],
        "unit": "mm"
      },
      "created_at": "2026-09-17 09:00:00",
      "updated_at": "2026-09-17 10:00:00"
    }
  ]
}
```

排序规则：

1. `is_default DESC`，默认模板在前。
2. `created_at DESC`，同级模板按创建时间倒序。

接口当前不分页。

### 16.3 获取单个模板

- **URL**: `/api/print-templates/{id}`
- **Method**: `GET`
- **说明**: 按模板 ID 获取完整记录和设计 JSON

**响应示例**:

```json
{
  "success": true,
  "data": {
    "id": 1,
    "name": "销售出库单",
    "business_type": "sale",
    "paper_type": "三联单",
    "page_width": 210,
    "page_height": 140,
    "is_default": 1,
    "enabled": 1,
    "content": {
      "canvasSize": {
        "width": 794,
        "height": 529
      },
      "pages": [],
      "unit": "mm"
    },
    "created_at": "2026-09-17 09:00:00",
    "updated_at": "2026-09-17 10:00:00"
  }
}
```

模板不存在时返回 HTTP `404`：

```json
{
  "success": false,
  "message": "模板不存在"
}
```

### 16.4 创建模板

- **URL**: `/api/print-templates`
- **Method**: `POST`
- **Content-Type**: `application/json`
- **说明**: 创建模板记录并保存设计器 JSON

**请求参数**:

| 字段 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `name` | string | 是 | - | 模板名称 |
| `businessType` | string | 是 | - | 业务类型 |
| `paperType` | string | 否 | 空字符串 | 纸张名称 |
| `pageWidth` | number | 是 | - | 纸张宽度，单位 mm |
| `pageHeight` | number | 是 | - | 纸张高度，单位 mm |
| `isDefault` | boolean | 否 | `false` | 是否设为当前业务类型默认模板 |
| `enabled` | boolean | 否 | `true` | 是否启用 |
| `content` | object/null | 否 | `null` | 设计器 JSON |

**请求示例**:

```json
{
  "name": "销售出库单",
  "businessType": "sale",
  "paperType": "三联单",
  "pageWidth": 210,
  "pageHeight": 140,
  "isDefault": true,
  "enabled": true,
  "content": {
    "canvasSize": {
      "width": 794,
      "height": 529
    },
    "pages": [],
    "unit": "mm",
    "testData": {},
    "ext": {
      "availableVariables": []
    }
  }
}
```

**响应示例**:

```json
{
  "success": true,
  "message": "创建成功",
  "data": {
    "id": 1
  }
}
```

当 `isDefault=true` 时，后端会先把同一 `business_type` 下的其他模板更新为非默认，再插入新模板。

缺少必填字段时返回 HTTP `400`：

```json
{
  "success": false,
  "message": "缺少必填字段: pageWidth"
}
```

### 16.5 更新模板

- **URL**: `/api/print-templates/{id}`
- **Method**: `PUT`
- **Content-Type**: `application/json`
- **说明**: 部分更新模板元数据或设计内容

支持更新：

```text
name
businessType
paperType
pageWidth
pageHeight
isDefault
enabled
content
```

**请求示例**:

```json
{
  "name": "销售出库单 A4",
  "businessType": "sale",
  "paperType": "A4",
  "pageWidth": 210,
  "pageHeight": 297,
  "enabled": true,
  "content": {
    "canvasSize": {
      "width": 794,
      "height": 1123
    },
    "pages": [],
    "unit": "mm"
  }
}
```

**响应示例**:

```json
{
  "success": true,
  "message": "更新成功"
}
```

更新时后端会自动写入 `updated_at`。

提交 `isDefault=true` 时：

1. 优先使用请求中的 `businessType`。
2. 请求未传 `businessType` 时读取模板当前业务类型。
3. 取消同业务类型其他模板的默认状态。
4. 将当前模板设置为默认。

提交 `"content": null` 会清空当前设计内容。

### 16.6 删除模板

- **URL**: `/api/print-templates/{id}`
- **Method**: `DELETE`
- **说明**: 删除非默认模板

**成功响应**:

```json
{
  "success": true,
  "message": "删除成功"
}
```

默认模板不允许直接删除，返回 HTTP `400`：

```json
{
  "success": false,
  "message": "不能删除默认模板，请先设置其他模板为默认"
}
```

模板不存在时返回 HTTP `404`。

### 16.7 设置默认模板

- **URL**: `/api/print-templates/{id}/set-default`
- **Method**: `POST`
- **说明**: 将模板设为所属业务类型的默认模板

无需请求体。

后端在同一数据库连接中执行：

1. 查询当前模板的 `business_type`。
2. 取消该业务类型下所有模板的默认状态。
3. 将当前模板的 `is_default` 更新为 `1`。

**响应示例**:

```json
{
  "success": true,
  "message": "设置成功"
}
```

同一业务类型“只保留一个默认模板”由接口事务逻辑保证，数据库当前没有建立部分唯一索引。

### 16.8 迁移旧 localStorage 模板

- **URL**: `/api/print-templates/migrate`
- **Method**: `POST`
- **Content-Type**: `application/json`
- **说明**: 将旧版浏览器 localStorage 模板批量迁移到 SQLite

**请求示例**:

```json
{
  "templates": [
    {
      "name": "旧销售模板",
      "businessType": "sale",
      "paperType": "三联单",
      "pageWidth": 210,
      "pageHeight": 140,
      "isDefault": false,
      "enabled": true,
      "content": {
        "pages": []
      }
    }
  ]
}
```

**响应示例**:

```json
{
  "success": true,
  "message": "成功迁移 1 个模板",
  "data": {
    "migratedCount": 1
  }
}
```

迁移规则：

- `templates` 必须是非空数组。
- 以 `name + businessType` 判断是否已经存在。
- 已存在的模板直接跳过。
- 单条模板迁移失败时记录后继续处理后续模板。
- `isDefault=true` 时会取消同业务类型原默认模板。

模板管理页仅在服务器模板列表为空时尝试调用迁移接口。该接口用于历史数据迁移，不用于保存 C-Lodop 打印机配置。

### 16.9 数据库表结构

```sql
CREATE TABLE print_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    business_type TEXT NOT NULL,
    paper_type TEXT,
    page_width INTEGER NOT NULL,
    page_height INTEGER NOT NULL,
    is_default INTEGER DEFAULT 0,
    enabled INTEGER DEFAULT 1,
    content TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT
);
```

索引：

```sql
CREATE INDEX idx_print_templates_business_type
ON print_templates(business_type);

CREATE INDEX idx_print_templates_is_default
ON print_templates(is_default);
```

`backend/utils/db.py` 在首次数据库连接时检查并创建该表。仅在表不存在时插入三条基础记录：

```text
销售出库单-标准模板 / sale
采购入库单-标准模板 / purchase
退货单-标准模板 / return
```

当前初始化数据的 `paper_type` 为“二等分”，宽高为 `210 × 140mm`；设计器中的二等分预设为 `241 × 140mm`。历史项目以模板最终保存的宽高为准，新项目应统一初始化名称和尺寸。

### 16.10 本地打印配置不属于后端接口

以下设置不会写入 `print_templates`：

```text
打印方式 browser/clodop
C-Lodop 协议
C-Lodop 主机
C-Lodop 端口
本地打印机名称
```

前端存储键：

```text
order-system-print-client-config
```

默认配置：

```json
{
  "version": 1,
  "mode": "clodop",
  "protocol": "http",
  "host": "localhost",
  "port": 8000,
  "printerName": ""
}
```

HTTPS 页面默认使用端口 `8443`。环境变量 `VITE_CLODOP_URL` 可以覆盖默认协议、主机和端口。

这种拆分保证模板可以在系统用户之间共享，同时每台电脑可以选择自己的 C-Lodop 服务和物理打印机。

### 16.11 接口约束与状态码

| 场景 | HTTP 状态码 |
| --- | --- |
| 查询、创建、更新、删除或设置成功 | `200` |
| 缺少创建必填字段 | `400` |
| 迁移数据不是非空数组 | `400` |
| 删除默认模板 | `400` |
| 模板不存在 | `404` |
| 数据库或 JSON 处理异常 | `500` |

当前打印模板路由尚未接入服务端管理员权限守卫，主要依赖后台入口限制。对外部署或多人环境中，应继续补充后端权限校验；客户端身份请求头不能作为替代方案。

---

## 17. 留言、附件与审核通知

本模块仅供已登录且可访问后台的员工使用。发送人和收件箱身份始终取服务端 Session，
前端不能提交或伪造发送人 ID。

### 17.1 权限

| 权限码 | 用途 |
| --- | --- |
| `admin.message.read` | 查看会话、留言和未读数量，标记已读 |
| `admin.message.send` | 发送一对一文字留言 |
| `admin.message.attachment` | 上传和下载会话附件 |
| `admin.inventory.stock_inbound.audit` | 审核/反审核采购入库单并接收通知 |
| `admin.inventory.material_outbound.audit` | 审核/反审核原材料出库单并接收通知 |
| `admin.finance.payment_receipt.audit` | 审核/反审核收款单并接收通知 |
| `admin.sales.return.audit` | 审核/反审核退货单并接收通知 |
| `admin.sales.order.audit` | 审核销售订单并接收对应通知 |

升级时，现有后台角色会一次性获得留言权限；四类新增审核通知权限按角色已有的后台大类
路由权限初始化。之后管理员可在角色组中独立调整，服务重启不会重新覆盖。

### 17.2 查询会话

```http
GET /api/admin/messages/conversations?limit=50
```

响应中的 `unreadCount` 是该会话当前员工尚未阅读的消息数，`contact.online` 使用最近
10 分钟有效会话计算。

```json
{
  "success": true,
  "conversations": [
    {
      "id": 12,
      "contact": {
        "id": 8,
        "displayName": "张明",
        "avatarUrl": "/uploads/employee-avatars/2026-09/example.webp",
        "phone": "13800000000",
        "position": "仓库主管",
        "online": true
      },
      "preview": "入库单已经补充完成。",
      "lastMessageAt": "2026-09-20 10:20:30",
      "unreadCount": 2
    }
  ]
}
```

### 17.3 查询留言历史

```http
GET /api/admin/messages/with/:employeeId/messages
GET /api/admin/messages/conversations/:conversationId/messages?limit=50&beforeId=200
```

第一个接口用于前端从通讯录直接打开联系人，查询成功时会把对方发来的未读留言标记为已读。
第二个接口用于按会话分页，`beforeId` 表示读取该消息之前的数据。

### 17.4 发送文字留言

```http
POST /api/admin/messages
Content-Type: application/json
```

```json
{
  "recipientEmployeeId": 8,
  "content": "入库单已经补充完成。",
  "clientMessageId": "1726800000000-a1b2c3"
}
```

- `content` 必填，去除首尾空白后最多 `2000` 字。
- `clientMessageId` 可选，同一发送人重复提交相同值时返回已有消息，避免重复发送。
- 不能给自己发送留言，收件人必须绑定启用账号且处于在职或试用状态。

### 17.5 标记会话已读与未读总数

```http
POST /api/admin/messages/conversations/:conversationId/read
POST /api/admin/messages/read-all
GET  /api/admin/messages/unread-count
```

当前员工只能操作自己参与的会话。

### 17.6 上传服务器附件

```http
POST /api/admin/messages/attachments
Content-Type: multipart/form-data
```

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `recipientEmployeeId` | 是 | 收件员工 ID |
| `file` | 是 | 单个附件，最大 `10 MB` |
| `content` | 否 | 最多 2000 字的附件备注 |

附件保存在 `uploads/chat-attachments/YYYY-MM/`，数据库保存原始文件名、随机存储名、相对路径、
大小、MIME 和 SHA-256。附件目录虽然位于 `uploads` 下，但响应不会返回静态 `/uploads` 地址。

### 17.7 下载附件

```http
GET /api/admin/messages/attachments/:attachmentId/download
```

只有附件所在会话的发送人或收件人可以下载。无权访问和不存在均返回 `404`，服务器文件丢失也返回
`404`。成功时返回附件流并使用原始文件名下载。

### 17.8 查询审核通知

```http
GET /api/admin/notifications?limit=50&beforeId=100&unreadOnly=false
GET /api/admin/notifications/unread-count
```

通知只返回当前员工自己且尚未处理的数据，已经审核完成并进入 `handled` 状态的通知不再返回。
通知 `target` 是 Vue Router 可直接使用的路由对象，包含目标页面、`documentId` 和 `documentNo`
查询参数。`handled` 记录仍保留在数据库中用于追踪。

### 17.9 通知已读

```http
POST /api/admin/notifications/:notificationId/read
POST /api/admin/notifications/read-all
```

审核成功后，同一单据发给所有审核人的通知统一进入 `handled` 状态并记录 `handledAt`。
单据被删除、作废或退出待审核状态时也会结束旧通知；反审核或重新启用后会创建新的待审核通知。

### 17.10 自动审核通知触发规则

| 单据 | 触发时机 | 目标页面 |
| --- | --- | --- |
| 销售订单 | 状态变为 `shipped` 且等待账务审核 | `admin-sales` |
| 独立采购入库 | 仓库提交待审单据 | `admin-purchase-orders` |
| 采购申请或独立入库 | 采购退回修改 | `admin-purchase-inbound` |
| 短收结案 | 仓库提交申请 | `admin-purchase-orders` |
| 原材料出库单 | 触屏端提交 `draft` | `admin-inventory-material-outbounds` |
| 收款单 | 新建 `draft` | `admin-finance-payment-history` |
| 退货单 | 新建 `draft` | `admin-sales-returns` |

同一员工、同一单据和同一提交事件通过唯一键去重。超级管理员会收到全部审核通知；普通员工只有在
启用角色组中拥有对应审核通知权限时才会收到。

### 17.11 数据表

| 表名 | 用途 |
| --- | --- |
| `chat_conversations` | 唯一的一对一员工会话及最后消息 |
| `chat_messages` | 文字或服务器附件消息、发送人、收件人和已读时间 |
| `chat_attachments` | 附件文件元数据和私有存储路径 |
| `peer_file_transfers` | WebRTC 临时信令、参与者、文件元数据和传输状态 |
| `notifications` | 用户级审核/系统通知、目标路由和处理状态 |

第一阶段的 HTTP 接口继续负责完整数据查询和写入；第二阶段增加 SSE 变化提醒；第三阶段增加
WebRTC 局域网文件直传。WebSocket 和文字消息送达回执不在本版接口范围内。

### 17.12 留言与通知实时事件

```http
GET /api/admin/realtime/events
Accept: text/event-stream
```

接口要求有效的后台登录 Session。浏览器应通过 `EventSource` 建立长连接并携带 Cookie。
同一个后台页面中的留言列表、审核通知和聊天窗口应共享一条连接，避免每个组件分别占用连接。

| 事件名 | 触发时机 | `data` 摘要字段 |
| --- | --- | --- |
| `connected` | 首次连接或浏览器自动重连成功 | `messages`、`notifications` 两组摘要 |
| `message-change` | 新留言、附件消息或消息已读状态变化 | `latestId`、`unreadCount`、`latestReadAt` |
| `notification-change` | 新通知、已读或已处理状态变化 | `latestId`、`unreadCount`、`latestChangeAt` |
| `session-ended` | 当前登录会话被撤销或过期 | 空对象 |
| `transfer-change` | 在线文件请求、应答或传输状态变化 | `revision`、`pendingCount` |

事件载荷只是变化信号和计数摘要，不包含留言正文、附件路径或单据详情。客户端收到事件后，
必须重新调用第 17.2、17.3 或 17.8 节的普通 HTTP 接口获取当前用户有权查看的完整数据。

连接行为：

- 服务端约每 `1` 秒检查一次当前用户的消息和通知摘要。
- 空闲时每 `15` 秒发送 SSE 注释保活，不触发业务事件。
- 响应提供 `retry: 3000`，异常断开后浏览器约 `3` 秒自动重连。
- 连接保持期间每 `60` 秒刷新当前会话的 `last_seen_at`，供通讯录在线状态使用。
- 前端仍应保留低频 HTTP 查询作为降级通道；当前实现使用 `60` 秒间隔。

反向代理部署要求：关闭该路径的响应缓冲，保持长连接并将读取超时设置为大于保活周期。
接口响应包含 `Cache-Control: no-cache, no-transform` 和 `X-Accel-Buffering: no`，但 Nginx、
网关或 NAS 反向代理仍可能需要单独配置。当前实现从 SQLite 读取变化摘要，不依赖 Python
进程内队列，因此可以跨多个后端进程观察到数据库变化；连接规模扩大后应改用 Redis
Pub/Sub 或消息队列减少查询压力。

### 17.13 局域网在线文件直传

在线直传使用 WebRTC DataChannel。后端只负责参与者鉴权、在线校验、Offer/Answer 临时交换和
状态留痕，不接收文件二进制内容。所有接口要求 `admin.message.attachment` 权限。

#### 17.13.1 创建传输请求

```http
POST /api/admin/peer-transfers
Content-Type: application/json
```

```json
{
  "recipientEmployeeId": 8,
  "fileName": "盘点资料.zip",
  "fileSize": 734003200,
  "mimeType": "application/zip",
  "offer": {
    "type": "offer",
    "sdp": "..."
  }
}
```

- 不设置业务文件大小上限，但 `fileSize` 必须是正整数且不超过 JavaScript 安全整数。
- 接收方必须有启用账号、`admin.message.attachment` 权限、处于在职或试用状态，并存在最近
  `2` 分钟活跃的后台 Session。
- 服务端不提供 STUN/TURN，Offer 由浏览器使用空 `iceServers` 生成，仅面向可直连局域网。
- 请求创建后 `5` 分钟内未响应会过期。

#### 17.13.2 查询请求或待接收列表

```http
GET /api/admin/peer-transfers/:transferId
GET /api/admin/peer-transfers/pending
```

单条接口只允许发送人或接收人访问。待接收接口最多返回当前员工最早的 10 条有效请求。
接收方在 `offered` 状态得到 `offer`；发送方在 `accepted` 状态得到 `answer`。另一方的信令
字段不会返回。

#### 17.13.3 同意或拒绝

```http
POST /api/admin/peer-transfers/:transferId/respond
Content-Type: application/json
```

同意：

```json
{
  "accepted": true,
  "answer": {
    "type": "answer",
    "sdp": "..."
  }
}
```

拒绝只提交 `{ "accepted": false }`。只有接收方能处理 `offered` 请求；首个设备处理后，其他
已登录设备再次响应会得到 `409`。同意后活动有效期延长为 `24` 小时。

#### 17.13.4 更新传输状态

```http
POST /api/admin/peer-transfers/:transferId/status
Content-Type: application/json
```

```json
{
  "status": "transferring",
  "reason": ""
}
```

状态流转：

```text
offered -> accepted -> transferring -> completed
   |          |              |
   +----------+--------------+-> cancelled / failed / expired
   +-> rejected
```

- `transferring` 只能由发送方在 DataChannel 打开后提交。
- `completed` 只能由接收方在文件写入或下载准备完成后提交。
- `cancelled`、`failed` 可由任一参与者在活动状态提交，`reason` 最多 200 字。
- 完成时服务端生成一条“在线直传文件”文字留言作为留痕，但不生成可下载附件。
- 完成、拒绝、取消、失败或过期后清空 Offer/Answer；终态记录保留 7 天后清理。

状态由 SSE 的 `transfer-change` 通知双方，60 秒 HTTP 查询作为降级。DataChannel 使用 32KB
有序分块和发送缓冲背压。支持 File System Access API 且处于安全上下文时，接收端直接写入
用户选择的文件；否则浏览器需要在内存中拼接 Blob 后下载，因此可接收大小受浏览器内存限制。

常见失败条件包括：双方不在同一可互访网络、无线 AP 开启客户端隔离、终端防火墙阻止连接、
浏览器不支持 WebRTC，或接收方在连接建立前关闭后台页面。系统不会把失败的大文件自动上传到服务器。

---

## 18. 操作日志

操作日志记录账号安全事件、角色权限变更、员工与部门管理，以及指定高价值业务模块的写操作。日志不记录普通 `GET` 查询，因此列表加载、查看详情和筛选日志不会持续生成“查询”记录。

### 18.1 记录范围与规则

| 模块 | 记录内容 |
|---|---|
| 账号安全 | 登录成功/失败、退出、修改个人资料/密码、账号创建/修改/密码重置 |
| 角色权限 | 创建或修改角色组、权限、成员关系 |
| 员工与部门 | 员工档案、头像、账号绑定及部门新增/修改/删除 |
| 销售订单 | 销售订单新增、状态/内容修改、删除；物流列表触发的订单写操作归入物流模块 |
| 物流 | 运费/备用金和物流标签写操作 |
| 商品与库存 | 商品、单位、属性、仓库、供应商、入库、原材料出库及库存相关写操作 |
| 财务 | 收款历史与银行账户写操作 |
| 打印模板 | 模板新增、修改、删除、设为默认和迁移写操作 |

匹配范围内的写请求按 HTTP 状态码记录成功或失败。动作类型统一为新增、修改、删除；登录、退出、密码变更和清空日志使用对应的账号安全动作名称。没有匹配审计规则的接口不会自动写入操作日志。

日志保存操作人及当时角色名称快照、模块和动作、目标类型/编号、请求方法与路径、来源端、IP、User-Agent、状态码、结果和请求 ID。请求详情只保存非敏感字段名称和筛选参数名称，不保存请求值、密码、附件或图片内容。

销售订单的 `targetId` 使用单据编号而非数据库内部 ID；订单写操作前会取得已有订单编号，新增操作优先读取响应或请求中的单据编号。后台物流页面产生的订单写操作根据 `X-Client-Page` 归到“物流管理”。历史日志若仍能关联到订单记录，读取时会把数字 ID 映射为订单编号；已删除订单无法再从订单表映射。

来源端由前端请求头 `X-Client-Surface` 和页面路径提示，或请求 `Referer` 推断，仅用于日志归类，不用于身份认证或权限判断。API 调用方可传 `X-Request-ID` 以便关联请求；未传时由服务端生成。

### 18.2 权限

| 权限码 | 用途 |
|---|---|
| `admin.route.system.operation_logs` | 显示操作日志菜单并允许访问对应后台路由 |
| `admin.operation_log.read` | 读取和筛选后台操作日志 |
| `admin.operation_log.clear` | 清空日志；清空记录本身仍会保留 |
| `touch.operation_log.read` | 触屏端权限目录中的“查看本人操作日志”权限项 |

读取和清空 API 分别校验 `admin.operation_log.read`、`admin.operation_log.clear`。后台路由和侧栏另由 `admin.route.system.operation_logs` 控制。当前触屏写操作可以记录来源为 `touch`；`touch.operation_log.read` 已列入权限目录，但目前尚未提供触屏端个人日志读取接口。

### 18.3 查询日志

- **URL**: `/api/admin/operation-logs`
- **Method**: `GET`
- **权限**: `admin.operation_log.read`

| 查询参数 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `startDate` | `YYYY-MM-DD` | 不限 | 起始日期，按当天 `00:00:00` 纳入 |
| `endDate` | `YYYY-MM-DD` | 不限 | 结束日期，按当天 `23:59:59` 纳入 |
| `actor` | string | 不限 | 匹配操作人账号、姓名或角色名称 |
| `module` | string | 不限 | 模块编码，见下表 |
| `action` | string | 不限 | 动作编码，见下表 |
| `outcome` | `success` / `failure` | 不限 | 操作结果 |
| `keyword` | string | 不限 | 匹配目标编号、目标名称、请求路径或 IP |
| `page` | integer | `1` | 页码，小于 1 时按 1 处理 |
| `pageSize` | integer | `50` | 每页条数，服务端限制为 `1` 至 `200` |

日期格式错误时返回 HTTP `400`。模块编码包括 `account_security`、`role_permissions`、`employees`、`departments`、`sales_orders`、`logistics`、`raw_materials`、`inventory`、`payment_history`、`bank_accounts`、`print_templates` 和 `operation_logs`。动作编码包括 `create`、`update`、`delete`、`login_success`、`login_failure`、`logout`、`password_change`、`password_reset` 和 `clear`。

成功响应：

```json
{
  "success": true,
  "items": [
    {
      "id": 128,
      "occurredAt": "2026-09-23 10:20:30",
      "actorUsername": "zhangsan",
      "actorDisplayName": "张三",
      "actorRoleNames": ["销售内勤"],
      "moduleCode": "sales_orders",
      "moduleName": "销售订单",
      "actionCode": "update",
      "actionName": "修改",
      "targetType": "sales_order",
      "targetId": "ZG20260923001",
      "targetLabel": "销售订单",
      "requestMethod": "PUT",
      "requestPath": "/api/orders/17",
      "sourceSurface": "admin",
      "ipAddress": "192.168.1.20",
      "statusCode": 200,
      "succeeded": true,
      "details": {
        "fields": ["orderRemark"],
        "filters": []
      }
    }
  ],
  "total": 1,
  "page": 1,
  "pageSize": 50
}
```

`items` 另包含员工 ID、目标编号/名称、请求 ID、User-Agent 等详情字段。`details.fields` 和 `details.filters` 仅为字段名数组，不包含提交值。

### 18.4 清空日志

- **URL**: `/api/admin/operation-logs`
- **Method**: `DELETE`
- **权限**: `admin.operation_log.clear`

请求成功后删除已有日志，并在同一事务中保留一条本次清空操作记录；`details.clearedCount` 保存本次清除前的日志条数。

```json
{
  "success": true,
  "message": "已清空 120 条操作日志",
  "clearedCount": 120
}
```

### 18.5 数据表与索引

`operation_logs` 在数据库初始化时自动创建，主要保存 `occurred_at`、操作人快照、`module_code`、`action_code`、目标、请求来源与元数据、HTTP 状态和 `details_json`。日志读取按编号倒序分页。数据库维护了时间、操作人、模块/动作和目标索引。

自动清理规则见 [15.9 操作日志保留期限](#159-操作日志保留期限)。自动清理记录的 `sourceSurface` 为 `system`，界面显示「系统」，动作复用 `clear`，不会修改业务单据或账务流水。

---

## 19. 物流复制字段配置

后台物流列表的“复制”内容使用一份服务器共享配置，不再读写浏览器 `localStorage`。模板管理在角色组权限页面的“复制模板管理”分类配置。顶部入口位于通知铃铛左侧，只有同时拥有 `admin.logistics_copy.entry`（显示入口）与 `admin.logistics_copy.read`（查看模板）的后台账号才显示入口并可打开设置弹窗；超级管理员不受单项权限限制。创建、修改、删除分别需要 `admin.logistics_copy.create`、`admin.logistics_copy.edit`、`admin.logistics_copy.delete`。无对应权限的控件不可操作，服务端也会对实际变更再次校验。既有后台角色在首次迁移时会自动获得这五项权限，之后可在角色组管理中按需收回。首次没有服务端模板数据时，“历史模板”为空；新增、删除、绑定入口、绑定人和字段调整只修改当前弹窗草稿，点击“保存设置”后才写入数据库。

模板可以绑定复制入口和多个账号。当前复制入口包括 `logistics-info`（物流信息）和 `order-info`（订单信息复制）。同一个复制入口可以被不同账号分别绑定不同模板；同一个账号在同一个复制入口上只能绑定一个模板。复制时服务端按当前会话账号 ID 查找匹配模板；未找到绑定时回退到共享 `fields` 配置。绑定人列表仅由管理接口返回，包含账号头像和名称，前端只展示头像，鼠标悬浮显示姓名；普通复制接口不会返回其他账号或模板列表。

### 19.1 读取配置

- **URL**: `/api/settings/logistics-copy`
- **Method**: `GET`
- **权限**: 后台访问权限，且同时拥有 `admin.logistics_copy.entry` 与 `admin.logistics_copy.read`

```json
{
  "success": true,
  "data": {
    "fields": [
      { "key": "receiver_name", "name": "姓名", "template": "姓名：@receiverName", "enabled": true },
      { "key": "custom_1", "name": "自定义字段", "template": "商品：@allGoods", "enabled": true, "custom": true }
    ],
    "templates": [
      {
        "id": "standard-logistics",
        "name": "物流标准模板",
        "description": "姓名、电话、地址、商品、重量、件数和服务",
        "bindingTarget": "logistics-info",
        "boundUserIds": [1, 2],
        "fields": [
          { "key": "receiver_name", "name": "姓名", "template": "姓名：@receiverName", "enabled": true }
        ]
      }
    ],
    "bindingUsers": [
      { "id": 1, "name": "张三", "username": "zhangsan", "avatarUrl": "/uploads/employee-avatars/1.webp" }
    ],
    "updatedAt": "2026-09-26 10:00:00"
  }
}
```

首次配置未保存时返回 `fields: null`、`templates: null`、`updatedAt: null`，前端使用内置默认字段和默认历史模板；这些默认模板只存在于当前弹窗草稿，点击“保存设置”后才会写入服务器。已保存空字段列表时返回 `fields: []`，复制结果为空，不会恢复默认。已保存空模板列表时返回 `templates: []`，模板列表显示为空。打开设置面板会重新读取；接口读取失败时不使用旧缓存进行复制。

### 19.2 读取当前账号复制格式

- **URL**: `/api/settings/logistics-copy/resolve?target=logistics-info` 或 `?target=order-info`
- **Method**: `GET`
- **权限**: 后台访问权限；`logistics-info` 需要 `admin.route.sales.logistics`，`order-info` 需要 `admin.route.sales.orders` 或 `admin.route.sales.logistics` 任一权限，供销售订单和物流模式下各状态单据的详情共用。无需复制模板管理权限。

```json
{
  "success": true,
  "data": {
    "fields": [
      { "key": "custom_editor_content", "name": "复制内容", "template": "商品：@allGoods | @allSpecs | @allQuantity | @allUnits", "enabled": true, "custom": true }
    ],
    "updatedAt": "2026-09-26 10:00:00"
  }
}
```

服务端根据会话账号选择绑定模板或共享字段，忽略 URL 中的任何用户 ID；响应不会包含模板列表和绑定用户。未配置共享字段时 `fields` 为 `null`，前端采用内置默认字段；显式配置为空数组时保持为空。非法 `target` 返回 `400`，未登录返回 `401`，无对应路由权限返回 `403`。

### 19.3 保存配置

- **URL**: `/api/settings/logistics-copy`
- **Method**: `PUT`
- **权限**: 后台访问权限与 `admin.logistics_copy.entry`、`admin.logistics_copy.read`；还需拥有实际变更对应的 `create`、`edit`、`delete` 权限之一
- **Content-Type**: `application/json`

```json
{
  "fields": [
    { "key": "receiver_name", "name": "姓名", "template": "姓名：@receiverName", "enabled": true },
    { "key": "custom_1", "name": "自定义字段", "template": "商品：@allGoods", "enabled": true, "custom": true }
  ],
  "templates": [
    {
      "id": "standard-logistics",
      "name": "物流标准模板",
      "description": "姓名、电话、地址、商品、重量、件数和服务",
      "bindingTarget": "logistics-info",
      "boundUserIds": [1, 2],
      "fields": [
        { "key": "receiver_name", "name": "姓名", "template": "姓名：@receiverName", "enabled": true }
      ]
    }
  ]
}
```

成功响应为 `{ "success": true, "message": "复制字段设置已保存", "data": { "fields": [...], "templates": [...], "updatedAt": "2026-09-26 10:00:00" } }`。请求至少提供 `fields` 或 `templates` 之一，省略的部分保持现有值（首次没有共享配置时为 `null`）；仅新增模板的客户端可只提交 `templates`。服务端在同一事务中对比已存模板：新增 ID 要求 `create`，删除已有 ID 要求 `delete`，修改已有模板内容、绑定关系或共享 `fields` 要求 `edit`。一次请求包含多种变更时，必须同时具备所有对应权限；否则返回带 `permission` 编码的 `403`，整次保存不会生效。`fields` 必须为数组、最多 100 项；`key` 只能是已知内置字段或不超过 80 字符的 `custom_` 字母数字下划线标识，不能重复；`name` 必须为不超过 80 字符的字符串，`template` 必须为不超过 4000 字符的字符串，`enabled` 必须为布尔值。`templates` 必须为数组、最多 100 项；模板 `id` 必须为不超过 80 字符的 ASCII 字母数字、下划线或短横线，模板名称不能为空且不超过 80 字符，说明不超过 240 字符，`bindingTarget` 只能为空、`logistics-info` 或 `order-info`，`boundUserIds` 必须为正整数账号 ID 数组。每个模板的 `fields` 使用同一套字段校验；同一账号不能在同一复制入口绑定多个模板。请求不合法返回 `400`，失败不会修改旧配置。

商品信息变量中，`@goodsName` 仅输出首件商品名称，`@spec` 和 `@unit` 分别为首件规格与单位；`@allGoods`、`@allSpecs`、`@allQuantity`、`@allUnits` 分别输出全部商品名、全部规格、全部明细数量和各明细的单位，非逐行模式下以 `、` 分隔；用 `|` 分列时，各变量按商品明细逐行对齐，因此不同商品可显示各自的单位。已保存的字段顺序、启停和模板会保留；未保存时沿用内置默认配置。

### 19.4 数据库结构

```sql
CREATE TABLE logistics_copy_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    fields_json TEXT NOT NULL,
    templates_json TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
```

数据库连接初始化时自动创建表；旧表启动时自动补充 `templates_json` 字段；`id=1` 保证只有一份共享配置。`fields_json` 保存当前复制字段，首次只新增模板时保存 JSON `null`；`templates_json` 保存模板名称、说明、复制入口、绑定账号和模板字段数组，保存时通过 upsert 更新，无需手动迁移表结构。数据库初始不插入默认模板，未初始化时 `templates_json` 为 `NULL`，只有点击“保存设置”后才写入 `[]` 或实际模板数组。管理读取接口同时返回 `bindingUsers`，仅包含活动账号的 ID、展示名、用户名和头像地址。旧浏览器 `admin_logistics_copy_fields` 不会自动导入服务器，也不再被前端读取或写入。

---

<a id="20-gugu-ai"></a>

## 20. 固固助手（GuGu）与 AI 配置

模块前缀：`/api/ai`、`/api/settings/ai`。

后台 `Admin.vue` 与触屏 `MainView.vue` 均引用 `src/components/common/GuGuAssistant.vue`，分别使用 `mode="admin"` 与 `mode="touch"`。后台顶栏的机器人按钮打开公共组件内的 `GuGuChat.vue`；系统设置中的“固固助手 AI 配置”管理服务商配置，英文名为 `GuGu`，直达地址为 `/admin/settings?section=nomi`。触屏端由 `GuGuTouchTools.vue` 提供原有筛选等辅助功能，不调用后台聊天接口。

### 20.1 权限与使用流程

| Method | URL | 权限 | 用途 |
| --- | --- | --- | --- |
| `GET` | `/api/ai/status` | 已登录且 `canAccessAdmin=true` | 获取当前启用配置的状态 |
| `POST` | `/api/ai/chat` | 已登录且 `canAccessAdmin=true` | 使用当前启用配置聊天 |
| `GET` | `/api/ai/histories` | 已登录且 `canAccessAdmin=true` | 列出当前用户的历史聊天 |
| `GET` | `/api/ai/histories/{history_id}` | 已登录且 `canAccessAdmin=true` | 读取当前用户的一条历史聊天 |
| `PUT` | `/api/ai/histories/{history_id}` | 已登录且 `canAccessAdmin=true` | 新建或更新当前用户的一条历史聊天 |
| `DELETE` | `/api/ai/histories/{history_id}` | 已登录且 `canAccessAdmin=true` | 删除当前用户的一条历史聊天 |
| `POST` | `/api/ai/order-draft` | 后台访问及 `admin.sales.order.create` | 将客户下单文字解析为待确认的订单草稿 |
| `POST` | `/api/ai/order-draft/revise` | 后台访问及 `admin.sales.order.create` | 结合当前草稿和最近对话理解修改、追问或返回受限字段更新 |
| `GET` | `/api/settings/ai` | 后台访问及 `admin.route.system.settings` | 读取配置、密钥掩码和服务商预设 |
| `PUT` | `/api/settings/ai` | 后台访问及 `admin.route.system.settings` | 验证并启用配置，或清除密钥 |

上述接口沿用 Session Cookie 鉴权；未登录返回 `401`，没有后台访问或所需设置权限返回 `403`。有后台访问权限的员工可使用管理员已经配置好的聊天服务，无需额外授予系统设置权限。

未配置密钥时，对话区域中央显示配置引导；具有设置权限的账号可点击“去设置 API”，其他账号提示联系管理员。配置完成后显示普通聊天界面，不显示固定服务商品牌副标题或底部密钥管理栏。后台聊天消息自动保存到服务器，历史列表按当前登录用户隔离；恢复历史后可继续携带原消息上下文聊天。前端不提供手动保存按钮。窗口位置和尺寸属于浏览器本地界面偏好，不属于服务器聊天记录。

### 20.2 获取当前聊天配置状态

- **URL**: `/api/ai/status`
- **Method**: `GET`
- **成功响应 Header**: `Cache-Control: no-store`

```json
{
  "success": true,
  "data": {
    "provider": "qwen",
    "providerName": "通义千问 · 阿里云百炼",
    "model": "qwen-plus",
    "configured": true,
    "configurationError": ""
  }
}
```

`configured` 仅表示当前服务商有可解密的已存密钥，不代表余额、模型权限或网络实时可用。未配置时为 `false`；密钥无法解密时也为 `false`，并通过 `configurationError` 返回重新配置提示，此时状态接口仍返回 `200`。整个服务商配置 JSON 无法读取时返回 `409`。

状态接口不返回接口地址、密钥掩码或其他服务商配置。每次打开聊天框时前端会重新检查状态。

### 20.3 获取服务商配置及预设

- **URL**: `/api/settings/ai`
- **Method**: `GET`
- **成功响应 Header**: `Cache-Control: no-store`

| 查询参数 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `provider` | string | 否 | 指定服务商标识；省略时读取当前启用服务商 |

请求示例：`GET /api/settings/ai?provider=qwen`。

```json
{
  "success": true,
  "data": {
    "provider": "qwen",
    "providerName": "通义千问 · 阿里云百炼",
    "model": "qwen-plus",
    "configured": true,
    "configurationError": "",
    "baseUrl": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "maskedApiKey": "****1234",
    "activeProvider": "deepseek",
    "activeConfigured": true,
    "providers": [
      {
        "id": "deepseek",
        "name": "DeepSeek",
        "baseUrl": "https://api.deepseek.com",
        "model": "deepseek-flash"
      },
      {
        "id": "qwen",
        "name": "通义千问 · 阿里云百炼",
        "baseUrl": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus"
      },
      {
        "id": "kimi",
        "name": "Kimi · 月之暗面",
        "baseUrl": "https://api.moonshot.cn/v1",
        "model": "kimi-k2.6"
      },
      {
        "id": "zhipu",
        "name": "智谱 GLM",
        "baseUrl": "https://open.bigmodel.cn/api/paas/v4",
        "model": "glm-5.3"
      },
      {
        "id": "doubao",
        "name": "豆包 · 火山方舟",
        "baseUrl": "https://ark.cn-beijing.volces.com/api/v3",
        "model": "",
        "modelPlaceholder": "模型 ID 或接入点 ID（ep-...）"
      },
      {
        "id": "siliconflow",
        "name": "硅基流动",
        "baseUrl": "https://api.siliconflow.cn/v1",
        "model": "deepseek-ai/DeepSeek-V4-Flash"
      },
      {
        "id": "openai",
        "name": "OpenAI",
        "baseUrl": "https://api.openai.com/v1",
        "model": "gpt-4.1-mini"
      },
      {
        "id": "custom",
        "name": "自定义（OpenAI 兼容）",
        "baseUrl": "",
        "model": "",
        "modelPlaceholder": "输入服务商提供的模型 ID"
      }
    ]
  }
}
```

`provider`、`baseUrl`、`model`、`configured`、`configurationError` 和 `maskedApiKey` 描述本次查询的服务商；`activeProvider`、`activeConfigured` 描述实际供聊天使用的配置。上例查看通义千问，聊天仍使用 DeepSeek。切换查询参数不会改变启用服务商。

`providers` 是当前代码内置的预设目录，不包含各服务商已保存的密钥或自定义配置；其中模型只是初始配置值，可在设置中修改，并不保证当前账号已开通该模型。豆包需填写模型 ID 或接入点 ID；自定义选项位于末尾，需要填写地址和模型。

密钥已保存时返回 `****` 加末尾四位；未配置或无法解密时为空字符串，不返回完整密钥。非法 `provider` 返回 `400`，配置 JSON 无法读取返回 `409`。

### 20.4 验证、保存并启用配置

- **URL**: `/api/settings/ai`
- **Method**: `PUT`
- **请求体上限**: 8192 字节

```json
{
  "provider": "qwen",
  "baseUrl": "https://dashscope.aliyuncs.com/compatible-mode/v1",
  "model": "qwen-plus",
  "apiKey": "example-provider-key"
}
```

上例密钥仅为占位文本，实际请求应使用对应服务商签发的密钥。

| 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `provider` | string | 否 | 上述预设标识之一；省略时使用当前启用服务商 |
| `baseUrl` | string | 否 | 省略时使用所选服务商的已存地址或预设；自定义首次配置必须提供 |
| `model` | string | 否 | 省略时使用已存模型或预设；没有默认值时必须提供 |
| `apiKey` | string | 条件必填 | 首次配置或更换接口地址时必填；否则省略或空字符串可复用所选服务商已有密钥 |
| `clear` | boolean | 否 | 保存时省略；`true` 表示执行下一节的清除操作 |

校验与启用规则：

- 地址去除首尾空白和末尾斜线，最长 2048 字符，仅允许无空白的可打印 ASCII 内容。要求有效的 HTTP/HTTPS 地址，不能包含账号、密码、查询参数或片段。支持填写基础地址或以 `/chat/completions` 结尾的完整地址，统一保存为基础地址。
- 模型 ID 去除首尾空白后为 1 至 200 个无空白的可打印 ASCII 字符；密钥去除首尾空白后为 1 至 512 个无空白的可打印 ASCII 字符。
- 密钥只能复用所选服务商的已有值。规范化后的接口地址发生变化时，即使该服务商已有密钥，也必须重新输入；不能直接把 `maskedApiKey` 当作密钥提交。
- 后端向所选接口实际发送“请只回复：连接成功”的验证请求，输出 token 上限为 128。调用成功且返回有效文字后，才将配置与启用服务商一起保存；验证失败不会覆盖原有配置。该请求可能产生服务商费用。
- 各服务商配置独立保存。保存成功即切换后台聊天使用的服务商，没有单独的“仅保存草稿”接口。

成功返回 `success: true`，`message` 为“连接验证成功，固固助手（GuGu）已启用该服务商配置”，`data` 字段结构与上一节相同；其中 `provider` 和 `activeProvider` 均为本次启用的服务商。

自定义配置使用 `provider: "custom"`，需支持 Bearer 认证及 OpenAI Chat Completions 请求/响应格式，后端请求路径为 `baseUrl + "/chat/completions"`。其他原生协议需要兼容网关，不会仅凭填写地址自动转换。服务端禁止跟随上游重定向，应配置最终接口地址。

### 20.5 清除指定服务商密钥

- **URL**: `/api/settings/ai`
- **Method**: `PUT`

```json
{
  "provider": "qwen",
  "clear": true
}
```

清除时不能同时提交 `apiKey`，即使为空字符串也会返回 `400`。省略 `provider` 时清除当前启用服务商的密钥。

成功返回 `success: true`，`message` 为“固固助手 API 密钥已清除”，`data` 与配置读取接口相同。仅清空该服务商密钥，保留其地址、模型、启用选择及其他服务商配置，不调用服务商验证。清除当前启用服务商后 `activeConfigured=false`，后续聊天返回缺少密钥；清除其他服务商不影响当前聊天。清除 DeepSeek 时还会清空旧 `ai.deepseek_api_key`，避免再次回退到旧密钥。

### 20.6 发送文字对话

- **URL**: `/api/ai/chat`
- **Method**: `POST`
- **请求体上限**: 512 KiB

```json
{
  "messages": [
    { "role": "user", "content": "帮我把这段客户沟通记录整理成摘要。" },
    { "role": "assistant", "content": "请提供需要整理的文字。" },
    { "role": "user", "content": "客户希望下周一送货，送货前电话联系。" }
  ]
}
```

| 字段或限制 | 规则 |
| --- | --- |
| `messages` | 必须为 1 至 20 条消息组成的数组，按对话顺序提交 |
| `role` | 仅允许 `user`、`assistant`，最后一条必须为 `user` |
| `content` | 非空字符串，校验前去除首尾空白 |
| 单条用户消息 | 最多 4000 字符 |
| 单条助手消息 | 最多 16000 字符 |
| 本次全部消息 | 内容合计最多 60000 字符 |

后端自行加入系统提示词，使用数据库当前启用的服务商、地址、模型和密钥；客户端不传密钥，也不能通过此接口切换服务商或提交 `system`、工具调用消息。前端发送时自动保留最近上下文，并按长度裁剪较早的对话。

具备 `touch.order.read` 权限的后台账号会获得只读订单工具，超级管理员直接通过。模型提出工具调用后由后端校验并复用已鉴权的订单列表或详情接口，再将结果交给模型整理；浏览器请求格式不变。工具协议和权限见第 20.9 节。

```json
{
  "success": true,
  "data": {
    "content": "客户要求下周一送货，并在送货前电话联系确认。",
    "model": "qwen-plus",
    "truncated": false,
    "orderQueryUsed": false
  }
}
```

返回的 `model` 为本次配置使用的模型 ID；上游 `finish_reason` 为 `length` 时 `truncated=true`，前端提示回复被截断。`orderQueryUsed=true` 表示本次实际执行了成功的订单查询，前端显示“已查询订单数据”；未调用或查询失败时为 `false`。当前为非流式文字回复，每次上游请求的输出 token 上限为 2048。后端单次上游请求超时最多 45 秒，启用工具时多个上游请求共享 65 秒等待预算；前端聊天与配置验证的请求超时均为 75 秒。

前端“停止等待”取消客户端请求等待，不保证终止后端或服务商已经开始处理的请求。助手支持文字问答和只读订单查询，尚无订单创建、修改、审核、删除或库存、客户实时账务工具。

### 20.7 错误状态与业务码

带业务码的失败响应示例：

```json
{
  "success": false,
  "code": "missing_api_key",
  "message": "尚未配置 AI 接口，请先在系统设置中配置服务商和 API 密钥。"
}
```

| HTTP 状态 | `code` | 场景 |
| --- | --- | --- |
| `400` | 无 | 请求格式、服务商、地址、模型、密钥或消息不合法 |
| `401` / `403` | 无 | 未登录或没有相应权限 |
| `409` | 无 | 配置 JSON 无法读取；设置操作中已有密钥无法解密 |
| `409` | `missing_api_key` | 聊天时当前启用服务商未配置密钥 |
| `409` | `invalid_api_key` | 聊天时配置无法读取或密钥无法解密 |
| `413` | 无 | 配置请求超过 8192 字节，或聊天请求超过 512 KiB |
| `400` | `invalid_provider_config` | 上游返回 `400`、`404` 或 `422`，通常需检查地址、模型及调用权限 |
| `400` | `provider_redirect` | 上游要求跳转，需填写最终接口地址 |
| `429` | `rate_limited` | 上游限流 |
| `502` | `invalid_api_key` | 上游返回 `401` 或 `403`，密钥无效或无调用权限 |
| `502` | `insufficient_balance` | 上游返回 `402`，账户余额不足 |
| `502` | `provider_unavailable` | 无法连接上游服务 |
| `502` | `provider_error` | 其他上游异常、响应格式异常或没有有效文字回复 |
| `502` | `tool_limit` | 模型请求超过两轮或累计四次工具调用，需缩小条件后重试 |
| `504` | `provider_timeout` | 上游请求超时 |

参数校验和配置错误不一定包含 `code`，客户端应同时处理 HTTP 状态及 `message`。服务端只返回整理后的异常提示，不直接透传上游响应体或密钥。

### 20.8 数据存储、加密与部署

配置使用现有 `system_settings` 表，键为 `ai.providers_config`。设置值为 JSON，包含当前 `activeProvider` 和以服务商标识为键的 `profiles`；每份配置保存 `baseUrl`、`model`、`apiKey`，其中 `apiKey` 是带 `fernet:v1:` 前缀的 Fernet 密文，不是明文。聊天记录独立保存在 `ai_chat_histories` 表中，不与服务商密钥配置混存。

在没有 DeepSeek 独立配置时，兼容读取旧键 `ai.deepseek_api_key`；读取不会自动写入新配置，后续保存 DeepSeek 配置时写入新结构。

后端依赖 `cryptography>=42,<47`。加密密钥由 Flask `SECRET_KEY` 派生，启动时优先读取 `APP_SECRET_KEY`，否则使用自动持久化的 `data/.app_secret_key`（容器内 `/app/data/.app_secret_key`）。数据库备份和迁移需保留对应的密钥文件或相同环境变量；更换密钥后，已有 API 密钥无法解密，需在系统设置中重新输入并保存。

聊天时浏览器只调用本系统接口，由后端附加密钥并请求服务商。云端聊天需后端访问服务商，内网可通过自定义配置接入兼容服务。Docker 镜像和命令见[离线部署](部署说明.md#离线部署)。

---

### 20.9 订单查询工具

工具在服务端内部执行，不是新增的公开 HTTP 接口。客户端仍只提交 `user`、`assistant` 文字消息，不能自行提交工具结果、指定执行函数、SQL 或请求地址。

| 工具 | 复用接口 | 权限与数据范围 |
| --- | --- | --- |
| `query_orders` | `GET /api/orders` | 后台访问及 `touch.order.read`；结果限当前账号授权门店 |
| `get_order_detail` | `GET /api/orders/{id}` | 同上；不可见与不存在的订单均返回不可读取提示 |

`query_orders` 参数均可省略，多个条件同时提供时取交集：

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `keyword` | string | 单号、客户、商品、联系人、电话、地址、项目、物流单号等包含匹配 |
| `orderNumber` | string | 完整订单编号，精确匹配 |
| `customerName` / `storeName` | string | 客户名称或门店名称，包含匹配 |
| `storeId` | integer | 正整数门店 ID，仍受当前账号门店范围约束 |
| `startDate` / `endDate` | string | 订单日期区间，`YYYY-MM-DD`，包含首尾日期 |
| `status` | string | `pending` 未完成、`completed` 已完成、`shipped` 已发货 |
| `auditState` | integer | `0` 未过账、`1` 已过账、`2` 已作废，与流转状态分别筛选 |
| `limit` | integer | 默认 10，范围 1 至 20 |
| `offset` | integer | 默认 0，范围 0 至 10000 |

文字条件去除首尾空白，最长 160 字符；不接受未知参数、非法日期或不合法的数字。相对日期由模型依据后端提供的当前服务器日期换算。

查询结果按订单日期和 ID 倒序，返回 `queriedAt`、`filters`、`total`、`offset`、`returned`、`hasMore`、`summary` 和 `orders`。每项仅返回订单 ID、单号、日期、客户、门店、状态、过账状态、商品摘要和本单应收。`summary.statusCounts` 和 `receivableTotal` 对全部匹配订单计算；`receivableOrderCount` 表示具有有效本单应收金额的订单数，缺失金额不会作为零计入。存在匹配订单但均缺少金额时，`receivableTotal=null`；无匹配订单时为 `"0.00"`。金额为两位小数字符串，指本单应收快照，不是已收款或客户实时欠款。

`get_order_detail` 必须提供正整数 `orderId`。结果包含订单摘要、联系/收货信息、物流信息、订单金额快照和最多 20 项商品；`itemCount` 为全部有效商品项数，`itemsTruncated` 标记是否只返回部分明细。备注等长文本会截断，查询结果不是完整订单导出。

后端仅注册这两个只读工具，每次执行都重新检查订单读取权限，并使用原接口的门店过滤，不接受模型提供的身份或权限。单次工具参数最多 4096 字符，工具结果超过 24000 字符时返回缩小查询范围提示；每次聊天最多两轮、累计四次工具调用，最后一轮只请求最终文字回复。

工具内部失败以结构化结果交给模型解释，包括 `permission_denied`、`order_not_found`、`invalid_tool_arguments`、`unknown_tool`、`query_failed`、`result_too_large`，这些不是新增的 HTTP 状态码。当前模型或兼容网关拒绝工具参数时，后端尝试退回普通聊天，并明确本次无法查询实时订单；其他鉴权、网络和限流异常仍按第 20.7 节处理。系统设置的连接验证不执行订单查询。

### 20.10 服务器历史聊天

历史聊天接口仅要求登录并具有后台访问权限，不要求系统设置权限。每条记录以 `(user_id, id)` 作为唯一键；服务端所有读取、更新和删除都同时限定当前 session 用户 ID。其他用户的记录与不存在的记录一样返回 `404`，不会因猜测历史 ID 跨账号读取或覆盖。

`ai_chat_histories` 表及其索引在首次访问历史接口时自动创建，无需手动执行数据库迁移。

#### 列出当前用户的历史聊天

- **URL**: `/api/ai/histories`
- **Method**: `GET`

成功响应按更新时间倒序排列，最多返回 30 条，不包含完整消息正文：

```json
{
  "success": true,
  "items": [
    {
      "id": "gugu-chat-001",
      "title": "查询本月未完成订单",
      "messageCount": 4,
      "createdAt": "2026-10-17 10:20:30.000",
      "updatedAt": "2026-10-17 10:22:15.000"
    }
  ]
}
```

响应使用 `Cache-Control: no-store`。

#### 读取一条历史聊天

- **URL**: `/api/ai/histories/{history_id}`
- **Method**: `GET`

`history_id` 仅允许 1 至 64 个 ASCII 字母、数字、下划线或连字符。成功响应：

```json
{
  "success": true,
  "data": {
    "id": "gugu-chat-001",
    "title": "查询本月未完成订单",
    "messages": [
      { "role": "user", "content": "查询本月未完成订单" },
      { "role": "assistant", "content": "本月共有 3 笔未完成订单。" }
    ],
    "messageCount": 2,
    "createdAt": "2026-10-17 10:20:30.000",
    "updatedAt": "2026-10-17 10:22:15.000"
  }
}
```

`messages` 可保留用于渲染历史及订单整理交互的受支持字段；提交给普通聊天模型的上下文仍只包含 `role` 和 `content`。

#### 新建或更新历史聊天

- **URL**: `/api/ai/histories/{history_id}`
- **Method**: `PUT`
- **请求体上限**: `MAX_HISTORY_BYTES + 8192` 字节，其中消息 JSON 上限为 450 KiB

```json
{
  "title": "查询本月未完成订单",
  "messages": [
    { "role": "user", "content": "查询本月未完成订单" },
    { "role": "assistant", "content": "本月共有 3 笔未完成订单。" }
  ]
}
```

| 字段或限制 | 规则 |
| --- | --- |
| `title` | 必须是非空字符串，首尾空白去除，最多保存 120 字符 |
| `messages` | 必须为 1 至 200 条消息的数组 |
| `role` | 仅允许 `user`、`assistant` |
| 用户消息 `content` | 必须是字符串，最多 4000 字符 |
| 助手消息 `content` | 必须是字符串，最多 16000 字符 |
| `history_id` | 1 至 64 个字母、数字、下划线或连字符 |

同一用户使用相同 ID 再次提交会更新原记录；保存成功后返回 `data.id`、`data.title` 和 `data.messageCount`。每位用户最多保留 30 条，超出时服务端自动删除该用户最早更新的记录。前端在消息变化后约 350 毫秒自动保存；打开历史列表前会先提交当前聊天，恢复的历史在继续对话时仍使用原记录 ID。升级后首次打开历史列表时会尝试将旧版浏览器 `localStorage` 中的历史迁移到服务器；迁移失败的记录继续留在本机，之后可重试。

无效内容或 ID 返回 `400`，超出请求体上限返回 `413`。此接口不会接受其他用户的 ID 对当前用户记录进行覆盖。

#### 删除历史聊天

- **URL**: `/api/ai/histories/{history_id}`
- **Method**: `DELETE`

成功响应为 `{"success": true}`。ID 格式错误返回 `400`；记录不存在或不属于当前用户返回 `404`。

历史聊天内容以 JSON 文本保存在业务 SQLite 数据库，遵循该数据库的备份与访问控制；它不是端到端加密数据。备份或导出数据库时应按可能包含客户和业务信息的敏感数据保护。

### 20.11 对话式新增订单草稿

- **URL**: `/api/ai/order-draft`
- **Method**: `POST`
- **权限**: 登录用户须具有 `admin.sales.order.create`；仍使用当前启用的 AI 服务商配置
- **请求体上限**: 与 AI 聊天相同，512 KiB；`text` 最多 4000 字符

```json
{
  "text": "客户A。碳纤维胶 1500公斤；粘钢胶 1080公斤。收货人张女士，电话13800000000，地址某省某市某区示例路XX号。"
}
```

成功响应中的 `data.draft` 是待确认的数据，不是已创建的销售订单：

```json
{
  "success": true,
  "data": {
    "draft": {
      "customerName": "赛文",
      "contactPerson": "钱兴静",
      "contactPhone": "15555119577",
      "contactAddress": "浙江省丽水市遂昌县妙高镇北街143号遂昌县人民医院",
      "projectName": "",
      "remark": "",
      "items": [
        {
          "name": "碳纤维胶",
          "spec": "",
          "unit": "公斤",
          "quantity": 1500,
          "packages": null,
          "notes": ""
        },
        {
          "name": "粘钢胶",
          "spec": "",
          "unit": "公斤",
          "quantity": 1080,
          "packages": null,
          "notes": ""
        }
      ]
    },
    "model": "qwen-plus",
    "truncated": false
  }
}
```

解析器不推测未明确给出的商品型号或包装件数；没有识别到的客户、联系人、电话、地址、单位或数量留空/为 `null`，由后续交互确认。最多整理 30 行商品。前端随后加载当前用户可访问的门店、仓库、客户、商品和单位资料，逐步确认商品具体档案/型号、数量和单位、包装件数、收货信息及订单归属。权限校验及商品、客户选择不能由模型替代。

全部必要字段确认后，前端将数据填入既有新增销售订单页面；用户仍须检查订单页面并显式保存。此接口和 AI 助手均不直接调用销售订单创建接口，不创建、审核或提交订单。订单整理模式可通过顶部模式按钮或输入退出指令返回普通聊天。解析失败、上游缺少密钥、权限不足和服务商异常分别按对应参数校验及第 20.7 节错误规则处理。

空白或超过 4000 字符的 `text` 返回 `400`；超过请求体上限返回 `413`；当前服务商缺少密钥返回 `409 missing_api_key`，密钥无法解密返回 `409 invalid_api_key`；模型未返回可用草稿时返回 `502 invalid_order_draft`。未登录返回 `401`，无后台访问或销售新增权限返回 `403`。

### 20.12 AI 修订待确认订单草稿

- **URL**：`/api/ai/order-draft/revise`
- **Method**：`POST`
- **权限**：登录用户须具有 `admin.sales.order.create`；仍使用当前启用的 AI 服务商配置
- **请求体上限**：512 KiB
- **用途**：在新增订单摘要阶段，根据自然语言修改当前草稿；每次修改请求均由当前 AI 服务商结合草稿和最近对话理解

请求体包含当前待确认草稿 `draft` 和最近对话 `messages`。前端通常发送最近 12 条消息；服务端最多接受 20 条，并遵循普通 AI 消息的单条长度及上下文长度限制。最后一条消息必须是本轮用户输入。

```json
{
  "draft": {
    "storeName": "中国",
    "warehouseName": "中国车间",
    "customerName": "赛文",
    "contactPerson": "钱兴静",
    "contactPhone": "15555119577",
    "contactAddress": "浙江省丽水市遂昌县妙高镇北街143号",
    "projectName": "",
    "orderRemark": "发到这里",
    "items": [
      {
        "label": "碳纤维胶 · 20kg/组 · DA-T",
        "quantity": 1000,
        "unit": "公斤",
        "packages": 50,
        "remark": "",
        "packageConversions": [
          { "unit": "公斤", "rate": 20 }
        ]
      }
    ]
  },
  "messages": [
    { "role": "user", "content": "收货地址要修改一下" },
    { "role": "assistant", "content": "请告诉我新的收货地址。" },
    { "role": "user", "content": "浙江省丽水市遂昌县妙高镇北街143号" }
  ]
}
```

`draft.items` 必须包含 1 至 30 项；每项的 `quantity`、`packages` 均须为正数。`packageConversions` 是商品包装换算信息，最多 8 项，仅用于帮助 AI 判断是否能按精确换算联动数量和件数；不能据此更改商品身份。草稿中的门店、仓库、客户及商品标识信息只作为上下文，不允许模型更新。

成功响应：

```json
{
  "success": true,
  "data": {
    "reply": "收货地址已更新，数量和件数保持不变。",
    "updates": [
      {
        "field": "contactAddress",
        "value": "浙江省丽水市遂昌县妙高镇北街143号"
      }
    ],
    "model": "deepseek-chat"
  }
}
```

模型需要补充信息或无法确定修改目标时，返回追问文字且 `updates` 为空；客户端保留草稿，用户补充后会连同最近对话再次请求 AI。修改明确时，`updates` 仅允许以下字段：

| 目标 | 允许字段 | 说明 |
| --- | --- | --- |
| 订单 | `contactPerson`、`contactPhone`、`contactAddress`、`projectName`、`orderRemark` | 字符串；用户明确要求清空时可更新为空字符串 |
| 明细 | `itemIndex` + `quantity`、`packages` 或 `remark` | `itemIndex` 从 0 开始；数量与件数必须为正数，备注可清空 |

普通“备注”指订单备注；明确指向商品明细时才改明细备注。数量使用草稿中的单位，其他单位仅在可以明确换算时接受；未明确要求时不擅自改变件数，包装换算能精确得出件数时可建议并说明。每个字段在一次响应中最多更新一次。服务端拒绝未列入白名单的字段、越界明细序号、重复更新和无效数值；前端应用更新后重新生成订单摘要供用户确认。

该接口只返回草稿更新，不会创建或提交销售订单。门店、仓库、客户及商品身份、已保存订单、审核状态、库存和实时账务均不能由此接口修改。用户仍须检查摘要并在原新增销售订单页面显式保存。

无效 JSON、消息或草稿字段返回 `400`；请求体超过限制返回 `413`；未配置密钥或密钥无法解密返回 `409 missing_api_key` / `409 invalid_api_key`；模型响应无法解析或字段校验失败返回 `502 invalid_order_revision`；未登录返回 `401`，无后台访问或销售新增权限返回 `403`。成功响应设置 `Cache-Control: no-store`。

---

## 错误响应格式

多数 JSON 接口在发生错误时返回以下格式。文件下载和预览接口在失败时也返回 JSON，成功时返回文件流。

```json
{
  "success": false,
  "message": "错误描述"
}
```

**HTTP 状态码**:
- `200` - 成功
- `201` - 创建成功
- `400` - 请求参数错误
- `401` - 未授权
- `403` - 权限不足
- `404` - 资源不存在
- `409` - 资源状态冲突或唯一编号重复
- `500` - 服务器内部错误

---

## 数据库技术细节

### 表结构

**核心表**:
- `orders` - 订单表
- `products` - 成品商品档案表
- `raw_material_products` - 原材料商品档案表
- `inventory` - 历史兼容成品库存表
- `customers` - 客户档案、应收和储值表
- `stores` - 门店表
- `warehouses` - 仓库表
- `users` - 登录账号、密码哈希、状态和权限版本
- `employees` - 员工主档和可选账号关联
- `roles` - 角色组、全权限、后台访问、长会话和范围策略
- `permissions` - 权限目录
- `role_permissions` - 角色组与权限关系
- `employee_roles` - 员工与角色组关系
- `role_stores` - 角色组门店范围
- `role_warehouses` - 角色组仓库范围
- `auth_sessions` - 登录设备、Session 哈希、IP、活动时间和撤销状态
- `operation_logs` - 操作人快照、模块/动作、目标单据、来源、请求元数据和结果
- `ai_chat_histories` - 按用户隔离的固固助手历史对话与消息 JSON
- `logistics_copy_settings` - 物流列表复制字段的共享配置 JSON 和更新时间
- `suppliers` - 供应商基础资料表
- `purchase_orders` - 原材料采购申请/订单表，保存审核和应付快照
- `purchase_order_items` - 采购订单明细、逐行供应商、仓库和已入库数量
- `stock_inbounds` - 入库单头与状态、汇总信息表
- `stock_inbound_items` - 入库单明细表
- `material_outbound_settings` - 员工触屏端默认门店、仓库和原材料配置
- `material_outbounds` - 原材料出库单头、状态、录入和审核快照
- `material_outbound_items` - 原材料出库明细
- `material_remark_tags` - 新原材料出库流程的常用备注标签
- `stock_balances` - 按物料、仓库、门店、货位和批次保存的库存余额表
- `stock_movements` - 入库与出库过账库存流水表
- `payment_receipts` - 收款单草稿、审核状态、核销和预收快照表
- `customer_account_transactions` - 订单审核、收款、反审核的客户账户流水表
- `system_settings` - 系统键值配置表，包括检测报告根目录 `reports.path`、固固助手服务商配置 `ai.providers_config`（含加密后的 API 密钥）
- `print_templates` - 打印模板元数据、纸张尺寸和设计器 JSON

**辅助表**:
- `units` - 计量单位和包装表，通过 `unit_type` 分组
- `attributes` - 商品属性表
- `attribute_options` - 属性选项表
- `warehouse_categories` - 仓库分类表
- `carrier_tags` - 物流公司标签表
- `hr_reports` - 人事检测报告文件表

### 数据库索引优化

```sql
-- 订单查询优化
CREATE INDEX idx_orders_status ON orders(status);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_orders_date ON orders(date);
CREATE INDEX idx_orders_store ON orders(store_id);

-- 商品查询优化
CREATE INDEX idx_products_code ON products(code);
CREATE INDEX idx_products_name ON products(name);
CREATE INDEX idx_products_warehouse ON products(warehouse_id);

-- 原材料商品档案查询优化
CREATE INDEX idx_raw_material_products_code
ON raw_material_products(code);
CREATE INDEX idx_raw_material_products_name
ON raw_material_products(name);

-- 供应商与入库单查询优化
CREATE UNIQUE INDEX idx_suppliers_code
ON suppliers(supplier_code)
WHERE supplier_code IS NOT NULL AND trim(supplier_code) <> '';
CREATE INDEX idx_suppliers_store_status
ON suppliers(store_id, status);
CREATE INDEX idx_purchase_orders_status_date
ON purchase_orders(status, order_date DESC, id DESC);
CREATE INDEX idx_purchase_orders_supplier
ON purchase_orders(supplier_id, order_date DESC);
CREATE INDEX idx_purchase_order_items_order
ON purchase_order_items(order_id, line_no, id);
CREATE INDEX idx_stock_inbounds_filter
ON stock_inbounds(receipt_type, status, document_date DESC);
CREATE INDEX idx_stock_inbound_items_inbound
ON stock_inbound_items(inbound_id, line_no);
CREATE INDEX idx_stock_balances_lookup
ON stock_balances(product_type, product_id, warehouse_id);
CREATE INDEX idx_stock_movements_product
ON stock_movements(product_type, product_id, warehouse_id, created_at DESC);

-- 打印模板按业务类型和默认状态查询
CREATE INDEX idx_print_templates_business_type
ON print_templates(business_type);
CREATE INDEX idx_print_templates_is_default
ON print_templates(is_default);
```

### 性能优化建议

1. **查询优化**: 使用索引字段作为查询条件
2. **批量操作**: 使用事务批量插入/更新数据
3. **连接管理**: 后端按请求创建 SQLite 连接，统一在请求结束后关闭
4. **备份策略**: 定期备份 `order_system.db` 文件

### 数据迁移

早期 JSON 数据迁移到 SQLite 的历史映射如下。表内记录数会随业务变化，文档不再写死当前数量：

| JSON 文件 | SQLite 表 | 当前规则 |
|-----------|----------|--------|
| orders_db.json | orders | 仅用于历史订单迁移 |
| products_db.json | products, inventory | 仅用于历史成品和兼容库存迁移 |
| customers_db.json | customers | 仅用于历史客户迁移 |
| stores_db.json | stores | 仅用于历史门店迁移 |
| warehouses_db.json | warehouses, warehouse_categories | 仅用于历史仓库迁移 |
| users_db.json | 不再迁移 | v4.0 已清空旧用户数据，由登录页初始化首位超级管理员 |

原材料商品档案 `raw_material_products` 是新增的独立表，没有对应的历史 JSON 迁移来源；新建或编辑后直接通过
`/api/raw-material-products` 持久化到 SQLite。

旧版 `materials_db.json`、`material_records`、`remark_tags` 和 `/api/materials` 已于 2026-09-16 下线；
当前原材料业务只使用商品档案、入库单、原材料出库单、库存余额、库存流水和 `material_remark_tags`。

供应商、入库单、明细、库存余额和库存流水表由 `backend/utils/db.py` 在首次数据库连接时自动创建，
没有对应的历史 JSON 迁移来源。

打印模板原本保存在浏览器 localStorage。当前模板以 `print_templates` 表为准，旧模板可以通过
`POST /api/print-templates/migrate` 一次性迁移；C-Lodop 地址和打印机名称仍只保存在客户端。

---

## 权限说明

### 角色模型

系统不再使用固定的 `admin`、`employee` 枚举决定权限。除内置 `super_admin` 外，其余角色组均由管理员创建，通过权限编码、成员、后台访问、会话策略和数据范围组合能力。

### 触屏端权限

| 权限编码 | 中文名称 |
|---|---|
| `touch.operation_log.read` | 查看本人操作日志（已加入权限目录；当前尚未提供触屏端日志读取接口） |
| `touch.order.read` | 查看订单 |
| `touch.order.reopen` | 恢复订单 |
| `touch.order.copy` | 复制订单 |
| `touch.order.delete` | 删除订单 |
| `touch.order.complete` | 完成订单 |
| `touch.shipment.audit` | 审核发货 |
| `touch.receipt.read` | 查看回单 |
| `touch.receipt.upload` | 上传回单 |
| `touch.receipt.delete` | 删除回单 |
| `touch.material.read` | 查看出库 |
| `touch.material.audit` | 审核出库 |
| `touch.material.create` | 录入出库 |

### 后台页面访问权限（按业务模块归类）

页面访问权限放在对应的业务权限栏目中，不单独显示“后台路由”分类。销售订单页面访问项位于“销售订单操作”，
物流列表访问项位于“物流管理”；后续可在相同业务栏目中继续增加新增、编辑、删除等操作权限。

| 权限编码 | 权限栏目 | 控制范围 |
|---|---|---|
| `admin.route.dashboard` | 后台首页 | 后台首页 |
| `admin.route.products.list` | 商品管理 | 成品库存页访问及商品档案写操作 |
| `admin.route.products.materials` | 商品管理 | 原材料库存页访问及原材料档案写操作 |
| `admin.route.sales.orders` | 销售订单操作 | 销售订单页面及订单表单 |
| `admin.route.sales.logistics` | 物流管理 | 物流操作列表 |
| `admin.route.sales.returns` | 退货管理 | 退货订单及表单 |
| `admin.route.sales.customers` | 客户管理 | 客户列表 |
| `admin.route.purchase.orders` | 采购订单 | 采购订单列表 |
| `admin.route.purchase.suppliers` | 供应商管理 | 供应商列表 |
| `admin.route.purchase.inbound` | 采购入库 | 采购入库列表 |
| `admin.route.inventory.products` | 成品库存 | 成品库存 |
| `admin.route.inventory.materials` | 原材料库存 | 原材料库存 |
| `admin.route.inventory.material_outbounds` | 原材料出库 | 原材料出库列表 |
| `admin.route.inventory.stock_in` | 库存流水 | 产成品入库 |
| `admin.route.inventory.stock_out` | 库存流水 | 出库记录 |
| `admin.route.inventory.warehouse` | 仓库管理 | 仓库管理 |
| `admin.route.finance.receivables` | 应收管理 | 应收欠款和债务详情 |
| `admin.route.finance.payment_history` | 收款历史 | 收款历史 |
| `admin.route.finance.bank_accounts` | 银行账户 | 银行账户 |
| `admin.route.hr.reports` | 检测报告 | 检测报告 |
| `admin.route.system.stores` | 门店管理 | 门店管理 |
| `admin.route.system.settings` | 系统设置 | 系统设置 |
| `admin.route.system.roles` | 权限管理 | 角色组权限管理 |
| `admin.route.system.print_template` | 打印模板 | 打印模板管理 |
| `admin.route.system.operation_logs` | 操作日志 | 操作日志页面 |

这些权限控制菜单和前端路由访问，不自动代替业务接口的服务端权限校验。员工管理和部门管理分别使用独立的
`admin.employee.*`、`admin.department.*` 权限。升级时，旧的大类路由权限会一次性转换成对应的分支访问权限，
旧的大类授权项随后从权限目录移除。新增敏感接口时仍应使用
`require_super_admin`、`require_admin_access`、`require_admin_permission` 或 `require_permission`。

后台各业务的细粒度动作权限、共享数据白名单、附件/打印/导出授权及旧角色一次性迁移规则，见[全路由组件权限补齐](全路由组件权限补齐.md)。公司资料空菜单已从导航和默认落点中移除。

### 员工信息管理权限

| 权限编码 | 控制范围 |
|---|---|
| `admin.employee.read` | 查看员工列表及基础概览信息 |
| `admin.employee.detail` | 查看员工完整详情和导出员工信息 |
| `admin.employee.create` | 新增员工档案并按需开通账号 |
| `admin.employee.edit` | 编辑员工档案、账号状态、密码和头像 |
| `admin.employee.delete` | 删除员工档案、解绑账号和删除头像 |

### 部门管理权限

| 权限编码 | 控制范围 |
|---|---|
| `admin.department.read` | 查看部门列表、部门状态和员工数量 |
| `admin.department.create` | 新增部门配置 |
| `admin.department.edit` | 编辑部门名称、状态和排序 |
| `admin.department.delete` | 删除没有员工和下级部门的部门 |

### 销售订单操作权限

| 权限编码 | 控制按钮或操作 |
|---|---|
| `admin.sales.order.create` | 新建订单、复制为新订单及创建接口 |
| `admin.sales.order.edit` | 编辑订单及完整订单更新接口 |
| `admin.sales.order.delete` | 单个删除、批量删除及删除接口 |
| `admin.sales.order.print` | 打印订单 |
| `admin.sales.order.export` | 导出销售订单 |
| `admin.sales.order.complete` | 强制完成订单 |
| `admin.sales.order.reopen` | 撤销已完成 |
| `admin.sales.order.audit` | 审核销售订单 |
| `admin.sales.order.reverse_audit` | 反审核销售订单 |

这些权限只对启用了 `canAccessAdmin` 的后台账号生效。超级管理员自动拥有全部权限。升级时，已经拥有 `admin.route.sales.orders` 的非超级管理员角色会一次性继承全部销售订单操作权限，以保持原有操作能力，后续可在角色组管理中逐项移除。

### 采购订单操作权限

| 权限编码 | 控制按钮或操作 |
|---|---|
| `admin.purchase.order.create` | 新建采购申请 |
| `admin.purchase.order.edit` | 编辑草稿或待审核采购申请 |
| `admin.purchase.order.delete` | 删除草稿或待审核采购申请 |
| `admin.purchase.order.audit` | 补齐逐行供应商/单价并审核采购订单 |
| `admin.purchase.order.reverse_audit` | 反审核尚未发生入库的采购订单 |

采购订单列表入口另由 `admin.route.purchase.orders` 控制；采购入库列表入口使用
`admin.route.purchase.inbound`，入库过账和反审核使用库存入库审核权限
`admin.inventory.stock_inbound.audit`。页面入口权限不自动代替接口操作权限。

### 操作日志权限

| 权限编码 | 控制范围 |
|---|---|
| `admin.operation_log.read` | 读取、筛选和分页查看操作日志 |
| `admin.operation_log.clear` | 清空操作日志并保留清空审计记录 |

后台页面入口另由 `admin.route.system.operation_logs` 控制。日志接口不记录自身的 `GET` 查询请求。

---

## 附录

### 订单状态说明
- `pending` - 待处理
- `completed` - 已完成
- `shipped` - 已出库/已发货

订单业务状态 `status` 与审核状态 `audit_state` 相互独立。销售订单完成后可进入
物流流程，发货后状态为 `shipped`；财务审核成功后 `audit_state=1`，页面显示
“已过账”，但 `status` 仍保持 `shipped`。

### 门店状态说明
- `active` - 启用
- `inactive` - 停用

### 入库类型说明
- `raw-material` - 原材料采购入库
- `finished-product` - 成品生产完工入库

### 入库单状态说明
- `draft` - 待审核草稿，未改变库存
- `reviewed` - 已审核，已经写入库存余额和流水
- `posted` - 历史兼容的已审核状态
- `cancelled` - 已红冲/作废，可重新启用；再次删除时物理删除单据

### 供应商状态说明
- `active` - 启用，可用于原材料入库审核
- `inactive` - 停用，仅保留历史关联

### 备用金类型
- `deposit` - 充值
- `withdraw` - 提现

### 发货方式
- `0` - 物流
- `1` - 零担快运
- `2` - 快递
- `3` - 专车
- `4` - 其它

---

## 常见问题 (FAQ)

### 1. 数据库文件在哪里？
数据库文件位于项目根目录下的 `data/order_system.db`。Docker 部署时默认使用容器内的 `/app/data/order_system.db`。

### 2. 如何备份数据？
```bash
# 方法1: 直接复制数据库文件
copy data\order_system.db data\order_system_backup.db

# 方法2: 导出为 JSON（使用备份脚本）
cd backend
py tools\backup_json.py
```

### 3. 如何使用历史 JSON 备份？
当前运行版本以 SQLite 为准，不再提供切换回 JSON 读写模式的操作。历史 JSON 文件仅用于迁移或人工核对，
可以使用 `backend/tools/backup_json.py` 从当前 SQLite 导出一份新的 JSON 备份。

### 4. 并发支持如何？
SQLite 支持**多读一写**模式：
- ✅ 多个用户可以同时读取数据
- ✅ 一个用户写入时，其他用户可以继续读取
- ⚠️ 同时只能有一个用户执行写入操作

对于中小型团队（< 20人）完全够用。

### 5. 如何查看数据库内容？
推荐工具：
- **DB Browser for SQLite** (免费，图形界面)
- **SQLiteStudio** (免费，跨平台)
- **命令行**: `sqlite3 data/order_system.db`

### 6. API 响应速度变慢怎么办？
1. 检查数据库文件大小（正常 < 50MB）
2. 运行 `VACUUM` 清理碎片：
   ```bash
   sqlite3 data/order_system.db "VACUUM;"
   ```
3. 重建索引：
   ```bash
   sqlite3 data/order_system.db "REINDEX;"
   ```

### 7. 成品和原材料为什么使用不同接口？
两类商品使用相同的录入字段结构，但数据存储目标不同：

- 成品商品使用 `/api/products`，保存到 `products`
- 原材料商品使用 `/api/raw-material-products`，保存到 `raw_material_products`
- 公共组件 `ProductFormModal.vue` 会根据路由或 `mode` 自动选择对应接口

这样可以避免原材料档案和成品档案混在同一张表中，同时保留相同的前端录入体验。

---

## 历史更新明细

当前接口版本概览见文档开头的“版本历史”；本节保留早期版本的详细变更记录。

### v5.0.0 (2026-09-23)
- 新增操作日志列表、筛选、分页、详情和授权清空 API
- 自动记录账号安全、角色权限、员工部门及指定业务写操作；普通 GET 查询不记日志
- 销售订单操作对象使用单据编号，历史记录在订单仍存在时提供编号映射
- 新增操作日志页面访问、读取和清空权限，并补充 `operation_logs` 表及索引说明

### v4.7.0 (2026-09-20)
- 新增 WebRTC 局域网文件直传创建、查询、同意/拒绝和状态更新接口
- SSE 增加 `transfer-change`，Offer/Answer 只对传输参与者开放并在终态清空
- 前端增加在线直传/离线附件选择、接收确认、进度、取消、磁盘流式写入和内存降级下载

### v4.6.0 (2026-09-20)
- 新增 `/api/admin/realtime/events` SSE 长连接，推送留言、已读状态和审核通知变化信号
- 多个后台消息组件共享单个 `EventSource`，完整数据继续通过原有鉴权 HTTP 接口读取
- 增加 15 秒保活、3 秒自动重连提示、Session 失效事件和 60 秒前端降级查询

### v4.5.0 (2026-09-20)
- 新增一对一离线留言、会话列表、历史消息、未读数量和已读接口
- 新增最大 10MB 的服务器附件上传与会话参与者鉴权下载
- 新增用户级通知列表、未读统计和已读接口
- 销售订单、采购入库、原材料出库、收款单和退货单接入审核通知
- 新增留言权限与四类审核通知权限

### v4.1.0 (2026-09-19)
- 新增后台大类路由权限 `admin.route.*`，与 `canAccessAdmin` 分离
- 新增 7 天/365 天滑动会话、设备信息记录、会话撤销和历史删除接口
- 当前用户响应新增 `allStores`、`allWarehouses`、`storeIds` 和 `warehouseIds`
- 多角色权限、门店和仓库范围改为并集合并，超级管理员保持全范围
- 订单列表和详情在后端按授权门店过滤，单门店前端隐藏门店选择器
- 前端访问规则集中到 `accessControl.js`，后端数据范围集中到 `access_scope.py`
- 新增 `admin.sales.order.*` 权限分类，销售订单按钮、表单路由和写接口统一按操作权限校验

### v4.0.0 (2026-09-18)
- 新增首次超级管理员初始化，依据有效全权限账号是否存在决定入口是否开放
- 登录改为服务端 Session Cookie，停用客户端 `Username`、`Role` 身份请求头
- 密码改为安全哈希，旧用户表和明文用户备份不再保留
- 新增员工档案、账号、权限组、权限目录及其关联接口
- 触屏端订单、回单和原材料出库接口增加服务端权限校验

### v3.4.0 (2026-09-17)
- 新增 `print_templates` SQLite 数据表及业务类型、默认状态索引
- 新增打印模板列表、详情、创建、更新、删除和设为默认接口
- 新增旧 localStorage 模板批量迁移接口
- 补充模板字段、设计器 JSON 和客户端 C-Lodop 配置边界

### v3.1.0 (2026-09-16)
- 补充销售订单审核与反审核请求、响应、账务联动和错误状态码
- 审核人姓名解析逻辑已在 v4.0 改为读取服务端 Session
- 新增 `audit_state`、`audit_by`、`audit_date` 等字段说明
- 旧数据库启动时自动补齐审核字段，并兼容转换历史账号值

### v2.4.0 (2026-09-10)
- ✅ 新增收款历史列表、门店滑块、Excel 导出和收款单打印
- ✅ 新增收款单草稿、附件、修改、删除、审核与反审核接口
- ✅ 审核时自动核销客户应收，多收金额转为储值预收
- ✅ 反审核按原流水恢复客户应收和储值，并防止撤回已被使用的预收
- ✅ 应收欠款汇总联动收回欠款与优惠金额

### v2.5.0 (2026-09-11)
- ✅ 新增系统路径配置、服务器目录浏览和路径测试接口
- ✅ 人事检测报告扫描、上传、下载、移动和删除支持自定义服务器/NAS 路径
- ✅ 补充 Docker NAS 挂载与容器内路径使用说明

### v2.3.0 (2026-09-08)
- ✅ 新增供应商 CRUD 与 `suppliers` 数据表
- ✅ 新增原材料采购入库和成品生产完工入库接口
- ✅ 新增入库单头、入库明细、库存余额和库存流水数据表
- ✅ 支持草稿保存、事务过账、防止重复过账和未过账单据作废
- ✅ 成品过账同步旧版 `inventory` 表，原材料使用独立库存余额
- ✅ 两个库存页面接入公共 `StockInOrderModal.vue` 入库单弹窗

### v2.2.0 (2026-09-08)
- ✅ 新增原材料商品档案 CRUD 接口和 `raw_material_products` 独立数据表
- ✅ `ProductFormModal.vue` 支持成品和原材料两种录入模式
- ✅ `units` 增加 `unit_type` 分组，计量单位与包装数据分离
- ✅ 新增计量单位、包装分组查询接口
- ✅ 订单接口补充 `goods_packaging` 和 `logistics_service` 字段说明

### v2.1.0 (2026-09-07)
- ✅ 补充人事检测报告文件管理接口
- ✅ 补充文件上传、预览、分享、移动和文件夹管理说明
- ✅ 同步 `hr_reports` 数据表字段文档

### v2.0.0 (2026-09-06)
- ✅ 迁移至 SQLite 数据库
- ✅ 查询性能提升 10-100 倍
- ✅ 支持并发读写
- ✅ 添加数据库索引优化
- ✅ 保持 API 完全兼容

### v1.0.0 (2026-08-30)
- 初始版本
- 使用 JSON 文件存储

---

## 采购模块第一阶段新增接口（v5.11）

账务唯一来源为 `supplier_account_transactions`，不读取或写入 `suppliers.payable`。采购订单的 `estimatedAmount` 通常为折后金额加其它费用，短收结案后按已确认应付计算。`confirmedPayable` 和 `orderPayable` 为有效已审核入库应付，`allocatedAmount` 包括订单已付金额自动核销与后续付款核销，`unpaidAmount` 和 `currentPayable` 为未付应付。尚未确认入库应付时，未付金额按订单金额减 `paidAmount` 计算，付款状态根据已付金额计算。

履约字段包括 `progressBasis`（`quantity`/`lines`）、`fulfillmentProgress`（0-100）、`completedLineCount`、`totalLineCount`；明细返回实际 `receivedQty`、`overReceivedQty` 和封顶的 `fulfillmentProgress`。同单位按明细逐行封顶后汇总，跨单位按收齐行数计算。超收数量计入库存和应付，完成订单不能新增补充入库。

写接口使用登录 Session，并按门店/仓库数据范围校验。请求携带 `version` 时启用乐观锁，旧版本返回 `409`；审核、反审核、供应商归属、应付确认和期初支持 `Idempotency-Key` 请求头或请求体 `idempotencyKey`。同一键与相同请求可重放，键被用于不同请求返回 `409`。

### 历史已入库单补录采购信息

新独立入库单使用 `POST /api/purchase-orders/inbound/{id}/audit`，通过采购审核后才入库。

| 方法 | 地址 | 用途 | 权限 |
| --- | --- | --- | --- |
| `GET` | `/api/stock-inbounds/{id}/settlement` | 查询独立入库采购信息（包含无需结算单据） | `admin.purchase.inbound.settlement.read` |
| `POST` | `/api/stock-inbounds/{id}/assign-supplier` | 补录供应商、单价、税率和结算归属，不重复入库 | `admin.purchase.inbound.assign_supplier` |
| `POST` | `/api/stock-inbounds/{id}/confirm-payable` | 确认应付，不重复写库存 | `admin.purchase.inbound.confirm_payable` |

以下规则仅适用于历史已过账、尚待补充采购信息的独立入库单。`settlementType` 为 `pending_supplier` 时表示供应商结算，逐行必须有有效供应商和非负采购单价，零价须明确填写 `0`；`none` 表示无需结算，不要求供应商，清除供应商归属。变更结算类型时须提交全部明细。

```json
{
  "version": 2,
  "idempotencyKey": "unique-assignment-key",
  "settlementType": "pending_supplier",
  "settlementRemark": "采购确认",
  "items": [{"inboundItemId": 10, "supplierId": 3, "unitPrice": 12.5, "taxRate": 13}]
}
```

明细必须属于该单据，供应商须启用且属于对应门店或通用供应商。补价按已入库实收数量重新计算行税额及含税金额、单据合计，并更新原入库流水的成本；不新增库存流水、不改变库存数量、仓库、批次或实收数量。税率范围为 `0–100`，金额由后端十进制定点重算。全部明细供应商及单价补齐后，状态为 `supplier_assigned`；调用 `confirm-payable`（请求 `{ "version": 3, "idempotencyKey": "unique-confirm-key" }`）仅确认应付，不重复入库。响应为 `{ "success": true, "stockIn": ... }`。已确认应付的供应商、单价、税率、结算归属及备注不得直接改写；需先撤销开票/核销依赖并反审核入库。关联采购订单入库仍从订单明细取得采购信息，不进入独立进货采购审核。

### 应付汇总与内部对账

| 方法 | 地址 | 参数/请求字段 | 权限 |
| --- | --- | --- | --- |
| `GET` | `/api/suppliers/payables` | `storeId`、`keyword`、`asOf`、`aging`（`0-30/31-60/61-90/90+`） | `admin.route.finance.payables` |
| `GET` | `/api/suppliers/{id}/balance` | `storeId`、`asOf` | `admin.route.finance.payables` |
| `GET` | `/api/suppliers/{id}/debt-details` | `storeId`、`startDate`、`endDate`、`businessType`、`invoiceStatus`、`sortOrder`（`asc/desc`）、`page`、`pageSize`、`export=1` | `admin.finance.supplier_statement.read`；导出另需 `export` 权限 |
| `POST` | `/api/suppliers/{id}/initial-balances` | `storeId`、`businessDate`、`payableAmount`、`prepaymentAmount`、`creditAmount`、`remark` | `admin.finance.payable.initial` |
| `PUT` | `/api/supplier-payables/{id}/invoice` | `version`、`invoiceStatus`、`billedAmount`、`invoiceRemark` | `admin.purchase.invoice_status.edit` |

金额单位为元，数据库以整数分保存。余额分别返回 `payableBalance`、`prepaymentBalance`、`creditBalance`、`netSettlement`，其中 `netSettlement = payableBalance - prepaymentBalance - creditBalance`。欠款详情按 `closing.payable - closing.prepayment - closing.credit` 以分计算期末净结算额，仅用于金额公式展示，不新增接口字段或改变账务余额。期初按供应商/门店录入一次，有新账务流水后不得补录；首次成功返回 `201`，幂等重放返回 `200`。不自动继承旧主档余额。

应付汇总直接返回数组，不包裹 `items`；每项包含 `supplierId/supplierCode/supplierName/storeId`、联系人 `contactPerson/phone`、`confirmedPayable/allocatedAmount/returnedAmount` 和上述三类余额及净结算额。

对账响应包含 `supplier`、`opening`、`changes`、`closing`、`items`、`total`、`page` 和 `pageSize`。三类余额分别满足期初加期间变动等于期末；类型/开票筛选仅影响显示行，不改变会计等式。流水的 `lockedAt` 为正式对账锁定时间，未锁定为 `null`；锁定流水不能维护基础开票状态。反审核保留原流水并追加反向冲销流水，不覆盖历史金额。

`sortOrder` 缺省为 `asc`，保持旧调用顺序；共用对账页面传 `desc` 显示最近流水在前。服务端先按业务日期及流水 ID 正序计算逐行余额，再按请求方向排序并分页，因此倒序不会改变 `balances` 或期初/期末金额。非法排序值返回 `400`；`export=1` 返回整个筛选期间的流水，仍需 `admin.finance.supplier_statement.export` 权限。

基础开票状态为 `not_required/unbilled/partial/billed/difference`。无需开票/未开票金额必须为零，部分开票金额介于零与应付金额之间，已开票金额须等于应付，差异必须备注。不产生新应付，也不改变库存或银行余额；已有开票金额的入库不能直接反审核。

独立的采购费用归属接口已移除，采购申请的 `otherFees` 字段仍保留。升级前须备份数据库；后端首次数据库访问会删除旧 `purchase_expense_lines` 表及其记录、索引和对应权限关联，已过账的账务与库存流水保持不变。

第二阶段接口已实现，契约见下节。第三阶段接口见文末“采购模块第三阶段新增接口”。

## 采购模块第二阶段新增接口（v5.12）

金额单位为元，供应商账务、分配和银行流水使用整数分。付款状态为 `draft/audited/reversed/cancelled`，发票状态为 `draft/confirmed/reversed/cancelled`。草稿不影响应付、库存或银行；有过审核/确认历史的单据删除后保留为 `cancelled`，原流水及冲销记录不删除。

编辑、删除、审核、反审核、发票确认/撤销和余额核销必须携带当前 `version`；过期返回 `409`。新增、审核、撤销和余额核销支持 `Idempotency-Key` 请求头或 `idempotencyKey` 请求字段。同一键不同请求返回 `409`，重复审核不再次扣款。业务动作在一个 `BEGIN IMMEDIATE` 事务中重读余额并提交。所有接口校验登录权限和门店数据范围。

### 供应商付款

| 方法 | 地址 | 权限 |
| --- | --- | --- |
| `GET` | `/api/supplier-payments`、`/api/supplier-payments/{id}`、`/api/supplier-payments/next-number` | `admin.route.finance.supplier_payments` |
| `POST` | `/api/supplier-payments` | `admin.finance.supplier_payment.create` |
| `PUT` / `DELETE` | `/api/supplier-payments/{id}` | `admin.finance.supplier_payment.edit` / `delete` |
| `POST` | `/api/supplier-payments/{id}/audit` | `admin.finance.supplier_payment.audit` |
| `POST` | `/api/supplier-payments/{id}/reverse-audit` | `admin.finance.supplier_payment.reverse_audit` |

列表接受 `supplierId/storeId/status/startDate/endDate/keyword`，返回 `{items,total}`；日期按 `businessDate`。详情直接返回付款对象；写入响应为 `{success,payment}`，首次新增返回 `201`。单号按「单号规则设置」生成；取号接口接受 `date`，返回 `{documentNo}`。

付款草稿示例：

```json
{
  "supplierId": 3,
  "storeId": 1,
  "businessDate": "2026-10-06",
  "paymentDate": "2026-10-06",
  "bankAccountId": 2,
  "paymentMethod": "bank-transfer",
  "paymentAmount": 1200,
  "unbilledReason": "发票待供应商补寄",
  "invoiceOverride": false,
  "attachments": [],
  "remark": "",
  "idempotencyKey": "unique-payment-create"
}
```

付款单和客户收款单一致，审核入账时自动抵扣欠款，无需单独核销。新建/编辑无需传 `autoAllocate` 或 `allocations`；旧客户端即使传入这些字段，也不会控制入账分配。服务端始终按 `businessDate/id` 从早到晚匹配同供应商、同门店、业务日期不晚于付款日期且有效未锁定的应付，来源可用额扣除已核销和退货金额；`allocations` 作为服务端计算的抵扣明细返回，不能用空分配把普通付款变成预付款。

审核请求为 `{version,idempotencyKey}`。所有付款（包括旧草稿和反审核后的旧单）都在审核事务内按最新可用余额重新生成分配和 `advanceAmount`，保存草稿的分配仅为预览、不占额度、不改变账单或银行。付款必须大于零、银行账户须归属所选门店、各来源须属同一供应商/门店且未冲销/未锁定；业务日期不得早于来源应付。核销合计不能超过付款额或来源最新未付余额；没有可抵扣应付或付款超出欠款时，差额才成为 `advanceAmount`。应付 19000 元、付款 5000 元，审核后应付余额为 14000 元、预付款新增 0 元；付款 25000 元则抵扣 19000 元并新增预付款 6000 元。

审核一次性扣减银行余额、写 `bank_account_transactions`、写供应商 `PAYMENT/ADVANCE_PAYMENT` 流水并更新来源 `allocatedAmount`。余额不足返回 `409`，整个事务回滚。列表和详情包含 `paymentAmount/allocatedAmount/advanceAmount/allocations/bankTransactions/lockedAt` 和制单、审核、撤销时间/操作人；`lockedAt` 为正式对账锁定时间，未锁定为 `null`。银行流水包含 `change/balanceAfter/reversalOfId`。付款单实体始终保留，欠款详情中的 `PAYMENT` 显示为“供应商付款单”，应付变动为实际抵扣的负金额，累计余额同步减少；`ADVANCE_PAYMENT` 仅表示超出可抵扣欠款的预付款部分。

反审核追加冲销流水并恢复核销及银行余额；新增预付款已被使用时必须先撤销后续余额核销。付款或来源被锁定时不能反审核。有审核历史的付款单供应商、门店不能改写，银行账户不可删除、不可换门店/账号或直接改余额。不新增 `auto_allocate` 列，已存在的旧列不再使用；不追溯重记已审核账务。历史空分配付款如需抵扣欠款，应在符合反审核条件时反审核原单并重新审核，无需编辑核销方式；未开票来源的原因与豁免校验继续有效，不能通过再次新增付款重复扣款。

### 来源选择与独立余额核销

| 方法 | 地址 | 用途 |
| --- | --- | --- |
| `GET` | `/api/supplier-finance/options` | 授权门店、启用供应商、银行账户、见票付款规则 |
| `GET` | `/api/suppliers/{id}/{kind}/allocatable` | `kind` 为 `payables/prepayments/credits/invoice-payables`，可传 `storeId/asOf` |
| `POST` | `/api/suppliers/{id}/prepayments/{transactionId}/allocate` | 预付款核销 |
| `POST` | `/api/suppliers/{id}/credits/{transactionId}/allocate` | 贷项核销 |
| `GET` | `/api/supplier-balance-allocations` | 按 `supplierId/storeId` 查核销记录及来源分配 |
| `POST` | `/api/supplier-balance-allocations/{id}/reverse` | 撤销核销，恢复应付和对应余额 |

来源选择/选项需付款、发票或应付菜单权限之一。来源响应为 `{items,balance}`，每项包含账务流水摘要、`version` 和 `availableAmount`，按业务日期和流水 ID 升序返回，已锁定/已冲销来源不提供分配。`asOf` 为可选 `YYYY-MM-DD`，过滤晚于该日的来源，按该日退货金额计算应付可分配额，`balance` 返回该日余额；来源已核销额度仍以当前有效分配为准，避免回填付款重复核销。付款录入传付款业务日期，使预览与审核一致。期初应付可付款核销，不可登记采购发票。

余额写入和历史查看需 `admin.route.finance.payables`；使用或撤销预付款另需 `admin.finance.supplier_prepayment.allocate`，贷项另需 `admin.finance.supplier_credit.allocate`。请求为 `{version,businessDate,allocations:[{payableTransactionId,amount}],unbilledReason,invoiceOverride,remark,idempotencyKey}`；`version` 对应余额来源。业务日期不得早于余额/应付来源。核销总额不得超过来源可用余额，预付款与贷项分别计算。余额核销不改变银行余额。

余额核销返回 `{success,allocation}`，首次成功为 `201`；历史返回 `{items}`，每项包括 `documentNo/sourceTransactionId/sourceDocumentNo/kind/businessDate/status/version/createdBy/auditedAt/reversedAt/unbilledReason/invoiceOverride/allocations`。

应付汇总的 `asOf` 按账务业务日期计算历史余额、已核销和账龄，不使用今天的来源累计核销值；开票金额/状态展示当前登记结果，不作为历史发票快照。采购订单/入库应付汇总只统计有效入库原始应付，不把付款流水重复计作采购金额。

### 无票付款规则

`GET /api/supplier-finance/rules` 需付款菜单权限，返回 `{paymentRequireInvoice}`。`PUT` 同地址另需 `admin.finance.supplier_payment.rules`，请求开关必须为布尔值，默认 `false`。

无论开关是否开启，涉及未开票、部分开票或差异来源的实际付款/余额核销均须填写 `unbilledReason`。开关开启后只允许 `billed/not_required` 来源，除非草稿明确 `invoiceOverride:true` 且本次审核人具备 `admin.finance.supplier_payment.invoice_override`。纯新增预付款没有应付来源，不受开票来源限制。

### 采购发票登记

| 方法 | 地址 | 权限 |
| --- | --- | --- |
| `GET` | `/api/purchase-invoices`、`/api/purchase-invoices/{id}` | `admin.route.purchase.invoices` |
| `GET` | `/api/purchase-invoices/context`、`/api/purchase-invoices/sources` | `admin.route.purchase.invoices` |
| `POST` | `/api/purchase-invoices` | `admin.purchase.invoice.create` |
| `PUT` / `DELETE` | `/api/purchase-invoices/{id}` | `admin.purchase.invoice.edit` / `delete` |
| `POST` | `/api/purchase-invoices/{id}/confirm` | `admin.purchase.invoice.confirm` |
| `POST` | `/api/purchase-invoices/{id}/reverse-confirm` | `admin.purchase.invoice.reverse_confirm` |

页面入口为“采购 / 采购订单 / 详情 / 发票记录”，不再提供独立发票登记页面；表单直接内嵌在详情页签中。读权限继续使用 `admin.route.purchase.invoices`，中文名称为“查看采购订单发票”，进入页面还需 `admin.route.purchase.orders`。旧 `/admin/purchase/invoices?documentId=发票ID` 会跳转至关联单据。

单据详情底部的“登记发票”直接打开上述新建表单。前端按分比较 `billedAmount` 与 `max(totalTaxIncludedAmount, confirmedPayable)`；达到或超过正数含税金额时，底部及发票记录工具栏改为“撤销发票”，不使用未税 `totalAmount` 判断开满。撤销通过公共 `CustomModal.vue` 确认，多张已确认且未锁定的关联发票须选择一张；跨单据发票提示其全部分配都会撤销。提交仍使用既有 `/api/purchase-invoices/{id}/reverse-confirm` 的版本及幂等键，成功后刷新本单开票汇总，无新增接口或数据库字段；基础开票记录不通过此按钮撤销。

列表支持 `supplierId/storeId/status/invoiceNo/startDate/endDate/keyword/hasDifference=true或false`，另外可传 `purchaseOrderId`（普通采购订单）或 `inboundId`（直接入库单），两者互斥且必须为正整数。系统校验来源存在及门店范围，通过订单明细分配或实际应付分配筛选关联发票，不会重复返回跨批次或跨订单发票。跨订单发票仍返回完整金额与全部分配明细，客户端按来源计算本单分配金额；返回 `{items,total}`。详情直接返回发票对象，写入返回 `{success,invoice}`。分配项包含 `purchaseOrderId/purchaseOrderItemId/sourceType/sourceId` 来源标识；订单明细分配还返回 `matchedAmount/pendingInboundAmount`（已匹配实际应付/尚待入库金额），发票返回 `lockedAt` 和已确认的 `pendingInboundAmount` 合计。发票号码在同一供应商下唯一，供应商和门店保存后不可更改。

`GET /api/purchase-invoices/context` 必须传上述一种来源筛选。返回 `{storeId,storeName,suppliers:[{id,supplierName,availableAmount}],availableAmount}`。普通订单状态为 `approved/partial/completed` 时按供应商汇总订单明细剩余开票额度，尚未入库也允许登记；直接入库单仍只汇总有效、已入账的实际采购入库应付。已锁定应付的未开票部分不提供额度。供应商选项支持一单多供应商，不暴露银行账户信息。

`GET /api/purchase-invoices/sources?storeId=门店ID&supplierId=供应商ID` 返回 `{items}`，包含所选门店/供应商的已审核订单明细，以及独立入库/历史无订单明细的有效未锁定应付。订单来源为 `sourceType:"purchase_order"`，使用 `purchaseOrderItemId` 识别，含 `purchaseOrderId/documentNo/productName/businessDate/payableAmount/availableAmount/invoiceStatus`；`payableAmount` 在订单来源表示明细来源含税金额，不表示已经生成应付。编辑可传 `invoiceId`，保留该发票原有的入库应付来源，兼容既有草稿。录入默认展示本单来源，可切换合并同门店同供应商的其他来源；保存必须保留当前单据的正数分配，此约束由内嵌录入界面执行。

来源项增加 `suggestedAllocation:{quantity,amountExcludingTax,taxAmount,amountIncludingTax}`，无剩余额度时为 `null`。金额以当前可开票额度和已保存的来源税额比例计算；完整覆盖且已确认税额可核对时，允许 1 分内尾差调整，使累计税额与来源一致。首次数量取审核采购数量或实际入库数量，部分开票扣除已确认数量；历史金额未记录数量或基础开票缺少数量时返回 `"0"`，不推测历史数量。锁定应付未开票部分不参与默认金额，数量最多保留四位小数。建议值只用于新建内嵌发票时自动填当前单据，切换供应商重新填充；手动刷新、编辑已有发票或展示其他单据时不覆盖已有输入，不自动写入数据库。

```json
{
  "supplierId": 3,
  "storeId": 1,
  "invoiceNo": "INV-20261006",
  "invoiceDate": "2026-10-06",
  "businessDate": "2026-10-06",
  "invoiceType": "vat-special",
  "amountExcludingTax": 1000,
  "taxAmount": 100,
  "amountIncludingTax": 1100,
  "hasDifference": false,
  "differenceReason": "",
  "attachments": [],
  "remark": "",
  "idempotencyKey": "unique-invoice-create",
  "allocations": [{"payableTransactionId": 15, "quantity": 10, "amountExcludingTax": 1000, "taxAmount": 100}]
}
```

提前开票将示例中的分配项替换为 `{"sourceType":"purchase_order","purchaseOrderItemId":订单明细ID,"quantity":10,"amountExcludingTax":1000,"taxAmount":100}`，无需 `payableTransactionId`，两种来源不能在同一分配项同时指定。订单必须已经审核、明细供应商及单价已补齐，且供应商和门店与发票一致；未审核订单不能开票。原有 `payableTransactionId` 写入方式继续可用。

支持一票多来源、多票部分覆盖。总额/税额/未税额均须等于明细合计。订单明细额度取订单含税金额与有效实际入库金额的较大值，扣除已锁定应付的未开票部分；累计订单发票、实际应付直接分配及基础已开票金额共同占用该额度，不重复计算已自动匹配的部分。单个实际应付仍不能超过自身金额，超额返回 `409`。草稿不占用额度，确认时事务内重新校验。含税额为未税额加税额；税额与来源比例快照偏差超过 1 分，或填写数量超出来源数量/完整开票时累计数量不一致，标记 `hasDifference` 并要求原因。订单来源按审核采购数量校验，实际应付来源按实收数量校验。数量为 0 表示不登记数量，仍按金额控制分配。

确认/撤销请求为 `{version,idempotencyKey}`。入库前确认仅记录订单发票；已有实际应付时自动匹配其未开票部分，后续关联入库过账后继续逐批匹配。匹配按发票日期和应付业务日期顺序进行，累计税额按分摊舍入，完整匹配后合计保持不变；不改变发票总额或重复新增分配金额。确认不新增应付、不改变库存、履约或银行。订单响应 `billedAmount/invoiceStatus` 包含已确认订单发票，`advanceBilledAmount` 为其中尚未匹配入库的金额，`confirmedPayable` 仍只统计实际入库应付。

撤销移除该订单发票的实际应付匹配，恢复其它有效发票和基础开票状态；释放的实际应付可重新匹配其他已确认待入库发票。已发生付款保持不变，已锁定发票或匹配应付不可撤销。有未作废订单发票时须先撤销确认并删除发票才能反审核订单；有历史发票记录的订单禁止物理删除，作废发票保留原订单明细快照。

第一阶段基础开票登记作为 `manual_billed_cents/manual_invoice_status` 保留；已有有效正式发票分配的来源返回 `invoiceManaged:true`，基础状态接口不能覆盖，必须通过正式发票处理。全部正式发票撤销后基础值恢复。

### 私有财务附件

`POST /api/supplier-finance/attachments` 使用 multipart 字段 `storeId/attachment`，可选字段 `purpose=payment|invoice`，缺省为 `invoice`；需对应付款或发票新增/编辑权限。付款用途文件存入路径配置 `paymentAttachmentPath`，默认 `uploads/supplier-payments/`；发票用途沿用采购财务附件目录。支持 PDF/JPG/PNG/WEBP，单文件最多 10MB、单据最多 10 个附件，校验扩展名、MIME 和文件头。返回 `{name,url}`，单据 `attachments` 使用该对象数组。文件记录保存实际目录，修改付款附件路径不改变已上传文件的下载位置。

`GET /api/supplier-finance/attachments/{token}` 需付款/发票/应付菜单权限之一并校验附件门店，强制下载且私有禁止缓存；不可经 `/uploads/supplier-finance/...` 公共路径访问。单据保存会验证附件确为已上传且属于当前门店。

### 数据结构与部署

新增 `supplier_payments/supplier_payment_allocations/supplier_balance_allocations/supplier_settlement_allocations/bank_account_transactions/purchase_invoices/purchase_invoice_allocations/purchase_invoice_events/supplier_finance_attachments`，由现有数据库初始化自动创建。部署前备份数据库和 `uploads/`，重启后端后首次访问完成结构升级；不导入旧应付/历史付款，也不回填历史已审核入库。

提前开票新增 `purchase_invoice_order_allocations`（发票关联订单明细及金额快照）和 `purchase_invoice_order_matches`（实际入库应付匹配记录），首次数据库访问自动创建。原 `purchase_invoice_allocations` 的实际应付分配保持不变，不迁移或改写已有发票。

普通角色需显式授予新增中文权限分类“供应商付款”“采购订单发票”“采购退货”“供应商退款”和“供应商正式对账”；发票录入还需采购订单页面权限，余额核销还需应付页面权限。验证使用临时或内存数据库，不在业务库中创建测试单据。

## 采购模块第三阶段新增接口（v5.13）

金额单位为元，库存数量沿用入库明细精度，供应商账务和银行流水使用整数分。采购退货与销售退货是两套独立业务：采购退货只处理采购入库批次、供应商账务和供应商贷项，销售退货继续使用 `/api/returns`，不共用单据表、库存规则或权限。

第三阶段的新增写接口均校验登录身份、权限、门店/仓库数据范围、当前 `version` 和业务期间。创建、审核、反审核、退款和对账确认支持 `Idempotency-Key` 请求头或 `idempotencyKey` 请求字段；业务动作在 `BEGIN IMMEDIATE` 事务中完成，重复提交不重复扣库存、账务或银行余额。

### 采购退货

| 方法 | 地址 | 权限 |
| --- | --- | --- |
| `GET` | `/api/purchase-returns/options` | `admin.route.purchase.returns` |
| `GET` | `/api/suppliers/{id}/purchase-return-sources?storeId=...` | `admin.route.purchase.returns` |
| `GET` / `POST` | `/api/purchase-returns` | 查询：`admin.route.purchase.returns`；新增：`admin.purchase.return.create` |
| `GET` | `/api/purchase-returns/{id}` | `admin.route.purchase.returns` |
| `PUT` / `DELETE` | `/api/purchase-returns/{id}` | `admin.purchase.return.edit` / `admin.purchase.return.delete` |
| `POST` | `/api/purchase-returns/{id}/audit` | `admin.purchase.return.audit` |
| `POST` | `/api/purchase-returns/{id}/reverse-audit` | `admin.purchase.return.reverse_audit` |

列表支持 `supplierId/storeId/status/startDate/endDate/keyword`，返回 `{items,total}`。来源接口只返回已审核、已确认供应商应付的原材料入库明细，并附带原入库单号、批次、货位、原入库单价、已退数量和可退数量。采购退货单号按 `THYYYYMMDDNNN` 生成。

来源明细同时返回 `warehouseName` 和 `specification`。采购退货列表、详情以及保存/审核响应中的明细同样返回 `warehouseName`、`specification`，用于公共录入表单展示仓库和规格；已审核或锁期单据的查看不需要调用可退批次接口。

新增或修改请求示例：

```json
{
  "supplierId": 3,
  "storeId": 1,
  "businessDate": "2026-10-07",
  "remark": "供应商确认退货",
  "idempotencyKey": "unique-purchase-return-create",
  "items": [
    {
      "inboundItemId": 101,
      "quantity": 10,
      "returnAmount": 120,
      "differenceReason": "供应商确认金额高于原库存成本"
    }
  ]
}
```

退货数量不能超过原入库批次剩余可退数量和当前库存；退货日期不能早于来源应付日期。库存按原入库价格快照扣减，供应商应付按 `returnAmount` 优先冲减该来源尚未核销的应付，超出部分进入供应商贷项；库存原始成本与供应商确认退货金额不一致时，必须填写 `differenceReason`，并记录独立的退货价格调整流水。退货不回减采购订单累计入库数量，也不改变采购订单履约状态。

退货审核返回 `{success,purchaseReturn}`，审核后生成采购退货出库流水和供应商账务流水；反审核追加冲销账务流水、恢复原批次库存并返回 `reversed`。已正式对账锁定的来源、期间或单据不能审核/反审核。已有审核历史的退货删除请求不应替代反审核流程。

### 供应商退款

| 方法 | 地址 | 权限 |
| --- | --- | --- |
| `GET` | `/api/supplier-refunds/options` | `admin.route.finance.supplier_refunds` |
| `GET` | `/api/suppliers/{id}/supplier-refund-credits?storeId=...` | `admin.route.finance.supplier_refunds` |
| `GET` | `/api/supplier-refunds`、`/api/supplier-refunds/{id}`、`/api/supplier-refunds/next-number` | `admin.route.finance.supplier_refunds` |
| `POST` | `/api/supplier-refunds` | `admin.finance.supplier_refund.create` |
| `PUT` / `DELETE` | `/api/supplier-refunds/{id}` | `admin.finance.supplier_refund.edit` / `admin.finance.supplier_refund.delete` |
| `POST` | `/api/supplier-refunds/{id}/audit` | `admin.finance.supplier_refund.audit` |
| `POST` | `/api/supplier-refunds/{id}/reverse-audit` | `admin.finance.supplier_refund.reverse_audit` |

退款单只能分配采购退货产生的有效贷项，不能关联普通应付、预付款或销售退货。请求包含 `supplierId/storeId/bankAccountId/businessDate/refundDate/refundAmount/allocations/remark`，其中 `allocations` 为 `{creditTransactionId,amount}` 数组，分配合计必须等于 `refundAmount`。业务日期和退款日期不能早于贷项日期；银行账户必须属于所选门店；单号按 `TKYYYYMMDDNNN` 生成。

`GET /api/supplier-refunds/options` 返回 `{stores,suppliers,bankAccounts}`。`bankAccounts` 每项统一为 `{id,storeId,accountName,bankName,balance}`，与付款选项使用相同命名，前端按 `storeId` 过滤门店账户，不再读取数据库的 `store_id/account_name` 字段。

退款审核增加银行账户余额、写入 `bank_account_transactions` 的供应商退款入账流水，并以贷项核销流水减少可用贷项。反审核追加银行冲销流水和贷项恢复流水，恢复银行余额与贷项可用额。已使用或已锁定贷项、银行余额不足以执行反审核、以及已确认对账期间内的退款操作均返回 `409`。

### 供应商正式对账

| 方法 | 地址 | 权限 |
| --- | --- | --- |
| `GET` | `/api/supplier-reconciliations/options` | `admin.route.finance.supplier_reconciliations` |
| `GET` / `POST` | `/api/supplier-reconciliations` | 查询：`admin.route.finance.supplier_reconciliations`；新建：`admin.finance.supplier_reconciliation.create` |
| `GET` | `/api/supplier-reconciliations/{id}` | `admin.route.finance.supplier_reconciliations` |
| `POST` | `/api/supplier-reconciliations/{id}/refresh` | `admin.finance.supplier_reconciliation.create` |
| `POST` | `/api/supplier-reconciliations/{id}/confirm` | `admin.finance.supplier_reconciliation.confirm` |
| `POST` | `/api/supplier-reconciliations/{id}/cancel` | `admin.finance.supplier_reconciliation.cancel` |

列表支持 `supplierId/storeId/status/periodStart/periodEnd/keyword`，返回 `{items,total}`。新建请求包含 `supplierId/storeId/periodStart/periodEnd/idempotencyKey`，期间不能与同一供应商/门店已有草稿或已确认对账重叠；系统生成 `DZYYYYMMDDNNN` 单号和不可直接覆盖的账务快照。快照包括 `opening`、`changes`、`closing`、`items`，并分别保存应付、预付款和贷项。

确认请求示例：

```json
{
  "version": 2,
  "idempotencyKey": "unique-reconciliation-confirm",
  "supplierBalances": {
    "payableBalance": 1200,
    "prepaymentBalance": 0,
    "creditBalance": 70
  },
  "supplierContact": "供应商联系人",
  "confirmationNote": "电话确认无异议",
  "differenceReason": ""
}
```

确认前服务端会重新生成快照并与草稿快照比较；期间账务发生变化时返回 `409`，必须先调用 `refresh` 并使用新 `version`。供应商确认余额与系统快照不一致时必须填写 `differenceReason`。确认成功后记录确认人、确认时间、确认备注，并锁定该供应商/门店截至 `periodEnd` 的账务流水、采购入库应付、付款、发票、采购退货和退款单；锁定期间内的新写入、修改、审核、反审核或开票变更均被拒绝。取消仅允许未确认草稿，正式确认不可直接取消。

第三阶段新增表由现有数据库初始化自动创建，包括 `purchase_returns/purchase_return_items/purchase_return_stock_events/supplier_refunds/supplier_refund_allocations/supplier_reconciliations`。部署前备份数据库和 `uploads/`；专项测试使用临时数据库，不读取或修改现有业务数据库。

## 21. 公司资质自定义文件与二维码分享

### 21.1 模块结构与访问边界

后端实现为 `backend/routes/hr_qualifications.py`，接口前缀 `/api/hr/qualifications`。模块保存的是结构化内容，独立于第 10 章的检测报告上传、PDF 浏览及文件分享接口。

“文件夹”为目录，“文件”为目录内可通过网页浏览的一条内容记录。新建文件默认属于当前打开的目录，前端不显示所属文件夹下拉框；后端仍要求 `folderId`，不能仅依赖前端路由推断归属。文件名称、字段标题和字段内容均可自定义，不限制为固定的证书字段，也不上传实体文档文件。

| 入口 | 权限与用途 |
| --- | --- |
| `/admin/hr/qualifications` | 后台目录列表；通过查询参数 `folderId` 打开目录 |
| `/admin/hr/qualifications/create?folderId={id}` | 在当前目录新建文件 |
| `/admin/hr/qualifications/{id}`、`/admin/hr/qualifications/{id}/edit` | 后台文件预览、编辑；预览页提供分享二维码入口 |
| `/share/qualifications/{token}` | 独立游客页面，仅显示分享文件的名称和字段，无后台顶栏、侧栏、目录和编辑入口 |

除 `GET /share/{token}` 外，本章所有 API 均使用 `require_admin_permission("admin.route.hr.qualifications")`，要求有效登录、后台访问资格及“公司资质”权限。目前查看、新增、编辑和分享管理共用此权限，未拆分独立的操作权限。前端仅对明确的游客路由跳过登录恢复，未登录用户改为访问后台业务地址时仍须登录；服务端业务接口继续独立鉴权。

### 21.2 目录查询与新建

| 方法 | 完整地址 | 说明 |
| --- | --- | --- |
| `GET` | `/api/hr/qualifications/folders` | 返回目录数组，按名称不区分大小写排序，同名时按 ID 排序 |
| `POST` | `/api/hr/qualifications/folders` | 新建目录，成功返回 `201` |

新建请求：

```json
{
  "name": "体系认证"
}
```

`name` 为必填字符串，去除首尾空白后长度为 1～100 个字符。名称按不区分大小写唯一；重复返回 `409`，无效请求返回 `400`。

新建成功响应：

```json
{
  "success": true,
  "message": "文件夹已创建",
  "data": {
    "id": 1,
    "name": "体系认证",
    "fileCount": 0,
    "createdAt": "2026-10-28 10:00:00",
    "updatedAt": "2026-10-28 10:00:00"
  }
}
```

查询响应为 `{ "success": true, "data": [...] }`，数组元素与上述 `data` 结构一致，`fileCount` 为该目录内文件数。当前仅提供目录查询和新建接口，不提供目录修改、删除或多级子目录接口。

### 21.3 自定义文件查询、新建与编辑

| 方法 | 完整地址 | 说明 |
| --- | --- | --- |
| `GET` | `/api/hr/qualifications?folder_id={id}` | 查询目录内文件，返回数组；省略 `folder_id` 时查询全部文件 |
| `GET` | `/api/hr/qualifications/{id}` | 读取一个文件 |
| `POST` | `/api/hr/qualifications` | 新建文件，成功返回 `201` |
| `PUT` | `/api/hr/qualifications/{id}` | 完整更新所属目录、文件名称和字段数组，成功返回 `200` |

新建与编辑使用相同请求体，编辑时也必须提交完整的 `folderId/title/fields`，不是局部补丁：

```json
{
  "folderId": 1,
  "title": "环境管理体系认证",
  "fields": [
    { "label": "证书编号", "value": "CERT-2026-001" },
    { "label": "中文名称", "value": "示例复合材料有限公司" },
    { "label": "认证依据", "value": "GB/T24001-2016/ISO14001:2015" },
    { "label": "认证范围", "value": "复合材料的销售及相关环境管理活动" },
    { "label": "发证日期", "value": "2026年10月28日" },
    { "label": "有效日期", "value": "2029年10月27日" },
    { "label": "证书状态", "value": "有效" }
  ]
}
```

示例仅展示可选的证书内容，不是固定数据库字段集合。可将标题改成其他业务名称，也可新增或删除字段。

| 字段 | 类型 | 校验及含义 |
| --- | --- | --- |
| `folderId` | 正整数或可解析为正整数的字符串 | 必填，必须对应已有目录；前端从当前目录携带 |
| `title` | string | 必填，去除首尾空白后 1～200 个字符 |
| `fields` | array | 必填，1～50 个对象，按数组顺序存储及显示 |
| `fields[].label` | string | 必填，去除首尾空白后 1～100 个字符，即输入框前的自定义标题 |
| `fields[].value` | string | 必填，去除首尾空白后 1～5000 个字符，即对应内容 |

日期、认证依据和证书状态都是自定义文本，不额外校验日期格式或自动计算证书是否有效；证书“有效日期/状态”也不会改变分享开关。

后台单文件响应结构：

```json
{
  "success": true,
  "data": {
    "id": 1,
    "folderId": 1,
    "folderName": "体系认证",
    "title": "环境管理体系认证",
    "fields": [
      { "label": "证书编号", "value": "CERT-2026-001" },
      { "label": "中文名称", "value": "示例复合材料有限公司" }
    ],
    "createdAt": "2026-10-28 10:00:00",
    "updatedAt": "2026-10-28 10:00:00"
  }
}
```

以上响应为字段结构示例。新增/编辑响应还包含 `message`，分别为“公司资质已创建”“公司资质已更新”；文件列表的 `data` 为同结构数组，按文件 ID 倒序，无分页。后台文件响应不包含分享标识，分享状态通过下一节的专用接口读取。当前没有文件删除接口。

### 21.4 分享设置与开关

| 方法 | 完整地址 | 说明 |
| --- | --- | --- |
| `GET` | `/api/hr/qualifications/{id}/share` | 后台读取该文件分享状态和相对路径 |
| `PUT` | `/api/hr/qualifications/{id}/share` | 后台更新游客访问开关 |

更新请求：

```json
{
  "enabled": true
}
```

`enabled` 必须为 JSON 布尔值；字符串 `"true"`、数字 `1`、缺少字段或无效 JSON 均返回 `400`。关闭时提交 `{ "enabled": false }`。

首次尚未开启的文件：

```json
{
  "success": true,
  "data": {
    "enabled": false,
    "path": null
  }
}
```

开启成功或读取已开启文件：

```json
{
  "success": true,
  "data": {
    "enabled": true,
    "path": "/share/qualifications/<token>"
  }
}
```

示例中的 `<token>` 是占位符。首次开启使用 `secrets.token_urlsafe(32)` 生成 43 位随机 URL 安全标识，数据库对 `share_token` 建唯一索引；前端将 `path` 与 `window.location.origin` 拼接为完整外部链接，并在浏览器本地生成、展示及下载 PNG 二维码。

分享规则：

- 新建文件默认关闭；升级新增分享字段时，原文件也默认关闭。
- 关闭后保留已生成的 `path/token`，但游客接口每次都检查 `share_enabled`，不会因知道旧链接而继续返回内容。
- 重新开启沿用原链接，已印刷的产品二维码可继续使用。编辑文件不会轮换标识，链接在下次读取时展示最新内容。
- 当前没有分享自动到期或轮换标识接口。拿到链接的人都能在开启期间读取此文件，应按需选择对外公开的字段。

### 21.5 游客只读接口与页面失效

**API**：`GET /api/hr/qualifications/share/{token}`，无须登录，不需要 Cookie。

**浏览地址**：`/share/qualifications/{token}`，二维码应编码此页面地址，而不是管理页或 API 地址。

成功返回 `200`，且只包含文件名称与字段：

```json
{
  "success": true,
  "data": {
    "title": "环境管理体系认证",
    "fields": [
      { "label": "证书编号", "value": "CERT-2026-001" },
      { "label": "中文名称", "value": "示例复合材料有限公司" }
    ]
  }
}
```

不返回文件 ID、目录 ID/名称、创建人、时间或其他文件内容，也没有公开目录、查询列表或修改接口。无效格式、未知标识和已关闭分享统一返回 `404`：

```json
{
  "success": false,
  "message": "分享已关闭或链接无效"
}
```

公开数据接口及分享设置接口均设置：

```http
Cache-Control: no-store, private, max-age=0
Pragma: no-cache
Referrer-Policy: no-referrer
X-Robots-Tag: noindex, nofollow, noarchive
```

Flask 提供的分享页面外壳同样设置禁止缓存、来源和搜索索引的响应头；页面外壳返回 `200` 不代表分享有效，实际内容取决于上述数据接口。游客组件使用独立 `fetch`，设置 `credentials: 'omit'`、`cache: 'no-store'`、`referrerPolicy: 'no-referrer'`，不调用后台目录接口。

页面可见时每 30 秒复核一次，切回标签页或恢复页面时也会复核。关闭开关后，后续数据请求立即返回 `404`，已经打开的页面在下一次检查发现失效时清空内容并提示。此机制不能撤回客户已保存的截图或数据，不应描述为远程删除。

### 21.6 错误码

| HTTP 状态码 | 场景 |
| --- | --- |
| `400` | 目录名、文件归属、文件名称或字段格式/长度无效；新建/编辑指向不存在的目录；分享开关不是布尔值 |
| `401` | 受保护接口没有有效登录会话 |
| `403` | 已登录但缺少后台访问资格或公司资质权限 |
| `404` | 文件不存在、按目录查询时目录不存在；公开接口的链接无效或已关闭 |
| `409` | 目录名重复，或新建/编辑时目录关系发生完整性冲突 |

业务校验错误返回 `{ "success": false, "message": "具体提示" }`；认证错误沿用通用鉴权响应。

### 21.7 数据库存储、升级与部署

| 表 | 主要字段 |
| --- | --- |
| `hr_qualification_folders` | `id/name/created_by/created_at/updated_at`；目录名不区分大小写唯一 |
| `hr_company_qualifications` | `id/folder_id/title/fields_json/created_by/created_at/updated_at/share_enabled/share_token` |

`folder_id` 关联目录表，`fields_json` 存储有序 `{label,value}` 数组；`share_enabled` 为默认 `0` 的 `0/1` 字段，`share_token` 可空且有唯一索引。两张表随 `data/order_system.db` 备份，二维码图片本身不另行保存。

结构由 `backend/utils/db.py` 在重启后端后的首次数据库访问时自动创建或升级。固定证书字段的旧表自动转换为自定义字段数组，保留文件 ID、目录归属、创建人及创建/更新时间；缺失的旧目录按原目录名建立，空目录名归入“未分类”。旧文件名称从原证书编号沿用，可在编辑页修改；历史分享字段尚未存在时默认补为关闭，不会自动公开旧数据。升级前应备份主数据库；恢复旧备份后需检查其中的分享开关。

面向客户使用时，须先部署客户可达的系统域名，建议 HTTPS，再通过该地址打开后台生成二维码。`localhost` 或仅公司内网可达的地址不会因为开启分享而变为外网可达，变更域名/端口后须重新生成二维码图片。反向代理需要支持分享页面的直接打开/刷新，以及 `/api/hr/qualifications/share/{token}` 的转发，不应缓存其响应或将整个后台/API 放开匿名访问。若代理另设统一登录，仅按需放行分享页面、所需静态资源和对应只读接口。

前端发布需将构建结果同步到 Flask 读取的 `frontend/`，并更新和重启后端。上线后用未登录浏览器检查分享开关和后台登录拦截。见[公司资质操作](使用与维护.md#公司资质与外部二维码)及[游客二维码与反向代理](部署说明.md#游客二维码与反向代理)。

## 22. Excel 导出模板与导出设置

模板工作台要求登录后台并具备 `admin.route.system.settings` 权限。分类为 `logistics`、`sales-orders` 和 `reconciliation`，每个分类有各自的字段和信息行配置。

### 22.1 模板分类与草稿

| 方法与路径 | 说明 |
| --- | --- |
| `GET /api/export-templates/categories` | 返回可用分类 `{ categories: [{ scope, label }] }` |
| `GET /api/export-templates/{scope}` | 返回分类信息、字段、元数据字段、草稿模板、内置模板及预览样例 |
| `POST /api/export-templates/{scope}` | 传入 `layout` 新建草稿 |
| `PUT /api/export-templates/{scope}/{id}` | 传入 `layout` 和当前 `revision` 更新草稿 |
| `POST /api/export-templates/{scope}/{id}/publish` | 传入当前 `revision` 发布草稿 |
| `POST /api/export-templates/logistics/preview` | 生成物流分类的 `.xlsx` 预览文件 |

读取分类会返回 `category`、`fields`、`metadataFields`、`templates`、`builtin` 和 `example`。编辑时可以从响应中的 `builtin` 或草稿 `layout` 开始，按需更新以下字段。

| 字段 | 用途 |
| --- | --- |
| `name`、`title` | 模板名称和工作表标题。新建及更新要求填写独立于内置模板的名称 |
| `columnOrder`、`hiddenKeys`、`columnLayout` | 分类内的字段顺序、隐藏字段及实际列布局。`columnLayout` 每项为 `{ id, key }`，空白列的 `key` 为 `null` |
| `metadata` | 信息行字段到 `left`、`right` 或 `hidden` 的映射 |
| `widths`、`heights`、`styles`、`margins` | 列宽、区域行高、单元格样式和页边距。区域键为 `title`、`info`、`header`、`body` |
| `mergeTitle`、`mergeOrderCells` | 控制标题合并和同单据的共用字段合并 |

保存或发布成功返回 `{ template }`。模板对象包含 `id`、`layout`、`version`、`revision`、`hasUnpublishedChanges` 和 `updatedAt`。新建草稿的 `revision` 为 `1`，发布版本 `version` 为 `0`。更新草稿增加 `revision`。有新内容发布时，服务端保存发布快照，同时增加 `version` 和 `revision`。后续草稿编辑会保留上次发布的快照供业务导出使用。

无效分类返回 `404`，无效请求返回 `400`。更新或发布时遇到版本冲突返回 `409`，客户端应重新加载后再编辑。发布接口在模板不存在时返回 `404`。

物流预览接收 `{ "layout": { ... } }`。为内置样表预览时，可同时传 `"builtin": true`。成功响应为 `运费记录单-模板预览.xlsx`。销售订单和客户对账预览由浏览器生成，样表也在浏览器本地读取。

### 22.2 账号级导出字段设置

`GET/PUT /api/export-settings/{scope}` 使用后台会话并按业务范围校验权限。配置按 `(user_id, scope)` 保存于 `user_export_settings`。保存请求体为 `{ "settings": { "columnOrder": [...], "hiddenKeys": [...], "templateId": 123 } }`，服务端过滤范围外的字段并补齐缺失字段。

可配置范围为 `sales-orders`、`reconciliation`、`customers`、`suppliers`、`purchase-inbound`、`purchase-orders`、`supplier-payments`、`payment-history`、`receivables`、`payables` 和 `employees`。GET 返回 `{ settings, templates }`，PUT 返回 `{ settings }`。仅销售订单和对账范围使用 `templateId`、`templateLayout` 和模板列表，其中 `0` 为默认样表，`null` 为系统默认格式，正整数引用已发布模板。销售订单设置需同时拥有销售订单页面权限及 `admin.sales.order.export`，客户对账设置需拥有 `admin.route.finance.receivables`。

### 22.3 物流导出

物流导出要求 `admin.route.sales.logistics` 和 `touch.order.read`。账号设置保存在 `logistics_export_settings`，模板来自物流分类。

| 方法与路径 | 说明 |
| --- | --- |
| `GET /api/logistics-shipments/export-settings` | 读取当前账号字段设置与已发布物流模板 |
| `PUT /api/logistics-shipments/export-settings` | 传入 `settings` 保存账号导出偏好 |
| `POST /api/logistics-shipments/export` | 按提交的记录标识生成物流 `.xlsx`，单次支持 1 至 2000 条 |

导出请求的 `records` 包含 `{ type, id }` 条目，`type` 取 `order`（销售来源订单）或 `shipment`（独立物流单），`id` 为正整数。可选 `dateRange` 用于显示日期范围。`settings` 可包含列顺序、隐藏字段、模板 `templateId`、`goodsNameMode`（`all` 或 `first`）和 `addressLength`（`all` 或 `6`）。后端移除重复标识并按账号门店范围筛选，下载文件为 `运费记录单-YYYYMMDD.xlsx`。模板无已发布版本，或筛选后无可导出记录时返回 `404`。

模板工作台的操作方法见[表格导出功能](表格导出功能.md#分类-excel-模板工作台)。

## 技术支持

- [项目首页](../README.md)
- [数据迁移](#数据迁移)
- [自动化测试](../tests/)
