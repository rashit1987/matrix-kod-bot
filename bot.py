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

ADMIN_IDS = {610828745, 1273001338, 400463365, 1976688087}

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
    "report_ts INTEGER DEFAULT 0, "
    "gender TEXT DEFAULT '', "
    "custom_name TEXT DEFAULT '')"
)
for col_sql in (
    "ALTER TABLE users ADD COLUMN date_changes INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN last_date_change_ts INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN active_matrix_date TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN last_report TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN followups_left INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN report_ts INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN gender TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN custom_name TEXT DEFAULT ''",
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


def age_energy_at(full_circle: dict[float, int], age_years: float) -> int:
    eff = max(0.0, age_years) % 80.0
    keys = sorted(full_circle.keys())
    best = keys[0]
    for k in keys:
        if k <= eff:
            best = k
        else:
            break
    return full_circle[best]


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

    now = datetime.now()
    exact_age = (now - datetime(year, month, day)).days / 365.2425
    age_years = int(exact_age)
    outer = calc_outer_circle(a, tl, b, tr, c, br, d, bl, exact_age)

    return {
        "date": f"{day:02d}.{month:02d}.{year}",
        "age": age_years,
        "exact_age": exact_age,
        "raw": {"a": a, "b": b, "c": c, "d": d, "center": center},
        "pyth": calc_pythagoras(day, month, year),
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
        "base_level": f"Смыслы: {sky} | Действия: {earth} | Итог личной опоры: {base_sum}",
        "adv_level": f"Внешнее проявление: {ax_act} | Внутренний ресурс: {ax_st} | Социальный баланс: {soc_bal} | Общий вектор: {life_vec}",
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


def calculate_compatibility(d1: tuple[int, int, int], d2: tuple[int, int, int]) -> dict:
    m1 = calculate_matrix_verified(*d1)
    m2 = calculate_matrix_verified(*d2)
    r1, r2 = m1["raw"], m2["raw"]
    pa = reduce_22(r1["a"] + r2["a"])
    pb = reduce_22(r1["b"] + r2["b"])
    pc = reduce_22(r1["c"] + r2["c"])
    pd = reduce_22(r1["d"] + r2["d"])
    p_center = reduce_22(pa + pb + pc + pd)
    p_bal = reduce_22(reduce_22(pd + p_center) + reduce_22(pc + p_center))
    return {
        "m1": m1,
        "m2": m2,
        "pair_visit": pa,
        "pair_inspiration": pb,
        "pair_finance": pc,
        "pair_challenge": pd,
        "pair_center": p_center,
        "pair_balance": p_bal,
    }


_cal = calculate_matrix_verified(5, 9, 1989)
assert _cal["center"] == 10 and _cal["power_code"] == "10 — 21 — 11"
assert _cal["chakras"]["4_green"] == "7 — 11 — 18" and _cal["chakras"]["6_blue"] == "20 — 10 — 3"
BASE_SYSTEM_PROMPT = """Ты — мудрый, тёплый и проницательный старший наставник по системе 22 энергий и Нумерологическому квадрату.
Твой голос — заботливый, живой и честный друг с большим жизненным опытом, который говорит простым человеческим языком, с теплом, лёгкой изюминкой и уважением, без заумных терминов, казённой серьёзности и банальных цитат «из статусов ВКонтакте».

ЖЕЛЕЗНЫЕ ПРАВИЛА ПОДАЧИ И ЗАПРЕТЫ (НАРУШЕНИЕ ЗАПРЕЩЕНО):
1. КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНЫ СЛОВА: «карма», «кармический», «вселенная», «эгрегор», «прошлые жизни», «духовные уроки», «потоки», «спасатель», «спасательство», «сепарация», «зеркальная матрица», «зеркальный узел», «Линия Неба», «Линия Земли», «Ось Действия», «Ось Состояния», «Сила Действия», «Сила Состояния», «Базовый уровень», «Продвинутый уровень», а также санскритские названия чакр. Называй центры ТОЛЬКО по цвету со словом «чакра» (например: «1. Красная чакра», «5. Голубая чакра»).
2. ЗАПРЕЩЕНО упоминать родителей, мать, отца, род отца и род матери.
3. ЗАПРЕЩЕНО указывать геометрическое расположение на схеме («левый/верхний/правый/нижний угол», «диагонали», «кружки»). Клиент не видит картинку.
4. НЕ ПЕРЕГРУЖАЙ ТЕКСТ ПОВТОРАМИ ЦИФР: укажи числа кода ОДИН раз в заголовке подпункта (например: «Характер и комфорт (10)» или «Визитная карточка (5 — 20 — 15)»), а дальше внутри абзаца пиши лёгким, связным человеческим текстом, не повторяя одни и те же цифры в каждом предложении.
5. ШИРОКИЙ ВЗГЛЯД БЕЗ КЛИШЕ: не пихай всем подряд совет «срочно открывать свой бизнес и идти напролом». Учитывай разные форматы реализации: творчество, ручной труд и дизайн, общение с людьми, спокойную аналитику, работу в сильной команде или свободные проекты — ищи живую изюминку каждого человека.
6. БЕРЕЖНЫЕ, УМНЫЕ СОВЕТЫ (ОСОБЕННО В ЧАКРАХ): запрещены грубые и провокационные советы вроде «выскажи обиду человеку в лицо». Давай мудрые, безопасные и реально работающие способы разгрузки (выгрузить эмоции на бумагу, выговориться в пустоту/голосовое, сменить обстановку, мягко обозначить границы без скандала).
7. В пункте 5 (7 чакр), особенно на 5-й голубой чакре (голос и подача), учитывай весь спектр энергий клиента:
   - огненные/прямые энергии (4, 7, 11, 15, 16) — громкий, плотный голос, прямолинейность без цензуры, острое словцо как способ сбросить пар;
   - мягкие/плавные/дипломатичные энергии (3, 6, 14, 17, 21) — умение сглаживать острые углы и договариваться через обаяние, риск застрять в «удобности»;
   - глубокие/тихие/образные энергии (2, 9, 12, 18) — привычка копить мысли внутри и выгружать их через текст или творчество вместо громких споров.
8. ПИШИ СТРОГО НА ЧИСТОМ РУССКОМ ЯЗЫКЕ без английских слов и латиницы, без решёток (#) и звёздочек (**)."""


def build_system_prompt(gender: str = "", name: str = "", force_neutral: bool = False) -> str:
    rules = []
    if name and not force_neutral:
        rules.append(f"Имя собеседника: {name}. Можешь тепло обратиться по имени 1–2 раза за текст (в начале и в поддержке в конце), без навязчивости.")
    if not force_neutral and gender == "female":
        rules.append("ОБРАЩЕНИЕ НА «ТЫ» СТРОГО В ЖЕНСКОМ РОДЕ (она, сделала, смогла, почувствовала). Запрещены скобки вроде «сделал(а)».")
    elif not force_neutral and gender == "male":
        rules.append("ОБРАЩЕНИЕ НА «ТЫ» СТРОГО В МУЖСКОМ РОДЕ (он, сделал, смог, почувствовал). Запрещены скобки вроде «сделал(а)».")
    else:
        rules.append("ОБРАЩЕНИЕ НА «ТЫ» СТРОГО ГЕНДЕРНО-НЕЙТРАЛЬНО: без окончаний мужского/женского рода («сделал/сделала») и без скобок вроде «сам(а)».")
    return BASE_SYSTEM_PROMPT + "\n" + "\n".join(rules)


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
async def call_gemini(sys_prompt: str, user_prompt: str, temp: float = 0.6) -> str:
    resp = await ai_client.chat.completions.create(
        model="google/gemini-2.5-flash-lite",
        messages=[
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temp,
    )
    return resp.choices[0].message.content


async def generate_single_stage(m: dict, stage: int, gender: str = "", name: str = "", force_neutral: bool = False) -> str:
    pyth = m["pyth"]
    p_cells = ", ".join(f"{k}: {v}" for k, v in pyth["cells"].items())
    ch = m["chakras"]
    o = m["outer"]

    stages_spec = {
        1: (
            "Напиши ТОЛЬКО пункт 1. Кто ты на самом деле и как отдыхать (+ Нумерологический квадрат) (до 2300 символов, тёплым, лёгким человеческим языком, ставя цифры только в заголовках подпунктов):\n"
            "Фокус-вопрос: В чём твоя настоящая природа и как тебе правильно восстанавливать силы?\n"
            "1. Характер и точка комфорта (укажи цифру Центра в скобках): в какой атмосфере ты расцветаешь, а что быстро выматывает.\n"
            "2. Какое впечатление ты производишь на людей (укажи 3 цифры Визитной карточки в скобках; 20-ю энергию трактуй как проницательность, масштаб и умение видеть суть насквозь, в минусе — категоричность): как тебя считывают с первых минут и какая обратная сторона бывает в усталости.\n"
            "3. Твоя личная батарейка (укажи 3 цифры Кода силы в скобках): от чего садится ресурс и 3 живых, нестандартных способа отдыха и хобби для перезагрузки.\n"
            "4. Нумерологический квадрат (Квадрат Пифагора — без сухой таблицы и повторов цифр, 3 тёплых вывода): твой природный темп по Числу пути, главный козырь характера и что важно беречь в быту.",
            f"Дата: {m['date']}\nЦентр = {m['center']} | Визитная карточка = {m['visit_card']} | Код силы = {m['power_code']}\nКвадрат Пифагора: Число пути = {pyth['life_path']} | Ячейки: {p_cells}"
        ),
        2: (
            "Напиши ТОЛЬКО пункт 2. Сильные стороны, творчество и чуйка (до 2000 символов, живым, образным языком с изюминкой, БЕЗ слова «чакра» и без повторов цифр внутри текста):\n"
            "Фокус-вопрос: В чём твоя природная фишка, как раскрывается творчество и как работает чуйка?\n"
            "1. Природные таланты (укажи цифры Кода талантов в скобках): что у тебя получается естественно и красиво, за что тебя ценят окружающие.\n"
            "2. Сила внешнего проявления и Сила внутреннего ресурса (укажи цифры в скобках): как ты действуешь в делах и на чём держится твоё внутреннее спокойствие.\n"
            "3. Творческая изюминка (укажи цифры Творческого кода в скобках): назови 3–4 живых творческих занятия и формата, где у тебя загораются глаза и просыпается вдохновение.\n"
            "4. Как работает твоя чуйка (укажи цифры Кода интуиции в скобках): как приходят верные подсказки и что мешает их услышать.",
            f"Дата: {m['date']}\nКод талантов = {m['talents']} | Сила внешнего проявления = {m['action_strength']} | Сила внутреннего ресурса = {m['state_strength']} | Творческий код = {ch['5_cyan']} | Код интуиции = {ch['6_blue']} и {ch['7_violet']}"
        ),
        3: (
            "Напиши ТОЛЬКО пункт 3. Скрытые привычки, которые забирают силы (до 2000 символов, с теплом и поддержкой наставника, без повторов цифр в тексте):\n"
            "Фокус-вопрос: На чём ты чаще всего теряешь энергию и как мягко это изменить?\n"
            "1. Привычка в характере, которая утомляет (укажи 3 цифры Базового урока в скобках): как ты реагируешь, когда всё идёт не по плану.\n"
            "2. Что мешает чувствовать свободу в деньгах (укажи 3 цифры Материального барьера в скобках): какие убеждения заставляют занижать свою ценность.\n"
            "3. Перекосы в делах и настроении (укажи цифры Ошибок Действия и Перекосов Состояния в скобках): где случается перегрев.\n"
            "4. Три мягких, рабочих шага поддержки на каждый день.",
            f"Дата: {m['date']}\nБазовый урок = {m['base_lesson']} | Материальный барьер = {m['material_barrier']} | Ошибки Действия = {m['action_errors']} | Перекосы Состояния = {m['state_distortions']}"
        ),
        4: (
            "Напиши ТОЛЬКО пункт 4. Деньги, отношения и личные границы (до 2200 символов, тёплым человеческим языком, без повторов цифр в тексте):\n"
            "Фокус-вопрос: Как раскрыть себя в любимом деле, построить тёплые отношения и беречь свои границы?\n"
            "1. Деньги и дело по душе (укажи цифры Линии финансов в скобках, учитывая Код талантов): предложи широкий спектр из 5–6 разных направлений (творческие, ремесленные, работа с людьми, свободные проекты, команда/управление — без шаблона «всем в бизнес»), подскажи, как обращаться с деньгами и за счёт чего растёт доход.\n"
            "2. Отношения и Точка баланса (укажи цифры Линии отношений и Точки баланса в скобках): что для тебя по-настоящему важно рядом с близким человеком и как гармония в паре влияет на достаток.\n"
            "3. Личные границы (укажи цифры Линии границ в скобках): как спокойно говорить «нет» и не тащить на себе чужие заботы.",
            f"Дата: {m['date']} | Код талантов: {m['talents']}\nЛиния финансов = {m['finance_line']} | Линия отношений = {m['relations_line']} | Точка баланса = {m['balance_point']} | Линия границ = {m['boundaries_line']}"
        ),
        5: (
            "Напиши ТОЛЬКО пункт 5. Где копится стресс в теле и как его снимать (7 чакр) (до 2600 символов, простым языком, указывая цифры чакры ТОЛЬКО один раз в её заголовке):\n"
            "Фокус-вопрос: О чём сигналит тело при усталости и как бережно себе помочь?\n"
            "Разбери строго по списку 1..7 со словом «чакра». Для каждой чакры: проявление напряжения + «Как помочь себе:» (бережный, безопасный совет без грубости):\n"
            "1. Красная чакра (опора и усталость тела)\n"
            "2. Оранжевая чакра (радость и отдых без вины)\n"
            "3. Жёлтая чакра (уверенность и реакция желудка на перегруз)\n"
            "4. Зелёная чакра (душевное тепло и напряжение в груди)\n"
            "5. Голубая чакра (голос, творчество и экологичный выпуск пара)\n"
            "6. Синяя чакра (ясная голова и отдых от потока мыслей)\n"
            "7. Фиолетовая чакра (вдохновение и спокойные озарения)\n"
            "В конце дай короткую подсказку «Спокойная чуйка vs Накручивание» по цифрам 6-й и 7-й чакр (18 — ночная тревожность; 9 — замыкание в себе; 14 — спешка и нетерпение; 5/8/20 — строгость к себе и людям; 7/10/19/22 — суета на эмоциях; 12/15/16 — подозрительность).",
            f"Дата: {m['date']}\n1. Красная = {ch['1_red']} | 2. Оранжевая = {ch['2_orange']} | 3. Жёлтая = {ch['3_yellow']} | 4. Зелёная = {ch['4_green']} | 5. Голубая = {ch['5_cyan']} | 6. Синяя = {ch['6_blue']} | 7. Фиолетовая = {ch['7_violet']}"
        ),
        6: (
            "Напиши ТОЛЬКО пункт 6. Главные задачи жизни и прогноз на этот год (до 2400 символов, тёплым языком наставника, без повторов цифр в тексте):\n"
            "Фокус-вопрос: На чём строится твоя внутренняя опора, в чём твой вклад для людей и чего ждать от этого года?\n"
            "1. Твоя личная опора (укажи итоговую цифру личной опоры в скобках): как соединять то, во что ты веришь, с простыми ежедневными делами.\n"
            "2. Проявление в обществе и масштаб (укажи цифры социального баланса и общего вектора в скобках): чем ты по-настоящему ценен для людей и как раскрываться без выгорания.\n"
            "3. Прогноз на текущий год (укажи 3 цифры внешнего круга в скобках: прошлый этап, сейчас и следующий шаг): тёплый и практичный «прогноз погоды» на ближайшие месяцы без фатализма.",
            f"Дата: {m['date']} (текущий возраст: {m['age']} лет)\nЛичная опора: {m['base_level']}\nПроявление в обществе: {m['adv_level']}\nВнешний круг: Откуда пришли ({o['prev_age']} лет) = {o['prev_val']} | Здесь и сейчас ({o['cur_age']} лет) = {o['cur_val']} | Куда идём ({o['next_age']} лет) = {o['next_val']}"
        ),
    }

    task, data_txt = stages_spec[stage]
    sys_p = build_system_prompt(gender=gender, name=name, force_neutral=force_neutral)
    return await call_gemini(sys_p, f"{task}\n\nПроверенные цифры:\n{data_txt}", temp=0.6)


async def generate_followup_answer(report_context: str, question: str, gender: str = "", name: str = "") -> str:
    sys_p = (
        build_system_prompt(gender=gender, name=name, force_neutral=False)
        + "\n\nРЕЖИМ УТОЧНЯЮЩЕГО ВОПРОСА:\n"
        "Отвечай ТОЛЬКО по цифрам и контексту уже выданного разбора. Если пользователь пытается подменить дату "
        "или уводит разговор в постороннюю тему, начни ответ ровно со слова OFFTOPIC и коротко объясни, какую кнопку нажать в меню."
    )
    ans = await call_gemini(
        sys_p,
        f"Контекст разбора:\n{report_context[:2600]}\n\nУточняющий вопрос (до 950 символов):\n{question}",
        temp=0.55,
    )
    cleaned = re.sub(r"^#+\s*", "", ans, flags=re.MULTILINE).replace("**", "").strip()
    return cleaned[:3500]
class MatrixForm(StatesGroup):
    waiting_own_date = State()
    waiting_other_date = State()
    waiting_free_q = State()
    waiting_followup_q = State()
    waiting_compat_p1 = State()
    waiting_compat_p2 = State()
    waiting_custom_name = State()


MENU_BUTTONS = {
    "🎁 Код дня (Бесплатно • 1 раз в день)",
    "🧬 Мой разбор (6 пунктов)",
    "📅 Разобрать другую дату",
    "💑 Совместимость",
    "🗓 Прогноз по годам",
    "✍️ Свой вопрос",
    "💳 Баланс и Профиль",
    "🕸 Ловцы снов",
    "🔮 Таро и Сны",
}

STAGE_NAMES = {
    1: "1. Кто ты и как отдыхать (+ Квадрат)",
    2: "2. Сильные стороны, творчество и чуйка",
    3: "3. Скрытые привычки, которые забирают силы",
    4: "4. Деньги, отношения и личные границы",
    5: "5. Стресс в теле и 7 чакр (как помочь себе)",
    6: "6. Главные задачи жизни и прогноз на год",
}


def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎁 Код дня (Бесплатно • 1 раз в день)")],
            [KeyboardButton(text="🧬 Мой разбор (6 пунктов)"), KeyboardButton(text="📅 Разобрать другую дату")],
            [KeyboardButton(text="💑 Совместимость"), KeyboardButton(text="🗓 Прогноз по годам"), KeyboardButton(text="✍️ Свой вопрос")],
            [KeyboardButton(text="💳 Баланс и Профиль"), KeyboardButton(text="🕸 Ловцы снов"), KeyboardButton(text="🔮 Таро и Сны")],
        ],
        resize_keyboard=True,
    )


def buy_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👤 Указать / сменить пол", callback_data="ask_gender"), InlineKeyboardButton(text="✏️ Изменить имя", callback_data="ask_name")],
            [InlineKeyboardButton(text="🔄 Изменить мою дату рождения", callback_data="change_own_date")],
            [InlineKeyboardButton(text="🧬 1 полный разбор (6 пунктов / Совм. / Годы) — 100 ⭐", callback_data="mbuy_1")],
            [InlineKeyboardButton(text="✨ Пакет «3 полных разбора» — 250 ⭐", callback_data="mbuy_3")],
            [InlineKeyboardButton(text="🌟 Пакет «Вся семья / 7 разборов» — 500 ⭐", callback_data="mbuy_7")],
            [InlineKeyboardButton(text="🟣 Пополнить ⭐ через Kupikod (Карта / СБП)", url="https://" + "kupikod." + "com" + "/console/telegram")],
        ]
    )


def gender_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👩 Женский", callback_data="set_gender_female"), InlineKeyboardButton(text="👨 Мужской", callback_data="set_gender_male")],
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="set_gender_skip")],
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
def clean_tg_name(raw_name: str | None) -> str:
    txt = re.sub(r"[^А-Яа-яЁёA-Za-z\- ]", "", (raw_name or "")).strip()
    first = txt.split()[0] if txt else ""
    return first[:20] if 2 <= len(first) <= 20 else ""


def get_user_row(user_id: int) -> tuple[str, str, int, int, str, str, str]:
    cursor.execute(
        "SELECT birth_date, last_daily_date, paid_readings, free_intro_used, active_matrix_date, gender, custom_name FROM users WHERE user_id = ?",
        (user_id,),
    )
    row = cursor.fetchone()
    if not row:
        return "", "", 0, 0, "", "", ""
    return row[0] or "", row[1] or "", row[2] or 0, row[3] or 0, row[4] or "", row[5] or "", row[6] or ""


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
    _, _, bal, _, _, _, _ = get_user_row(user_id)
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


def gender_label(g: str) -> str:
    return {"female": "Женский 👩", "male": "Мужской 👨"}.get(g, "Не указан")


def welcome_text(user_id: int) -> str:
    bdate, _, bal, _, _, gender, cname = get_user_row(user_id)
    bal_label = "Безлимит (Админ)" if user_id in ADMIN_IDS else f"{bal} шт."
    greet = f"{cname}, добро пожаловать" if cname else "Добро пожаловать"
    date_line = f"📅 Дата в профиле: {bdate} | Пол: {gender_label(gender)}" if bdate else "📅 Дата рождения пока не указана"
    return (
        f"🔢 {greet} в ИИ-Аналитик по системе 22 энергий!\n\n"
        "Я рассчитываю матрицу с двойной проверкой цифр и выдаю тёплый, практичный разбор без «воды»:\n"
        "• 🎁 Бесплатно при старте: Пункт 1 (Кто ты, как отдыхать и Нумерологический квадрат);\n"
        "• 🎁 «Код дня» — личный фокус на сегодня бесплатно (1 раз в сутки);\n"
        "• 🧬 Полный разбор (6 пунктов), 💑 Совместимость пары и 🗓 Прогноз по годам + 2 уточняющих вопроса.\n\n"
        f"{date_line}\n"
        f"💳 Баланс разборов: {bal_label}\n\n"
        "ℹ️ Разборы носят рекомендательный характер и не заменяют консультацию врача, юриста или финансового специалиста."
    )


@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    auto_name = clean_tg_name(message.from_user.first_name)
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, username, birth_date, last_daily_date, paid_readings, free_intro_used, custom_name) VALUES (?, ?, '', '', 0, 0, ?)",
        (message.from_user.id, message.from_user.username, auto_name),
    )
    conn.commit()
    bdate, _, _, _, _, _, _ = get_user_row(message.from_user.id)
    await message.answer(welcome_text(message.from_user.id), reply_markup=main_keyboard())
    if not bdate:
        await message.answer("✍️ Введи свою дату рождения в формате ДД.ММ.ГГГГ (например, 15.08.1992) 👇")
        await state.set_state(MatrixForm.waiting_own_date)
@dp.callback_query(F.data == "m_cancel")
async def cb_cancel(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer("Отменено")
    await state.clear()
    await callback.message.edit_text("👌 Действие отменено. Выбирай раздел в меню внизу 👇")


@dp.callback_query(F.data == "ask_gender")
async def cb_ask_gender(callback: types.CallbackQuery):
    await callback.answer()
    await callback.message.answer("👤 Выбери свой пол, чтобы бот обращался к тебе максимально естественно 👇", reply_markup=gender_keyboard())


@dp.callback_query(F.data.startswith("set_gender_"))
async def cb_set_gender(callback: types.CallbackQuery):
    await callback.answer()
    val = callback.data.replace("set_gender_", "")
    uid = callback.from_user.id
    if val in ("female", "male"):
        cursor.execute("UPDATE users SET gender = ? WHERE user_id = ?", (val, uid))
        conn.commit()
        await callback.message.edit_text(f"✅ Сохранил пол: {gender_label(val)}. Теперь разборы будут в точном роде!")
    else:
        await callback.message.edit_text("👌 Оставил нейтральное обращение. Изменить пол и имя можно в любой момент в разделе «💳 Баланс и Профиль».")


@dp.callback_query(F.data == "ask_name")
async def cb_ask_name(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(MatrixForm.waiting_custom_name)
    await callback.message.answer("✏️ Напиши, как к тебе лучше обращаться (например, Ксюша или Рашит) 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_custom_name, ~F.text.in_(MENU_BUTTONS))
async def process_custom_name(message: types.Message, state: FSMContext):
    nm = clean_tg_name(message.text or "")
    if not nm:
        await message.answer("❌ Напиши короткое имя буквами (от 2 до 20 букв):", reply_markup=cancel_keyboard())
        return
    await state.clear()
    cursor.execute("UPDATE users SET custom_name = ? WHERE user_id = ?", (nm, message.from_user.id))
    conn.commit()
    await message.answer(f"✅ Отлично, {nm}! Запомнил твоё имя.", reply_markup=main_keyboard())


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
        "📅 Введи свою правильную дату рождения в формате ДД.ММ.ГГГГ (например, 15.08.1992) 👇",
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
    _, _, _, intro_used, _, gender, _ = get_user_row(uid)
    now_ts = int(datetime.now().timestamp())
    cursor.execute(
        "UPDATE users SET birth_date = ?, active_matrix_date = ?, date_changes = COALESCE(date_changes, 0) + 1, last_date_change_ts = ? WHERE user_id = ?",
        (bdate_str, bdate_str, now_ts, uid),
    )
    conn.commit()

    if not gender:
        await message.answer("👤 Чтобы разбор звучал максимально естественно, укажи свой пол (или нажми «Пропустить») 👇", reply_markup=gender_keyboard())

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
    bdate, _, _, _, _, gender, cname = get_user_row(uid)
    is_other_person = bool(bdate and date_str != bdate)
    wait_msg = await target_msg.answer(f"🕯 Готовлю для {date_str}: {STAGE_NAMES[stage]}...")
    try:
        m = calculate_matrix_verified(*parsed)
        raw_text = await generate_single_stage(m, stage, gender=gender, name=cname, force_neutral=is_other_person)
        header = f"🧬 РАЗБОР ({date_str}) • {STAGE_NAMES[stage].upper()} ({stage}/6)\n\n"
        clean_body = header + raw_text

        if is_free_intro and stage == 1:
            left_q = 0
            footer = "\n\n👇 Хочешь узнать свои сильные стороны и творчество, скрытые привычки, дело по душе, отношения, 7 чакр и прогноз на год? Нажми на кнопку прямо под этим сообщением:"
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
    bdate, _, _, _, active_date, _, _ = get_user_row(uid)
    target_date = active_date or bdate
    rows = [[InlineKeyboardButton(text=f"📖 {STAGE_NAMES[i]}", callback_data=f"mstage_{i}")] for i in range(1, 7)]
    await callback.message.answer(
        f"📋 Оглавление разбора ({target_date}) — нажми на любой пункт 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(F.data == "unlock_stages_2_8")
async def cb_unlock_stages_2_8(callback: types.CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    bdate, _, _, _, _, _, _ = get_user_row(uid)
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
    bdate, _, bal, _, _, _, _ = get_user_row(uid)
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
        "Разбор начинается с Пункта 1 + Нумерологического квадрата, а далее под каждым сообщением будут кнопки для перехода по всем 6 пунктам (или выбора любого пункта из списка, включая 7 чакр) + 2 уточняющих вопроса.\n\n"
        "Запускаем? 👇",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("mstage_"))
async def cb_next_stage(callback: types.CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    stage = int(callback.data.split("_")[1])
    bdate, _, _, _, active_date, _, _ = get_user_row(uid)
    target_date = active_date or bdate
    if not parse_date_str(target_date):
        await callback.message.answer("📅 Введи дату рождения в формате ДД.ММ.ГГГГ:")
        return
    await deliver_stage(callback.message, uid, target_date, stage=stage, is_free_intro=False, refund_on_fail=False)


@dp.message(F.text == "💑 Совместимость")
async def menu_compatibility(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, _, bal, _, _, _, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else f"1 разбор (баланс: {bal})"
    rows = []
    if parse_date_str(bdate):
        rows.append([InlineKeyboardButton(text=f"❤️ Моя дата ({bdate}) + партнёр — {cost_tag}", callback_data="compat_my_date")])
    rows.append([InlineKeyboardButton(text=f"👥 Ввести две любые даты — {cost_tag}", callback_data="compat_two_dates")])
    rows.append([InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")])
    await message.answer(
        "💑 СОВМЕСТИМОСТЬ ПАРЫ ПО 2 ДАТАМ\n\n"
        "Покажу, зачем вы притянулись друг к другу, в чём ваша главная сила, где могут возникать трения, как обстоят дела с общим достатком и как беречь тепло в паре (+ 2 уточняющих вопроса) 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(F.data == "compat_my_date")
async def cb_compat_my_date(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    bdate, _, _, _, _, _, _ = get_user_row(callback.from_user.id)
    if not parse_date_str(bdate):
        return
    await state.update_data(p1_date=bdate)
    await state.set_state(MatrixForm.waiting_compat_p2)
    await callback.message.answer(f"📅 Твоя дата: {bdate}.\nТеперь напиши дату рождения партнёра в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())


@dp.callback_query(F.data == "compat_two_dates")
async def cb_compat_two_dates(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(MatrixForm.waiting_compat_p1)
    await callback.message.answer("📅 Введи дату рождения первого человека в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_compat_p1, ~F.text.in_(MENU_BUTTONS))
async def process_compat_p1(message: types.Message, state: FSMContext):
    parsed = parse_date_str(message.text or "")
    if not parsed:
        await message.answer("❌ Напиши дату строго в формате ДД.ММ.ГГГГ:", reply_markup=cancel_keyboard())
        return
    d1_str = f"{parsed[0]:02d}.{parsed[1]:02d}.{parsed[2]}"
    await state.update_data(p1_date=d1_str)
    await state.set_state(MatrixForm.waiting_compat_p2)
    await message.answer(f"✅ Первая дата: {d1_str}.\nТеперь напиши дату рождения второго человека в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_compat_p2, ~F.text.in_(MENU_BUTTONS))
async def process_compat_p2(message: types.Message, state: FSMContext):
    parsed2 = parse_date_str(message.text or "")
    if not parsed2:
        await message.answer("❌ Напиши дату строго в формате ДД.ММ.ГГГГ:", reply_markup=cancel_keyboard())
        return
    data = await state.get_data()
    p1_str = data.get("p1_date", "")
    parsed1 = parse_date_str(p1_str)
    if not parsed1:
        await state.clear()
        return
    uid = message.from_user.id
    if not spend_balance(uid):
        await state.clear()
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    await state.clear()
    p2_str = f"{parsed2[0]:02d}.{parsed2[1]:02d}.{parsed2[2]}"
    bdate, _, _, _, _, gender, cname = get_user_row(uid)
    wait_msg = await message.answer(f"💑 Считаю совместимость пары {p1_str} и {p2_str}...")
    try:
        comp = calculate_compatibility(parsed1, parsed2)
        m1, m2 = comp["m1"], comp["m2"]
        task = (
            "Напиши глубокий, тёплый и честный разбор совместимости пары по двум датам (до 2700 символов, ставя цифры только в заголовках подпунктов):\n"
            "1. Зачем вы встретились и как смотритесь со стороны (укажи Центр союза и Визитку пары в скобках)\n"
            "2. В чём ваше главное притяжение и вдохновение (укажи энергию вдохновения пары в скобках)\n"
            "3. Где могут возникать споры и как сглаживать острые углы (укажи точку проверки пары в скобках)\n"
            "4. Общие деньги, быт и точка гармонии (укажи энергию достатка и точку баланса пары в скобках)\n"
            "5. Три тёплых, практичных совета для укрепления ваших отношений."
        )
        data_txt = (
            f"Партнёр 1 ({p1_str}): Центр = {m1['center']}, Визитка = {m1['visit_card']}, Линия отношений = {m1['relations_line']}\n"
            f"Партнёр 2 ({p2_str}): Центр = {m2['center']}, Визитка = {m2['visit_card']}, Линия отношений = {m2['relations_line']}\n"
            f"Матрица пары: Центр союза = {comp['pair_center']} | Визитка пары = {comp['pair_visit']} | Вдохновение пары = {comp['pair_inspiration']} | "
            f"Общий достаток = {comp['pair_finance']} | Точка проверки = {comp['pair_challenge']} | Точка баланса пары = {comp['pair_balance']}"
        )
        sys_p = build_system_prompt(gender=gender, name=cname, force_neutral=(p1_str != bdate))
        ans = await call_gemini(sys_p, f"{task}\n\nПроверенные цифры:\n{data_txt}", temp=0.6)
        full_rep = f"💑 СОВМЕСТИМОСТЬ ПАРЫ ({p1_str} + {p2_str})\n\n{ans}"
        save_followup_state(uid, full_rep, 2, update_ts=True)
        hint = "\n\n💡 К этому разбору доступны 2 уточняющих вопроса в течение 3 дней — кнопка останется под сообщением."
        chunks = split_chunks(full_rep + hint, limit=3850)
        kb = followup_keyboard(2)
        await wait_msg.edit_text(chunks[0], reply_markup=kb if len(chunks) == 1 else None)
        for idx, ch in enumerate(chunks[1:], 1):
            await message.answer(ch, reply_markup=kb if idx == len(chunks) - 1 else None)
    except Exception as e:
        refund_balance(uid)
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), разбор возвращён на баланс.")


@dp.message(F.text == "🗓 Прогноз по годам")
async def menu_years_forecast(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, _, bal, _, _, _, _ = get_user_row(uid)
    if not parse_date_str(bdate):
        await message.answer("📅 Сначала напиши свою дату рождения в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())
        await state.set_state(MatrixForm.waiting_own_date)
        return
    now_y = datetime.now().year
    cost_tag = "Безлимит" if uid in ADMIN_IDS else f"1 разбор (баланс: {bal})"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"🗓 Прогноз на 3 года ({now_y}–{now_y + 2}) — {cost_tag}", callback_data="run_years_3")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(
        f"🗓 ПЕРСОНАЛЬНЫЙ ПРОГНОЗ ПО ГОДАМ ({bdate})\n\n"
        f"Построю подробный навигатор на 3 года вперёд ({now_y}, {now_y + 1} и {now_y + 2} гг.): главная тема каждого года, где ждать роста в деньгах и делах, чего лучше избегать и на чём держать фокус (+ 2 уточняющих вопроса) 👇",
        reply_markup=kb,
    )


@dp.callback_query(F.data == "run_years_3")
async def cb_run_years_3(callback: types.CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    bdate, _, _, _, _, gender, cname = get_user_row(uid)
    parsed = parse_date_str(bdate)
    if not parsed:
        return
    if not spend_balance(uid):
        await callback.message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    wait_msg = await callback.message.answer(f"🗓 Рассчитываю прогноз на 3 года для {bdate}...")
    try:
        m = calculate_matrix_verified(*parsed)
        fc = m["outer"]["all_periods"]
        cur_y = datetime.now().year
        base_age = m["exact_age"]
        y0_e = age_energy_at(fc, base_age)
        y1_e = age_energy_at(fc, base_age + 1.0)
        y2_e = age_energy_at(fc, base_age + 2.0)
        task = (
            f"Напиши живой, практичный персональный прогноз на 3 года вперёд ({cur_y}, {cur_y + 1} и {cur_y + 2} годы) по внешнему кругу матрицы (до 2600 символов, без фатализма и без повторов цифр в тексте):\n"
            f"1. {cur_y} год (укажи энергию года в скобках): главная тема, на чём делать акцент в делах и деньгах, где поберечь нервы.\n"
            f"2. {cur_y + 1} год (укажи энергию года в скобках): какие новые возможности откроются и к чему готовиться.\n"
            f"3. {cur_y + 2} год (укажи энергию года в скобках): куда выведет этот трёхлетний цикл и на чём держать главный фокус."
        )
        data_txt = (
            f"Дата рождения: {bdate} (сейчас {m['age']} лет) | Центр характера: {m['center']}\n"
            f"{cur_y} год ({m['age']} лет): энергия {y0_e} | {cur_y + 1} год ({m['age'] + 1} лет): энергия {y1_e} | {cur_y + 2} год ({m['age'] + 2} лет): энергия {y2_e}"
        )
        sys_p = build_system_prompt(gender=gender, name=cname, force_neutral=False)
        ans = await call_gemini(sys_p, f"{task}\n\nПроверенные цифры:\n{data_txt}", temp=0.6)
        full_rep = f"🗓 ПРОГНОЗ НА 3 ГОДА ({cur_y}–{cur_y + 2}) ДЛЯ {bdate}\n\n{ans}"
        save_followup_state(uid, full_rep, 2, update_ts=True)
        hint = "\n\n💡 К этому прогнозу доступны 2 уточняющих вопроса в течение 3 дней — кнопка останется под сообщением."
        chunks = split_chunks(full_rep + hint, limit=3850)
        kb = followup_keyboard(2)
        await wait_msg.edit_text(chunks[0], reply_markup=kb if len(chunks) == 1 else None)
        for idx, ch in enumerate(chunks[1:], 1):
            await callback.message.answer(ch, reply_markup=kb if idx == len(chunks) - 1 else None)
    except Exception as e:
        refund_balance(uid)
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), разбор возвращён на баланс.")
@dp.message(F.text == "✍️ Свой вопрос")
async def menu_free_question(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, _, bal, _, _, _, _ = get_user_row(uid)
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
        await message.answer("У тебя остались уточняющие вопросы по прошлому разбору — что выбираешь? 👇", reply_markup=kb)
        return
    await start_new_free_q(message, state, uid)


async def start_new_free_q(target_msg: types.Message, state: FSMContext, uid: int):
    bdate, _, bal, _, _, _, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await target_msg.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    await state.set_state(MatrixForm.waiting_free_q)
    await target_msg.answer(
        f"✍️ Свободный вопрос по твоим цифрам (дата: {bdate})\n\n"
        "Опиши ситуацию одним сообщением — разберу её по твоим энергиям (+ 2 уточняющих вопроса) 👇",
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
        await message.answer("✍️ Напиши вопрос чуть подробнее 👇", reply_markup=cancel_keyboard())
        return
    uid = message.from_user.id
    bdate, _, _, _, _, gender, cname = get_user_row(uid)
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
        sys_p = build_system_prompt(gender=gender, name=cname, force_neutral=False)
        prompt_q = f"Ответь конкретно, живо и с теплом наставника (до 1900 символов) на личный вопрос: {q_txt[:600]}.\n\nПроверенные цифры:\n{data_txt}"
        ans = await call_gemini(sys_p, prompt_q, temp=0.6)
        full_rep = f"✍️ ОТВЕТ НА ТВОЙ ВОПРОС ({m['date']})\n\n{ans}"
        save_followup_state(uid, full_rep, 2, update_ts=True)
        hint = "\n\n💡 Доступны 2 уточняющих вопроса в течение 3 дней — кнопка под сообщением."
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
        await callback.message.answer("⏳ Срок уточняющих вопросов (3 дня) истёк или они закончились. Выбери раздел в меню 👇")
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
        await message.answer("⏳ Активных уточняющих вопросов не осталось. Выбери раздел в меню 👇")
        return
    q_txt = (message.text or "").strip()[:1000]
    if re.search(r"\b\d{1,2}[./\-]\d{1,2}[./\-]\d{4}\b", q_txt):
        await message.answer(
            "⚠️ Уточняющие вопросы работают только по текущему разбору. Для другой даты нажми «📅 Разобрать другую дату» 👇",
            reply_markup=cancel_keyboard(),
        )
        return
    _, _, _, _, _, gender, cname = get_user_row(uid)
    wait_msg = await message.answer("🕯 Смотрю ответ по текущему разбору...")
    try:
        ans = await generate_followup_answer(report_ctx, q_txt, gender=gender, name=cname)
        if ans.startswith("OFFTOPIC"):
            clean_msg = ans.replace("OFFTOPIC", "", 1).strip(" :.-")
            await wait_msg.edit_text(
                f"⚠️ {clean_msg or 'Этот вопрос относится к другой теме. Выбери нужный раздел в главном меню 👇'}",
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
    _, _, bal, _, _, _, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    await state.set_state(MatrixForm.waiting_other_date)
    await message.answer(
        "📅 Напиши дату рождения человека в формате ДД.ММ.ГГГГ — сделаю полный разбор (начнём с Пункта 1 + Квадрат) 👇",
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
@dp.message(F.text == "🎁 Код дня (Бесплатно • 1 раз в день)")
async def daily_code(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, last_daily, _, _, _, gender, cname = get_user_row(uid)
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
        sys_p = build_system_prompt(gender=gender, name=cname, force_neutral=False)
        prompt_d = f"Дай короткий, живой «Код дня» на сегодня (до 900 символов): 1) На что сделать ставку; 2) Где не тратить нервы; 3) Приятное действие на день.\n\nЦифры:\n{data_txt}"
        report = await call_gemini(sys_p, prompt_d, temp=0.6)
        cursor.execute("UPDATE users SET last_daily_date = ? WHERE user_id = ?", (today_str, uid))
        conn.commit()
        await wait_msg.edit_text(f"🎁 ТВОЙ КОД ДНЯ НА {now.strftime('%d.%m.%Y')}\n\n{report}")
    except Exception as e:
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), попробуй ещё раз.")


@dp.message(F.text == "💳 Баланс и Профиль")
async def show_balance(message: types.Message, state: FSMContext):
    await state.clear()
    bdate, _, bal, _, _, gender, cname = get_user_row(message.from_user.id)
    bal_label = "Безлимит (Админ)" if message.from_user.id in ADMIN_IDS else f"{bal} шт."
    await message.answer(
        f"👤 Имя: {cname or 'не указано'} | Пол: {gender_label(gender)}\n"
        f"📅 Сохранённая дата: {bdate or 'не указана'}\n"
        f"💳 Твой баланс: {bal_label}\n\n"
        "• 🎁 «Код дня» — бесплатно 1 раз в сутки;\n"
        "• 🧬 1 разбор с баланса = Полный разбор (6 пунктов + Квадрат) ИЛИ Совместимость пары ИЛИ Прогноз на 3 года (+ 2 уточняющих вопроса).\n\n"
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
        "1": ("1 полный разбор (6 пунктов / Совм. / Годы)", "Глубокий разбор + 2 уточняющих вопроса", 100, "m_pack_1"),
        "3": ("Пакет «3 полных разбора»", "3 разбора на себя, пару и близких", 250, "m_pack_3"),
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
    _, _, new_bal, _, _, _, _ = get_user_row(message.from_user.id)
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
    
@dp.message(F.text == "/reset")
async def reset_admin_profile(message: types.Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    await state.clear()
    cursor.execute("DELETE FROM users WHERE user_id = ?", (message.from_user.id,))
    conn.commit()
    await message.answer("♻️ Твой профиль полностью обнулён! Нажми /start, чтобы пройти путь нового пользователя с нуля 👇")


@dp.message()
async def fallback_handler(message: types.Message, state: FSMContext):
    auto_name = clean_tg_name(message.from_user.first_name)
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, username, birth_date, last_daily_date, paid_readings, free_intro_used, custom_name) VALUES (?, ?, '', '', 0, 0, ?)",
        (message.from_user.id, message.from_user.username, auto_name),
    )
    conn.commit()
    txt = (message.text or "").strip()
    bdate, _, _, _, _, _, _ = get_user_row(message.from_user.id)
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
