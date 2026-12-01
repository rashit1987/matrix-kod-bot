import asyncio
import logging
import os
import re
import sqlite3
from datetime import datetime
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LabeledPrice,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
)
from openai import AsyncOpenAI

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
VSEGPT_API_KEY = os.getenv("VSEGPT_API_KEY", "").strip()
DREAMCATCHERS_URL = os.getenv(
    "DREAMCATCHERS_CHANNEL_URL",
    "https://" + "vetkasnov." + "ru",
).strip()
TARO_BOT_URL = "https://" + "t." + "me/taro_snov_bot"

ADMIN_IDS = {610828745, 1273001338, 400463365}

session = AiohttpSession(timeout=20)
bot = Bot(token=BOT_TOKEN, session=session)
dp = Dispatcher()
ai_client = AsyncOpenAI(
    api_key=VSEGPT_API_KEY,
    base_url="https://" + "api." + "vsegpt." + "ru/v1",
    timeout=60.0,
)

DATA_DIR = os.getenv("DATA_DIR", ".").strip() or "."
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "matrix_bot.db")
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()
cursor.execute(
    "CREATE TABLE IF NOT EXISTS users ("
    "user_id INTEGER PRIMARY KEY, "
    "username TEXT, "
    "birth_date TEXT DEFAULT '', "
    "last_daily_date TEXT DEFAULT '', "
    "paid_readings INTEGER DEFAULT 0, "
    "free_intro_used INTEGER DEFAULT 0)"
)
conn.commit()

ARCANA_NAMES = {
    1: "I Маг", 2: "II Верховная Жрица", 3: "III Императрица", 4: "IV Император",
    5: "V Иерофант", 6: "VI Влюблённые", 7: "VII Колесница", 8: "VIII Справедливость",
    9: "IX Отшельник", 10: "X Колесо Фортуны", 11: "XI Сила", 12: "XII Повешенный",
    13: "XIII Смерть", 14: "XIV Умеренность", 15: "XV Дьявол", 16: "XVI Башня",
    17: "XVII Звезда", 18: "XVIII Луна", 19: "XIX Солнце", 20: "XX Страшный Суд",
    21: "XXI Мир", 22: "XXII Шут",
}
def r22(n: int) -> int:
    n = abs(int(n))
    while n > 22:
        n = sum(int(d) for d in str(n))
    return 22 if n == 0 else n


def r9(n: int) -> int:
    n = abs(int(n))
    while n > 9:
        n = sum(int(d) for d in str(n))
    return n


def parse_date_str(text: str) -> tuple[int, int, int] | None:
    m = re.search(r"\b(\d{1,2})[./\-](\d{1,2})[./\-](\d{4})\b", (text or "").strip())
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1920 <= y <= 2026):
        return None
    try:
        datetime(y, mo, d)
        return d, mo, y
    except ValueError:
        return None


def calc_pythagoras(d: int, mo: int, y: int) -> dict:
    raw_digits = f"{d}{mo}{y}".replace("0", "")
    w1 = sum(int(ch) for ch in raw_digits)
    w2 = r9(w1)
    first_nonzero = int(next(iter(raw_digits), "1"))
    w3 = abs(w1 - 2 * first_nonzero)
    w4 = r9(w3)
    all_str = f"{raw_digits}{w1}{w2}{w3}{w4}"
    cells = {str(i): (str(i) * all_str.count(str(i)) or "пусто") for i in range(1, 10)}
    return {"life_path": w2, "work_nums": f"{w1}, {w2}, {w3}, {w4}", "cells": cells}


def calc_matrix(d: int, mo: int, y: int) -> dict:
    A = r22(d)
    B = r22(mo)
    C = r22(sum(int(ch) for ch in str(y)))
    D = r22(A + B + C)
    E = r22(A + B + C + D)
    F, G, H, I = r22(A + B), r22(B + C), r22(C + D), r22(D + A)

    k_mid = r22(E + D)
    karmic_tail = f"{k_mid} — {r22(k_mid + D)} — {D}"

    t_low = r22(B + E)
    talents_triad = f"{B} — {r22(B + t_low)} — {t_low}"

    rel_entry, fin_entry = r22(E + D), r22(E + C)
    bal_mid = r22(rel_entry + fin_entry)
    love_money_line = f"{rel_entry} — {r22(rel_entry + bal_mid)} — {bal_mid} — {r22(bal_mid + fin_entry)} — {fin_entry}"

    a1, b1 = r22(A + E), r22(B + E)
    a2, b2 = r22(A + a1), r22(B + b1)
    chakras = [
        ("Сахасрара (ясность ума, нервы)", f"{A} — {B} — {r22(A + B)}"),
        ("Аджна (интуиция, фокус, зрение)", f"{a2} — {b2} — {r22(a2 + b2)}"),
        ("Вишудха (самовыражение, горло)", f"{a1} — {b1} — {r22(a1 + b1)}"),
        ("Анахата (эмоции, сердце)", f"{r22(a1 + E)} — {r22(b1 + E)} — {r22(r22(a1 + E) + r22(b1 + E))}"),
        ("Манипура (воля, статус, ЖКТ)", f"{E} — {E} — {r22(E + E)}"),
        ("Свадхистана (удовольствие, ресурс)", f"{r22(C + E)} — {r22(D + E)} — {r22(r22(C + E) + r22(D + E))}"),
        ("Муладхара (опора, тело)", f"{C} — {D} — {r22(C + D)}"),
    ]

    age = datetime.now().year - y
    octa_keys = list(range(0, 80, 10))
    octa_vals = [A, F, B, G, C, H, D, I]
    idx = min(max(age // 10, 0), 7)
    next_idx = (idx + 1) % 8
    v_cur = next(val for i, val in enumerate(octa_vals) if i == idx)
    v_next = next(val for i, val in enumerate(octa_vals) if i == next_idx)
    year_energy = r22(v_cur + v_next) if (age % 10) >= 4 else v_cur

    return {
        "date": f"{d:02d}.{mo:02d}.{y}",
        "A": A, "B": B, "C": C, "D": D, "E": E, "F": F, "G": G, "H": H, "I": I,
        "karmic_tail": karmic_tail, "talents_triad": talents_triad, "love_money_line": love_money_line,
        "chakras": chakras, "age": age, "year_energy": year_energy,
        "octa_str": ", ".join(f"{k}л:{v}" for k, v in zip(octa_keys, octa_vals)),
        "pyth": calc_pythagoras(d, mo, y),
    }


def calc_compatibility(m1: dict, m2: dict) -> dict:
    cA, cB = r22(m1.get("A") + m2.get("A")), r22(m1.get("B") + m2.get("B"))
    cC, cD = r22(m1.get("C") + m2.get("C")), r22(m1.get("D") + m2.get("D"))
    cE = r22(m1.get("E") + m2.get("E"))
    cTail = f"{r22(cE + cD)} — {r22(r22(cE + cD) + cD)} — {cD}"
    cMoney = f"{r22(cE + cD)} — {r22(r22(cE + cD) + r22(cE + cC))} — {r22(cE + cC)}"
    return {"cA": cA, "cB": cB, "cC": cC, "cD": cD, "cE": cE, "cTail": cTail, "cMoney": cMoney}


def format_matrix_summary(m: dict) -> str:
    chakras_txt = "\n".join(f"  • {name}: {vals}" for name, vals in m.get("chakras"))
    pyth = m.get("pyth")
    p_cells = ", ".join(f"{k}:({v})" for k, v in pyth.get("cells").items())
    return (
        f"Дата рождения: {m.get('date')} (полных лет: {m.get('age')})\n"
        f"• Личный квадрат: {m.get('A')} ({ARCANA_NAMES.get(m.get('A'))}) — {m.get('B')} ({ARCANA_NAMES.get(m.get('B'))}) — {m.get('C')} ({ARCANA_NAMES.get(m.get('C'))}) — {m.get('D')} ({ARCANA_NAMES.get(m.get('D'))}) | Центр: {m.get('E')} ({ARCANA_NAMES.get(m.get('E'))})\n"
        f"• Родовые углы: {m.get('F')} — {m.get('G')} — {m.get('H')} — {m.get('I')}\n"
        f"• Кармический хвост: {m.get('karmic_tail')} | Триада талантов: {m.get('talents_triad')}\n"
        f"• 5-точечная линия Любви и Денег: {m.get('love_money_line')}\n"
        f"• Внешний круг: {m.get('octa_str')} | Текущий период ({m.get('age')} лет): {m.get('year_energy')} ({ARCANA_NAMES.get(m.get('year_energy'))})\n"
        f"• Карта здоровья (7 чакр):\n{chakras_txt}\n"
        f"• Квадрат Пифагора: Число пути = {pyth.get('life_path')} | Ячейки: {p_cells}"
    )
class MatrixForm(StatesGroup):
    waiting_own_date = State()
    waiting_partner_date = State()
    waiting_custom_date = State()
    waiting_followup_q = State()


MENU_BUTTONS = {
    "🎁 Мой код дня (Бесплатно • 1 раз в день)", "🧬 Код личности и Здоровье", "💰 Деньги и таланты",
    "💑 Совместимость пары", "📅 Прогноз и удачные дни", "💳 Баланс и пакеты",
    "🕸 Ловцы снов", "🔮 Таро и Сны",
}


def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎁 Мой код дня (Бесплатно • 1 раз в день)")],
            [KeyboardButton(text="🧬 Код личности и Здоровье"), KeyboardButton(text="💰 Деньги и таланты")],
            [KeyboardButton(text="💑 Совместимость пары"), KeyboardButton(text="📅 Прогноз и удачные дни")],
            [KeyboardButton(text="💳 Баланс и пакеты"), KeyboardButton(text="🕸 Ловцы снов"), KeyboardButton(text="🔮 Таро и Сны")],
        ],
        resize_keyboard=True,
    )


def buy_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Изменить мою дату рождения", callback_data="change_own_date")],
            [InlineKeyboardButton(text="🔮 1 полный разбор (+2 вопроса) — 100 ⭐", callback_data="mbuy_1")],
            [InlineKeyboardButton(text="✨ Пакет «3 разбора» — 250 ⭐", callback_data="mbuy_3")],
            [InlineKeyboardButton(text="🌟 Пакет «Вся семья / 7 разборов» — 500 ⭐", callback_data="mbuy_7")],
            [InlineKeyboardButton(text="🟣 Пополнить ⭐ через Kupikod (Карта / СБП)", url="https://" + "kupikod." + "com" + "/console/telegram")],
        ]
    )


def cancel_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")]])


def forecast_choice_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📆 Прогноз на этот месяц (1 разбор)", callback_data="run_forecast_month")],
            [InlineKeyboardButton(text="🗓 Прогноз на год жизни по кругу (1 разбор)", callback_data="run_forecast_year")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="m_cancel")],
        ]
    )


def followup_keyboard(left_q: int):
    if left_q <= 0:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=f"💬 Уточняющий вопрос ({left_q} из 2)", callback_data="ask_followup")]]
    )


def get_user_row(user_id: int) -> tuple[str, str, int, int]:
    cursor.execute("SELECT birth_date, last_daily_date, paid_readings, free_intro_used FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        return "", "", 0, 0
    bdate, ldaily, paid, intro = row
    return bdate or "", ldaily or "", paid or 0, intro or 0


def spend_balance(user_id: int) -> bool:
    if user_id in ADMIN_IDS:
        return True
    _, _, bal, _ = get_user_row(user_id)
    if bal <= 0:
        return False
    cursor.execute("UPDATE users SET paid_readings = MAX(0, paid_readings - 1) WHERE user_id = ?", (user_id,))
    conn.commit()
    return True


def refund_balance(user_id: int):
    if user_id in ADMIN_IDS:
        return
    cursor.execute("UPDATE users SET paid_readings = COALESCE(paid_readings, 0) + 1 WHERE user_id = ?", (user_id,))
    conn.commit()


async def generate_ai_report(topic_instruction: str, math_data: str, max_chars: int = 1900) -> str:
    system_prompt = (
        "Ты — предельно конкретный, прикладной аналитик по Матрице судьбы и Квадрату Пифагора. "
        "Твой стиль — сухая, чёткая, бьющая прямо в цель выжимка жизненных фактов без малейшей «воды», философии и красивых метафор. "
        "ЖЕЛЕЗНЫЕ ПРАВИЛА ФОРМАТА (СТРОГО):\n"
        "1. Запрещены общие абстрактные фразы вроде «искать внутренний баланс», «раскрывать потенциал», «энергия трансформации». Пиши только конкретные бытовые, рабочие и поведенческие факты (как человек думает, реагирует на стресс, зарабатывает, ссорится и тратит).\n"
        "2. Каждый смысловой блок оформляй строго по 3 коротким строкам:\n"
        "• В плюсе: (1–2 конкретных факта, в чём твоя сила)\n"
        "• В минусе (ловушка): (1–2 конкретных сценария, где ты сам себе мешаешь или сливаешь ресурс)\n"
        "• Что делать: (1 прямое, понятное действие без лирики)\n"
        "3. Используй ТОЛЬКО переданные в расчёте числа и арканы. Обращайся на «ты» гендерно-нейтрально (избегай слов в мужском или женском роде).\n"
        "4. В теме здоровья говори только о конкретных бытовых привычках, стрессе и режиме сна/отдыха — без диагнозов.\n"
        f"Пиши короткими рублеными фразами с эмодзи, без звёздочек (**) и решёток (#), строго до {max_chars} символов."
    )
    resp = await ai_client.chat.completions.create(
        model="deepseek/deepseek-v4.1-flash-1017-alt-lowcost",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Задача:\n{topic_instruction}\n\nРасчёт:\n{math_data}"},
        ],
        temperature=0.6,
        presence_penalty=0.2,
        frequency_penalty=0.3,
    )
    cleaned = re.sub(r"^#+\s*", "", next(iter(resp.choices)).message.content, flags=re.MULTILINE).replace("**", "").strip()
    return cleaned[:3800]


async def generate_followup_answer(report_context: str, question: str) -> str:
    system_prompt = (
        "Ты — предельно конкретный аналитик по Матрице судьбы и нумерологии. Ответь на уточняющий вопрос короткими, чёткими фактами без воды и общих фраз, опираясь на цифры из разбора. "
        "Обращайся на «ты» гендерно-нейтрально, без звёздочек и решёток, без медицинских диагнозов, до 1100 символов."
    )
    resp = await ai_client.chat.completions.create(
        model="deepseek/deepseek-v4.1-flash-1017-alt-lowcost",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Контекст:\n{report_context[:2500]}\n\nВопрос:\n{question}"},
        ],
        temperature=0.6,
        presence_penalty=0.2,
        frequency_penalty=0.3,
    )
    cleaned = re.sub(r"^#+\s*", "", next(iter(resp.choices)).message.content, flags=re.MULTILINE).replace("**", "").strip()
    return cleaned[:3800]
def welcome_text(user_id: int) -> str:
    bdate, _, bal, _ = get_user_row(user_id)
    bal_label = "Безлимит (Админ)" if user_id in ADMIN_IDS else f"{bal} шт."
    date_line = f"📅 Твоя дата в памяти бота: {bdate}" if bdate else "📅 Дата рождения пока не указана"
    return (
        "🔢 Добро пожаловать в ИИ-Нумеролог и Матрицу Судьбы!\n\n"
        "Я считаю Матрицу 22 арканов и Квадрат Пифагора по точным формулам и выдаю чёткий разбор без «воды»:\n"
        "• 🎁 Бесплатный экспресс-портрет при первом вводе даты рождения;\n"
        "• 🎁 «Мой код дня» — личный навигатор на каждый день бесплатно (1 раз в сутки);\n"
        "• 🧬 Код личности и здоровья, финансы, совместимость пары и прогноз на год для себя или близких (+ 2 уточняющих вопроса после каждого разбора).\n\n"
        f"{date_line}\n"
        f"💳 Баланс разборов: {bal_label}\n\n"
        "ℹ️ Разборы носят развлекательно-рекомендательный характер и не заменяют консультацию врача, юриста или финансового специалиста."
    )


@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, username, birth_date, last_daily_date, paid_readings, free_intro_used) VALUES (?, ?, '', '', 0, 0)",
        (message.from_user.id, message.from_user.username),
    )
    conn.commit()
    bdate, _, _, _ = get_user_row(message.from_user.id)
    start_kb = (
        InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text=f"🔄 Изменить мою дату ({bdate})", callback_data="change_own_date")]]
        )
        if bdate
        else None
    )
    await message.answer(welcome_text(message.from_user.id), reply_markup=main_keyboard())
    if start_kb:
        await message.answer("⚙️ Управление профилем:", reply_markup=start_kb)
    if not bdate:
        await message.answer("✍️ Введи свою дату рождения в формате ДД.ММ.ГГГГ (например, 05.09.1989) 👇")
        await state.set_state(MatrixForm.waiting_own_date)


@dp.callback_query(F.data == "m_cancel")
async def cb_cancel(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer("Отменено")
    await state.clear()
    await callback.message.edit_text("👌 Действие отменено. Выбирай нужный раздел в меню внизу 👇")


@dp.callback_query(F.data == "change_own_date")
async def cb_change_own_date(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await callback.message.answer(
        "📅 Введи свою правильную дату рождения в формате ДД.ММ.ГГГГ (например, 05.09.1989) — я обновлю её в профиле 👇",
        reply_markup=cancel_keyboard(),
    )
    await state.set_state(MatrixForm.waiting_own_date)


@dp.message(MatrixForm.waiting_own_date, ~F.text.in_(MENU_BUTTONS))
async def process_own_date(message: types.Message, state: FSMContext):
    parsed = parse_date_str(message.text or "")
    if not parsed:
        await message.answer("❌ Напиши дату строго в формате ДД.ММ.ГГГГ (например, 14.07.1994):", reply_markup=cancel_keyboard())
        return
    await state.clear()
    d, mo, y = parsed
    bdate_str = f"{d:02d}.{mo:02d}.{y}"
    _, _, _, intro_used = get_user_row(message.from_user.id)
    cursor.execute("UPDATE users SET birth_date = ? WHERE user_id = ?", (bdate_str, message.from_user.id))
    conn.commit()

    if intro_used == 0 or message.from_user.id in ADMIN_IDS:
        wait_msg = await message.answer(f"🔢 Считаю твою Матрицу и Квадрат Пифагора для {bdate_str}...")
        try:
            m = calc_matrix(d, mo, y)
            report = await generate_ai_report(
                "Сделай конкретный бесплатный экспресс-портрет: 1) Главная черта характера; 2) Главный козырь в работе и деньгах; 3) Главная ловушка, где сливаешь силы.",
                format_matrix_summary(m),
                max_chars=1200,
            )
            cursor.execute("UPDATE users SET free_intro_used = 1 WHERE user_id = ?", (message.from_user.id,))
            conn.commit()
            await wait_msg.edit_text(f"✨ ТВОЙ ЭКСПРЕСС-ПОРТРЕТ ({bdate_str})\n\n{report}")
        except Exception as e:
            await wait_msg.edit_text(f"✅ Дата {bdate_str} сохранена! (Сбой сети: {e})")
    else:
        await message.answer(f"✅ Дата рождения обновлена на {bdate_str}!", reply_markup=main_keyboard())


@dp.message(F.text == "💳 Баланс и пакеты")
async def show_balance(message: types.Message, state: FSMContext):
    await state.clear()
    bdate, _, bal, _ = get_user_row(message.from_user.id)
    bal_label = "Безлимит (Админ)" if message.from_user.id in ADMIN_IDS else f"{bal} шт."
    await message.answer(
        f"💳 Твой баланс: {bal_label}\n📅 Сохранённая дата: {bdate or 'не указана'}\n\n"
        "• 🎁 «Мой код дня» — бесплатно 1 раз в сутки;\n"
        "• Любой глубокий разбор (для себя или другого человека) = 1 разбор с баланса + 2 уточняющих вопроса.\n\n"
        "🐣 Как пополнить ⭐ за 30 секунд без регистрации:\n"
        "1️⃣ Скопируй свой никнейм в Telegram (без @).\n"
        "2️⃣ Нажми «🟣 Пополнить ⭐ через Kupikod» ниже, вставь ник и оплати картой РФ или СБП.\n"
        "3️⃣ Выбери пакет ниже 👇\n\n"
        "⚠️ Мы не являемся владельцами сторонних платёжных площадок (включая Kupikod) и не несём ответственности за их работу.",
        reply_markup=buy_keyboard(),
    )


@dp.callback_query(F.data.startswith("mbuy_"))
async def process_buy(callback: types.CallbackQuery):
    await callback.answer()
    pack = callback.data.replace("mbuy_", "")
    tariffs = {
        "1": ("1 полный разбор Матрицы (+2 вопроса)", "Глубокий разбор + 2 уточняющих вопроса", 100, "m_pack_1"),
        "3": ("Пакет «3 разбора Матрицы»", "3 полных разбора на себя, партнёра и прогноз", 250, "m_pack_3"),
        "7": ("Пакет «Вся семья / 7 разборов»", "7 полных разборов на всю семью", 500, "m_pack_7"),
    }
    if pack not in tariffs:
        return
    title, desc, amount, payload = tariffs.get(pack)
    await callback.message.answer_invoice(
        title=title, description=desc, prices=[LabeledPrice(label=title, amount=amount)],
        provider_token="", payload=payload, currency="XTR",
    )


@dp.pre_checkout_query()
async def pre_checkout(pre_checkout_q: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_q.id, ok=True)


@dp.message(F.successful_payment)
async def successful_payment(message: types.Message):
    add_map = {"m_pack_1": 1, "m_pack_3": 3, "m_pack_7": 7}
    added = add_map.get(message.successful_payment.invoice_payload, 0)
    stars_paid = message.successful_payment.total_amount
    cursor.execute("UPDATE users SET paid_readings = COALESCE(paid_readings, 0) + ? WHERE user_id = ?", (added, message.from_user.id))
    conn.commit()
    _, _, new_bal, _ = get_user_row(message.from_user.id)
    await message.answer(f"✨ Оплата прошла успешно! Начислено: +{added}. Баланс: {new_bal} шт.", reply_markup=main_keyboard())
    uname = f"@{message.from_user.username}" if message.from_user.username else "без ника"
    for notify_id in (610828745, 1273001338):
        try:
            await bot.send_message(notify_id, f"💰 Оплата в Нумерологии: {uname} (ID: {message.from_user.id}) -> +{added} разборов за {stars_paid} ⭐")
        except Exception:
            pass
@dp.message(F.text == "🕸 Ловцы снов")
async def show_dreamcatchers(message: types.Message, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🛍 Открыть витрину ловцов снов", url=DREAMCATCHERS_URL)]])
    await message.answer(
        "🕸 АВТОРСКИЕ ЛОВЦЫ СНОВ РУЧНОЙ РАБОТЫ\n\n"
        "Каждый ловец плетётся вручную на натуральных лесных ветках с подбором камней и перьев. "
        "Посмотреть готовые работы, размеры и цены можно на витрине мастерской 👇",
        reply_markup=kb,
    )


@dp.message(F.text == "🔮 Таро и Сны")
async def show_taro_promo(message: types.Message, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔮 Перейти в Таро и Сны с ИИ", url=TARO_BOT_URL)]])
    await message.answer(
        "🔮 НУЖЕН ОТВЕТ НА КОНКРЕТНУЮ СИТУАЦИЮ ИЛИ СОН?\n\n"
        "В нашем втором боте работают мгновенные расклады Таро и двухшаговое толкование снов (1-й сон бесплатно) 👇",
        reply_markup=kb,
    )


async def ensure_birth_date(message: types.Message, state: FSMContext, user_id: int | None = None) -> tuple[int, int, int] | None:
    uid = user_id or message.from_user.id
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, username, birth_date, last_daily_date, paid_readings, free_intro_used) VALUES (?, ?, '', '', 0, 0)",
        (uid, message.from_user.username if not user_id else None),
    )
    conn.commit()
    bdate, _, _, _ = get_user_row(uid)
    parsed = parse_date_str(bdate)
    if not parsed:
        await message.answer("📅 Сначала напиши свою дату рождения в формате ДД.ММ.ГГГГ (например, 05.09.1989) 👇", reply_markup=cancel_keyboard())
        await state.set_state(MatrixForm.waiting_own_date)
        return None
    return parsed


@dp.message(F.text == "🎁 Мой код дня (Бесплатно • 1 раз в день)")
async def daily_code(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    parsed = await ensure_birth_date(message, state, user_id=uid)
    if not parsed:
        return
    today_str = datetime.now().strftime("%Y-%m-%d")
    _, last_daily, _, _ = get_user_row(uid)
    if last_daily == today_str and uid not in ADMIN_IDS:
        await message.answer("🌙 Твой персональный Код дня на сегодня уже открыт (1 раз в сутки). Возвращайся завтра или выбери полный разбор 👇", reply_markup=buy_keyboard())
        return

    d, mo, y = parsed
    now = datetime.now()
    m = calc_matrix(d, mo, y)
    day_arc = r22(m.get("A") + r22(now.day) + r22(now.month) + r22(sum(int(ch) for ch in str(now.year))))
    wait_msg = await message.answer("🌅 Считаю твой личный Код сегодняшнего дня...")
    try:
        math_txt = (
            f"Дата рождения: {m.get('date')} | Характер: {m.get('A')} ({ARCANA_NAMES.get(m.get('A'))}), "
            f"Центр: {m.get('E')} ({ARCANA_NAMES.get(m.get('E'))}) | Сегодня: {now.strftime('%d.%m.%Y')} | Аркан дня: {day_arc} ({ARCANA_NAMES.get(day_arc)})"
        )
        report = await generate_ai_report(
            "Дай короткий, конкретный «Код дня» на сегодня (без воды): 1) На что сделать упор сегодня; 2) Где можно ошибиться или поссориться; 3) Одно точное действие на день.",
            math_txt, max_chars=950,
        )
        cursor.execute("UPDATE users SET last_daily_date = ? WHERE user_id = ?", (today_str, uid))
        conn.commit()
        await wait_msg.edit_text(f"🎁 ТВОЙ КОД ДНЯ НА {now.strftime('%d.%m.%Y')}\n\n{report}")
    except Exception as e:
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), попробуй ещё раз.")


async def run_paid_report(message: types.Message, state: FSMContext, title: str, prompt_task: str, math_txt: str, user_id: int | None = None):
    uid = user_id or message.from_user.id
    if not spend_balance(uid):
        await message.answer("🌙 На балансе 0 разборов. Выбери подходящий пакет ниже 👇", reply_markup=buy_keyboard())
        return
    wait_msg = await message.answer(f"🕯 Формирую отчёт «{title}» по точным цифрам...")
    try:
        report = await generate_ai_report(prompt_task, math_txt, max_chars=1900)
        full_text = f"{title}\n\n{report}"
        await state.update_data(last_report=full_text, followups_left=2)
        await wait_msg.edit_text(full_text, reply_markup=followup_keyboard(2))
    except Exception as e:
        refund_balance(uid)
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), разбор возвращён на баланс.")
def target_choice_keyboard(action_code: str, bdate: str, user_id: int) -> InlineKeyboardMarkup:
    cost_tag = "Безлимит" if user_id in ADMIN_IDS else "1 разбор"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"👤 Для себя ({bdate}) — {cost_tag}", callback_data=f"go_{action_code}_self")],
            [InlineKeyboardButton(text=f"👥 Для другого человека — {cost_tag}", callback_data=f"go_{action_code}_other")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )


async def execute_action_for_date(message: types.Message, state: FSMContext, action_code: str, parsed: tuple[int, int, int], uid: int):
    m = calc_matrix(*parsed)
    if action_code == "full":
        task = (
            "Разбери по фактам (В плюсе / В минусе / Что делать): 1) Характер и точка комфорта (Личный квадрат и центр); "
            "2) Главные грабли (Кармический хвост и Родовые углы); 3) Сильные и слабые стороны по Квадрату Пифагора; 4) Где тело копит стресс по 7 чакрам."
        )
        await run_paid_report(message, state, f"🧬 КОД ЛИЧНОСТИ И ЗДОРОВЬЕ ({m.get('date')})", task, format_matrix_summary(m), user_id=uid)
    elif action_code == "money":
        task = (
            "Разбери по фактам (В плюсе / В минусе / Что делать): 1) Главная Триада талантов и на чём зарабатывать; "
            "2) 5-точечная линия Любви и Денег (что тормозит доход); 3) Идеальный формат работы; 4) 3 конкретных шага для роста денег."
        )
        await run_paid_report(message, state, f"💰 ДЕНЬГИ И ТАЛАНТЫ ({m.get('date')})", task, format_matrix_summary(m), user_id=uid)
    elif action_code == "forecast":
        await state.update_data(target_date=m.get("date"))
        await message.answer(
            f"📅 Выбери формат прогноза для даты {m.get('date')} (спишется 1 разбор + 2 уточняющих вопроса) 👇",
            reply_markup=forecast_choice_keyboard(),
        )


@dp.message(F.text.in_({"🧬 Код личности и Здоровье", "💰 Деньги и таланты", "📅 Прогноз и удачные дни"}))
async def ask_report_target(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    parsed = await ensure_birth_date(message, state, user_id=uid)
    if not parsed:
        return
    bdate = f"{parsed[0]:02d}.{parsed[1]:02d}.{parsed[2]}"
    code_map = {
        "🧬 Код личности и Здоровье": ("full", "🧬 Код личности и Здоровье"),
        "💰 Деньги и таланты": ("money", "💰 Деньги и таланты"),
        "📅 Прогноз и удачные дни": ("forecast", "📅 Прогноз и удачные дни"),
    }
    code, label = code_map.get(message.text)
    await message.answer(
        f"{label}\n\nДля кого делаем расчёт? Выбери свою дату или введи дату близкого/другого человека 👇",
        reply_markup=target_choice_keyboard(code, bdate, uid),
    )


@dp.callback_query(F.data.startswith("go_") & (F.data.endswith("_self") | F.data.endswith("_other")))
async def cb_report_target(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    uid = callback.from_user.id
    parts = callback.data.split("_")
    action_code, mode = parts[1], parts[2]
    if mode == "self":
        bdate, _, _, _ = get_user_row(uid)
        parsed = parse_date_str(bdate)
        if not parsed:
            return
        await callback.message.delete()
        await execute_action_for_date(callback.message, state, action_code, parsed, uid)
    else:
        _, _, bal, _ = get_user_row(uid)
        if uid not in ADMIN_IDS and bal <= 0:
            await callback.message.edit_text("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
            return
        await state.update_data(custom_action=action_code)
        await state.set_state(MatrixForm.waiting_custom_date)
        await callback.message.edit_text(
            "✍️ Введи дату рождения человека, для которого делаем разбор, в формате ДД.ММ.ГГГГ (например, 15.04.1992) 👇",
            reply_markup=cancel_keyboard(),
        )


@dp.message(MatrixForm.waiting_custom_date, ~F.text.in_(MENU_BUTTONS))
async def process_custom_date(message: types.Message, state: FSMContext):
    parsed = parse_date_str(message.text or "")
    if not parsed:
        await message.answer("❌ Не распознал дату. Введи в формате ДД.ММ.ГГГГ (например, 15.04.1992):", reply_markup=cancel_keyboard())
        return
    data = await state.get_data()
    action_code = data.get("custom_action", "full")
    await state.clear()
    await execute_action_for_date(message, state, action_code, parsed, message.from_user.id)


@dp.message(F.text == "💑 Совместимость пары")
async def ask_compatibility(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    parsed = await ensure_birth_date(message, state, user_id=uid)
    if not parsed:
        return
    _, _, bal, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    own_str = f"{parsed[0]:02d}.{parsed[1]:02d}.{parsed[2]}"
    await message.answer(
        f"💑 Твоя дата уже учтена: {own_str}\n\n"
        "Теперь напиши дату рождения ВТОРОГО человека в формате ДД.ММ.ГГГГ (или введи сразу две любые даты через пробел) 👇",
        reply_markup=cancel_keyboard(),
    )
    await state.set_state(MatrixForm.waiting_partner_date)


@dp.message(MatrixForm.waiting_partner_date, ~F.text.in_(MENU_BUTTONS))
async def process_compatibility(message: types.Message, state: FSMContext):
    uid = message.from_user.id
    p1_own = await ensure_birth_date(message, state, user_id=uid)
    if not p1_own:
        return
    raw_dates = re.findall(r"\b\d{1,2}[./\-]\d{1,2}[./\-]\d{4}\b", message.text or "")
    valid_dates = [parse_date_str(x) for x in raw_dates if parse_date_str(x)]
    if not valid_dates:
        await message.answer("❌ Напиши дату партнёра в формате ДД.ММ.ГГГГ (например, 21.03.1991):", reply_markup=cancel_keyboard())
        return
    if len(valid_dates) >= 2:
        p1, p2 = valid_dates[0], valid_dates[1]
    else:
        p1, p2 = p1_own, valid_dates[0]
        if p1 == p2:
            own_str = f"{p1_own[0]:02d}.{p1_own[1]:02d}.{p1_own[2]}"
            await message.answer(
                f"⚠️ Ты ввёл(а) свою же дату ({own_str}) — она уже подставлена как первый партнёр.\n"
                "Напиши теперь дату ВТОРОГО человека (или введи сразу две разные даты через пробел) 👇",
                reply_markup=cancel_keyboard(),
            )
            return
    await state.clear()
    d1, d2 = f"{p1[0]:02d}.{p1[1]:02d}.{p1[2]}", f"{p2[0]:02d}.{p2[1]:02d}.{p2[2]}"
    await state.update_data(comp_d1=d1, comp_d2=d2)
    btn_text = "✨ Открыть разбор (Безлимит)" if uid in ADMIN_IDS else "✅ Списать 1 разбор и открыть"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=btn_text, callback_data="go_comp")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(
        f"💑 Совместимость пары: {d1} + {d2}\n\n"
        "Внутри: общая задача пары, точки конфликтов, финансы в союзе и инструкция, как договариваться (+ 2 уточняющих вопроса).\n\n"
        "Запускаем расчёт? 👇",
        reply_markup=kb,
    )


@dp.callback_query(F.data == "go_comp")
async def cb_go_comp(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    uid = callback.from_user.id
    data = await state.get_data()
    p1 = parse_date_str(data.get("comp_d1", ""))
    p2 = parse_date_str(data.get("comp_d2", ""))
    if not p1 or not p2:
        return
    await callback.message.delete()
    m1, m2 = calc_matrix(*p1), calc_matrix(*p2)
    comp = calc_compatibility(m1, m2)
    math_txt = (
        f"Партнёр 1: {m1.get('date')} (Центр: {m1.get('E')}, Хвост: {m1.get('karmic_tail')}, Деньги: {m1.get('love_money_line')})\n"
        f"Партнёр 2: {m2.get('date')} (Центр: {m2.get('E')}, Хвост: {m2.get('karmic_tail')}, Деньги: {m2.get('love_money_line')})\n"
        f"Совместимость: Характер={comp.get('cA')}, Таланты={comp.get('cB')}, Финансы={comp.get('cC')}, Хвост={comp.get('cTail')}, Центр={comp.get('cE')}, Линия Денег={comp.get('cMoney')}"
    )
    task = "Разбери совместимость по фактам: 1) Главная сила пары; 2) Из-за чего будут ссоры; 3) Финансы и быт; 4) Конкретное правило, как договариваться."
    await run_paid_report(callback.message, state, f"💑 СОВМЕСТИМОСТЬ ({m1.get('date')} + {m2.get('date')})", task, math_txt, user_id=uid)


@dp.callback_query(F.data.in_(["run_forecast_month", "run_forecast_year"]))
async def process_forecast_choice(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    uid = callback.from_user.id
    data = await state.get_data()
    bdate_own, _, _, _ = get_user_row(uid)
    parsed = parse_date_str(data.get("target_date") or bdate_own)
    if not parsed:
        return
    await callback.message.delete()
    m = calc_matrix(*parsed)
    now = datetime.now()
    if callback.data == "run_forecast_month":
        month_arc = r22(m.get("E") + r22(now.month) + r22(sum(int(ch) for ch in str(now.year))))
        math_txt = f"{format_matrix_summary(m)}\nМесяц: {now.strftime('%m.%Y')} | Аркан месяца: {month_arc} ({ARCANA_NAMES.get(month_arc)})"
        task = "Дай чёткий прогноз на месяц по фактам: 1) Главная задача месяца; 2) Где деньги и возможности; 3) Где осторожность; 4) Удачные числа месяца."
        await run_paid_report(callback.message, state, f"📆 ПРОГНОЗ НА МЕСЯЦ ({m.get('date')} | {now.strftime('%m.%Y')})", task, math_txt, user_id=uid)
    else:
        task = "Дай чёткий прогноз на текущий год жизни по внешнему кругу Матрицы: 1) Главный фокус возраста; 2) Возможности в деньгах и отношениях; 3) Главные риски года; 4) План действий."
        await run_paid_report(callback.message, state, f"🗓 ПРОГНОЗ НА ГОД ЖИЗНИ ({m.get('date')} | {m.get('age')} лет)", task, format_matrix_summary(m), user_id=uid)


@dp.callback_query(F.data == "ask_followup")
async def cb_ask_followup(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    left = data.get("followups_left", 0)
    if left <= 0:
        await callback.message.edit_reply_markup(reply_markup=None)
        return
    await callback.message.answer(f"💬 Напиши свой уточняющий вопрос по разбору (осталось {left} из 2) 👇", reply_markup=cancel_keyboard())
    await state.set_state(MatrixForm.waiting_followup_q)


@dp.message(MatrixForm.waiting_followup_q, ~F.text.in_(MENU_BUTTONS))
async def process_followup_q(message: types.Message, state: FSMContext):
    data = await state.get_data()
    report_ctx, left = data.get("last_report", ""), data.get("followups_left", 0)
    if not report_ctx or left <= 0:
        await state.clear()
        return
    wait_msg = await message.answer("🕯 Смотрю ответ по твоим цифрам...")
    try:
        ans = await generate_followup_answer(report_ctx, (message.text or "").strip()[:1000])
        new_left = left - 1
        await state.update_data(followups_left=new_left)
        if new_left <= 0:
            await state.clear()
        await wait_msg.edit_text(f"💬 ОТВЕТ ПО РАЗБОРУ:\n\n{ans}", reply_markup=followup_keyboard(new_left))
    except Exception as e:
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), попробуй отправить вопрос ещё раз.")


@dp.message(F.text == "/stats")
async def bot_stats(message: types.Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    cursor.execute("SELECT COUNT(*) FROM users")
    total = next(iter(cursor.fetchone()), 0)
    cursor.execute("SELECT COUNT(*) FROM users WHERE birth_date != ''")
    with_date = next(iter(cursor.fetchone()), 0)
    cursor.execute("SELECT COALESCE(SUM(paid_readings), 0) FROM users")
    bal_sum = next(iter(cursor.fetchone()), 0)
    await message.answer(f"📊 СТАТИСТИКА:\n• Всего: {total}\n• С датой: {with_date}\n• Баланс разборов: {bal_sum}\n• База: {DB_PATH}")


@dp.message(F.text == "/test_pay")
async def test_pay(message: types.Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    await message.answer_invoice(
        title="Тест оплаты Матрицы (1 ⭐)", description="Проверка начисления +1 разбора",
        prices=[LabeledPrice(label="Тест 1 ⭐", amount=1)], provider_token="", payload="m_pack_1", currency="XTR",
    )


@dp.message()
async def fallback_handler(message: types.Message, state: FSMContext):
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, username, birth_date, last_daily_date, paid_readings, free_intro_used) VALUES (?, ?, '', '', 0, 0)",
        (message.from_user.id, message.from_user.username),
    )
    conn.commit()
    if parse_date_str(message.text or ""):
        await process_own_date(message, state)
        return
    await state.clear()
    bdate, _, _, _ = get_user_row(message.from_user.id)
    await message.answer(welcome_text(message.from_user.id), reply_markup=main_keyboard())
    if not bdate:
        await message.answer("✍️ Напиши свою дату рождения в формате ДД.ММ.ГГГГ (например, 05.09.1989) 👇")
        await state.set_state(MatrixForm.waiting_own_date)


async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
