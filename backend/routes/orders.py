"""
订单管理 API 路由
"""
from collections import Counter

from flask import Blueprint, request, jsonify, Response, stream_with_context
from utils.db_helper import read_orders, save_order, serialize_order, read_carrier_tags, write_carrier_tags
from utils.db import get_db
from utils.access_scope import can_access_scope, filter_records_by_scope
from utils.auth import (
    admin_permission_granted,
    current_identity,
    get_current_user,
    permission_granted,
    require_admin_permission,
    require_any_admin_permission,
    require_login,
    require_permission,
)
from utils.bank_account_helpers import (
    adjust_bank_account_balance,
    resolve_settlement_account,
)
from utils.document_numbers import (
    DocumentNumberError, business_now, claim_document_number, entered_number,
    next_document_number, numbering_date,
)
from utils.permission_catalog import ADMIN_SALES_ORDER_PERMISSIONS
from utils.notifications import create_audit_notifications, complete_audit_notifications
from utils.receipt_images import remove_receipt_image, replace_receipt_image
from utils.store_visibility import ORDER_STORE_ID_SQL, active_stores_only, store_is_visible, store_visibility_sql
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import threading
from queue import Queue, Empty

orders_bp = Blueprint('orders', __name__, url_prefix='/api/orders')

# 线程锁
orders_lock = threading.Lock()
DEFAULT_GOODS_PACKAGING = '无'
DEFAULT_LOGISTICS_SERVICE = '送货上门+回单拍照回传'
MONEY_QUANT = Decimal('0.01')

# 订单实时推送订阅者。每个前台页面对应一个队列，订单写入成功后立即广播。
order_event_subscribers = set()
order_event_subscribers_lock = threading.Lock()


def order_store_id(order):
    """Resolve the store for both current and legacy order records."""
    store_id = order.get('store_id', order.get('storeId'))
    if store_id not in (None, ''):
        try:
            return int(store_id)
        except (TypeError, ValueError):
            return None

    order_type = order.get('type')
    if order_type in (1, '1'):
        return 1
    if order_type in (2, '2'):
        return 2
    return None


def filter_orders_by_store_scope(orders, user=None):
    return filter_records_by_scope(
        orders,
        user,
        "store",
        order_store_id,
    )


def normalize_logistics_service(value):
    """将旧订单的服务数组和新订单的服务字符串统一为字符串。"""
    if isinstance(value, list):
        return value[0] if value else DEFAULT_LOGISTICS_SERVICE
    return str(value or DEFAULT_LOGISTICS_SERVICE)


def broadcast_order_event(action, order=None, order_id=None):
    """向所有已连接的前台页面推送订单变更事件。"""
    payload = {
        'action': action,
        'order': order,
        'orderId': order_id if order_id is not None else (order or {}).get('id')
    }

    with order_event_subscribers_lock:
        subscribers = list(order_event_subscribers)

    for subscriber in subscribers:
        subscriber.put(payload)

def sanitize_filename(name):
    """文件名清理函数"""
    forbidden = ['<', '>', ':', '"', '/', '\\', '|', '?', '*', '#', '%']
    name = str(name or '未填写')
    for ch in forbidden:
        name = name.replace(ch, '_')
    return name[:24]


def money(value):
    """Convert stored/request values to a two-decimal monetary Decimal."""
    try:
        return Decimal(str(value or 0)).quantize(
            MONEY_QUANT,
            rounding=ROUND_HALF_UP
        )
    except (InvalidOperation, TypeError, ValueError):
        return Decimal('0.00')

# ==========================================
# 订单接口
# ==========================================

@orders_bp.route('', methods=['GET'])
@require_permission('touch.order.read')
def get_orders():
    """获取所有订单"""
    orders_data = read_orders(active_only=active_stores_only())
    orders = filter_orders_by_store_scope(
        orders_data.get('orders', []),
        get_current_user(),
    )
    return jsonify(orders)


@orders_bp.route('/next-number', methods=['GET'])
@require_admin_permission(ADMIN_SALES_ORDER_PERMISSIONS["create"])
def get_next_order_number():
    try:
        day = numbering_date(request.args.get('date'))
    except DocumentNumberError as error:
        return jsonify(error.payload), error.status
    with get_db() as conn:
        return jsonify({"number": next_document_number(conn, "ZG", day), "date": day})


def _order_product_ids(order_goods):
    """Return distinct product IDs from saved sales order lines."""
    try:
        items = json.loads(order_goods or '[]')
    except (TypeError, ValueError):
        return set()
    if not isinstance(items, list):
        return set()

    product_ids = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            product_id = int(str(item.get('product_id') or item.get('productId') or ''))
        except ValueError:
            continue
        if 0 < product_id < 2**63:
            product_ids.add(product_id)
    return product_ids


@orders_bp.route('/customer-history', methods=['GET'])
@require_any_admin_permission(ADMIN_SALES_ORDER_PERMISSIONS["create"], ADMIN_SALES_ORDER_PERMISSIONS["edit"])
def get_customer_order_history():
    """Return saved delivery details and product usage for the selected customer and store."""
    store_id = request.args.get('storeId', type=int)
    customer_id = request.args.get('customerId', type=int)
    if not all(value is not None and 0 < value < 2**63 for value in (store_id, customer_id)):
        return jsonify({'message': '请选择门店和客户'}), 400
    if not can_access_scope(get_current_user(), 'store', store_id):
        return jsonify({'message': '无权读取该门店的订单历史'}), 403

    contacts = {}
    services = {}
    packaging = {}
    product_usage = Counter()

    def clean(value):
        return str(value or '').strip()

    with get_db() as conn:
        if not store_is_visible(conn, store_id):
            return jsonify({'message': '所属门店已停用'}), 404
        customer = conn.execute(
            'SELECT customer_name FROM customers WHERE id = ? AND store_id = ?', (customer_id, store_id)
        ).fetchone()
        if not customer:
            return jsonify({'message': '所选客户不属于该门店或已不存在'}), 404

        # Old orders can lack a customer ID. Use the name only when it identifies a single
        # customer at this store, and never match an order linked to a different customer.
        legacy_name = customer['customer_name']
        if not legacy_name or conn.execute('''
            SELECT 1 FROM customers
            WHERE store_id = ? AND customer_name = ? AND id <> ?
            LIMIT 1
        ''', (store_id, legacy_name, customer_id)).fetchone():
            legacy_name = None

        rows = conn.execute('''
            SELECT contact_person, contact_phone, contact_address,
                   receiver_name, receiver_phone, receiver_address,
                   logistics_service, goods_packaging, order_goods
            FROM orders
            WHERE (customer_id = :customer_id OR (customer_id IS NULL AND order_client = :legacy_name))
              AND (store_id = :store_id OR (store_id IS NULL AND type IN (1, 2) AND type = :store_id))
              AND COALESCE(audit_state, 0) <> 2
            ORDER BY date DESC, id DESC
        ''', {'customer_id': customer_id, 'store_id': store_id, 'legacy_name': legacy_name})
        for row in rows:
            product_usage.update(_order_product_ids(row['order_goods']))
            name = clean(row['contact_person']) or clean(row['receiver_name'])
            if name:
                phone = clean(row['contact_phone']) or clean(row['receiver_phone'])
                address = clean(row['contact_address']) or clean(row['receiver_address'])
                contacts.setdefault((name, phone, address), {'name': name, 'phone': phone, 'address': address})

            service = clean(row['logistics_service'])
            if service.startswith(('[', '"')):
                try:
                    service = json.loads(service)
                except ValueError:
                    pass
            service_options = service if isinstance(service, list) else [service]
            for value in service_options:
                if isinstance(value, str) and value.strip():
                    services.setdefault(value.strip(), None)

            if value := clean(row['goods_packaging']):
                packaging.setdefault(value, None)

    return jsonify({
        'contacts': list(contacts.values()),
        'logisticsServices': list(services),
        'packagingOptions': list(packaging),
        'productUsage': dict(product_usage),
    })


@orders_bp.route('/history-price', methods=['GET'])
@require_permission('touch.order.read')
def get_history_price():
    """获取客户购买指定商品的最近一次成交单价。"""
    customer_id = request.args.get('customerId', type=int)
    product_id = request.args.get('productId', type=int)
    if customer_id is None or product_id is None:
        return jsonify({
            'success': False,
            'message': 'customerId 和 productId 为必填参数'
        }), 400

    with get_db() as conn:
        visible = store_visibility_sql(ORDER_STORE_ID_SQL)
        rows = conn.execute(
            f"""
            SELECT id, order_number, date, order_goods
            FROM orders
            WHERE customer_id = ?
              AND type = 1
              AND COALESCE(audit_state, 0) <> 2
              {visible}
            ORDER BY date DESC, id DESC
            """,
            (customer_id,),
        ).fetchall()

    for row in rows:
        try:
            order_goods = json.loads(row['order_goods'] or '[]')
        except (TypeError, ValueError, json.JSONDecodeError):
            order_goods = []
        if not isinstance(order_goods, list):
            continue

        for item in order_goods:
            try:
                item_product_id = int(item.get('product_id', item.get('productId')))
            except (TypeError, ValueError):
                continue
            if item_product_id != product_id:
                continue

            raw_price = item.get('price')
            try:
                price = Decimal(str(raw_price))
            except (InvalidOperation, TypeError, ValueError):
                continue
            if price < 0:
                continue

            return jsonify({
                'success': True,
                'price': float(price.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)),
                'orderNumber': row['order_number'] or '',
                'orderDate': row['date'] or '',
            })

    return jsonify({
        'success': True,
        'price': None,
        'orderNumber': '',
        'orderDate': '',
    })


@orders_bp.route('/events', methods=['GET'])
@require_permission('touch.order.read')
def order_events():
    """通过 SSE 推送订单变化，避免前台每隔几秒重复查询整张订单表。"""
    subscriber = Queue()

    with order_event_subscribers_lock:
        order_event_subscribers.add(subscriber)

    def event_stream():
        # 发送连接确认，同时让浏览器知道断线后应在 3 秒后重连。
        yield 'retry: 3000\nevent: connected\ndata: {}\n\n'

        try:
            while True:
                try:
                    payload = subscriber.get(timeout=20)
                    data = json.dumps(payload, ensure_ascii=False)
                    yield f'event: order-change\ndata: {data}\n\n'
                except Empty:
                    # SSE 注释行用于保活，避免代理或浏览器关闭空闲连接。
                    yield ': keep-alive\n\n'
        finally:
            with order_event_subscribers_lock:
                order_event_subscribers.discard(subscriber)

    return Response(
        stream_with_context(event_stream()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'X-Accel-Buffering': 'no'
        }
    )

@orders_bp.route('/<int:order_id>', methods=['GET'])
@require_permission('touch.order.read')
def get_order(order_id):
    """获取单个订单详情"""
    orders_data = read_orders(active_only=active_stores_only(), order_id=order_id)
    orders = filter_orders_by_store_scope(
        orders_data.get('orders', []),
        get_current_user(),
    )

    # 查找订单
    order = next((o for o in orders if o.get('id') == order_id), None)

    if not order:
        return jsonify({'success': False, 'message': '订单不存在'}), 404

    return jsonify(order)

@orders_bp.route('', methods=['POST'])
@require_admin_permission(ADMIN_SALES_ORDER_PERMISSIONS["create"])
def add_order():
    """创建新订单 - 支持新旧两种格式"""
    req_data = request.get_json(silent=True)
    if not isinstance(req_data, dict):
        return jsonify({"success": False, "message": "订单数据无效"}), 400
    try:
        with orders_lock:
            if 'items' in req_data and 'customerId' in req_data:
                return create_new_format_order(req_data)
            return create_old_format_order(req_data)
    except DocumentNumberError as error:
        return jsonify(error.payload), error.status


def create_old_format_order(req_data):
    """创建旧格式订单（兼容旧代码）"""
    ct = datetime.now().strftime('%Y-%m-%d %H:%M')

    new_order = {
        "title": req_data.get('title', ''),
        "status": "pending",
        "type": req_data.get('type', 0),
        "store_id": req_data.get('store_id', 1),
        "date": ct,
        "completed_date": "",
        "shipped_date": "",
        "shipping_method": "",
        "shipping_custom": "",
        "logistics_no": "",
        "order_client": req_data.get('order_client', ''),
        "receiver_name": req_data.get('receiver_name', ''),
        "receiver_phone": req_data.get('receiver_phone', ''),
        "receiver_address": req_data.get('receiver_address', ''),
        "goods_name": req_data.get('goods_name', ''),
        "goods_weight": req_data.get('goods_weight', ''),
        "goods_quantity": req_data.get('goods_quantity', ''),
        "goods_packaging": req_data.get('goods_packaging', ''),
        "logistics_service": req_data.get('logistics_service', ''),
        "remark": req_data.get('remark', '')
    }

    with get_db() as conn:
        new_order['id'] = save_order(conn, new_order)
    broadcast_order_event('created', order=new_order)
    return jsonify({"success": True, "data": new_order})


def _order_contact_and_account(conn, customer_id, store_id, settlement_account):
    customer = conn.execute(
        "SELECT customer_name, receivable FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    store = conn.execute("SELECT name FROM stores WHERE id = ?", (store_id,)).fetchone()
    store_name = store['name'] if store else ''
    account = resolve_settlement_account(conn, store_id, settlement_account, f'{store_name}结算账户')
    return customer['customer_name'] if customer else '', customer['receivable'] if customer else 0, account


def create_new_format_order(req_data):
    """创建新格式订单 - 新旧字段并存"""
    now = business_now()
    order_date = numbering_date(req_data.get('orderDate'), now.date().isoformat())
    customer_id = req_data.get('customerId')
    store_id = req_data.get('storeId')

    # 处理商品明细
    items = req_data.get('items', [])
    tax_enabled = bool(req_data.get('taxEnabled', False))
    order_goods = []
    goods_name_parts = []
    total_quantity = 0

    for item in items:
        product_id = item.get('productId')
        quantity = item.get('quantity', 0)
        warehouse_id = item.get('warehouseId')

        # 只校验商品ID，数量和仓库允许为空
        if not product_id:
            continue

        # 构建商品明细
        order_goods.append({
            "product_id": product_id,
            "goods_name": item.get('goodsName', ''),
            "spec": item.get('spec', ''),
            "unit": item.get('unit', ''),
            "warehouse_id": warehouse_id,
            "packages": item.get('packages', 0),
            "quantity": quantity,
            "price": item.get('price', 0),
            "tax_rate": item.get('taxRate', 0) if tax_enabled else 0,
            "tax_included_price": item.get('taxIncludedPrice', 0) if tax_enabled else 0,
            "amount": item.get('amount', 0),
            "total_amount": item.get('totalAmount', 0) if tax_enabled else 0,
            "remark": item.get('remark', '')
        })

        # 累加统计
        goods_name_parts.append(f"{item.get('goodsName', '')} {item.get('spec', '')} x{quantity}")
        total_quantity += quantity

    # 使用前端传递的总件数（用户手动修改后的值），如果没有则累加计算
    total_packages = req_data.get('totalPackages')
    if total_packages is None:
        total_packages = sum(item.get('packages', 0) for item in items)

    # 如果没有有效商品，返回错误
    if not order_goods:
        return jsonify({"success": False, "message": "至少需要添加一条商品明细"}), 400

    # 计算财务字段
    subtotal_amount = sum(item['amount'] for item in order_goods)
    tax_amount = (
        sum(item['total_amount'] - item['amount'] for item in order_goods)
        if tax_enabled else 0
    )
    total_amount = sum(item['total_amount'] for item in order_goods) if tax_enabled else 0
    default_receivable = total_amount if tax_enabled else subtotal_amount
    discount_amount = req_data.get('discountAmount', default_receivable)
    other_fees = req_data.get('otherFees', 0)
    should_receive = discount_amount + other_fees
    current_payment = req_data.get('currentPayment', 0)
    current_debt = should_receive - current_payment

    # 拼接旧格式字段
    goods_name = '、'.join(goods_name_parts)
    goods_weight = f"{total_quantity}{order_goods[0]['unit']}" if order_goods else ""
    goods_quantity = f"{total_packages}件"

    # 构建完整订单数据（新旧字段并存）
    new_order = {
        # 基础字段
        "title": "",
        "status": "pending",  # 默认未完成状态
        "type": 1,  # 新订单标识
        "date": f"{order_date} {now:%H:%M}",
        "completed_date": "",
        "completed_by": "",
        "shipped_date": "",
        "shipping_method": 0,
        "shipping_custom": "",
        "logistics_no": "无单号记录",
        "audit_state": 0,
        "store_id": store_id,

        # 旧字段（兼容性保留）
        "receiver_name": req_data.get('contactPerson', ''),
        "receiver_phone": req_data.get('contactPhone', ''),
        "receiver_address": req_data.get('contactAddress', ''),
        "goods_name": goods_name,
        "goods_weight": goods_weight,
        "goods_quantity": goods_quantity,
        "goods_packaging": req_data.get('goodsPackaging')
            or req_data.get('goods_packaging')
            or DEFAULT_GOODS_PACKAGING,
        "logistics_service": normalize_logistics_service(
            req_data.get('logisticsService')
            or req_data.get('logistics_service')
        ),
        "remark": req_data.get('orderRemark', ''),

        # 新字段（规范化结构）
        "customer_id": customer_id,
        "warehouse_id": req_data.get('warehouseId'),
        "contact_person": req_data.get('contactPerson', ''),
        "contact_phone": req_data.get('contactPhone', ''),
        "contact_address": req_data.get('contactAddress', ''),
        "project_name": req_data.get('projectName', ''),
        "sales_person": req_data.get('salesPerson', ''),
        "creator": req_data.get('creator', ''),
        "total_packages": total_packages,  # 🎯 核心修复：保存用户手动修改的总件数

        # 商品明细
        "order_goods": order_goods,

        # 财务字段
        "subtotal_amount": round(subtotal_amount, 2),
        "tax_amount": round(tax_amount, 2),
        "total_amount": round(total_amount, 2),
        "discount_amount": round(discount_amount, 2),
        "other_fees": round(other_fees, 2),
        "should_receive": round(should_receive, 2),
        "current_payment": round(current_payment, 2),
        "balance_applied": 0,
        "current_debt": round(current_debt, 2)
    }

    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        for product_id in {item['product_id'] for item in order_goods}:
            if conn.execute('SELECT id FROM products WHERE id = ?', (product_id,)).fetchone() is None:
                return jsonify({"success": False, "message": f"商品ID {product_id} 不存在"}), 400

        customer_name, customer_receivable, settlement_account = _order_contact_and_account(
            conn, customer_id, store_id, req_data.get('settlementAccount')
        )
        order_number = claim_document_number(conn, "ZG", order_date, req_data.get('orderNumber'))
        new_order.update(
            order_client=customer_name, customer_receivable=customer_receivable,
            settlement_account=settlement_account, order_number=order_number,
        )
        new_id = save_order(conn, new_order)
        new_order['id'] = new_id

        for item in order_goods:
            delta = -max(item['quantity'], 0)
            conn.execute(
                """
                INSERT INTO inventory (product_id, stock, min_stock, max_stock, updated_at)
                VALUES (?, ?, 0, 0, ?)
                ON CONFLICT(product_id) DO UPDATE SET
                    stock = COALESCE(inventory.stock, 0) + excluded.stock,
                    updated_at = excluded.updated_at
                WHERE excluded.stock < 0
                """,
                (item['product_id'], delta, now.strftime('%Y-%m-%d %H:%M:%S')),
            )

    broadcast_order_event('created', order=new_order)
    return jsonify({
        "success": True,
        "message": "订单保存成功",
        "orderId": new_id,
        "orderNumber": order_number,
        "data": new_order
    })

@orders_bp.route('/<int:order_id>', methods=['PUT'])
@require_login
def update_order_status(order_id):
    """更新订单 - 支持状态更新和完整编辑"""
    req_data = request.json

    # 判断是完整编辑（新格式）还是状态更新
    is_full_edit = 'items' in req_data and 'customerId' in req_data

    if is_full_edit:
        if not admin_permission_granted(
            ADMIN_SALES_ORDER_PERMISSIONS["edit"]
        ):
            return jsonify({
                "success": False,
                "message": "当前账号没有编辑销售订单的权限",
                "permission": ADMIN_SALES_ORDER_PERMISSIONS["edit"],
            }), 403
        # 完整订单编辑
        return update_full_order(order_id, req_data)
    else:
        if 'audit_state' in req_data and 'status' not in req_data:
            admin_permission_code = (
                ADMIN_SALES_ORDER_PERMISSIONS["audit"]
                if bool(req_data.get('audit_state'))
                else ADMIN_SALES_ORDER_PERMISSIONS["reverse_audit"]
            )
            permission_codes = (
                'touch.shipment.audit',
                admin_permission_code,
            )
        elif req_data.get('status') == 'completed':
            permission_codes = (
                'touch.order.complete',
                ADMIN_SALES_ORDER_PERMISSIONS["complete"],
            )
        elif req_data.get('status') == 'pending':
            permission_codes = (
                'touch.order.reopen',
                ADMIN_SALES_ORDER_PERMISSIONS["reopen"],
            )
        else:
            permission_codes = ('touch.shipment.audit',)
        if not (
            permission_granted(permission_codes[0])
            or (
                len(permission_codes) > 1
                and admin_permission_granted(permission_codes[1])
            )
        ):
            return jsonify(
                {
                    "success": False,
                    "message": "当前账号没有执行此订单操作的权限",
                    "permissions": list(permission_codes),
                }
            ), 403
        # 状态更新（原有逻辑）
        return update_order_status_only(order_id, req_data)


def update_order_audit_state(order_id, audited):
    """审核销售订单时同步客户储值、应收欠款和客户账户流水。"""
    operator_account = current_identity()
    now = datetime.now().isoformat(timespec='seconds')
    account_result = None

    with orders_lock:
        with get_db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            operator = operator_account
            order = conn.execute(
                '''
                SELECT id, status, audit_state, order_number, order_goods,
                       customer_id, subtotal_amount, total_amount,
                       discount_amount, other_fees, should_receive,
                       current_payment, current_debt, store_id,
                       settlement_account
                FROM orders
                WHERE id = ?
                ''',
                (order_id,)
            ).fetchone()

            if not order:
                return jsonify({"success": False, "message": "订单不存在"}), 404

            try:
                order_goods = json.loads(order['order_goods'] or '[]')
            except (TypeError, ValueError, json.JSONDecodeError):
                order_goods = []

            if not str(order['order_number'] or '').strip() or not order_goods:
                return jsonify({
                    "success": False,
                    "message": "旧结构订单不支持销售单审核"
                }), 409
            if order['status'] != 'shipped':
                return jsonify({
                    "success": False,
                    "message": "只有已发货销售订单可以审核或反审核"
                }), 409

            if audited:
                if order['audit_state'] == 1:
                    return jsonify({
                        "success": False,
                        "message": "订单已经审核，请勿重复操作"
                    }), 409
                if not order['customer_id']:
                    return jsonify({
                        "success": False,
                        "message": "订单未关联客户，不能审核入账"
                    }), 409

                customer = conn.execute(
                    '''
                    SELECT id, customer_name, balance, receivable
                    FROM customers
                    WHERE id = ?
                    ''',
                    (order['customer_id'],)
                ).fetchone()
                if not customer:
                    return jsonify({
                        "success": False,
                        "message": "订单关联的客户不存在，不能审核入账"
                    }), 409

                active_transaction = conn.execute(
                    '''
                    SELECT id
                    FROM customer_account_transactions
                    WHERE order_id = ?
                      AND transaction_type = 'order_audit'
                      AND status = 'active'
                    ''',
                    (order_id,)
                ).fetchone()
                if active_transaction:
                    return jsonify({
                        "success": False,
                        "message": "订单已有有效应收流水，请勿重复审核"
                    }), 409

                should_receive = money(order['should_receive'])
                current_payment = money(order['current_payment'])
                order_receivable = max(
                    Decimal('0.00'),
                    should_receive - current_payment
                )
                balance_before = money(customer['balance'])
                receivable_before = money(customer['receivable'])
                stored_balance_applied = min(
                    max(balance_before, Decimal('0.00')),
                    order_receivable
                )
                receivable_increase = order_receivable
                debt_recovered = stored_balance_applied
                receivable_change = receivable_increase - debt_recovered
                balance_after = balance_before - stored_balance_applied
                receivable_after = receivable_before + receivable_change

                base_amount = money(order['total_amount'])
                if base_amount <= 0:
                    base_amount = money(order['subtotal_amount'])
                discounted_goods_amount = money(order['discount_amount'])
                discount_amount = max(
                    Decimal('0.00'),
                    base_amount - discounted_goods_amount
                )

                conn.execute(
                    '''
                    UPDATE customers
                    SET balance = ?, receivable = ?, updated_at = ?
                    WHERE id = ?
                    ''',
                    (
                        float(balance_after),
                        float(receivable_after),
                        now,
                        customer['id'],
                    )
                )
                cursor = conn.execute(
                    '''
                    INSERT INTO customer_account_transactions (
                        customer_id, order_id, order_number, transaction_type,
                        order_receivable, stored_balance_applied,
                        receivable_increase, debt_recovered, discount_amount,
                        balance_change, receivable_change,
                        balance_after, receivable_after,
                        status, operator, created_at
                    )
                    VALUES (?, ?, ?, 'order_audit', ?, ?, ?, ?, ?, ?, ?, ?, ?,
                            'active', ?, ?)
                    ''',
                    (
                        customer['id'],
                        order_id,
                        order['order_number'],
                        float(order_receivable),
                        float(stored_balance_applied),
                        float(receivable_increase),
                        float(debt_recovered),
                        float(discount_amount),
                        float(-stored_balance_applied),
                        float(receivable_change),
                        float(balance_after),
                        float(receivable_after),
                        operator,
                        now,
                    )
                )
                adjust_bank_account_balance(
                    conn,
                    order['store_id'],
                    order['settlement_account'],
                    current_payment,
                )
                conn.execute(
                    '''
                    UPDATE orders
                    SET audit_state = 1,
                        audit_by = ?,
                        audit_date = ?,
                        balance_applied = ?,
                        current_debt = ?,
                        customer_receivable = ?
                    WHERE id = ?
                    ''',
                    (
                        operator,
                        now,
                        float(stored_balance_applied),
                        float(receivable_change),
                        float(receivable_after),
                        order_id,
                    )
                )
                account_result = {
                    'transactionId': cursor.lastrowid,
                    'customerId': customer['id'],
                    'customerName': customer['customer_name'],
                    'storedBalanceApplied': float(stored_balance_applied),
                    'receivableIncrease': float(receivable_increase),
                    'debtRecovered': float(debt_recovered),
                    'receivableChange': float(receivable_change),
                    'balanceAfter': float(balance_after),
                    'receivableAfter': float(receivable_after),
                }
            else:
                if order['audit_state'] != 1:
                    return jsonify({
                        "success": False,
                        "message": "订单尚未审核"
                    }), 409

                transaction = conn.execute(
                    '''
                    SELECT *
                    FROM customer_account_transactions
                    WHERE order_id = ?
                      AND transaction_type = 'order_audit'
                      AND status = 'active'
                    ORDER BY id DESC
                    LIMIT 1
                    ''',
                    (order_id,)
                ).fetchone()

                if transaction:
                    customer = conn.execute(
                        '''
                        SELECT id, customer_name, balance, receivable
                        FROM customers
                        WHERE id = ?
                        ''',
                        (transaction['customer_id'],)
                    ).fetchone()
                    if not customer:
                        return jsonify({
                            "success": False,
                            "message": "原审核流水关联的客户不存在，无法反审核"
                        }), 409

                    stored_balance_applied = money(
                        transaction['stored_balance_applied']
                    )
                    receivable_change = money(
                        transaction['receivable_change']
                    )
                    balance_before = money(customer['balance'])
                    receivable_before = money(customer['receivable'])
                    if receivable_before < receivable_change:
                        return jsonify({
                            "success": False,
                            "message": "本单欠款已被后续收款核销，不能直接反审核"
                        }), 409

                    balance_after = balance_before + stored_balance_applied
                    receivable_after = receivable_before - receivable_change
                    adjust_bank_account_balance(
                        conn,
                        order['store_id'],
                        order['settlement_account'],
                        -money(order['current_payment']),
                    )
                    conn.execute(
                        '''
                        UPDATE customers
                        SET balance = ?, receivable = ?, updated_at = ?
                        WHERE id = ?
                        ''',
                        (
                            float(balance_after),
                            float(receivable_after),
                            now,
                            customer['id'],
                        )
                    )
                    conn.execute(
                        '''
                        UPDATE customer_account_transactions
                        SET status = 'reversed', reversed_at = ?
                        WHERE id = ?
                        ''',
                        (now, transaction['id'])
                    )
                    reverse_cursor = conn.execute(
                        '''
                        INSERT INTO customer_account_transactions (
                            customer_id, order_id, order_number,
                            transaction_type, source_transaction_id,
                            order_receivable, balance_change,
                            receivable_change, balance_after,
                            receivable_after, status, operator, created_at
                        )
                        VALUES (?, ?, ?, 'order_reverse', ?, ?, ?, ?, ?, ?,
                                'active', ?, ?)
                        ''',
                        (
                            customer['id'],
                            order_id,
                            order['order_number'],
                            transaction['id'],
                            transaction['order_receivable'],
                            float(stored_balance_applied),
                            float(-receivable_change),
                            float(balance_after),
                            float(receivable_after),
                            operator,
                            now,
                        )
                    )
                    conn.execute(
                        '''
                        UPDATE orders
                        SET audit_state = 0,
                            audit_by = NULL,
                            audit_date = NULL,
                            balance_applied = 0,
                            current_debt = ?,
                            customer_receivable = ?
                        WHERE id = ?
                        ''',
                        (
                            transaction['order_receivable'],
                            float(receivable_after),
                            order_id,
                        )
                    )
                    account_result = {
                        'transactionId': reverse_cursor.lastrowid,
                        'customerId': customer['id'],
                        'customerName': customer['customer_name'],
                        'storedBalanceRestored': float(stored_balance_applied),
                        'receivableDecrease': float(receivable_change),
                        'balanceAfter': float(balance_after),
                        'receivableAfter': float(receivable_after),
                    }
                else:
                    # 兼容功能上线前已经审核、但没有账户流水的历史订单。
                    conn.execute(
                        '''
                        UPDATE orders
                        SET audit_state = 0,
                            audit_by = NULL,
                            audit_date = NULL,
                            balance_applied = 0
                        WHERE id = ?
                        ''',
                        (order_id,)
                    )
                    account_result = {
                        'legacyOrder': True,
                        'message': '历史订单无账户流水，仅撤销审核状态',
                    }

            if audited:
                complete_audit_notifications(conn, "sales_order", order_id)
            else:
                create_audit_notifications(
                    conn,
                    "sales_order",
                    order_id,
                    order["order_number"],
                    f"销售订单 {order['order_number']} 已反审核，请重新审核。",
                    event_version=f"reverse:{now}",
                )

    updated_order = next(
        (
            item for item in read_orders().get('orders', [])
            if item.get('id') == order_id
        ),
        None
    )
    if updated_order:
        broadcast_order_event('updated', order=updated_order)

    return jsonify({
        "success": True,
        "message": "审核成功，客户应收已更新" if audited
        else "反审核成功，客户应收已撤销",
        "data": updated_order,
        "account": account_result,
    })


def update_order_status_only(order_id, req_data):
    """仅更新订单状态"""
    if 'audit_state' in req_data and 'status' not in req_data:
        return update_order_audit_state(
            order_id,
            bool(req_data.get('audit_state'))
        )

    ns = req_data.get('status')
    if 'status' in req_data and ns not in {'pending', 'completed', 'shipped'}:
        return jsonify({
            "success": False,
            "message": "不支持的订单状态"
        }), 400

    orders_data = read_orders()
    orders_list = orders_data.get('orders', [])
    changed_order = None
    for x in orders_list:
        if x['id'] == order_id:
            is_account_order = (
                bool(str(x.get('order_number') or '').strip())
                and isinstance(x.get('order_goods'), list)
                and len(x.get('order_goods')) > 0
            )
            if (
                is_account_order
                and 'status' in req_data
                and bool(req_data.get('audit_state'))
            ):
                return jsonify({
                    "success": False,
                    "message": "销售订单审核请单独提交审核操作"
                }), 400

            # 如果只是更新物流单号和运费，不改变状态
            if 'logistics_no' in req_data and 'status' not in req_data:
                x['logistics_no'] = req_data.get('logistics_no')
                if 'shipping_method' in req_data:
                    x['shipping_method'] = req_data.get('shipping_method')
                if 'shipping_custom' in req_data:
                    x['shipping_custom'] = req_data.get('shipping_custom', '')
                if 'freight_costs' in req_data:
                    x['freight_costs'] = req_data.get('freight_costs', [])
                changed_order = dict(x)
                break

            # 正常的状态更新流程
            if x.get('audit_state') == 1:
                return jsonify({
                    "success": False,
                    "message": "已过账单据请先反审核，再修改订单状态"
                }), 409
            x['status'] = ns

            if ns == 'completed':
                x['completed_date'] = datetime.now().strftime('%Y-%m-%d %H:%M')
                x['completed_by'] = current_identity()
                x['shipped_date'] = ""
                x['shipping_method'] = ""
                x['shipping_custom'] = ""
                x['logistics_no'] = ""
                x['audit_state'] = 0

            elif ns == 'shipped':
                if 'shipping_method' in req_data:
                    x['shipping_method'] = req_data.get('shipping_method')
                if 'shipping_custom' in req_data:
                    x['shipping_custom'] = req_data.get('shipping_custom', '')
                if 'audit_state' in req_data:
                    x['audit_state'] = req_data.get('audit_state', 0)
                    # 🎯 核心修复：在审核操作时，必须接住前端传来的物流单号并更新进数据库！
                    if 'logistics_no' in req_data:
                        x['logistics_no'] = req_data.get('logistics_no')
                    # 保存运费数据
                    if 'freight_costs' in req_data:
                        x['freight_costs'] = req_data.get('freight_costs', [])
                else:
                    x['shipping_method'] = req_data.get('shipping_method', 4)
                    x['shipping_custom'] = req_data.get('shipping_custom', '')
                    x['logistics_no'] = req_data.get('logistics_no', '暂未录入单号')
                    x['shipped_date'] = req_data.get('shipped_date', datetime.now().strftime('%Y-%m-%d %H:%M'))
                    x['completed_date'] = x['shipped_date']
                    x['audit_state'] = 0
                    # 保存运费数据
                    if 'freight_costs' in req_data:
                        x['freight_costs'] = req_data.get('freight_costs', [])

            elif ns == 'pending':
                x['completed_date'] = ""
                x['completed_by'] = ""
                x['shipped_date'] = ""
                x['logistics_no'] = ""
                x['shipping_method'] = ""
                x['shipping_custom'] = ""
                x['audit_state'] = 0
            changed_order = dict(x)
            break

    if changed_order is None:
        return jsonify({"success": False, "message": "订单不存在"}), 404

    with get_db() as conn:
        cursor = conn.execute(
            """
            UPDATE orders
            SET status = ?,
                completed_date = ?,
                completed_by = ?,
                shipped_date = ?,
                shipping_method = ?,
                shipping_custom = ?,
                logistics_no = ?,
                audit_state = ?,
                freight_costs = ?
            WHERE id = ?
            """,
            (
                changed_order.get('status', 'pending'),
                changed_order.get('completed_date') or '',
                changed_order.get('completed_by') or '',
                changed_order.get('shipped_date') or '',
                changed_order.get('shipping_method')
                if changed_order.get('shipping_method') is not None
                else '',
                changed_order.get('shipping_custom') or '',
                changed_order.get('logistics_no') or '',
                changed_order.get('audit_state', 0),
                json.dumps(
                    changed_order.get('freight_costs', []),
                    ensure_ascii=False
                ),
                order_id,
            ),
        )
        if cursor.rowcount != 1:
            return jsonify({"success": False, "message": "订单不存在"}), 404
        if 'status' in req_data and changed_order.get('status') == 'shipped':
            document_no = changed_order.get('order_number') or str(order_id)
            create_audit_notifications(
                conn,
                "sales_order",
                order_id,
                document_no,
                f"销售订单 {document_no} 已发货，请及时审核。",
            )
        elif 'status' in req_data:
            complete_audit_notifications(conn, "sales_order", order_id)

    broadcast_order_event('updated', order=changed_order)
    return jsonify({"success": True, "data": changed_order})

def update_full_order(order_id, req_data):
    """完整更新订单（编辑模式）"""
    with orders_lock, get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
        if row is None:
            return jsonify({"success": False, "message": "订单不存在"}), 404

        old_order = serialize_order(row)
        if old_order.get('audit_state') == 1:
            return jsonify({"success": False, "message": "已过账单据不可修改，请先反审核"}), 409

        customer_id = req_data.get('customerId')
        store_id = req_data.get('storeId')
        customer_name, customer_receivable, settlement_account = _order_contact_and_account(
            conn, customer_id, store_id, req_data.get('settlementAccount')
        )

        # 处理商品明细
        items = req_data.get('items', [])
        tax_enabled = bool(req_data.get('taxEnabled', False))
        order_goods = []
        goods_name_parts = []
        total_quantity = 0

        for item in items:
            # 只校验商品ID，数量和件数允许为空
            if not item.get('productId'):
                continue

            order_goods.append({
                "product_id": item.get('productId'),
                "goods_name": item.get('goodsName', ''),
                "spec": item.get('spec', ''),
                "unit": item.get('unit', ''),
                "warehouse_id": item.get('warehouseId'),
                "packages": item.get('packages', 0),
                "quantity": item.get('quantity', 0),
                "price": item.get('price', 0),
                "tax_rate": item.get('taxRate', 0) if tax_enabled else 0,
                "tax_included_price": item.get('taxIncludedPrice', 0) if tax_enabled else 0,
                "amount": item.get('amount', 0),
                "total_amount": item.get('totalAmount', 0) if tax_enabled else 0,
                "remark": item.get('remark', '')
            })

            goods_name_parts.append(f"{item.get('goodsName', '')} {item.get('spec', '')} x{item.get('quantity', 0)}")
            total_quantity += item.get('quantity', 0)

        # 使用前端传递的总件数（用户手动修改后的值），如果没有则累加计算
        total_packages = req_data.get('totalPackages')
        if total_packages is None:
            total_packages = sum(item.get('packages', 0) for item in items)

        if not order_goods:
            return jsonify({"success": False, "message": "至少需要添加一条商品明细"}), 400

        # 计算财务字段
        subtotal_amount = sum(item['amount'] for item in order_goods)
        tax_amount = (
            sum(item['total_amount'] - item['amount'] for item in order_goods)
            if tax_enabled else 0
        )
        total_amount = sum(item['total_amount'] for item in order_goods) if tax_enabled else 0
        default_receivable = total_amount if tax_enabled else subtotal_amount
        discount_amount = req_data.get('discountAmount', default_receivable)
        other_fees = req_data.get('otherFees', 0)
        should_receive = discount_amount + other_fees
        current_payment = req_data.get('currentPayment', 0)
        current_debt = should_receive - current_payment

        # 拼接旧格式字段
        goods_name = '、'.join(goods_name_parts)
        goods_weight = f"{total_quantity}{order_goods[0]['unit']}" if order_goods else ""
        goods_quantity = f"{total_packages}件"

        original_date, _, original_time = (old_order.get('date') or '').partition(' ')
        order_date = req_data.get('orderDate', original_date)
        order_time = original_time or business_now().strftime('%H:%M')
        order_number = old_order.get('order_number') or ''
        try:
            requested_number = entered_number(req_data.get('orderNumber', order_number))
            if requested_number.upper() != order_number.strip().upper():
                order_number = claim_document_number(
                    conn, "ZG", numbering_date(order_date), requested_number, allow_custom=True,
                )
        except DocumentNumberError as error:
            return jsonify(error.payload), error.status

        updated_order = {
            # 保留原有字段
            "id": order_id,
            "title": old_order.get('title', ''),
            "status": old_order.get('status', 'completed'),
            "type": 1,
            "date": f"{order_date} {order_time}",
            "completed_date": old_order.get('completed_date', ''),
            "completed_by": old_order.get('completed_by', ''),
            "shipped_date": old_order.get('shipped_date', ''),
            "shipping_method": old_order.get('shipping_method', 0),
            "shipping_custom": old_order.get('shipping_custom', ''),
            "logistics_no": old_order.get('logistics_no', '无单号记录'),
            "audit_state": old_order.get('audit_state', 0),
            "store_id": store_id,

            # 更新旧字段
            "order_client": customer_name,
            "receiver_name": req_data.get('contactPerson', ''),
            "receiver_phone": req_data.get('contactPhone', ''),
            "receiver_address": req_data.get('contactAddress', ''),
            "goods_name": goods_name,
            "goods_weight": goods_weight,
            "goods_quantity": goods_quantity,
            "goods_packaging": req_data.get('goodsPackaging')
                or req_data.get('goods_packaging')
                or DEFAULT_GOODS_PACKAGING,
            "logistics_service": normalize_logistics_service(
                req_data.get('logisticsService')
                or req_data.get('logistics_service')
                or old_order.get('logistics_service')
            ),
            "remark": req_data.get('orderRemark', ''),

            # 更新新字段
            "customer_id": customer_id,
            "warehouse_id": req_data.get('warehouseId'),
            "order_number": order_number,
            "contact_person": req_data.get('contactPerson', ''),
            "contact_phone": req_data.get('contactPhone', ''),
            "contact_address": req_data.get('contactAddress', ''),
            "project_name": req_data.get('projectName', ''),
            "sales_person": req_data.get('salesPerson', ''),
            "creator": old_order.get('creator', ''),
            "settlement_account": settlement_account,
            "total_packages": total_packages,  # 🎯 核心修复：保存用户手动修改的总件数

            # 更新商品明细
            "order_goods": order_goods,

            # 更新财务字段
            "subtotal_amount": round(subtotal_amount, 2),
            "tax_amount": round(tax_amount, 2),
            "total_amount": round(total_amount, 2),
            "discount_amount": round(discount_amount, 2),
            "other_fees": round(other_fees, 2),
            "should_receive": round(should_receive, 2),
            "current_payment": round(current_payment, 2),
            "balance_applied": old_order.get('balance_applied', 0),
            "current_debt": round(current_debt, 2),
            "customer_receivable": customer_receivable,

            # 保留回单图片
            "receipt_img_url": old_order.get('receipt_img_url', ''),
            "freight_costs": old_order.get('freight_costs', [])
        }

        save_order(conn, updated_order)

    broadcast_order_event('updated', order=updated_order)
    return jsonify({
        "success": True,
        "message": "订单更新成功",
        "data": updated_order
    })


@orders_bp.route('/<int:order_id>', methods=['DELETE'])
@require_login
def delete_order(order_id):
    """删除订单，并恢复该订单占用的库存。"""
    if not (
        permission_granted('touch.order.delete')
        or admin_permission_granted(
            ADMIN_SALES_ORDER_PERMISSIONS["delete"]
        )
    ):
        return jsonify({
            "success": False,
            "message": "当前账号没有删除销售订单的权限",
            "permissions": [
                "touch.order.delete",
                ADMIN_SALES_ORDER_PERMISSIONS["delete"],
            ],
        }), 403

    if not 0 < order_id < 2**63:
        return jsonify({"success": False, "message": "找不到订单"}), 404

    with orders_lock, get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        target_row = conn.execute(
            'SELECT type, store_id, audit_state, order_number, order_goods FROM orders WHERE id = ?',
            (order_id,)
        ).fetchone()
        if target_row is None or not can_access_scope(
            get_current_user(), 'store', order_store_id(dict(target_row))
        ):
            return jsonify({"success": False, "message": "找不到订单或无权访问"}), 404

        try:
            order_goods = json.loads(target_row['order_goods'] or '[]')
        except (TypeError, ValueError):
            order_goods = []
        if not isinstance(order_goods, list):
            order_goods = []
        if str(target_row['order_number'] or '').strip() and order_goods and target_row['audit_state'] == 1:
            return jsonify({"success": False, "message": "已过账单据不可删除，请先反审核"}), 409

        complete_audit_notifications(conn, "sales_order", order_id)
        conn.execute('DELETE FROM orders WHERE id = ?', (order_id,))

        # Restore the stock reserved when the sales order was created.
        for item in order_goods:
            if not isinstance(item, dict):
                continue
            product_id = item.get('product_id', item.get('productId'))
            try:
                quantity = float(item.get('quantity', 0) or 0)
                product_id = int(product_id)
            except (TypeError, ValueError):
                continue
            if quantity == 0:
                continue

            conn.execute(
                '''
                INSERT INTO inventory (
                    product_id, stock, min_stock, max_stock, updated_at
                )
                VALUES (?, ?, 0, 0, CURRENT_TIMESTAMP)
                ON CONFLICT(product_id) DO UPDATE SET
                    stock = COALESCE(inventory.stock, 0) + excluded.stock,
                    updated_at = CURRENT_TIMESTAMP
                ''',
                (product_id, quantity),
            )

    broadcast_order_event('deleted', order_id=order_id)
    return jsonify({"success": True, "message": "删除成功"})

@orders_bp.route('/<int:order_id>/edit', methods=['PUT'])
@require_admin_permission(ADMIN_SALES_ORDER_PERMISSIONS["edit"])
def edit_order_content(order_id):
    """编辑订单内容"""
    req_data = request.json
    with orders_lock, get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
        if row is None:
            return jsonify({"success": True})
        changed_order = serialize_order(row)
        for field in (
            'title', 'date', 'order_client', 'receiver_name', 'receiver_phone',
            'receiver_address', 'goods_name', 'goods_weight', 'goods_quantity',
            'goods_packaging', 'logistics_service', 'remark',
        ):
            changed_order[field] = req_data.get(field, '')
        changed_order['type'] = changed_order['store_id'] = req_data.get('type', 1)
        save_order(conn, changed_order)
    broadcast_order_event('updated', order=changed_order)
    return jsonify({"success": True})

def _find_receipt_order(order_id):
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT id, type, store_id, receipt_img_url, order_client, receiver_name
            FROM orders WHERE id = ?
            """,
            (order_id,),
        ).fetchone()
    if row is None or not can_access_scope(get_current_user(), 'store', order_store_id(dict(row))):
        return None
    return row


def _save_receipt_url(order, image_url):
    with orders_lock:
        with get_db() as conn:
            updated = conn.execute(
                """
                UPDATE orders SET receipt_img_url = ?
                WHERE id = ? AND receipt_img_url IS ? AND store_id IS ? AND type IS ?
                """,
                (image_url, order['id'], order['receipt_img_url'], order['store_id'], order['type']),
            )
            if updated.rowcount != 1:
                return False
            saved = conn.execute('SELECT * FROM orders WHERE id = ?', (order['id'],)).fetchone()
            event_order = serialize_order(saved)

        broadcast_order_event('updated', order=event_order)
        return True


@orders_bp.route('/<int:order_id>/upload_receipt', methods=['POST'])
@require_permission('touch.receipt.upload')
def upload_receipt(order_id):
    """保存原图并更新当前订单的回单地址。"""
    file = request.files.get('receipt_image')
    if not file:
        return jsonify({'success': False, 'message': '没有找到图片文件'}), 400

    order = _find_receipt_order(order_id)
    if order is None:
        return jsonify({'success': False, 'message': '找不到该订单信息'}), 404

    client_name = sanitize_filename(order['order_client'])
    receiver_name = sanitize_filename(order['receiver_name'])
    try:
        image_url = replace_receipt_image(
            file, f"{client_name}订单_{receiver_name}", order['receipt_img_url'],
            lambda url: _save_receipt_url(order, url),
        )
    except OSError:
        return jsonify({'success': False, 'message': '无法保存回单图片'}), 500
    if not image_url:
        return jsonify({'success': False, 'message': '订单或回单已发生变化，请刷新后重试'}), 409

    return jsonify({
        'success': True,
        'message': '回单上传成功',
        'image_url': image_url,
    })


@orders_bp.route('/<int:order_id>/receipt', methods=['DELETE'])
@require_permission('touch.receipt.delete')
def delete_order_receipt(order_id):
    order = _find_receipt_order(order_id)
    if order is None:
        return jsonify({'success': False, 'message': '找不到该订单'}), 404
    if not _save_receipt_url(order, ''):
        return jsonify({'success': False, 'message': '订单或回单已发生变化，请刷新后重试'}), 409

    remove_receipt_image(order['receipt_img_url'])
    return jsonify({'success': True, 'message': '回单图片已彻底删除'})


# ==========================================
# 运营商标签接口
# ==========================================

@orders_bp.route('/carrier_tags', methods=['GET'], endpoint='get_carrier_tags')
def get_carrier_tags():
    """获取运营商标签"""
    tags = read_carrier_tags()
    return jsonify(tags)

@orders_bp.route('/carrier_tags', methods=['POST'], endpoint='add_carrier_tag')
def add_carrier_tag():
    """添加运营商标签"""
    data = request.json or {}
    new_tag = (data.get('tag') or '').strip()
    if not new_tag:
        return jsonify({'success': False, 'message': '标签不能为空'}), 400

    tags = read_carrier_tags()
    if new_tag not in tags:
        tags.insert(0, new_tag)  # 最新输入的排在前面
        write_carrier_tags(tags[:20])  # 永远只保留最常用的前20个，防止词库爆炸

    return jsonify({'success': True, 'tags': tags})
