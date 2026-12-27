# 订单与进销存管理系统

面向企业内网的订单与进销存系统，覆盖销售、采购、库存、应收应付和公司资料管理，支持移动端开单、打印设计、Excel 导出模板和 12 类业务单号规则配置。前端使用 Vue 3、Vite 和 Pinia，后端使用 Flask 和 SQLite。

[项目图片](#项目图片) · [部署与启动](#部署与启动) · [文档导航](#文档导航)

## 项目图片

### 经营概览

![经营概览：业务指标、订单趋势和库存预警](docs/screenshots/dashboard.png)

### 销售订单

![销售订单列表与状态](docs/screenshots/sales-orders.png)

## 部署与启动

有 Windows 演示包时，双击 `OrderSystem-Demo.exe`，选择仅本机或局域网启动。Windows Docker 部署使用 `backend/start.bat`，NAS 部署及发布步骤见[部署说明](docs/部署说明.md)。

本地开发推荐使用 Node.js 22.12+ 和 Python 3.10。先在项目根目录安装依赖。

```powershell
npm ci
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

完成安装后，在两个终端分别启动后端和前端。

```powershell
.\.venv\Scripts\python.exe backend\app.py
```

```powershell
npm run dev
```

打开 `http://localhost:3000`。新部署的系统会在登录页引导创建首个超级管理员。

## 文档导航

| 想了解 | 文档 |
| --- | --- |
| 树状目录和关键代码路径 | [项目文件路径](docs/项目文件路径.md) |
| 安装、打包、Docker、发布与备份 | [部署说明](docs/部署说明.md) |
| API 参数、响应、权限和业务规则 | [API 接口文档](docs/API接口文档.md) |
| 后台路由、组件、接口动作权限及旧角色迁移 | [全路由组件权限补齐](docs/全路由组件权限补齐.md) |
| 功能更新与历史记录 | [版本更新日志](docs/版本更新日志.md) |
| 教程手册、移动端操作与常见问题 | [使用与维护](docs/使用与维护.md) |
| Excel/CSV 导出和模板工作台 | [表格导出功能](docs/表格导出功能.md) |
| 采购业务流程 | [采购流程](docs/采购流程.md) |
| 打印模板实现 | [打印机项目实现](docs/打印机项目实现.md) |
| 表格布局、列宽和列顺序 | [表格布局调整](docs/表格布局调整.md)、[列宽拖动](docs/表格列宽拖动调整.md)、[列顺序拖动](docs/表格列顺序拖动调整.md) |
| 组件样式与表单规范 | [组件样式规范](docs/组件样式规范.md)、[录入表单结构规范](docs/录入表单结构规范.md) |
| 更多页面截图 | [项目截图](docs/screenshots/) |
