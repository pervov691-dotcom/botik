import asyncio
import sqlite3
import json
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# ===================== КОНФИГУРАЦИЯ =====================
BOT_TOKEN = "8639526889:AAG0FgBdccZe34nf0k3NBhOAT-aXcAwu-Mg"  # Замени на свой токен от @BotFather
# ⚠️ ВАЖНО: Смените этот токен через @BotFather, так как он опубликован!

# СПИСОК АДМИНИСТРАТОРОВ (добавляй сюда все ID админов)
ADMIN_IDS = [
    1320819190,  # Основной администратор
    8374846237   # Второй администратор
]

# Для обратной совместимости (если в коде где-то используется ADMIN_ID)
ADMIN_ID = ADMIN_IDS[0]  # Первый админ из списка

# Функция для проверки прав администратора
def is_admin(user_id: int) -> bool:
    """Проверяет, является ли пользователь администратором"""
    return user_id in ADMIN_IDS

# Инициализация бота
bot = Bot(token=BOT_TOKEN)
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ===================== БАЗА ДАННЫХ =====================
def init_db():
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            price INTEGER NOT NULL,
            description TEXT,
            photo_id TEXT
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS cart (
            user_id INTEGER,
            product_id INTEGER,
            quantity INTEGER DEFAULT 1,
            PRIMARY KEY (user_id, product_id)
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            user_name TEXT,
            phone TEXT,
            items TEXT,
            total INTEGER,
            status TEXT DEFAULT 'new',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS revenue_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            total_revenue INTEGER DEFAULT 0
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            last_name TEXT,
            first_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS shop_info (
            id INTEGER PRIMARY KEY DEFAULT 1,
            info_text TEXT
        )
    ''')
    
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS menu_tracker (
            user_id INTEGER PRIMARY KEY,
            last_menu_sent TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    cursor.execute("SELECT * FROM revenue_stats")
    if not cursor.fetchone():
        cursor.execute("INSERT INTO revenue_stats (total_revenue) VALUES (0)")
    
    cursor.execute("SELECT * FROM shop_info WHERE id = 1")
    if not cursor.fetchone():
        default_info = """ℹ️ *Информация о магазине*

📦 Доставка: 1-3 дня
💳 Оплата: При получении
📞 Контакты: +7 (XXX) XXX-XX-XX
⏰ Работаем: Пн-Пт с 9:00 до 18:00

Спасибо, что выбираете нас! ❤️"""
        cursor.execute("INSERT INTO shop_info (id, info_text) VALUES (1, ?)", (default_info,))
    
    cursor.execute("SELECT COUNT(*) FROM products")
    if cursor.fetchone()[0] == 0:
        sample_products = [
            ("Товар 1", 1000, "Описание товара 1", None),
            ("Товар 2", 2000, "Описание товара 2", None),
            ("Товар 3", 1500, "Описание товара 3", None),
        ]
        cursor.executemany("INSERT INTO products (name, price, description, photo_id) VALUES (?, ?, ?, ?)", sample_products)
    
    conn.commit()
    conn.close()

init_db()

# ===================== ФУНКЦИИ ДЛЯ РАБОТЫ С ПОЛЬЗОВАТЕЛЯМИ =====================
def save_user_info(user_id, username, first_name, last_name):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO users (user_id, username, first_name, last_name, last_seen)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id) DO UPDATE SET
            username = excluded.username,
            first_name = excluded.first_name,
            last_name = excluded.last_name,
            last_seen = CURRENT_TIMESTAMP
    ''', (user_id, username, first_name, last_name))
    conn.commit()
    conn.close()

def get_all_users():
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT 
            u.user_id,
            u.username,
            u.first_name,
            u.last_name,
            u.first_seen,
            u.last_seen,
            COUNT(o.id) as orders_count,
            COALESCE(SUM(o.total), 0) as total_spent
        FROM users u
        LEFT JOIN orders o ON u.user_id = o.user_id
        GROUP BY u.user_id
        ORDER BY total_spent DESC
    ''')
    users = cursor.fetchall()
    conn.close()
    return users

def get_all_user_ids():
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()
    conn.close()
    return [user[0] for user in users]

def get_user_details(user_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    
    cursor.execute('''
        SELECT username, first_name, last_name, first_seen, last_seen
        FROM users WHERE user_id = ?
    ''', (user_id,))
    user_info = cursor.fetchone()
    
    cursor.execute('''
        SELECT id, total, status, created_at
        FROM orders WHERE user_id = ?
        ORDER BY created_at DESC
    ''', (user_id,))
    orders = cursor.fetchall()
    
    conn.close()
    return user_info, orders

def get_user_stats():
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM users")
    total_users = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(DISTINCT user_id) FROM orders")
    buying_users = cursor.fetchone()[0] or 0
    
    cursor.execute('''
        SELECT AVG(total) FROM orders
    ''')
    avg_order = cursor.fetchone()[0] or 0
    
    cursor.execute('''
        SELECT MAX(total) FROM orders
    ''')
    max_order = cursor.fetchone()[0] or 0
    
    conn.close()
    return total_users, buying_users, avg_order, max_order

def update_menu_tracker(user_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO menu_tracker (user_id, last_menu_sent)
        VALUES (?, CURRENT_TIMESTAMP)
    ''', (user_id,))
    conn.commit()
    conn.close()

def check_need_menu(user_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT last_menu_sent FROM menu_tracker WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    conn.close()
    
    if not result:
        return True
    
    last_sent = datetime.strptime(result[0], '%Y-%m-%d %H:%M:%S')
    time_diff = (datetime.now() - last_sent).total_seconds() / 60
    return time_diff > 30

# ===================== ФУНКЦИИ ДЛЯ РАБОТЫ С ИНФОРМАЦИЕЙ =====================
def get_shop_info():
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT info_text FROM shop_info WHERE id = 1")
    result = cursor.fetchone()
    conn.close()
    return result[0] if result else "ℹ️ Информация о магазине"

def update_shop_info(new_info):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("UPDATE shop_info SET info_text = ? WHERE id = 1", (new_info,))
    conn.commit()
    conn.close()

# ===================== КЛАВИАТУРЫ =====================
def get_main_keyboard():
    buttons = [
        [KeyboardButton(text="📚 Каталог"), KeyboardButton(text="🛒 Корзина")],
        [KeyboardButton(text="📦 Мои заказы"), KeyboardButton(text="ℹ️ Информация")]
    ]
    keyboard = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    return keyboard

def get_admin_keyboard():
    buttons = [
        [KeyboardButton(text="📚 Каталог"), KeyboardButton(text="🛒 Корзина")],
        [KeyboardButton(text="📦 Мои заказы"), KeyboardButton(text="ℹ️ Информация")],
        [KeyboardButton(text="👑 Админ-панель")]
    ]
    keyboard = ReplyKeyboardMarkup(keyboard=buttons, resize_keyboard=True)
    return keyboard

def get_admin_panel_keyboard():
    buttons = [
        [InlineKeyboardButton(text="➕ Добавить товар", callback_data="admin_add_product")],
        [InlineKeyboardButton(text="✏️ Редактировать товар", callback_data="admin_edit_product")],
        [InlineKeyboardButton(text="🗑 Удалить товар", callback_data="admin_delete_product")],
        [InlineKeyboardButton(text="📊 Статистика магазина", callback_data="admin_stats")],
        [InlineKeyboardButton(text="👥 Статистика пользователей", callback_data="admin_user_stats")],
        [InlineKeyboardButton(text="📋 Последние заказы", callback_data="admin_recent_orders")],
        [InlineKeyboardButton(text="📨 Массовая рассылка", callback_data="admin_broadcast")],
        [InlineKeyboardButton(text="✏️ Редактировать информацию", callback_data="admin_edit_info")],
        [InlineKeyboardButton(text="💰 Обнулить доход", callback_data="admin_reset_revenue")],
        [InlineKeyboardButton(text="📋 Список товаров", callback_data="admin_list_products")],
        [InlineKeyboardButton(text="◀️ Назад в меню", callback_data="back_to_menu")]
    ]
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard

def get_product_keyboard(product_id):
    buttons = [
        [InlineKeyboardButton(text="🛒 Добавить в корзину", callback_data=f"add_to_cart_{product_id}")],
        [InlineKeyboardButton(text="◀️ Назад в каталог", callback_data="back_to_catalog")]
    ]
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard

def get_cart_keyboard(cart_items):
    buttons = []
    for item in cart_items:
        product_id, name, price, quantity = item
        buttons.append([InlineKeyboardButton(text=f"❌ Удалить {name}", callback_data=f"remove_from_cart_{product_id}")])
    buttons.append([InlineKeyboardButton(text="✅ Оформить заказ", callback_data="checkout")])
    buttons.append([InlineKeyboardButton(text="🗑 Очистить корзину", callback_data="clear_cart")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад в меню", callback_data="back_to_menu")])
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard

def get_users_list_keyboard(users, page=0):
    buttons = []
    items_per_page = 5
    start = page * items_per_page
    end = start + items_per_page
    page_users = users[start:end]
    
    for user in page_users:
        user_id, username, first_name, last_name, first_seen, last_seen, orders_count, total_spent = user
        name = first_name or username or str(user_id)
        buttons.append([InlineKeyboardButton(
            text=f"👤 {name} (💰 {total_spent} руб.)",
            callback_data=f"user_detail_{user_id}"
        )])
    
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"users_page_{page-1}"))
    if end < len(users):
        nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"users_page_{page+1}"))
    if nav_buttons:
        buttons.append(nav_buttons)
    
    buttons.append([InlineKeyboardButton(text="◀️ Назад в админ-панель", callback_data="back_to_admin_panel")])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard

def get_orders_list_keyboard(orders, page=0):
    """Клавиатура для списка заказов с пагинацией"""
    buttons = []
    items_per_page = 5
    start = page * items_per_page
    end = start + items_per_page
    page_orders = orders[start:end]
    
    for order in page_orders:
        order_id, user_id, user_name, phone, items, total, status, created_at = order
        status_emoji = "✅" if status == "completed" else "⏳"
        name = user_name or f"User_{user_id}"
        buttons.append([InlineKeyboardButton(
            text=f"{status_emoji} Заказ #{order_id} - {name} - {total} руб.",
            callback_data=f"order_detail_{order_id}"
        )])
    
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"orders_page_{page-1}"))
    if end < len(orders):
        nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"orders_page_{page+1}"))
    if nav_buttons:
        buttons.append(nav_buttons)
    
    buttons.append([InlineKeyboardButton(text="◀️ Назад в админ-панель", callback_data="back_to_admin_panel")])
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    return keyboard

# ===================== СОСТОЯНИЯ ДЛЯ FSM =====================
class OrderForm(StatesGroup):
    waiting_for_name = State()
    waiting_for_phone = State()

class AddProductForm(StatesGroup):
    waiting_for_name = State()
    waiting_for_price = State()
    waiting_for_description = State()
    waiting_for_photo = State()

class EditProductForm(StatesGroup):
    waiting_for_product_id = State()
    waiting_for_name = State()
    waiting_for_price = State()
    waiting_for_description = State()
    waiting_for_photo = State()

class EditInfoForm(StatesGroup):
    waiting_for_new_info = State()

class BroadcastForm(StatesGroup):
    waiting_for_message = State()
    waiting_for_confirmation = State()

# ===================== ФУНКЦИИ БАЗЫ ДАННЫХ =====================
def get_products():
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, price, description, photo_id FROM products")
    products = cursor.fetchall()
    conn.close()
    return products

def get_product(product_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, price, description, photo_id FROM products WHERE id = ?", (product_id,))
    product = cursor.fetchone()
    conn.close()
    return product

def add_product(name, price, description, photo_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("INSERT INTO products (name, price, description, photo_id) VALUES (?, ?, ?, ?)",
                   (name, price, description, photo_id))
    conn.commit()
    conn.close()

def update_product(product_id, name, price, description, photo_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("UPDATE products SET name = ?, price = ?, description = ?, photo_id = ? WHERE id = ?",
                   (name, price, description, photo_id, product_id))
    conn.commit()
    conn.close()

def delete_product(product_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("DELETE FROM products WHERE id = ?", (product_id,))
    conn.commit()
    conn.close()

def add_to_cart(user_id, product_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT quantity FROM cart WHERE user_id = ? AND product_id = ?", (user_id, product_id))
    existing = cursor.fetchone()
    if existing:
        cursor.execute("UPDATE cart SET quantity = quantity + 1 WHERE user_id = ? AND product_id = ?", (user_id, product_id))
    else:
        cursor.execute("INSERT INTO cart (user_id, product_id, quantity) VALUES (?, ?, 1)", (user_id, product_id))
    conn.commit()
    conn.close()

def get_cart(user_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT p.id, p.name, p.price, c.quantity 
        FROM cart c 
        JOIN products p ON c.product_id = p.id 
        WHERE c.user_id = ?
    ''', (user_id,))
    cart = cursor.fetchall()
    conn.close()
    return cart

def clear_cart(user_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("DELETE FROM cart WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()

def remove_from_cart(user_id, product_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("DELETE FROM cart WHERE user_id = ? AND product_id = ?", (user_id, product_id))
    conn.commit()
    conn.close()

def create_order(user_id, user_name, phone, cart_items):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    total = sum(item[2] * item[3] for item in cart_items)
    items_json = json.dumps([{"id": item[0], "name": item[1], "price": item[2], "quantity": item[3]} for item in cart_items])
    cursor.execute('''
        INSERT INTO orders (user_id, user_name, phone, items, total)
        VALUES (?, ?, ?, ?, ?)
    ''', (user_id, user_name, phone, items_json, total))
    cursor.execute("UPDATE revenue_stats SET total_revenue = total_revenue + ?", (total,))
    cursor.execute("DELETE FROM cart WHERE user_id = ?", (user_id,))
    order_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return order_id, total

def get_user_orders(user_id):
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, items, total, status, created_at FROM orders WHERE user_id = ? ORDER BY created_at DESC", (user_id,))
    orders = cursor.fetchall()
    conn.close()
    return orders

def get_all_orders():
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT id, user_id, user_name, phone, items, total, status, created_at FROM orders ORDER BY created_at DESC")
    orders = cursor.fetchall()
    conn.close()
    return orders

def get_recent_orders(limit=20):
    """Получить последние заказы"""
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, user_id, user_name, phone, total, status, created_at 
        FROM orders 
        ORDER BY created_at DESC 
        LIMIT ?
    ''', (limit,))
    orders = cursor.fetchall()
    conn.close()
    return orders

def get_order_details(order_id):
    """Получить детали заказа"""
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, user_id, user_name, phone, items, total, status, created_at 
        FROM orders WHERE id = ?
    ''', (order_id,))
    order = cursor.fetchone()
    conn.close()
    return order

def get_revenue_stats():
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("SELECT total_revenue FROM revenue_stats")
    revenue = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(DISTINCT user_id) FROM orders")
    total_customers = cursor.fetchone()[0] or 0
    cursor.execute("SELECT COUNT(*) FROM orders")
    total_orders = cursor.fetchone()[0] or 0
    conn.close()
    return revenue, total_customers, total_orders

def reset_revenue():
    conn = sqlite3.connect('shop_bot.db')
    cursor = conn.cursor()
    cursor.execute("UPDATE revenue_stats SET total_revenue = 0")
    conn.commit()
    conn.close()

# ===================== ФУНКЦИЯ РАССЫЛКИ =====================
async def send_broadcast(message_text, admin_id):
    users = get_all_user_ids()
    success_count = 0
    fail_count = 0
    
    status_message = await bot.send_message(admin_id, f"📨 Начинаю рассылку {len(users)} пользователям...\n\nЭто может занять некоторое время.")
    
    for i, user_id in enumerate(users):
        try:
            await bot.send_message(user_id, message_text, parse_mode="Markdown")
            success_count += 1
        except Exception as e:
            fail_count += 1
            print(f"Не удалось отправить сообщение пользователю {user_id}: {e}")
        
        if (i + 1) % 10 == 0:
            try:
                await status_message.edit_text(
                    f"📨 Рассылка в процессе...\n\n"
                    f"✅ Отправлено: {success_count}\n"
                    f"❌ Не доставлено: {fail_count}\n"
                    f"📊 Прогресс: {i + 1}/{len(users)}"
                )
            except:
                pass
        
        await asyncio.sleep(0.05)
    
    await status_message.edit_text(
        f"✅ *Рассылка завершена!*\n\n"
        f"📊 Всего пользователей: {len(users)}\n"
        f"✅ Успешно доставлено: {success_count}\n"
        f"❌ Не доставлено: {fail_count}\n\n"
        f"📝 Текст сообщения:\n{message_text[:200]}...",
        parse_mode="Markdown"
    )
    
    return success_count, fail_count

# ===================== MIDDLEWARE ДЛЯ АВТОВОССТАНОВЛЕНИЯ МЕНЮ (БЕЗ СООБЩЕНИЙ) =====================
class AutoMenuMiddleware:
    async def __call__(self, handler, event, data):
        result = await handler(event, data)
        
        if isinstance(event, types.Message) and event.text != '/start':
            user_id = event.from_user.id
            current_state = data.get('state')
            state = await current_state.get_state() if current_state else None
            
            if not state:
                if check_need_menu(user_id):
                    try:
                        # Отправляем меню без сообщения "Меню обновлено"
                        if is_admin(user_id):  # Используем новую функцию is_admin
                            await event.answer(reply_markup=get_admin_keyboard())
                        else:
                            await event.answer(reply_markup=get_main_keyboard())
                    except:
                        pass
                    
                    update_menu_tracker(user_id)
        
        return result

# Регистрируем middleware
dp.message.middleware(AutoMenuMiddleware())

# ===================== ОБРАБОТЧИКИ КОМАНД =====================
@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    user_id = message.from_user.id
    save_user_info(
        user_id,
        message.from_user.username,
        message.from_user.first_name,
        message.from_user.last_name
    )
    
    update_menu_tracker(user_id)
    
    if is_admin(user_id):  # Используем новую функцию is_admin
        await message.answer("👋 Добро пожаловать в магазин, Администратор!\n\nВыберите действие:", reply_markup=get_admin_keyboard())
    else:
        await message.answer("👋 Добро пожаловать в магазин!\n\nВыберите действие:", reply_markup=get_main_keyboard())

@dp.message(F.text == "📚 Каталог")
async def show_catalog(message: types.Message):
    products = get_products()
    if not products:
        await message.answer("📭 Каталог пуст. Зайдите позже.")
        return
    
    for product in products:
        product_id, name, price, description, photo_id = product
        text = f"📦 *{name}*\n\n📝 {description}\n💰 Цена: {price} руб."
        
        if photo_id:
            await message.answer_photo(photo=photo_id, caption=text, parse_mode="Markdown", reply_markup=get_product_keyboard(product_id))
        else:
            await message.answer(text, parse_mode="Markdown", reply_markup=get_product_keyboard(product_id))

@dp.message(F.text == "🛒 Корзина")
async def show_cart(message: types.Message):
    user_id = message.from_user.id
    cart_items = get_cart(user_id)
    if not cart_items:
        await message.answer("🛒 Ваша корзина пуста.", reply_markup=get_admin_keyboard() if is_admin(user_id) else get_main_keyboard())
        return
    
    text = "🛒 *Ваша корзина:*\n\n"
    total = 0
    for item in cart_items:
        product_id, name, price, quantity = item
        item_total = price * quantity
        total += item_total
        text += f"• {name} x{quantity} = {item_total} руб.\n"
    text += f"\n💰 *Итого: {total} руб.*"
    
    await message.answer(text, parse_mode="Markdown", reply_markup=get_cart_keyboard(cart_items))

@dp.message(F.text == "📦 Мои заказы")
async def show_orders(message: types.Message):
    user_id = message.from_user.id
    orders = get_user_orders(user_id)
    if not orders:
        await message.answer("📦 У вас пока нет заказов.", reply_markup=get_admin_keyboard() if is_admin(user_id) else get_main_keyboard())
        return
    
    text = "📦 *Ваши заказы:*\n\n"
    for order in orders:
        order_id, items_json, total, status, created_at = order
        status_emoji = "✅" if status == "completed" else "⏳"
        text += f"{status_emoji} Заказ #{order_id}\n"
        text += f"📅 {created_at[:16]}\n"
        text += f"💰 {total} руб.\n"
        text += f"📊 Статус: {status}\n\n"
    
    await message.answer(text, parse_mode="Markdown", reply_markup=get_admin_keyboard() if is_admin(user_id) else get_main_keyboard())

@dp.message(F.text == "ℹ️ Информация")
async def show_info(message: types.Message):
    info_text = get_shop_info()
    
    if is_admin(message.from_user.id):
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Редактировать информацию", callback_data="admin_edit_info")],
            [InlineKeyboardButton(text="👑 Админ-панель", callback_data="go_to_admin_panel")]
        ])
        await message.answer(info_text, parse_mode="Markdown", reply_markup=keyboard)
    else:
        await message.answer(info_text, parse_mode="Markdown", reply_markup=get_main_keyboard())

@dp.message(F.text == "👑 Админ-панель")
async def admin_panel(message: types.Message):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ У вас нет доступа к админ-панели.")
        return
    await message.answer("👑 *Админ-панель*\n\nВыберите действие:", parse_mode="Markdown", reply_markup=get_admin_panel_keyboard())

# ===================== ОБРАБОТЧИКИ КОРЗИНЫ =====================
@dp.callback_query(lambda c: c.data.startswith('add_to_cart_'))
async def add_to_cart_callback(callback_query: types.CallbackQuery):
    product_id = int(callback_query.data.split('_')[3])
    user_id = callback_query.from_user.id
    add_to_cart(user_id, product_id)
    await callback_query.answer("✅ Товар добавлен в корзину!")
    if callback_query.message.caption:
        await callback_query.message.edit_caption(
            caption=callback_query.message.caption + "\n\n✅ Добавлено в корзину!",
            reply_markup=callback_query.message.reply_markup
        )

@dp.callback_query(lambda c: c.data.startswith('remove_from_cart_'))
async def remove_from_cart_callback(callback_query: types.CallbackQuery):
    product_id = int(callback_query.data.split('_')[3])
    user_id = callback_query.from_user.id
    remove_from_cart(user_id, product_id)
    await callback_query.answer("❌ Товар удален из корзины!")
    await show_cart(callback_query.message)

@dp.callback_query(lambda c: c.data == 'clear_cart')
async def clear_cart_callback(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    clear_cart(user_id)
    await callback_query.answer("🗑 Корзина очищена!")
    await callback_query.message.answer("✅ Корзина очищена!", reply_markup=get_admin_keyboard() if is_admin(user_id) else get_main_keyboard())

@dp.callback_query(lambda c: c.data == 'checkout')
async def checkout_callback(callback_query: types.CallbackQuery, state: FSMContext):
    user_id = callback_query.from_user.id
    cart_items = get_cart(user_id)
    if not cart_items:
        await callback_query.answer("❌ Ваша корзина пуста!")
        return
    await callback_query.message.answer("📝 Для оформления заказа, пожалуйста, введите ваше имя:")
    await state.set_state(OrderForm.waiting_for_name)
    await callback_query.answer()

@dp.message(OrderForm.waiting_for_name)
async def process_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("📞 Теперь введите ваш номер телефона для связи (например, +7XXXXXXXXXX):")
    await state.set_state(OrderForm.waiting_for_phone)

@dp.message(OrderForm.waiting_for_phone)
async def process_phone(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    cart_items = get_cart(user_id)
    if not cart_items:
        await message.answer("❌ Ваша корзина пуста!", reply_markup=get_admin_keyboard() if is_admin(user_id) else get_main_keyboard())
        await state.clear()
        return
    data = await state.get_data()
    name = data['name']
    phone = message.text
    order_id, total = create_order(user_id, name, phone, cart_items)
    await message.answer(f"✅ Заказ #{order_id} оформлен!\n\nСумма: {total} руб.\n\n📞 С вами свяжется администратор в ближайшее время.\n\nСпасибо за покупку! ❤️", reply_markup=get_admin_keyboard() if is_admin(user_id) else get_main_keyboard())
    
    # Отправляем уведомление ВСЕМ администраторам
    order_text = f"🆕 *НОВЫЙ ЗАКАЗ!*\n\n"
    order_text += f"📋 Заказ #{order_id}\n"
    order_text += f"👤 Имя: {name}\n"
    order_text += f"📞 Телефон: {phone}\n"
    order_text += f"💰 Сумма: {total} руб.\n\n"
    order_text += f"🛒 *Товары:*\n"
    for item in cart_items:
        product_id, product_name, price, quantity = item
        order_text += f"• {product_name} x{quantity} = {price * quantity} руб.\n"
    
    # Отправляем уведомление всем администраторам
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, order_text, parse_mode="Markdown")
        except Exception as e:
            print(f"Не удалось отправить уведомление админу {admin_id}: {e}")
    
    await state.clear()

# ===================== АДМИН-ПАНЕЛЬ: ПОСЛЕДНИЕ ЗАКАЗЫ =====================
@dp.callback_query(lambda c: c.data == 'admin_recent_orders')
async def admin_recent_orders(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    
    orders = get_recent_orders(20)
    
    if not orders:
        await callback_query.message.answer("📭 Нет заказов в базе.")
        return
    
    text = "📋 *ПОСЛЕДНИЕ ЗАКАЗЫ*\n\n"
    
    for order in orders:
        order_id, user_id, user_name, phone, total, status, created_at = order
        status_emoji = "✅" if status == "completed" else "⏳"
        name = user_name or f"User_{user_id}"
        text += f"{status_emoji} *Заказ #{order_id}*\n"
        text += f"👤 {name}\n"
        text += f"📞 {phone or 'не указан'}\n"
        text += f"💰 {total} руб.\n"
        text += f"📅 {created_at[:16]}\n"
        text += f"📊 Статус: {status}\n"
        text += "───────────\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Подробный список заказов", callback_data="orders_list_0")],
        [InlineKeyboardButton(text="◀️ Назад в админ-панель", callback_data="back_to_admin_panel")]
    ])
    
    await callback_query.message.answer(text, parse_mode="Markdown", reply_markup=keyboard)
    await callback_query.answer()

@dp.callback_query(lambda c: c.data.startswith('orders_list_'))
async def show_orders_list(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    
    page = int(callback_query.data.split('_')[2])
    all_orders = get_all_orders()
    
    if not all_orders:
        await callback_query.message.answer("📭 Нет заказов в базе.")
        return
    
    text = "📋 *СПИСОК ВСЕХ ЗАКАЗОВ*\n\n"
    items_per_page = 5
    start = page * items_per_page
    end = start + items_per_page
    
    for order in all_orders[start:end]:
        order_id, user_id, user_name, phone, items, total, status, created_at = order
        status_emoji = "✅" if status == "completed" else "⏳"
        name = user_name or f"User_{user_id}"
        text += f"{status_emoji} *Заказ #{order_id}*\n"
        text += f"👤 {name}\n"
        text += f"💰 {total} руб.\n"
        text += f"📅 {created_at[:16]}\n"
        text += "───────────\n"
    
    text += f"\nСтраница {page + 1} из {(len(all_orders) + items_per_page - 1) // items_per_page}"
    
    await callback_query.message.answer(text, parse_mode="Markdown", reply_markup=get_orders_list_keyboard(all_orders, page))
    await callback_query.answer()

@dp.callback_query(lambda c: c.data.startswith('order_detail_'))
async def show_order_detail(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    
    order_id = int(callback_query.data.split('_')[2])
    order = get_order_details(order_id)
    
    if not order:
        await callback_query.message.answer("❌ Заказ не найден.")
        return
    
    order_id, user_id, user_name, phone, items_json, total, status, created_at = order
    items = json.loads(items_json)
    
    status_emoji = "✅" if status == "completed" else "⏳"
    status_text = "Выполнен" if status == "completed" else "Новый"
    
    text = f"📋 *ДЕТАЛИ ЗАКАЗА #{order_id}*\n\n"
    text += f"{status_emoji} Статус: {status_text}\n"
    text += f"👤 Имя: {user_name}\n"
    text += f"📞 Телефон: {phone}\n"
    text += f"💰 Сумма: {total} руб.\n"
    text += f"📅 Дата: {created_at[:16]}\n\n"
    text += f"🛒 *Товары:*\n"
    
    for item in items:
        text += f"• {item['name']} x{item['quantity']} = {item['price'] * item['quantity']} руб.\n"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад к списку заказов", callback_data="orders_list_0")],
        [InlineKeyboardButton(text="◀️ Назад в админ-панель", callback_data="back_to_admin_panel")]
    ])
    
    await callback_query.message.answer(text, parse_mode="Markdown", reply_markup=keyboard)
    await callback_query.answer()

# ===================== АДМИН-ПАНЕЛЬ: РАССЫЛКА =====================
@dp.callback_query(lambda c: c.data == 'admin_broadcast')
async def admin_broadcast(callback_query: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    
    users_count = len(get_all_user_ids())
    
    await callback_query.message.answer(
        f"📨 *Массовая рассылка*\n\n"
        f"📊 Всего пользователей в базе: {users_count}\n\n"
        f"📝 Отправьте текст сообщения для рассылки.\n"
        f"Можно использовать Markdown разметку (*жирный*, _курсив_ и т.д.)\n\n"
        f"⚠️ *Внимание!* Сообщение получит каждый пользователь, который когда-либо взаимодействовал с ботом.\n\n"
        f"Отправьте 'отмена' чтобы отменить рассылку.",
        parse_mode="Markdown"
    )
    await state.set_state(BroadcastForm.waiting_for_message)
    await callback_query.answer()

@dp.message(BroadcastForm.waiting_for_message)
async def process_broadcast_message(message: types.Message, state: FSMContext):
    if message.text.lower() == 'отмена':
        await message.answer("❌ Рассылка отменена.", reply_markup=get_admin_panel_keyboard())
        await state.clear()
        return
    
    await state.update_data(broadcast_message=message.text)
    users_count = len(get_all_user_ids())
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Да, начать рассылку", callback_data="confirm_broadcast")],
        [InlineKeyboardButton(text="❌ Нет, отменить", callback_data="cancel_broadcast")]
    ])
    
    await message.answer(
        f"📨 *Подтверждение рассылки*\n\n"
        f"📊 Получателей: {users_count}\n\n"
        f"📝 *Текст сообщения:*\n{message.text}\n\n"
        f"⚠️ Начать рассылку?",
        parse_mode="Markdown",
        reply_markup=keyboard
    )
    await state.set_state(BroadcastForm.waiting_for_confirmation)

@dp.callback_query(lambda c: c.data == 'confirm_broadcast')
async def confirm_broadcast(callback_query: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    
    data = await state.get_data()
    message_text = data.get('broadcast_message')
    
    await callback_query.message.answer("🚀 Начинаю рассылку...")
    
    success, fail = await send_broadcast(message_text, callback_query.from_user.id)
    
    await state.clear()
    await callback_query.answer()

@dp.callback_query(lambda c: c.data == 'cancel_broadcast')
async def cancel_broadcast(callback_query: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    
    await callback_query.message.answer("❌ Рассылка отменена.", reply_markup=get_admin_panel_keyboard())
    await state.clear()
    await callback_query.answer()

# ===================== АДМИН-ПАНЕЛЬ: РЕДАКТИРОВАНИЕ ИНФОРМАЦИИ =====================
@dp.callback_query(lambda c: c.data == 'admin_edit_info')
async def admin_edit_info(callback_query: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    
    current_info = get_shop_info()
    await callback_query.message.answer(
        f"✏️ *Редактирование информации о магазине*\n\n"
        f"📝 *Текущая информация:*\n{current_info}\n\n"
        f"📝 Введите новый текст информации о магазине.\n"
        f"Можно использовать Markdown разметку (*жирный*, _курсив_ и т.д.)\n\n"
        f"Отправьте 'отмена' чтобы отменить редактирование.",
        parse_mode="Markdown"
    )
    await state.set_state(EditInfoForm.waiting_for_new_info)
    await callback_query.answer()

@dp.message(EditInfoForm.waiting_for_new_info)
async def process_edit_info(message: types.Message, state: FSMContext):
    if message.text.lower() == 'отмена':
        await message.answer("❌ Редактирование отменено.", reply_markup=get_admin_panel_keyboard())
        await state.clear()
        return
    
    new_info = message.text
    update_shop_info(new_info)
    
    await message.answer(
        "✅ Информация о магазине успешно обновлена!\n\n"
        "Новый текст:\n" + new_info,
        parse_mode="Markdown",
        reply_markup=get_admin_panel_keyboard()
    )
    await state.clear()

# ===================== АДМИН-ПАНЕЛЬ: ДОБАВЛЕНИЕ ТОВАРА =====================
@dp.callback_query(lambda c: c.data == 'admin_add_product')
async def admin_add_product(callback_query: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    await callback_query.message.answer("➕ *Добавление товара*\n\nВведите название товара:", parse_mode="Markdown")
    await state.set_state(AddProductForm.waiting_for_name)
    await callback_query.answer()

@dp.message(AddProductForm.waiting_for_name)
async def process_add_name(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    await message.answer("💰 Введите цену товара (только число):")
    await state.set_state(AddProductForm.waiting_for_price)

@dp.message(AddProductForm.waiting_for_price)
async def process_add_price(message: types.Message, state: FSMContext):
    try:
        price = int(message.text)
        await state.update_data(price=price)
        await message.answer("📝 Введите описание товара:")
        await state.set_state(AddProductForm.waiting_for_description)
    except ValueError:
        await message.answer("❌ Пожалуйста, введите число!")

@dp.message(AddProductForm.waiting_for_description)
async def process_add_description(message: types.Message, state: FSMContext):
    await state.update_data(description=message.text)
    await message.answer("🖼 Отправьте фото товара (или отправьте 'пропустить' чтобы пропустить):")
    await state.set_state(AddProductForm.waiting_for_photo)

@dp.message(AddProductForm.waiting_for_photo)
async def process_add_photo(message: types.Message, state: FSMContext):
    photo_id = None
    if message.photo:
        photo_id = message.photo[-1].file_id
    elif message.text and message.text.lower() == 'пропустить':
        photo_id = None
    else:
        await message.answer("❌ Пожалуйста, отправьте фото или напишите 'пропустить'")
        return
    data = await state.get_data()
    add_product(data['name'], data['price'], data['description'], photo_id)
    await message.answer(f"✅ Товар \"{data['name']}\" успешно добавлен!", reply_markup=get_admin_panel_keyboard())
    await state.clear()

# ===================== АДМИН-ПАНЕЛЬ: РЕДАКТИРОВАНИЕ ТОВАРА =====================
@dp.callback_query(lambda c: c.data == 'admin_edit_product')
async def admin_edit_product(callback_query: types.CallbackQuery, state: FSMContext):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    products = get_products()
    if not products:
        await callback_query.message.answer("❌ Нет товаров для редактирования!")
        return
    buttons = []
    for product in products:
        buttons.append([InlineKeyboardButton(text=f"✏️ {product[1]}", callback_data=f"edit_prod_{product[0]}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_admin_panel")])
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    await callback_query.message.answer("✏️ *Выберите товар для редактирования:*", parse_mode="Markdown", reply_markup=keyboard)
    await callback_query.answer()

@dp.callback_query(lambda c: c.data.startswith('edit_prod_'))
async def select_product_to_edit(callback_query: types.CallbackQuery, state: FSMContext):
    product_id = int(callback_query.data.split('_')[2])
    await state.update_data(product_id=product_id)
    product = get_product(product_id)
    await callback_query.message.answer(f"✏️ *Редактирование товара*\n\nТекущее название: {product[1]}\nВведите новое название (или отправьте '-' чтобы оставить):", parse_mode="Markdown")
    await state.set_state(EditProductForm.waiting_for_name)
    await callback_query.answer()

@dp.message(EditProductForm.waiting_for_name)
async def process_edit_name(message: types.Message, state: FSMContext):
    data = await state.get_data()
    if message.text != '-':
        await state.update_data(new_name=message.text)
    else:
        product = get_product(data['product_id'])
        await state.update_data(new_name=product[1])
    await message.answer("💰 Введите новую цену (или отправьте '-' чтобы оставить):")
    await state.set_state(EditProductForm.waiting_for_price)

@dp.message(EditProductForm.waiting_for_price)
async def process_edit_price(message: types.Message, state: FSMContext):
    data = await state.get_data()
    if message.text != '-':
        try:
            await state.update_data(new_price=int(message.text))
        except ValueError:
            await message.answer("❌ Пожалуйста, введите число или '-'")
            return
    else:
        product = get_product(data['product_id'])
        await state.update_data(new_price=product[2])
    await message.answer("📝 Введите новое описание (или отправьте '-' чтобы оставить):")
    await state.set_state(EditProductForm.waiting_for_description)

@dp.message(EditProductForm.waiting_for_description)
async def process_edit_description(message: types.Message, state: FSMContext):
    data = await state.get_data()
    if message.text != '-':
        await state.update_data(new_description=message.text)
    else:
        product = get_product(data['product_id'])
        await state.update_data(new_description=product[3])
    await message.answer("🖼 Отправьте новое фото (или отправьте '-' чтобы оставить, 'удалить' чтобы удалить фото):")
    await state.set_state(EditProductForm.waiting_for_photo)

@dp.message(EditProductForm.waiting_for_photo)
async def process_edit_photo(message: types.Message, state: FSMContext):
    data = await state.get_data()
    if message.photo:
        new_photo = message.photo[-1].file_id
    elif message.text and message.text.lower() == '-':
        product = get_product(data['product_id'])
        new_photo = product[4]
    elif message.text and message.text.lower() == 'удалить':
        new_photo = None
    else:
        await message.answer("❌ Отправьте фото, '-' или 'удалить'")
        return
    update_product(data['product_id'], data['new_name'], data['new_price'], data['new_description'], new_photo)
    await message.answer(f"✅ Товар успешно обновлен!", reply_markup=get_admin_panel_keyboard())
    await state.clear()

# ===================== АДМИН-ПАНЕЛЬ: УДАЛЕНИЕ ТОВАРА =====================
@dp.callback_query(lambda c: c.data == 'admin_delete_product')
async def admin_delete_product(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    products = get_products()
    if not products:
        await callback_query.message.answer("❌ Нет товаров для удаления!")
        return
    buttons = []
    for product in products:
        buttons.append([InlineKeyboardButton(text=f"🗑 {product[1]}", callback_data=f"delete_prod_{product[0]}")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_admin_panel")])
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    await callback_query.message.answer("🗑 *Выберите товар для удаления:*", parse_mode="Markdown", reply_markup=keyboard)
    await callback_query.answer()

@dp.callback_query(lambda c: c.data.startswith('delete_prod_'))
async def confirm_delete_product(callback_query: types.CallbackQuery):
    product_id = int(callback_query.data.split('_')[2])
    product = get_product(product_id)
    buttons = [
        [InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"confirm_delete_{product_id}")],
        [InlineKeyboardButton(text="❌ Нет", callback_data="back_to_admin_panel")]
    ]
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    await callback_query.message.answer(f"⚠️ Вы уверены, что хотите удалить товар \"{product[1]}\"?", reply_markup=keyboard)
    await callback_query.answer()

@dp.callback_query(lambda c: c.data.startswith('confirm_delete_'))
async def delete_product_final(callback_query: types.CallbackQuery):
    product_id = int(callback_query.data.split('_')[2])
    delete_product(product_id)
    await callback_query.message.answer("✅ Товар успешно удален!", reply_markup=get_admin_panel_keyboard())
    await callback_query.answer()

# ===================== АДМИН-ПАНЕЛЬ: СТАТИСТИКА МАГАЗИНА =====================
@dp.callback_query(lambda c: c.data == 'admin_stats')
async def admin_stats(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    revenue, total_customers, total_orders = get_revenue_stats()
    all_orders = get_all_orders()
    text = "📊 *СТАТИСТИКА МАГАЗИНА*\n\n"
    text += f"💰 Общий доход: {revenue} руб.\n"
    text += f"👥 Всего клиентов: {total_customers}\n"
    text += f"📦 Всего заказов: {total_orders}\n"
    if total_orders > 0:
        text += f"\n📈 Средний чек: {revenue // total_orders} руб.\n"
    text += f"\n📋 *Последние 5 заказов:*\n"
    for order in all_orders[:5]:
        order_id, user_id, user_name, phone, items, total, status, created_at = order
        text += f"\nЗаказ #{order_id}\n"
        text += f"👤 {user_name}\n"
        text += f"💰 {total} руб.\n"
        text += f"📅 {created_at[:16]}\n"
        text += f"📊 {status}\n"
        text += "───────────\n"
    await callback_query.message.answer(text, parse_mode="Markdown")
    await callback_query.answer()

# ===================== АДМИН-ПАНЕЛЬ: СТАТИСТИКА ПОЛЬЗОВАТЕЛЕЙ =====================
@dp.callback_query(lambda c: c.data == 'admin_user_stats')
async def admin_user_stats(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    
    total_users, buying_users, avg_order, max_order = get_user_stats()
    users = get_all_users()
    
    text = "👥 *СТАТИСТИКА ПОЛЬЗОВАТЕЛЕЙ*\n\n"
    text += f"📊 Всего пользователей: {total_users}\n"
    text += f"🛍 Совершали покупки: {buying_users}\n"
    text += f"💰 Средний чек: {int(avg_order)} руб.\n"
    text += f"🏆 Максимальный заказ: {int(max_order)} руб.\n"
    text += f"\n👤 *Топ покупателей:*\n"
    
    for i, user in enumerate(users[:5], 1):
        user_id, username, first_name, last_name, first_seen, last_seen, orders_count, total_spent = user
        name = first_name or username or f"User_{user_id}"
        text += f"{i}. {name} - {total_spent} руб. ({orders_count} зак.)\n"
    
    text += f"\n📋 Всего пользователей в базе: {len(users)}"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Список всех пользователей", callback_data="users_list_0")],
        [InlineKeyboardButton(text="◀️ Назад в админ-панель", callback_data="back_to_admin_panel")]
    ])
    
    await callback_query.message.answer(text, parse_mode="Markdown", reply_markup=keyboard)
    await callback_query.answer()

@dp.callback_query(lambda c: c.data.startswith('users_list_'))
async def show_users_list(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    
    page = int(callback_query.data.split('_')[2])
    users = get_all_users()
    
    if not users:
        await callback_query.message.answer("📭 Нет пользователей в базе.")
        return
    
    text = "👥 *СПИСОК ПОЛЬЗОВАТЕЛЕЙ*\n\n"
    items_per_page = 5
    start = page * items_per_page
    end = start + items_per_page
    
    for user in users[start:end]:
        user_id, username, first_name, last_name, first_seen, last_seen, orders_count, total_spent = user
        name = first_name or username or f"User_{user_id}"
        text += f"👤 *{name}*\n"
        text += f"🆔 ID: {user_id}\n"
        if username:
            text += f"📱 @{username}\n"
        text += f"💰 Потрачено: {total_spent} руб.\n"
        text += f"📦 Заказов: {orders_count}\n"
        text += f"📅 Последний визит: {last_seen[:16]}\n"
        text += "───────────\n"
    
    text += f"\nСтраница {page + 1} из {(len(users) + items_per_page - 1) // items_per_page}"
    
    await callback_query.message.answer(text, parse_mode="Markdown", reply_markup=get_users_list_keyboard(users, page))
    await callback_query.answer()

@dp.callback_query(lambda c: c.data.startswith('user_detail_'))
async def show_user_detail(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    
    user_id = int(callback_query.data.split('_')[2])
    user_info, orders = get_user_details(user_id)
    
    if not user_info:
        await callback_query.message.answer("❌ Пользователь не найден.")
        return
    
    username, first_name, last_name, first_seen, last_seen = user_info
    name = first_name or username or f"User_{user_id}"
    
    text = f"👤 *ДЕТАЛЬНАЯ ИНФОРМАЦИЯ О ПОЛЬЗОВАТЕЛЕ*\n\n"
    text += f"📛 Имя: {name}\n"
    if last_name:
        text += f"📛 Фамилия: {last_name}\n"
    if username:
        text += f"📱 Username: @{username}\n"
    text += f"🆔 ID: {user_id}\n"
    text += f"📅 Первое посещение: {first_seen[:16]}\n"
    text += f"📅 Последнее посещение: {last_seen[:16]}\n"
    
    if orders:
        total_spent = sum(order[1] for order in orders)
        text += f"\n💰 Всего потрачено: {total_spent} руб.\n"
        text += f"📦 Всего заказов: {len(orders)}\n\n"
        text += f"📋 *История заказов:*\n"
        
        for order in orders[:10]:
            order_id, total, status, created_at = order
            status_emoji = "✅" if status == "completed" else "⏳"
            text += f"\n{status_emoji} Заказ #{order_id}\n"
            text += f"💰 {total} руб.\n"
            text += f"📅 {created_at[:16]}\n"
            text += f"📊 Статус: {status}\n"
    else:
        text += "\n📭 У пользователя нет заказов."
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад к списку пользователей", callback_data="users_list_0")],
        [InlineKeyboardButton(text="◀️ Назад в админ-панель", callback_data="back_to_admin_panel")]
    ])
    
    await callback_query.message.answer(text, parse_mode="Markdown", reply_markup=keyboard)
    await callback_query.answer()

# ===================== АДМИН-ПАНЕЛЬ: ОБНУЛЕНИЕ ДОХОДА =====================
@dp.callback_query(lambda c: c.data == 'admin_reset_revenue')
async def admin_reset_revenue(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    buttons = [
        [InlineKeyboardButton(text="✅ Да, обнулить", callback_data="confirm_reset_revenue")],
        [InlineKeyboardButton(text="❌ Нет", callback_data="back_to_admin_panel")]
    ]
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    await callback_query.message.answer("⚠️ ВНИМАНИЕ! Вы уверены, что хотите обнулить статистику дохода? Это действие необратимо.", reply_markup=keyboard)
    await callback_query.answer()

@dp.callback_query(lambda c: c.data == 'confirm_reset_revenue')
async def confirm_reset_revenue(callback_query: types.CallbackQuery):
    reset_revenue()
    await callback_query.message.answer("✅ Статистика дохода успешно обнулена!", reply_markup=get_admin_panel_keyboard())
    await callback_query.answer()

# ===================== АДМИН-ПАНЕЛЬ: СПИСОК ТОВАРОВ =====================
@dp.callback_query(lambda c: c.data == 'admin_list_products')
async def admin_list_products(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    products = get_products()
    if not products:
        await callback_query.message.answer("📭 Каталог пуст.")
        return
    text = "📋 *Список товаров:*\n\n"
    for product in products:
        product_id, name, price, description, photo_id = product
        text += f"🆔 ID: {product_id}\n"
        text += f"📦 {name}\n"
        text += f"💰 {price} руб.\n"
        text += f"📝 {description[:50]}...\n"
        text += "───────────\n"
    await callback_query.message.answer(text, parse_mode="Markdown")
    await callback_query.answer()

# ===================== НАВИГАЦИОННЫЕ КНОПКИ =====================
@dp.callback_query(lambda c: c.data == 'back_to_catalog')
async def back_to_catalog(callback_query: types.CallbackQuery):
    await show_catalog(callback_query.message)
    await callback_query.answer()

@dp.callback_query(lambda c: c.data == 'back_to_menu')
async def back_to_menu(callback_query: types.CallbackQuery):
    user_id = callback_query.from_user.id
    if is_admin(user_id):
        await callback_query.message.answer("🏠 Главное меню:", reply_markup=get_admin_keyboard())
    else:
        await callback_query.message.answer("🏠 Главное меню:", reply_markup=get_main_keyboard())
    await callback_query.answer()

@dp.callback_query(lambda c: c.data == 'back_to_admin_panel')
async def back_to_admin_panel(callback_query: types.CallbackQuery):
    await callback_query.message.answer("👑 Админ-панель", reply_markup=get_admin_panel_keyboard())
    await callback_query.answer()

@dp.callback_query(lambda c: c.data == 'go_to_admin_panel')
async def go_to_admin_panel(callback_query: types.CallbackQuery):
    if not is_admin(callback_query.from_user.id):
        await callback_query.answer("⛔ Доступ запрещен!")
        return
    await callback_query.message.answer("👑 Админ-панель", reply_markup=get_admin_panel_keyboard())
    await callback_query.answer()

# ===================== ЗАПУСК БОТА =====================
async def main():
    print("🤖 Бот запущен...")
    print(f"✅ Бот успешно запущен! Администраторы: {ADMIN_IDS}")
    print(f"📊 База данных инициализирована")
    print(f"🔄 Функция автоматического восстановления меню активна (без уведомлений)")
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())
