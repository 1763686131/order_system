# 订单与进销存管理系统

基于 Vue 3、Vite、Pinia、Flask 和 SQLite 的内网业务管理系统，覆盖销售订单、物流出库、客户应收、收款历史、商品与原材料档案、供应商、仓库库存、入库审核、打印模板、回单及公司资质管理等流程。

系统采用前后端分离开发、同源部署的方式运行。所有前端资源均由本地项目构建，不依赖在线 CDN、Google Fonts 或在线图标库，适合纯内网和本地环境。

项目当前功能和使用规则以本文为准，版本变更、阶段进度和历史迁移记录统一维护在
[版本更新日志](版本更新日志.md)。

使用入口：[界面预览](#界面预览) · [快速开始](#快速开始) · [后台教程手册](#后台教程手册) · [移动端销售订单](#移动端销售订单) · [主要页面](#主要页面) · [常见问题](#常见问题)

开发与维护：[项目结构](#项目结构) · [公共单据录入组件](#公共单据录入组件) · [统一表格布局](#统一表格布局) · [Excel 导出字段设置](#excel-导出字段设置) · [部署说明](#部署说明) · [相关文档](#相关文档)

## 界面预览

以下为系统实际页面截图，账号、客户和业务单据均使用演示数据。

### 经营概览

左侧按业务模块展开导航，首页集中展示订单金额、订单趋势、库存预警和待办事项。

![经营概览：左侧导航、经营指标、订单趋势和待办](docs/screenshots/dashboard.png)

### 销售订单

按门店、日期或状态筛选订单，在同一张表里核对货物、应收金额、已收金额和订单状态。

![销售订单：白色与浅米色表格行、订单筛选和状态标签](docs/screenshots/sales-orders.png)

<details>
<summary>成品库存</summary>

按门店、仓库和分类查看商品，库存不足和缺货有独立标识。

![成品库存：库存汇总、筛选和商品库存状态](docs/screenshots/finished-stock.png)

</details>

<details>
<summary>教程手册与高亮引导</summary>

从顶栏打开[教程手册](#后台教程手册)，左侧按 01–05 展示核心开单流程，右侧按业务模块分组。选择主题后，系统会打开对应页面并高亮操作区域。下图展示「新建门店」中的编码填写步骤。

![新建门店教程：高亮门店编码输入框，旁边显示填写提示](docs/screenshots/tutorial-guide.png)

</details>

<details>
<summary>手机端销售订单</summary>

手机端以卡片显示订单，展开即可查看商品明细、应收和收款情况。

<a href="docs/screenshots/mobile-orders.png"><img src="docs/screenshots/mobile-orders.png" alt="手机版销售订单：展开卡片展示商品明细、订单状态和收款信息" width="320"></a>

</details>

## 当前版本

| 项目 | 内容 |
| --- | --- |
| 应用版本 | `3.0.0`（以 `package.json` 为准） |
| 权限/API 文档版本 | `5.19` |
| 文档更新 | `2026-12-10` |
| 前端 | Vue 3、Vite 8、Pinia、Vue Router、Axios、vue-print-designer |
| 后端 | Python、Flask、SQLite |
| 开发端口 | 前端 `3000`，后端 `7899` |
| API 前缀 | `/api` |
| 主数据库 | `data/order_system.db` |

## 主要功能

- 销售订单创建、编辑、复制、查询及状态流转
- 后台教程手册：核心开单时间轴、按模块分组的进阶教程、搜索、当前页标记、逐步高亮和本地进度
- 移动端销售订单分步新增、卡片内编辑、商品搜索与明细弹窗、删除确认及滑动审核
- 退货订单管理、退货单录入、审核、反审核及客户应收/库存联动
- 成品和原材料档案独立维护
- 门店、仓库、客户、供应商和单位等基础资料管理
- 客户与供应商列表共用 `PartyList.vue`，按实体类型切换字段、接口和财务文案
- 客户期初欠款、储值余额和应收欠款汇总
- 供应商应付、预付款和贷项读取独立账务流水，按实际入库确认应付
- 供应商付款草稿、审核、反审核、银行流水及独立余额核销
- 供应商财务仅保留“应付欠款”和“付款历史”两个菜单入口，分别复用应收汇总和收款历史页面
- 采购发票登记、部分分配、确认/撤销和见票付款规则
- 收款历史、收款单草稿、附件和打印
- 收款单审核入账、反审核回滚及客户账户流水追溯
- 成品库存与原材料库存查询
- 原材料采购申请、逐行供应商审核、关联采购入库和成品生产完工入库
- 销售订单、销售退货、采购申请、采购入库和采购退货共用录入界面，支持基础资料快捷入口和往来单位常用排序
- 入库单待审核、审核、反审核、红冲、重新启用和删除
- 入库记录与出库记录统一流水组件
- 回单上传、查看、旋转和删除
- Excel 导出设置：常用业务表格可排序和隐藏导出列；模板工作台支持物流运费、销售订单、对账单分类、`.xlsx` 版式识别、字段拖拽绑定、空白列调整、草稿发布，并将已发布版式用于原有销售订单和客户对账数据导出
- 数据库打印模板、可视化设计、业务变量预览、浏览器打印和 C-Lodop 本地打印
- 首次部署超级管理员初始化、员工档案、登录账号和角色组管理
- 员工头像裁剪、缩放、上传、替换和物理文件清理
- 部门配置、员工多部门归属、部门员工维护和职位内联编辑
- 公司资质目录和自定义内容文件，文件名称、字段标题及内容保存到数据库，在当前目录内新建并以网页预览
- 公司资质外部链接和二维码，按文件开启/关闭游客访问，扫码独立展示内容，不显示后台菜单
- 后台顶栏通讯录，支持部门折叠、员工搜索、头像、职位、电话和在线状态
- 固固助手（GuGu）后台聊天助手，支持多服务商配置、只读订单查询、服务器历史聊天和对话式新增订单草稿；触屏端保留原有筛选等辅助功能
- 后台路由权限、触屏操作权限、门店/仓库数据范围和登录设备管理
- 操作日志：记录账号安全、角色权限、员工部门及指定业务写操作，支持筛选和清空
- 物流复制模板：支持服务器保存、历史模板、复制入口和绑定用户、变量拖拽/点击插入、逐件换行、变量拼接及实时预览
- 原材料触屏辅助出库、后台完整录入、多行明细修改、审核和库存流水
- 原材料出库审核时同步批量扣减原材料库存并批量创建成品入库
- 公共表格布局：拖动列宽、双击表头排序、显示/隐藏列，按表格和业务模式保存浏览器偏好

## 快速开始

### Windows 单文件演示版

在 Windows 10/11（x64）双击 `OrderSystem-Demo.exe`，选择「仅本机」或「局域网启动」。EXE 内置服务端和网页，运行时无需安装 Python、Node.js 或 Docker。

启动器会打开本机网页，首次使用时按提示创建管理员。选择「局域网启动」后，同一内网中的电脑或手机可在浏览器打开窗口显示的地址，例如 `http://192.168.1.23:17899`，登录后查看和录入数据。保持服务窗口运行，点击「退出」即停止服务。

Windows 防火墙拦截时，可在可信的专用网络中允许该 EXE 入站访问。局域网模式使用 HTTP，适合可信内网演示。默认端口为 `17899`，被占用时以窗口显示的实际端口为准。

首次启动生成空白业务数据库。数据库、附件和日志存放在服务端的 `%LOCALAPPDATA%\OrderSystemDemo`，重新启动或更换 EXE 后仍可继续使用。

改完功能后，在资源管理器中双击 [build-windows-exe.bat](scripts/build-windows-exe.bat) 即可重新打包。脚本会使用 `.exe-build.local\venv` 中的 Python，完成或报错后会保留窗口。

EXE 的文件图标来自 [appicon.png](scripts/icon/appicon.png)。替换该 PNG 后重新打包即可更新图标，脚本会自动转换成 Windows 所需的 ICO 格式。

打包完成后会通知资源管理器刷新 EXE。如果仍显示旧图标，在输出目录按 `F5`，或将 EXE 改成一个新文件名，让资源管理器重新读取图标。

在新开发机上，先安装 Node.js 和 Windows x64 Python 3.12 或 3.13，在项目根目录配置一次打包环境：

```powershell
npm ci
py -3.13 -m venv .exe-build.local\venv
.\.exe-build.local\venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r scripts/windows-exe-requirements.txt
```

使用 Python 3.12 时，将上面的 `-3.13` 改为 `-3.12`。产物为 `release/windows/OrderSystem-Demo.exe`，重新打包前请退出正在从该目录运行的演示版。

### 环境要求

- Node.js `20.19.0+` 或 `22.12.0+`
- Python `3.8+`，推荐 Python `3.10`
- npm
- Docker Desktop，可选

纯内网环境需要提前准备 npm、pip 依赖缓存或内部镜像源。常规业务和触屏端固固助手辅助功能可在内网运行；启用云端 AI 聊天时，后端服务器需要能够访问所配置的服务商接口。自定义接口也可指向内网兼容服务。

### 安装依赖

在项目根目录执行：

```powershell
npm install

py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

如果本机没有 `py` 命令，可以使用对应版本的 `python`。后端依赖包含 `cryptography>=42,<47`，用于加密保存 AI 服务商密钥；直接运行 Python 后端时需在实际使用的虚拟环境中安装完整依赖。

### 本地开发

打开第一个终端启动 Flask：

```powershell
.\.venv\Scripts\python.exe backend\app.py
```

打开第二个终端启动 Vite：

```powershell
npm run dev
```

访问地址：

- 前端：`http://localhost:3000`
- 后端健康检查：`http://localhost:7899/api/health`

开发环境中，Vite 会把 `/api` 请求代理到 `http://localhost:7899`。

并行验收新版本时，可在后端目录运行 `..\.venv\Scripts\python.exe -m flask --app app run --host 127.0.0.1 --port 7900`，在项目根目录的另一个终端执行：

```powershell
$env:API_PROXY_TARGET = "http://127.0.0.1:7900"
npm run dev -- --host 127.0.0.1 --port 3011 --strictPort
```

此方式连接当前业务数据库，登录后会按新版本补齐表结构；不要在多个页面同时编辑同一业务单据。

### 构建前端

```powershell
npm run build
```

构建结果输出到 `dist/`。当前 Flask/Docker 部署读取 `frontend/` 目录，因此发布时需要将确认过的构建文件部署到 `frontend/`。

### Docker 启动后端

Windows 本地环境可运行：

```powershell
.\backend\start.bat
```

脚本直接调用 `docker build` 和 `docker run`，构建 `order-backend` 镜像并启动名为 `my_order_app` 的容器，将本地 `backend/`、`data/`、`frontend/` 和 `uploads/` 挂载到容器中，不读取 Compose 文件。构建失败时会尝试加载 `Settings/order-backend.tar` 中的离线镜像，归档需包含 `order-backend:latest` 标签及当前后端所需依赖。

`docker-compose.yml` 用于 NAS 的 Compose 部署，当前包含 NAS 环境的固定挂载路径。Windows 本地启动脚本与 NAS Compose 分别使用各自的挂载配置；换机器使用 Compose 部署前，必须先修改其中的宿主机路径。

### 首次部署

1. 启动前后端并打开登录页。
2. 登录页请求 `GET /api/auth/bootstrap-status`。
3. 如果数据库中不存在“启用账号 + 启用全权限角色组”的超级管理员，页面显示创建超级管理员表单。
4. 输入管理员姓名、登录账号和至少 8 位密码完成初始化。
5. 初始化成功后创建入口关闭，后续只显示登录表单。

系统不再默认创建账号 `1` 或任何固定密码。判断条件是有效超级管理员是否存在，而不是用户表是否为空；如果数据库中仍有普通账号但超级管理员已被删除，初始化入口会重新开放。

## 后台教程手册

登录后台后，点击顶栏「教程手册」；手机端从账号菜单进入。手册只显示当前账号有权限使用的主题，桌面端以双栏展示，窄屏依次显示核心流程和进阶功能。

- **核心开单流程**：01 新建门店 → 02 新建仓库 → 03 新建物品（成品或原材料）→ 04 新建客户 → 05 新建销售订单。
- **更多功能引导**：「采购与入库」包含供应商、采购订单、采购入库单和库存记录入库单；「财务管理」包含银行账户。
- **搜索与启动**：按教程名称或菜单位置实时筛选。当前页面关联的主题会高亮并标记「当前页面」；悬停或键盘聚焦时显示「开始引导 →」。选择条目后启动逐步高亮引导，右下角显示启动提示。已在对应录入页时，从该页面的步骤开始。
- **进度与主题**：点击核心步骤的圆圈可切换完成状态，点「结束引导」也会记录完成，按 `Esc` 或点退出不会记为完成。「重置进度」只清除当前账号在本浏览器的教程记录，不影响业务数据。浅色与深色切换仅作用于手册和提示。

| 文件 | 职责 |
| --- | --- |
| [AdminTutorialManual.vue](src/components/admin/AdminTutorialManual.vue) | 组织教程分组、权限过滤、搜索、路由与进度管理 |
| [TutorialManualTopic.vue](src/components/admin/TutorialManualTopic.vue) | 复用教程条目，显示名称、菜单位置、当前页状态和开始引导入口 |
| [TutorialSpotlight.vue](src/components/admin/TutorialSpotlight.vue) | 定位并高亮页面控件，展示步骤提示，区分完成与退出 |
| [tutorialTopics.js](src/components/admin/tutorialTopics.js) | 定义主题权限、起始路由、桌面/移动端步骤和 `data-tutorial-target` 目标 |

进度使用 `localStorage` 中的 `admin-tutorial-manual-progress:<账号 ID>`，主题偏好使用 `admin-tutorial-manual-theme`。两者不写入数据库，也不跨浏览器同步。

## 项目结构

后台菜单在 [Admin.vue](src/views/Admin.vue) 中定义，页面由[路由配置](src/router/index.js)通过 `<router-view>` 加载；菜单分组与源码目录名称不必相同。

| 要找什么 | 从哪里开始 |
| --- | --- |
| 页面和可复用组件 | [后台页面](src/views/admin/)、[后台组件](src/components/admin/)、[公共组件](src/components/common/) |
| 教程步骤和页面高亮 | [后台教程手册](#后台教程手册) |
| 单据表单、草稿和字段联动 | [公共单据录入组件](#公共单据录入组件)、[单据业务逻辑](src/composables/documents/) |
| 后端 API、权限与数据 | [Flask 入口](backend/app.py)、[业务路由](backend/routes/)、[后端工具](backend/utils/) |
| 发布、打包和运行数据 | [打包与部署](#打包与部署)、[数据存储](#数据存储)、[部署说明](#部署说明) |

<details>
<summary>展开主要源码和资源目录</summary>

```text
order_system/
├─ backend/
│  ├─ app.py                         # Flask 入口、蓝图注册和静态文件服务
│  ├─ desktop.py                     # Windows EXE 入口，初始化数据目录、启动服务并打开浏览器
│  ├─ desktop_dialog.py              # Windows 原生启动选项、访问地址和退出窗口
│  ├─ desktop_network.py             # 本机与局域网监听、端口选择和请求访问限制
│  ├─ routes/
│  │  ├─ auth.py                     # 初始化、登录、退出、当前账号和密码修改
│  │  ├─ access.py                   # 权限目录、角色组、成员和数据范围
│  │  ├─ employees.py                # 员工档案和可选登录账号
│  │  ├─ departments.py              # 部门配置和部门员工数量
│  │  ├─ directory.py                # 后台通讯录与在线状态
│  │  ├─ messages.py                 # 一对一留言、已读状态和私有附件
│  │  ├─ notifications.py            # 当前员工的审核与系统通知
│  │  ├─ admin_realtime.py           # 留言和通知变化的 SSE 长连接
│  │  ├─ peer_transfers.py            # WebRTC 文件直传信令与状态机
│  │  ├─ operation_logs.py           # 操作日志筛选、分页读取与授权清空
│  │  ├─ logistics_copy.py           # 物流复制模板管理及按账号解析接口
│  │  ├─ bank_accounts.py            # 银行账户、余额和账户流水接口
│  │  ├─ users.py                    # 账号维护和管理员重置密码
│  │  ├─ orders.py                   # 销售订单和物流状态接口
│  │  ├─ returns.py                  # 销售/原材料退货草稿、审核、退款和库存联动
│  │  ├─ products.py                 # 成品、单位、属性和成品库存接口
│  │  ├─ raw_material_products.py    # 原材料商品档案接口
│  │  ├─ purchase_orders.py          # 采购申请、已付金额、对公扣款、审核和关联入库
│  │  ├─ supplier_finance.py         # 供应商应付、内部对账、期初和入库结算
│  │  ├─ supplier_payments.py        # 付款审核、银行流水、余额核销和私有附件
│  │  ├─ purchase_invoices.py        # 发票登记、来源分配、确认和撤销
│  │  ├─ purchase_returns.py         # 采购退货、批次库存、应付冲减和贷项
│  │  ├─ supplier_refunds.py         # 供应商贷项退款和银行入账
│  │  ├─ supplier_reconciliations.py # 正式对账快照、确认和期间锁定
│  │  ├─ stock_inbounds.py           # 供应商、入库单、审核、库存余额和流水
│  │  ├─ material_outbounds.py        # 原材料出库触屏辅助、后台录入、审核和库存扣减
│  │  ├─ stores.py                   # 门店接口
│  │  ├─ warehouses.py               # 仓库接口
│  │  ├─ customers.py                # 客户、应收欠款与账户汇总接口
│  │  ├─ payment_receipts.py         # 收款单、附件、审核和反审核接口
│  │  ├─ export_settings.py          # 按账号和业务范围保存导出字段配置
│  │  ├─ export_templates.py         # Excel 模板分类、字段定义、草稿保存和版本发布
│  │  ├─ settings.py                 # 系统路径、固固助手服务商配置和登录设备会话管理
│  │  ├─ ai.py                       # 固固助手配置状态与后台聊天接口
│  │  ├─ print_templates.py          # 打印模板 CRUD、默认模板和历史模板迁移
│  │  ├─ hr_reports.py               # 人事报告接口
│  │  └─ hr_qualifications.py        # 公司资质目录、自定义文件及游客分享接口
│  ├─ utils/
│  │  ├─ auth.py                     # Session、权限装饰器和当前用户序列化
│  │  ├─ avatar_storage.py            # 员工头像校验、保存、删除和历史 Base64 迁移
│  │  ├─ access_scope.py             # 角色门店/仓库范围合并与数据过滤
│  │  ├─ permission_catalog.py       # 触屏、后台路由、销售订单和复制模板权限目录
│  │  ├─ operation_logs.py           # 写操作审计规则、日志脱敏与自动记录
│  │  ├─ notifications.py            # 审核通知收件人匹配与完成处理
│  │  ├─ bank_account_helpers.py     # 银行账户默认值、余额和流水辅助逻辑
│  │  ├─ customer_receivables.py     # 客户未结清单据重建、收款抵扣分配和余额校验
│  │  ├─ employee_links.py           # 员工、登录账号和角色关系辅助逻辑
│  │  ├─ system_settings.py          # 系统配置读取和更新
│  │  ├─ ai_config.py                # AI 服务商预设、独立配置和当前启用服务商
│  │  ├─ ai_client.py                # OpenAI 兼容聊天请求、消息限制和异常转换
│  │  ├─ ai_order_tools.py           # 复用鉴权订单接口的列表、汇总和详情查询工具
│  │  ├─ ai_order_draft.py           # 客户下单解析、草稿 AI 修订与字段校验
│  │  ├─ ai_chat_history.py          # 按登录用户隔离的服务器聊天历史存储
│  │  ├─ ai_secrets.py               # AI 密钥 Fernet 加密、解密和旧配置兼容
│  │  ├─ user_helpers.py             # 当前用户和账号关系辅助逻辑
│  │  ├─ db.py                       # SQLite 连接、建表和结构升级
│  │  ├─ base_schema.py              # EXE 首次启动时创建空库所需的基础业务表
│  │  ├─ runtime_paths.py            # 区分 EXE、本地 Python 和 Docker 的网页、数据及附件路径
│  │  ├─ export_template_catalog.py  # 模板分类字段、内置版式和预览样例
│  │  ├─ export_templates.py         # 已发布模板读取和业务导出模板选项
│  │  ├─ supplier_ledger.py          # 采购入库应付、供应商流水和来源汇总
│  │  ├─ supplier_settlement.py      # 付款、余额核销、银行及发票共同校验
│  │  ├─ purchase_pricing.py         # 采购含税单价、税额和金额计算
│  │  ├─ purchase_invoice_orders.py  # 订单提前开票与分批入库应付自动匹配
│  │  ├─ supplier_periods.py         # 正式对账期间锁定与写入校验
│  │  └─ db_helper.py                # 历史数据兼容读写
│  ├─ tools/                         # 数据备份等维护脚本
│  ├─ Dockerfile
│  ├─ requirements.txt
│  └─ start.bat
├─ src/
│  ├─ api/
│  │  ├─ request.js                  # Axios 实例、Cookie 会话和统一响应处理
│  │  ├─ printTemplate.js            # 打印模板接口与字段标准化
│  │  └─ logisticsCopy.js            # 物流复制模板管理和解析接口
│  ├─ composables/
│  │  ├─ useGuGuOrderConversation.js # 固固助手订单整理问答、字段确认和流程切换
│  │  ├─ useTableColumnOrder.js      # 特殊表格的列顺序、可见列和本地偏好管理
│  │  ├─ useAdminStickyPanel.js      # 后台滚动容器内筛选栏的吸顶、收起与展开
│  │  ├─ usePrintAvailability.js    # 浏览器打印与 C-Lodop 可用状态
│  │  ├─ usePrintImageShare.js       # 打印预览的图片生成、分享和兜底流程
│  │  └─ documents/
│  │     ├─ documentModels.js        # 单据字段配置、采购申请/入库/退货请求映射、校验和金额计算
│  │     ├─ useBusinessDocument.js   # 选择业务适配器，统一公共表单的状态和操作名称
│  │     ├─ useDocumentDraft.js      # 公共单据草稿保存、恢复和滚动位置
│  │     ├─ useDocumentValidation.js # 字段就地校验提示与定位
│  │     ├─ useSalesDocument.js      # 销售订单草稿、复制、历史价格、结算和保存
│  │     ├─ useReturnDocument.js     # 销售/原材料退货、退款核销、保存和打印
│  │     ├─ usePurchaseOrderDocument.js # 采购申请、逐行供应商、付款/发票字段、余额显隐和审核
│  │     ├─ usePurchaseDocument.js   # 原材料进货、供应商、入库保存和打印
│  │     └─ usePurchaseReturnDocument.js # 采购退货来源批次、可退数量、金额差异、草稿和详情操作
│  ├─ directives/
│  │  ├─ tableLayout.js              # 全局表格布局入口，统一列宽、排序、显示隐藏
│  │  └─ resizableColumns.js         # 列宽拖动、键盘调整、固定总宽度和本地保存
│  ├─ stores/
│  │  ├─ user.js                     # 登录、用户和权限状态
│  │  ├─ order.js                    # 销售订单状态
│  │  ├─ orderSelection.js           # 按账号和列表模式保存本次会话的勾选订单
│  │  ├─ orderDraft.js               # 销售订单草稿
│  │  ├─ documentDraft.js            # 销售退货、采购申请、采购入库和采购退货的独立会话草稿
│  │  ├─ stockDraft.js               # 入库单会话内存草稿
│  │  └─ nomi.js                     # 固固触屏工具、日期筛选和提示状态（保留历史 store 名称）
│  ├─ components/
│  │  ├─ CustomModal.vue             # 自定义通用弹窗组件（符合设计规范）
│  │  ├─ common/
│  │  │  ├─ TableColumnOrderDialog.vue # 公共列设置弹窗，支持排序、显示开关和恢复默认
│  │  │  ├─ ExportSettingsDialog.vue  # 导出列设置、账号配置读写和页面导出触发
│  │  │  ├─ StockInOrderModal.vue    # 原材料/成品共用入库弹窗
│  │  │  ├─ FinanceDocumentDialog.vue # 收款/付款等财务单据共用弹窗框架
│  │  │  ├─ FinanceAttachmentPreview.vue # 财务单据的附件预览
│  │  │  ├─ ConfirmModal.vue         # 通用确认弹窗
│  │  │  ├─ ShippedOrderActionModal.vue # 物流发货-回单上传窗口
│  │  │  ├─ ToggleSwitch.vue         # 通用滑块开关
│  │  │  ├─ GuGuAssistant.vue        # 固固公共入口，mode 区分后台与触屏功能
│  │  │  ├─ GuGuAvatar.vue           # 两端共用的绿色机器人头像、触角、耳朵和眨眼动画
│  │  │  ├─ GuGuLauncher.vue         # 两端共用入口按钮，仅尺寸与浮动交互不同
│  │  │  ├─ GuGuChat.vue             # 后台聊天、服务器历史、拖动缩放与订单整理入口
│  │  │  ├─ GuGuOrderDraft.vue       # 订单整理消息、字段确认和新增订单摘要
│  │  │  └─ GuGuTouchTools.vue       # 触屏悬浮、日期筛选、原材料录入入口和退出登录
│  │  ├─ admin/
│  │  │  ├─ BusinessDocumentForm.vue # 公共单据录入、销售订单录入、退货订单录入、入库录入、
│  │  │  ├─ AdminTutorialManual.vue  # 教程时间轴、功能分组、搜索、主题和进度
│  │  │  ├─ TutorialManualTopic.vue  # 教程条目、当前页标记和启动入口
│  │  │  ├─ TutorialSpotlight.vue    # 操作目标高亮、步骤切换与完成事件
│  │  │  ├─ tutorialTopics.js        # 教程权限、路由、目标元素与步骤配置
│  │  │  ├─ MobileOrderCreateWizard.vue # 移动端新增销售订单的门店、客户、仓库和单据信息问答
│  │  │  ├─ MobileOrderEditor.vue    # 移动端订单草稿、商品搜索与明细弹窗、金额计算和最终提交
│  │  │  ├─ MaterialOutboundAuditModal.vue # 原材料出库后台新增、修改与批量明细
│  │  │  ├─ AvatarCropper.vue        # 员工头像拖动、缩放和裁剪弹窗
│  │  │  ├─ DirectoryPanel.vue       # 后台通讯录搜索、部门折叠和员工状态
│  │  │  ├─ MessageInbox.vue         # 留言会话与审核通知双模式面板
│  │  │  ├─ ChatWindow.vue           # 可拖动的一对一留言和附件窗口
│  │  │  ├─ LogisticsCopySettingsDialog.vue # 物流复制模板、变量、绑定和预览设置
│  │  │  ├─ LogisticsTemplateCreateDialog.vue # 本地读取 Excel 样表和版式识别
│  │  │  ├─ LogisticsTemplateFieldPalette.vue # 明细/信息字段选择、拖拽和绑定
│  │  │  ├─ LogisticsExportPreview.vue # 工作表预览、区域选择、列调整和字段放置
│  │  │  ├─ ProductFormModal.vue     # 成品/原材料共用档案弹窗
│  │  │  ├─ InventoryMovementModal.vue # 原材料库存流水详情弹窗
│  │  │  ├─ PartyList.vue             # 客户/供应商共用列表、详情、编辑和财务展示
│  │  │  ├─ finance/                 # 供应商财务内嵌业务面板
│  │  │  │  ├─ SupplierRefundPanel.vue # 付款历史内的退款入账页签
│  │  │  │  └─ SupplierReconciliationPanel.vue # 应付欠款/对账页面内的正式对账和锁期
│  │  │  ├─ purchase/                # 采购发票、付款与核销复用组件
│  │  │  │  ├─ PurchaseInvoicePanel.vue       # 采购详情内的发票记录、登记和撤销
│  │  │  │  ├─ PayableAllocationTable.vue      # 付款核销和采购发票分配明细表
│  │  │  │  ├─ SupplierAttachments.vue         # 供应商付款/发票附件上传和移除
│  │  │  │  ├─ SupplierBalanceDialog.vue       # 供应商预付款/贷项核销及历史记录
│  │  │  │  └─ SupplierDocumentDialog.vue      # 基于公共财务弹窗的供应商付款和采购发票录入、审核
│  │  │  └─ StoreFormModal.vue       # 门店维护弹窗
│  │  ├─ qualifications/
│  │  │  ├─ QualificationDetails.vue # 后台预览和游客页面共用的标题/字段展示
│  │  │  └─ QualificationShareDialog.vue # 游客访问开关、链接复制和二维码下载
│  │  ├─ print/
│  │  │  ├─ PrintDesignerEditor.vue  # 可视化模板设计器封装
│  │  │  ├─ PrintTemplateSelector.vue # 模板、打印方式和打印机选择
│  │  │  ├─ PrintClientSettingsDialog.vue # C-Lodop 服务与打印机设置
│  │  │  ├─ PrintImageShareDialog.vue # 单据长图预览与图片分享
│  │  │  └─ OrderPrintPreview.vue    # 业务变量渲染、预览和打印
│  │  └─ front/
│  │     └─ UploadMaterialModal.vue  # 前台原材料录入弹窗
│  ├─ views/
│  │  ├─ Admin.vue                   # 后台布局、菜单、页面容器；以 admin 模式接入固固公共组件
│  │  ├─ LoginView.vue               # 登录与首次部署超级管理员初始化
│  │  ├─ MainView.vue                # 触屏业务容器；以 touch 模式接入固固公共组件
│  │  ├─ front/                      # 前台触屏页面
│  │  │  ├─ OrderList.vue            # 前台订单列表
│  │  │  ├─ ShippedOrderList.vue     # 前台已出库订单列表
│  │  │  └─ MaterialDisplay.vue      # 前台原材料流水与辅助出库
│  │  ├─ public/
│  │  │  └─ QualificationShare.vue   # 无后台布局的公司资质游客页面
│  │  └─ admin/
│  │     ├─ Dashboard.vue           # 后台首页
│  │     ├─ products/               # 商品档案、库存和出入库页面
│  │     │  ├─ InventoryList.vue     # 成品/原材料库存共用列表，按 mode 切换档案、字段和库存数据
│  │     │  ├─ MaterialOutboundList.vue # 库存 → 原材料出库，录入、审核与触屏端配置
│  │     │  └─ StockRecordList.vue   # 库存 → 入库记录/出库记录，按 mode 切换
│  │     ├─ sales/                   # 销售管理
│  │     │  ├─ UnifiedOrderList.vue  # 销售/物流共用列表，移动端卡片、内联编辑、删除确认和状态操作
│  │     │  ├─ ReturnOrderList.vue   # 退货订单列表
│  │     │  └─ CustomerList.vue      # 客户管理入口，封装 PartyList 的 customer 模式
│  │     ├─ purchase/                # 采购管理
│  │     │  ├─ PurchaseList.vue      # 采购订单/采购入库/采购退货共用列表；按路由 mode 显示字段
│  │     │  └─ SupplierList.vue      # 供应商管理入口，封装 PartyList 的 supplier 模式
│  │     ├─ inventory/               # 仓库管理
│  │     │  └─ WarehouseManage.vue   # 仓库档案和启停维护
│  │     ├─ finance/                 # 财务
│  │     │  ├─ Receivables.vue       # receivable/payable 双模式应收/应付汇总
│  │     │  ├─ DebtDetails.vue       # 客户/供应商共用欠款详情、筛选、打印和客户模板导出
│  │     │  ├─ PaymentHistory.vue    # receipt/payment 双模式收款/付款历史、录单与审核
│  │     │  └─ BankAccounts.vue      # 银行账户管理和余额展示
│  │     ├─ system/                  # 角色组、门店、打印模板、操作日志和系统配置
│  │     │  ├─ RoleGroupManage.vue   # 权限、成员、会话策略和数据范围
│  │     │  ├─ StoreManage.vue       # 门店档案管理
│  │     │  ├─ Settings.vue          # 系统参数、固固助手服务商和银行卡图片路径配置
│  │     │  ├─ PrintTemplate.vue     # 打印模板管理
│  │     │  ├─ ExportTemplates.vue   # 分类 Excel 导出模板工作台
│  │     │  └─ OperationLogs.vue     # 操作日志筛选、分页、详情和清空
│  │     └─ hr/                      # 人事行政
│  │        ├─ AccountManage.vue     # 员工档案、可选登录账号和头像上传
│  │        ├─ DepartmentManage.vue  # 部门配置、员工归属和职位维护
│  │        ├─ Qualifications.vue    # 公司资质目录及目录内的文件列表
│  │        ├─ QualificationForm.vue # 当前目录新建文件、编辑和网页预览
│  │        └─ Reports.vue           # 人事检测报告
│  ├─ router/index.js                # 前端路由和登录守卫
│  ├─ utils/
│  │  ├─ tableColumnLayout.js        # 表格逻辑网格、顺序显隐、合并单元格和节点还原
│  │  ├─ documentPartyUsage.js      # 客户和供应商的本地选择记录及排序
│  │  ├─ documentDockAnimation.js   # 草稿停靠与恢复的界面动画
│  │  ├─ accessControl.js            # 权限、角色并集和数据范围过滤
│  │  ├─ adminAccess.js              # 后台菜单分支和路由权限映射
│  │  ├─ adminRealtime.js            # 后台组件共享的 EventSource 客户端
│  │  ├─ peerFileTransfer.js          # WebRTC DataChannel 分块收发
│  │  ├─ logisticsCopy.js             # 物流复制模板、变量映射和格式化
│  │  ├─ lodopPrint.js               # C-Lodop 检测、打印机读取和打印输出
│  │  ├─ printClientConfig.js        # 本地打印配置和默认端口
│  │  ├─ printImageShare.js          # 预览转 PNG、剪贴板写入与系统文件分享
│  │  ├─ chineseMoney.js             # 金额中文大写
│  │  ├─ supplierFinance.js          # 供应商账务标签、金额和幂等键工具
│  │  ├─ logisticsExport.js          # 物流导出字段和模板列布局标准化
│  │  ├─ logisticsTemplateImport.js  # `.xlsx` 样表读取、区域识别和字段绑定建议
│  │  ├─ exportTemplatePreview.js    # 销售/对账模板本地预览工作簿
│  │  ├─ exportTemplateWorkbook.js   # 按已发布版式输出现有业务数据
│  │  └─ ...                         # 日期、单位和通用工具
│  ├─ App.vue                        # 应用根组件
│  ├─ main.js                        # 注册 v-table-layout，保留 v-resizable-columns 兼容别名
│  └─ assets/styles/                 # 本地全局样式
│     ├─ main.css                    # 全局样式入口，不再导入机器人样式
│     ├─ original-search.css         # 旧版搜索样式，与固固组件样式分离
│     ├─ resizable-columns.css       # 表格列宽调整手柄、拖动状态和打印隐藏样式
│     └─ ...                         # 其它全局与业务样式
├─ data/
│  ├─ order_system.db                # 当前 SQLite 业务数据库
│  ├─ .app_secret_key                # 未设置 APP_SECRET_KEY 时自动生成的服务端密钥
│  └─ backup_before_cleanup/         # 历史 JSON 备份
├─ Settings/
│  └─ order-backend.tar              # 后端 Docker 离线镜像，包含 Python 运行环境和依赖
├─ docs/
│  ├─ screenshots/                   # README 界面预览使用的网页截图
│  │  ├─ dashboard.png               # 后台经营概览
│  │  ├─ sales-orders.png            # 销售订单列表与筛选
│  │  ├─ finished-stock.png          # 成品库存与库存汇总
│  │  ├─ tutorial-guide.png           # 新建门店的实时高亮引导
│  │  └─ mobile-orders.png           # 手机端销售订单卡片与商品明细
│  ├─ API接口文档.md                 # 完整 API 参数、响应、权限和业务规则
│  ├─ BUG及优化文档.md               # 问题与优化记录
│  ├─ 打印机项目实现.md              # 打印模板、预览、浏览器打印和 C-Lodop 实现
│  ├─ 组件样式规范.md                 # 后台页面视觉和组件复用规范
│  ├─ 录入表单结构规范.md             # 公共单据组件、业务适配器、字段和提交规范
│  ├─ 后台筛选栏吸顶展开.md           # 筛选栏吸顶、收起与展开的接入方式
│  ├─ 采购流程.md                    # 采购申请、审核、入库和结算流程
│  ├─ 表格布局调整.md                 # 列宽、排序与显示隐藏的统一入口和接入说明
│  ├─ 表格列宽拖动调整.md             # 列宽指令复用、配置参数、本地保存和交互限制
│  ├─ 表格列顺序拖动调整.md           # 列排序、显示开关及低层 composable 用法
│  ├─ 表格导出功能.md                 # Excel 导出、字段映射和样式约定
│  └─ 权限角色分组优化方案.md        # 账号、员工、角色组和数据范围设计
├─ tests/                            # 后端回归测试和 tests/browser/ 浏览器验证
├─ uploads/                          # 回单、头像、财务附件、报告和银行卡图片等上传文件
│  ├─ employee-avatars/              # 员工头像，内部继续按 YYYY-MM 分目录
│  ├─ chat-attachments/              # 私有聊天附件，上传时创建，通过鉴权接口下载
│  ├─ payment-receipts/              # 收款单附件，默认按 YYYY-MM 分目录
│  ├─ supplier-payments/             # 付款单附件，支持在系统路径设置中修改目录
│  └─ bank-cards/                    # 银行卡相关文件（由系统配置指定路径）
│     ├─ backgrounds/                # 银行卡背景图
│     └─ icons/                      # 银行 LOGO 图标
├─ frontend/                         # Flask/Docker 当前使用的生产静态文件
├─ dist/                             # Vite 默认构建输出
├─ frontend old/                     # 旧版前端，仅保留参考
├─ docker-compose.yml                # Docker Compose 部署与宿主机挂载配置
├─ index.html                        # Vite 页面入口
├─ vite.config.js
├─ package.json
├─ 版本更新日志.md
└─ README.md
```

</details>

### 打包与部署

<details>
<summary>展开构建与部署目录</summary>

```text
order_system/
├─ scripts/
│  ├─ build-windows-exe.bat           # 在资源管理器中双击重新打包
│  ├─ build-windows-exe.py            # 运行 Vite 构建，并用 PyInstaller 生成单文件 EXE
│  ├─ windows-exe-requirements.txt    # EXE 打包、图标转换和服务依赖
│  └─ icon/
│     └─ appicon.png                 # 打包时转换为 Windows EXE 文件图标
├─ .exe-build.local/                 # 本机打包目录，由开发机生成
│  ├─ venv/                           # 双击打包脚本使用的 Python 虚拟环境
│  ├─ work/                           # PyInstaller 构建中间文件
│  └─ OrderSystem-Demo.spec           # 打包脚本生成的 PyInstaller 配置
├─ release/
│  └─ windows/
│     └─ OrderSystem-Demo.exe        # 生成的 Windows 单文件演示版
├─ dist/                             # Vite 构建输出，作为 EXE 的网页资源
├─ frontend/                         # 本地 Flask 和 Docker 部署读取的静态网页
├─ vite.config.js                    # Vite 构建与开发代理配置
├─ package.json                       # 前端依赖和构建命令
├─ package-lock.json                  # 前端依赖锁定文件
├─ backend/
│  ├─ Dockerfile                     # 后端 Docker 镜像构建配置
│  ├─ requirements.txt               # 本地 Python 和 Docker 的后端依赖
│  └─ start.bat                      # Windows 本地 Docker 启动脚本
├─ docker-compose.yml                # NAS 部署的服务及宿主机挂载配置
├─ start-nas.sh                      # NAS 上的 Docker Compose 启动脚本
└─ Settings/
   └─ order-backend.tar              # 可选的 Docker 离线镜像
```

</details>

Windows EXE 的环境配置和双击打包步骤见 [Windows 单文件演示版](#windows-单文件演示版)。Docker 部署步骤见 [Docker 启动后端](#docker-启动后端)。

### 商品与库存菜单对应关系

以下页面均由 `Admin.vue` 的 `<router-view>` 显示，组件路径相对 `src/views/`：

| 后台菜单 | 路由 | 页面组件 | 路由传入的模式 |
| --- | --- | --- | --- |
| 库存 → 成品库存 | `/admin/inventory` | `admin/products/InventoryList.vue` | `mode="finished-product"` |
| 库存 → 原材料库存 | `/admin/inventory/materials` | `admin/products/InventoryList.vue` | `mode="raw-material"` |
| 库存 → 原材料出库 | `/admin/inventory/material-outbounds` | `admin/products/MaterialOutboundList.vue` | — |
| 库存 → 入库记录 | `/admin/stock/in` | `admin/products/StockRecordList.vue` | `mode="INBOUND"` |
| 库存 → 出库记录 | `/admin/stock/out` | `admin/products/StockRecordList.vue` | `mode="OUTBOUND"` |
| 库存 → 仓库管理 | `/admin/inventory/warehouse` | `admin/inventory/WarehouseManage.vue` | — |

成品和原材料档案与库存统一由 `InventoryList.vue` 维护，两个菜单和路由分别传入
`mode="finished-product"` 和 `mode="raw-material"`，档案弹窗 `ProductFormModal.vue` 使用相同模式。
成品模式展示商品属性、零售价格和库存状态统计；原材料模式展示库存金额、库存总量，
使用 `InventoryMovementModal.vue` 展示流水详情。两种模式共用搜索、筛选、排序、分页、
单条和批量删除、档案新增、修改、复制及启停状态筛选。切换菜单会重置筛选、选择和弹窗，
较早返回的接口响应不会覆盖当前模式；`MaterialInventory.vue` 已移除。
“新增商品”和“新增原材料”只创建档案，不产生入库单或库存变动。两页不再提供独立入库按钮；
原材料采购入库和原材料出库审核生成成品入库的流程保持不变。

旧 `/admin/products` 地址会跳转到 `/admin/inventory`，`ProductList.vue` 已移除。
成品库存页面访问以及商品新增、修改、复制和删除均使用 `admin.route.inventory.products`。
旧 `/admin/materials` 地址会跳转到 `/admin/inventory/materials`，`MaterialProductList.vue` 已移除。
原材料库存页面访问以及原材料档案写操作均使用 `admin.route.inventory.materials`。
旧商品列表和原材料列表权限已从权限管理中移除，商品和原材料档案统一从侧栏“库存”分组进入。
后端初始化时会将已有角色的旧商品权限迁移到对应库存权限，再清理旧权限及其角色关联。
`MaterialOutboundList.vue` 负责原材料出库单，
新增和修改明细使用 `src/components/admin/MaterialOutboundAuditModal.vue`。

## 客户与供应商管理组件

客户和供应商页面使用同一个 `src/components/admin/PartyList.vue`，页面入口只负责传入实体类型：

```vue
<PartyList entity-type="customer" />
<PartyList entity-type="supplier" />
```

共享组件根据 `entity-type` 自动切换以下内容：

| 实体类型 | 请求接口 | 主要财务字段 | 页面文案 |
| --- | --- | --- | --- |
| `customer` | `/api/customers` | `balance`、`initialReceivable`、`receivable` | 储值余额、期初欠款、应收欠款 |
| `supplier` | `/api/suppliers` | `payable` | 欠款金额、应付欠款 |

客户页面允许维护储值余额和期初欠款。供应商余额读取新的供应商账务流水，档案中只读展示，期初通过“应付欠款”页面录入。旧 `suppliers.payable` 不作为当前账务依据。供应商的联系人、银行信息、税号和备注仍可正常编辑。

`CustomerList.vue` 和 `SupplierList.vue` 保留原有页面入口与对外方法名，路由无需调整。新增第三类往来单位时，应优先扩展共享组件的实体配置、字段标准化和请求映射。

## 统一表格布局

原有列宽调整表格统一使用全局 `v-table-layout`，已覆盖订单、采购、库存、往来单位、财务对账及公共录单明细，共 17 个表格模板。

| 操作 | 效果 |
| --- | --- |
| 拖动表头右边界 | 调整当前列宽度 |
| 双击表头右边界 | 恢复当前列默认宽度 |
| 双击表头文字或空白区域 | 打开“调整表格列”窗口 |
| 在窗口中上下拖动列名 | 调整列顺序 |
| 切换列右侧的显示开关 | 显示或隐藏整列，隐藏后不占表格空间 |
| 点击“应用设置” | 同时保存顺序和显示状态 |
| 点击“恢复默认”并应用 | 恢复默认顺序与全部显示 |

取消或关闭窗口不应用草稿。隐藏列仍保留在设置窗口中，可重新开启；表格至少保留一列。多选列保持左侧，原有吸附操作列保持右侧，固定位置与显示状态独立。

列宽、顺序和隐藏状态按 `storageKey` 分别保存在当前浏览器；刷新后恢复，不同步到其它浏览器或设备。此处的表格布局只影响页面显示，不修改业务数据。Excel 导出字段顺序与显示状态由单独的导出设置管理。合计行、空数据行和入库批次的跨行单元格会随可见列同步调整。

新增表格的统一入口：

```vue
<table v-table-layout="{ storageKey: 'product-list', resizeMode: 'fit', minWidth: 64 }">
  <!-- 按默认业务顺序声明 colgroup、单行表头和数据行 -->
</table>
```

每列使用稳定的 `data-column-key`；必须显示的列设置 `data-column-hideable="false"`。原来的 `v-resizable-columns` 保留为兼容别名，普通页面无需另外导入弹窗或管理排序数组。

- [表格布局调整](docs/表格布局调整.md)：统一指令、配置参数、覆盖范围及合并单元格说明。
- [表格列顺序与显示隐藏](docs/表格列顺序拖动调整.md)：开关操作、保存规则及特殊表格的 composable 用法。
- [表格列宽拖动调整](docs/表格列宽拖动调整.md)：列宽限制、固定总宽度及键盘操作。

## Excel 导出字段设置

`src/components/common/ExportSettingsDialog.vue` 复用表格列设置弹窗，负责读取账号配置、调整字段顺序/显示状态、保存配置及触发页面导出；Excel 的数据映射、工作表结构和样式仍由各业务页面定义。

配置保存在 SQLite 的 `user_export_settings` 表中，以 `(user_id, scope)` 隔离，登录同一账号后可在其它设备继续使用。客户与供应商、付款与收款历史、应收与应付分别使用独立业务范围；接口仅接受当前范围允许的字段，并校验对应页面权限。

销售订单、客户/供应商、采购入库申请、采购订单、付款历史、收款历史、应收欠款、应付欠款及员工管理已接入公共设置弹窗。物流列表额外提供货物名称范围、地址截取和 Excel 模板选项；销售订单和客户应收对账还可应用模板工作台中已发布的版式。

| 接口 | 用途 |
| --- | --- |
| `GET /api/export-settings/{scope}` | 读取当前账号在指定业务范围内的列配置 |
| `PUT /api/export-settings/{scope}` | 保存列顺序和隐藏字段，服务端按范围白名单校验 |
| `GET/PUT /api/logistics-shipments/export-settings` | 读取已发布模板及当前账号配置，或保存模板选择与字段偏好 |

### 分类模板工作台

有系统设置权限的账号可进入「设置 → Excel 导出模板」，在分类间切换并新建或复制模板。当前分类如下：

- `物流运费`（`logistics`）：保留现有运费记录模板、货物名称范围、地址长度等导出选项。
- `销售订单`（`sales-orders`）：按提供的销售明细样表初始化默认版式，样表字段默认显示；应收、已收、未收和状态等字段也可自行显示。
- `对账单`（`reconciliation`）：按提供的客户对账样表初始化默认版式，样表中的 11 列默认显示；业务类型、本单变动和当前欠款等账务字段可按需加入。

#### 导入与编辑版式

新建模板时可以从内置版式开始，也可以在当前浏览器选择 `.xlsx` 样表。识别会读取标题、信息行、表头、明细区域、合并单元格、行高、列宽和页边距，并为字段绑定提供建议；用户可手动修正区域、拖拽或点选字段绑定到表头/信息行，也可在预览表格中按需插入或删除空白列。识别预览最多读取 80 行、40 列，文件上限为 10 MB。

上传文件只用于借鉴版式：工作簿在浏览器本地解析，不作为业务数据上传或保存；模板只保存识别后的字段、版式和样式配置。正式导出仍使用原销售订单筛选结果或客户账务明细。保存草稿写入 `export_templates`，发布后生成业务导出可选的版本。各分类分别加载字段和模板，避免销售与对账字段串用。

工作台可修改标题、信息字段位置与显隐、列顺序和宽度、行高、字体、字重、对齐、边框、合并规则及打印页边距。左侧预览随编辑更新，也可下载 `.xlsx` 核对最终样式；销售和对账预览文件由浏览器生成，Excel 样式库在下载预览时才加载。

#### 应用已发布模板

- 销售订单：在销售订单导出设置中选择内置样表或已发布模板。数据仍来自页面当前筛选结果，不经过分页切片；可继续调整字段并保存账号设置。
- 客户对账：在客户欠款详情导出设置中选择对账样表或已发布模板，数据仍来自当前客户的账务明细及筛选条件。供应商应付导出不使用此客户模板。
- 选择“系统默认格式”会沿用对应页面原有导出格式。模板选择和个人字段偏好按账号、业务范围保存。

| 接口 | 用途 |
| --- | --- |
| `GET /api/export-templates/categories` | 读取可用模板分类 |
| `GET /api/export-templates/{scope}` | 读取分类字段、内置版式、预览样例及模板草稿 |
| `POST /api/export-templates/{scope}` | 新建指定分类的模板草稿 |
| `PUT /api/export-templates/{scope}/{id}` | 保存草稿修改 |
| `POST /api/export-templates/{scope}/{id}/publish` | 发布当前草稿版本 |
| `POST /api/export-templates/logistics/preview` | 用示例物流单据生成服务端预览；销售/对账预览在浏览器本地生成 |
| `GET/PUT /api/export-settings/sales-orders` | 读取或保存销售订单导出设置及已发布模板选择 |
| `GET/PUT /api/export-settings/reconciliation` | 读取或保存客户对账导出设置及已发布模板选择 |
| `POST /api/logistics-shipments/export` | 用选定的已发布模板导出可访问的物流单据 |

## 权限与数据范围

### 身份关系

```text
员工档案 employees
  ├─ 可选登录账号 users
  ├─ employee_departments
  │    └─ 部门 departments（支持一名员工归属多个部门）
  └─ employee_roles
       └─ 角色组 roles
            ├─ role_permissions -> permissions
            ├─ role_stores -> stores
            └─ role_warehouses -> warehouses
```

员工可以没有登录账号，但登录账号必须绑定员工档案。员工可以同时归属多个部门，
`employee_departments` 的第一项为主部门。权限组成员维护使用员工 ID，因此可以先
建立员工档案、部门归属和岗位权限，之后再开通账号。部门归属不等于权限，权限组仍
通过 `employee_roles` 独立维护。

### 权限合并

- 多个角色组的权限编码取并集。
- 多个角色组的门店、仓库 ID 取并集，不会互相覆盖。
- 任一启用角色组具有 `full_access = 1` 时，账号为超级管理员并获得全部权限和全部数据范围。
- `canAccessAdmin` 只表示允许进入后台；后台具体大类仍需对应 `admin.route.*` 权限。
- `longSession` 只控制会话期限。任一角色启用后，该账号使用 365 天滑动续期；否则为 7 天。
- 未配置任何门店范围的非超级管理员不会看到门店订单，这不是“默认查看全部”。

### 集中接入

业务组件不要自行判断 `isSuperAdmin`、拼接角色权限或重复实现门店过滤。前端统一从 `useUserStore()` 获取当前账号，再调用：

```js
import {
  filterAccessibleOptions,
  filterRecordsByScope,
  hasPermission
} from '@/utils/accessControl'
```

后端接口必须使用权限装饰器，并在涉及门店或仓库数据时调用 `backend/utils/access_scope.py`。前端过滤用于界面体验，后端过滤才是数据安全边界。

## 移动端销售订单

后台“销售 / 销售订单”（`/admin/sales`，`UnifiedOrderList.vue` 的 `finance` 模式）在视口宽度不超过 `780px` 时使用订单卡片。点击卡片摘要展开收货信息、商品明细、金额和操作区，可同时展开多张订单。以下流程用于手机浏览后台销售订单；电脑端继续使用完整新增/修改页面，物流模式保留原有详情和物流操作。

### 分步新增

1. 点击“新增订单”，弹窗先询问“选择门店”，仅展示启用且当前账号可访问的门店。
2. 点击“下一步”，选择该门店的客户和仓库。客户支持按名称、联系人或电话搜索；切换门店会清空原客户和仓库选择。可展开“单据信息”，补充订单日期、项目名称、商品包装、物流服务、业务员、结算账户及含税设置。
3. 点击“开始填写”，在列表中生成“待提交”的新建订单卡片，自动填入客户的收货人、电话和地址，再填写商品、金额和备注。
4. 点击卡片底部“完成提交”才发送新增请求；成功后显示正式单号并更新订单列表。点击“取消”会移除本地草稿，不生成单据。

同一页面最多保留一张新增草稿。草稿只在当前页面内存中保存，刷新或离开页面后不保留；提交前不写入数据库，也不计入已保存订单数量。客户加载失败时可重试，未选齐客户和仓库时不能进入填写步骤。

### 卡片内修改与商品明细

在订单“更多”菜单点击“修改订单”，原卡片结构保留，收货人、收货电话、客户地址、应收金额、已收金额和备注直接变为已填值的输入框。商品区域继续显示明细摘要，操作方式如下：

| 操作 | 行为 |
| --- | --- |
| 新增商品 | 点击“商品明细”标题右侧的“新增商品”，打开明细弹窗 |
| 修改商品 | 点击商品行最右侧的铅笔图标，在弹窗中修改仓库、件数、数量、单价、商品备注及适用的税务字段 |
| 搜索商品 | 按名称、规格或编码搜索并从结果中选择，选项按订单门店和明细仓库过滤，规格与单位由商品资料带出 |
| 确认商品修改 | 点击弹窗“修改完成”，更新卡片中的本地商品摘要；取消或关闭弹窗则放弃该次明细修改 |
| 删除商品 | 点击商品行最右侧的删除图标，弹出“确认删除商品”并显示商品名称；点击“取消”保持商品、金额和件数不变，点击“删除商品”才移除该商品并重新计算金额和件数 |
| 保存整单 | 点击卡片底部“修改完成”，统一提交本次修改；点击底部“取消”则放弃整单未保存的更改 |

新增、删除或调整商品金额后，会按订单含税设置重算商品合计，并保留原有其他费用；件数按商品明细汇总，未收金额随应收和已收金额更新。商品弹窗确认和删除确认都只修改当前草稿，最终保存前不发送订单写入请求。保存失败时保留填写内容并显示错误，可修改后重试；保存中禁止重复提交。

已保存订单至少保留一项商品；新增草稿可暂时删除全部商品，但最终提交前必须添加有效商品并填写大于零的数量。卡片内修改适用于带有订单编号和商品明细的新格式销售订单，已审核订单需先撤销审核；新增、修改、完成及审核操作仍受各自权限和数据范围限制。

### 完成与审核

卡片底部的状态按钮取决于订单自身状态，在“全部”页签也遵循相同规则：

| 订单状态 | 状态按钮 | 操作结果 |
| --- | --- | --- |
| 未完成（`pending`） | 完成 | 弹出完成确认，确认成功后切换为“已完成” |
| 已完成（`completed`） | 隐藏完成及审核按钮 | “更多”菜单保留“撤销已完成”，确认后恢复为“未完成” |
| 已发货、未审核 | 审核 | 点击后显示滑动条，从左向右滑到末端才提交审核；未滑到末端会复位，也可取消 |
| 已发货、已审核（显示“已过帐”） | 撤销审核 | 弹出反审核确认，成功后恢复为“已发货”，重新显示“审核” |

“完成”只切换订单完成状态，客户账户入账遵循[销售订单审核](#销售订单审核)规则。审核按钮在请求成功后更新；审核失败保留原状态并提示错误，可重新操作。审核和撤销审核仍由服务端校验订单格式、客户关联、权限及后续核销等业务条件。

## 财务与客户账户规则

### 账户口径

- `customers.initial_receivable` 保存客户期初欠款，`initial_receivable_at` 保存录入或最后修改时间。
- `customers.balance` 保存客户储值余额，`balance_at` 保存储值调整时间。
- `customers.receivable` 保存客户当前应收欠款，由期初欠款、订单欠款、收款和退货联动计算，欠款始终使用正数。
- 修改期初欠款时，应收欠款自动调整：`新应收 = 旧应收 - 旧期初欠款 + 新期初欠款`。
- 输入 0 或留空保存客户时，系统会清空对应的金额字段和时间戳字段。
- 客户账户净额按 `balance - receivable` 计算；结果为负数表示客户仍有欠款。
- `customer_account_transactions` 保存订单审核、收款审核及其反审核流水，用于后续对账和追溯。

### 销售订单审核

只有已发货、采用新数据结构并已关联客户的销售订单可以审核。审核后的页面状态显示为“已过帐”，并禁止修改、删除；反审核成功后恢复为“已发货”，重新允许修改和删除。

审核时先计算订单本次应收，再优先使用客户储值，剩余部分增加客户应收欠款：

```text
订单本次应收 = max(应收金额 - 本次已收, 0)
使用储值     = min(客户储值余额, 订单本次应收)
当前应收净增 = 订单本次应收 - 使用储值
```

应收欠款列表中的“增加应收”统计已审核订单的本次应收总额，“收回欠款”包含审核时使用的客户储值和后续收款中的现金核销，当前应收则直接读取客户账户的实时欠款。订单审核和反审核都会写入客户账户流水。若该订单形成的欠款已经被后续收款单核销，系统会阻止直接反审核，避免破坏对账链路。

### 收款单状态与入账

| 数据库状态 | 页面含义 | 是否影响客户账户 | 可执行操作 |
| --- | --- | --- | --- |
| `draft` | 待审核 | 否 | 审核、打印、修改、删除 |
| `audited` | 已审核 | 是 | 反审核、打印 |

收款单采用“先保存、后审核”模式。选择客户后加载该客户的未结清单据；默认“自动抵扣”模式仅显示自动抵扣状态和金额汇总，不展示逐笔列表。自动模式按单据日期从早到晚分配，并随实收、优惠金额变化重新计算，最后一张可部分抵扣。切换“手动抵扣”后显示欠款单据及选择框，按勾选顺序分配，列表默认每页10笔并支持翻页；分页只改变显示，不影响跨页抵扣计算。手动模式修改金额不会自动勾选其他单据，切回自动则恢复最早优先。可用抵扣金额为实收金额加优惠金额，两种模式下未用于核销的实收金额均转为预收储值；手动模式全部取消勾选时，全部实收计入预收，优惠金额必须被已选欠款覆盖。

草稿保存抵扣方式，重新编辑时恢复自动或手动模式，但不会改变客户应收欠款或储值余额。手动模式保存抵扣来源和金额，审核时在事务内重新校验所选单据的实时余额；余额不足时拒绝审核并提示重新选择。自动模式按审核时最新欠款核销；未指定抵扣方式的旧接口同样保留自动流程：

```text
优惠金额先抵减欠款
  -> 实际收款抵减剩余欠款
  -> 超出欠款的实收金额转为预收储值
  -> 更新客户账户
  -> 写入 customer_payment 流水
```

例如客户欠款 `2000.00` 元，收款 `2200.00` 元，优惠 `100.00` 元，点击自动抵扣选中全部欠款后：最终核销欠款 `2000.00` 元，其中现金核销 `1900.00` 元，剩余 `300.00` 元转为客户预收储值。

反审核会恢复本单核销的欠款并扣回本单产生的预收储值。如果这部分预收储值已经被后续订单使用，系统会拒绝反审核。

## 库存业务规则

### 入库单状态

| 数据库状态 | 页面含义 | 是否影响库存 | 可执行操作 |
| --- | --- | --- | --- |
| `draft` | 待审核 | 否 | 审核、红冲 |
| `reviewed` | 已审核 | 是 | 反审核 |
| `posted` | 已过账，兼容历史数据 | 是 | 反审核 |
| `cancelled` | 已红冲 | 否 | 重新启用、删除 |

前端把已提交到服务器的 `draft` 显示为“待审核”。`posted` 是旧数据兼容状态，新审核流程使用 `reviewed`。

### 入库流程

```text
填写入库单
  ├─ 保存草稿 -> Pinia 内存 -> 不访问服务器、不改变库存
  └─ 提交审核 -> 保存为 draft -> 入库记录显示待审核
                              -> 审核成功后写入库存余额与库存流水
                              -> 反审核时回退对应库存与流水
```

核心约束：

- 门店确定后，只能选择归属该门店的仓库、供应商和物料。
- 原材料采购入库提交审核时必须选择供应商。
- 有效明细必须包含物料、正数实收数量和批次号。
- 审核和库存写入在同一数据库事务中完成。
- 未审核单据只进入入库记录，不计入库存数量和库存金额。
- 已审核单据不能直接删除，必须先反审核。
- 待审核单据红冲后可以重新启用；已红冲单据可以物理删除。

### 出库记录

`StockRecordList.vue` 通过 `mode` 复用两种模式：

- `INBOUND`：读取入库单；未关联采购订单的其他入库和生产入库可执行审核操作，采购订单关联入库在保存时过账。
- `OUTBOUND`：读取销售订单，仅展示成品流向和明细，不执行审核、反审核、红冲或删除。

### 原材料库存与金额

原材料库存相关页面以 `/api/stock-balances?type=raw-material` 为库存数据源：

- `InventoryList.vue` 的 `raw-material` 模式统一维护原材料档案，按物料、门店和仓库汇总库存数量，并展示已审核出入库流水。
- 库存金额由当前库存数量和已审核入库流水的平均单位成本计算。
- `averageUnitCost` 为平均单位成本。
- `inventoryAmount` 为库存金额。
- 历史入库流水缺少单价时按零成本参与数量口径，避免虚增库存金额。

### 原材料触屏出库

- 触屏端和后台端都先保存为 `draft` 草稿，审核成功后才扣减原材料库存、创建成品入库并写入库存流水。
- 后台端支持多行原材料和成品入库明细；触屏端的可操作原材料范围由页面配置控制。
- 反审核会回补原材料库存、取消关联成品入库，并将单据恢复为待审核草稿。
- 触屏端已审核卡片的“审核后剩余库存”使用审核时逐行保存的库存快照，后续库存变化不会改变历史余额；未审核卡片继续显示实时预计余额。升级前没有快照的记录显示“历史库存未记录”，反审核重审后保存新的快照。
- 旧 `/api/materials` 使用/生产流水接口已经下线，库存统一由入库、出库审核和 `stock_movements` 维护。

接口字段、权限和状态变化详见 [原材料出库 API](docs/API接口文档.md#8-原材料触屏出库)。

库存快照回归检查：`python -m unittest discover -s tests -p test_material_outbound_stock_history.py -v` 和 `node tests/browser/material_display_stock_history.mjs`。测试使用内存数据库和模拟接口，覆盖逐行扣减、后续库存变化、反审核重审、失败回滚和触屏刷新。

## 主要页面

| 路由 | 页面 | 主要数据来源 |
| --- | --- | --- |
| `/admin/products` | 兼容旧商品入口，跳转 `/admin/inventory` | — |
| `/admin/materials` | 兼容旧原材料入口，跳转 `/admin/inventory/materials` | — |
| `/admin/purchase/orders` | 采购订单（`PurchaseList.vue`，`mode: orders`） | `/api/purchase-orders` |
| `/admin/purchase/orders/create` | 新增采购申请（公共表单） | `/api/purchase-orders`、门店/供应商/原材料/单位接口 |
| `/admin/purchase/orders/edit/:id` | 编辑采购申请（公共表单） | `/api/purchase-orders/:id` |
| `/admin/purchase/orders/audit/:id` | 补齐采购信息并审核（公共表单） | `/api/purchase-orders/:id`、`/api/purchase-orders/:id/audit` |
| `/admin/purchase/orders/:id` | 查看采购申请（公共表单） | `/api/purchase-orders/:id` |
| `/admin/purchase/suppliers` | 供应商管理 | `/api/suppliers` |
| `/admin/purchase/inbound` | 采购入库（`PurchaseList.vue`，`mode: inbound`） | `/api/stock-inbounds?type=raw-material`、`/api/suppliers`、`/api/warehouses` |
| `/admin/purchase/inbound/create` | 新增进货单（公共表单） | `/api/stock-inbounds`、门店/供应商/仓库/原材料/单位/库存余额接口 |
| `/admin/purchase/inbound/edit/:id` | 修改未审核进货单（公共表单） | `/api/stock-inbounds/:id` |
| `/admin/purchase/inbound/:id` | 查看、打印进货单（公共表单） | `/api/stock-inbounds/:id`、`/api/print-templates` |
| `/admin/purchase/inbound-settlement` | 采购审核：补齐供应商、单价和结算归属 | `/api/stock-inbounds/:id/settlement`、`/assign-supplier`、`/confirm-payable` |
| `/admin/purchase/orders`（详情 / 发票记录） | 采购发票登记、分配、确认和撤销 | `/api/purchase-invoices` |
| `/admin/purchase/returns` | 采购退货、批次库存扣减、应付冲减和贷项 | `/api/purchase-returns` |
| `/admin/purchase/returns/create` | 新增采购退货（公共表单） | `/api/purchase-returns/options`、`/api/suppliers/:id/purchase-return-sources`、`/api/purchase-returns` |
| `/admin/purchase/returns/edit/:id` | 修改采购退货草稿（公共表单） | `/api/purchase-returns/:id`、可退入库批次接口 |
| `/admin/purchase/returns/:id` | 查看采购退货、审核/反审核（公共表单） | `/api/purchase-returns/:id`、`/audit`、`/reverse-audit` |
| `/admin/inventory` | 成品库存与商品档案管理 | `/api/products/inventory`、`/api/products` |
| `/admin/inventory/materials` | 原材料库存与档案管理 | `/api/raw-material-products`、`/api/stock-balances`、`/api/stock-movements` |
| `/admin/inventory/material-outbounds` | 原材料出库录入、修改、审核与触屏配置 | `/api/material-outbounds`、`/api/material-outbounds/admin`、`/api/material-outbound-settings` |
| `/admin/stock/in` | 入库记录 | `/api/stock-inbounds` |
| `/admin/stock/out` | 出库记录 | `/api/orders` |
| `/admin/inventory/warehouse` | 仓库管理 | `/api/warehouses` |
| `/admin/sales` | 销售订单；移动端分步新增及卡片内修改 | `/api/orders` |
| `/admin/sales/create` | 新增或复制销售订单（公共表单） | `/api/orders`、`/api/orders/history-price` |
| `/admin/sales/edit/:id` | 修改销售订单（公共表单） | `/api/orders/:id` |
| `/admin/sales/returns` | 退货订单 | `/api/returns` |
| `/admin/sales/returns/create` | 新增退货单 | `/api/stores`、`/api/customers`、`/api/warehouses`、`/api/returns` |
| `/admin/sales/returns/edit/:id` | 修改退货单草稿 | `/api/returns/:id` |
| `/admin/sales/customers` | 客户管理 | `/api/customers` |
| `/admin/stores` | 门店管理 | `/api/stores` |
| `/admin/finance/receivables` | 应收欠款 | `/api/customers/receivables` |
| `/admin/finance/payment-history` | 收款历史 | `/api/payment-receipts` |
| `/admin/finance/payables` | 应付欠款，共用应收汇总；欠款详情跳转独立对账页面 | `/api/suppliers/payables`、`/api/suppliers/:id/initial-balances` |
| `/admin/finance/payables?tab=reconciliation` | 应付欠款内的正式对账页签，快照确认和期间锁定 | `/api/supplier-reconciliations` |
| `/admin/finance/supplier-payments` | 付款历史，共用收款历史；付款单录入、审核、反审核和银行流水 | `/api/supplier-payments` |
| `/admin/finance/supplier-payments?tab=refund` | 付款历史内的退款入账页签 | `/api/supplier-refunds` |
| `/admin/finance/bank-accounts` | 银行账户管理 | `/api/bank-accounts`、`/api/upload/bank-*` |
| `/admin/finance/debt-details/:type/:targetId` | 客户/供应商共用的独立欠款详情页面，支持刷新和返回 | `/api/customers/:id/debt-details` 或 `/api/suppliers/:id/debt-details` |
| `/admin/settings/export-templates` | 分类 Excel 模板工作台：导入识别、字段绑定、预览和发布 | `/api/export-templates/*` |
| `/admin/system/print-template` | 打印模板管理和设计器 | `/api/print-templates` |
| `/admin/system/operation-logs` | 操作日志查询、筛选和清空 | `/api/admin/operation-logs` |
| `/admin/hr/employees` | 员工档案、登录账号和头像维护 | `/api/admin/employees`、`/api/admin/employees/:id/avatar` |
| `/admin/hr/departments` | 部门配置和部门员工管理 | `/api/admin/departments`、`/api/admin/employees` |
| `/admin/hr/qualifications` | 公司资质文件夹；`?folderId=:id` 查看目录内文件 | `/api/hr/qualifications/folders`、`/api/hr/qualifications?folder_id=:id` |
| `/admin/hr/qualifications/create?folderId=:id` | 在当前目录新建自定义文件 | `/api/hr/qualifications` |
| `/admin/hr/qualifications/:id/edit` | 编辑文件名称及字段标题、内容 | `/api/hr/qualifications/:id` |
| `/admin/hr/qualifications/:id` | 后台文件预览、分享二维码和游客开关 | `/api/hr/qualifications/:id`、`/api/hr/qualifications/:id/share` |
| `/share/qualifications/:token` | 游客独立浏览页，无后台菜单；仅分享开启时返回内容 | `/api/hr/qualifications/share/:token` |

供应商财务菜单只保留“应付欠款”和“付款历史”。`Receivables.vue` 由路由传入 `receivable/payable` 模式，按客户/供应商切换接口、字段和金额摘要；点击“欠款详情”跳转 `/admin/finance/debt-details/:type/:targetId`，由 `views/admin/finance/DebtDetails.vue` 共用独立页面，使用完整后台内容区，不再使用详情弹窗。页面保留客户商品展开和供应商账务来源、基础开票状态、筛选、分页、打印；通过 `name/storeId` 传入名称和门店范围，支持直接刷新与返回欠款列表。供应商的应付、预付款和贷项分开展示，不能仅替换客户文案或使用旧档案余额。

应付列表与供应商详情使用 `净结算额 = 应付欠款 - 预付款 - 退货贷项` 金额关系，详情同时显示 `期末应付 = 期初应付 + 期间应付变动`；详情净结算额按接口期末余额以分计算，不修改账务数据。财务筛选采用 `docs/组件样式规范.md` 的搜索网格、标签上下布局、38px 控件、日期范围和响应式断点。欠款详情的客户/供应商账务表、商品展开行及正式对账列表和快照明细使用完整横纵网格线，统一左对齐，末列与分页保留右侧内边距；表格及打印明细中的零金额、零数量显示为 `-`，顶部汇总、输入框和账务计算使用的原始数值保持不变。付款单和收款单整行文字显示为绿色，采购入账冲销、采购退货和销售退货整行文字显示为红色，其它业务保持默认色。金额对齐为本页面约定，不改变其他列表的对齐规则。

应收/应付欠款列表、客户/供应商欠款详情及正式对账列表和快照明细复用全局 `v-table-layout`，支持列宽调整、列排序和显示隐藏。采用固定总宽度模式，保留横向滚动；不同模式和用途分别保存浏览器偏好，同类往来单位详情共用配置。应付账务明细将单号和业务类型拆为独立列，应收账务明细的业务类型直接以文字展示；操作列不参与列宽调整，合计行和商品展开行随布局同步，接入方式见 [统一表格布局](#统一表格布局)。

`PaymentHistory.vue` 由路由传入 `receipt/payment` 模式，收款和付款通过 `src/components/common/FinanceDocumentDialog.vue` 复用弹窗结构样式。新增收款先选择门店，再加载该门店的客户；客户下拉仅展示姓名，切换门店会清空客户及抵扣选择。收款抵扣支持手动勾选和按历史最久单据自动分配，具体口径见“收款单状态与入账”。供应商付款读取 `/api/supplier-payments`；从欠款行发起收款/付款会带入往来单位和门店。付款单录入、保存仅预览，草稿不影响账单或银行；审核时自动抵扣当前应付欠款并扣减银行余额，不需要勾选核销开关、手工分配或另做余额核销。后台按业务日期及流水 ID 从早到晚匹配同门店、同供应商的有效未锁定应付，扣除已付款和退货金额；没有可抵扣欠款或实际付款超出欠款时，仅超出部分计入预付款。录单的付款抵扣明细只读，采购发票的分配编辑不变。审核事务内重新读取最新余额，不信任草稿预览。反审核追加冲销流水并恢复应付和银行余额。

付款不再使用 `autoAllocate` 开关，也不需要新的数据库字段；旧数据库如果已经存在 `auto_allocate` 列，保持兼容但不再读取。旧草稿或反审核单直接审核时同样自动抵扣欠款，不要求编辑开启开关。已审核历史流水不自动改写；以前因空分配记成预付款的单据，在未锁定且预付款未被使用时可反审核原单并重新审核，无需新增第二张付款单；未开票来源仍须填写付款原因并满足见票付款规则。例如应付 19000 元、支付 5000 元，审核后应付 14000 元、预付款 0 元，银行净扣款为 5000 元。部署时更新 `frontend/` 构建产物并重启后端容器，避免界面和运行中的入账逻辑仍使用旧版本。

供应商退款和正式对账不再提供独立菜单/页面，而是在付款历史的“退款入账”和应付欠款（或供应商对账页面）的“正式对账”页签内处理；退款审核增加银行余额，正式对账确认仍锁定期间。各业务继续使用原有独立权限、版本号、幂等键和门店范围，不因页面合并扩大授权；仅有退款或正式对账权限的账号也可进入对应页签。旧 `/admin/finance/supplier-refunds`、`/admin/finance/supplier-reconciliations` 分别跳转到上述页签，旧 `/admin/finance/supplier-statement/:supplierId` 及应收/应付列表的 `statementId` 链接转到共用欠款详情页面，链接可继续使用。

采购订单、采购入库和采购退货保留独立路由及菜单权限，共用 `src/views/admin/purchase/PurchaseList.vue`。
路由通过 `mode: 'orders'`、`mode: 'inbound'` 或 `mode: 'returns'` 切换标题、筛选条件、表格列和操作；页面样式写在组件内的 `<style scoped>`，切换路由会重置筛选。
采购订单已接入 `/api/purchase-orders`，支持新增申请、编辑、审核和查看。申请阶段供应商可暂不填写，未勾选发票时单价和金额可暂不填写；勾选发票时含税单价和自动计算的含税金额必填。审核时必须补齐供应商和单价；审核通过后从采购订单发起关联入库，补充仓库、应收数量和实收数量。

采购订单列表的采购申请单、直接入库单均进入“审核采购申请”公共表单，使用相同明细列和完整底部财务区域。审核录入默认补足 8 行，超过 8 行的明细完整保留，空白行不提交；锁定申请物料不再把审核表格压缩为 1 行。两类单据均保留采购人、申请备注、折后金额、其它费用、已付金额、需要发票、付款方式及应付汇总。直接入库单仅在底部第一排申请备注右侧增加结算归属，并缩短备注区域；结算备注与付款方式位于下一排。已入库物料、仓库、数量、批次仍只读，审核不重复入库。直接入库的采购财务快照存入 `stock_inbounds.procurement_finance`，原仓库备注不变；折后金额加其它费用按明细金额分摊应付，已付金额自动核销，对公付款使用独立 `purchase_inbound_payment` 来源扣款，异常整笔回滚。

采购订单各录入状态的“需要发票”位于顶部第一排操作区，文字和复选框加大；新增及首次补齐未定价的仓库单据默认勾选，已保存的选择原样回显。勾选后，在采购单价右侧依次显示含税单价、税点和含税金额，含税单价及自动计算的含税金额必填，新增税点默认 13%，已保存的税点原样回显。含税单价和采购单价双向计算；从含税单价反算时，采购单价界面显示四位小数，但计算和提交保留完整精度。含税价录入的行按数量乘含税单价计算含税金额，税额为含税金额减未税金额，保存、审核和关联入库保留计价来源，避免反算舍入产生分差。未手动调整的折后金额跟随含税合计；取消勾选后隐藏税务列并按不含税金额计算。录入表格压缩商品和数量列，行内增删按钮固定为同一排，剩余宽度分配给备注。普通采购明细持久化税点及税额，关联入库继承采购税点并按实收数量重算税额。仓库申请模式仍不展示采购金额和发票控件，直接入库选择无需结算时不要求采购金额。

采购订单记录申请、折后金额、其它费用、已付金额和履约承诺，关联采购入库记录实际到货和库存位置。采购申请审核通过后由仓库关联入库，关联入库保存时直接写入库存并回写采购明细实收数量，不再进入库存记录页二次审核。独立进货单采用“仓库先入库、采购后审核”：仓库录入实收数量、仓库和批次后，点击保存即在同一事务中审核入库，默认标记 `pending_supplier`；采购人员进入“采购 / 采购审核”补齐逐行供应商、单价、税率、结算归属和备注，再确认应付。也可在采购审核选择 `none` 无需结算。补录采购信息不重复增加库存，补价会同步重算原入库流水成本。独立入库的反审核、红冲、重新启用和删除仍在库存记录页面完成。

采购申请提供折后金额（默认随明细合计填充）、其它费用、已付金额、付款方式和“需要发票”。付款方式为现金、微信、承兑、公对公、其它；公对公选择本门店预设账户，眼睛按钮切换最新余额显隐，其它需填写付款说明。保存采购申请时，对公账户按已付金额扣款，余额不足则整个保存事务回滚；编辑时冲销原扣款并重新入账，删除未审核采购单时退回原扣款。未入库的未付应付为折后金额加其它费用减已付金额。关联入库保存过账后确认应付并自动核销采购单已付金额，不再次扣款；后续剩余应付仍可通过供应商付款模块支付。采购列表将履约、开票和付款状态分开，已审核且没有入库的订单提供反审核入口。

第一阶段应付/归属逻辑集中在 `supplier_ledger.py/supplier_finance.py`，第二阶段付款、余额核销和发票逻辑集中在 `supplier_settlement.py/supplier_payments.py/purchase_invoices.py`，第三阶段退货、退款和正式对账分别集中在 `purchase_returns.py/supplier_refunds.py/supplier_reconciliations.py`，期间控制由 `supplier_periods.py` 统一处理。前端复用 `src/components/admin/purchase/` 下的归属、付款/发票、退货和核销组件，以及 `src/components/admin/finance/` 下的对账与内嵌面板，样式共用 `supplier-finance.css`。新表在重启后端后的首次数据库访问时自动创建，不迁移旧 `suppliers.payable`，不回填历史已审核入库应付。部署前备份数据库和上传目录，普通角色在权限组中授予新的中文付款、发票、退货、退款、正式对账及核销权限。采购退货与销售退货保持独立。

独立的采购费用归属功能已移除，采购申请中的“其它费用”仍保留。升级前请备份数据库；重启后端后的首次数据库访问会删除旧 `purchase_expense_lines` 表（含其记录和索引）及对应权限关联，不改写已过账的供应商账务和库存流水。

“应付欠款”右侧余额操作查看/核销预付款和贷项；核销不再次扣款。付款审核默认允许未开票来源，但必须填写原因；“见票付款”开关开启后须先开票，或由具备豁免权限的审核人确认。“采购 / 采购订单 / 详情 / 发票记录”支持内嵌登记、编辑、删除、确认及撤销。普通采购订单审核通过后即可按订单明细提前登记和确认发票，不要求先入库；直接入库单仍以已确认的实际应付为来源，也可合并同门店同供应商其他单据。列表区分整张发票金额、本单分配金额和“已确认待入库”金额；确认后同步刷新采购列表和详情汇总。实际入库形成应付时自动匹配已确认的订单发票，分批入库逐批匹配，不重复计算开票金额。提前开票不生成应付、不增加库存、不产生银行流水，撤销发票不撤销已发生付款。财务附件按登录和门店范围私有下载。

独立采购发票页面和菜单已移除，旧 `/admin/purchase/invoices?documentId=发票ID` 地址自动跳转到关联采购单据的发票记录。普通角色需同时具备采购订单页面权限和“采购订单发票 / 查看采购订单发票”权限（沿用 `admin.route.purchase.invoices` 编码）；新增、编辑、删除、确认、撤销仍分别授权。提前开票增加 `purchase_invoice_order_allocations/purchase_invoice_order_matches` 两张表，由首次数据库访问自动创建，原有发票与入库应付分配原样保留。订单已有未作废发票时，须先撤销确认并删除相关发票才能反审核；有历史发票记录的订单不能物理删除。已锁定应付不提供开票额度，已锁定发票或匹配应付不能撤销。

新建采购发票或选择供应商时，自动按当前单据剩余可开票额度填入分配明细的数量、未税金额及税额。首次开票使用已保存的采购金额和税额，部分开票扣除已确认的分配，税额按来源比例计算并保留可核对的尾差；历史未登记数量或只有基础开票记录时，数量默认 0，不推测已开票数量。填入后可手动修改，刷新来源余额和编辑已有发票不会覆盖录入值，合并其他单据不会自动分配其他订单。此功能不新增数据库字段，也不自动保存或确认发票。

采购单据详情底部提供“登记发票”，直接切换到发票记录页签的新建表单并聚焦发票号码。已确认开票金额达到或超过单据含税金额（与已确认实际应付取较大值，按分比较）时，底部和发票记录工具栏改为“撤销发票”，草稿不计入已开票金额。多张可撤销发票须选择其中一张，跨单据发票会提示整张撤销的影响范围；撤销后刷新列表和详情汇总。确认弹窗复用 `CustomModal.vue`，保留独立的登记、撤销权限及对账锁定限制；只有基础开票记录而没有可撤销正式发票时，撤销按钮禁用。

采购订单详情采用紧凑布局：状态放在标题旁，基础信息使用响应式网格，金额摘要区分含税、未税、税额及实际入库确认应付，付款和开票状态与对应金额一起展示。有折后金额差异或其它费用时补充订单应付明细，物料表明确标注未税单价和未税金额；到货进度仅在物料区汇总，混合单位继续按完成行数显示。空备注不展示，反审核与入库、发票操作分组，底部操作栏固定；采购入库详情、表格列宽拖动、接口和账务计算保持不变。

第二、三阶段早期专项测试已清理，正式运行不依赖额外预览服务。

### 公共单据录入组件

`src/components/admin/BusinessDocumentForm.vue` 统一表头、扩展信息、明细表、金额汇总、确认弹窗和打印控件；样式写在组件内的 `<style scoped>`。销售订单、销售退货、采购申请、进货单和采购退货路由直接使用该组件，不再通过独立表单转接。采购订单、采购入库和采购退货列表统一由 `PurchaseList.vue` 承担，分别使用 `orders`、`inbound` 和 `returns` 模式。

#### 基础资料快捷入口

公共单据的可编辑下拉框底部提供绿色「+新增」入口。点击只跳转到对应管理页，不会把入口写成单据字段，也不会改变该页面的权限要求。仓库入口同时覆盖表头和可编辑明细行。

| 下拉选项 | 跳转地址 |
| --- | --- |
| `+新增门店` | `/admin/stores` |
| `+新增客户` | `/admin/sales/customers` |
| `+新增供应商` | `/admin/purchase/suppliers` |
| `+新增仓库` | `/admin/inventory/warehouse` |

客户与供应商候选范围沿用各单据原有筛选规则。在候选范围内，按实际选择次数从多到少排序，次数相同时最近选中的排在前面；无记录的选项保持原有顺序。[documentPartyUsage.js](src/utils/documentPartyUsage.js) 将两类记录分别保存在本浏览器的 `localStorage`（键为 `business-document-party-usage:v1`），不修改客户或供应商档案。

#### 业务逻辑与路由参数

`src/composables/documents/` 保存单据业务逻辑。composable 是在组件初始化时调用的 Vue 函数，用于组织响应式状态、字段联动和生命周期；这些文件不是额外页面，也不是后端 API。

| 文件 | 职责 |
| --- | --- |
| `documentModels.js` | 定义单据类型、字段名称和打印类型；提供日期/金额工具、采购申请/进货单/采购退货请求体映射、校验和行金额计算 |
| `useBusinessDocument.js` | 按 `documentType` 选择业务模块，把表单、税务开关、行操作和打印变量转换成公共组件使用的 `ui` 接口 |
| `useDocumentDraft.js` | 保存、恢复销售退货/采购申请/采购入库/采购退货草稿及滚动位置，提供确认关闭或采购申请、采购退货保存成功时使用的草稿清除方法 |
| `useDocumentValidation.js` | 管理字段引用、就地校验气泡和定位 |
| `useSalesDocument.js` | 销售订单基础数据、客户/商品搜索、客户历史价格、件数换算、内存草稿恢复、复制、收款欠款、保存和打印；可编辑表单明细最低 8 行，超过 8 行按实际条数展示 |
| `useReturnDocument.js` | 成品/原材料退货基础数据、单据回填、应退金额/本次退款/核销金额、保存、只读状态和打印 |
| `usePurchaseOrderDocument.js` | 采购申请基础数据、申请日期与预计到货日期联动、逐行仓库/供应商、可选单价/金额、付款信息、保存和审核 |
| `usePurchaseDocument.js` | 供应商/原材料/库存选择、应收与实收数量、批次/货位、采购订单关联、进货单加载与保存、保存后的单据 ID 和打印 |
| `usePurchaseReturnDocument.js` | 采购退货门店/供应商、来源入库批次、可退数量、原成本与确认金额差异、草稿保存和恢复、历史详情、审核/反审核；不复用采购订单或销售退货的接口及账务逻辑 |

调用关系为：路由 → `BusinessDocumentForm.vue` → `useBusinessDocument.js` → 对应业务模块。公共界面复用布局，各业务模块保留自己的请求字段、金额含义和保存行为。

| 参数 | 含义与当前入口 |
| --- | --- |
| `documentType` | `sale` 为销售订单；`sale-return` 为销售退货；`purchase-order` 为采购申请；`purchase` 为进货单；`purchase-return` 为采购退货 |
| `action` | 接受 `create`、`edit`、`copy`、`view`、`audit`；采购申请提供新增/编辑/审核/只读查看，销售提供新增/编辑/复制，销售退货提供新增/编辑，进货和采购退货提供新增/编辑/只读查看 |
| `documentId` | 编辑、审核或查看时传入的已有单据 ID |
| `purchaseOrderId` | 从采购订单发起入库时，由查询参数传入采购订单 ID，用于加载可入库明细并保留关联 |
| `productType` | 退货商品类型，默认 `finished-product`，支持 `raw-material`；进货适配器固定使用原材料 |
| `printOnOpen` | 入库或仓库申请查看路由带 `?print=1` 时，在数据加载成功后打开打印模板选择器 |

销售复制入口为 `/admin/sales/create?copyFrom=<订单ID>`。后台对公共表单按 `route.fullPath` 设置组件 `key`，使路由切换后重新初始化对应业务状态；销售内存草稿恢复仍由销售适配器处理。销售、销售退货和进货分别使用打印模板业务类型 `sale`、`return`、`purchase`。采购入库申请列表每行均提供打印入口：已有入库批次打印入库单，无批次时通过 `/admin/purchase/inbound/application/:id?print=1` 只读查看并打印申请单，复用 `purchase` 模板。入库和补充入库收纳在行内三点菜单；采购订单页和采购退货暂不提供打印入口。

采购退货新增、编辑和详情统一进入公共表单，不再使用列表内的独立录入弹窗。明细必须选择该门店、供应商已确认应付的可退原材料入库批次，仓库、批次、货位和原单价由来源带出且只读；可编辑表单默认 8 行，空行不提交，同一来源不能重复选择，退货数量不能超过可退数量，确认退货金额与原成本不一致时必须填写差异原因。已保存退货的门店、供应商不可更换；只读详情使用历史明细快照，不依赖可退批次接口。切换菜单保留独立采购退货草稿，保存或确认关闭后清除；编辑草稿恢复时校验服务端版本。保存仍只生成草稿，审核才扣库存并冲减应付或形成贷项。

进货单保存使用 `/api/stock-inbounds`。独立进货单提交 `status: 'draft'`、`postOnSave: true` 和幂等键，由后端在同一事务中保存并审核为 `reviewed`，实收数量立即入库；此操作仍要求 `admin.inventory.stock_inbound.audit` 权限，失败整笔回滚。仓库录入页不展示结算归属、结算备注和单价金额，供应商及采购单价留空；保存后转为只读并清除会话草稿。关联采购订单入库及其他不传 `postOnSave` 的接口调用仍只保存草稿，再由入库审核写库存。采购审核继续使用现有归属/应付接口，权限代码不变；已确认应付的采购信息不得直接改写。

## 公司资质与外部二维码

入口为“人事行政 / 公司资质”。“新建文件夹”只创建目录；进入目录后点击“新建文件”，填写文件名称和多组“字段标题 / 字段内容”。文件默认属于当前目录，表单不再提供所属文件夹下拉框。初始证书字段仅作为填写模板，标题和内容均可修改，支持新增、删除字段，保存后按录入顺序以网页显示。

后台目录、文件查看/新增/编辑和分享设置统一要求已登录、具备后台访问资格及 `admin.route.hr.qualifications` 权限。目前未拆分单独的新增、编辑或分享操作权限，授权该页面即同时授权上述操作。

### 分享使用流程

1. 打开文件预览，点击“分享二维码”。
2. 开启“允许游客访问”，首次开启时服务端生成该文件的随机分享标识。
3. 复制外部访问链接，或下载 PNG 二维码用于产品标签；可通过“打开预览”检查页面。
4. 客户扫码后只看到该文件的名称和字段内容，无后台侧栏、顶栏、编辑按钮或文件夹列表。
5. 关闭开关后，后续游客读取返回 `404`。已打开的页面在可见状态下每 30 秒检查一次，切回页面时也会重新检查并在失效后清空展示。

新文件默认关闭分享，升级前的文件也不会自动公开。关闭再开启沿用原链接，方便复用已印刷的二维码；编辑文件后，原链接在下次读取时展示最新内容。当前没有自动到期或链接轮换功能，关闭分享也不能撤回客户已经保存的截图或内容。

分享链接使用 `/share/qualifications/:token`，其中 `token` 是服务端生成的 43 位随机标识，不是文件 ID。持有链接的任何人均可在开关开启期间浏览该文件；它不会授予后台登录、目录查询或修改权限。未登录用户将地址改为 `/admin/...` 时仍需登录，受保护的业务 API 也继续独立校验登录与权限。

二维码在浏览器本地生成，不调用外部二维码服务。链接使用当前浏览器的域名和端口；面向客户发放前，须通过客户可访问的系统地址打开后台再生成二维码，具体见[游客二维码部署](#游客二维码部署)。

### 关键接口

| 方法 | 地址 | 访问要求 / 用途 |
| --- | --- | --- |
| `GET` / `POST` | `/api/hr/qualifications/folders` | 后台权限；查询 / 新建目录 |
| `GET` | `/api/hr/qualifications?folder_id=:id` | 后台权限；查询当前目录文件 |
| `POST` | `/api/hr/qualifications` | 后台权限；提交 `folderId/title/fields` 新建文件 |
| `GET` / `PUT` | `/api/hr/qualifications/:id` | 后台权限；查看 / 编辑文件 |
| `GET` / `PUT` | `/api/hr/qualifications/:id/share` | 后台权限；读取分享设置 / 提交布尔值 `enabled` |
| `GET` | `/api/hr/qualifications/share/:token` | 无须登录；仅在分享开启时返回该文件的 `title/fields` |

请求参数、数据结构、长度限制、错误码及迁移规则见 [API 文档第 21 章](docs/API接口文档.md#21-公司资质自定义文件与二维码分享)。公司资质保存的是结构化内容，与“检测报告”的 PDF/文件管理及分享接口独立。

## 员工与头像关键接口

| 方法 | 地址 | 用途 |
| --- | --- | --- |
| `GET` | `/api/admin/employees` | 查询员工档案、部门、账号和头像路径 |
| `POST` | `/api/admin/employees` | 创建员工档案，可同时开通登录账号 |
| `PUT` | `/api/admin/employees/:id` | 修改员工档案、密码和账号状态 |
| `POST` | `/api/admin/employees/:id/avatar` | 上传或替换裁剪后的员工头像 |
| `DELETE` | `/api/admin/employees/:id/avatar` | 清空头像路径并删除受管物理文件 |
| `DELETE` | `/api/admin/employees/:id/account` | 解绑登录账号并保留员工档案 |

头像上传使用 `multipart/form-data`，文件字段名为 `avatar`。前端
`AvatarCropper.vue` 只负责浏览器内预览和裁剪，确认后把裁剪结果暂存在当前页面；
`AccountManage.vue` 保存员工成功后才调用头像接口。取消裁剪、关闭员工抽屉或未点击保存
都不会上传文件。完整请求和响应见
[API 接口文档](docs/API接口文档.md#16-员工档案和可选登录账号)。

## 操作日志关键接口

| 方法 | 地址 | 用途 |
| --- | --- | --- |
| `GET` | `/api/admin/operation-logs` | 按日期、操作人、模块、动作、结果和关键字读取日志 |
| `DELETE` | `/api/admin/operation-logs` | 清空历史日志并保留本次清空记录 |

日志页只读取写操作和账号安全事件；其自身的列表读取、筛选和详情查看不会生成日志。
销售单操作对象显示单据编号。完整参数、权限码和响应字段见
[API 接口文档](docs/API接口文档.md#18-操作日志)。

## 通讯录关键接口

| 方法 | 地址 | 用途 |
| --- | --- | --- |
| `GET` | `/api/admin/directory` | 查询启用部门、在职员工、头像、电话、职位和在线状态 |

通讯录接口只返回后台通讯录所需的公开联系信息，不返回身份证、家庭住址、紧急联系人
和账号权限等敏感字段。员工属于多个部门时会出现在对应的多个部门中，没有有效部门
归属的员工由前端归入“未分配部门”。

`online` 由服务端根据员工是否存在有效登录会话以及最近活动时间计算。当前在线窗口为
最近 `10` 分钟，服务端最多每 `5` 分钟更新一次会话活动时间。完整响应字段和在线规则见
[API 接口文档](docs/API接口文档.md#162-后台通讯录)。

## 留言与通知关键接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/admin/messages/conversations` | 最近会话、联系人和未读数 |
| `GET` | `/api/admin/messages/with/:employeeId/messages` | 查询并已读与指定员工的留言 |
| `POST` | `/api/admin/messages` | 发送文字留言 |
| `POST` | `/api/admin/messages/read-all` | 全部留言已读 |
| `POST` | `/api/admin/messages/attachments` | 上传最大 10MB 的私有附件 |
| `GET` | `/api/admin/messages/attachments/:id/download` | 会话参与者下载附件 |
| `GET` | `/api/admin/notifications` | 当前员工的审核通知 |
| `GET` | `/api/admin/realtime/events` | 留言和通知变化的 SSE 实时事件流 |
| `POST` | `/api/admin/peer-transfers` | 创建在线文件直传请求 |
| `GET` | `/api/admin/peer-transfers/pending` | 查询待接收的直传请求 |
| `POST` | `/api/admin/peer-transfers/:id/respond` | 同意或拒绝直传请求 |
| `POST` | `/api/admin/peer-transfers/:id/status` | 更新直传、完成、取消或失败状态 |
| `POST` | `/api/admin/notifications/:id/read` | 标记单条通知已读 |
| `POST` | `/api/admin/notifications/read-all` | 全部通知已读 |

## 库存关键接口

| 方法 | 地址 | 用途 |
| --- | --- | --- |
| `GET` | `/api/suppliers` | 查询供应商，可按门店和状态筛选 |
| `POST` | `/api/suppliers` | 新增供应商 |
| `PUT` | `/api/suppliers/:id` | 修改供应商 |
| `DELETE` | `/api/suppliers/:id` | 删除或停用供应商 |
| `GET` | `/api/stock-inbounds` | 查询入库单列表 |
| `GET` | `/api/stock-inbounds/:id` | 查询入库单及明细 |
| `POST` | `/api/stock-inbounds` | 保存草稿；独立进货传 `postOnSave: true` 时原子保存并入库 |
| `PUT` | `/api/stock-inbounds/:id` | 修改未审核入库单；独立草稿可同时保存并入库 |
| `POST` | `/api/stock-inbounds/:id/audit` | 审核并写入库存 |
| `DELETE` | `/api/stock-inbounds/:id/audit` | 反审核并回退库存 |
| `DELETE` | `/api/stock-inbounds/:id` | 红冲，或删除已红冲单据 |
| `POST` | `/api/stock-inbounds/:id/restart` | 重新启用已红冲单据 |
| `GET` | `/api/stock-balances` | 查询库存数量、平均成本和库存金额 |
| `GET` | `/api/stock-inbounds/:id/settlement` | 查询独立进货单采购审核信息 |
| `POST` | `/api/stock-inbounds/:id/assign-supplier` | 按明细补录供应商、单价、税率及结算归属，重算成本但不重复入库 |
| `POST` | `/api/stock-inbounds/:id/confirm-payable` | 确认独立入库应付，不重复写库存 |

完整字段定义和请求示例见 [API 接口文档](docs/API接口文档.md)。

## 财务关键接口

| 方法 | 地址 | 用途 |
| --- | --- | --- |
| `GET` | `/api/customers/receivables` | 查询客户期初欠款、应收增加、收回欠款、优惠和当前应收汇总 |
| `GET` | `/api/customers/:id/receivable` | 查询指定客户的当前应收欠款 |
| `PUT` | `/api/orders/:id` | 仅提交 `audit_state` 审核或反审核销售订单并联动客户账户 |
| `GET` | `/api/payment-receipts` | 查询收款单，可按门店、状态和关键词筛选 |
| `GET` | `/api/payment-receipts/next-number` | 按单据日期生成 `SKYYYYMMDDNNN` 收款单号 |
| `GET` | `/api/customers/:id/receivable-documents` | 查询客户未结清单据，供收款抵扣选择 |
| `GET` | `/api/payment-receipts/:id` | 读取单张收款单及保存的抵扣明细 |
| `POST` | `/api/payment-receipts/attachments` | 上传收款附件图片 |
| `POST` | `/api/payment-receipts` | 新增待审核收款单 |
| `PUT` | `/api/payment-receipts/:id` | 修改待审核收款单 |
| `DELETE` | `/api/payment-receipts/:id` | 删除待审核收款单及其附件 |
| `POST` | `/api/payment-receipts/:id/audit` | 审核入账并更新客户欠款、储值和账户流水 |
| `DELETE` | `/api/payment-receipts/:id/audit` | 反审核并回退客户账户数据 |
| `GET` | `/api/bank-accounts` | 查询银行账户，可按门店筛选 |
| `GET` | `/api/bank-accounts/options` | 查询订单、收款单和退货单使用的结算账户选项（默认账户优先） |
| `POST` | `/api/bank-accounts` | 新增银行账户 |
| `PUT` | `/api/bank-accounts/:id` | 修改银行账户 |
| `DELETE` | `/api/bank-accounts/:id` | 删除未被业务单据引用的银行账户 |
| `POST` | `/api/upload/bank-card-background` | 上传银行卡背景图（不超过 5 MB） |
| `POST` | `/api/upload/bank-icon` | 上传银行图标（不超过 2 MB） |
| `GET` | `/api/suppliers/payables` | 查询供应商应付、预付款、贷项和账龄 |
| `GET` | `/api/suppliers/:id/balance` | 查询指定供应商余额 |
| `GET` | `/api/suppliers/:id/debt-details` | 查询内部对账明细 |
| `POST` | `/api/suppliers/:id/initial-balances` | 录入新账务期初余额 |
| `PUT` | `/api/supplier-payables/:id/invoice` | 维护基础开票状态 |

银行账户图片目录由 `/api/settings/paths` 的 `bankCardBgPath` 和 `bankIconPath` 配置；数据库只保存 `/uploads/bank-cards/...` 访问路径。

## 退货单关键接口

| 方法 | 地址 | 用途 |
| --- | --- | --- |
| `GET` | `/api/returns` | 查询退货单列表，可按门店、客户和状态筛选 |
| `GET` | `/api/returns/:id` | 查询退货单及商品明细 |
| `POST` | `/api/returns` | 新增待审核退货单草稿，不影响客户和库存 |
| `PUT` | `/api/returns/:id` | 修改待审核退货单草稿 |
| `POST` | `/api/returns/:id/audit` | 审核退货单，核销客户应收并返还库存 |
| `POST` | `/api/returns/:id/reverse-audit` | 反审核，恢复客户应收并回退库存 |
| `DELETE` | `/api/returns/:id` | 删除待审核草稿；已审核单据需先反审核 |

退货单状态为 `draft`（待审核）和 `audited`（已审核），`completed` 仅用于兼容历史已入账数据。保存、修改、审核、反审核和删除均在后端事务中执行，避免只更新客户账户或只更新库存的半成功状态。

销售订单审核请求体为 `{ "audit_state": 1 }`，反审核为 `{ "audit_state": 0 }`。收款附件仅支持 `jpg`、`jpeg`、`png`、`webp` 和 `gif`，整个 multipart 请求体不能超过 `10 MiB`。完整参数和响应示例见 [API 接口文档](docs/API接口文档.md#12-收款单与应收核销)。

## 打印模板与打印客户端

打印功能分成服务器模板和客户端打印配置两部分。

### 服务器模板

模板数据保存在 SQLite 的 `print_templates` 表，所有用户共享：

```text
模板名称
业务类型
纸张类型和毫米尺寸
是否默认
是否启用
vue-print-designer 设计 JSON
```

关键接口：

| 方法 | 地址 | 用途 |
| --- | --- | --- |
| `GET` | `/api/print-templates` | 查询模板，可按业务类型和启用状态过滤 |
| `GET` | `/api/print-templates/:id` | 获取完整模板 |
| `POST` | `/api/print-templates` | 新建模板 |
| `PUT` | `/api/print-templates/:id` | 更新模板元数据和设计 JSON |
| `DELETE` | `/api/print-templates/:id` | 删除非默认模板 |
| `POST` | `/api/print-templates/:id/set-default` | 设置同业务类型默认模板 |
| `POST` | `/api/print-templates/migrate` | 迁移旧 localStorage 模板 |

GET 响应使用数据库下划线字段，`src/api/printTemplate.js` 会标准化为前端驼峰字段。完整请求和响应见 [API 接口文档](docs/API接口文档.md#16-打印模板管理)。

### 前端组件结构

| 组件 | 职责 |
| --- | --- |
| `PrintDesignerEditor.vue` | 编辑模板、变量、表格和纸张尺寸 |
| `PrintTemplateSelector.vue` | 按业务类型选择模板和打印方式 |
| `PrintClientSettingsDialog.vue` | 设置浏览器/C-Lodop、端口和打印机 |
| `OrderPrintPreview.vue` | 将模板和业务变量生成统一预览 HTML |
| `usePrintImageShare.js` / `printImageShare.js` | 将当前预览转成 PNG，电脑复制、手机系统分享及图片预览兜底 |
| `PrintImageShareDialog.vue` | 手机单据图片预览、长按操作、原图缩放和保存入口 |
| `lodopPrint.js` | 将预览 HTML 交给浏览器或 C-Lodop |
| `printClientConfig.js` | 读取、校验和保存当前电脑的打印配置 |

业务页面只负责把原始单据转换为统一打印变量。不要在每个页面重复实现模板读取、C-Lodop 检测或打印 HTML 生成。

### 单据图片分享

预览底部的“分享”将当前单据全部页面生成一张 PNG：电脑端复制到剪贴板，支持文件分享的手机浏览器调起系统分享面板；手机微信内置浏览器、没有文件分享能力或系统分享失败时，打开真实 PNG 图片预览。预览支持长图滚动、原图缩放、长按图片和“保存图片”入口；支持系统分享的浏览器还可在预览中重试分享。取消系统面板不报错，也不会自动打开图片或下载。

图片提前在页面本地生成，不上传服务器。切换模板、单据数据、关闭打印窗口或卸载后清空图片并释放临时 URL。手机预览不依赖 `navigator.share`，HTTP 页面也可显示图片；系统文件分享仍受浏览器、HTTPS 和点击授权限制。长按菜单、转发选项及保存位置由手机系统和微信版本决定，需真机验收，网页不会自动发送给联系人。详细行为和验收项见 [打印机项目实现：分享单据图片](docs/打印机项目实现.md#125-分享单据图片)。

### 客户端本地配置

以下配置只属于当前电脑和浏览器：

```text
browser/clodop 打印方式
C-Lodop 协议、主机和端口
本地打印机名称
```

localStorage 键：

```text
order-system-print-client-config
```

首次使用默认采用 C-Lodop，主机为 `localhost`。HTTP 页面默认端口 `8000`，HTTPS 页面默认端口 `8443`，打印机名称需要检测后选择。

## 物流复制模板设置

物流复制模板保存在 SQLite，所有后台账号读取同一份服务器配置。
设置入口位于后台顶部通知铃铛左侧；入口显示和模板管理受权限控制，没有入口权限的账号不会看到图标。
物流列表和订单详情的复制按钮会根据复制入口及当前登录账号解析适用模板，不在业务组件中写死复制文本。销售订单及物流模式下，各状态单据的详情均显示“订单信息复制”按钮，统一使用 `order-info` 入口；拥有销售订单或物流页面访问权限的账号均可使用该入口。

### 组件职责

| 文件 | 职责 |
| --- | --- |
| `src/components/admin/LogisticsCopySettingsDialog.vue` | 历史模板、复制内容编辑、变量插入、绑定用户和实时预览 |
| `src/utils/logisticsCopy.js` | 默认模板、变量目录、订单变量映射、逐件排版和复制文本格式化 |
| `src/api/logisticsCopy.js` | 模板管理读取、保存和按复制入口解析 API |
| `backend/routes/logistics_copy.py` | 模板鉴权、数据校验、共享配置读写和当前账号解析 |
| `src/views/Admin.vue` | 注册带权限控制的顶部入口和弹窗组件 |
| `src/views/admin/sales/UnifiedOrderList.vue` | 调用当前账号适用的物流信息/订单信息复制模板 |

### 配置保存与模板绑定

管理面板使用以下接口：

| 方法 | 地址 | 用途 |
| --- | --- | --- |
| `GET` | `/api/settings/logistics-copy` | 读取管理配置、历史模板和可绑定账号 |
| `PUT` | `/api/settings/logistics-copy` | 保存复制内容、模板、复制入口绑定和绑定用户 |
| `GET` | `/api/settings/logistics-copy/resolve?target=logistics-info` | 解析物流列表复制按钮适用的模板 |
| `GET` | `/api/settings/logistics-copy/resolve?target=order-info` | 解析订单详情复制按钮适用的模板 |

数据库初始不插入默认模板。服务端没有模板数据时，前端只展示默认模板草稿；
新增、删除、绑定入口、绑定用户和内容编辑都停留在当前弹窗，点击“保存设置”后才写入服务器。
已保存的空模板列表不会自动恢复默认模板。物流复制模板不再使用或写入浏览器 `localStorage`，
旧版 `admin_logistics_copy_fields` 数据也不会自动导入。

一个模板包含以下主要结构：

```json
{
  "id": "standard-logistics",
  "name": "物流标准模板",
  "description": "姓名、电话、地址和商品信息",
  "bindingTarget": "logistics-info",
  "boundUserIds": [2, 8],
  "fields": [
    {
      "key": "custom_editor_content",
      "name": "复制内容",
      "template": "姓名：@receiverName\n商品：@goodsName",
      "enabled": true,
      "custom": true
    }
  ]
}
```

`bindingTarget` 支持 `logistics-info`（物流信息）和 `order-info`（订单信息复制）。
同一个账号在同一个复制入口只能绑定一个模板，不同账号可以绑定不同模板。
绑定用户在设置面板中以头像展示，点击头像行末的 `＋` 后搜索并添加；
点击已绑定头像即可取消绑定，鼠标悬浮头像可以查看员工名称。

### 模板编辑规则

复制内容使用一个大编辑区直接编辑，不再维护每行独立输入框、上下移动按钮或自定义行列表。
变量可以从变量面板点击插入，也可以拖拽到编辑区；编辑区中的空格和换行会保留，右侧预览实时刷新。
模板名称会显示在“编辑内容”标题旁，历史模板卡片的整块区域都可以点击切换。

字段数组通常只保存一个 `custom_editor_content` 编辑字段：

| 属性 | 说明 |
| --- | --- |
| `key` | 编辑字段唯一标识，当前大编辑区使用 `custom_editor_content` |
| `name` | 编辑字段名称，通常为“复制内容” |
| `template` | 完整复制内容，可包含普通文字、变量、换行和排版规则 |
| `enabled` | 是否输出该编辑内容 |
| `custom` | 是否为自定义编辑字段 |

### 变量模板

变量可以通过点击插入，也可以从变量字段区域拖动到复制内容编辑框。当前变量目录如下：

| 分类 | 变量 |
| --- | --- |
| 订单信息 | `storeName`、`orderNumber`、`orderDate`、`customerName`、`warehouseName`、`projectName` |
| 收货信息 | `receiverName`、`receiverPhone`、`receiverAddress` |
| 联系人信息 | `contactPerson`、`contactPhone`、`contactAddress` |
| 商品信息 | `goodsName`、`spec`、`unit`、`allGoods`、`allSpecs`、`allQuantity`、`allUnits`、`goodsWeight`、`goodsQuantity`、`totalQuantity`、`totalPackages`、`goodsPackaging` |
| 物流信息 | `logisticsService`、`shippingMethod`、`logisticsNo`、`shippedDate`、`freightTotal` |
| 其他 | `salesPerson`、`creator`、`orderRemark`、`discountAmount`、`otherFees`、`totalAmount`、`totalTaxAmount`、`currentPayment`、`currentDebt`、`settlementAccount`、`shouldReceive`、`amountInWords` |

推荐使用 `@变量名` 语法，例如：

```text
姓名：@receiverName
电话：@receiverPhone
商品：@goodsName
```

格式化器同时兼容旧配置中的 `{变量名}` 语法。变量没有值时会替换为空字符串；
如果一个模板只包含变量且所有变量都为空，该行会被跳过。纯文字模板不会因为没有变量
而被过滤。最终复制结果保留编辑区中的换行，并在有内容时追加结尾换行。

商品信息支持两种排版规则：

- `|`：在 `@allGoods`、`@allSpecs`、`@allQuantity`、`@allUnits` 等明细变量之间使用，
  例如 `@allGoods | @allSpecs | @allQuantity | @allUnits`，会按照商品明细逐行输出，每行使用自己的单位。
- `～`：将变量值与后面的单位或普通文字拼接，例如 `@allQuantity～kg` 输出 `50kg`；
  该符号不会破坏变量解析。

### 默认数据映射

物流列表复制时由 `formatLogisticsOrderForCopy()` 统一生成变量：

- 标题使用门店名称生成 `【门店订单】`。
- 收货人、电话和地址优先读取物流信息，缺失时回退到订单联系人信息。
- `goodsName` 优先读取第一条商品明细的名称，不拼接规格；`spec` 和 `unit` 分别表示首件规格与单位。
- `allGoods`、`allSpecs`、`allQuantity`、`allUnits` 用于输出全部商品、全部规格、全部数量和对应单位，
  配合 `|` 规则按商品明细逐行排列。
- 重量、件数、包装、物流服务、发货方式、物流单号和发货日期从订单及物流字段转换。
- 运费从运费明细合计生成，金额变量来自订单打印变量。
- 同时保留历史下划线变量别名，兼容早期保存的模板。

复制按钮只负责调用统一格式化结果并写入系统剪贴板，不应在业务列表组件中重新拼接
姓名、电话、地址等固定文本。新增变量时，应同时更新 `LOGISTICS_COPY_VARIABLE_GROUPS`
和 `getLogisticsCopyValues()`。

### 手机端与剪贴板兼容

销售订单卡片的“复制”使用 `order-info` 入口，物流订单卡片使用 `logistics-info`。列表按当前账号和业务模式预加载适用模板；在同一页面保存模板设置后会清除缓存并重新加载，复制内容保留模板中的中文、换行和明细排版。此处“复制”指复制订单文本到剪贴板，“复制为新订单”仍通过完整新增表单生成新单据。

为兼容 iOS Safari，剪贴板写入在点击事件中直接发起，避免等待模板请求后丢失用户点击授权。配置尚未缓存时，支持的浏览器通过 `ClipboardItem` 等待文本数据；其他浏览器在配置准备好后提示“请再次点击复制”。同时保留只读文本框选区复制作为兼容方式，复制后恢复焦点和滚动位置。

配置读取失败时显示错误，不会悄悄改用默认内容；只有接口明确返回尚无字段配置（`fields: null`）时才使用系统默认字段，已保存的空字段列表仍保持为空。剪贴板被浏览器拒绝时会明确提示失败。苹果手机建议使用 Safari 或系统浏览器，并优先部署 HTTPS；浏览器权限限制仍可能影响复制结果。

### 复制模板权限

复制模板管理权限位于角色组管理的“复制模板管理”分类：

| 权限 | 作用 |
| --- | --- |
| `admin.logistics_copy.entry` | 显示并打开顶部复制模板设置入口 |
| `admin.logistics_copy.read` | 查看模板、复制内容、预览和可绑定账号 |
| `admin.logistics_copy.create` | 新增模板或首次保存模板配置 |
| `admin.logistics_copy.edit` | 修改复制内容、绑定入口或绑定用户 |
| `admin.logistics_copy.delete` | 删除已保存模板 |

管理接口需要 `entry` 和 `read`；保存时服务端会根据实际变化再次校验
`create`、`edit`、`delete`。普通用户使用物流列表或订单详情复制时，不需要模板管理权限，
但必须拥有后台访问权限和对应的销售路由分支权限；复制接口只返回当前账号适用的字段配置。

## 固固助手（GuGu）

### 入口与聊天

后台和触屏端统一引用 `src/components/common/GuGuAssistant.vue`，分别传入 `mode="admin"` 和 `mode="touch"`。两端共用 `GuGuAvatar.vue` 与 `GuGuLauncher.vue`，视觉以后台端为准：绿色方形机器人头，带触角、耳朵、白色眼睛和眨眼动画；触屏入口仅放大尺寸并支持拖动，不再保留另一套圆形外壳、脸部结构或红色激活皮肤。

后台顶栏点击机器人打开 `GuGuChat.vue`；触屏端由 `GuGuTouchTools.vue` 提供日期筛选、原材料录入入口、退出登录和提示气泡，不调用后台聊天接口。原材料录入入口只在原材料页签且具有 `touch.material.create` 权限时显示，日期筛选只在物流订单和原材料页签显示。

### 组件接入与维护

所有固固 Vue 组件均位于 `src/components/common/`。页面只引用公共入口，不再自行绘制头像或编写机器人的按钮样式：

```vue
<!-- Admin.vue 顶栏；回调负责页面导航及与其他面板互斥 -->
<GuGuAssistant
  v-model="nomiChatOpen"
  mode="admin"
  :open-order="openGuGuOrderDraft"
  @open="openNomiChat"
  @open-settings="openNomiSettings"
/>

<!-- MainView.vue；事件仍交给触屏页面处理 -->
<GuGuAssistant
  mode="touch"
  @create-material="handleCreateMaterial"
  @date-filter="handleDateFilter"
/>
```

| 维护内容 | 文件 / 接口 |
| --- | --- |
| 公共入口与模式分发 | `GuGuAssistant.vue`；后台用 `v-model` 控制打开状态，`open` 事件供页面关闭其他面板 |
| 头像外观、触角、耳朵与眨眼 | `GuGuAvatar.vue`，两端只维护这一份 |
| 入口按钮、悬浮尺寸与焦点样式 | `GuGuLauncher.vue` |
| 后台聊天窗口、消息、历史、输入框、拖动与缩放 | `GuGuChat.vue` |
| 订单确认消息与摘要样式 | `GuGuOrderDraft.vue`；问答逻辑继续放在 `src/composables/useGuGuOrderConversation.js` |
| 触屏菜单、提示与筛选框、拖动与边缘定位 | `GuGuTouchTools.vue` |
| 触屏页签、筛选状态与提示计时 | `src/stores/nomi.js`，保留历史名称以兼容现有调用 |

机器人样式随对应组件的 `<style scoped>` 维护，不在 `Admin.vue`、`MainView.vue` 或全局 CSS 中覆写。旧 `original-nomi.css` 已移除，其中与机器人无关的搜索样式原样保留到 `original-search.css`。后台聊天历史、窗口位置、订单草稿的已有存储键以及后端 API 均不变。

触屏助手状态回归测试可执行 `node --test src/stores/nomi.test.js`，发布前仍需执行 `npm run build`。

### 聊天与订单整理

未配置 API 时，对话区域中央显示配置提示；具有系统设置权限的账号可以点击“去设置 API”，进入 `/admin/settings?section=nomi`。没有该权限时提示联系管理员。配置成功后显示正常聊天界面，不再显示配置引导；标题和输入区不显示固定服务商品牌副标题、“密钥已配置”或“管理 API”栏。

支持多轮文字聊天、Enter 发送、Shift+Enter 换行、失败重试、清空对话和停止等待。按住标题栏可使用鼠标或触摸拖动窗口，位置限制在屏幕内；窗口位置和尺寸保存在当前浏览器，关闭后重开仍会恢复。聊天内容自动保存到服务器 SQLite，每个登录用户只能读取自己的记录；历史面板可恢复对话并继续使用已有上下文，不提供手动保存按钮。每个用户最多保留 30 条历史，每条最多 200 条消息。“停止等待”只取消前端等待，不保证终止服务商已收到的请求。

除日常问答和文字整理外，固固助手支持只读订单查询。可以直接询问“今天有哪些未完成订单”“查询某客户本月的订单”“查看订单编号 XXX 的明细”，支持按单号、客户、门店、关键词、日期、状态和过账状态筛选，并查看明细。查询成功的回复下方显示“已查询订单数据”。

订单查询复用 `GET /api/orders` 和 `GET /api/orders/{id}` 的鉴权与门店范围，要求后台访问及 `touch.order.read` 权限，超级管理员直接通过。列表每次默认返回 10 条、最多 20 条；汇总数量和本单应收合计由后端对全部匹配订单计算，不将当前页当成全部结果。详情最多提供 20 项商品，并标记是否截断；订单金额为单据快照，不代替客户实时账务。

点击新增订单按钮或发送新增销售单相关请求，可进入对话式订单整理。助手解析客户提供的文字后，会逐步确认门店、仓库、客户、商品型号、数量、包装件数及收货信息；确认摘要后打开系统新增订单页面并填入草稿。用户仍需在订单页面检查并手动保存，助手不会直接创建或提交订单。订单整理要求 `admin.sales.order.create` 权限；处理中可通过顶部聊天按钮或输入“切换到日常聊天”“退出订单整理”返回普通问答。

订单解析使用 `POST /api/ai/order-draft`，只返回结构化草稿，不写入销售订单。摘要确认阶段的自然语言修改会调用 `POST /api/ai/order-draft/revise`，并把当前草稿及最近修改对话交给当前启用的 AI 服务商理解；可修改收货人、电话、地址、项目、订单备注，以及指定明细的数量、件数和备注。AI 信息不明确时会继续追问；后端只接受字段白名单内的更新并校验数值，更新后重新显示摘要。数量、件数按用户明确表达修改，件数换算仅在商品档案提供精确包装换算时使用。

AI 只能调整尚未提交的订单草稿，不能更改门店、仓库、客户或商品身份，也不会直接创建、修改、审核、删除已保存订单，或操作库存及客户实时账务。订单草稿须由用户检查，并在原新增销售订单页面显式保存。普通聊天和只读订单查询仍使用 `POST /api/ai/chat`；订单查询还要求 `touch.order.read` 权限。

### 服务商配置

在“系统设置 → 固固助手 AI 配置”中选择服务商，填写接口地址、模型 ID 和 API 密钥，再点击“验证并启用”。

| 选项 | 配置标识 |
| --- | --- |
| DeepSeek | `deepseek` |
| 通义千问 · 阿里云百炼 | `qwen` |
| Kimi · 月之暗面 | `kimi` |
| 智谱 GLM | `zhipu` |
| 豆包 · 火山方舟 | `doubao` |
| 硅基流动 | `siliconflow` |
| OpenAI | `openai` |
| 自定义（OpenAI 兼容，位于选项末尾） | `custom` |

预设自动填入接口地址和模型，允许按账号实际开通情况修改；豆包需填写模型 ID 或 `ep-...` 接入点 ID，自定义需填写完整的接口地址和模型 ID。自定义服务需支持 Bearer 密钥认证及 OpenAI Chat Completions 协议，后端向接口地址追加 `/chat/completions`；也接受直接填写以该路径结尾的完整地址。不支持该协议的原生 API 需要通过兼容网关接入。

每个服务商分别保存地址、模型和密钥，系统只启用其中一个供后台聊天使用。选择下拉选项只加载配置；保存时会实际调用服务商进行连接验证，验证成功后保存并切换，失败则保留原有配置。验证请求也可能产生服务商调用费用。

已保存密钥仅显示掩码，输入框留空可复用所选服务商的已有密钥；更换接口地址时必须重新输入密钥，不会跨服务商复用。清除操作只删除所选服务商的密钥，保留其地址、模型和其他服务商配置；清除当前启用服务商的密钥后，聊天界面重新显示配置引导。

### 密钥保存与备份

服务商配置保存在 SQLite `system_settings` 表的 `ai.providers_config` 中，包含 `activeProvider` 和各服务商的 `profiles`。API 密钥通过 `cryptography` 的 Fernet 加密后保存，配置读取仅返回密钥掩码，浏览器不使用 `localStorage` 保存密钥。旧版 `ai.deepseek_api_key` 在 DeepSeek 没有独立配置时继续兼容读取。

加密依赖稳定的 Flask `SECRET_KEY`：优先读取环境变量 `APP_SECRET_KEY`，未设置时自动生成并持久化到 `data/.app_secret_key`（容器内为 `/app/data/.app_secret_key`）。迁移或备份数据库时应同时保留对应的服务端密钥；密钥变化或文件丢失会导致已有 API 密钥无法解密，需要重新输入并保存。

### 关键接口

| 接口 | 用途 | 权限 |
| --- | --- | --- |
| `GET /api/ai/status` | 当前启用服务商的配置状态 | 登录且可访问后台 |
| `POST /api/ai/chat` | 文字聊天及按权限调用只读订单查询 | 登录且可访问后台；查订单另需 `touch.order.read` |
| `GET /api/ai/histories`、`GET /api/ai/histories/{id}` | 列出或读取当前用户的历史聊天 | 登录且可访问后台 |
| `PUT /api/ai/histories/{id}`、`DELETE /api/ai/histories/{id}` | 自动保存/更新或删除当前用户的历史聊天 | 登录且可访问后台 |
| `POST /api/ai/order-draft` | 解析客户下单文字并返回待确认草稿 | 后台访问 + `admin.sales.order.create` |
| `GET /api/settings/ai?provider=qwen` | 读取指定服务商配置、密钥掩码及全部预设 | 后台访问 + `admin.route.system.settings` |
| `PUT /api/settings/ai` | 验证并启用配置，或清除指定服务商密钥 | 后台访问 + `admin.route.system.settings` |

请求字段、消息长度限制及错误码见 [API 文档第 20 章](docs/API接口文档.md#20-gugu-ai)。

## 数据存储

系统当前以 SQLite 为业务数据源，本地和 Docker 默认都使用 `data/order_system.db`。

`user_export_settings` 保存账号级导出字段配置（字段顺序和隐藏字段）；后端首次访问时自动创建该表。它与浏览器 `localStorage` 中保存的页面列宽/布局偏好相互独立。

员工费用原型及物流/快递运费对账已移除。重启后端后的首次数据库访问会删除专用的
`freight_records`、`reserve_funds` 表（含其记录和索引），并清理对应权限及角色授权关联。
升级前请备份数据库。订单的 `freight_costs` 字段仍用于发货录入、运费展示和物流订单导出，
继续保留；员工档案及其他业务表不受此次清理影响。

库存核心表：

- `suppliers`：供应商档案
- `stock_inbounds`：入库单头
- `stock_inbound_items`：入库单明细
- `stock_balances`：按物料、仓库、门店、库位和批次保存的库存余额
- `stock_movements`：审核后生成的库存流水
- `raw_material_products`：原材料商品档案
- `products`：成品商品档案

客户财务核心表：

- `customers`：客户档案、期初欠款、当前应收欠款和预收储值余额
- `payment_receipts`：收款单草稿、审核状态以及核销和预收快照
- `bank_accounts`：门店银行账户、卡片样式、图片访问路径和余额
- `return_orders`：退货单头、实退金额、退款金额、审核状态和客户流水关联
- `return_order_items`：退货商品、仓库、数量、单价、税额和备注明细
- `customer_account_transactions`：订单审核、收款审核和反审核产生的客户账户流水
- `print_templates`：打印模板元数据、纸张尺寸和设计器 JSON

账号权限核心表：

- `users`：登录账号、密码哈希、状态、权限版本和最后登录时间
- `employees`：员工主档及可选账号关联
- `departments`：部门名称、上下级关系、启停状态和排序
- `employee_departments`：员工与部门的多对多关系及主部门标记
- `roles`：角色组、后台访问、长会话和全权限标记
- `permissions`、`role_permissions`：权限目录和角色权限关系
- `employee_roles`：员工与角色组关系
- `role_stores`、`role_warehouses`：角色组门店和仓库范围
- `auth_sessions`：设备会话、IP、活动时间、到期时间和撤销状态
- `operation_logs`：操作人快照、模块/动作、目标单据、来源、请求元数据和结果

固固助手历史聊天保存在 `ai_chat_histories`，以登录用户隔离，记录消息内容、数量和更新时间。

公司资质保存在以下两张表，随主数据库一起备份：

- `hr_qualification_folders`：目录名称、创建人和创建/更新时间；名称不区分大小写唯一。
- `hr_company_qualifications`：所属目录 `folder_id`、文件名称 `title`、有序字段数组 `fields_json`、创建人和时间，以及游客开关 `share_enabled`、分享标识 `share_token`。

重启后端后的首次数据库访问会自动建表或升级结构。旧版固定证书字段转换为自定义字段数组，并保留文件 ID、目录归属、创建人和时间；新增分享字段默认关闭。二维码由链接在客户端生成，不额外保存图片文件。分享标识纳入数据库备份，恢复备份可能恢复当时的开关状态，恢复后应核对需要对外开放的文件。

退货单审核会在 `stock_balances`、`stock_movements` 中留下可追溯的库存返还记录；反审核按退货单号删除对应库存流水并恢复审核前库存。

收款附件默认保存到 `uploads/payment-receipts/YYYY-MM/`，付款附件默认保存到 `uploads/supplier-payments/`；两个目录均可在后台“系统设置 / 路径参数设置”中分别修改。附件索引记录其实际存储目录，因此修改配置不会影响已有附件的查看和下载。删除待审核收款单或替换附件时，后端会同步清理不再使用的收款附件。

收款单的分配方式保存在 `payment_receipts.allocation_mode`，逐单抵扣明细保存在 `customer_payment_allocations`。重启后的首次数据库访问自动补齐结构，旧收款单默认保留自动抵扣模式；反审核恢复原欠款，草稿删除级联清理对应分配明细。相关回归测试见 `tests/test_customer_receivable_allocations.py` 和 `tests/browser/payment_receipt_allocations.mjs`，后者可加 `mobile` 参数验证窄屏。

员工头像保存到 `uploads/employee-avatars/YYYY-MM/`。`employees.avatar_url` 和绑定账号的
`users.avatar_url` 保存同一个 `/uploads/employee-avatars/...` 访问路径，不保存 Base64
图片内容。替换或删除头像时只会删除该目录中的受管文件，并限制文件操作不能越过头像
根目录。

`data/backup_before_cleanup/` 中的 JSON 文件仅用于历史迁移和备份参考，当前业务接口以 SQLite 为准。

打印模板本身保存在 SQLite；C-Lodop 地址、端口和打印机名称保存在每台客户端浏览器的 `localStorage`，不会随数据库备份迁移到其他电脑。

系统参数和固固助手服务商配置使用 `system_settings` 表；AI 密钥以 Fernet 密文保存。后台聊天历史另存于 `ai_chat_histories`，按登录用户隔离并纳入业务数据库备份；历史内容包含用户与助手消息文本，应按业务数据要求保护数据库备份。订单整理只在确认前保留为聊天草稿，实际销售订单仍通过现有订单页面和接口创建。

修改或替换数据库前，应先停止后端服务并备份 `data/order_system.db`，避免正在运行的进程继续写入。

## 前端开发约定

- 页面和组件使用 Vue 3 `<script setup>`。
- 原生表格的列宽、顺序和显示隐藏统一使用 `v-table-layout`；业务模板保留默认列顺序，避免重复实现拖动、弹窗或浏览器偏好。
- 页面级组件放在 `src/views/`，可复用弹窗放在 `src/components/`。
- 客户、供应商等结构相近的基础资料列表优先复用 `src/components/admin/PartyList.vue`，通过实体类型配置差异，避免复制整套页面。
- 组件样式优先使用 `<style scoped>`，公共样式放在 `src/assets/styles/`。
- 固固助手统一通过 `src/components/common/GuGuAssistant.vue` 接入，按 `mode` 区分后台和触屏功能；头像、按钮及各功能样式在固固组件内维护，不复制到页面或增加全局机器人样式。
- 后台 API 请求统一使用 `src/api/request.js`，接口地址保持 `/api` 相对路径；公司资质游客页面使用独立 `fetch`，明确设置 `credentials: 'omit'`、`cache: 'no-store'` 和 `referrerPolicy: 'no-referrer'`。
- 登录和身份统一依赖服务端 Session Cookie，禁止重新增加 `Username`、`Role` 等客户端身份请求头。
- 页面权限、角色并集和数据范围统一使用 `src/utils/accessControl.js`；后台菜单与路由权限映射统一使用 `src/utils/adminAccess.js`。
- 后端权限校验统一使用 `backend/utils/auth.py` 的装饰器，门店/仓库数据过滤统一使用 `backend/utils/access_scope.py`。
- 打印模板请求统一使用 `src/api/printTemplate.js`，页面不要直接处理后端下划线字段。
- 打印弹窗、预览和 C-Lodop 设置统一复用 `src/components/print/`，不要在业务页面复制实现。
- 业务单据必须先转换为统一打印变量，再交给 `OrderPrintPreview.vue` 渲染。
- 打印模板保存到服务器；只与本机相关的打印服务和打印机配置才允许保存到 `localStorage`。
- 临时表单状态使用 Pinia；需要跨刷新保存的数据必须明确设计持久化方案。
- 不引入在线 CDN、远程字体或在线矢量图标。
- 金额和数量显示使用千分位、固定精度和 `tabular-nums`。
- 后台列表、筛选栏、状态标签、表格、分页和弹窗优先遵循 [后台列表页视觉与组件样式规范](docs/组件样式规范.md)。
- 提交代码前至少运行一次 `npm run build`。

修改公共表格布局时，先运行针对显隐、排序、合计和 Vue 更新的回归验证：

```powershell
node --test src/utils/tableColumnLayout.test.js
npm run build
```

修改移动端订单新增、编辑、商品操作、状态按钮或文本复制时，可在项目根目录运行：

```powershell
node tests/browser/unified_order_selection.mjs create-mobile
node tests/browser/unified_order_selection.mjs inline-mobile
node tests/browser/unified_order_selection.mjs inline-tax-mobile-narrow
node tests/browser/unified_order_selection.mjs audit-mobile
node tests/browser/unified_order_selection.mjs copy-ios
node tests/browser/unified_order_selection.mjs copy-ios-cold
node tests/browser/unified_order_selection.mjs copy-ios-legacy
node tests/browser/unified_order_selection.mjs copy-ios-denied
```

脚本需要已安装的 Chrome 或 Edge，也可通过 `CHROME_BIN` 指定 Chromium 可执行文件。测试自动启动临时 Vite 服务，使用模拟接口验证草稿取消、商品搜索、删除确认与取消、金额和件数重算、最终保存及失败重试、完成/撤销完成和滑动审核；不会连接业务数据库。`copy-ios` 系列模拟点击授权和剪贴板能力，苹果真机仍需验收。新增、编辑或审核场景名追加 `-visual`（如 `inline-mobile-visual`），可将截图保存到系统临时目录的 `order-system-browser-checks/`，用于检查手机弹窗和卡片布局。

## 部署说明

### 同源部署

生产环境前端请求使用相对路径 `/api`。建议由 Flask 或内网反向代理同时提供静态文件和 API，避免跨域及地址硬编码。

当前 Flask/Docker 容器读取 `frontend/`，而 Vite 默认输出到 `dist/`。Windows 环境构建并发布前端可执行：

```powershell
npm run build
Copy-Item -LiteralPath dist\index.html -Destination frontend\index.html -Force
Copy-Item -Path dist\assets\* -Destination frontend\assets -Force
docker restart my_order_app
```

发布后访问 `http://localhost:7899/api/health` 检查后端，再强制刷新浏览器确认加载了新的静态资源。更新数据库结构前应先备份 `data/order_system.db`。

### 游客二维码部署

对外分享需要客户的设备能够访问系统地址；内网部署不会因为开启分享自动获得公网访问能力。二维码链接取自生成时浏览器的协议、域名和端口，`localhost`、`127.0.0.1` 或仅公司内网可达的地址不能供外网客户使用。建议使用客户可达的 HTTPS 域名，随后在该域名下打开后台并重新下载二维码；变更域名或端口后也需重新生成二维码图片。

反向代理需同时支持 `/share/qualifications/:token` 的前端页面及 `/api/hr/qualifications/share/:token` 的读取接口，直接打开或刷新分享地址均应正常。不要将整个 `/api` 或 `/admin` 配置为匿名访问；如入口代理额外设置了统一登录，只按需豁免分享页面、它依赖的静态资源及对应的只读分享接口。

发布时同时更新前端构建产物与后端并重启服务，首次访问自动补齐数据库结构；升级前先备份主数据库。分享页面和数据响应设置禁止缓存、禁止发送来源及禁止搜索索引的响应头，代理/CDN 不应覆盖这些设置或缓存分享接口。正式印刷前用未登录浏览器或手机检查：开启后可读、关闭后不可读，手工打开后台地址仍需登录。

### 离线部署

完整离线环境建议提前准备：

- 已安装的 `node_modules` 或内部 npm 镜像
- Python wheel 缓存或内部 pip 镜像
- 已构建的 Docker 镜像
- 已生成的前端静态文件
- SQLite 数据库备份
- 与数据库匹配的 `data/.app_secret_key`，或部署时使用的同一个 `APP_SECRET_KEY`

`backend/Dockerfile` 当前配置了在线 pip 镜像。严格断网环境下应使用预构建镜像，或把镜像源改为内网地址。

在可联网构建的环境中，于项目根目录重新打包后端依赖镜像：

```powershell
docker build -t order-backend:latest ./backend
docker save -o ./Settings/order-backend.tar order-backend:latest
```

目标环境可使用 `docker load -i ./Settings/order-backend.tar` 导入。该文件是完整 Docker 镜像归档，包含 `cryptography>=42,<47` 等后端依赖；新增依赖后需要重新构建并导出。云端 AI 聊天仍需后端能访问所配置的服务商，离线环境可使用内网兼容接口。

## 常见问题

### 第一次部署的默认账号和密码是什么

没有默认账号和密码。数据库不存在有效超级管理员时，登录页会显示初始化表单，由现场管理员创建首个超级管理员。初始化完成后表单自动关闭。

### 为什么员工已经有账号但看不到后台菜单

角色组需要同时启用 `canAccessAdmin` 和对应的 `admin.route.*` 权限。`canAccessAdmin` 只允许进入后台，不代表自动拥有全部后台页面。

### 为什么销售订单列表没有数据或没有门店滑块

先检查员工所属角色组的门店范围。非超级管理员只会收到授权门店的订单；没有门店权限时列表为空，只有一个门店时不显示门店滑块，两个及以上门店时才显示选择器。

### 为什么手机端商品修改或删除后还没有保存到服务器

商品弹窗的“修改完成”和删除确认只更新当前订单草稿。还需点击订单卡片底部的“修改完成”，新增订单则点击“完成提交”，才会保存整单；底部“取消”会放弃本次未保存的商品和字段更改。已保存订单的最后一项商品不能删除，新增草稿可以暂时清空，但空商品订单不能提交。

### 为什么手机端未完成和已完成订单没有审核按钮

未完成订单显示“完成”，已完成订单隐藏完成和审核按钮，并在“更多”保留“撤销已完成”。订单发货后才显示审核入口；审核成功后显示“撤销审核”。按钮是否可用还取决于账号权限和订单数据，详见[移动端销售订单](#移动端销售订单)。

### 苹果手机复制提示失败怎么办

先使用 Safari 或系统浏览器打开页面，并优先通过 HTTPS 访问。若提示“复制内容已准备好，请再次点击复制”，再点一次即可；配置读取错误需先修复模板或网络问题。页面已预加载模板并保留兼容复制方式，浏览器仍拒绝剪贴板访问时会提示失败，不会显示虚假的复制成功。

### 为什么重复登录没有新增设备行

登录请求会携带浏览器或触屏设备持久化的 `device.id`。同一账号和同一设备再次登录时，
系统会更新原会话记录并刷新 token、最近活动和到期时间；只有更换设备 ID，或登录时没有
提交设备 ID，才会新增独立会话记录。设备类型中的 `admin`/`touch` 表示账号是否拥有
后台访问能力，不表示当前使用的是哪条前端路由。

### 一个员工可以同时属于多个部门吗

可以。员工档案中使用部门多选，部门关系保存在 `employee_departments`，第一项是主部门，
其余是兼任部门。部门管理页面可以从当前部门移除员工或修改其职位；这些操作不会自动
改变角色组、后台访问权限或门店/仓库数据范围。

### 同一员工加入多个角色组会不会冲突

权限、门店和仓库范围都取并集；任一角色允许后台访问或长会话，对应能力即生效；任一角色是全权限角色时账号获得完整权限。角色不会按先后顺序互相覆盖。

### 保存收款单后客户欠款为什么没有变化

保存只创建 `draft` 待审核单据，不会入账。请在“收款历史”操作栏点击“审核”，审核成功后应收欠款、储值余额和客户账户流水才会同步更新。

### 收款单或销售订单为什么无法反审核

系统会保护已经发生后续业务的账户流水。收款单产生的预收储值被后续订单使用后不能直接反审核；销售订单形成的欠款被后续收款核销后也不能直接反审核。需要先按时间倒序撤销关联的后续业务。

### 结算账户从哪里来

结算账户来自“银行账户”页面中当前门店的账户配置。订单、收款单和退货单会按门店过滤下拉选项，并自动带出该门店的默认账户；没有默认账户时回退到该门店第一条账户。如果门店暂未配置银行账户，仍兼容历史的“门店名称 + 结算账户”文字。

### 银行账户余额什么时候变化

草稿保存和修改不会改变银行账户余额。审核销售订单或收款单时增加实际收款，退货单审核时仅按“本次退款”减少余额；反审核会回退相反金额。实退金额用于核销客户应收，不等同于现金退款。

### 保存入库单后库存没有变化

独立进货单的“保存”会同时审核入库，需要入库审核权限；校验或权限失败时不会留下部分单据。关联采购订单入库及其他普通草稿保存仍需进入“入库记录”审核。供应商、采购单价及结算信息在“采购 / 采购审核”补齐，不影响已入库数量。

### 为什么后台修改原材料时不再提示触屏端可操作范围

触屏端原材料白名单只约束前台辅助录入接口。后台“录入出库单”和草稿“修改”使用管理员接口，
允许选择有效且启用的原材料；门店、仓库、库存数量和审核时的库存校验仍然保留。

### 原材料出库什么时候真正改变库存

触屏提交、后台录入、后台修改和草稿作废都只保存单据，不改变库存。只有详情窗口将审核滑块滑到末端并审核成功后，
才会批量扣减原材料并创建成品入库；审核失败会保持草稿状态，反审核会回滚已过账的库存流水。

### 保存退货单后客户欠款和库存没有变化

退货单保存只是创建 `draft` 待审核草稿，不会入账或返还库存。请在退货订单列表点击“审核”；审核成功后才会按实退货金额核销客户应收，并按商品明细返还对应门店和仓库库存。

### 退货单为什么不能修改或删除

`audited`（以及兼容历史 `completed`）单据已经写入客户流水和库存流水，系统会隐藏修改、删除操作。先点击“反审核”恢复为 `draft`，确认客户应收和库存恢复后再修改或删除。

### 审核按钮一直没有变成反审核

检查 `/api/stock-inbounds/:id/audit` 是否返回成功，并确认后端容器运行的是最新代码。挂载代码更新后如未生效，重启 `my_order_app`。

### 原材料库存金额为零

确认入库单已经审核，并检查入库明细是否填写单价。没有单价的历史流水按零成本计算。

### 选择门店后没有供应商或物料

检查供应商和商品档案中的 `storeId`/门店归属。入库弹窗只显示当前门店可用的数据。

### 前端能打开但 API 请求失败

确认 Flask 正在监听 `7899`，访问 `/api/health` 检查服务，并核对 `vite.config.js` 中的代理目标。

### Docker 启动后页面仍是旧版本

后端容器读取 `frontend/`，而 `npm run build` 默认输出 `dist/`。需要更新 `frontend/` 中的部署文件，并重启容器。

### 表格中的列隐藏后如何找回

双击任意仍显示的表头，在“调整表格列”窗口中重新打开对应列的显示开关，再点击“应用设置”。也可以点击“恢复默认”并应用，恢复默认顺序和全部显示。设置按当前浏览器和表格分别保存，换浏览器后不会继承。

### 打印模板为什么换一台电脑后仍然存在

模板已经保存到 SQLite，通过 `/api/print-templates` 读取，因此登录同一个系统的其他电脑也能看到模板。

### 为什么换一台电脑后需要重新选择打印机

C-Lodop 地址、端口和打印机名称只保存在当前浏览器的 `localStorage`。每台电脑安装的打印机和驱动不同，所以这些配置不会上传服务器。

### 第一次部署是否有 C-Lodop 端口

有。HTTP 页面默认使用 `localhost:8000`，HTTPS 页面默认使用 `localhost:8443`。默认地址不代表服务一定已经启动，首次打印仍需检测 C-Lodop 并选择本地打印机。

## 相关文档

### 业务与接口

- [API 接口文档](docs/API接口文档.md)
- [采购流程](docs/采购流程.md)
- [打印机项目实现](docs/打印机项目实现.md)
- [权限角色分组优化方案](docs/权限角色分组优化方案.md)

### 前端组件与维护

- [录入表单结构规范](docs/录入表单结构规范.md)
- [后台列表页视觉与组件样式规范](docs/组件样式规范.md)
- [后台筛选栏吸顶展开](docs/后台筛选栏吸顶展开.md)
- [表格布局调整：列宽、列顺序与显示隐藏](docs/表格布局调整.md)
- [表格列宽拖动调整](docs/表格列宽拖动调整.md)
- [表格列顺序与显示隐藏](docs/表格列顺序拖动调整.md)
- [表格导出功能](docs/表格导出功能.md)
- [BUG 及优化记录](docs/BUG及优化文档.md)

## 更新记录

README 不重复维护详细更新内容；请查看 [版本更新日志](版本更新日志.md) 获取完整记录。

