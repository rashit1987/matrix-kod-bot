import asyncio
import logging
import os
import re
import sqlite3
from datetime import datetime
from urllib.parse import quote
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
DREAMCATCHERS_URL = os.getenv("DREAMCATCHERS_CHANNEL_URL", "https://" + "vetkasnov." + "ru").strip()
TARO_BOT_URL = "https://" + "t." + "me/taro_snov_bot"
SELF_BOT_URL = "https://" + "t." + "me/matrix_kod_ai_bot"

ADMIN_IDS = {610828745, 1273001338, 400463365}

session = AiohttpSession(timeout=25)
bot = Bot(token=BOT_TOKEN, session=session)
dp = Dispatcher()
ai_client = AsyncOpenAI(
    api_key=VSEGPT_API_KEY,
    base_url="https://" + "api." + "vsegpt." + "ru/v1",
    timeout=75.0,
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
    "active_matrix_date TEXT DEFAULT '', "
    "last_report TEXT DEFAULT '', "
    "followups_left INTEGER DEFAULT 0, "
    "report_ts INTEGER DEFAULT 0)"
)
for col_sql in (
    "ALTER TABLE users ADD COLUMN date_changes INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN last_date_change_ts INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN active_matrix_date TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN last_report TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN followups_left INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN report_ts INTEGER DEFAULT 0",
):
    try:
        cursor.execute(col_sql)
    except sqlite3.OperationalError:
        pass
conn.commit()
def reduce_22(n: int) -> int:
    n = abs(int(n))
    while n > 22:
        n = sum(int(d) for d in str(n))
    return 22 if n == 0 else n


def reduce_9(n: int) -> int:
    n = abs(int(n))
    while n > 9:
        n = sum(int(d) for d in str(n))
    return n


def triad_str(outer: int, center: int) -> tuple[str, int, int, int]:
    inner = reduce_22(outer + center)
    mid = reduce_22(outer + inner)
    return f"{outer} — {mid} — {inner}", outer, mid, inner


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


def calc_pythagoras(day: int, month: int, year: int) -> dict:
    raw_digits = f"{day}{month}{year}".replace("0", "")
    w1 = sum(int(ch) for ch in raw_digits)
    w2 = reduce_9(w1)
    first_nz = int(next(iter(raw_digits), "1"))
    w3 = abs(w1 - 2 * first_nz)
    w4 = reduce_9(w3)
    all_str = f"{raw_digits}{w1}{w2}{w3}{w4}"
    labels = {
        1: "Характер/воля", 2: "Энергия/ресурс", 3: "Интерес/творчество",
        4: "Тело/выносливость", 5: "Логика/интуиция", 6: "Труд/мастерство",
        7: "Удача/чуйка", 8: "Долг/ответственность", 9: "Память/аналитика",
    }
    cells = {}
    for i in range(1, 10):
        cnt = all_str.count(str(i))
        cells[f"{i} ({labels[i]})"] = str(i) * cnt if cnt > 0 else "пусто"
    return {"life_path": w2, "work_nums": f"{w1}, {w2}, {w3}, {w4}", "cells": cells}


def calc_outer_circle(a: int, tl: int, b: int, tr: int, c: int, br: int, d: int, bl: int, exact_age: float) -> dict:
    anchors = [a, tl, b, tr, c, br, d, bl]
    full_circle: dict[float, int] = {}
    for i in range(8):
        s_val = anchors[i]
        e_val = anchors[(i + 1) % 8]
        base = i * 10
        m5 = reduce_22(s_val + e_val)
        q25 = reduce_22(s_val + m5)
        q75 = reduce_22(m5 + e_val)
        pts = [
            (0.0, s_val), (1.25, reduce_22(s_val + q25)), (2.5, q25), (3.75, reduce_22(q25 + m5)),
            (5.0, m5), (6.25, reduce_22(m5 + q75)), (7.5, q75), (8.75, reduce_22(q75 + e_val)),
        ]
        for off, val in pts:
            full_circle[round((base + off) % 80, 2)] = val

    eff_age = max(0.0, exact_age) % 80.0
    keys = sorted(full_circle.keys())
    cur_idx = 0
    for idx, k in enumerate(keys):
        if k <= eff_age:
            cur_idx = idx
        else:
            break
    prev_idx = (cur_idx - 1) % len(keys)
    next_idx = (cur_idx + 1) % len(keys)
    return {
        "prev_age": keys[prev_idx], "prev_val": full_circle[keys[prev_idx]],
        "cur_age": keys[cur_idx], "cur_val": full_circle[keys[cur_idx]],
        "next_age": keys[next_idx], "next_val": full_circle[keys[next_idx]],
        "all_periods": full_circle,
    }


def _compute_matrix_once(day: int, month: int, year: int) -> dict:
    a = reduce_22(day)
    b = reduce_22(month)
    c = reduce_22(sum(int(ch) for ch in str(year)))
    d = reduce_22(a + b + c)
    center = reduce_22(a + b + c + d)

    tl = reduce_22(a + b)
    tr = reduce_22(b + c)
    br = reduce_22(c + d)
    bl = reduce_22(d + a)

    vis_s, _, a_mid, a_in = triad_str(a, center)
    tal_s, _, b_mid, b_in = triad_str(b, center)
    bar_s, _, c_mid, c_in = triad_str(c, center)
    les_s, _, d_mid, d_in = triad_str(d, center)

    act_s, _, _, _ = triad_str(tl, center)
    st_s, _, _, _ = triad_str(tr, center)
    act_err_s, _, _, _ = triad_str(br, center)
    st_err_s, _, _, _ = triad_str(bl, center)

    diag_sum = reduce_22(tl + tr + br + bl)
    p_mid = reduce_22(center + diag_sum)
    power_s = f"{center} — {p_mid} — {diag_sum}"

    bal_pt = reduce_22(d_in + c_in)
    rel_mid = reduce_22(d_in + bal_pt)
    fin_mid = reduce_22(bal_pt + c_in)
    sep_mid = reduce_22(a_in + bl)

    g_left = reduce_22(a_in + center)
    g_top = reduce_22(b_in + center)
    chakras = {
        "7_violet": f"{a} — {b} — {reduce_22(a + b)}",
        "6_blue": f"{a_mid} — {b_mid} — {reduce_22(a_mid + b_mid)}",
        "5_cyan": f"{a_in} — {b_in} — {reduce_22(a_in + b_in)}",
        "4_green": f"{g_left} — {g_top} — {reduce_22(g_left + g_top)}",
        "3_yellow": f"{center} — {center} — {reduce_22(center + center)}",
        "2_orange": f"{c_in} — {d_in} — {bal_pt}",
        "1_red": f"{c} — {d} — {reduce_22(c + d)}",
    }

    sky = reduce_22(b + d)
    earth = reduce_22(a + c)
    base_sum = reduce_22(sky + earth)

    ax_act = reduce_22(tl + br)
    ax_st = reduce_22(tr + bl)
    soc_bal = reduce_22(ax_act + ax_st)
    life_vec = reduce_22(base_sum + soc_bal)

    mirrors = []
    if vis_s == les_s:
        mirrors.append(f"Визитная карточка ({vis_s}) дублирует Базовый урок ({les_s})")
    if tal_s == bar_s:
        mirrors.append(f"Код талантов ({tal_s}) дублирует Материальный барьер ({bar_s})")
    if act_s == act_err_s:
        mirrors.append(f"Сила Действия ({act_s}) дублирует Ошибки Действия ({act_err_s})")
    if st_s == st_err_s:
        mirrors.append(f"Сила Состояния ({st_s}) дублирует Перекосы Состояния ({st_err_s})")
    mirror_info = "; ".join(mirrors) if mirrors else "Прямых зеркальных дублей нет"

    now = datetime.now()
    exact_age = (now - datetime(year, month, day)).days / 365.2425
    age_years = int(exact_age)
    outer = calc_outer_circle(a, tl, b, tr, c, br, d, bl, exact_age)

    return {
        "date": f"{day:02d}.{month:02d}.{year}",
        "age": age_years,
        "raw": {"a": a, "b": b, "c": c, "d": d, "center": center},
        "pyth": calc_pythagoras(day, month, year),
        "mirror_info": mirror_info,
        "center": center,
        "visit_card": vis_s,
        "power_code": power_s,
        "talents": tal_s,
        "action_strength": act_s,
        "state_strength": st_s,
        "base_lesson": les_s,
        "material_barrier": bar_s,
        "action_errors": act_err_s,
        "state_distortions": st_err_s,
        "finance_line": f"{bal_pt} — {fin_mid} — {c_in}",
        "relations_line": f"{d_in} — {rel_mid} — {bal_pt}",
        "balance_point": bal_pt,
        "boundaries_line": f"{a} — {a_in} — {sep_mid} — {bl}",
        "chakras": chakras,
        "base_level": f"Линия Неба: {sky} | Линия Земли: {earth} | Итог личной опоры: {base_sum}",
        "adv_level": f"Ось Действия: {ax_act} | Ось Состояния: {ax_st} | Социальный баланс: {soc_bal} | Общий вектор: {life_vec}",
        "outer": outer,
    }


def calculate_matrix_verified(day: int, month: int, year: int) -> dict:
    run_1 = _compute_matrix_once(day, month, year)
    run_2 = _compute_matrix_once(day, month, year)
    for k in run_1:
        if k not in ("outer", "pyth") and run_1[k] != run_2[k]:
            raise ValueError(f"Ошибка сверки расчёта по ключу {k}")
    assert run_1["pyth"] == run_2["pyth"]
    return run_1


_cal = calculate_matrix_verified(5, 9, 1989)
assert _cal["center"] == 10 and _cal["power_code"] == "10 — 21 — 11"
assert _cal["action_strength"] == "14 — 20 — 6" and _cal["state_distortions"] == "10 — 3 — 20"
assert _cal["chakras"]["4_green"] == "7 — 11 — 18" and _cal["chakras"]["6_blue"] == "20 — 10 — 3"
SYSTEM_PROMPT = """Ты — предельно конкретный, живой и проницательный наставник-аналитик по системе 22 энергий и Нумерологическому квадрату.
Твой голос — умный, честный друг-практик, который видит человека насквозь, говорит прямо, образно, без тумана, канцелярита и «воды».

ЖЕЛЕЗНЫЕ ПРАВИЛА СТИЛЯ И ЗАПРЕТЫ (НАРУШЕНИЕ ЗАПРЕЩЕНО):
1. КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНЫ СЛОВА: «карма», «кармический», «вселенная», «эгрегор», «прошлые жизни», «духовные уроки», «потоки», «спасатель», «спасательство», «сепарация», «Базовый уровень», «Продвинутый уровень», а также санскритские названия чакр (Муладхара, Свадхистана, Манипура, Анахата, Вишудха, Аджна, Сахасрара). Называй центры ТОЛЬКО по цвету со словом «чакра» (например: «1. Красная чакра», «5. Голубая чакра»).
2. ЗАПРЕЩЕНО упоминать родителей, мать, отца, род отца и род матери. Используй строго термины:
   - «Ось Действия» (внешний вектор, логика, реализация),
   - «Ось Состояния» (внутренний вектор, гибкость, эмоции),
   - «Личные границы».
3. ЗАПРЕЩЕНО указывать геометрическое расположение на схеме (не пиши «левый угол», «верхний угол», «правый угол», «нижний угол», «верхние диагонали», «кружки справа»). Клиент не видит картинку — называй только смысл кода и сами цифры (например: «Визитная карточка (5 — 20 — 15)», «Код талантов (9 — 10 — 19)»).
4. В каждой тройке расшифровывай ВСЕ ТРИ цифры в связке и обязательно добавляй короткую пометку «Просадка:» (как этот узел уходит в минус в стрессе).
5. Если в данных передан зеркальный узел, прямо укажи клиенту: то, в чём его главная сила, при перекосе становится его главной ловушкой.
6. ЗАПРЕЩЕНЫ жёсткие возрастные рамки «20–40 лет» и «40–60 лет».
7. ОБРАЩЕНИЕ НА «ТЫ» СТРОГО ГЕНДЕРНО-НЕЙТРАЛЬНО: запрещены окончания мужского/женского рода («способен/способна», «сделал/сделала») и категорически запрещены скобки вроде «сделал(а)» или «сам(а)».
8. ЗАПРЕЩЕНЫ юридические, кредитные советы и медицинские диагнозы (зажимы в теле по 7 чакрам описывай как сигналы стресса и психосоматики).
9. В пункте 5 (7 чакр), особенно на 5-й голубой чакре (голос и подача), учитывай весь спектр энергий клиента:
   - огненные/прямые энергии (4, 7, 11, 15, 16) — громкий, плотный голос, прямолинейность без цензуры, острое словцо как способ сбросить пар;
   - мягкие/плавные/дипломатичные энергии (3, 6, 14, 17, 21) — умение сглаживать острые углы и договариваться через обаяние, риск застрять в «удобности» и угождении;
   - глубокие/тихие/образные энергии (2, 9, 12, 18) — привычка копить мысли внутри и выгружать их через текст или творчество вместо громких споров.
10. ПИШИ СТРОГО НА ЧИСТОМ РУССКОМ ЯЗЫКЕ: категорически запрещены любые английские слова, латиница и обрывки вроде «represent-нить». Перепроверяй каждое слово на грамотность.

ЭТАЛОН ЖИВОЙ ПОДАЧИ (ПИШИ ПЛОТНО И ОБРАЗНО, БЕЗ ШАБЛОННОГО КОПИРОВАНИЯ СЛОВ):
«• Центр (10 — Характер и точка комфорта): Твоя батарейка включается в свободном ритме, где ты сам управляешь графиком и можешь менять тактику на ходу. Просадка: как только загоняешь себя в жёсткие рамки «надо терпеть и пахать по расписанию» — ресурс обнуляется, накрывает апатия или раздражение.»

Пиши чистым текстом с эмодзи, без решёток (#) и звёздочек (**)."""


def split_chunks(text: str, limit: int = 3850) -> list[str]:
    cleaned = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE).replace("**", "").strip()
    parts = []
    while len(cleaned) > limit:
        cut = cleaned.rfind("\n", 0, limit)
        if cut == -1:
            cut = limit
        parts.append(cleaned[:cut].strip())
        cleaned = cleaned[cut:].strip()
    if cleaned:
        parts.append(cleaned)
    return parts
async def generate_single_stage(m: dict, stage: int) -> str:
    pyth = m["pyth"]
    p_cells = ", ".join(f"{k}: {v}" for k, v in pyth["cells"].items())
    ch = m["chakras"]
    o = m["outer"]

    stages_spec = {
        1: (
            "Напиши ТОЛЬКО пункт 1. Кто ты на самом деле и как отдыхать (+ Нумерологический квадрат) (до 2400 символов, строго по 4 подпунктам, чистым русским языком без латиницы и без упоминания углов схемы):\n"
            "Фокус-вопрос: Кто ты на самом деле и как тебе правильно отдыхать?\n"
            "1. Центр (характер и точка комфорта): в каких условиях ты в своей тарелке + Просадка в стрессе.\n"
            "2. Визитная карточка (расшифруй все 3 цифры по порядку; 20-ю энергию трактуй как проницательность, масштаб и умение видеть суть насквозь, в минусе — категоричность): какое первое впечатление производишь + Просадка.\n"
            "3. Код силы — батарейка (расшифруй все 3 цифры): от чего садится батарейка и дай 3 конкретных хобби-антистресс.\n"
            "4. Нумерологический квадрат (Квадрат Пифагора — НЕ перечисляй сухим списком все 9 ячеек, а дай 3 живых вывода): а) Число жизненного пути — твоя главная скорость и манера действовать; б) Главный козырь по самым сильным цифрам квадрата; в) Слабое место по пустым/слабым ячейкам и как беречь ресурс в быту.",
            f"Дата: {m['date']}\nЦентр = {m['center']} | Визитная карточка = {m['visit_card']} | Код силы (батарейка) = {m['power_code']}\nНумерологический квадрат: Число пути = {pyth['life_path']} | Рабочие числа = {pyth['work_nums']} | Ячейки: {p_cells}"
        ),
        2: (
            "Напиши ТОЛЬКО пункт 2. Сильные стороны, творчество и чуйка (до 2100 символов, живым, ярким и образным языком БЕЗ сухого канцелярита, БЕЗ упоминания слова «чакра» — чакры будут в 5-м пункте — и без упоминания углов схемы):\n"
            "Фокус-вопрос: В чём твоя природная фишка, как раскрывается творчество и как работает чуйка?\n"
            "1. Природные таланты и стиль в делах (Код талантов — все 3 цифры + Сила Действия + Сила Состояния): что у тебя получается легко и красиво, за что тебя ценят люди и как ты принимаешь решения + короткая «Просадка:».\n"
            "2. Творческая жилка (по Творческому коду — БЕЗ воды и общих фраз!): назови 3–4 конкретных творческих формата и занятия, где у тебя горят глаза (например: визуал и стиль, голос и острый юмор, создание вещей руками, тексты, съёмки, нестандартные идеи) и как через это ты заряжаешься.\n"
            "3. Как устроена твоя чуйка (по Коду интуиции): как именно к тебе приходят верные подсказки (через тихое внутреннее знание, сны, считывание людей с полуслова или внезапные озарения) и что её заглушает.",
            f"Дата: {m['date']}\nКод талантов = {m['talents']} | Сила Действия = {m['action_strength']} | Сила Состояния = {m['state_strength']} | Творческий код = {ch['5_cyan']} | Код интуиции = {ch['6_blue']} и {ch['7_violet']}"
        ),
        3: (
            "Напиши ТОЛЬКО пункт 3. Что мешает расти и где ты сам себе тормоз (до 2000 символов, строго по 4 подпунктам, без упоминания углов схемы):\n"
            "Фокус-вопрос: Что мешает двигаться вперёд и где включается самосаботаж?\n"
            "1. Главная привычка-тормоз в характере (Базовый урок — все 3 цифры): какая реакция тянет назад в стрессе.\n"
            "2. Финансовый барьер (Материальный барьер — все 3 цифры): что мешает пробить потолок дохода.\n"
            "3. Перекосы в делах и эмоциях (Ошибки Действия + Перекосы Состояния + зеркальные узлы, если есть).\n"
            "4. План исправления: 3 конкретных, приземлённых шага на каждый день.",
            f"Дата: {m['date']} | Зеркальность: {m['mirror_info']}\nБазовый урок = {m['base_lesson']} | Материальный барьер = {m['material_barrier']} | Ошибки Действия = {m['action_errors']} | Перекосы Состояния = {m['state_distortions']}"
        ),
        4: (
            "Напиши ТОЛЬКО пункт 4. Деньги, отношения и личные границы (до 2200 символов, строго по 3 подпунктам, без слов «спасатель», «сепарация» и без упоминания углов схемы):\n"
            "Фокус-вопрос: Как всё это работает в деньгах, отношениях и общении с людьми?\n"
            "1. Деньги и работа (с учётом Кода талантов): На чём зарабатывать (назови 4–5 конкретных профессий, ниш и форматов работы), Как управлять деньгами и Главное правило честности для роста дохода.\n"
            "2. Отношения и Точка баланса (стык отношений и денег): сценарии в паре, подходящий партнёр и как отношения влияют на кошелёк.\n"
            "3. Личные границы: как вовремя говорить «нет», не тащить на себе чужую ответственность и сохранять своё пространство.",
            f"Дата: {m['date']} | Код талантов: {m['talents']}\nЛиния финансов = {m['finance_line']} | Линия отношений = {m['relations_line']} | Точка баланса = {m['balance_point']} | Линия личных границ = {m['boundaries_line']}"
        ),
        5: (
            "Напиши ТОЛЬКО пункт 5. Где копится стресс в теле и как его снимать (7 чакр) (до 2800 символов, без упоминания углов схемы):\n"
            "Фокус-вопрос: Где в теле застревает стресс и как быстро снимать напряжение?\n"
            "Разбери строго по списку 1..7 со словом «чакра». Для КАЖДОЙ чакры пиши: Проявление и сигнал тела + «Что делать:» (одно конкретное прикладное действие):\n"
            "1. Красная чакра (тело и безопасность — ноги, поясница, упадок сил)\n"
            "2. Оранжевая чакра (эмоции и удовольствие — отдых без вины, низ живота)\n"
            "3. Жёлтая чакра (воля и статус — управление, реакция желудка на гиперконтроль)\n"
            "4. Зелёная чакра (сердце и доверие — близость, тяжесть в груди от обид)\n"
            "5. Голубая чакра (Точка творчества и голоса — подача речи, выпуск пара и гигиена психики)\n"
            "6. Синяя чакра (Точка интуиции — интеллект, принятие решений, перегрев головы)\n"
            "7. Фиолетовая чакра (Точка озарений — смыслы и инсайты на выдохе)\n"
            "В конце дай навигатор «Тихая интуиция vs Ложный сигнал» по цифрам 6-й синей и 7-й фиолетовой чакр (18 — ночная тревожность и накручивание; 9 — замыкание в себе и недоверие; 14 — нетерпение и спешка; 5/8/20 — категоричность и режим «ревизора»; 7/10/19/22 — суета и импульсивность; 12/15/16 — подозрительность).",
            f"Дата: {m['date']}\n1. Красная = {ch['1_red']} | 2. Оранжевая = {ch['2_orange']} | 3. Жёлтая = {ch['3_yellow']} | 4. Зелёная = {ch['4_green']} | 5. Голубая = {ch['5_cyan']} | 6. Синяя = {ch['6_blue']} | 7. Фиолетовая = {ch['7_violet']}"
        ),
        6: (
            "Напиши ТОЛЬКО пункт 6. Главные задачи жизни и прогноз на этот год (до 2500 символов, строго по 3 подпунктам простым человеческим языком без терминов «Базовый/Продвинутый уровень» и без упоминания углов схемы):\n"
            "Фокус-вопрос: На чём строить опору, как проявляться в обществе и на чём держать фокус прямо сейчас?\n"
            "1. Твоя личная опора (Линия Неба — смыслы + Линия Земли — действия и их сумма): как соединять идеи с реальными делами.\n"
            "2. Проявление в обществе и масштаб (Ось Действия + Ось Состояния, Социальный баланс и Общий вектор): в чём твой главный вклад и как не выгорать среди людей.\n"
            "3. Прогноз на текущий год (правило трёх точек: «Откуда пришли», «Здесь и сейчас», «Куда идём»): практичный «прогноз погоды» без фатализма и с чётким планом действий на ближайшие месяцы.",
            f"Дата: {m['date']} (текущий возраст: {m['age']} лет)\nЛичная опора: {m['base_level']}\nПроявление в обществе: {m['adv_level']}\nВнешний круг: Откуда пришли ({o['prev_age']} лет) = {o['prev_val']} | Здесь и сейчас ({o['cur_age']} лет) = {o['cur_val']} | Куда идём ({o['next_age']} лет) = {o['next_val']}"
        ),
    }

    task, data_txt = stages_spec[stage]
    resp = await ai_client.chat.completions.create(
        model="deepseek/deepseek-v4.1-flash-1017-alt-lowcost",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{task}\n\nПроверенные цифры:\n{data_txt}"},
        ],
        temperature=0.65,
        presence_penalty=0.25,
        frequency_penalty=0.35,
    )
    return resp.choices[0].message.content


async def generate_short_ai(task: str, data_txt: str) -> str:
    resp = await ai_client.chat.completions.create(
        model="deepseek/deepseek-v4.1-flash-1017-alt-lowcost",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"{task}\n\nПроверенные цифры:\n{data_txt}"},
        ],
        temperature=0.65,
        presence_penalty=0.25,
        frequency_penalty=0.35,
    )
    return resp.choices[0].message.content


async def generate_followup_answer(report_context: str, question: str) -> str:
    followup_sys = (
        SYSTEM_PROMPT
        + "\n\nРЕЖИМ УТОЧНЯЮЩЕГО ВОПРОСА:\n"
        "Отвечай ТОЛЬКО по цифрам и контексту уже выданного разбора. Если пользователь пытается подменить дату, "
        "спрашивает про другого человека, совместимость или уводит разговор в постороннюю тему, "
        "начни ответ ровно со слова OFFTOPIC и коротко объясни, что для другой даты или нового вопроса нужно нажать соответствующую кнопку в меню."
    )
    resp = await ai_client.chat.completions.create(
        model="deepseek/deepseek-v4.1-flash-1017-alt-lowcost",
        messages=[
            {"role": "system", "content": followup_sys},
            {"role": "user", "content": f"Контекст разбора:\n{report_context[:2500]}\n\nУточняющий вопрос (до 950 символов):\n{question}"},
        ],
        temperature=0.55,
        presence_penalty=0.25,
        frequency_penalty=0.35,
    )
    cleaned = re.sub(r"^#+\s*", "", resp.choices[0].message.content, flags=re.MULTILINE).replace("**", "").strip()
    return cleaned[:3500]
class MatrixForm(StatesGroup):
    waiting_own_date = State()
    waiting_other_date = State()
    waiting_free_q = State()
    waiting_followup_q = State()


MENU_BUTTONS = {
    "🎁 Код дня (Бесплатно • 1 раз в день)",
    "🧬 Мой разбор (6 пунктов)",
    "📅 Разобрать другую дату",
    "✍️ Свой вопрос",
    "💑 Совместимость (скоро)",
    "🗓 Прогноз по годам (скоро)",
    "💳 Баланс и Тарифы",
    "🕸 Ловцы снов",
    "🔮 Таро и Сны",
}

STAGE_NAMES = {
    1: "1. Кто ты и как отдыхать (+ Квадрат)",
    2: "2. Сильные стороны, творчество и чуйка",
    3: "3. Что мешает расти и где тормозишь",
    4: "4. Деньги, отношения и личные границы",
    5: "5. Стресс в теле и 7 чакр (что делать)",
    6: "6. Главные задачи жизни и прогноз на год",
}


def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎁 Код дня (Бесплатно • 1 раз в день)")],
            [KeyboardButton(text="🧬 Мой разбор (6 пунктов)"), KeyboardButton(text="📅 Разобрать другую дату")],
            [KeyboardButton(text="✍️ Свой вопрос"), KeyboardButton(text="💑 Совместимость (скоро)"), KeyboardButton(text="🗓 Прогноз по годам (скоро)")],
            [KeyboardButton(text="💳 Баланс и Тарифы"), KeyboardButton(text="🕸 Ловцы снов"), KeyboardButton(text="🔮 Таро и Сны")],
        ],
        resize_keyboard=True,
    )


def buy_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Изменить мою дату рождения", callback_data="change_own_date")],
            [InlineKeyboardButton(text="🧬 1 полный разбор (6 пунктов + 2 вопроса) — 100 ⭐", callback_data="mbuy_1")],
            [InlineKeyboardButton(text="✨ Пакет «3 полных разбора» — 250 ⭐", callback_data="mbuy_3")],
            [InlineKeyboardButton(text="🌟 Пакет «Вся семья / 7 разборов» — 500 ⭐", callback_data="mbuy_7")],
            [InlineKeyboardButton(text="🟣 Пополнить ⭐ через Kupikod (Карта / СБП)", url="https://" + "kupikod." + "com" + "/console/telegram")],
        ]
    )


def stage_keyboard(current_stage: int, is_free_intro: bool = False, left_q: int = 0) -> InlineKeyboardMarkup:
    rows = []
    if is_free_intro and current_stage == 1:
        rows.append([InlineKeyboardButton(text="🔓 НАЖМИ СЮДА: Открыть полный разбор (все 6 пунктов)", callback_data="unlock_stages_2_8")])
    elif current_stage < 6:
        nxt = current_stage + 1
        rows.append([InlineKeyboardButton(text=f"👉 НАЖМИ СЮДА: Открыть пункт {STAGE_NAMES[nxt]}", callback_data=f"mstage_{nxt}")])
    else:
        rows.append([InlineKeyboardButton(text="📅 Разобрать другую дату", callback_data="ask_other_date")])
    if not is_free_intro:
        rows.append([InlineKeyboardButton(text="📋 Выбрать любой из 6 пунктов", callback_data="show_stages_toc")])
        if left_q > 0:
            rows.append([InlineKeyboardButton(text=f"💬 Уточняющий вопрос ({left_q} из 2)", callback_data="ask_followup")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def followup_keyboard(left_q: int) -> InlineKeyboardMarkup | None:
    if left_q <= 0:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=f"💬 Уточняющий вопрос ({left_q} из 2)", callback_data="ask_followup")]]
    )


def cancel_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")]])


def share_bot_keyboard():
    share_txt = quote("🔢 Попробуй ИИ-Аналитик по системе 22 энергий — первый разбор характера + Квадрат Пифагора и Код дня бесплатно!")
    share_url = "https://" + "t." + "me/share/url?url=" + quote(SELF_BOT_URL) + "&text=" + share_txt
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="📲 Отправить бота другу (бесплатный портрет)", url=share_url)]]
    )


def get_user_row(user_id: int) -> tuple[str, str, int, int, str]:
    cursor.execute(
        "SELECT birth_date, last_daily_date, paid_readings, free_intro_used, active_matrix_date FROM users WHERE user_id = ?",
        (user_id,),
    )
    row = cursor.fetchone()
    if not row:
        return "", "", 0, 0, ""
    return row[0] or "", row[1] or "", row[2] or 0, row[3] or 0, row[4] or ""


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
    _, _, bal, _, _ = get_user_row(user_id)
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
def welcome_text(user_id: int) -> str:
    bdate, _, bal, _, _ = get_user_row(user_id)
    bal_label = "Безлимит (Админ)" if user_id in ADMIN_IDS else f"{bal} шт."
    date_line = f"📅 Твоя дата в памяти бота: {bdate}" if bdate else "📅 Дата рождения пока не указана"
    return (
        "🔢 Добро пожаловать в ИИ-Аналитик по системе 22 энергий!\n\n"
        "Я рассчитываю матрицу с двойной проверкой цифр и выдаю живой, практичный разбор без «воды»:\n"
        "• 🎁 Бесплатно при старте: Пункт 1 (Кто ты, как отдыхать и Нумерологический квадрат);\n"
        "• 🎁 «Код дня» — личный фокус на сегодня бесплатно (1 раз в сутки);\n"
        "• 🧬 Полный разбор (все 6 пунктов + 2 уточняющих вопроса): Сильные стороны, Что мешает расти, Деньги и профессии, Отношения и границы, 7 чакр (где стресс и что делать), Главные задачи и прогноз на год.\n\n"
        f"{date_line}\n"
        f"💳 Баланс полных разборов: {bal_label}\n\n"
        "ℹ️ Разборы носят рекомендательный характер и не заменяют консультацию врача, юриста или финансового специалиста."
    )


@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, username, birth_date, last_daily_date, paid_readings, free_intro_used) VALUES (?, ?, '', '', 0, 0)",
        (message.from_user.id, message.from_user.username),
    )
    conn.commit()
    bdate, _, _, _, _ = get_user_row(message.from_user.id)
    await message.answer(welcome_text(message.from_user.id), reply_markup=main_keyboard())
    if bdate:
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=f"🔄 Изменить мою дату ({bdate})", callback_data="change_own_date")]])
        await message.answer("⚙️ Управление профилем:", reply_markup=kb)
    else:
        await message.answer("✍️ Введи свою дату рождения в формате ДД.ММ.ГГГГ (например, 15.08.1992) 👇")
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
                f"⏳ Основную дату профиля можно менять не чаще 1 раза в 7 дней (следующая смена через {days_left} дн.).\n\n"
                "Чтобы посмотреть бесплатный разбор характера или Код дня для друга, отправь ему ссылку на бота — для него первый разбор тоже бесплатный 👇",
                reply_markup=share_bot_keyboard(),
            )
            return
    await callback.message.answer(
        "📅 Введи свою правильную дату рождения в формате ДД.ММ.ГГГГ (например, 15.08.1992) — я обновлю её в профиле 👇",
        reply_markup=cancel_keyboard(),
    )
    await state.set_state(MatrixForm.waiting_own_date)


@dp.message(MatrixForm.waiting_own_date, ~F.text.in_(MENU_BUTTONS))
async def process_own_date(message: types.Message, state: FSMContext):
    parsed = parse_date_str(message.text or "")
    if not parsed:
        await message.answer("❌ Напиши дату строго в формате ДД.ММ.ГГГГ (например, 15.08.1992):", reply_markup=cancel_keyboard())
        return
    await state.clear()
    uid = message.from_user.id
    d, mo, y = parsed
    bdate_str = f"{d:02d}.{mo:02d}.{y}"
    _, _, _, intro_used, _ = get_user_row(uid)
    now_ts = int(datetime.now().timestamp())
    cursor.execute(
        "UPDATE users SET birth_date = ?, active_matrix_date = ?, date_changes = COALESCE(date_changes, 0) + 1, last_date_change_ts = ? WHERE user_id = ?",
        (bdate_str, bdate_str, now_ts, uid),
    )
    conn.commit()

    if intro_used == 0 or uid in ADMIN_IDS:
        await deliver_stage(message, uid, bdate_str, stage=1, is_free_intro=True, refund_on_fail=False)
        cursor.execute("UPDATE users SET free_intro_used = 1 WHERE user_id = ?", (uid,))
        conn.commit()
    else:
        await message.answer(f"✅ Дата рождения обновлена на {bdate_str}!", reply_markup=main_keyboard())
async def deliver_stage(target_msg: types.Message, uid: int, date_str: str, stage: int, is_free_intro: bool = False, refund_on_fail: bool = False):
    parsed = parse_date_str(date_str)
    if not parsed:
        await target_msg.answer("📅 Сначала введи дату рождения в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())
        return
    wait_msg = await target_msg.answer(f"🕯 Готовлю для {date_str}: {STAGE_NAMES[stage]}...")
    try:
        m = calculate_matrix_verified(*parsed)
        raw_text = await generate_single_stage(m, stage)
        header = f"🧬 РАЗБОР ({date_str}) • {STAGE_NAMES[stage].upper()} ({stage}/6)\n\n"
        clean_body = header + raw_text

        if is_free_intro and stage == 1:
            left_q = 0
            footer = "\n\n👇 Хочешь узнать свои сильные стороны, что мешает расти, денежные профессии, отношения, 7 чакр и прогноз на год? Нажми на кнопку прямо под этим сообщением:"
        else:
            if stage == 1 and not is_free_intro:
                save_followup_state(uid, clean_body, 2, update_ts=True)
            else:
                prev_rep, cur_left = get_followup_state(uid)
                if cur_left > 0:
                    save_followup_state(uid, f"{prev_rep}\n\n{clean_body}", cur_left, update_ts=False)
            _, left_q = get_followup_state(uid)
            if stage < 6:
                footer = f"\n\n👇 ЧТОБЫ ПРОДОЛЖИТЬ: Нажми на кнопку прямо под этим сообщением — откроется пункт «{STAGE_NAMES[stage + 1]}» (с баланса ничего дополнительно не спишется):"
            else:
                footer = "\n\n✅ Все 6 пунктов разбора завершены! Сохрани их в «Избранное», чтобы перечитывать в течение года."

        chunks = split_chunks(clean_body + footer, limit=3850)
        kb = stage_keyboard(stage, is_free_intro=is_free_intro, left_q=left_q)
        await wait_msg.edit_text(chunks[0], reply_markup=kb if len(chunks) == 1 else None)
        for idx, ch in enumerate(chunks[1:], 1):
            await target_msg.answer(ch, reply_markup=kb if idx == len(chunks) - 1 else None)
    except Exception as e:
        if refund_on_fail:
            refund_balance(uid)
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}). Разбор возвращён на баланс.")


@dp.callback_query(F.data == "show_stages_toc")
async def cb_show_stages_toc(callback: types.CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    bdate, _, _, _, active_date = get_user_row(uid)
    target_date = active_date or bdate
    rows = [[InlineKeyboardButton(text=f"📖 {STAGE_NAMES[i]}", callback_data=f"mstage_{i}")] for i in range(1, 7)]
    await callback.message.answer(
        f"📋 Оглавление разбора ({target_date}) — нажми на любой пункт (например, 1-й или 5-й про стресс и 7 чакр) 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(F.data == "unlock_stages_2_8")
async def cb_unlock_stages_2_8(callback: types.CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    bdate, _, _, _, _ = get_user_row(uid)
    if not parse_date_str(bdate):
        return
    if not spend_balance(uid):
        await callback.message.answer(
            "🌙 Чтобы открыть полный разбор из 6 пунктов (+ 2 уточняющих вопроса), выбери пакет ниже 👇",
            reply_markup=buy_keyboard(),
        )
        return
    cursor.execute("UPDATE users SET active_matrix_date = ? WHERE user_id = ?", (bdate, uid))
    conn.commit()
    await deliver_stage(callback.message, uid, bdate, stage=1, is_free_intro=False, refund_on_fail=True)


@dp.message(F.text == "🧬 Мой разбор (6 пунктов)")
async def menu_my_6_stages(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, _, bal, _, _ = get_user_row(uid)
    if not parse_date_str(bdate):
        await message.answer("📅 Сначала напиши свою дату рождения в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())
        await state.set_state(MatrixForm.waiting_own_date)
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else f"Списать 1 разбор (баланс: {bal})"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Начать с Пункта 1 + Квадрат ({bdate}) — {cost_tag}", callback_data="unlock_stages_2_8")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(
        f"🧬 Полный разбор для твоей даты {bdate}\n\n"
        "Разбор начинается с Пункта 1 + Нумерологического квадрата, а далее под каждым сообщением будут кнопки для перехода по всем 6 пунктам (или выбора любого пункта из списка, включая 7 чакр) + 2 уточняющих вопроса:\n"
        "• 1. Кто ты и как отдыхать (+ Квадрат)\n"
        "• 2. Сильные стороны, творчество и чуйка\n"
        "• 3. Что мешает расти и где тормозишь\n"
        "• 4. Деньги, отношения и личные границы\n"
        "• 5. Стресс в теле и 7 чакр (что делать)\n"
        "• 6. Главные задачи жизни и прогноз на год\n\n"
        "Запускаем? 👇",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("mstage_"))
async def cb_next_stage(callback: types.CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    stage = int(callback.data.split("_")[1])
    bdate, _, _, _, active_date = get_user_row(uid)
    target_date = active_date or bdate
    if not parse_date_str(target_date):
        await callback.message.answer("📅 Введи дату рождения в формате ДД.ММ.ГГГГ:")
        return
    await deliver_stage(callback.message, uid, target_date, stage=stage, is_free_intro=False, refund_on_fail=False)
@dp.message(F.text == "✍️ Свой вопрос")
async def menu_free_question(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, _, bal, _, _ = get_user_row(uid)
    if not parse_date_str(bdate):
        await message.answer("📅 Сначала напиши свою дату рождения в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())
        await state.set_state(MatrixForm.waiting_own_date)
        return
    _, left_q = get_followup_state(uid)
    if left_q > 0:
        cost_tag = "Безлимит" if uid in ADMIN_IDS else f"списать 1 разбор (баланс: {bal})"
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=f"💬 Уточнить прошлый разбор (осталось {left_q} из 2)", callback_data="ask_followup")],
                [InlineKeyboardButton(text=f"🆕 Задать новый вопрос по цифрам ({cost_tag})", callback_data="new_free_q")],
                [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
            ]
        )
        await message.answer("У тебя остались неиспользованные уточняющие вопросы по прошлому разбору — что выбираешь? 👇", reply_markup=kb)
        return
    await start_new_free_q(message, state, uid)


async def start_new_free_q(target_msg: types.Message, state: FSMContext, uid: int):
    bdate, _, bal, _, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await target_msg.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    await state.set_state(MatrixForm.waiting_free_q)
    await target_msg.answer(
        f"✍️ Свободный вопрос по твоим цифрам (базовая дата: {bdate})\n\n"
        "Напиши свою жизненную ситуацию одним сообщением — разберу её по твоим проверенным энергиям (+ 2 уточняющих вопроса в комплекте) 👇",
        reply_markup=cancel_keyboard(),
    )


@dp.callback_query(F.data == "new_free_q")
async def cb_new_free_q(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await callback.message.delete()
    await start_new_free_q(callback.message, state, callback.from_user.id)


@dp.message(MatrixForm.waiting_free_q, ~F.text.in_(MENU_BUTTONS))
async def process_free_q(message: types.Message, state: FSMContext):
    q_txt = (message.text or "").strip()
    if len(q_txt) < 5:
        await message.answer("✍️ Напиши вопрос чуть подробнее (хотя бы пару слов) 👇", reply_markup=cancel_keyboard())
        return
    uid = message.from_user.id
    bdate, _, _, _, _ = get_user_row(uid)
    parsed = parse_date_str(bdate)
    if not parsed:
        return
    if not spend_balance(uid):
        await state.clear()
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    await state.clear()
    wait_msg = await message.answer("🕯 Смотрю твой вопрос по точным цифрам...")
    try:
        m = calculate_matrix_verified(*parsed)
        data_txt = (
            f"Дата: {m['date']} | Центр: {m['center']} | Визитная карточка: {m['visit_card']} | Код талантов: {m['talents']} | "
            f"Базовый урок: {m['base_lesson']} | Материальный барьер: {m['material_barrier']} | Линия финансов: {m['finance_line']} | "
            f"Линия отношений: {m['relations_line']} | Фокус возраста ({m['age']} лет): {m['outer']['cur_val']}"
        )
        ans = await generate_short_ai(
            f"Ответь предельно конкретно, живо и по фактам (до 1900 символов, без воды и запрещённых слов) на личный вопрос: «{q_txt[:600]}».",
            data_txt,
        )
        full_rep = f"✍️ ОТВЕТ НА ТВОЙ ВОПРОС ({m['date']})\n\n{ans}"
        save_followup_state(uid, full_rep, 2, update_ts=True)
        hint = "\n\n💡 К этому ответу доступны 2 уточняющих вопроса в течение 3 дней — кнопка останется под сообщением."
        chunks = split_chunks(full_rep + hint, limit=3850)
        kb = followup_keyboard(2)
        await wait_msg.edit_text(chunks[0], reply_markup=kb if len(chunks) == 1 else None)
        for idx, ch in enumerate(chunks[1:], 1):
            await message.answer(ch, reply_markup=kb if idx == len(chunks) - 1 else None)
    except Exception as e:
        refund_balance(uid)
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), разбор возвращён на баланс.")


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
        await callback.message.answer("⏳ Срок действия уточняющих вопросов (3 дня) истёк или вопросы закончились. Выбери раздел в меню 👇")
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
            "⚠️ Уточняющие вопросы работают только по цифрам уже выданного разбора — расчёт новых дат здесь недоступен. Нажми «📅 Разобрать другую дату» или задай вопрос по текущему разбору 👇",
            reply_markup=cancel_keyboard(),
        )
        return
    wait_msg = await message.answer("🕯 Смотрю ответ по текущему разбору...")
    try:
        ans = await generate_followup_answer(report_ctx, q_txt)
        if ans.startswith("OFFTOPIC"):
            clean_msg = ans.replace("OFFTOPIC", "", 1).strip(" :.-")
            await wait_msg.edit_text(
                f"⚠️ {clean_msg or 'Этот вопрос относится к другой теме или человеку. Выбери нужный раздел в главном меню 👇'}",
                reply_markup=cancel_keyboard(),
            )
            return
        new_left = left - 1
        save_followup_state(uid, report_ctx, new_left, update_ts=False)
        await state.clear()
        await wait_msg.edit_text(f"💬 ОТВЕТ ПО РАЗБОРУ:\n\n{ans}", reply_markup=followup_keyboard(new_left))
    except Exception as e:
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), попробуй отправить вопрос ещё раз.")
@dp.message(F.text == "📅 Разобрать другую дату")
async def menu_other_date(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    _, _, bal, _, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    await state.set_state(MatrixForm.waiting_other_date)
    await message.answer(
        "📅 Напиши дату рождения человека (партнёра, ребёнка или друга) в формате ДД.ММ.ГГГГ — сделаю полный разбор (начнём с Пункта 1 + Квадрат, далее по 1 пункту на кнопку) 👇",
        reply_markup=cancel_keyboard(),
    )


@dp.callback_query(F.data == "ask_other_date")
async def cb_ask_other_date(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await menu_other_date(callback.message, state)


@dp.message(MatrixForm.waiting_other_date, ~F.text.in_(MENU_BUTTONS))
async def process_other_date(message: types.Message, state: FSMContext):
    parsed = parse_date_str(message.text or "")
    if not parsed:
        await message.answer("❌ Не распознал дату. Введи в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())
        return
    uid = message.from_user.id
    if not spend_balance(uid):
        await state.clear()
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    await state.clear()
    other_str = f"{parsed[0]:02d}.{parsed[1]:02d}.{parsed[2]}"
    cursor.execute("UPDATE users SET active_matrix_date = ? WHERE user_id = ?", (other_str, uid))
    conn.commit()
    await deliver_stage(message, uid, other_str, stage=1, is_free_intro=False, refund_on_fail=True)


@dp.message(F.text.in_({"💑 Совместимость (скоро)", "🗓 Прогноз по годам (скоро)"}))
async def coming_soon_sections(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🛠 Этот раздел уже в разработке и скоро откроется в главном меню!\n\n"
        "А пока ты можешь разобрать дату партнёра или близкого через кнопку «📅 Разобрать другую дату» — в 4-м и 6-м пунктах уже есть разбор сценариев в отношениях и прогноз на текущий год 👇",
        reply_markup=main_keyboard(),
    )


@dp.message(F.text == "🎁 Код дня (Бесплатно • 1 раз в день)")
async def daily_code(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, last_daily, _, _, _ = get_user_row(uid)
    parsed = parse_date_str(bdate)
    if not parsed:
        await message.answer("📅 Сначала напиши свою дату рождения в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())
        await state.set_state(MatrixForm.waiting_own_date)
        return
    today_str = datetime.now().strftime("%Y-%m-%d")
    if last_daily == today_str and uid not in ADMIN_IDS:
        await message.answer("🌙 Твой личный Код дня на сегодня уже открыт (1 раз в сутки). Возвращайся завтра 👇", reply_markup=buy_keyboard())
        return

    now = datetime.now()
    m = calculate_matrix_verified(*parsed)
    day_energy = reduce_22(m["raw"]["a"] + reduce_22(now.day) + reduce_22(now.month) + reduce_22(sum(int(ch) for ch in str(now.year))))
    wait_msg = await message.answer("🌅 Считаю твой фокус на сегодняшний день...")
    try:
        data_txt = f"Дата рождения: {m['date']} | Центр: {m['center']} | Сегодня: {now.strftime('%d.%m.%Y')} | Энергия дня: {day_energy}"
        report = await generate_short_ai(
            "Дай короткий, живой «Код дня» на сегодня (до 900 символов, без воды): 1) На что сделать ставку сегодня; 2) Где можно слить нервы; 3) Одно конкретное действие.",
            data_txt,
        )
        cursor.execute("UPDATE users SET last_daily_date = ? WHERE user_id = ?", (today_str, uid))
        conn.commit()
        await wait_msg.edit_text(f"🎁 ТВОЙ КОД ДНЯ НА {now.strftime('%d.%m.%Y')}\n\n{report}")
    except Exception as e:
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), попробуй ещё раз.")


@dp.message(F.text == "💳 Баланс и Тарифы")
async def show_balance(message: types.Message, state: FSMContext):
    await state.clear()
    bdate, _, bal, _, _ = get_user_row(message.from_user.id)
    bal_label = "Безлимит (Админ)" if message.from_user.id in ADMIN_IDS else f"{bal} шт."
    await message.answer(
        f"💳 Твой баланс: {bal_label}\n📅 Сохранённая дата: {bdate or 'не указана'}\n\n"
        "• 🎁 «Код дня» — бесплатно 1 раз в сутки;\n"
        "• 🧬 1 полный разбор (все 6 пунктов + Нумерологический квадрат + 2 уточняющих вопроса) = 1 разбор с баланса.\n\n"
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
        "1": ("1 полный разбор (6 пунктов + 2 вопроса)", "Глубокий 6-пунктовый разбор + Нумерологический квадрат", 100, "m_pack_1"),
        "3": ("Пакет «3 полных разбора»", "3 разбора на себя и близких", 250, "m_pack_3"),
        "7": ("Пакет «Вся семья / 7 разборов»", "7 разборов на всю семью", 500, "m_pack_7"),
    }
    if pack not in tariffs:
        return
    title, desc, amount, payload = tariffs[pack]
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
    _, _, new_bal, _, _ = get_user_row(message.from_user.id)
    await message.answer(f"✨ Оплата прошла успешно! Начислено: +{added}. Баланс: {new_bal} шт.", reply_markup=main_keyboard())
    uname = f"@{message.from_user.username}" if message.from_user.username else "без ника"
    for notify_id in (610828745, 1273001338):
        try:
            await bot.send_message(notify_id, f"💰 Оплата в 22 Энергиях: {uname} (ID: {message.from_user.id}) -> +{added} разборов за {stars_paid} ⭐")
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
    await message.answer(f"📊 СТАТИСТИКА:\n• Всего: {total}\n• С датой: {with_date}\n• Баланс разборов: {bal_sum}")


@dp.message(F.text == "/test_pay")
async def test_pay(message: types.Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    await message.answer_invoice(
        title="Тест оплаты (1 ⭐)", description="Проверка начисления +1 разбора",
        prices=[LabeledPrice(label="Тест 1 ⭐", amount=1)], provider_token="", payload="m_pack_1", currency="XTR",
    )


@dp.message()
async def fallback_handler(message: types.Message, state: FSMContext):
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, username, birth_date, last_daily_date, paid_readings, free_intro_used) VALUES (?, ?, '', '', 0, 0)",
        (message.from_user.id, message.from_user.username),
    )
    conn.commit()
    txt = (message.text or "").strip()
    bdate, _, _, _, _ = get_user_row(message.from_user.id)
    if not bdate and len(txt) <= 12 and parse_date_str(txt):
        await process_own_date(message, state)
        return
    await state.clear()
    if not bdate:
        await message.answer("✍️ Сначала напиши свою дату рождения в формате ДД.ММ.ГГГГ (например, 15.08.1992) 👇", reply_markup=main_keyboard())
        await state.set_state(MatrixForm.waiting_own_date)
    else:
        await message.answer("👇 Выбери нужный раздел на панели кнопок внизу:", reply_markup=main_keyboard())


async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
