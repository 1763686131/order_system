"""Permission catalog used by auth schema, API responses, and UI metadata."""

ADMIN_SALES_ORDER_PERMISSIONS = {
    "create": "admin.sales.order.create",
    "edit": "admin.sales.order.edit",
    "delete": "admin.sales.order.delete",
    "print": "admin.sales.order.print",
    "export": "admin.sales.order.export",
    "complete": "admin.sales.order.complete",
    "reopen": "admin.sales.order.reopen",
    "audit": "admin.sales.order.audit",
    "reverse_audit": "admin.sales.order.reverse_audit",
}

ADMIN_PURCHASE_ORDER_PERMISSIONS = {
    "create": "admin.purchase.order.create",
    "edit": "admin.purchase.order.edit",
    "delete": "admin.purchase.order.delete",
    "audit": "admin.purchase.order.audit",
    "reverse_audit": "admin.purchase.order.reverse_audit",
    "export": "admin.purchase.order.export",
}

ADMIN_MESSAGE_PERMISSIONS = {
    "read": "admin.message.read",
    "send": "admin.message.send",
    "attachment": "admin.message.attachment",
}

ADMIN_AUDIT_NOTIFICATION_PERMISSIONS = {
    "purchase_order": ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"],
    "stock_inbound": "admin.inventory.stock_inbound.audit",
    "material_outbound": "admin.inventory.material_outbound.audit",
    "payment_receipt": "admin.finance.payment_receipt.audit",
    "return_order": "admin.sales.return.audit",
}

ADMIN_EMPLOYEE_PERMISSIONS = {
    "read": "admin.employee.read",
    "detail": "admin.employee.detail",
    "create": "admin.employee.create",
    "edit": "admin.employee.edit",
    "delete": "admin.employee.delete",
}

ADMIN_DEPARTMENT_PERMISSIONS = {
    "read": "admin.department.read",
    "create": "admin.department.create",
    "edit": "admin.department.edit",
    "delete": "admin.department.delete",
}

ADMIN_OPERATION_LOG_PERMISSIONS = {
    "read": "admin.operation_log.read",
    "clear": "admin.operation_log.clear",
}

ADMIN_LOGISTICS_COPY_PERMISSIONS = {
    "entry": "admin.logistics_copy.entry",
    "read": "admin.logistics_copy.read",
    "create": "admin.logistics_copy.create",
    "edit": "admin.logistics_copy.edit",
    "delete": "admin.logistics_copy.delete",
}

ADMIN_ROUTE_PERMISSIONS = {
    "dashboard": "admin.route.dashboard",
    "sales": "admin.route.sales",
    "purchase": "admin.route.purchase",
    "inventory": "admin.route.inventory",
    "finance": "admin.route.finance",
    "hr": "admin.route.hr",
    "system": "admin.route.system",
}

ADMIN_ROUTE_BRANCH_PERMISSIONS = {
    "sales": {
        "orders": "admin.route.sales.orders",
        "logistics": "admin.route.sales.logistics",
        "returns": "admin.route.sales.returns",
        "customers": "admin.route.sales.customers",
    },
    "purchase": {
        "orders": "admin.route.purchase.orders",
        "suppliers": "admin.route.purchase.suppliers",
        "inbound": "admin.route.purchase.inbound",
        "invoices": "admin.route.purchase.invoices",
        "returns": "admin.route.purchase.returns",
    },
    "inventory": {
        "products": "admin.route.inventory.products",
        "materials": "admin.route.inventory.materials",
        "material_outbounds": "admin.route.inventory.material_outbounds",
        "stock_in": "admin.route.inventory.stock_in",
        "stock_out": "admin.route.inventory.stock_out",
        "warehouse": "admin.route.inventory.warehouse",
        "stocktakes": "admin.route.inventory.stocktakes",
        "transfers": "admin.route.inventory.transfers",
    },
    "finance": {
        "receivables": "admin.route.finance.receivables",
        "payables": "admin.route.finance.payables",
        "supplier_payments": "admin.route.finance.supplier_payments",
        "supplier_refunds": "admin.route.finance.supplier_refunds",
        "supplier_reconciliations": "admin.route.finance.supplier_reconciliations",
        "payment_history": "admin.route.finance.payment_history",
        "bank_accounts": "admin.route.finance.bank_accounts",
    },
    "hr": {
        "company": "admin.route.hr.company",
        "qualifications": "admin.route.hr.qualifications",
        "reports": "admin.route.hr.reports",
    },
    "system": {
        "stores": "admin.route.system.stores",
        "settings": "admin.route.system.settings",
        "roles": "admin.route.system.roles",
        "print_template": "admin.route.system.print_template",
        "operation_logs": "admin.route.system.operation_logs",
    },
}

ADMIN_ROUTE_BRANCH_PARENT_MAP = {
    branch_code: ADMIN_ROUTE_PERMISSIONS[group_code]
    for group_code, branches in ADMIN_ROUTE_BRANCH_PERMISSIONS.items()
    for branch_code in branches.values()
}

PERMISSION_MODULES = [
    {
        "code": "touch_terminal",
        "name": "触屏端权限",
        "description": "触屏端订单、发货回单和原材料出库操作",
        "permissions": [
            {
                "code": "touch.operation_log.read",
                "name": "查看本人操作日志",
                "description": "查询当前账号在触屏端产生的操作记录",
            },
            {
                "code": "touch.order.read",
                "name": "查看订单",
                "description": "查看触屏端订单列表和详情",
            },
            {
                "code": "touch.order.reopen",
                "name": "恢复订单",
                "description": "把已完成订单恢复为待处理",
            },
            {
                "code": "touch.order.copy",
                "name": "复制订单",
                "description": "复制当前订单信息",
            },
            {
                "code": "touch.order.delete",
                "name": "删除订单",
                "description": "删除未过账的订单记录",
            },
            {
                "code": "touch.order.complete",
                "name": "完成订单",
                "description": "将待处理订单标记为已完成",
            },
            {
                "code": "touch.shipment.audit",
                "name": "审核发货",
                "description": "录入物流信息并审核或反审核发货",
            },
            {
                "code": "touch.receipt.read",
                "name": "查看回单",
                "description": "查看订单回单图片",
            },
            {
                "code": "touch.receipt.upload",
                "name": "上传回单",
                "description": "上传或替换订单回单图片",
            },
            {
                "code": "touch.receipt.delete",
                "name": "删除回单",
                "description": "删除订单回单图片",
            },
            {
                "code": "touch.material.read",
                "name": "查看出库",
                "description": "查看原材料出库记录",
            },
            {
                "code": "touch.material.audit",
                "name": "审核出库",
                "description": "审核原材料出库单",
            },
            {
                "code": "touch.material.create",
                "name": "录入出库",
                "description": "提交原材料出库草稿",
            },
        ],
    },
    {
        "code": "admin_routes",
        "name": "后台路由",
        "description": "控制后台管理侧栏大类和对应页面访问",
        "permissions": [
            {
                "code": ADMIN_ROUTE_PERMISSIONS["dashboard"],
                "name": "访问首页",
                "description": "显示并访问后台数据看板",
            },
            {
                "code": ADMIN_ROUTE_PERMISSIONS["sales"],
                "name": "访问销售",
                "description": "显示并访问销售、物流、退货和客户管理",
            },
            {
                "code": ADMIN_ROUTE_PERMISSIONS["purchase"],
                "name": "访问采购",
                "description": "显示并访问采购订单、供应商和采购入库",
            },
            {
                "code": ADMIN_ROUTE_PERMISSIONS["inventory"],
                "name": "访问库存",
                "description": "显示并访问库存、出入库记录和仓库管理",
            },
            {
                "code": ADMIN_ROUTE_PERMISSIONS["finance"],
                "name": "访问财务",
                "description": "显示并访问应收、收款、账户和对账页面",
            },
            {
                "code": ADMIN_ROUTE_PERMISSIONS["hr"],
                "name": "访问人事行政",
                "description": "显示并访问员工、公司资料、公司资质和检测报告",
            },
            {
                "code": ADMIN_ROUTE_PERMISSIONS["system"],
                "name": "访问设置",
                "description": "显示并访问门店、系统、角色组和打印模板",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["orders"],
                "name": "访问销售订单列表",
                "description": "显示并访问销售订单列表和订单表单",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["logistics"],
                "name": "访问物流操作列表",
                "description": "显示并访问物流对账和物流订单",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["returns"],
                "name": "访问退货订单",
                "description": "显示并访问退货订单及退货表单",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["customers"],
                "name": "访问客户列表",
                "description": "显示并访问客户档案和客户列表",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"],
                "name": "访问采购订单",
                "description": "显示并访问采购订单管理",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["suppliers"],
                "name": "访问供应商管理",
                "description": "显示并访问供应商管理",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"],
                "name": "访问采购入库申请",
                "description": "显示采购入库申请页面，可提交采购申请并办理入库",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["returns"],
                "name": "访问采购退货",
                "description": "显示并访问采购退货单及退货表单",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["products"],
                "name": "访问成品库存",
                "description": "访问成品库存及新增、修改、复制和删除商品档案",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["materials"],
                "name": "访问原材料库存",
                "description": "访问原材料库存及新增、修改、复制和删除原材料档案",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["material_outbounds"],
                "name": "访问原材料出库",
                "description": "显示并访问原材料出库记录",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stock_in"],
                "name": "访问产成品入库",
                "description": "显示并访问「库存 → 产成品入库」",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stock_out"],
                "name": "访问出库记录",
                "description": "显示并访问出库记录",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["warehouse"],
                "name": "访问仓库管理",
                "description": "显示并访问仓库管理",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"],
                "name": "库存盘点",
                "description": "创建、录入和查看库存盘点单",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["transfers"],
                "name": "仓库调拨",
                "description": "在同一门店内将库存从一个仓库调拨到另一个仓库",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["receivables"],
                "name": "访问应收欠款",
                "description": "显示并访问应收欠款和债务详情",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["supplier_refunds"],
                "name": "访问供应商退款",
                "description": "显示并访问供应商退款和银行入账",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["supplier_reconciliations"],
                "name": "访问供应商正式对账",
                "description": "显示并访问正式对账确认和期间锁定",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["payment_history"],
                "name": "访问收款历史",
                "description": "显示并访问收款历史",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["bank_accounts"],
                "name": "访问银行账户",
                "description": "显示并访问银行账户",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["hr"]["company"],
                "name": "访问公司资料",
                "description": "显示并访问公司资料",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["hr"]["qualifications"],
                "name": "访问公司资质",
                "description": "显示公司资质文件夹，查看、新增和编辑资质档案",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["hr"]["reports"],
                "name": "访问检测报告",
                "description": "显示并访问检测报告",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["stores"],
                "name": "访问门店管理",
                "description": "显示并访问门店管理",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["settings"],
                "name": "访问系统设置",
                "description": "显示并访问系统设置",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["roles"],
                "name": "访问权限管理",
                "description": "显示并访问角色组权限管理",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["print_template"],
                "name": "访问打印模板",
                "description": "显示并访问打印模板管理",
            },
            {
                "code": ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["operation_logs"],
                "name": "访问操作日志",
                "description": "显示并访问系统操作日志",
            },
        ],
    },
    {
        "code": "admin_logistics_copy",
        "name": "复制模板管理",
        "description": "控制顶部复制设置入口、模板查看、创建、修改和删除",
        "permissions": [
            {
                "code": ADMIN_LOGISTICS_COPY_PERMISSIONS["entry"],
                "name": "显示复制设置入口",
                "description": "与查看权限一起授予时显示顶部复制设置图标",
            },
            {
                "code": ADMIN_LOGISTICS_COPY_PERMISSIONS["read"],
                "name": "查看复制模板",
                "description": "查看共享配置、历史模板、预览和绑定人",
            },
            {
                "code": ADMIN_LOGISTICS_COPY_PERMISSIONS["create"],
                "name": "新增复制模板",
                "description": "创建并保存新的复制模板",
            },
            {
                "code": ADMIN_LOGISTICS_COPY_PERMISSIONS["edit"],
                "name": "修改复制模板",
                "description": "编辑共享配置、已有模板内容和复制按钮及账号绑定",
            },
            {
                "code": ADMIN_LOGISTICS_COPY_PERMISSIONS["delete"],
                "name": "删除复制模板",
                "description": "删除已有复制模板及其绑定",
            },
        ],
    },
    {
        "code": "admin_employee_management",
        "name": "员工信息管理",
        "description": "控制员工档案、登录账号和员工头像的查看与维护",
        "permissions": [
            {
                "code": ADMIN_EMPLOYEE_PERMISSIONS["read"],
                "name": "查看员工列表",
                "description": "查看员工列表、账号状态、部门和最近活跃概览",
            },
            {
                "code": ADMIN_EMPLOYEE_PERMISSIONS["detail"],
                "name": "查看员工详情",
                "description": "打开员工完整档案、登录账号和权限详情",
            },
            {
                "code": ADMIN_EMPLOYEE_PERMISSIONS["create"],
                "name": "新增员工信息",
                "description": "创建员工档案并按需开通登录账号",
            },
            {
                "code": ADMIN_EMPLOYEE_PERMISSIONS["edit"],
                "name": "编辑员工信息",
                "description": "修改员工档案、账号状态、密码和头像",
            },
            {
                "code": ADMIN_EMPLOYEE_PERMISSIONS["delete"],
                "name": "删除员工信息",
                "description": "删除员工档案及其绑定的登录账号",
            },
        ],
    },
    {
        "code": "admin_department_management",
        "name": "部门管理",
        "description": "控制部门列表、部门配置和部门删除操作",
        "permissions": [
            {
                "code": ADMIN_DEPARTMENT_PERMISSIONS["read"],
                "name": "查看部门列表",
                "description": "查看部门列表、部门状态和员工数量",
            },
            {
                "code": ADMIN_DEPARTMENT_PERMISSIONS["create"],
                "name": "新增部门",
                "description": "创建新的部门配置",
            },
            {
                "code": ADMIN_DEPARTMENT_PERMISSIONS["edit"],
                "name": "编辑部门",
                "description": "修改部门名称、状态和排序",
            },
            {
                "code": ADMIN_DEPARTMENT_PERMISSIONS["delete"],
                "name": "删除部门",
                "description": "删除没有员工和下级部门的部门",
            },
        ],
    },
    {
        "code": "admin_sales_orders",
        "name": "销售订单操作",
        "description": "控制后台销售订单列表访问、新增、修改和状态操作",
        "permissions": [
            {
                "code": ADMIN_SALES_ORDER_PERMISSIONS["create"],
                "name": "新建/复制订单",
                "description": "新建销售订单或复制现有订单生成新单",
            },
            {
                "code": ADMIN_SALES_ORDER_PERMISSIONS["edit"],
                "name": "编辑订单",
                "description": "修改未过账销售订单的内容",
            },
            {
                "code": ADMIN_SALES_ORDER_PERMISSIONS["delete"],
                "name": "删除订单",
                "description": "删除未过账销售订单或独立物流单，删除销售订单会恢复库存",
            },
            {
                "code": ADMIN_SALES_ORDER_PERMISSIONS["print"],
                "name": "打印订单",
                "description": "打开销售订单打印模板和预览",
            },
            {
                "code": ADMIN_SALES_ORDER_PERMISSIONS["export"],
                "name": "导出订单",
                "description": "导出销售订单列表",
            },
            {
                "code": ADMIN_SALES_ORDER_PERMISSIONS["complete"],
                "name": "完成订单",
                "description": "在后台将待处理订单标记为已完成",
            },
            {
                "code": ADMIN_SALES_ORDER_PERMISSIONS["reopen"],
                "name": "撤销完成",
                "description": "在后台将已完成订单恢复为待处理",
            },
            {
                "code": ADMIN_SALES_ORDER_PERMISSIONS["audit"],
                "name": "审核订单",
                "description": "审核已发货或已完成销售订单并更新客户账户",
            },
            {
                "code": ADMIN_SALES_ORDER_PERMISSIONS["reverse_audit"],
                "name": "反审核订单",
                "description": "撤销销售订单审核及相关客户账户流水",
            },
        ],
    },
    {
        "code": "admin_purchase_order_operations",
        "name": "采购订单操作",
        "description": "控制采购订单新增、编辑、删除和审核",
        "permissions": [
            {
                "code": ADMIN_PURCHASE_ORDER_PERMISSIONS["create"],
                "name": "新建采购订单",
                "description": "新建原材料或成品采购订单",
            },
            {
                "code": ADMIN_PURCHASE_ORDER_PERMISSIONS["edit"],
                "name": "编辑采购订单",
                "description": "修改未审核的采购订单",
            },
            {
                "code": ADMIN_PURCHASE_ORDER_PERMISSIONS["delete"],
                "name": "删除采购订单",
                "description": "删除未关联入库批次或费用的采购订单",
            },
            {
                "code": ADMIN_PURCHASE_ORDER_PERMISSIONS["audit"],
                "name": "审核采购订单",
                "description": "审核采购订单并允许开始入库",
            },
            {
                "code": ADMIN_PURCHASE_ORDER_PERMISSIONS["reverse_audit"],
                "name": "反审核采购订单",
                "description": "撤销未关联入库批次或费用的采购订单审核",
            },
        ],
    },
    {
        "code": "admin_messages",
        "name": "留言与通知",
        "description": "控制后台留言、附件和审核通知功能",
        "permissions": [
            {
                "code": ADMIN_MESSAGE_PERMISSIONS["read"],
                "name": "查看留言",
                "description": "查看自己的会话、留言和未读数量",
            },
            {
                "code": ADMIN_MESSAGE_PERMISSIONS["send"],
                "name": "发送留言",
                "description": "向通讯录员工发送文字留言",
            },
            {
                "code": ADMIN_MESSAGE_PERMISSIONS["attachment"],
                "name": "收发附件",
                "description": "上传和下载留言中的服务器附件",
            },
        ],
    },
    {
        "code": "admin_audit_notifications",
        "name": "单据审核通知",
        "description": "决定角色组接收哪些待审核单据通知",
        "permissions": [
            {
                "code": ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["purchase_order"],
                "name": "采购订单审核",
                "description": "审核采购订单并接收待审核通知",
            },
            {
                "code": ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["stock_inbound"],
                "name": "采购入库审核",
                "description": "审核采购入库单并接收待审核通知",
            },
            {
                "code": ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["material_outbound"],
                "name": "原材料出库审核",
                "description": "审核原材料出库单并接收待审核通知",
            },
            {
                "code": ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["payment_receipt"],
                "name": "收款单审核",
                "description": "审核收款单并接收待审核通知",
            },
            {
                "code": ADMIN_AUDIT_NOTIFICATION_PERMISSIONS["return_order"],
                "name": "退货单审核",
                "description": "审核退货单并接收待审核通知",
            },
        ],
    },
]

# Route entry permissions live beside the business operations they expose.
_route_module = next(
    module for module in PERMISSION_MODULES if module["code"] == "admin_routes"
)
_route_permissions = {
    permission["code"]: permission for permission in _route_module["permissions"]
}
PERMISSION_MODULES.remove(_route_module)

_sales_order_module = next(
    module for module in PERMISSION_MODULES
    if module["code"] == "admin_sales_orders"
)
_sales_order_module["permissions"].insert(
    0,
    _route_permissions[ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["orders"]],
)

PERMISSION_MODULES.append(
    {
        "code": "admin_operation_logs",
        "name": "操作日志",
        "description": "查看、筛选和清空系统操作日志",
        "permissions": [
            _route_permissions[ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["operation_logs"]],
            {
                "code": ADMIN_OPERATION_LOG_PERMISSIONS["read"],
                "name": "查看操作日志",
                "description": "查看和筛选账号安全、角色权限及业务操作记录",
            },
            {
                "code": ADMIN_OPERATION_LOG_PERMISSIONS["clear"],
                "name": "清空操作日志",
                "description": "清空历史操作日志并保留本次清空记录",
            },
        ],
    }
)

_ROUTE_PERMISSION_MODULES = [
    (
        "admin_home",
        "后台首页",
        "控制后台数据看板页面访问",
        [ADMIN_ROUTE_PERMISSIONS["dashboard"]],
    ),
    (
        "admin_logistics",
        "物流管理",
        "控制物流操作列表页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["logistics"]],
    ),
    (
        "admin_returns",
        "退货管理",
        "控制退货订单页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["returns"]],
    ),
    (
        "admin_customers",
        "客户管理",
        "控制客户列表页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["sales"]["customers"]],
    ),
    (
        "admin_purchase_orders",
        "采购订单",
        "控制采购订单页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["orders"]],
    ),
    (
        "admin_suppliers",
        "供应商管理",
        "控制供应商管理页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["suppliers"]],
    ),
    (
        "admin_purchase_inbound",
        "采购入库申请",
        "控制采购入库申请页面访问和申请提交",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["inbound"]],
    ),
    (
        "admin_purchase_returns",
        "采购退货",
        "管理采购退货单和库存退回",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["returns"]],
    ),
    (
        "admin_product_inventory",
        "成品库存",
        "控制成品库存页面访问和商品档案管理",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["products"]],
    ),
    (
        "admin_material_inventory",
        "原材料库存",
        "控制原材料库存页面访问和原材料档案管理",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["materials"]],
    ),
    (
        "admin_material_outbounds",
        "原材料出库",
        "控制原材料出库列表页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["material_outbounds"]],
    ),
    (
        "admin_stock_records",
        "库存流水",
        "控制入库和出库记录页面访问",
        [
            ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stock_in"],
            ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stock_out"],
        ],
    ),
    (
        "admin_warehouses",
        "仓库管理",
        "控制仓库管理页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["warehouse"]],
    ),
    (
        "admin_stocktakes",
        "库存盘点",
        "控制库存盘点单列表、新建和详情页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["stocktakes"]],
    ),
    (
        "admin_warehouse_transfers",
        "仓库调拨",
        "控制仓库调拨单列表、新建和详情页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["inventory"]["transfers"]],
    ),
    (
        "admin_receivables",
        "应收管理",
        "控制应收欠款和债务详情页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["receivables"]],
    ),
    (
        "admin_supplier_refunds",
        "供应商退款",
        "管理供应商贷项退款和银行入账",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["supplier_refunds"]],
    ),
    (
        "admin_supplier_reconciliations",
        "供应商正式对账",
        "管理供应商确认、对账快照和期间锁定",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["supplier_reconciliations"]],
    ),
    (
        "admin_payment_history",
        "收款历史",
        "控制收款历史页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["payment_history"]],
    ),
    (
        "admin_bank_accounts",
        "银行账户",
        "控制银行账户页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["bank_accounts"]],
    ),
    (
        "admin_company_profile",
        "公司资料",
        "控制公司资料页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["hr"]["company"]],
    ),
    (
        "admin_company_qualifications",
        "公司资质",
        "控制公司资质目录和资质文件页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["hr"]["qualifications"]],
    ),
    (
        "admin_inspection_reports",
        "检测报告",
        "控制检测报告页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["hr"]["reports"]],
    ),
    (
        "admin_stores",
        "门店管理",
        "控制门店管理页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["stores"]],
    ),
    (
        "admin_settings",
        "系统设置",
        "控制系统设置页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["settings"]],
    ),
    (
        "admin_role_management",
        "权限管理",
        "控制角色组权限管理页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["roles"]],
    ),
    (
        "admin_print_templates",
        "打印模板",
        "控制打印模板管理页面访问",
        [ADMIN_ROUTE_BRANCH_PERMISSIONS["system"]["print_template"]],
    ),
]

for (
    module_code,
    module_name,
    description,
    permission_codes,
) in _ROUTE_PERMISSION_MODULES:
    PERMISSION_MODULES.append(
        {
            "code": module_code,
            "name": module_name,
            "description": description,
            "permissions": [_route_permissions[code] for code in permission_codes],
        }
    )

PERMISSION_MODULES.extend([
    {
        "code": "admin_supplier_finance",
        "name": "供应商应付与对账",
        "description": "供应商新账务、期初余额和内部对账",
        "permissions": [
            {"code": code, "name": name, "description": name}
            for code, name in [
                ("admin.route.finance.payables", "访问应付账款"),
                ("admin.finance.supplier_statement.read", "查看供应商对账"),
                ("admin.finance.supplier_statement.export", "打印和导出供应商对账"),
                ("admin.finance.payable.initial", "录入供应商新期初余额"),
                ("admin.purchase.invoice_status.edit", "维护基础开票状态"),
            ]
        ],
    },
    {
        "code": "admin_purchase_settlement",
        "name": "采购审核",
        "description": "仓库先入库，采购补齐供应商、单价与结算归属",
        "permissions": [
            {"code": code, "name": name, "description": name}
            for code, name in [
                ("admin.route.purchase.inbound_settlement", "访问采购审核"),
                ("admin.purchase.inbound.settlement.read", "查看采购入库审核"),
                ("admin.purchase.inbound.assign_supplier", "补录供应商、单价及结算归属"),
                ("admin.purchase.inbound.confirm_payable", "确认独立入库应付"),
            ]
        ],
    },
    {
        "code": "admin_supplier_payments",
        "name": "供应商付款",
        "description": "供应商付款单、应付核销、预付款和贷项使用",
        "permissions": [
            {"code": ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["supplier_payments"], "name": "访问供应商付款", "description": "访问供应商付款页面"},
            {"code": "admin.finance.supplier_payment.create", "name": "新增供应商付款", "description": "新增供应商付款草稿"},
            {"code": "admin.finance.supplier_payment.edit", "name": "编辑供应商付款", "description": "修改未审核供应商付款草稿"},
            {"code": "admin.finance.supplier_payment.delete", "name": "删除供应商付款", "description": "删除未审核供应商付款草稿"},
            {"code": "admin.finance.supplier_payment.audit", "name": "审核供应商付款", "description": "审核付款、核销应付并扣减银行账户"},
            {"code": "admin.finance.supplier_payment.reverse_audit", "name": "反审核供应商付款", "description": "反审核付款并恢复银行账户和应付核销"},
            {"code": "admin.finance.supplier_payment.invoice_override", "name": "无票付款豁免", "description": "允许无票付款并填写财务原因"},
            {"code": "admin.finance.supplier_payment.rules", "name": "维护付款规则", "description": "维护是否启用见票付款"},
            {"code": "admin.finance.supplier_prepayment.allocate", "name": "核销供应商预付款", "description": "使用供应商预付款核销应付"},
            {"code": "admin.finance.supplier_credit.allocate", "name": "核销供应商贷项", "description": "使用供应商贷项核销应付"},
        ],
    },
    {
        "code": "admin_purchase_invoices",
        "name": "采购订单发票",
        "description": "采购订单详情内的发票草稿、应付分配、确认和撤销确认",
        "permissions": [
            {"code": ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["invoices"], "name": "查看采购订单发票", "description": "查看采购订单详情中的发票记录；还需采购订单页面权限"},
            {"code": "admin.purchase.invoice.create", "name": "新增采购发票", "description": "新增采购发票登记草稿"},
            {"code": "admin.purchase.invoice.edit", "name": "编辑采购发票", "description": "修改未确认采购发票"},
            {"code": "admin.purchase.invoice.delete", "name": "删除采购发票", "description": "删除未确认采购发票"},
            {"code": "admin.purchase.invoice.confirm", "name": "确认采购发票", "description": "确认发票并更新应付开票状态"},
            {"code": "admin.purchase.invoice.reverse_confirm", "name": "撤销采购发票确认", "description": "撤销发票确认并恢复开票状态"},
        ],
    },
    {
        "code": "admin_purchase_returns",
        "name": "采购退货",
        "description": "采购退货草稿、审核、库存扣减及反审核",
        "permissions": [
            {"code": ADMIN_ROUTE_BRANCH_PERMISSIONS["purchase"]["returns"], "name": "访问采购退货", "description": "访问采购退货页面"},
            {"code": "admin.purchase.return.create", "name": "新增采购退货", "description": "新增采购退货草稿"},
            {"code": "admin.purchase.return.edit", "name": "编辑采购退货", "description": "编辑未审核采购退货"},
            {"code": "admin.purchase.return.delete", "name": "删除采购退货", "description": "删除未审核采购退货"},
            {"code": "admin.purchase.return.audit", "name": "审核采购退货", "description": "审核退货并扣减对应批次库存"},
            {"code": "admin.purchase.return.reverse_audit", "name": "反审核采购退货", "description": "冲销退货账务并恢复库存"},
        ],
    },
    {
        "code": "admin_supplier_refunds",
        "name": "供应商退款",
        "description": "供应商贷项退款、银行流水及审核操作",
        "permissions": [
            {"code": ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["supplier_refunds"], "name": "访问供应商退款", "description": "访问供应商退款页面"},
            {"code": "admin.finance.supplier_refund.create", "name": "新增供应商退款", "description": "新增供应商退款草稿"},
            {"code": "admin.finance.supplier_refund.edit", "name": "编辑供应商退款", "description": "编辑未审核供应商退款"},
            {"code": "admin.finance.supplier_refund.delete", "name": "删除供应商退款", "description": "删除未审核供应商退款"},
            {"code": "admin.finance.supplier_refund.audit", "name": "审核供应商退款", "description": "审核退款并登记银行入账"},
            {"code": "admin.finance.supplier_refund.reverse_audit", "name": "反审核供应商退款", "description": "冲销退款并恢复贷项和银行余额"},
        ],
    },
    {
        "code": "admin_supplier_reconciliations",
        "name": "供应商正式对账",
        "description": "供应商对账快照、确认和期间锁定",
        "permissions": [
            {"code": ADMIN_ROUTE_BRANCH_PERMISSIONS["finance"]["supplier_reconciliations"], "name": "访问供应商正式对账", "description": "访问供应商正式对账页面"},
            {"code": "admin.finance.supplier_reconciliation.create", "name": "创建供应商对账", "description": "创建或刷新供应商对账快照"},
            {"code": "admin.finance.supplier_reconciliation.confirm", "name": "确认供应商对账", "description": "确认供应商余额并锁定对账期间"},
            {"code": "admin.finance.supplier_reconciliation.cancel", "name": "取消供应商对账", "description": "取消尚未确认的对账草稿"},
        ],
    },
])

# Actions are grouped with the page that exposes them. The legacy source is
# also used by the one-time migration to preserve existing role capabilities.
ADMIN_ACTION_GROUPS = [
    ("admin_customers", "客户管理", "admin.sales.customer", "admin.route.sales.customers", "create edit delete export"),
    ("admin_suppliers", "供应商管理", "admin.purchase.supplier", "admin.route.purchase.suppliers", "create edit delete export"),
    ("admin_returns", "销售退货", "admin.sales.return", "admin.route.sales.returns", "create edit delete print reverse_audit"),
    ("admin_purchase_orders", "采购订单", "admin.purchase.order", "admin.route.purchase.orders", "export"),
    ("admin_logistics", "物流管理", "admin.sales.logistics", "admin.route.sales.logistics", "export"),
    ("admin_product_inventory", "成品库存", "admin.inventory.product", "admin.route.inventory.products", "create edit delete export"),
    ("admin_material_inventory", "原材料库存", "admin.inventory.material", "admin.route.inventory.materials", "create edit delete export"),
    ("admin_material_outbounds", "原材料出库", "admin.inventory.material_outbound", "admin.route.inventory.material_outbounds", "create edit delete cancel restart settings reverse_audit delete_approve"),
    ("admin_stock_records", "库存流水", "admin.inventory.stock_inbound", "admin.route.inventory.stock_in", "create edit delete cancel restart print export reverse_audit"),
    ("admin_stock_records", "库存流水", "admin.inventory.stock_outbound", "admin.route.inventory.stock_out", "print export"),
    ("admin_stocktakes", "库存盘点", "admin.inventory.stocktake", "admin.route.inventory.stocktakes", "create edit delete audit reverse_audit"),
    ("admin_warehouse_transfers", "仓库调拨", "admin.inventory.transfer", "admin.route.inventory.transfers", "create delete audit reverse_audit"),
    ("admin_warehouses", "仓库管理", "admin.inventory.warehouse", "admin.route.inventory.warehouse", "create edit delete"),
    ("admin_warehouses", "仓库管理", "admin.inventory.warehouse_category", "admin.route.inventory.warehouse", "create edit delete"),
    ("admin_product_metadata", "公共单位与属性", "admin.inventory.unit", "admin.route.inventory.products", "create"),
    ("admin_product_metadata", "公共单位与属性", "admin.inventory.attribute", "admin.route.inventory.products", "create edit delete"),
    ("admin_payment_history", "收款历史", "admin.finance.payment_receipt", "admin.route.finance.payment_history", "create edit delete print export reverse_audit"),
    ("admin_bank_accounts", "银行账户", "admin.finance.bank_account", "admin.route.finance.bank_accounts", "create edit delete"),
    ("admin_receivables", "应收管理", "admin.finance.receivable", "admin.route.finance.receivables", "export"),
    ("admin_supplier_finance", "供应商应付与对账", "admin.finance.payable", "admin.route.finance.payables", "export"),
    ("admin_receivables", "应收管理", "admin.finance.customer_statement", "admin.route.finance.receivables", "export"),
    ("admin_supplier_payments", "供应商付款", "admin.finance.supplier_payment", "admin.route.finance.supplier_payments", "print export"),
    ("admin_company_qualifications", "公司资质", "admin.hr.qualification", "admin.route.hr.qualifications", "create edit share"),
    ("admin_company_qualifications", "公司资质", "admin.hr.qualification_folder", "admin.route.hr.qualifications", "create"),
    ("admin_inspection_reports", "检测报告", "admin.hr.report", "admin.route.hr.reports", "upload edit delete download share sync"),
    ("admin_stores", "门店管理", "admin.system.store", "admin.route.system.stores", "create edit delete"),
    ("admin_print_templates", "打印模板", "admin.system.print_template", "admin.route.system.print_template", "create edit delete set_default"),
    ("admin_export_templates", "导出模板", "admin.system.export_template", "admin.route.system.settings", "create edit publish preview"),
]

_ACTION_NAMES = {
    "create": "新增", "edit": "编辑", "delete": "删除", "export": "导出",
    "print": "打印", "audit": "审核", "reverse_audit": "反审核", "cancel": "作废",
    "restart": "重新启用", "settings": "维护触屏设置", "delete_approve": "审批删除申请",
    "upload": "上传", "download": "预览及下载", "share": "分享管理", "sync": "同步目录",
    "set_default": "设置默认模板", "publish": "发布", "preview": "下载预览",
}

_modules_by_code = {}
for _module in PERMISSION_MODULES:
    _target = _modules_by_code.setdefault(_module["code"], {**_module, "permissions": []})
    _target["permissions"].extend(_module["permissions"])

# Consolidate operation and notification permissions into their business groups.
_modules_by_code["admin_purchase_orders"]["permissions"].extend(
    _modules_by_code.pop("admin_purchase_order_operations")["permissions"]
)
_audit_modules = {
    "purchase_order": "admin_purchase_orders", "stock_inbound": "admin_stock_records",
    "material_outbound": "admin_material_outbounds", "payment_receipt": "admin_payment_history",
    "return_order": "admin_returns",
}
for _permission in _modules_by_code.pop("admin_audit_notifications")["permissions"]:
    _business = next(key for key, code in ADMIN_AUDIT_NOTIFICATION_PERMISSIONS.items() if code == _permission["code"])
    _modules_by_code[_audit_modules[_business]]["permissions"].append(_permission)

LEGACY_ACTION_PERMISSION_MAPPINGS = []
for _module_code, _name, _prefix, _source, _actions in ADMIN_ACTION_GROUPS:
    _module = _modules_by_code.setdefault(_module_code, {
        "code": _module_code, "name": _name, "description": f"控制{_name}操作", "permissions": [],
    })
    for _action in _actions.split():
        _code = f"{_prefix}.{_action}"
        _label = f"{_ACTION_NAMES[_action]}{_name}"
        _module["permissions"].append({"code": _code, "name": _label, "description": _label})
        _legacy = _source
        if _action == "reverse_audit" or _action == "delete_approve":
            _legacy = f"{_prefix}.audit"
        if _prefix in ("admin.inventory.stocktake", "admin.inventory.transfer") and _action in ("audit", "reverse_audit"):
            _legacy = "admin.inventory.stock_inbound.audit"
        LEGACY_ACTION_PERMISSION_MAPPINGS.append((_legacy, _code))

for _section, _label in (
    ("parameters", "修改参数开关"), ("paths", "修改服务器路径"), ("ai", "修改及清空AI配置"),
    ("personnel", "修改单据人员绑定"), ("numbering", "修改编号规则"), ("security", "修改日志及备份周期"),
):
    _code = f"admin.system.settings.{_section}.edit"
    _modules_by_code["admin_settings"]["permissions"].append({"code": _code, "name": _label, "description": _label})
    LEGACY_ACTION_PERMISSION_MAPPINGS.append(("admin.route.system.settings", _code))

LEGACY_ACTION_PERMISSION_MAPPINGS.extend([
    ("admin.route.purchase.inbound", "admin.purchase.order.create"),
    ("admin.route.purchase.inbound", "admin.purchase.order.edit"),
    ("admin.purchase.order.delete", "admin.inventory.stock_inbound.delete"),
    *[("admin.route.purchase.inbound", f"admin.inventory.stock_inbound.{action}")
      for action in ("create", "edit", "cancel", "restart", "print", "export")],
    *[("admin.route.inventory.materials", f"admin.inventory.{kind}.{action}")
      for kind, actions in (("unit", ("create",)), ("attribute", ("create", "edit", "delete")))
      for action in actions],
])

# Each permission appears once in role management and in the synchronized table.
PERMISSION_MODULES = list(_modules_by_code.values())
_seen_codes = set()
for _module in PERMISSION_MODULES:
    _unique_permissions = []
    for _permission in _module["permissions"]:
        if _permission["code"] not in _seen_codes:
            _seen_codes.add(_permission["code"])
            _unique_permissions.append(_permission)
    _module["permissions"] = _unique_permissions

ALL_PERMISSION_CODES = [
    permission["code"]
    for module in PERMISSION_MODULES
    for permission in module["permissions"]
]
