"""Category-specific schemas and default layouts for export templates."""

import copy
import re

from utils.logistics_export import (
    BUILTIN_TEMPLATE_NAME,
    EXPORT_COLUMNS,
    FONT_NAMES,
    LAYOUT_REGIONS,
    PRINT_EDGES,
    normalize_template_layout,
)


SALES_ORDER_FIELDS = [
    {"key": "serial", "label": "序号", "width": 7.67},
    {"key": "orderNumber", "label": "订单编号", "width": 18.22},
    {"key": "date", "label": "日期", "width": 15.11},
    {"key": "customer", "label": "客户", "width": 17.22},
    {"key": "receiver", "label": "收货人", "width": 14.22},
    {"key": "phone", "label": "电话", "width": 16.11},
    {"key": "address", "label": "地址", "width": 38.44},
    {"key": "goods", "label": "货物", "width": 34.89},
    {"key": "quantity", "label": "数量", "width": 11.44},
    {"key": "unit", "label": "单位", "width": 10.22},
    {"key": "unitPrice", "label": "单价", "width": 14.22},
    {"key": "amount", "label": "金额", "width": 14.22},
    {"key": "totalAmount", "label": "合计金额", "width": 16.22},
    {"key": "receivable", "label": "应收金额", "width": 16},
    {"key": "received", "label": "已收金额", "width": 16},
    {"key": "unreceived", "label": "未收金额", "width": 16},
    {"key": "status", "label": "状态", "width": 12},
    {"key": "remark", "label": "备注", "width": 26.33},
]

RECONCILIATION_FIELDS = [
    {"key": "serial", "label": "序号", "width": 7.25},
    {"key": "date", "label": "日期", "width": 16},
    {"key": "orderNumber", "label": "单据编号", "width": 20.75},
    {"key": "receiver", "label": "收货人", "width": 16},
    {"key": "address", "label": "收货地址", "width": 23.88},
    {"key": "goods", "label": "商品信息", "width": 19.38},
    {"key": "unit", "label": "商品单位", "width": 8.38},
    {"key": "quantity", "label": "数量", "width": 10.63},
    {"key": "unitPrice", "label": "销售单价", "width": 9.75},
    {"key": "amount", "label": "销售金额", "width": 17.25},
    {"key": "totalAmount", "label": "合计金额", "width": 19},
    {"key": "businessType", "label": "业务类型", "width": 14},
    {"key": "debtChange", "label": "本单变动", "width": 16},
    {"key": "currentDebt", "label": "当前欠款", "width": 16},
]

_LOGISTICS_FIELDS = [{"key": key, "label": label} for key, label in EXPORT_COLUMNS]
_CATEGORIES = {
    "logistics": {
        "label": "物流运费",
        "fields": _LOGISTICS_FIELDS,
        "metadataFields": [
            {"key": "author", "label": "制单人", "prefix": "制单人："},
            {"key": "dateRange", "label": "日期范围", "prefix": "日期："},
            {"key": "count", "label": "单据总数", "prefix": "共 ", "suffix": " 单"},
        ],
    },
    "sales-orders": {
        "label": "销售订单",
        "fields": SALES_ORDER_FIELDS,
        "metadataFields": [
            {"key": "author", "label": "制单人", "prefix": "制单人："},
            {"key": "dateRange", "label": "日期范围", "prefix": "日期："},
            {"key": "count", "label": "单据总数", "prefix": "共 ", "suffix": " 单"},
        ],
        "defaultTitle": "销售订单",
        "widths": {field["key"]: field["width"] for field in SALES_ORDER_FIELDS},
        "heights": {"title": 93, "info": 12, "header": 31, "body": 31},
        "metadata": {"author": "hidden", "dateRange": "hidden", "count": "hidden"},
        "example": {
            "dateRange": "2026年10月12日-2026年10月18日",
            "metadataValues": {"author": "示例制单人", "dateRange": "2026年10月12日-2026年10月18日", "count": "2"},
            "records": [
                [{"serial": "1", "orderNumber": "示例订单编号", "date": "2026-10-12", "customer": "示例客户", "receiver": "示例收货人", "phone": "138****0000", "address": "示例收货地址", "goods": "示例商品", "quantity": "120", "unit": "件", "unitPrice": "10.00", "amount": "1200.00", "totalAmount": "1200.00", "receivable": "1200.00", "received": "0.00", "unreceived": "1200.00", "status": "待收款", "remark": "示例"}],
                [{"serial": "2", "orderNumber": "示例订单编号", "date": "2026-10-13", "customer": "示例客户", "receiver": "示例收货人", "phone": "138****0000", "address": "示例收货地址", "goods": "示例商品", "quantity": "80", "unit": "件", "unitPrice": "10.00", "amount": "800.00", "totalAmount": "800.00", "receivable": "800.00", "received": "0.00", "unreceived": "800.00", "status": "待收款", "remark": ""}],
            ],
            "mergedFields": [],
        },
    },
    "reconciliation": {
        "label": "对账单",
        "fields": RECONCILIATION_FIELDS,
        "metadataFields": [
            {"key": "customerName", "label": "客户名称", "prefix": "客户："},
            {"key": "dateRange", "label": "对账期间", "prefix": "日期："},
        ],
        "defaultTitle": "浙江华超新材料有限公司\n对账单",
        "widths": {field["key"]: field["width"] for field in RECONCILIATION_FIELDS},
        "heights": {"title": 103, "info": 36, "header": 36, "body": 36},
        "metadata": {"customerName": "left", "dateRange": "right"},
        "example": {
            "dateRange": "2026年1月-2026年6月",
            "metadataValues": {"customerName": "示例客户", "dateRange": "2026年1月-2026年6月"},
            "records": [
                [{"serial": "1", "date": "2026-01-05", "orderNumber": "示例单据编号", "receiver": "示例收货人", "address": "示例收货地址", "goods": "示例商品", "unit": "件", "quantity": "120", "unitPrice": "10.00", "amount": "1200.00", "totalAmount": "1200.00"}],
                [{"serial": "2", "date": "2026-01-08", "orderNumber": "示例单据编号", "receiver": "示例收货人", "address": "示例收货地址", "goods": "示例商品", "unit": "件", "quantity": "80", "unitPrice": "10.00", "amount": "800.00", "totalAmount": "800.00"}],
            ],
            "mergedFields": [],
        },
    },
}


def category_choices():
    return [{"scope": scope, "label": spec["label"]} for scope, spec in _CATEGORIES.items()]


def category_spec(scope):
    return _CATEGORIES.get(scope)


def builtin_layout(scope):
    if scope == "logistics":
        return normalize_template_layout({"name": BUILTIN_TEMPLATE_NAME})
    spec = _CATEGORIES[scope]
    fields = spec["fields"]
    keys = [field["key"] for field in fields]
    sample_keys = {
        "sales-orders": ["serial", "orderNumber", "date", "customer", "receiver", "phone", "address", "goods", "quantity", "unit", "unitPrice", "amount", "totalAmount", "remark"],
        "reconciliation": ["serial", "date", "orderNumber", "receiver", "address", "goods", "unit", "quantity", "unitPrice", "amount", "totalAmount"],
    }.get(scope, keys)
    hidden = [key for key in keys if key not in sample_keys]
    return {
        "name": BUILTIN_TEMPLATE_NAME,
        "title": spec["defaultTitle"],
        "columnOrder": keys,
        "hiddenKeys": hidden,
        "columnLayout": [{"id": key, "key": key} for key in sample_keys],
        "widths": dict(spec["widths"]),
        "heights": dict(spec["heights"]),
        "styles": {key: {} for key in LAYOUT_REGIONS},
        "metadata": {
            field["key"]: spec.get("metadata", {}).get(field["key"], "hidden")
            for field in spec["metadataFields"]
        },
        "mergeTitle": True,
        "mergeOrderCells": scope in ("sales-orders", "reconciliation"),
        "margins": {"top": 10, "right": 10, "bottom": 10, "left": 10},
    }


def example_for_category(scope):
    if scope == "logistics":
        from utils.logistics_export import logistics_template_example
        return logistics_template_example()
    spec = _CATEGORIES[scope]
    example = copy.deepcopy(spec["example"])
    example.update({
        "widths": dict(spec["widths"]),
        "heights": dict(spec["heights"]),
        "margins": {"top": 10, "right": 10, "bottom": 10, "left": 10},
    })
    return example


def normalize_category_layout(value, scope):
    if scope == "logistics":
        return normalize_template_layout(value)

    spec = _CATEGORIES[scope]
    layout = value if isinstance(value, dict) else {}
    fields = spec["fields"]
    keys = [field["key"] for field in fields]
    key_set = set(keys)
    requested = layout.get("columnOrder")
    order = []
    if isinstance(requested, list):
        order = [key for key in requested if isinstance(key, str) and key in key_set and key not in order]
    order.extend(key for key in keys if key not in order)
    requested_hidden = layout.get("hiddenKeys")
    hidden = list(dict.fromkeys(
        key for key in requested_hidden if isinstance(key, str) and key in key_set
    )) if isinstance(requested_hidden, list) else []
    if len(hidden) == len(keys) and keys:
        hidden.remove(order[-1])

    source = layout.get("columnLayout")
    columns = []
    ids = set()
    bound = set()
    if isinstance(source, list):
        for index, item in enumerate(source[:64]):
            item = item if isinstance(item, dict) else {}
            key = item.get("key")
            if not isinstance(key, str) or key not in key_set or key in bound or key in hidden:
                key = None
            column_id = item.get("id")
            if not isinstance(column_id, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", column_id) or column_id in ids:
                column_id = key if key and key not in ids else f"blank-{index + 1}"
            if key is None and column_id in key_set:
                column_id = f"blank-{index + 1}"
            base = column_id
            suffix = 1
            while column_id in ids:
                column_id = f"{base[:56]}-{suffix}"
                suffix += 1
            ids.add(column_id)
            if key:
                bound.add(key)
            columns.append({"id": column_id, "key": key})
    if not columns:
        columns = [{"id": key, "key": key} for key in order if key not in hidden]
        bound = {column["key"] for column in columns}
    if not bound and keys:
        columns.insert(0, {"id": keys[0], "key": keys[0]})
        bound.add(keys[0])
    order = [column["key"] for column in columns if column["key"]] + [key for key in order if key not in bound]
    hidden = [key for key in keys if key not in bound]

    def object_or_empty(item):
        return item if isinstance(item, dict) else {}

    def bounded_numbers(item, allowed, minimum, maximum):
        return {key: number for key, number in object_or_empty(item).items()
                if key in allowed and type(number) in (int, float) and minimum <= number <= maximum}

    def safe_label(item, limit):
        return re.sub(r"[\t\r]", " ", str(item or "")).strip()[:limit]

    styles = object_or_empty(layout.get("styles"))
    normalized_styles = {}
    for region in LAYOUT_REGIONS:
        style = object_or_empty(styles.get(region))
        normalized = bounded_numbers(style, {"size"}, 8, 48)
        if style.get("font") in FONT_NAMES:
            normalized["font"] = style["font"]
        if style.get("align") in ("left", "center", "right"):
            normalized["align"] = style["align"]
        if style.get("border") in ("thin", "none"):
            normalized["border"] = style["border"]
        if type(style.get("bold")) is bool:
            normalized["bold"] = style["bold"]
        normalized_styles[region] = normalized

    metadata_input = object_or_empty(layout.get("metadata"))
    metadata = {
        field["key"]: metadata_input[field["key"]]
        if metadata_input.get(field["key"]) in ("left", "right", "hidden")
        else spec.get("metadata", {}).get(field["key"], "hidden")
        for field in spec["metadataFields"]
    }
    title = safe_label(layout.get("title"), 100) or spec["defaultTitle"]
    if scope == "reconciliation" and isinstance(layout.get("title"), str):
        title = re.sub(r"[\t\r]", " ", layout["title"]).strip()[:100] or spec["defaultTitle"]

    return {
        "name": safe_label(layout.get("name"), 60),
        "title": title,
        "columnOrder": order,
        "hiddenKeys": hidden,
        "columnLayout": columns,
        "widths": bounded_numbers(layout.get("widths"), set(order) | {column["id"] for column in columns}, 5, 100),
        "heights": bounded_numbers(layout.get("heights"), set(LAYOUT_REGIONS), 12, 120),
        "styles": normalized_styles,
        "metadata": metadata,
        "mergeTitle": layout.get("mergeTitle") is not False,
        "mergeOrderCells": layout.get("mergeOrderCells") is True,
        "margins": bounded_numbers(layout.get("margins"), set(PRINT_EDGES), 0, 55),
    }
