import asyncio
import logging
import os
import re
import sqlite3
import struct
import zlib
from datetime import datetime
from urllib.parse import quote
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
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
SELF_BOT_URL = "https://" + "t." + "me/matrix_kod_ai_bot"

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
    "free_intro_used INTEGER DEFAULT 0, "
    "date_changes INTEGER DEFAULT 0, "
    "last_date_change_ts INTEGER DEFAULT 0, "
    "last_report TEXT DEFAULT '', "
    "followups_left INTEGER DEFAULT 0, "
    "report_ts INTEGER DEFAULT 0)"
)
for col_sql in (
    "ALTER TABLE users ADD COLUMN date_changes INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN last_date_change_ts INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN last_report TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN followups_left INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN report_ts INTEGER DEFAULT 0",
):
    try:
        cursor.execute(col_sql)
    except sqlite3.OperationalError:
        pass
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
    if not (1920 <= y <= 2035):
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
    A, B = r22(d), r22(mo)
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
        f"Дата: {m.get('date')} (лет: {m.get('age')})\n"
        f"• Личный квадрат: {m.get('A')} ({ARCANA_NAMES.get(m.get('A'))}) — {m.get('B')} ({ARCANA_NAMES.get(m.get('B'))}) — {m.get('C')} ({ARCANA_NAMES.get(m.get('C'))}) — {m.get('D')} ({ARCANA_NAMES.get(m.get('D'))}) | Центр: {m.get('E')} ({ARCANA_NAMES.get(m.get('E'))})\n"
        f"• Родовые углы: {m.get('F')} — {m.get('G')} — {m.get('H')} — {m.get('I')}\n"
        f"• Кармический хвост: {m.get('karmic_tail')} | Триада талантов: {m.get('talents_triad')}\n"
        f"• Линия Любви и Денег: {m.get('love_money_line')}\n"
        f"• Внешний круг: {m.get('octa_str')} | Период ({m.get('age')} лет): {m.get('year_energy')} ({ARCANA_NAMES.get(m.get('year_energy'))})\n"
        f"• Карта здоровья (7 чакр):\n{chakras_txt}\n"
        f"• Квадрат Пифагора: Число пути = {pyth.get('life_path')} | Ячейки: {p_cells}"
    )


def render_matrix_image(m: dict) -> BufferedInputFile:
    W, H = 640, 640
    bg = (16, 18, 32)
    buf = bytearray(bytes(bg) * (W * H))

    def set_px(x: int, y: int, c: tuple[int, int, int]):
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 3
            buf[i], buf[i + 1], buf[i + 2] = c[0], c[1], c[2]

    def draw_line(x0: int, y0: int, x1: int, y1: int, c: tuple[int, int, int], thick: int = 2):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for s in range(steps + 1):
            x = int(x0 + (x1 - x0) * s / steps)
            y = int(y0 + (y1 - y0) * s / steps)
            for dx in range(-thick // 2, thick // 2 + 1):
                for dy in range(-thick // 2, thick // 2 + 1):
                    set_px(x + dx, y + dy, c)

    def draw_circle(cx0: int, cy0: int, r: int, fill_c: tuple[int, int, int], border_c: tuple[int, int, int]):
        r2 = r * r
        ri2 = (r - 3) * (r - 3)
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                d2 = dx * dx + dy * dy
                if d2 <= r2:
                    set_px(cx0 + dx, cy0 + dy, border_c if d2 >= ri2 else fill_c)

    DIGITS = {
        "0": ["111", "101", "101", "101", "111"], "1": ["010", "110", "010", "010", "111"],
        "2": ["111", "001", "111", "100", "111"], "3": ["111", "001", "111", "001", "111"],
        "4": ["101", "101", "111", "001", "001"], "5": ["111", "100", "111", "001", "111"],
        "6": ["111", "100", "111", "101", "111"], "7": ["111", "001", "001", "010", "010"],
        "8": ["111", "101", "111", "101", "111"], "9": ["111", "101", "111", "001", "111"],
    }

    def draw_num(cx0: int, cy0: int, val: int, c: tuple[int, int, int], scale: int = 3):
        s = str(val)
        sx = cx0 - (len(s) * 4 * scale - scale) // 2
        sy = cy0 - (5 * scale) // 2
        for idx, ch in enumerate(s):
            for ry, row in enumerate(DIGITS.get(ch, DIGITS["0"])):
                for rx, bit in enumerate(row):
                    if bit == "1":
                        for dy in range(scale):
                            for dx in range(scale):
                                set_px(sx + idx * 4 * scale + rx * scale + dx, sy + ry * scale + dy, c)

    cx, cy, R = 320, 320, 225
    dR = int(R * 0.7071)
    pts_diag = [(cx - dR, cy - dR), (cx + dR, cy - dR), (cx + dR, cy + dR), (cx - dR, cy + dR)]
    pts_orth = [(cx - R, cy), (cx, cy - R), (cx + R, cy), (cx, cy + R)]

    for i in range(4):
        draw_line(*pts_diag[i], *pts_diag[(i + 1) % 4], (115, 95, 175), 3)
        draw_line(*pts_orth[i], *pts_orth[(i + 1) % 4], (218, 178, 92), 3)
    draw_line(cx - R, cy, cx + R, cy, (85, 95, 145), 2)
    draw_line(cx, cy - R, cx, cy + R, (85, 95, 145), 2)
    draw_line(cx - dR, cy - dR, cx + dR, cy + dR, (70, 75, 120), 2)
    draw_line(cx + dR, cy - dR, cx - dR, cy + dR, (70, 75, 120), 2)

    A, B, C, D, E = m.get("A"), m.get("B"), m.get("C"), m.get("D"), m.get("E")
    F, G, H, I = m.get("F"), m.get("G"), m.get("H"), m.get("I")
    nodes = [
        (cx - R // 2, cy, 20, r22(A + E), (32, 38, 68), (130, 150, 220), (255, 255, 255), 2),
        (cx, cy - R // 2, 20, r22(B + E), (32, 38, 68), (130, 150, 220), (255, 255, 255), 2),
        (cx + R // 2, cy, 20, r22(C + E), (38, 58, 52), (110, 210, 160), (255, 255, 255), 2),
        (cx, cy + R // 2, 20, r22(D + E), (68, 34, 52), (225, 115, 155), (255, 255, 255), 2),
        (pts_diag[0][0], pts_diag[0][1], 25, F, (44, 38, 78), (165, 140, 235), (255, 255, 255), 3),
        (pts_diag[1][0], pts_diag[1][1], 25, G, (44, 38, 78), (165, 140, 235), (255, 255, 255), 3),
        (pts_diag[2][0], pts_diag[2][1], 25, H, (44, 38, 78), (165, 140, 235), (255, 255, 255), 3),
        (pts_diag[3][0], pts_diag[3][1], 25, I, (44, 38, 78), (165, 140, 235), (255, 255, 255), 3),
        (cx - R, cy, 31, A, (42, 68, 128), (120, 185, 255), (255, 255, 255), 3),
        (cx, cy - R, 31, B, (88, 52, 138), (195, 145, 255), (255, 255, 255), 3),
        (cx + R, cy, 31, C, (38, 92, 74), (110, 235, 180), (255, 255, 255), 3),
        (cx, cy + R, 31, D, (125, 44, 62), (255, 125, 145), (255, 255, 255), 3),
        (cx, cy, 37, E, (218, 178, 92), (255, 235, 175), (20, 20, 30), 4),
    ]
    for nx, ny, nr, nval, fc, bc, tc, sc in nodes:
        draw_circle(nx, ny, nr, fc, bc)
        draw_num(nx, ny, nval, tc, sc)

    raw = b"".join(b"\x00" + bytes(buf[y * W * 3:(y + 1) * W * 3]) for y in range(H))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png_bytes = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    return BufferedInputFile(png_bytes, filename=f"matrix_{m.get('date')}.png")

class MatrixForm(StatesGroup):
    waiting_own_date = State()
    waiting_input = State()
    waiting_followup_q = State()


MENU_BUTTONS = {
    "🎁 Код дня (Бесплатно • 1 раз в день)",
    "🧬 Код личности", "💑 Любовь и Пара",
    "💰 Деньги и Карьера", "📅 Прогноз и Даты",
    "👨‍👩‍👧 Дети и Семья", "✍️ Свой вопрос",
    "💳 Баланс", "🕸 Ловцы снов", "🔮 Таро и Сны",
}


def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎁 Код дня (Бесплатно • 1 раз в день)")],
            [KeyboardButton(text="🧬 Код личности"), KeyboardButton(text="💑 Любовь и Пара")],
            [KeyboardButton(text="💰 Деньги и Карьера"), KeyboardButton(text="📅 Прогноз и Даты")],
            [KeyboardButton(text="👨‍👩‍👧 Дети и Семья"), KeyboardButton(text="✍️ Свой вопрос")],
            [KeyboardButton(text="💳 Баланс"), KeyboardButton(text="🕸 Ловцы снов"), KeyboardButton(text="🔮 Таро и Сны")],
        ],
        resize_keyboard=True,
    )


def buy_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Изменить мою дату рождения", callback_data="change_own_date")],
            [InlineKeyboardButton(text="🔮 1 разбор (+2 вопроса) — 100 ⭐", callback_data="mbuy_1")],
            [InlineKeyboardButton(text="✨ Пакет «3 разбора» — 250 ⭐", callback_data="mbuy_3")],
            [InlineKeyboardButton(text="🌟 Пакет «Вся семья / 7 разборов» — 500 ⭐", callback_data="mbuy_7")],
            [InlineKeyboardButton(text="🟣 Пополнить ⭐ через Kupikod (Карта / СБП)", url="https://" + "kupikod." + "com" + "/console/telegram")],
        ]
    )


def share_bot_keyboard():
    share_txt = quote("🔢 Попробуй ИИ-Нумеролог по Матрице судьбы и Квадрату Пифагора — первый портрет и ежедневный Код дня бесплатно!")
    share_url = "https://" + "t." + "me/share/url?url=" + quote(SELF_BOT_URL) + "&text=" + share_txt
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📲 Отправить бота другу (бесплатный разбор)", url=share_url)]]
    )


def cancel_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")]])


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


def get_followup_state(user_id: int) -> tuple[str, int]:
    cursor.execute("SELECT last_report, followups_left, report_ts FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        return "", 0
    rep, left, ts = row[0] or "", row[1] or 0, row[2] or 0
    if not rep or left <= 0:
        return "", 0
    if (int(datetime.now().timestamp()) - ts) > 3 * 86400:
        cursor.execute("UPDATE users SET last_report = '', followups_left = 0 WHERE user_id = ?", (user_id,))
        conn.commit()
        return "", 0
    return rep, left


def save_followup_state(user_id: int, report_text: str, left: int, update_ts: bool = True):
    if update_ts:
        now_ts = int(datetime.now().timestamp())
        cursor.execute(
            "UPDATE users SET last_report = ?, followups_left = ?, report_ts = ? WHERE user_id = ?",
            (report_text, left, now_ts, user_id),
        )
    else:
        cursor.execute("UPDATE users SET followups_left = ? WHERE user_id = ?", (left, user_id))
    conn.commit()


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
        "Твой стиль — чёткая, бьющая прямо в цель выжимка жизненных фактов без малейшей «воды», философии и красивых метафор. "
        "ЖЕЛЕЗНЫЕ ПРАВИЛА ФОРМАТА (СТРОГО):\n"
        "1. Запрещены общие абстрактные фразы вроде «искать внутренний баланс», «раскрывать потенциал», «энергия трансформации». Пиши только конкретные бытовые, рабочие и поведенческие факты (как человек думает, реагирует на стресс, зарабатывает, ссорится и тратит).\n"
        "2. Каждый смысловой блок оформляй строго по 3 коротким строкам:\n"
        "• В плюсе: (1–2 конкретных факта, в чём сила)\n"
        "• В минусе (ловушка): (1–2 конкретных сценария, где человек сам себе мешает)\n"
        "• Что делать: (1 прямое, понятное психологическое или организационное действие)\n"
        "3. Используй ТОЛЬКО переданные числа и арканы. Пиши чистым, грамотным, естественным русским языком без корявых калек. Обращайся на «ты» СТРОГО гендерно-нейтрально: запрещены любые слова в мужском или женском роде («способен/способна», «должен/должна», «сделал/сделала») и категорически запрещены скобки вроде «сделал(а)» или «готов(а)» — используй плавные безличные обороты («у тебя есть способность», «тебе важно», «в одиночку»).\n"
        "4. ЗАПРЕЩЕНО давать юридические, кредитные или инвестиционные советы (не предлагай брать кредиты, отказываться от выплат по договорам или проводить банкротство), а также ставить медицинские диагнозы.\n"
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
    return cleaned[:3500]


async def generate_followup_answer(report_context: str, question: str) -> str:
    system_prompt = (
        "Ты — конкретный аналитик по Матрице судьбы. Пользователь задаёт уточняющий вопрос к уже оплаченному разбору из контекста. "
        "ЖЕЛЕЗНЫЕ ПРАВИЛА:\n"
        "1. Отвечай ТОЛЬКО по теме и цифрам уже выданного разбора из контекста. Если пользователь пытается подменить тему (например, разбор был про деньги, а он спрашивает про любовь, совместимость, детей или прогноз на другой период), начни ответ ровно со слова OFFTOPIC и коротко объясни, что для другой темы нужно открыть соответствующий раздел в главном меню.\n"
        "2. Отвечай короткими, чёткими фактами без воды, чистым русским языком. Обращайся на «ты» СТРОГО гендерно-нейтрально без слов мужского/женского рода и без скобок вроде «сам(а)» или «сделал(а)», без звёздочек, решёток, юридических/кредитных советов и медицинских диагнозов, до 950 символов."
    )
    resp = await ai_client.chat.completions.create(
        model="deepseek/deepseek-v4.1-flash-1017-alt-lowcost",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Оплаченный разбор:\n{report_context[:2500]}\n\nУточняющий вопрос:\n{question}"},
        ],
        temperature=0.5,
        presence_penalty=0.2,
        frequency_penalty=0.3,
    )
    cleaned = re.sub(r"^#+\s*", "", next(iter(resp.choices)).message.content, flags=re.MULTILINE).replace("**", "").strip()
    return cleaned[:3500]
def welcome_text(user_id: int) -> str:
    bdate, _, bal, _ = get_user_row(user_id)
    bal_label = "Безлимит (Админ)" if user_id in ADMIN_IDS else f"{bal} шт."
    date_line = f"📅 Твоя дата в памяти бота: {bdate}" if bdate else "📅 Дата рождения пока не указана"
    return (
        "🔢 Добро пожаловать в ИИ-Нумеролог и Матрицу Судьбы!\n\n"
        "Я считаю Матрицу 22 арканов и Квадрат Пифагора по точным формулам и выдаю чёткий разбор без «воды»:\n"
        "• 🎁 Бесплатный экспресс-портрет при первом вводе даты рождения;\n"
        "• 🎁 «Код дня» — личный навигатор на каждый день бесплатно (1 раз в сутки);\n"
        "• 6 разделов под любые задачи (личность, любовь, деньги, прогнозы, дети и свой вопрос + 2 уточняющих вопроса к каждому разбору).\n\n"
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
    await message.answer(welcome_text(message.from_user.id), reply_markup=main_keyboard())
    if bdate:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"🔄 Изменить мою дату ({bdate})", callback_data="change_own_date")]])
        await message.answer("⚙️ Управление профилем:", reply_markup=kb)
    else:
        await message.answer("✍️ Введи свою дату рождения в формате ДД.ММ.ГГГГ (например, 05.09.1989) 👇")
        await state.set_state(MatrixForm.waiting_own_date)


@dp.callback_query(F.data == "m_cancel")
async def cb_cancel(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer("Отменено")
    await state.clear()
    await callback.message.edit_text("👌 Действие отменено. Выбирай раздел в меню внизу 👇")


@dp.callback_query(F.data == "change_own_date")
async def cb_change_own_date(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    uid = callback.from_user.id
    if uid not in ADMIN_IDS:
        cursor.execute("SELECT date_changes, last_date_change_ts FROM users WHERE user_id = ?", (uid,))
        row = cursor.fetchone()
        changes, last_ts = (row[0] or 0, row[1] or 0) if row else (0, 0)
        now_ts = int(datetime.now().timestamp())
        if changes >= 2 and (now_ts - last_ts) < 7 * 86400:
            days_left = max(1, 7 - (now_ts - last_ts) // 86400)
            await callback.message.answer(
                f"⏳ Основную дату профиля можно менять не чаще 1 раза в 7 дней (следующая смена будет доступна через {days_left} дн.).\n\n"
                "Чтобы посмотреть бесплатный Код личности или Код дня для друга, просто отправь ему ссылку на этого бота — для него первый разбор тоже бесплатный 👇",
                reply_markup=share_bot_keyboard(),
            )
            return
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
    uid = message.from_user.id
    d, mo, y = parsed
    bdate_str = f"{d:02d}.{mo:02d}.{y}"
    _, _, _, intro_used = get_user_row(uid)
    now_ts = int(datetime.now().timestamp())
    cursor.execute(
        "UPDATE users SET birth_date = ?, date_changes = COALESCE(date_changes, 0) + 1, last_date_change_ts = ? WHERE user_id = ?",
        (bdate_str, now_ts, uid),
    )
    conn.commit()

    if intro_used == 0 or uid in ADMIN_IDS:
        wait_msg = await message.answer(f"🔢 Считаю твою Матрицу и Квадрат Пифагора для {bdate_str}...")
        try:
            m = calc_matrix(d, mo, y)
            report = await generate_ai_report(
                "Сделай конкретный бесплатный экспресс-портрет: 1) Главная черта характера; 2) Главный козырь в работе и деньгах; 3) Главная ловушка, где сливаешь силы.",
                format_matrix_summary(m),
                max_chars=1200,
            )
            cursor.execute("UPDATE users SET free_intro_used = 1 WHERE user_id = ?", (uid,))
            conn.commit()
            try:
                photo = render_matrix_image(m)
                cap = f"🔢 Персональная Матрица ({bdate_str})\nХвост: {m.get('karmic_tail')} | Таланты: {m.get('talents_triad')}\nЛиния Любви и Денег: {m.get('love_money_line')}"
                await bot.send_photo (await bot.send_photo(uid, photo, caption=cap)
            except Exception as img_err:
                logging.error(f"Matrix image error: {img_err}")
            await wait_msg.edit_text(f"✨ ТВОЙ ЭКСПРЕСС-ПОРТРЕТ ({bdate_str})\n\n{report}")
        except Exception as e:
            await wait_msg.edit_text(f"✅ Дата {bdate_str} сохранена! (Сбой сети: {e})")
    else:
        await message.answer(f"✅ Дата рождения обновлена на {bdate_str}!", reply_markup=main_keyboard())
@dp.message(F.text == "💳 Баланс")
async def show_balance(message: types.Message, state: FSMContext):
    await state.clear()
    bdate, _, bal, _ = get_user_row(message.from_user.id)
    bal_label = "Безлимит (Админ)" if message.from_user.id in ADMIN_IDS else f"{bal} шт."
    await message.answer(
        f"💳 Твой баланс: {bal_label}\n📅 Сохранённая дата: {bdate or 'не указана'}\n\n"
        "• 🎁 «Код дня» — бесплатно 1 раз в сутки;\n"
        "• Любой глубокий разбор = 1 разбор с баланса + 2 уточняющих вопроса (действуют 3 дня).\n\n"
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
        "1": ("1 разбор Матрицы (+2 вопроса)", "Глубокий разбор + 2 уточняющих вопроса", 100, "m_pack_1"),
        "3": ("Пакет «3 разбора Матрицы»", "3 разбора на себя, семью и прогнозы", 250, "m_pack_3"),
        "7": ("Пакет «Вся семья / 7 разборов»", "7 разборов на всю семью", 500, "m_pack_7"),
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


async def run_paid_report(message: types.Message, state: FSMContext, title: str, prompt_task: str, math_txt: str, user_id: int | None = None, max_chars: int = 1900):
    uid = user_id or message.from_user.id
    if not spend_balance(uid):
        await message.answer("🌙 На балансе 0 разборов. Выбери подходящий пакет ниже 👇", reply_markup=buy_keyboard())
        return
    wait_msg = await message.answer(f"🕯 Формирую отчёт «{title}» по точным цифрам...")
    try:
        report = await generate_ai_report(prompt_task, math_txt, max_chars=max_chars)
        full_text = f"{title}\n\n{report}"
        save_followup_state(uid, full_text, 2, update_ts=True)
        hint = "\n\n💡 К этому разбору доступны 2 уточняющих вопроса в течение 3 дней — кнопка останется активной под этим сообщением."
        await wait_msg.edit_text(f"{full_text}{hint}", reply_markup=followup_keyboard(2))
    except Exception as e:
        refund_balance(uid)
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), разбор возвращён на баланс.")


@dp.message(F.text == "🎁 Код дня (Бесплатно • 1 раз в день)")
async def daily_code(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    parsed = await ensure_birth_date(message, state, user_id=uid)
    if not parsed:
        return
    today_str = datetime.now().strftime("%Y-%m-%d")
    _, last_daily, _, _ = get_user_row(uid)
    if last_daily == today_str and uid not in ADMIN_IDS:
        await message.answer("🌙 Твой персональный Код дня на сегодня уже открыт (1 раз в сутки). Возвращайся завтра или выбери раздел в меню 👇", reply_markup=buy_keyboard())
        return

    d, mo, y = parsed
    now = datetime.now()
    m = calc_matrix(d, mo, y)
    day_arc = r22(m.get("A") + r22(now.day) + r22(now.month) + r22(sum(int(ch) for ch in str(now.year))))
    wait_msg = await message.answer("🌅 Считаю твой личный Код сегодняшнего дня...")
    try:
        math_txt = f"Дата рождения: {m.get('date')} | Характер: {m.get('A')} ({ARCANA_NAMES.get(m.get('A'))}), Центр: {m.get('E')} ({ARCANA_NAMES.get(m.get('E'))}) | Сегодня: {now.strftime('%d.%m.%Y')} | Аркан дня: {day_arc} ({ARCANA_NAMES.get(day_arc)})"
        report = await generate_ai_report(
            "Дай короткий, конкретный «Код дня» на сегодня (без воды): 1) На что сделать упор сегодня; 2) Где можно ошибиться или поссориться; 3) Одно точное действие на день.",
            math_txt, max_chars=950,
        )
        cursor.execute("UPDATE users SET last_daily_date = ? WHERE user_id = ?", (today_str, uid))
        conn.commit()
        await wait_msg.edit_text(f"🎁 ТВОЙ КОД ДНЯ НА {now.strftime('%d.%m.%Y')}\n\n{report}")
    except Exception as e:
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), попробуй ещё раз.")


@dp.message(F.text == "🧬 Код личности")
async def menu_personality(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    parsed = await ensure_birth_date(message, state, user_id=uid)
    if not parsed:
        return
    bdate = f"{parsed[0]:02d}.{parsed[1]:02d}.{parsed[2]}"
    cost_tag = "Безлимит" if uid in ADMIN_IDS else "Списать 1 разбор"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Открыть мой разбор ({bdate}) — {cost_tag}", callback_data="sub_person_full")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(
        f"🧬 Полный код личности для твоей даты {bdate}\n\n"
        "Всё о тебе в одном структурированном посте: персональная схема Матрицы, характер, кармический хвост, родовые программы, Квадрат Пифагора и карта ресурса по 7 чакрам (+ 2 уточняющих вопроса).\n\n"
        "Запускаем расчёт? 👇",
        reply_markup=kb,
    )


@dp.message(F.text == "💑 Любовь и Пара")
async def menu_love(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    if not await ensure_birth_date(message, state, user_id=uid):
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else "1 разбор"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"❤️ Совместимость по 2 датам ({cost_tag})", callback_data="sub_love_comp")],
            [InlineKeyboardButton(text=f"🧲 Блоки в любви и мой типаж ({cost_tag})", callback_data="sub_love_blocks")],
            [InlineKeyboardButton(text=f"💔 Разбор кризиса в паре ({cost_tag})", callback_data="sub_love_crisis")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer("💑 Раздел «Любовь и Пара» — выбери нужный разбор 👇", reply_markup=kb)
@dp.message(F.text == "💰 Деньги и Карьера")
async def menu_money(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    if not await ensure_birth_date(message, state, user_id=uid):
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else "1 разбор"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"💸 Денежный код и блоки дохода ({cost_tag})", callback_data="sub_money_code")],
            [InlineKeyboardButton(text=f"💼 Профессия, ниша и таланты ({cost_tag})", callback_data="sub_money_prof")],
            [InlineKeyboardButton(text=f"🚀 План роста дохода ({cost_tag})", callback_data="sub_money_plan")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer("💰 Раздел «Деньги и Карьера» — выбери тему 👇", reply_markup=kb)


@dp.message(F.text == "📅 Прогноз и Даты")
async def menu_forecast(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    if not await ensure_birth_date(message, state, user_id=uid):
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else "1 разбор"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"📆 Прогноз на текущий месяц ({cost_tag})", callback_data="sub_fc_month")],
            [InlineKeyboardButton(text=f"🗓 Прогноз на год жизни ({cost_tag})", callback_data="sub_fc_year")],
            [InlineKeyboardButton(text=f"🎯 Проверка даты события ({cost_tag})", callback_data="sub_fc_event")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer("📅 Раздел «Прогноз и Даты» — выбери формат расчёта 👇", reply_markup=kb)


@dp.message(F.text == "👨‍👩‍👧 Дети и Семья")
async def menu_family(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    if not await ensure_birth_date(message, state, user_id=uid):
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else "1 разбор"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🧒 Таланты и секции ребёнка ({cost_tag})", callback_data="sub_fam_child")],
            [InlineKeyboardButton(text=f"🤝 Общий язык с ребёнком/родителем ({cost_tag})", callback_data="sub_fam_sync")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer("👨‍👩‍👧 Раздел «Дети и Семья» — выбери задачу 👇", reply_markup=kb)


@dp.message(F.text == "✍️ Свой вопрос")
async def menu_free_question(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    parsed = await ensure_birth_date(message, state, user_id=uid)
    if not parsed:
        return
    _, left_q = get_followup_state(uid)
    if left_q > 0:
        cost_tag = "Безлимит" if uid in ADMIN_IDS else "списать 1 разбор"
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=f"💬 Уточнить прошлый разбор (осталось {left_q} из 2)", callback_data="ask_followup")],
                [InlineKeyboardButton(text=f"🆕 Задать новый вопрос по цифрам ({cost_tag})", callback_data="new_free_q")],
                [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
            ]
        )
        await message.answer("У тебя остались неиспользованные уточняющие вопросы по прошлому разбору — что выбираешь? 👇", reply_markup=kb)
        return
    await start_new_free_question(message, state, uid)


async def start_new_free_question(message: types.Message, state: FSMContext, uid: int):
    _, _, bal, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    bdate, _, _, _ = get_user_row(uid)
    await state.update_data(input_mode="free_q")
    await state.set_state(MatrixForm.waiting_input)
    await message.answer(
        f"✍️ Свободный вопрос по твоим цифрам (базовая дата: {bdate})\n\n"
        "Напиши свою жизненную ситуацию одним сообщением. Если в вопросе участвует другой человек или дата события — впиши их прямо в текст 👇",
        reply_markup=cancel_keyboard(),
    )
@dp.callback_query(F.data == "new_free_q")
async def cb_new_free_q(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await callback.message.delete()
    await start_new_free_question(callback.message, state, callback.from_user.id)


@dp.callback_query(F.data.startswith("sub_"))
async def handle_sub_menu(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    uid = callback.from_user.id
    sub = callback.data
    bdate_own, _, bal, _ = get_user_row(uid)
    p_own = parse_date_str(bdate_own)
    if not p_own:
        return

    if sub == "sub_person_full":
        await callback.message.delete()
        m = calc_matrix(*p_own)
        task = "Разбери всё о человеке в одном посте (В плюсе / В минусе / Что делать): 1) Характер и точка комфорта; 2) Кармический хвост и Родовые углы; 3) Квадрат Пифагора; 4) Где тело копит стресс по 7 чакрам."
        try:
            photo = render_matrix_image(m)
            cap = f"🔢 Персональная Матрица ({m.get('date')})\nХвост: {m.get('karmic_tail')} | Таланты: {m.get('talents_triad')}\nЛиния Любви и Денег: {m.get('love_money_line')}"
            await bot.send_photo (await bot.send_photo(uid, photo, caption=cap)
        except Exception as img_err:
            logging.error(f"Matrix image error: {img_err}")
        await run_paid_report(callback.message, state, f"🧬 ПОЛНЫЙ КОД ЛИЧНОСТИ ({m.get('date')})", task, format_matrix_summary(m), user_id=uid, max_chars=2300)
        return

    if sub in ("sub_love_blocks", "sub_fc_month", "sub_fc_year"):
        await callback.message.delete()
        m = calc_matrix(*p_own)
        now = datetime.now()
        if sub == "sub_love_blocks":
            task = "Разбери по фактам (В плюсе / В минусе / Что делать): 1) Почему повторяется один сценарий в отношениях; 2) Какой партнёр подходит в быту; 3) Что изменить в поведении."
            await run_paid_report(callback.message, state, f"🧲 БЛОКИ В ЛЮБВИ И ТИПАЖ ({m.get('date')})", task, format_matrix_summary(m), user_id=uid)
        elif sub == "sub_fc_month":
            month_arc = r22(m.get("E") + r22(now.month) + r22(sum(int(ch) for ch in str(now.year))))
            math_txt = f"{format_matrix_summary(m)}\nМесяц: {now.strftime('%m.%Y')} | Аркан месяца: {month_arc} ({ARCANA_NAMES.get(month_arc)})"
            task = "Дай чёткий прогноз на месяц по фактам: 1) Главная задача месяца; 2) Где деньги и возможности; 3) Где осторожность; 4) Удачные числа месяца."
            await run_paid_report(callback.message, state, f"📆 ПРОГНОЗ НА МЕСЯЦ ({m.get('date')} | {now.strftime('%m.%Y')})", task, math_txt, user_id=uid)
        else:
            task = "Дай чёткий прогноз на текущий год жизни по внешнему кругу Матрицы: 1) Главный фокус возраста; 2) Возможности в деньгах и отношениях; 3) Главные риски года; 4) План действий."
            await run_paid_report(callback.message, state, f"🗓 ПРОГНОЗ НА ГОД ЖИЗНИ ({m.get('date')} | {m.get('age')} лет)", task, format_matrix_summary(m), user_id=uid)
        return

    if sub in ("sub_money_code", "sub_money_prof", "sub_money_plan"):
        cost_tag = "Безлимит" if uid in ADMIN_IDS else "1 разбор"
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=f"👤 Для себя ({bdate_own}) — {cost_tag}", callback_data=f"mtarget_{sub}_self")],
                [InlineKeyboardButton(text=f"👥 Для другого человека — {cost_tag}", callback_data=f"mtarget_{sub}_other")],
                [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
            ]
        )
        await callback.message.edit_text("Для кого делаем финансовый расчёт? 👇", reply_markup=kb)
        return

    if uid not in ADMIN_IDS and bal <= 0:
        await callback.message.edit_text("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return

    prompts_map = {
        "sub_love_comp": f"💑 Твоя дата уже учтена ({bdate_own}). Напиши дату рождения ВТОРОГО человека в формате ДД.ММ.ГГГГ (или две любые даты через пробел) 👇",
        "sub_love_crisis": f"💔 Твоя дата ({bdate_own}) учтена. Напиши дату партнёра в формате ДД.ММ.ГГГГ и в этом же сообщении коротко опиши суть кризиса 👇",
        "sub_fc_event": "🎯 Напиши планируемую дату события в формате ДД.ММ.ГГГГ и само событие (свадьба, сделка, переезд, запуск) 👇",
        "sub_fam_child": "🧒 Напиши дату рождения ребёнка в формате ДД.ММ.ГГГГ 👇",
        "sub_fam_sync": f"🤝 Твоя дата ({bdate_own}) учтена. Напиши дату рождения ребёнка или родителя в формате ДД.ММ.ГГГГ 👇",
    }
    await state.update_data(input_mode=sub)
    await state.set_state(MatrixForm.waiting_input)
    await callback.message.edit_text(prompts_map.get(sub, "✍️ Введи дату в формате ДД.ММ.ГГГГ 👇"), reply_markup=cancel_keyboard())
async def run_money_sub(message: types.Message, state: FSMContext, sub: str, parsed: tuple[int, int, int], uid: int):
    m = calc_matrix(*parsed)
    if sub == "sub_money_code":
        task = "Разбери по фактам (В плюсе / В минусе / Что делать): 1) Денежный код и линия Любви и Денег; 2) Главные блокираторы дохода в быту; 3) Что перекрывает поток денег."
        await run_paid_report(message, state, f"💸 ДЕНЕЖНЫЙ КОД ({m.get('date')})", task, format_matrix_summary(m), user_id=uid)
    elif sub == "sub_money_prof":
        task = "Разбери по фактам (В плюсе / В минусе / Что делать): 1) Триада талантов и подходящие ниши; 2) Найм, фриланс или свой бизнес; 3) Где будет быстрое выгорание."
        await run_paid_report(message, state, f"💼 ПРОФЕССИЯ И ТАЛАНТЫ ({m.get('date')})", task, format_matrix_summary(m), user_id=uid)
    else:
        task = "Дай план роста дохода по цифрам (В плюсе / В минусе / Что делать): 1) Главная точка рычага в деньгах; 2) Что мешает пробить потолок; 3) 3 прикладных шага на ближайший месяц."
        await run_paid_report(message, state, f"🚀 ПЛАН РОСТА ДОХОДА ({m.get('date')})", task, format_matrix_summary(m), user_id=uid)


@dp.callback_query(F.data.startswith("mtarget_"))
async def cb_money_target(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    uid = callback.from_user.id
    parts = callback.data.split("_")
    sub, mode = "_".join(parts[1:4]), parts[4]
    if mode == "self":
        bdate, _, _, _ = get_user_row(uid)
        parsed = parse_date_str(bdate)
        if not parsed:
            return
        await callback.message.delete()
        await run_money_sub(callback.message, state, sub, parsed, uid)
    else:
        _, _, bal, _ = get_user_row(uid)
        if uid not in ADMIN_IDS and bal <= 0:
            await callback.message.edit_text("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
            return
        await state.update_data(input_mode=sub)
        await state.set_state(MatrixForm.waiting_input)
        await callback.message.edit_text("✍️ Введи дату рождения человека в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_input, ~F.text.in_(MENU_BUTTONS))
async def process_waiting_input(message: types.Message, state: FSMContext):
    uid = message.from_user.id
    data = await state.get_data()
    mode = data.get("input_mode", "")
    txt = (message.text or "").strip()
    raw_dates = re.findall(r"\b\d{1,2}[./\-]\d{1,2}[./\-]\d{4}\b", txt)
    valid_dates = [parse_date_str(x) for x in raw_dates if parse_date_str(x)]
    p1_own = await ensure_birth_date(message, state, user_id=uid)
    if not p1_own:
        return

    if mode in ("sub_money_code", "sub_money_prof", "sub_money_plan"):
        if not valid_dates:
            await message.answer("❌ Не распознал дату. Введи в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())
            return
        await state.clear()
        await run_money_sub(message, state, mode, valid_dates[0], uid)
        return

    if mode == "free_q":
        if len(txt) < 5:
            await message.answer("✍️ Напиши вопрос чуть подробнее (хотя бы пару слов) 👇", reply_markup=cancel_keyboard())
            return
        await state.clear()
        m_own = calc_matrix(*p1_own)
        extra_info = ""
        for idx_d, d_tup in enumerate(valid_dates[:2], 1):
            m_ext = calc_matrix(*d_tup)
            extra_info += f"\nДоп. дата {idx_d} ({m_ext.get('date')}): Центр={m_ext.get('E')}, Характер={m_ext.get('A')}, Хвост={m_ext.get('karmic_tail')}, Деньги={m_ext.get('love_money_line')}"
        math_txt = f"{format_matrix_summary(m_own)}{extra_info}"
        task = f"Ответь предельно конкретно по фактам (В плюсе / В минусе / Что делать) на личный вопрос пользователя: «{txt[:600]}»."
        await run_paid_report(message, state, "✍️ ОТВЕТ НА ТВОЙ ВОПРОС ПО ЦИФРАМ", task, math_txt, user_id=uid)
        return

    if not valid_dates:
        await message.answer("❌ Не увидел дату в формате ДД.ММ.ГГГГ. Напиши её ещё раз 👇", reply_markup=cancel_keyboard())
        return

    if mode == "sub_fam_child":
        await state.clear()
        m_ch = calc_matrix(*valid_dates[0])
        task = "Разбери карту ребёнка по фактам (В плюсе / В минусе / Что делать): 1) Природные таланты и характер; 2) Какие кружки или спорт подойдут; 3) Как родителям не сломать мотивацию."
        await run_paid_report(message, state, f"🧒 КАРТА РЕБЁНКА ({m_ch.get('date')})", task, format_matrix_summary(m_ch), user_id=uid)
        return

    if mode == "sub_fc_event":
        await state.clear()
        ev = valid_dates[0]
        m_own = calc_matrix(*p1_own)
        ev_arc = r22(m_own.get("A") + r22(ev[0]) + r22(ev[1]) + r22(sum(int(ch) for ch in str(ev[2]))))
        math_txt = f"{format_matrix_summary(m_own)}\nДата события: {ev[0]:02d}.{ev[1]:02d}.{ev[2]} | Аркан даты: {ev_arc} ({ARCANA_NAMES.get(ev_arc)}) | Событие: {txt[:300]}"
        task = "Оцени выбранную дату под задачу пользователя по фактам (В плюсе / В минусе / Что делать): 1) Подходит ли дата; 2) Какие риски учесть; 3) Как провести день выгодно."
        await run_paid_report(message, state, f"🎯 ПРОВЕРКА ДАТЫ ({ev[0]:02d}.{ev[1]:02d}.{ev[2]})", task, math_txt, user_id=uid)
        return

    if len(valid_dates) >= 2:
        p1, p2 = valid_dates[0], valid_dates[1]
    else:
        p1, p2 = p1_own, valid_dates[0]
        if p1 == p2:
            own_str = f"{p1_own[0]:02d}.{p1_own[1]:02d}.{p1_own[2]}"
            await message.answer(
                f"⚠️ Это твоя же дата ({own_str}) — она уже учтена как первый человек. Напиши дату ВТОРОГО человека (или две разные даты через пробел) 👇",
                reply_markup=cancel_keyboard(),
            )
            return

    await state.clear()
    m1, m2 = calc_matrix(*p1), calc_matrix(*p2)
    comp = calc_compatibility(m1, m2)
    math_txt = (
        f"Человек 1: {m1.get('date')} (Центр: {m1.get('E')}, Хвост: {m1.get('karmic_tail')}, Деньги: {m1.get('love_money_line')})\n"
        f"Человек 2: {m2.get('date')} (Центр: {m2.get('E')}, Хвост: {m2.get('karmic_tail')}, Деньги: {m2.get('love_money_line')})\n"
        f"Совместимость: Характер={comp.get('cA')}, Таланты={comp.get('cB')}, Финансы={comp.get('cC')}, Хвост={comp.get('cTail')}, Центр={comp.get('cE')}, Линия Денег={comp.get('cMoney')}\n"
        f"Комментарий: {txt[:300]}"
    )
    if mode == "sub_love_comp":
        task = "Разбери совместимость пары по фактам (В плюсе / В минусе / Что делать): 1) Главная сила союза; 2) Из-за чего будут ссоры; 3) Деньги и быт; 4) Правило, как договариваться."
        await run_paid_report(message, state, f"❤️ СОВМЕСТИМОСТЬ ({m1.get('date')} + {m2.get('date')})", task, math_txt, user_id=uid)
    elif mode == "sub_love_crisis":
        task = "Разбери кризис в паре по фактам (В плюсе / В минусе / Что делать): 1) Истинная причина конфликта; 2) Где каждый перегибает палку; 3) Конкретный шаг для выхода из тупика."
        await run_paid_report(message, state, f"💔 РАЗБОР КРИЗИСА ({m1.get('date')} + {m2.get('date')})", task, math_txt, user_id=uid)
    else:
        task = "Разбери отношения родителя и ребёнка по фактам (В плюсе / В минусе / Что делать): 1) В чём похожи и где сталкиваетесь; 2) Чего нельзя делать в общении; 3) Как выстроить доверие."
        await run_paid_report(message, state, f"🤝 ОБЩИЙ ЯЗЫК ({m1.get('date')} + {m2.get('date')})", task, math_txt, user_id=uid)
@dp.callback_query(F.data == "ask_followup")
async def cb_ask_followup(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    uid = callback.from_user.id
    report_ctx, left = get_followup_state(uid)
    if not report_ctx or left <= 0:
        try:
            await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        await callback.message.answer("⏳ Срок действия уточняющих вопросов по этому разбору (3 дня) истёк или вопросы закончились. Выбери новый раздел в меню 👇")
        return
    await callback.message.answer(
        f"💬 Напиши уточняющий вопрос строго по теме этого разбора (осталось {left} из 2) 👇",
        reply_markup=cancel_keyboard(),
    )
    await state.set_state(MatrixForm.waiting_followup_q)


@dp.message(MatrixForm.waiting_followup_q, ~F.text.in_(MENU_BUTTONS))
async def process_followup_q(message: types.Message, state: FSMContext):
    uid = message.from_user.id
    report_ctx, left = get_followup_state(uid)
    if not report_ctx or left <= 0:
        await state.clear()
        await message.answer("⏳ Активных уточняющих вопросов не осталось. Выбери нужный раздел в меню внизу 👇")
        return
    q_txt = (message.text or "").strip()[:1000]
    if re.search(r"\b\d{1,2}[./\-]\d{1,2}[./\-]\d{4}\b", q_txt):
        await message.answer(
            "⚠️ Уточняющие вопросы работают только по цифрам уже выданного разбора — расчёт новых дат здесь недоступен. Выбери нужный раздел в меню внизу или задай вопрос по текущему отчёту 👇",
            reply_markup=cancel_keyboard(),
        )
        return
    wait_msg = await message.answer("🕯 Смотрю ответ по текущему разбору...")
    try:
        ans = await generate_followup_answer(report_ctx, q_txt)
        if ans.startswith("OFFTOPIC"):
            clean_msg = ans.replace("OFFTOPIC", "", 1).strip(" :.-")
            await wait_msg.edit_text(
                f"⚠️ {clean_msg or 'Этот вопрос относится к другой теме. Для нового направления выбери соответствующий раздел в главном меню 👇'}",
                reply_markup=cancel_keyboard(),
            )
            return
        new_left = left - 1
        save_followup_state(uid, report_ctx, new_left, update_ts=False)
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
    report_ctx, left = get_followup_state(message.from_user.id)
    if report_ctx and left > 0 and (message.text or "").strip() not in MENU_BUTTONS:
        await process_followup_q(message, state)
        return
    bdate, _, _, _ = get_user_row(message.from_user.id)
    if not bdate and parse_date_str(message.text or ""):
        await process_own_date(message, state)
        return
    await state.clear()
    await message.answer(welcome_text(message.from_user.id), reply_markup=main_keyboard())
    if not bdate:
        await message.answer("✍️ Напиши свою дату рождения в формате ДД.ММ.ГГГГ (например, 05.09.1989) 👇")
        await state.set_state(MatrixForm.waiting_own_date)


async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
