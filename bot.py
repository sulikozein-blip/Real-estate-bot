import asyncio
import logging
import aiosqlite
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from flask import Flask
import threading
import os

app = Flask(__name__)

@app.route("/")
def index():
    return "Bot is alive"

def run_flask():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

threading.Thread(target=run_flask, daemon=True).start()

logging.basicConfig(level=logging.INFO)

TOKEN = "8800078553:AAE6a3zHomzDN6ANcMWU59JCdiy0FOA7EQs"
bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

class AddObject(StatesGroup):
    category = State()
    description = State()
    price = State()
    phone = State()
    link = State()

class SearchObject(StatesGroup):
    name = State()
    phone = State()
    category = State()
    max_price = State()

async def init_db():
    async with aiosqlite.connect("real_estate.db") as db:
        # Таблица объектов недвижимости
        await db.execute("""
            CREATE TABLE IF NOT EXISTS properties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                category TEXT,
                description TEXT,
                price REAL,
                phone TEXT,
                link TEXT
            )
        """)
        # Новая таблица: Заявки / Данные покупателей
        await db.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                buyer_user_id INTEGER,
                buyer_name TEXT,
                buyer_phone TEXT,
                searched_category TEXT,
                max_price REAL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()

def main_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🏠 Добавить объект на продажу")],
            [KeyboardButton(text="🔍 Найти объект")],
            [KeyboardButton(text="📋 Мои объекты")]
        ],
        resize_keyboard=True
    )

def categories_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Квартира"), KeyboardButton(text="Дом")],
            [KeyboardButton(text="Ресторан"), KeyboardButton(text="Коммерция")],
            [KeyboardButton(text="❌ Отмена")]
        ],
        resize_keyboard=True
    )

def cancel_kb():
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Отмена")]],
        resize_keyboard=True
    )

def phone_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📞 Поделиться контактом", request_contact=True)],
            [KeyboardButton(text="❌ Отмена")]
        ],
        resize_keyboard=True
    )

# --- ОБРАБОТКА ОТМЕНЫ ---
@dp.message(F.text == "❌ Отмена")
async def cancel_handler(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer("Действие отменено.", reply_markup=main_kb())

# --- СТАРТ ---
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Добро пожаловать в агентство недвижимости!\nВыберите действие в меню ниже:",
        reply_markup=main_kb()
    )

# --- ДОБАВЛЕНИЕ ОБЪЕКТА (ПРОДАВЕЦ) ---
@dp.message(F.text == "🏠 Добавить объект на продажу")
async def start_add_object(message: types.Message, state: FSMContext):
    await state.set_state(AddObject.category)
    await message.answer("Выберите тип объекта:", reply_markup=categories_kb())

@dp.message(AddObject.category)
async def process_category(message: types.Message, state: FSMContext):
    await state.update_data(category=message.text)
    await state.set_state(AddObject.description)
    await message.answer(
        "Введите краткое описание объекта (например, 'Ресторан в центре, 150 кв.м'):",
        reply_markup=cancel_kb()
    )

@dp.message(AddObject.description)
async def process_desc(message: types.Message, state: FSMContext):
    await state.update_data(description=message.text)
    await state.set_state(AddObject.price)
    await message.answer("Укажите стоимость (числом):", reply_markup=cancel_kb())

@dp.message(AddObject.price)
async def process_price(message: types.Message, state: FSMContext):
    text = message.text.lower()
    for currency in ["$", "usd", "eur", "azn", "rub", "руб", "евро", "доллар", "тг", "грн", " "]:
        text = text.replace(currency, "")
    text = text.strip()

    try:
        price = float(text)
        await state.update_data(price=price)
        await state.set_state(AddObject.phone)
        await message.answer("Введите ваш номер телефона или нажмите кнопку ниже:", reply_markup=phone_kb())
    except ValueError:
        await message.answer("Пожалуйста, введите корректную цену числом.")

@dp.message(AddObject.phone)
async def process_phone(message: types.Message, state: FSMContext):
    phone = message.contact.phone_number if message.contact else message.text
    await state.update_data(phone=phone)
    await state.set_state(AddObject.link)
    await message.answer("Укажите ссылку на объект (или напишите '-'):", reply_markup=cancel_kb())

@dp.message(AddObject.link)
async def process_link(message: types.Message, state: FSMContext):
    data = await state.get_data()
    link = message.text

    async with aiosqlite.connect("real_estate.db") as db:
        await db.execute(
            "INSERT INTO properties (user_id, category, description, price, phone, link) VALUES (?, ?, ?, ?, ?, ?)",
            (message.from_user.id, data['category'], data['description'], data['price'], data['phone'], link)
        )
        await db.commit()

    await state.clear()
    await message.answer("✅ Ваш объект успешно добавлен в базу!", reply_markup=main_kb())

# --- ПОИСК ОБЪЕКТА (ПОКУПАТЕЛЬ С СБОРОМ ДАННЫХ) ---
@dp.message(F.text == "🔍 Найти объект")
async def start_search_object(message: types.Message, state: FSMContext):
    await state.set_state(SearchObject.name)
    await message.answer("Для поиска объектов, пожалуйста, укажите ваше имя:", reply_markup=cancel_kb())

@dp.message(SearchObject.name)
async def process_search_name(message: types.Message, state: FSMContext):
    await state.update_data(buyer_name=message.text)
    await state.set_state(SearchObject.phone)
    await message.answer(
        "Укажите ваш номер телефона для связи (или нажмите кнопку ниже):",
        reply_markup=phone_kb()
    )

@dp.message(SearchObject.phone)
async def process_search_phone(message: types.Message, state: FSMContext):
    phone = message.contact.phone_number if message.contact else message.text
    await state.update_data(buyer_phone=phone)
    
    await state.set_state(SearchObject.category)
    await message.answer("Какая категория объекта вас интересует?", reply_markup=categories_kb())

@dp.message(SearchObject.category)
async def search_obj_cat(message: types.Message, state: FSMContext):
    await state.update_data(category=message.text)
    await state.set_state(SearchObject.max_price)
    await message.answer("Укажите ваш максимальный бюджет (можно с указанием валюты):", reply_markup=cancel_kb())

@dp.message(SearchObject.max_price)
async def search_obj_price(message: types.Message, state: FSMContext):
    text = message.text.lower()
    for currency in ["$", "usd", "eur", "azn", "rub", "руб", "евро", "доллар", "тг", "грн", " "]:
        text = text.replace(currency, "")
    text = text.strip()

    try:
        max_price = float(text)
        data = await state.get_data()
        
        buyer_name = data['buyer_name']
        buyer_phone = data['buyer_phone']
        category = data['category']

        # 1. Сохраняем контакты покупателя и его запрос в таблицу заявки (leads)
        async with aiosqlite.connect("real_estate.db") as db:
            await db.execute(
                "INSERT INTO leads (buyer_user_id, buyer_name, buyer_phone, searched_category, max_price) VALUES (?, ?, ?, ?, ?)",
                (message.from_user.id, buyer_name, buyer_phone, category, max_price)
            )
            await db.commit()

            # 2. Получаем подходящие объекты из базы
            async with db.execute(
                "SELECT user_id, category, description, price, phone, link FROM properties WHERE category = ? AND price <= ?",
                (category, max_price)
            ) as cursor:
                results = await cursor.fetchall()

        if not results:
            await message.answer("Подходящих объектов пока не найдено. Мы сохранили ваш запрос и свяжемся с вами, когда появится подходящий вариант!", reply_markup=main_kb())
        else:
            await message.answer(f"Найдено объектов: {len(results)}")
            for item in results:
                owner_id, cat, desc, price, phone, link = item
                res_text = (
                    f"🏢 **Тип:** {cat}\n"
                    f"📝 **Описание:** {desc}\n"
                    f"💰 **Цена:** {price}\n"
                    f"📞 **Телефон:** {phone}\n"
                    f"🔗 **Ссылка:** {link}"
                )
                await message.answer(res_text, parse_mode="Markdown")

                # 3. Отправляем уведомление продавцу (если залогинен в боте)
                try:
                    notify_text = (
                        f"🔔 **Новый запрос на ваш объект!**\n\n"
                        f"Пользователь интересуется категорией **{category}** с бюджетом до **{max_price}**.\n"
                        f"👤 **Имя покупателя:** {buyer_name}\n"
                        f"📞 **Телефон покупателя:** {buyer_phone}"
                    )
                    await bot.send_message(owner_id, notify_text, parse_mode="Markdown")
                except Exception:
                    pass  # Если продавец заблокировал бота, пропускаем отправку

            await message.answer("Поиск завершен.", reply_markup=main_kb())

        await state.clear()
    except ValueError:
        await message.answer("Пожалуйста, введите числовое значение бюджета (например: 50000 или 50000 $).")

# --- МОИ ОБЪЕКТЫ ---
@dp.message(F.text == "📋 Мои объекты")
async def my_objects(message: types.Message):
    async with aiosqlite.connect("real_estate.db") as db:
        async with db.execute(
            "SELECT id, category, description, price FROM properties WHERE user_id = ?",
            (message.from_user.id,)
        ) as cursor:
            results = await cursor.fetchall()

    if not results:
        await message.answer("У вас пока нет опубликованных объектов.", reply_markup=main_kb())
        return

    await message.answer("Ваши добавленные объекты:")
    for item in results:
        obj_id, cat, desc, price = item
        text = f"🆔 **ID:** {obj_id}\n🏢 **Тип:** {cat}\n📝 **Описание:** {desc}\n💰 **Цена:** {price}"
        delete_btn = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="🗑 Удалить", callback_data=f"del_{obj_id}")]]
        )
        await message.answer(text, parse_mode="Markdown", reply_markup=delete_btn)

@dp.callback_query(F.data.startswith("del_"))
async def delete_object(callback: types.CallbackQuery):
    obj_id = int(callback.data.split("_")[1])
    async with aiosqlite.connect("real_estate.db") as db:
        await db.execute("DELETE FROM properties WHERE id = ? AND user_id = ?", (obj_id, callback.from_user.id))
        await db.commit()
    
    await callback.answer("Объект удален!")
    await callback.message.delete()

# --- ЗАПУСК ---
async def main():
    await init_db()
    print("Бот запущен и база данных готова!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
