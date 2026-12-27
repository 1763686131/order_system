"""
订单管理 API 路由
"""
from collections import Counter
from functools import wraps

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
from utils.sales_stock import (
    LEGACY_REVIEW_MESSAGE, SalesStockError, check_location_scope, grouped_items, match_quantities,
    order_quantity, order_reservations, positive_id, reserve_order, reverse_shipment, ship_order,
    shipment_movements, shipped_quantities, stock_revision, stock_state, validate_variant,
)
from utils.store_visibility import ORDER_STORE_ID_SQL, active_stores_only, store_is_visible, store_visibility_sql
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from hashlib import sha256
import json
import threading
from queue import Queue, Empty

orders_bp = Blueprint('orders', __name__, url_prefix='/api/orders')


def require_order_read(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not get_current_user():
            return jsonify(success=False, message='请先登录'), 401
        admin_reads = (
            'admin.route.sales.orders', 'admin.route.sales.logistics',
            'admin.route.finance.receivables', 'admin.route.inventory.stock_out',
            'admin.sales.order.create', 'admin.sales.order.edit', 'admin.sales.order.print',
        )
        if not permission_granted('touch.order.read') and not any(admin_permission_granted(code) for code in admin_reads):
            return jsonify(success=False, message='没有读取订单的权限'), 403
        return view(*args, **kwargs)
    return wrapped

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
@require_order_read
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


def _saved_goods(order_goods):
    try:
        items = json.loads(order_goods or '[]')
    except (TypeError, ValueError):
        return []
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _order_product_ids(order_goods):
    """Return distinct product IDs from saved sales order lines."""
    product_ids = set()
    for item in _saved_goods(order_goods):
        try:
            product_id = int(str(item.get('product_id') or item.get('productId') or ''))
        except ValueError:
            continue
        if 0 < product_id < 2**63:
            product_ids.add(product_id)
    return product_ids


def _order_variant_ids(order_goods):
    """Count an attribute once per document, just like product usage."""
    pairs = set()
    for item in _saved_goods(order_goods):
        try:
            product_id = int(str(item.get('product_id') or item.get('productId') or ''))
            variant_id = int(str(item.get('variant_id') or item.get('variantId') or ''))
        except (TypeError, ValueError):
            continue
        if 0 < product_id < 2**63 and 0 < variant_id < 2**63:
            pairs.add((product_id, variant_id))
    return pairs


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
    variant_usage = Counter()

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
            variant_usage.update(_order_variant_ids(row['order_goods']))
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

    variants_by_product = {}
    for (product_id, variant_id), count in variant_usage.items():
        variants_by_product.setdefault(str(product_id), {})[str(variant_id)] = count
    return jsonify({
        'contacts': list(contacts.values()),
        'logisticsServices': list(services),
        'packagingOptions': list(packaging),
        'productUsage': dict(product_usage),
        'variantUsage': variants_by_product,
    })


@orders_bp.route('/history-price', methods=['GET'])
@require_order_read
def get_history_price():
    """获取客户购买指定商品的最近一次成交单价。"""
    customer_id = request.args.get('customerId', type=int)
    product_id = request.args.get('productId', type=int)
    variant_id = request.args.get('variantId', default=0, type=int)
    if customer_id is None or product_id is None:
        return jsonify({
            'success': False,
            'message': 'customerId 和 productId 为必填参数'
        }), 400

    if variant_id is None or variant_id < 0:
        return jsonify(success=False, message='商品规格无效'), 400

    with get_db() as conn:
        customer = conn.execute('SELECT store_id FROM customers WHERE id = ?', (customer_id,)).fetchone()
        if customer and not can_access_scope(get_current_user(), 'store', customer['store_id']):
            return jsonify(success=False, message='无权读取该客户的历史价格'), 403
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

    unassigned_variant_price = None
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
            try:
                item_variant_id = int(item.get('variant_id', item.get('variantId')) or 0)
            except (TypeError, ValueError):
                continue
            if item_variant_id != variant_id:
                if variant_id > 0 and item_variant_id == 0 and unassigned_variant_price is None:
                    raw_price = item.get('price')
                    try:
                        fallback_price = Decimal(str(raw_price))
                    except (InvalidOperation, TypeError, ValueError):
                        continue
                    if fallback_price.is_finite() and fallback_price >= 0:
                        unassigned_variant_price = (row, fallback_price)
                continue

            raw_price = item.get('price')
            try:
                price = Decimal(str(raw_price))
            except (InvalidOperation, TypeError, ValueError):
                continue
            if not price.is_finite() or price < 0:
                continue

            return jsonify({
                'success': True,
                'price': float(price.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)),
                'orderNumber': row['order_number'] or '',
                'orderDate': row['date'] or '',
            })

    if unassigned_variant_price is not None:
        row, price = unassigned_variant_price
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
@require_order_read
def order_events():
    """通过 SSE 推送订单变化，避免前台每隔几秒重复查询整张订单表。"""
    subscriber = Queue()
    user = get_current_user()

    with order_event_subscribers_lock:
        order_event_subscribers.add(subscriber)

    def event_stream():
        # 发送连接确认，同时让浏览器知道断线后应在 3 秒后重连。
        yield 'retry: 3000\nevent: connected\ndata: {}\n\n'

        try:
            while True:
                try:
                    payload = subscriber.get(timeout=20)
                    order = payload.get('order')
                    if order and not can_access_scope(user, 'store', order_store_id(order)):
                        continue
                    if not order:
                        payload = {'action': payload.get('action'), 'orderId': payload.get('orderId')}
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
@require_order_read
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
            if 'items' in req_data:
                return create_new_format_order(req_data)
            return create_old_format_order(req_data)
    except DocumentNumberError as error:
        return jsonify(error.payload), error.status
    except SalesStockError as error:
        return _stock_error(error)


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
        "SELECT customer_name, receivable, store_id FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    if customer is None or customer['store_id'] not in (None, store_id):
        raise SalesStockError('客户不存在或与单据门店不匹配', 400)
    store = conn.execute("SELECT name FROM stores WHERE id = ?", (store_id,)).fetchone()
    if store is None:
        raise SalesStockError('门店不存在', 400)
    store_name = store['name']
    account = resolve_settlement_account(conn, store_id, settlement_account, f'{store_name}结算账户')
    return customer['customer_name'], customer['receivable'], account


def _stock_error(error):
    return jsonify(success=False, message=str(error), code=error.code), error.status


def _sales_goods(req_data):
    items = req_data.get('items')
    if not isinstance(items, list) or not items:
        raise SalesStockError('至少需要添加一条商品明细', 400)
    tax_enabled = bool(req_data.get('taxEnabled', False))
    goods = []
    for item in items:
        if not isinstance(item, dict):
            raise SalesStockError('商品明细无效', 400)
        raw_variant_id = item.get('variantId', item.get('variant_id', 0))
        try:
            variant_id = int(raw_variant_id or 0)
        except (TypeError, ValueError):
            raise SalesStockError('商品规格无效，请重新选择规格', 400)
        if variant_id < 0:
            raise SalesStockError('商品规格无效，请重新选择规格', 400)
        raw_conversion_rate = item.get('conversionRate', item.get('conversion_rate'))
        try:
            conversion_rate = float(raw_conversion_rate) if raw_conversion_rate not in (None, '') else None
        except (TypeError, ValueError):
            raise SalesStockError('单位换算比例无效，请重新选择商品规格', 400)
        if conversion_rate == 0:
            conversion_rate = None
        if conversion_rate is not None and (not 0 < conversion_rate < float('inf')):
            raise SalesStockError('单位换算比例无效，请重新选择商品规格', 400)
        goods.append({
            'product_id': positive_id(item.get('productId'), '商品'),
            'variant_id': variant_id,
            'variant_name': str(item.get('variantName', item.get('variant_name')) or '').strip(),
            'conversion_rate': conversion_rate,
            'goods_name': item.get('goodsName', ''),
            'spec': item.get('spec', ''),
            'unit': item.get('unit', ''),
            'warehouse_id': positive_id(item.get('warehouseId'), '商品仓库'),
            'packages': item.get('packages', 0),
            'quantity': order_quantity(item.get('quantity')),
            'price': item.get('price', 0),
            'tax_rate': item.get('taxRate', 0) if tax_enabled else 0,
            'tax_included_price': item.get('taxIncludedPrice', 0) if tax_enabled else 0,
            'amount': item.get('amount', 0),
            'total_amount': item.get('totalAmount', 0) if tax_enabled else 0,
            'remark': item.get('remark', ''),
        })
    return goods


def _sales_variant_names(conn, goods, previous_goods=None):
    """Save the selected attribute separately from the specification."""
    previous_quantities = Counter()
    previous_names = {}
    for item in previous_goods or []:
        if not isinstance(item, dict):
            continue
        try:
            location = (
                positive_id(item.get('product_id', item.get('productId')), '商品'),
                int(item.get('variant_id', item.get('variantId')) or 0),
                positive_id(item.get('warehouse_id', item.get('warehouseId')), '商品仓库'),
            )
            previous_quantities[location] += Decimal(str(order_quantity(item.get('quantity'))))
        except (TypeError, ValueError):
            continue
        name = str(item.get('variant_name', item.get('variantName')) or '').strip()
        if name:
            previous_names[location[:2]] = name
    quantities = Counter()
    for item in goods:
        location = item['product_id'], item['variant_id'], item['warehouse_id']
        quantities[location] += Decimal(str(item['quantity']))
    for item in goods:
        location = item['product_id'], item['variant_id'], item['warehouse_id']
        validate_variant(conn, item['product_id'], item['variant_id'],
                         allow_disabled=quantities[location] <= previous_quantities[location])
        item['variant_name'] = ''
        if not item['variant_id']:
            continue
        if location[:2] in previous_names:
            item['variant_name'] = previous_names[location[:2]]
            continue
        row = conn.execute('SELECT attribute_combinations FROM products WHERE id = ?',
                           (item['product_id'],)).fetchone()
        try:
            variants = json.loads(row['attribute_combinations'] or '[]') if row else []
        except (TypeError, ValueError):
            variants = []
        if not isinstance(variants, list):
            continue
        variant = next((value for value in variants if isinstance(value, dict)
                        and str(value.get('id')) == str(item['variant_id'])), None)
        if variant:
            item['variant_name'] = str(variant.get('name') or '').strip()


def _header_warehouse(conn, req_data, store_id, user):
    value = req_data.get('warehouseId')
    if value in (None, ''):
        return None
    warehouse_id = positive_id(value, '单据仓库')
    check_location_scope(user, [(None, store_id, warehouse_id)])
    row = conn.execute('SELECT store_id FROM warehouses WHERE id = ?', (warehouse_id,)).fetchone()
    if row is None or row['store_id'] != store_id:
        raise SalesStockError('单据仓库必须属于所选门店', 400)
    return warehouse_id


def _goods_description(goods):
    name = '、'.join(f'{item["goods_name"]} {item["spec"]} x{item["quantity"]:g}' for item in goods)
    quantity = sum(item['quantity'] for item in goods)
    return name, f'{quantity:g}{goods[0]["unit"]}'


def _create_request(req_data):
    key = req_data.get('idempotencyKey')
    if key is None:
        return None
    if not isinstance(key, str) or not 0 < len(key.strip()) <= 128:
        raise SalesStockError('提交凭据无效，请重新打开销售单', 400)
    payload = {name: value for name, value in req_data.items() if name != 'idempotencyKey'}
    fingerprint = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return get_current_user()['id'], key.strip(), fingerprint


def _replay_create(conn, create_request):
    actor_id, key, fingerprint = create_request
    row = conn.execute('''
        SELECT request_hash, order_id FROM sales_order_create_requests WHERE actor_id = ? AND request_key = ?
    ''', (actor_id, key)).fetchone()
    if row is None:
        return None
    if row['request_hash'] != fingerprint:
        raise SalesStockError('同一提交凭据已用于另一份订单，请重新提交')
    order_row = conn.execute('SELECT * FROM orders WHERE id = ?', (row['order_id'],)).fetchone()
    if order_row is None:
        raise SalesStockError('该次提交对应的订单已取消')
    order = serialize_order(order_row)
    user = get_current_user()
    if not can_access_scope(user, 'store', order_store_id(order)):
        raise SalesStockError('无权访问该订单', 403)
    state = stock_state(conn, order['id'])
    if state['shipped']:
        locations = shipped_quantities(shipment_movements(conn, order['id'], state['shipment_cycle']))
    else:
        locations = order_reservations(conn, order['id'])
    check_location_scope(user, locations)
    order['stock_state'] = 'shipped' if state['shipped'] else 'reserved'
    order['stock_revision'] = stock_revision(state)
    return order


def _created_order_response(order):
    return jsonify(success=True, message='订单保存成功', orderId=order['id'],
                   orderNumber=order['order_number'], data=order)


def create_new_format_order(req_data):
    """创建新格式订单 - 新旧字段并存"""
    now = business_now()
    order_date = numbering_date(req_data.get('orderDate'), now.date().isoformat())
    customer_id = positive_id(req_data.get('customerId'), '客户')
    store_id = positive_id(req_data.get('storeId'), '门店')
    create_request = _create_request(req_data)

    # 处理商品明细
    tax_enabled = bool(req_data.get('taxEnabled', False))
    order_goods = _sales_goods(req_data)

    # 使用前端传递的总件数（用户手动修改后的值），如果没有则累加计算
    total_packages = req_data.get('totalPackages')
    if total_packages is None:
        total_packages = sum(item['packages'] for item in order_goods)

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
    goods_name, goods_weight = _goods_description(order_goods)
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
        if create_request:
            existing_order = _replay_create(conn, create_request)
            if existing_order:
                return _created_order_response(existing_order)
        _sales_variant_names(conn, order_goods)
        quantities = grouped_items(order_goods, store_id, conn=conn)
        user = get_current_user()
        check_location_scope(user, quantities)
        customer_name, customer_receivable, settlement_account = _order_contact_and_account(
            conn, customer_id, store_id, req_data.get('settlementAccount')
        )
        order_number = claim_document_number(conn, "ZG", order_date, req_data.get('orderNumber'))
        new_order.update(
            order_client=customer_name, customer_receivable=customer_receivable,
            settlement_account=settlement_account, order_number=order_number,
            warehouse_id=_header_warehouse(conn, req_data, store_id, user),
        )
        new_id = save_order(conn, new_order)
        reserve_order(conn, new_id, quantities, user)
        new_order.update(id=new_id, stock_state='reserved', stock_revision=0)
        if create_request:
            conn.execute('''
                INSERT INTO sales_order_create_requests (actor_id, request_key, request_hash, order_id)
                VALUES (?, ?, ?, ?)
            ''', (*create_request, new_id))

    broadcast_order_event('created', order=new_order)
    return _created_order_response(new_order)

@orders_bp.route('/<int:order_id>', methods=['PUT'])
@require_login
def update_order_status(order_id):
    """更新订单 - 支持状态更新和完整编辑"""
    req_data = request.get_json(silent=True)
    if not isinstance(req_data, dict):
        return jsonify(success=False, message='订单数据无效'), 400

    # 判断是完整编辑（新格式）还是状态更新
    is_full_edit = 'items' in req_data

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
        try:
            return update_full_order(order_id, req_data)
        except SalesStockError as error:
            return _stock_error(error)
        except DocumentNumberError as error:
            return jsonify(error.payload), error.status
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
            or (req_data.get('status') == 'completed' and permission_granted('touch.shipment.audit'))
        ):
            return jsonify(
                {
                    "success": False,
                    "message": "当前账号没有执行此订单操作的权限",
                    "permissions": list(permission_codes),
                }
            ), 403
        # 状态更新（原有逻辑）
        try:
            return update_order_status_only(order_id, req_data)
        except SalesStockError as error:
            return _stock_error(error)


def update_order_audit_state(order_id, audited):
    """审核销售订单时同步客户储值、应收欠款和客户账户流水。"""
    operator_account = current_identity()
    now = datetime.now().isoformat(timespec='seconds')
    account_result = None

    with orders_lock:
        with get_db() as conn:
            conn.execute('BEGIN IMMEDIATE')
            _order_for_write(conn, order_id, check_warehouses=False)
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
            if order['status'] not in {'shipped', 'completed'}:
                return jsonify({
                    "success": False,
                    "message": "只有已发货或已完成的销售订单可以审核或反审核"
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

    updated_order = next(iter(read_orders(order_id=order_id)['orders']), None)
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

    with orders_lock, get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        changed_order = _order_for_write(conn, order_id, check_warehouses=False)
        state = stock_state(conn, order_id)
        previous = changed_order['status']
        transition = ns is not None and ns != previous
        if ns == 'completed' and previous != 'shipped' and not (
            permission_granted('touch.order.complete') or admin_permission_granted(ADMIN_SALES_ORDER_PERMISSIONS['complete'])
        ) and transition:
            raise SalesStockError('当前账号没有完成订单的权限', 403)
        current_revision = stock_revision(state)
        requested_revision = req_data.get('stockRevision')
        if ns is not None and state is not None and requested_revision is not None:
            if type(requested_revision) is not int or requested_revision < 0:
                raise SalesStockError('库存状态版本无效，请刷新单据', 400)
            if requested_revision != current_revision:
                if not transition and requested_revision == current_revision - 1:
                    changed_order.update(stock_state=_stock_status(changed_order, state), stock_revision=current_revision)
                    return jsonify(success=True, data=changed_order)
                raise SalesStockError('单据的发货状态已变更，请刷新后再操作', code='stock_revision_changed')
        if _has_order_goods(changed_order) and ns is not None and req_data.get('audit_state'):
            return jsonify(success=False, message='销售订单审核请单独提交审核操作'), 400
        if transition and changed_order['audit_state'] == 1:
            return jsonify(success=False, message='已过账单据请先反审核，再修改订单状态'), 409

        user = get_current_user()
        if transition and (ns == 'shipped' or previous == 'shipped'):
            if state is None and _has_order_goods(changed_order):
                raise SalesStockError(LEGACY_REVIEW_MESSAGE if ns == 'shipped' else
                                      '该历史销售单缺少出库流水，请先核对实际出库记录',
                                      code='legacy_stock_review')
            if state is not None:
                if ns == 'shipped':
                    ship_order(conn, changed_order, state, user)
                else:
                    if ns != 'completed':
                        raise SalesStockError('请先撤销发货，恢复到待发货状态')
                    if not permission_granted('touch.shipment.audit'):
                        raise SalesStockError('当前账号没有撤销发货的权限', 403)
                    reverse_shipment(conn, changed_order, state, user)

        now = business_now().strftime('%Y-%m-%d %H:%M')
        if transition:
            changed_order['status'] = ns
            if ns == 'shipped':
                change_date = req_data.get('shipped_date') or now
                changed_order.update(shipped_date=change_date, completed_date=change_date, audit_state=0,
                                     shipping_method=4, shipping_custom='', logistics_no='暂未录入单号')
            else:
                changed_order.update(
                    completed_date=now if ns == 'completed' else '',
                    completed_by=current_identity() if ns == 'completed' else '',
                    shipped_date='', shipping_method='', shipping_custom='', logistics_no='', audit_state=0,
                )
        if ns == 'shipped' or ns is None:
            for field in ('logistics_no', 'shipping_method', 'shipping_custom', 'freight_costs'):
                if field in req_data:
                    changed_order[field] = req_data[field]
        if ns == 'shipped' and not _has_order_goods(changed_order) and 'audit_state' in req_data:
            changed_order['audit_state'] = int(bool(req_data['audit_state']))

        conn.execute(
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
        if transition and ns == 'completed':
            document_no = changed_order.get('order_number') or str(order_id)
            if previous == 'shipped':
                complete_audit_notifications(conn, "sales_order", order_id)
            create_audit_notifications(
                conn,
                "sales_order",
                order_id,
                document_no,
                f"销售订单 {document_no} 已完成，请及时审核。",
                event_version=f"completed:{datetime.now().isoformat(timespec='microseconds')}",
            )
        elif transition and previous == 'completed' and ns == 'pending':
            complete_audit_notifications(conn, "sales_order", order_id)
        state = stock_state(conn, order_id)
        changed_order.update(stock_state=_stock_status(changed_order, state), stock_revision=stock_revision(state))

    broadcast_order_event('updated', order=changed_order)
    return jsonify({"success": True, "data": changed_order})


def _has_order_goods(order):
    return isinstance(order.get('order_goods'), list) and bool(order['order_goods'])


def _stock_status(order, state):
    if state is not None:
        return 'shipped' if state['shipped'] else 'reserved'
    return 'needs_review' if _has_order_goods(order) else None


def _order_for_write(conn, order_id, *, check_warehouses=True):
    if not 0 < order_id < 2**63:
        raise SalesStockError('找不到订单或无权访问', 404)
    row = conn.execute('SELECT * FROM orders WHERE id = ?', (order_id,)).fetchone()
    user = get_current_user()
    if row is None or not can_access_scope(user, 'store', order_store_id(dict(row))):
        raise SalesStockError('找不到订单或无权访问', 404)
    order = serialize_order(row)
    if check_warehouses and _has_order_goods(order):
        locations = (
            (None, order_store_id(order), item.get('warehouse_id', item.get('warehouseId')))
            for item in order['order_goods'] if isinstance(item, dict)
            and (item.get('warehouse_id') or item.get('warehouseId'))
        )
        check_location_scope(user, locations)
    return order


def _check_legacy_quantities(order, quantities, *, conn=None):
    try:
        previous = grouped_items([
            {'product_id': positive_id(item.get('product_id', item.get('productId')), '商品'),
             'variant_id': int(item.get('variant_id', item.get('variantId')) or 0),
             'warehouse_id': positive_id(item.get('warehouse_id', item.get('warehouseId')), '商品仓库'),
             'quantity': order_quantity(item.get('quantity'))}
            for item in order['order_goods']
        ], order_store_id(order), conn=conn)
    except (AttributeError, TypeError, ValueError):
        previous = {}
    if not match_quantities(previous, quantities):
        message = ('该历史销售单已发货且缺少出库流水，请先核对实际出库记录'
                   if order['status'] == 'shipped' else LEGACY_REVIEW_MESSAGE)
        raise SalesStockError(message, code='legacy_stock_review')


def update_full_order(order_id, req_data):
    """完整更新订单（编辑模式）"""
    with orders_lock, get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        old_order = _order_for_write(conn, order_id)
        if old_order.get('audit_state') == 1:
            return jsonify({"success": False, "message": "已过账单据不可修改，请先反审核"}), 409

        customer_id = positive_id(req_data.get('customerId'), '客户')
        store_id = positive_id(req_data.get('storeId'), '门店')
        user = get_current_user()
        order_goods = _sales_goods(req_data)
        _sales_variant_names(conn, order_goods,
                             old_order['order_goods'] if store_id == order_store_id(old_order) else None)
        quantities = grouped_items(order_goods, store_id, conn=conn)
        check_location_scope(user, quantities)
        state = stock_state(conn, order_id)
        if state is not None and state['shipped']:
            shipped = shipped_quantities(shipment_movements(conn, order_id, state['shipment_cycle']), conn=conn)
            if not match_quantities(shipped, quantities):
                raise SalesStockError('该单已发货，请撤销发货后再修改商品、数量或仓库')
        elif state is None and old_order['status'] == 'shipped':
            _check_legacy_quantities(old_order, quantities, conn=conn)
        elif state is None and _has_order_goods(old_order) and req_data.get('confirmLegacyStock') is not True:
            _check_legacy_quantities(old_order, quantities, conn=conn)
        else:
            reserve_order(conn, order_id, quantities, user)

        customer_name, customer_receivable, settlement_account = _order_contact_and_account(
            conn, customer_id, store_id, req_data.get('settlementAccount')
        )

        # 处理商品明细
        tax_enabled = bool(req_data.get('taxEnabled', False))

        # 使用前端传递的总件数（用户手动修改后的值），如果没有则累加计算
        total_packages = req_data.get('totalPackages')
        if total_packages is None:
            total_packages = sum(item['packages'] for item in order_goods)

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
        goods_name, goods_weight = _goods_description(order_goods)
        goods_quantity = f"{total_packages}件"

        original_date, _, original_time = (old_order.get('date') or '').partition(' ')
        order_date = req_data.get('orderDate', original_date)
        order_time = original_time or business_now().strftime('%H:%M')
        order_number = old_order.get('order_number') or ''
        requested_number = entered_number(req_data.get('orderNumber', order_number))
        if requested_number.upper() != order_number.strip().upper():
            if old_order['status'] == 'shipped' and state is not None:
                raise SalesStockError('该单已发货，请撤销发货后再修改单号')
            order_number = claim_document_number(
                conn, "ZG", numbering_date(order_date), requested_number, allow_custom=True,
            )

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
            "warehouse_id": _header_warehouse(conn, req_data, store_id, user),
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
        state = stock_state(conn, order_id)
        updated_order.update(stock_state=_stock_status(updated_order, state), stock_revision=stock_revision(state))

    broadcast_order_event('updated', order=updated_order)
    return jsonify({
        "success": True,
        "message": "订单更新成功",
        "data": updated_order
    })


@orders_bp.route('/<int:order_id>', methods=['DELETE'])
@require_login
def delete_order(order_id):
    """Cancel a sales order and discard only its actual reservations."""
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
        try:
            target = _order_for_write(conn, order_id)
            check_location_scope(get_current_user(), order_reservations(conn, order_id))
        except SalesStockError as error:
            return _stock_error(error)
        if target['audit_state'] == 1:
            return jsonify({"success": False, "message": "已过账单据不可删除，请先反审核"}), 409
        state = stock_state(conn, order_id)
        if state is not None and state['shipped']:
            return jsonify(success=False, message='该单已出库，请先撤销发货再取消'), 409
        if _has_order_goods(target) and target['status'] == 'shipped':
            return jsonify(success=False, message='该历史销售单仍需核对出库记录，无法直接删除'), 409

        complete_audit_notifications(conn, "sales_order", order_id)
        conn.execute('DELETE FROM orders WHERE id = ?', (order_id,))

    broadcast_order_event('deleted', order_id=order_id)
    return jsonify({"success": True, "message": "删除成功"})

@orders_bp.route('/<int:order_id>/edit', methods=['PUT'])
@require_admin_permission(ADMIN_SALES_ORDER_PERMISSIONS["edit"])
def edit_order_content(order_id):
    """编辑订单内容"""
    req_data = request.json
    with orders_lock, get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        try:
            changed_order = _order_for_write(conn, order_id)
        except SalesStockError as error:
            return _stock_error(error)
        if _has_order_goods(changed_order) or stock_state(conn, order_id) is not None:
            return jsonify(success=False, message='请在销售单编辑页面修改此单据'), 409
        if not can_access_scope(get_current_user(), 'store', req_data.get('type', 1)):
            return jsonify(success=False, message='无权操作该门店'), 403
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
            state = stock_state(conn, order['id'])
            event_order.update(stock_state=_stock_status(event_order, state), stock_revision=stock_revision(state))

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
@require_order_read
def get_carrier_tags():
    """获取运营商标签"""
    tags = read_carrier_tags()
    return jsonify(tags)

@orders_bp.route('/carrier_tags', methods=['POST'], endpoint='add_carrier_tag')
@require_any_admin_permission(ADMIN_SALES_ORDER_PERMISSIONS['create'], ADMIN_SALES_ORDER_PERMISSIONS['edit'])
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
