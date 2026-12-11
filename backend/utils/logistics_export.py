"""Build logistics exports from the sanitized workbook layout."""

import copy
import datetime as dt
import io
import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
from xml.etree import ElementTree as ET

from utils.logistics_workbook_styles import LogisticsWorkbookStyles


EXPORT_COLUMNS = (
    ("serial", "序号"),
    ("date", "发货日期"),
    ("orderDate", "订单日期"),
    ("customer", "客户名称"),
    ("goods", "物品名称"),
    ("quantity", "数量（kg）"),
    ("address", "收货地址"),
    ("shippingMethod", "发货方式"),
    ("vehicle", "车牌号/单号"),
    ("price", "价格（趟）"),
    ("receipt", "回单回传"),
    ("remark", "备注"),
)
DEFAULT_EXPORT_SETTINGS = {
    "columnOrder": [key for key, _ in EXPORT_COLUMNS],
    "hiddenKeys": [],
    "goodsNameMode": "all",
    "addressLength": "all",
}
TEMPLATE_PATH = (
    Path(__file__).resolve().parents[1]
    / "assets"
    / "logistics-freight-record-template.xlsx"
)
TEMPLATE_COLUMN_KEYS = tuple(key for key, _ in EXPORT_COLUMNS if key != "orderDate")
TEMPLATE_COLUMN_COUNT = len(TEMPLATE_COLUMN_KEYS)
MERGED_ORDER_FIELDS = ("serial", "date", "orderDate", "customer", "goods", "quantity", "address")
LAYOUT_REGIONS = ("title", "info", "header", "body")
META_FIELDS = {"author": "left", "dateRange": "right", "count": "right"}
FONT_NAMES = ("Microsoft YaHei", "SimSun", "SimHei", "Arial")
PRINT_EDGES = ("top", "right", "bottom", "left")
INVALID_XML_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
BUILTIN_TEMPLATE_NAME = "系统默认模板"
DEFAULT_TITLE = "运费记录单"
EXAMPLE_DATE_RANGE = "2026年12月7日-2026年12月8日"
EXAMPLE_RECORDS = (
    {
        "date": "2026-12-07",
        "shipped_date": "2026-12-08",
        "order_client": "示例客户",
        "receiver_address": "浙江省杭州市示例地址",
        "order_goods": [
            {"name": "树脂", "quantity": 1200},
            {"name": "固化剂", "quantity": 300},
        ],
        "shipping_method": 3,
        "tracking_number": "浙A·12345",
        "freight_costs": [
            {"type": "freight", "amount": 480},
            {"type": "other", "note": "装卸费", "amount": 60},
            {"type": "other", "note": "送货费", "amount": 120},
        ],
        "remark": "示例订单",
    },
    {
        "_source_type": "shipment",
        "created_at": "2026-12-07 15:30:00",
        "shipped_date": "2026-12-08",
        "sender_name": "示例发货人",
        "receiver_address": "江苏省南京市示例地址",
        "goods_description": "包装材料",
        "shipping_method": 2,
        "carrier_name": "示例快递",
        "tracking_number": "EXAMPLE-0002",
        "freight_costs": [{"type": "freight", "amount": 32}],
        "receipt_img_url": "/example.jpg",
    },
)
MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS = {
    "m": MAIN_NS,
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "x14ac": "http://schemas.microsoft.com/office/spreadsheetml/2009/9/ac",
    "xr9": "http://schemas.microsoft.com/office/spreadsheetml/2016/revision9",
}


def _tag(local_name):
    return f"{{{MAIN_NS}}}{local_name}"


def normalize_export_settings(value):
    settings = value if isinstance(value, dict) else {}
    keys = [key for key, _ in EXPORT_COLUMNS]
    key_set = set(keys)

    requested_order = settings.get("columnOrder")
    if not isinstance(requested_order, list):
        requested_order = []
    order = []
    for key in requested_order:
        if isinstance(key, str) and key in key_set and key not in order:
            order.append(key)
    order.extend(key for key in keys if key not in order)

    requested_hidden = settings.get("hiddenKeys")
    if not isinstance(requested_hidden, list):
        requested_hidden = []
    hidden = list(dict.fromkeys(
        key for key in requested_hidden
        if isinstance(key, str) and key in key_set
    ))
    if len(hidden) == len(keys):
        hidden.remove(order[-1])

    address_length = settings.get("addressLength")
    normalized = {
        "columnOrder": order,
        "hiddenKeys": hidden,
        "goodsNameMode": settings.get("goodsNameMode")
        if settings.get("goodsNameMode") in ("all", "first") else "all",
        "addressLength": 6 if address_length in (6, "6") else "all",
    }
    template_id = settings.get("templateId")
    if type(template_id) is int and 0 < template_id < 2**63:
        normalized["templateId"] = template_id
    return normalized


def _object(value):
    return value if isinstance(value, dict) else {}


def _bounded_numbers(values, keys, minimum, maximum):
    return {
        key: value for key, value in _object(values).items()
        if key in keys and type(value) in (int, float) and minimum <= value <= maximum
    }


def _label(value, limit):
    if not isinstance(value, str):
        return ""
    return re.sub(r"[\t\n\r]", " ", INVALID_XML_TEXT.sub("", value)).strip()[:limit]


def _normalize_column_layout(layout, settings):
    keys = [key for key, _ in EXPORT_COLUMNS]
    key_set = set(keys)
    requested_hidden = set(settings["hiddenKeys"])
    source = layout.get("columnLayout")
    if not isinstance(source, list):
        return [
            {"id": key, "key": key}
            for key in settings["columnOrder"]
            if key not in requested_hidden
        ]

    columns = []
    ids = set()
    bound = set()

    def next_id(index):
        candidate = f"blank-{index + 1}"
        suffix = 1
        while candidate in ids or candidate in key_set:
            candidate = f"blank-{index + 1}-{suffix}"
            suffix += 1
        return candidate

    for index, item in enumerate(source[:64]):
        item = _object(item)
        key = item.get("key")
        if not isinstance(key, str) or key not in key_set or key in bound or key in requested_hidden:
            key = None
        column_id = item.get("id")
        if not isinstance(column_id, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", column_id) or column_id in ids:
            column_id = key if key and key not in ids else next_id(index)
        elif key is None and column_id in key_set:
            column_id = next_id(index)
        ids.add(column_id)
        if key:
            bound.add(key)
        columns.append({"id": column_id, "key": key})

    if not columns:
        return _normalize_column_layout({"columnLayout": None}, settings)
    if not bound:
        key = next((key for key in settings["columnOrder"] if key not in requested_hidden), keys[0])
        columns[0]["key"] = key
        bound.add(key)

    order = [column["key"] for column in columns if column["key"]]
    order.extend(key for key in settings["columnOrder"] if key not in bound)
    settings["columnOrder"] = order
    settings["hiddenKeys"] = [key for key in keys if key not in bound]
    return columns


def _columns_for_export(layout, settings):
    source = layout.get("columnLayout")
    if not isinstance(source, list):
        return [{"id": key, "key": key} for key in settings["columnOrder"]]

    hidden = set(settings["hiddenKeys"])
    requested = [key for key in settings["columnOrder"] if key not in hidden]
    columns = []
    next_key = 0
    used_ids = {column["id"] for column in source}
    for column in source:
        key = column.get("key")
        if key is None:
            columns.append(column)
            continue
        if key in hidden:
            continue
        if next_key < len(requested):
            columns.append({**column, "key": requested[next_key]})
            next_key += 1

    for key in requested[next_key:]:
        column_id = key if key not in used_ids else f"field-{key}"
        suffix = 1
        while column_id in used_ids:
            column_id = f"field-{key}-{suffix}"
            suffix += 1
        used_ids.add(column_id)
        columns.append({"id": column_id, "key": key})
    return columns


def _style_options(value):
    style = _object(value)
    result = _bounded_numbers(style, ("size",), 8, 48)
    for key, choices in (
        ("font", FONT_NAMES), ("align", ("left", "center", "right")), ("border", ("thin", "none")),
    ):
        if style.get(key) in choices:
            result[key] = style[key]
    if type(style.get("bold")) is bool:
        result["bold"] = style["bold"]
    return result


def normalize_template_layout(value):
    """Accept only the editable parts of the logistics workbook layout."""
    layout = _object(value)
    settings = normalize_export_settings(layout)
    column_layout = _normalize_column_layout(layout, settings)
    metadata = _object(layout.get("metadata"))
    styles = _object(layout.get("styles"))
    width_keys = set(settings["columnOrder"]) | {column["id"] for column in column_layout}
    return {
        "name": _label(layout.get("name"), 60),
        "title": _label(layout.get("title"), 100) or DEFAULT_TITLE,
        "columnOrder": settings["columnOrder"],
        "hiddenKeys": settings["hiddenKeys"],
        "columnLayout": column_layout,
        "widths": _bounded_numbers(layout.get("widths"), width_keys, 5, 100),
        "heights": _bounded_numbers(layout.get("heights"), LAYOUT_REGIONS, 12, 120),
        "styles": {key: _style_options(styles.get(key)) for key in LAYOUT_REGIONS},
        "metadata": {
            key: metadata[key] if metadata.get(key) in ("left", "right", "hidden") else position
            for key, position in META_FIELDS.items()
        },
        "mergeTitle": layout.get("mergeTitle") is not False,
        "mergeOrderCells": layout.get("mergeOrderCells") is not False,
        "margins": _bounded_numbers(layout.get("margins"), PRINT_EDGES, 0, 55),
    }


def settings_from_json(value, templates):
    try:
        parsed = _object(json.loads(value))
    except (TypeError, ValueError):
        parsed = {}
    template_id = parsed.get("templateId")
    template = next((entry for entry in templates if entry["id"] == template_id), None)
    if template is None:
        parsed.pop("templateId", None)
        return normalize_export_settings(parsed)
    return normalize_export_settings({**template, **parsed})


def _text(value):
    return "" if value is None else str(value)


def _decimal(value):
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
        return number if number.is_finite() else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def _decode_list(value):
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return parsed if isinstance(parsed, list) else []
        except (TypeError, ValueError, json.JSONDecodeError):
            return []
    return []


def _quantity(record):
    items = _decode_list(record.get("order_goods"))
    if items:
        quantities = []
        for item in items:
            if not isinstance(item, dict):
                return None
            quantity = _decimal(item.get("quantity"))
            if quantity is None:
                return None
            quantities.append(quantity)
        return sum(quantities, Decimal(0))

    if record.get("_source_type") == "shipment":
        return None

    legacy_weight = _text(record.get("goods_weight")).strip()
    match = re.fullmatch(
        r"([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*(?:kg|公斤|千克)?",
        legacy_weight,
        re.IGNORECASE,
    )
    return _decimal(match.group(1)) if match else None


def _goods_names(record, mode):
    items = _decode_list(record.get("order_goods"))
    if items:
        names = [
            _text(item.get("goods_name") or item.get("name")).strip()
            for item in items if isinstance(item, dict)
        ]
        names = [name for name in names if name]
        if mode == "first":
            return names[0] if names else ""
        return "、".join(names)
    return _text(record.get("goods_name") or record.get("goods_description"))


def _method_and_vehicle(record):
    method_value = record.get("shipping_method")
    try:
        method = int(method_value) if method_value not in (None, "") else None
    except (TypeError, ValueError):
        method = None

    method_names = {0: "物流", 1: "零担快运", 2: "快递", 3: "专车", 4: "其它"}
    custom_method = _text(record.get("shipping_custom")).strip()
    carrier = _text(record.get("carrier_name")).strip()
    tracking = _text(record.get("tracking_number")).strip()
    legacy_number = _text(record.get("logistics_no")).strip()

    if not carrier and legacy_number and method in (0, 1, 2):
        separator = legacy_number.rfind("-")
        if separator > 0 and separator < len(legacy_number) - 1:
            carrier = legacy_number[:separator].strip()
            tracking = tracking or legacy_number[separator + 1:].strip()

    if method == 4:
        method_name = custom_method or "其它"
    elif method in (0, 1, 2) and carrier:
        method_name = carrier
    elif method in method_names:
        method_name = method_names[method]
    else:
        method_name = _text(record.get("logistics_type")).strip() or "未选择"

    if not tracking:
        tracking = legacy_number
    return method_name, tracking


def _freight_rows(record):
    costs = _decode_list(record.get("freight_costs"))
    base_total = Decimal(0)
    has_base = False
    extras = []

    for index, cost in enumerate(costs):
        if not isinstance(cost, dict):
            continue
        amount = _decimal(cost.get("amount"))
        if amount is None:
            continue
        kind = cost.get("type")
        if kind == "freight" or (kind not in ("freight", "other") and index == 0):
            base_total += amount
            has_base = True
        elif kind == "other":
            extras.append((
                _text(cost.get("note")).strip() or "其它费用",
                amount,
            ))

    return base_total if has_base else None, extras


def _excel_date(value):
    raw = _text(value).strip()
    if not raw:
        return None
    try:
        date = dt.date.fromisoformat(raw[:10])
    except ValueError:
        return None
    return Decimal((date - dt.date(1899, 12, 30)).days)


def _record_rows(record, serial, settings):
    is_shipment = record.get("_source_type") == "shipment"
    method, vehicle = _method_and_vehicle(record)
    base_price, extras = _freight_rows(record)
    address = _text(record.get("receiver_address"))
    if settings["addressLength"] == 6:
        address = "".join(list(address)[:6])

    primary = {
        "serial": serial,
        "date": _excel_date(
            record.get("shipped_date")
            or (record.get("created_at") if is_shipment else record.get("completed_date") or record.get("date"))
        ),
        "orderDate": _excel_date(
            record.get("order_date")
            or (record.get("created_at") if is_shipment else record.get("date"))
        ),
        "customer": _text(record.get("sender_name" if is_shipment else "order_client")),
        "goods": _goods_names(record, settings["goodsNameMode"]),
        "quantity": _quantity(record),
        "address": address,
        "shippingMethod": method,
        "vehicle": vehicle,
        "price": base_price,
        "receipt": "已传" if _text(record.get("receipt_img_url")).strip() else "",
        "remark": _text(record.get("remark")),
    }
    rows = [primary]
    for note, amount in extras:
        continuation = {key: None for key, _ in EXPORT_COLUMNS}
        continuation["vehicle"] = note
        continuation["price"] = amount
        continuation["receipt"] = primary["receipt"]
        rows.append(continuation)
    return rows


def _column_number(address):
    number = 0
    for char in address:
        if not char.isalpha():
            break
        number = number * 26 + ord(char.upper()) - ord("A") + 1
    return number


def _column_name(number):
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def _style_ids(row, keys):
    ids = {}
    for cell in row.findall(_tag("c")):
        match = re.match(r"([A-Z]+)", cell.get("r", ""))
        if not match:
            continue
        index = _column_number(match.group(1)) - 1
        if index < len(keys):
            ids[keys[index]] = cell.get("s", "0")
    return ids


def _set_inline_text(cell, value):
    for child in list(cell):
        if child.tag in (_tag("f"), _tag("v"), _tag("is")):
            cell.remove(child)
    cell.set("t", "inlineStr")
    inline = ET.SubElement(cell, _tag("is"))
    text = ET.SubElement(inline, _tag("t"))
    text.text = INVALID_XML_TEXT.sub("", _text(value))


def _write_cell(row, row_index, column_index, key, value, styles):
    attrs = {"r": f"{_column_name(column_index + 1)}{row_index}"}
    style = styles.get(key) if key is not None else styles.get("date")
    if style is not None:
        attrs["s"] = style
    cell = ET.SubElement(row, _tag("c"), attrs)
    if value is None or value == "":
        return

    if key in ("serial", "date", "orderDate", "quantity", "price"):
        number = _decimal(value)
        if number is None:
            return
        value_node = ET.SubElement(cell, _tag("v"))
        value_node.text = format(number, "f")
        return

    _set_inline_text(cell, value)


def _read_column_templates(cols_node):
    by_index = {}
    default = None
    for column in cols_node.findall(_tag("col")):
        low = int(column.get("min", "1"))
        high = int(column.get("max", low))
        if low <= TEMPLATE_COLUMN_COUNT <= high:
            default = column
        for index in range(low, min(high, TEMPLATE_COLUMN_COUNT) + 1):
            by_index[index - 1] = column
    return by_index, default


def logistics_template_example():
    with ZipFile(TEMPLATE_PATH) as workbook:
        sheet = ET.fromstring(workbook.read("xl/worksheets/sheet1.xml"))
    columns, default_column = _read_column_templates(sheet.find(_tag("cols")))
    widths = {
        key: float(columns.get(index, default_column).get("width"))
        for index, key in enumerate(TEMPLATE_COLUMN_KEYS)
    }
    widths["orderDate"] = widths["date"]
    sheet_rows = sheet.find(_tag("sheetData"))
    heights = {key: float(sheet_rows[index].get("ht")) for index, key in enumerate(LAYOUT_REGIONS)}
    margins = sheet.find(_tag("pageMargins"))
    records = [
        _record_rows(record, index, DEFAULT_EXPORT_SETTINGS)
        for index, record in enumerate(EXAMPLE_RECORDS, 1)
    ]
    for group in records:
        for line in group:
            for key in ("date", "orderDate"):
                if line[key] is not None:
                    line[key] = (dt.date(1899, 12, 30) + dt.timedelta(days=int(line[key]))).isoformat()

    return {
        "widths": widths,
        "heights": heights,
        "margins": {edge: round(float(margins.get(edge)) * 25.4, 2) for edge in PRINT_EDGES},
        "mergedFields": MERGED_ORDER_FIELDS,
        "dateRange": EXAMPLE_DATE_RANGE,
        "records": records,
    }


def _replace_columns(sheet_root, columns, hidden_keys, widths):
    cols_node = sheet_root.find(_tag("cols"))
    if cols_node is None:
        cols_node = ET.Element(_tag("cols"))
        sheet_data = sheet_root.find(_tag("sheetData"))
        sheet_root.insert(list(sheet_root).index(sheet_data), cols_node)

    templates, default_template = _read_column_templates(cols_node)
    for child in list(cols_node):
        cols_node.remove(child)

    original_indexes = {key: index for index, key in enumerate(TEMPLATE_COLUMN_KEYS)}
    for target_index, descriptor in enumerate(columns, start=1):
        key = descriptor.get("key")
        style_source = "date" if key in (None, "orderDate") else key
        source_index = original_indexes[style_source]
        template = templates.get(source_index, default_template)
        column = copy.deepcopy(template) if template is not None else ET.Element(_tag("col"))
        column.set("min", str(target_index))
        column.set("max", str(target_index))
        width = widths.get(descriptor["id"], widths.get(key))
        if width is not None:
            column.set("width", str(width))
            column.set("customWidth", "1")
        if key in hidden_keys:
            column.set("hidden", "1")
        else:
            column.attrib.pop("hidden", None)
        cols_node.append(column)

    if default_template is not None:
        trailing = copy.deepcopy(default_template)
        trailing.set("min", str(len(columns) + 1))
        trailing.set("max", "16379")
        cols_node.append(trailing)


def _replace_body_merges(sheet_root, groups, columns, enabled):
    merges = sheet_root.find(_tag("mergeCells"))
    if merges is None:
        merges = ET.Element(_tag("mergeCells"))
        sheet_data = sheet_root.find(_tag("sheetData"))
        sheet_root.insert(list(sheet_root).index(sheet_data) + 1, merges)

    for child in list(merges):
        reference = child.get("ref", "")
        match = re.search(r"\d+", reference)
        if match and int(match.group()) >= 4:
            merges.remove(child)

    positions = {column["key"]: index for index, column in enumerate(columns) if column.get("key")}
    for first_row, last_row in groups:
        if not enabled or first_row == last_row:
            continue
        for key in MERGED_ORDER_FIELDS:
            if key not in positions:
                continue
            column = _column_name(positions[key] + 1)
            ET.SubElement(merges, _tag("mergeCell"), {
                "ref": f"{column}{first_row}:{column}{last_row}"
            })
    if len(merges):
        merges.set("count", str(len(merges)))
    else:
        sheet_root.remove(merges)


def _merge_row_cells(merges, first, last, row_number):
    if first < last:
        ET.SubElement(merges, _tag("mergeCell"), {
            "ref": f"{_column_name(first)}{row_number}:{_column_name(last)}{row_number}",
        })


def _set_metadata_row(row, merges, visible, values, positions, column_count):
    groups = [
        [text for key, text in values.items() if positions[key] == side]
        for side in ("left", "right")
    ]
    narrow = len(visible) < 4
    if not narrow and all(groups):
        split = visible[len(visible) // 2]
        slots = [(visible[0], split - 1, groups[0]), (split, visible[-1], groups[1])]
    else:
        slots = [(visible[0], visible[-1], groups[0] + groups[1])]
    for child in list(row):
        row.remove(child)
    cells = {
        index: ET.SubElement(row, _tag("c"), {"r": f"{_column_name(index)}2", "s": "3"})
        for index in range(1, column_count + 1)
    }
    for first, last, parts in slots:
        if parts:
            _set_inline_text(cells[first], ("\n" if narrow else "    ").join(parts))
            _merge_row_cells(merges, first, last, 2)
    if narrow:
        row.set("ht", str(22 + 17 * sum(map(len, groups))))


def _set_header_rows(sheet_root, author, date_range, count, columns, hidden_keys, layout):
    sheet_data = sheet_root.find(_tag("sheetData"))
    rows = {int(row.get("r", "0")): row for row in sheet_data.findall(_tag("row"))}
    visible = [index for index, column in enumerate(columns, 1) if column.get("key") not in hidden_keys]
    last = len(columns)
    merges = sheet_root.find(_tag("mergeCells"))
    for cell in list(merges):
        if cell.get("ref", "") in ("A1:I1", "G2:I2"):
            merges.remove(cell)

    for child in list(rows[1]):
        rows[1].remove(child)
    for index in range(1, last + 1):
        cell = ET.SubElement(rows[1], _tag("c"), {"r": f"{_column_name(index)}1", "s": "2"})
        if index == visible[0]:
            _set_inline_text(cell, layout.get("title", DEFAULT_TITLE))
    if layout.get("mergeTitle", True):
        end = visible[-1] if layout or visible[0] != 1 else last
        _merge_row_cells(merges, visible[0], end, 1)

    values = {
        "author": f"制单人：  {_text(author)}",
        "dateRange": f"日期：{date_range}",
        "count": f"共 {count} 单",
    }
    if not layout and 2 in visible and 7 in visible and sum(index >= 7 for index in visible) >= 3:
        for cell in rows[2].findall(_tag("c")):
            if cell.get("r") == "B2":
                _set_inline_text(cell, values["author"])
            elif cell.get("r") == "G2":
                _set_inline_text(cell, f"{values['dateRange']}    {values['count']}")
        _merge_row_cells(merges, 7, last, 2)
    else:
        _set_metadata_row(rows[2], merges, visible, values, layout.get("metadata", META_FIELDS), last)

    for child in list(rows[3]):
        rows[3].remove(child)
    labels = dict(EXPORT_COLUMNS)
    for index, column in enumerate(columns, 1):
        cell = ET.SubElement(rows[3], _tag("c"), {"r": f"{_column_name(index)}3", "s": "5"})
        _set_inline_text(cell, labels.get(column.get("key"), ""))
    for number, region in enumerate(LAYOUT_REGIONS[:3], 1):
        row = rows[number]
        row.set("spans", f"1:{last}")
        if region in layout.get("heights", {}):
            row.set("ht", str(layout["heights"][region]))
            row.set("customHeight", "1")
    return rows


def build_logistics_workbook(records, settings=None, author="", date_range="", layout=None):
    """Fill the original styled sheet while retaining its page and print settings."""
    if not TEMPLATE_PATH.is_file():
        raise FileNotFoundError("logistics export template is missing")

    layout = normalize_template_layout(layout) if layout is not None else {}
    config = normalize_export_settings({**layout, **_object(settings)})
    columns = _columns_for_export(layout, config)
    hidden_keys = set() if isinstance(layout.get("columnLayout"), list) else set(config["hiddenKeys"])
    record_rows = [
        _record_rows(record, serial, config)
        for serial, record in enumerate(records, start=1)
    ]
    minimum_body_rows = 24
    target_body_count = max(minimum_body_rows, sum(map(len, record_rows)))

    with ZipFile(TEMPLATE_PATH, "r") as template:
        package = {info.filename: (info, template.read(info.filename))
                   for info in template.infolist() if not info.is_dir()}
        comment = template.comment

    sheet_path = "xl/worksheets/sheet1.xml"
    styles_path = "xl/styles.xml"
    sheet_root = ET.fromstring(package[sheet_path][1])
    _register_sheet_namespaces()
    sheet_data = sheet_root.find(_tag("sheetData"))
    template_rows = {
        int(row.get("r", "0")): row
        for row in sheet_data.findall(_tag("row"))
    }
    primary_styles = _style_ids(template_rows[6], TEMPLATE_COLUMN_KEYS)
    continuation_styles = _style_ids(template_rows[5], TEMPLATE_COLUMN_KEYS)
    if "date" in primary_styles:
        primary_styles["orderDate"] = primary_styles["date"]
    if "date" in continuation_styles:
        continuation_styles["orderDate"] = continuation_styles["date"]
    _replace_columns(sheet_root, columns, hidden_keys, layout.get("widths", {}))
    header_rows = _set_header_rows(sheet_root, author, date_range, len(record_rows), columns, hidden_keys, layout)
    body_height = str(layout.get("heights", {}).get("body", 33))

    styles = layout.get("styles", {})
    if any(styles.values()):
        style_root = ET.fromstring(package[styles_path][1])
        editor = LogisticsWorkbookStyles(style_root)
        for number, region in enumerate(LAYOUT_REGIONS[:3], 1):
            for cell in header_rows[number].findall(_tag("c")):
                cell.set("s", editor.cell_style(cell.get("s", "0"), styles[region]))
        for style_ids in (primary_styles, continuation_styles):
            for key, style_id in style_ids.items():
                style_ids[key] = editor.cell_style(style_id, styles["body"])
        package[styles_path] = (package[styles_path][0], ET.tostring(
            style_root, encoding="utf-8", xml_declaration=True
        ))

    page_margins = sheet_root.find(_tag("pageMargins"))
    for edge, millimetres in layout.get("margins", {}).items():
        page_margins.set(edge, f"{millimetres / 25.4:.10f}")
    for edge, margin in (("header", "top"), ("footer", "bottom")):
        if float(page_margins.get(edge)) > float(page_margins.get(margin)):
            page_margins.set(edge, page_margins.get(margin))

    for row in list(sheet_data):
        if int(row.get("r", "0")) >= 4:
            sheet_data.remove(row)

    groups = []
    row_index = 4
    for rows in record_rows:
        first_row = row_index
        for line_index, values in enumerate(rows):
            styles = primary_styles if line_index == 0 else continuation_styles
            row = ET.SubElement(sheet_data, _tag("row"), {
                "r": str(row_index), "ht": body_height, "customHeight": "1", "spans": f"1:{len(columns)}"
            })
            for column_index, column in enumerate(columns):
                key = column.get("key")
                value = None if key is None or key in hidden_keys else values.get(key)
                _write_cell(row, row_index, column_index, key, value, styles)
            row_index += 1
        groups.append((first_row, row_index - 1))

    while row_index < 4 + target_body_count:
        row = ET.SubElement(sheet_data, _tag("row"), {
            "r": str(row_index), "ht": body_height, "customHeight": "1", "spans": f"1:{len(columns)}"
        })
        for column_index, column in enumerate(columns):
            key = column.get("key")
            _write_cell(row, row_index, column_index, key, None, primary_styles)
        row_index += 1

    _replace_body_merges(sheet_root, groups, columns, layout.get("mergeOrderCells", True))
    dimension = sheet_root.find(_tag("dimension"))
    last_row = max(27, row_index - 1)
    if dimension is not None:
        dimension.set("ref", f"A1:{_column_name(len(columns))}{last_row}")
    package[sheet_path] = (package[sheet_path][0], ET.tostring(
        sheet_root, encoding="utf-8", xml_declaration=True
    ))

    workbook_path = "xl/workbook.xml"
    workbook_root = ET.fromstring(package[workbook_path][1])
    for sheet in workbook_root.findall(f".//{_tag('sheets')}/{_tag('sheet')}"):
        sheet.set("name", "运费记录单")
    package[workbook_path] = (package[workbook_path][0], ET.tostring(
        workbook_root, encoding="utf-8", xml_declaration=True
    ))

    output = io.BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as workbook:
        workbook.comment = comment
        for name, (info, content) in package.items():
            workbook.writestr(info, content)
    output.seek(0)
    return output


def _register_sheet_namespaces():
    for prefix, uri in NS.items():
        ET.register_namespace(prefix, uri)
