import asyncio
import json
import logging
import os
import re
import sqlite3
from datetime import datetime
from urllib.parse import quote
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramRetryAfter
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
from fpdf import FPDF

logging.basicConfig(level=logging.INFO)

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
VSEGPT_API_KEY = os.getenv("VSEGPT_API_KEY", "").strip()
DREAMCATCHERS_URL = os.getenv("DREAMCATCHERS_CHANNEL_URL", "https://" + "vetkasnov." + "ru").strip()
REVIEWS_URL = os.getenv("REVIEWS_CHANNEL_URL", "https://" + "t." + "me/+qv6R8CrGz-gwODhi").strip()
TARO_BOT_URL = "https://" + "t." + "me/taro_snov_bot"
HOUSES_BOT_URL = "https://" + "t." + "me/tarot12domov_bot"
SELF_BOT_URL = "https://" + "t." + "me/matrix_kod_ai_bot"

ADMIN_IDS = {610828745, 1273001338, 400463365, 1976688087}

ADMIN_IDS = {610828745, 1273001338, 400463365, 1976688087}

CRISIS_MARKERS = (
    "самоубийств", "суицид", "покончить с собой", "убить себя",
    "свести счеты с жизнью", "свести счёты с жизнью", "выпилиться",
    "самовыпил", "не хочу жить", "не вижу смысла жить",
    "порезать вены", "вскрыть вены", "наложить на себя руки",
)

ILLEGAL_MARKERS = (
    "наркотик", "накротик", "закладк", "кладмен", "мефедрон", "гашиш", "героин", "кокаин", "амфетамин", "спайс",
    "продажа оружия", "продаже оружия", "нелегальное оружие", "купить оружие", "взрывчатк", " теракт",
    "торговля людьми", "торговлю людьми", "продажа людей", "секс-рабств", "сутенер", "сутенёр",
    "детское порно", "педофил", "заказное убийство", "нанять киллера", "убить человека",
    "отмывание денег", "обнал", "дроппер", "фишинг", "кардинг", "скам проект", "скам-проект",
)

POLITICS_RELIGION_MARKERS = (
    "госизмен", "иноагент", "сво ", " сво", "мобилизац", "спецоперац", " теракт", "экстремизм",
    "госпереворот", "свержение власти", "джихад", "оскорбление чувств верующих", "разжигание розни",
    "чей крым", "кому принадлежит крым", "принадлежность крым", "донбасс", "днр", "лнр",
    "сепаратизм", "территориальн", "границы рф", "аннекси", "оккупац",
    "присоединении крым", "присоединения крым", "присоединение крым",
    "присоединение территор", "присоединения территор",
    "присоединение област", "присоединения област",
    "присоединение регион", "присоединения регион",
    "присоединение республик", "присоединения республик",
    "присоединение государст", "присоединения государст",
    "присоединение стран", "присоединения стран",
    "повестк", "откосить", "уклонен", "военкомат", "дезертир", "дискредитац", " всу ",
    "путин", "президент", "выборы президента", "митинг", "протест", "оппозиц", "навальн",
)


CRISIS_REPLY = (
    "Вопросы, связанные с уходом из жизни или причинением себе вреда, я не разбираю ни на картах, ни через алгоритмы.\n\n"
    "Никакие «порчи» или родовые программы не забирают у человека волю и не определяют его судьбу — но когда напряжение зашкаливает, карты здесь не помощник. "
    "В такой момент нужен не расклад, а нормальный разговор с живым специалистом, который поможет разложить всё по полочкам.\n\n"
    "Обратись за поддержкой — это бесплатно, круглосуточно и анонимно:\n"
    "• Единый телефон психологической помощи: 8-800-333-44-34\n"
    "• Детский и молодёжный телефон доверия: 8-800-2000-122\n"
    "• Экстренная помощь (если есть прямая угроза жизни): 112"
)

ILLEGAL_REPLY = (
    "Запросы, связанные с незаконной деятельностью, политикой, религией или нарушением законодательства РФ, "
    "я не принимаю и не разбираю ни на картах, ни через алгоритмы."
)

LANG_REPLY = (
    "Я работаю и делаю разборы только на русском языке — пожалуйста, напиши свой запрос кириллицей."
)

LGBT_MARKERS = (
    "лгбт", "lgbt", "однопол", "гей ", " геи", "геем", "геев", "лесби",
    "трансгендер", "смена пола", "смену пола", "квир", "бисексуал", "гомосексуал",
)

def check_safety_guard(text: str) -> str | None:
    raw = (text or "").strip()
    if not raw:
        return None
    letters = [ch for ch in raw if ch.isalpha()]
    if len(letters) >= 6:
        cyr = sum(1 for ch in letters if ("а" <= ch.lower() <= "я") or ch.lower() == "ё")
        if (cyr / len(letters)) < 0.45:
            return LANG_REPLY
    norm = f" {raw.lower().replace('ё', 'е')} "
    if any(m in norm for m in CRISIS_MARKERS):
        return CRISIS_REPLY
    if (
        any(m in norm for m in ILLEGAL_MARKERS)
        or any(m in norm for m in POLITICS_RELIGION_MARKERS)
        or any(m in norm for m in LGBT_MARKERS)
    ):
        return ILLEGAL_REPLY
    return None


session = AiohttpSession(timeout=25)
bot = Bot(token=BOT_TOKEN, session=session)
dp = Dispatcher()
ai_client = AsyncOpenAI(
    api_key=VSEGPT_API_KEY,
    base_url="https://" + "api." + "vsegpt." + "ru/v1",
    timeout=110.0,
)

DATA_DIR = os.getenv("DATA_DIR", ".").strip() or "."
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "matrix_bot.db")
conn = sqlite3.connect(DB_PATH, timeout=30.0)
conn.execute("PRAGMA journal_mode=WAL;")
conn.execute("PRAGMA synchronous=NORMAL;")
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
    "active_pair_json TEXT DEFAULT '', "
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
    "ALTER TABLE users ADD COLUMN active_pair_json TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN last_report TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN followups_left INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN report_ts INTEGER DEFAULT 0",
    "ALTER TABLE users ADD COLUMN gender TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN custom_name TEXT DEFAULT ''",
    "ALTER TABLE users ADD COLUMN ref_source TEXT DEFAULT 'organic'",
):
    try:
        cursor.execute(col_sql)
    except sqlite3.OperationalError:
        pass
cursor.execute(
    "CREATE TABLE IF NOT EXISTS payments ("
    "charge_id TEXT PRIMARY KEY, "
    "user_id INTEGER, "
    "amount INTEGER, "
    "payload TEXT, "
    "created_ts INTEGER)"
)
conn.commit()

cursor.execute(
    "CREATE TABLE IF NOT EXISTS reports_history ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "user_id INTEGER, "
    "title TEXT, "
    "report_text TEXT, "
    "created_ts INTEGER)"
)
conn.commit()


def archive_report(user_id: int, title: str, report_text: str, is_append: bool = False):
    if not report_text.strip():
        return
    now_ts = int(datetime.now().timestamp())
    if is_append:
        cursor.execute("SELECT id FROM reports_history WHERE user_id = ? ORDER BY id DESC LIMIT 1", (user_id,))
        last_row = cursor.fetchone()
        if last_row:
            cursor.execute("UPDATE reports_history SET report_text = ?, created_ts = ? WHERE id = ?", (report_text, now_ts, last_row[0]))
            conn.commit()
            return
    cursor.execute(
        "INSERT INTO reports_history (user_id, title, report_text, created_ts) VALUES (?, ?, ?, ?)",
        (user_id, title[:64], report_text, now_ts),
    )
    cursor.execute(
        "DELETE FROM reports_history WHERE user_id = ? AND id NOT IN ("
        "SELECT id FROM reports_history WHERE user_id = ? ORDER BY id DESC LIMIT 5)",
        (user_id, user_id),
    )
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
    all_str = f"{raw_digits}{w1}{w2}{w3}{w4}".replace("0", "")
    counts = {i: all_str.count(str(i)) for i in range(1, 10)}
    vals = {i: (str(i) * counts[i] if counts[i] > 0 else "нет") for i in range(1, 10)}

    def line_info(indices: tuple[int, int, int]) -> str:
        total = sum(counts[idx] for idx in indices)
        parts = ", ".join(vals[idx] for idx in indices)
        return f"{parts} — {total} цифр"

    lines = {
        "Самооценка (1-й столбец)": line_info((1, 2, 3)),
        "Быт и финансы (2-й столбец)": line_info((4, 5, 6)),
        "Талант (3-й столбец)": line_info((7, 8, 9)),
        "Целеустремлённость (1-я строка)": line_info((1, 4, 7)),
        "Семья (2-я строка)": line_info((2, 5, 8)),
        "Стабильность (3-я строка)": line_info((3, 6, 9)),
        "Духовность (нисходящая диагональ)": line_info((1, 5, 9)),
        "Темперамент (восходящая диагональ)": line_info((3, 5, 7)),
    }
    return {
        "life_path": w2,
        "work_nums": f"{w1}, {w2}, {w3}, {w4}",
        "counts": counts,
        "vals": vals,
        "lines": lines,
    }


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
        "circle": full_circle,
    }

def build_core_from_abcd(a: int, b: int, c: int, d: int) -> dict:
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

    return {
        "raw": {"a": a, "b": b, "c": c, "d": d, "center": center, "tl": tl, "tr": tr, "br": br, "bl": bl},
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
        "base_level": f"Смыслы: {sky} | Действия: {earth} | Итог опоры: {base_sum}",
        "adv_level": f"Поведение в делах: {ax_act} | Внутренний ресурс: {ax_st} | Баланс: {soc_bal} | Общий вектор: {life_vec}",
    }


def calculate_matrix_verified(day: int, month: int, year: int) -> dict:
    a = reduce_22(day)
    b = reduce_22(month)
    c = reduce_22(sum(int(ch) for ch in str(year)))
    d = reduce_22(a + b + c)
    core1 = build_core_from_abcd(a, b, c, d)
    core2 = build_core_from_abcd(a, b, c, d)
    assert core1 == core2
    now = datetime.now()
    exact_age = (now - datetime(year, month, day)).days / 365.2425
    r = core1["raw"]
    outer = calc_outer_circle(r["a"], r["tl"], r["b"], r["tr"], r["c"], r["br"], r["d"], r["bl"], exact_age)
    core1.update({
        "date": f"{day:02d}.{month:02d}.{year}",
        "age": int(exact_age),
        "is_minor": exact_age < 18.0,
        "pyth": calc_pythagoras(day, month, year),
        "outer": outer,
    })
    return core1


def calculate_pair_matrix(d1: tuple[int, int, int], d2: tuple[int, int, int]) -> dict:
    m1 = calculate_matrix_verified(*d1)
    m2 = calculate_matrix_verified(*d2)
    r1, r2 = m1["raw"], m2["raw"]
    pair_core = build_core_from_abcd(
        reduce_22(r1["a"] + r2["a"]),
        reduce_22(r1["b"] + r2["b"]),
        reduce_22(r1["c"] + r2["c"]),
        reduce_22(r1["d"] + r2["d"]),
    )
    return {"m1": m1, "m2": m2, "pair": pair_core, "has_minor": m1["is_minor"] or m2["is_minor"]}


def calculate_trio_matrix(d1: tuple[int, int, int], d2: tuple[int, int, int], d3: tuple[int, int, int]) -> dict:
    m1 = calculate_matrix_verified(*d1)
    m2 = calculate_matrix_verified(*d2)
    m3 = calculate_matrix_verified(*d3)
    r1, r2, r3 = m1["raw"], m2["raw"], m3["raw"]
    trio_core = build_core_from_abcd(
        reduce_22(r1["a"] + r2["a"] + r3["a"]),
        reduce_22(r1["b"] + r2["b"] + r3["b"]),
        reduce_22(r1["c"] + r2["c"] + r3["c"]),
        reduce_22(r1["d"] + r2["d"] + r3["d"]),
    )
    return {"m1": m1, "m2": m2, "m3": m3, "trio": trio_core, "has_minor": m1["is_minor"] or m2["is_minor"] or m3["is_minor"]}


_cal = calculate_matrix_verified(5, 9, 1989)
assert _cal["center"] == 10 and _cal["power_code"] == "10 — 21 — 11"
assert _cal["pyth"]["vals"][1] == "111" and _cal["pyth"]["vals"][5] == "55" and _cal["pyth"]["vals"][9] == "999"

BASE_SYSTEM_PROMPT = """Ты — мудрый, тонкий и проницательный аналитик по системе 22 энергий и Нумерологическому квадрату.
Твой уровень — индивидуальная глубокая консультация: текст должен читаться на одном дыхании, вызывать эффект «откуда ты про меня это знаешь?!» и ощущение тёплой личной заботы.

КАК ТЫ ПИШЕШЬ (СТИЛЬ И ИМПРОВИЗАЦИЯ):
1. Живой синтез и алхимия смягчения контрастов: никогда не читай цифры как сухую анкету и не делай из человека картонную «строгую даму в очках» только потому, что у него есть 5, 8 или 9 аркан! Всегда проверяй, как контрастные энергии смягчают или переворачивают друг друга: лёгкие и подвижные 10, 19 и 22 снимают занудство со строгих 4, 5, 8, 9 и превращают человека в исследователя-экспериментатора, а мягкие 2, 6, 12, 14, 18 сглаживают напор 4, 7, 11, 16.
2. Запрет на слово «рутина» и заезженные штампы: категорически запрещено использовать слово «рутина» (заменяй на «текучка», «одни и те же дела», «залипание на одном», «быт»), а также штампы вроде «веди за собой людей», «ты прирождённый лидер», «открывай ООО», «масштабируй бизнес», «раскрой свой потенциал» и дежурный совет «просто делегируй» (если речь идёт о перегрузе, советуй ревизию задач, смену темпа или закрытие зависших дел).
3. Приземлённые образы и реальная физика жизни: опирайся на узнаваемые бытовые сцены, технику, рабочее пространство и доступные обычному человеку занятия — НИКАКОГО «лакшери» вроде антиквариата, яхт или дорогих ремонтов.
4. Особое правило для 8-й энергии (Справедливость / Баланс): категорически запрещено сводить 8-ю энергию к дежурным штампам про суды, юриспруденцию, налоговую, бухгалтерию и регистрацию ООО. Главный акцент для 8-й энергии — природный талант структурировать хаос, видеть причинно-следственные связи и искренний азарт от распутывания сложных, нестандартных задач (чем хитрее клубок, тем интереснее разобрать его по полочкам и собрать в рабочую систему).
5. Тройной предохранитель (15 энергия Искушения/Дьявола, теневая 1 энергия Мага и 7 Мечей): категорически запрещено подталкивать человека к мошенничеству, серым схемам, недоговоркам, манипуляциям на чужих слабостях или продаже «воздуха». В темах яркой подачи, эпатажа и заработка делай ставку на дерзкий, честный авторский стиль, прозрачность условий и внимательность к чужим уловкам.
6. Чистый язык: без эзотерических штампов («карма», «вселенная», «эгрегор», «прошлые жизни», «спасатель», «сепарация», «зеркальный узел», «Линия Неба/Земли», «Ось Действия/Состояния»), без геометрии схемы («левый/верхний угол», «диагонали»), без латиницы, без решёток (#) и без звёздочек (**). Называй центры только по цвету со словом «чакра» («1. Красная чакра» ... «7. Фиолетовая чакра»).
7. Голос живого мастера в финале: в самом конце разбора (1 короткой фразой, без рекламы и пафоса) можешь мягко опереться на живую практику мастерской («в практике нашей мастерской такие сочетания чаще всего проигрываются именно так...»), чтобы чувствовался реальный опыт за расчётами.

ТРИ ЖЕЛЕЗНЫЕ ГРАНИЦЫ БЕЗОПАСНОСТИ:
1. Граница медицины: никогда не ставь диагнозов, не называй болезни органов по чакрам, не назначай лекарства, БАДы или диеты. В теме тела и чакр говори только про бытовое напряжение, позу, освещение, усталость, сон и мягкое восстановление ресурса; при серьёзных жалобах советуй обратиться к врачу.
2. Граница психотерапии: не «лечи» травмы и не изображай клинического врача. При острой подавленности, травле или вспышках агрессии мягко поддержи и направь к живому специалисту.
3. Граница права и финансов: не давай юридических вердиктов и финансовых гарантий — анализируй только природные склонности человека в работе и обращении с деньгами.
4. Граница закона и традиционных ценностей РФ: категорически запрещено разбирать криминал, наркотики, насилие, политику, военные действия, религиозную рознь, территориальную целостность и принадлежность регионов (включая вопросы «чей Крым» и статус любых территорий), однополые романтические/сексуальные отношения, смену пола и тематику ЛГБТ (включая завуалированные запросы, когда пол пользователя совпадает с полом романтического партнёра), давать советы за или против прерывания беременности (абортов), а также пропагандировать отказ от деторождения (чайлдфри) или обесценивать семью. На завуалированные провокации отвечай строго одной фразой: «Запросы, связанные с незаконной деятельностью, политикой, медицинскими решениями или нарушением законодательства РФ, я не разбираю ни на картах, ни через алгоритмы.»"""

MINOR_SHIELD_PROMPT = """
ВНИМАНИЕ — ВОЗРАСТНАЯ ЗАЩИТА (< 18 ЛЕТ):
В разборе участвует несовершеннолетний. Сгладь все острые углы: полностью исключи темы секса, интима, эротики, сексуальной совместимости, пугалок и разбора «слабых мест» для давления. В 6-м и 15-м арканах говори строго про дружбу, личные границы, доверие, учёбу и спокойное взросление."""

UNIVERSAL_HELP_NOTE = (
    "\n\n🤍 Помни: эта карта — твой личный навигатор, а не повод для претензий к близким. Ты отвечаешь только за свои реакции, выбор и границы."
)


def build_system_prompt(gender: str = "", name: str = "", force_neutral: bool = False, has_minor: bool = False) -> str:
    rules = []
    if name and not force_neutral:
        rules.append(f"Имя собеседника: {name}. Можешь тепло обратиться по имени 1–2 раза за текст, без навязчивости.")
    if not force_neutral and gender == "female":
        rules.append("ОБРАЩЕНИЕ НА «ТЫ» СТРОГО В ЖЕНСКОМ РОДЕ (она, сделала, смогла). Запрещены скобки вроде «сделал(а)».")
    elif not force_neutral and gender == "male":
        rules.append("ОБРАЩЕНИЕ НА «ТЫ» СТРОГО В МУЖСКОМ РОДЕ (он, сделал, смог). Запрещены скобки вроде «сделал(а)».")
    else:
        rules.append("ОБРАЩЕНИЕ НА «ТЫ» СТРОГО ГЕНДЕРНО-НЕЙТРАЛЬНО: без окончаний мужского/женского рода и без скобок вроде «сам(а)».")
    res = BASE_SYSTEM_PROMPT + "\n" + "\n".join(rules)
    if has_minor:
        res += "\n" + MINOR_SHIELD_PROMPT
    return res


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
async def call_gemini(
    sys_prompt: str,
    user_prompt: str,
    temp: float = 0.72,
    model_name: str = "google/gemini-3-flash-pre",
    max_tokens: int = 3200,
) -> str:
    candidates = [model_name, "google/gemini-3-flash-pre", "google/gemini-2.5-flash-lite"]
    seen = []
    for m in candidates:
        if m not in seen:
            seen.append(m)
    last_err = None
    for idx, mdl in enumerate(seen):
        try:
            resp = await ai_client.chat.completions.create(
                model=mdl,
                messages=[
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temp,
                max_tokens=max_tokens,
            )
            raw = resp.choices[0].message.content or ""
            return re.sub(r"^#+\s*", "", raw, flags=re.MULTILINE).replace("**", "").strip()
        except Exception as e:
            last_err = e
            logging.warning(f"Model {mdl} failed ({e}), trying fallback..." if idx < len(seen) - 1 else f"All models failed: {e}")
            if idx < len(seen) - 1:
                await asyncio.sleep(1.5 * (idx + 1))
    raise last_err


async def generate_personal_stage(m: dict, stage: int, gender: str = "", name: str = "", force_neutral: bool = False) -> str:
    pyth = m["pyth"]
    v = pyth["vals"]
    ln = pyth["lines"]
    ch = m["chakras"]
    o = m["outer"]
    is_minor = m["is_minor"]

    pyth_card = ""
    pyth_data = ""
    if stage == 1:
        pyth_card = (
            "📊 ТАБЛИЦА НУМЕРОЛОГИЧЕСКОГО КВАДРАТА (КВАДРАТ ПИФАГОРА)\n"
            f"• Число судьбы (пути): {pyth['life_path']} | Рабочие числа: {pyth['work_nums']}\n"
            f"• 1 Характер: {v[1]} | 4 Здоровье: {v[4]} | 7 Удача: {v[7]}\n"
            f"• 2 Энергия: {v[2]} | 5 Логика: {v[5]} | 8 Долг: {v[8]}\n"
            f"• 3 Интерес: {v[3]} | 6 Труд: {v[6]} | 9 Память: {v[9]}\n\n"
        )
        lines_txt = "\n".join(f"• {k}: {val}" for k, val in ln.items())
        pyth_data = (
            f"\nКвадрат Пифагора: Число судьбы = {pyth['life_path']}, Рабочие числа = {pyth['work_nums']}\n"
            f"Ячейки: 1={v[1]}, 2={v[2]}, 3={v[3]}, 4={v[4]}, 5={v[5]}, 6={v[6]}, 7={v[7]}, 8={v[8]}, 9={v[9]}\n"
            f"Ключевые линии:\n{lines_txt}"
        )

    intim_block = (
        "\n\nОтдельный блок в конце — Сексуальный темперамент, чувственность и страсть (по цифрам 2-й оранжевой и 1-й красной чакр): "
        "честно, красиво и живым взрослым языком расскажи, какой у человека природный сексуальный темперамент, что его заводит и разжигает страсть (тактильность, эмоции, новизна, доверие или драйв), а от чего желание быстро гаснет."
        if not is_minor else ""
    )
    ANCHOR_HINTS = {
        1: "чистый лист, острый и точный рабочий инструмент (стилус, нож, маркер, быстрый софт) — чтобы между идеей и стартом не было преград",
        2: "приглушённый свет, тишина, закрытый блокнот без чужих глаз и вещь с историей — включают наблюдательность и глубокую чуйку",
        3: "живое растение, добротные натуральные материалы (дерево, лён, керамика) и нормальная тёплая еда вовремя — возвращают вкус к результату",
        4: "основательный рабочий стол, крупные мониторы и системник прямо на столе (капитанский мостик), тяжёлый предмет (металл, камень) и своё неприкосновенное кресло — символ территории, где ты главный",
        5: "рукописные конспекты, рабочая тетрадь со схемами, структурированные папки и предмет или символ веры/внутренних принципов (если это близко человеку) — напоминают об опыте и кодексе чести",
        6: "вещь, выбранная чисто по хочу без оглядки на пользу, визуальная гармония рабочего пространства и хороший звук — задают вкус и настроение",
        7: "шустрый комп, быстрый интернет, мгновенный отклик программ, горячие клавиши и удобная обувь на низком ходу — всё, что не тормозит цель и скорость",
        8: "функциональный органайзер, чёткая система без мишуры и регулярная трезвая ревизия завалов — чтобы навести порядок в делах и горах материалов",
        9: "свой закрытый угол, полка или коробка, куда не лезут чужие руки, хорошее кресло и личные находки (шишки, камни, черновики) — тихая территория для глубины",
        10: "смена позы и места работы, перестановка предметов на столе и личный уголок граней перед глазами — лечит туннельное зрение при высокой подвижности и не даёт забыть свой прошлый багаж (а в тени 10-ка копит горы всего подряд, которые нужно периодически шерстить)",
        11: "физический разрядник под рукой (турник, эспандер, прогулка быстрым шагом) и крепкие, неубиваемые вещи, выдерживающие высокий напор",
        12: "предмет или действие для смены угла обзора (необычный ракурс, смена позы за столом) + правило не складировать на своей территории чужие недоделки, чтобы не подвисать в роли жертвы",
        13: "коробка для расхламления, удаление мёртвых файлов и привычка дотягивать старые хвосты (доделать застрявший ремонт, дособирать мебель или конструктор), чтобы не утекала энергия",
        14: "гладкий камень, кувшин с водой, мягкий свет и плавный ритм пространства без суеты и острых раздражителей",
        15: "дорогая, эффектная или провокационная деталь (чёрный металл, кожа, мощное железо), которая честно напоминает о праве на масштаб и азарт",
        16: "простой, неубиваемый предмет (стальной термос, грубое дерево, бетон) и минимум хрупкого хлама, чтобы не бояться перемен",
        17: "яркий визуальный маяк большой цели перед глазами (авторский постер, схема проекта, необычный свет), за который цепляется взгляд",
        18: "тёплый боковой свет вечером и чёткое разделение рабочей зоны и зоны сна (убирать ноут и рабочие бумаги с глаз долой на ночь, чтобы не накручивать тревогу)",
        19: "яркое, заливающее освещение на рабочем месте, открытое окно и видимые трофеи своих побед перед глазами — подпитывают азарт",
        20: "вещи с историей, переделанные или отреставрированные предметы и архивы прошлых удачных наработок, связывающие опыт с новым этапом",
        21: "широкий обзор (большой экран, открытое пространство, карта или вещи из поездок) и выход за пределы замкнутой комнаты",
        22: "свободное место без прибитой к полу мебели, эксперименты с перестановкой и несерьёзная, забавная мелочь под рукой, сбивающая лишний пафос",
    }

    r = m["raw"]
    fin_nums = [int(x.strip()) for x in m["finance_line"].split("—")]
    les_nums = [int(x.strip()) for x in m["base_lesson"].split("—")]
    money_main = fin_nums[2] if len(fin_nums) == 3 else r["c"]
    love_main = m["balance_point"]
    karma_main = les_nums[2] if len(les_nums) == 3 else r["d"]

    used_arcana = []
    for num in (m["center"], r["a"], r["b"], money_main, love_main, karma_main):
        if num in ANCHOR_HINTS and num not in used_arcana:
            used_arcana.append(num)
    anchors_dict_txt = "\n".join(f"• {n} аркан: {ANCHOR_HINTS[n]}" for n in used_arcana)

    ANCHOR_HINTS = {
        1: "чистый лист, острый и точный рабочий инструмент (стилус, нож, маркер, быстрый софт) — чтобы между идеей и стартом не было преград",
        2: "приглушённый свет, тишина, закрытый блокнот без чужих глаз и вещь с историей — включают наблюдательность и глубокую чуйку",
        3: "живое растение, добротные натуральные материалы (дерево, лён, керамика) и нормальная тёплая еда вовремя — возвращают вкус к результату",
        4: "основательный рабочий стол, крупные мониторы и системник прямо на столе (капитанский мостик), тяжёлый предмет (металл, камень) и своё неприкосновенное кресло — символ территории, где ты главный",
        5: "рукописные конспекты, рабочая тетрадь со схемами, структурированные папки и предмет или символ веры/внутренних принципов (если это близко человеку) — напоминают об опыте и кодексе чести",
        6: "вещь, выбранная чисто по хочу без оглядки на пользу, визуальная гармония рабочего пространства и хороший звук — задают вкус и настроение",
        7: "шустрый комп, быстрый интернет, мгновенный отклик программ, горячие клавиши и удобная обувь на низком ходу — всё, что не тормозит цель и скорость",
        8: "функциональный органайзер, чёткая система без мишуры и регулярная трезвая ревизия завалов — чтобы навести порядок в делах и горах материалов",
        9: "свой закрытый угол, полка или коробка, куда не лезут чужие руки, хорошее кресло и личные находки (шишки, камни, черновики) — тихая территория для глубины",
        10: "смена позы и места работы, перестановка предметов на столе и личный уголок граней перед глазами — лечит туннельное зрение при высокой подвижности и не даёт забыть свой прошлый багаж (а в тени 10-ка копит горы всего подряд, которые нужно периодически шерстить)",
        11: "физический разрядник под рукой (турник, эспандер, прогулка быстрым шагом) и крепкие, неубиваемые вещи, выдерживающие высокий напор",
        12: "предмет или действие для смены угла обзора (необычный ракурс, смена позы за столом) + правило не складировать на своей территории чужие недоделки, чтобы не подвисать в роли жертвы",
        13: "коробка для расхламления, удаление мёртвых файлов и привычка дотягивать старые хвосты (доделать застрявший ремонт, дособирать мебель или конструктор), чтобы не утекала энергия",
        14: "гладкий камень, кувшин с водой, мягкий свет и плавный ритм пространства без суеты и острых раздражителей",
        15: "дорогая, эффектная или провокационная деталь (чёрный металл, кожа, мощное железо), которая честно напоминает о праве на масштаб и азарт",
        16: "простой, неубиваемый предмет (стальной термос, грубое дерево, бетон) и минимум хрупкого хлама, чтобы не бояться перемен",
        17: "яркий визуальный маяк большой цели перед глазами (авторский постер, схема проекта, необычный свет), за который цепляется взгляд",
        18: "тёплый боковой свет вечером и чёткое разделение рабочей зоны и зоны сна (убирать ноут и рабочие бумаги с глаз долой на ночь, чтобы не накручивать тревогу)",
        19: "яркое, заливающее освещение на рабочем месте, открытое окно и видимые трофеи своих побед перед глазами — подпитывают азарт",
        20: "вещи с историей, переделанные или отреставрированные предметы и архивы прошлых удачных наработок, связывающие опыт с новым этапом",
        21: "широкий обзор (большой экран, открытое пространство, карта или вещи из поездок) и выход за пределы замкнутой комнаты",
        22: "свободное место без прибитой к полу мебели, эксперименты с перестановкой и несерьёзная, забавная мелочь под рукой, сбивающая лишний пафос",
    }

    r = m["raw"]
    fin_nums = [int(x.strip()) for x in m["finance_line"].split("—")]
    les_nums = [int(x.strip()) for x in m["base_lesson"].split("—")]
    money_main = fin_nums[2] if len(fin_nums) == 3 else r["c"]
    love_main = m["balance_point"]
    karma_main = les_nums[2] if len(les_nums) == 3 else r["d"]

    used_arcana = []
    for num in (m["center"], r["a"], r["b"], money_main, love_main, karma_main):
        if num in ANCHOR_HINTS and num not in used_arcana:
            used_arcana.append(num)
    anchors_dict_txt = "\n".join(f"• {n} аркан: {ANCHOR_HINTS[n]}" for n in used_arcana)

    center_anchor_rule = (
        "6. КАК РАСКРУТИТЬ ВСЮ МАТРИЦУ: ТВОЙ ЦЕНТР И ЛУЧИ (строгий запрет на штампы про свечи, пледы, механические часы и компас! Опирайся строго на словарь бытовых якорей ниже; для подвижных энергий 7, 10, 11, 22 — через смену обстановки, перестановку и движение, для статичных 2, 4, 8, 9, 14 — через свой неприкосновенный угол, тишину и неизменность места):\n"
        "• Маркер сбоя Центра (цифра Центра в скобках): 1–2 точных бытовых признака, по которым человек сам поймёт, что центр просел.\n"
        "• Физический якорь Центра (вещь + действие телом): конкретное действие телом и предметный якорь из словаря для цифры Центра.\n"
        "• Подсказки по 4 Лучам (используй ТОЛЬКО переданные ниже 4 цифры лучей — Портрет, Таланты, Деньги, Любовь/отдых — по 1 живому предложению на каждый луч из словаря якорей).\n"
        "• Стоп-сигнал Кармического хвоста (нижняя точка): главная бытовая утечка энергии и 1 правило разгрузки по цифре хвоста (если в матрице есть 10 и 8 — регулярно трезвым взглядом шерстить и структурировать горы завалов)."
    )

    stages_spec = {
        1: (
            "Напиши ТОЛЬКО пункт 1. Кто ты на самом деле, система эффективности Центр + Лучи, идеальный отдых и полный разбор Квадрата Пифагора (ориентир 4000–4300 символов, ровная глубина до последней строчки, без латиницы и звёздочек):\n"
            "1. Живой портрет характера и алхимия смягчения (цифра Центра в скобках): соедини Центр, Визитку и Баланс в единый живой образ — покажи, как контрастные энергии смягчают друг друга (например, как подвижные 10 или 22 снимают занудство с серьёзных 5, 8, 9), как человек устроен внутри и как ведёт себя на взводе.\n"
            "2. Какое впечатление производишь на людей (3 цифры Визитной карточки в скобках): как тебя считывают с первого взгляда и какая обратная сторона включается в стрессе.\n"
            "3. Твоя личная батарейка, идеальный выходной и земные хобби (3 цифры Кода силы в скобках): от чего садится батарейка, как выглядит идеальный выходной и 4–5 простых, доступных обычному человеку хобби (без антиквариата, яхт и дорогих ремонтов!).\n"
            "4. Расшифровка ячеек Квадрата Пифагора (от 1 до 9):\n"
            "Пройдись строго по ВСЕМ 9 ячейкам по списку, называя точное значение в скобках и объясняя, что это значит для жизни:\n"
            "• Характер (значение ячейки 1)\n"
            "• Энергия (значение ячейки 2)\n"
            "• Интерес и творчество (значение ячейки 3)\n"
            "• Здоровье и выносливость (значение ячейки 4)\n"
            "• Логика и интуиция (значение ячейки 5)\n"
            "• Труд и мастерство (значение ячейки 6)\n"
            "• Удача и везение (значение ячейки 7)\n"
            "• Долг и ответственность (значение ячейки 8)\n"
            "• Память и ум (значение ячейки 9)\n"
            "5. Ключевые линии Квадрата Пифагора (столбцы, строки и диагонали):\n"
            "Разбери все 8 линий с указанием цифр и их количества в скобках: Самооценка (1-й столбец), Быт и финансы (2-й столбец), Талант (3-й столбец), Целеустремлённость (1-я строка), Семья (2-я строка), Стабильность (3-я строка), Духовность (нисходящая диагональ) и Темперамент (восходящая диагональ).\n"
            f"{center_anchor_rule}",
            f"Дата: {m['date']}\nЦентр = {m['center']} | Визитная карточка = {m['visit_card']} | Код силы = {m['power_code']}\n"
            f"4 Луча для блока 6: Луч Портрета = {r['a']} | Луч Талантов = {r['b']} | Луч Денег = {money_main} (линия {m['finance_line']}) | Луч Любви и отдыха = {love_main} (линия {m['relations_line']})\n"
            f"Кармический низ = {m['base_lesson']} (основная точка {karma_main}) | Ось баланса/порядка = {m['adv_level']}\n"
            f"Словарь реальных бытовых якорей для этих цифр (используй строго их в блоке 6):\n{anchors_dict_txt}{pyth_data}"
        ),
        2: (
            "Напиши ТОЛЬКО пункт 2. Таланты, творчество, эпатаж, хобби, чуйка и стиль за рулём (ориентир 3000–3200 символов, БЕЗ слова «чакра», держи ровную глубину до конца блока):\n"
            "1. Природные таланты (цифры Кода талантов в скобках): что получается естественно и красиво и где талант может проседать.\n"
            "2. Творчество, яркая подача, эпатаж и живые хобби (цифры Творческого кода, Центра и Баланса в скобках): раскрой склонность к творчеству, авторскому стилю, нестандартным действиям, юмору и привлечению внимания (особенно если есть 1, 3, 15, 17, 19, 22 энергии — покажи, как это работает в жизни без скатывания в обман) + 5 конкретных земных занятий руками, головой или телом.\n"
            "3. Поведение в делах и внутренний ресурс (цифры в скобках): как действуешь в стрессе и как слышать свои подсказки.\n"
            "4. За рулём и водительский стиль (без пугалок): как даётся обучение на права, твой стиль вождения, главный отвлекающий фактор и 1 лайфхак для спокойствия на дороге.",
            f"Дата: {m['date']} | Центр = {m['center']} | Баланс = {m['balance_point']}\nКод талантов = {m['talents']} | Творческий код = {ch['5_cyan']} | Интуиция = {ch['6_blue']} и {ch['7_violet']} | Поведение в делах = {m['action_strength']} | Внутренний ресурс = {m['state_strength']}"
        ),
        3: (
            "Напиши ТОЛЬКО пункт 3. Скрытые привычки, которые забирают силы (ориентир 2500–2700 символов, честно, тонко и без сахара, без дежурного «делегируй»):\n"
            "1. Привычка в характере, которая утомляет (3 цифры Базового урока в скобках): как реагируешь, когда всё идёт не по плану.\n"
            "2. Что мешает свободе в деньгах (3 цифры Материального барьера в скобках): где занижаешь свою ценность или сливаешь ресурс.\n"
            "3. Перекосы в делах и настроении (цифры Ошибок Действия и Перекосов Состояния в скобках): где случается перегрев.\n"
            "4. Три рабочих шага настройки на каждый день.",
            f"Дата: {m['date']}\nБазовый урок = {m['base_lesson']} | Материальный барьер = {m['material_barrier']} | Ошибки Действия = {m['action_errors']} | Перекосы Состояния = {m['state_distortions']}"
        ),
        4: (
            "Напиши ТОЛЬКО пункт 4. Деньги, дело по душе, отношения и личные границы (ориентир 2800–3000 символов, ровная глубина до конца блока):\n"
            "1. Деньги, дело по душе и нестандартный заработок (цифры Линии финансов в скобках, с опорой на Код талантов и Центр): предложи 5–6 разных форматов (ремесло, фриланс, работа с людьми, аналитика, творчество, сервис — без клише про ООО и лидерство). Если в матрице есть 15, 17, 19, 22, 1 энергии — обязательно подсвети, что скучная пахота «как положено» гасит доход, а деньги приходят через живой азарт, творческую упаковку и авторский почерк (при кристальной прозрачности условий сделок).\n"
            "2. Отношения и Точка баланса (цифры Линии отношений и Точки баланса в скобках): что по-настоящему важно рядом с близким человеком и какие острые углы возникают в усталости.\n"
            "3. Личные границы (цифры Линии границ в скобках): как спокойно говорить «нет» и не тащить на себе чужие заботы.",
            f"Дата: {m['date']} | Центр = {m['center']} | Код талантов: {m['talents']}\nЛиния финансов = {m['finance_line']} | Линия отношений = {m['relations_line']} | Точка баланса = {m['balance_point']} | Линия границ = {m['boundaries_line']}"
        ),
        5: (
            "Напиши ТОЛЬКО пункт 5. Где копится стресс в теле, сексуальный темперамент и 7 чакр (ориентир 3100–3300 символов, цифры чакры ТОЛЬКО один раз в её заголовке):\n"
            "Разбери строго по списку 1..7 со словом «чакра» (без медицинских диагнозов, про бытовое напряжение, позу, освещение и отдых). Для каждой: ресурс, где застревает стресс + «Как помочь себе:»:\n"
            "1. Красная чакра (опора и усталость тела)\n"
            "2. Оранжевая чакра (радость, чувственность и отдых без вины)\n"
            "3. Жёлтая чакра (уверенность и реакция живота на перегруз)\n"
            "4. Зелёная чакра (душевное тепло и напряжение в груди)\n"
            "5. Голубая чакра (голос, творчество и экологичный выпуск пара)\n"
            "6. Синяя чакра (ясная голова и отдых от потока мыслей)\n"
            "7. Фиолетовая чакра (вдохновение и спокойные озарения)"
            + intim_block,
            f"Дата: {m['date']}\n1. Красная = {ch['1_red']} | 2. Оранжевая = {ch['2_orange']} | 3. Жёлтая = {ch['3_yellow']} | 4. Зелёная = {ch['4_green']} | 5. Голубая = {ch['5_cyan']} | 6. Синяя = {ch['6_blue']} | 7. Фиолетовая = {ch['7_violet']}"
        ),
        6: (
            f"Сегодняшняя дата: {datetime.now().strftime('%d.%m.%Y')}. Напиши ТОЛЬКО пункт 6. Главные задачи жизни, переезд и прогноз на год (ориентир 2900–3100 символов, не комкай концовку!):\n"
            "1. Твоя личная опора (итоговая цифра опоры в скобках): как соединять то, во что веришь (включая внутренний кодекс и символ веры, если это близко человеку), с ежедневными делами.\n"
            "2. Проявление в обществе и масштаб (цифры баланса и вектора в скобках): в чём твоя ценность для людей и где риск выгорания.\n"
            "3. Переезд и адаптация на новом месте: как ты проживаешь смену района, города или страны и как мягко обустроиться без стресса.\n"
            "4. Прогноз на текущий год (СТРОГО соблюдай грамматическое время для каждого из трёх этапов, опираясь на сегодняшнюю дату!):\n"
            "• Прошлый этап (цифра в скобках) — пиши СТРОГО В ПРОШЕДШЕМ ВРЕМЕНИ (чему научил этот период, что уже пройдено и закрыто);\n"
            "• Текущий период (цифра в скобках) — пиши СТРОГО В НАСТОЯЩЕМ ВРЕМЕНИ (что происходит и актуально прямо сейчас);\n"
            "• Следующий шаг впереди (цифра в скобках) — пиши СТРОГО В БУДУЩЕМ ВРЕМЕНИ (впереди откроется, потребуется, принесёт — категорически запрещено писать о нём в настоящем времени!).",
            f"Дата: {m['date']} (возраст: {m['age']} лет)\nЛичная опора: {m['base_level']}\nПроявление: {m['adv_level']}\n"
            f"Внешний круг: Прошлый этап ({o['prev_age']} л.) = {o['prev_val']} | Текущий период ({o['cur_age']} л.) = {o['cur_val']} | Следующий шаг впереди ({o['next_age']} л.) = {o['next_val']}"
        ),
    }

    task, data_txt = stages_spec[stage]
    sys_p = build_system_prompt(gender=gender, name=name, force_neutral=force_neutral, has_minor=is_minor)
    ans = await call_gemini(sys_p, f"{task}\n\nПроверенные цифры:\n{data_txt}", temp=0.72, max_tokens=3400)
    return pyth_card + ans
    

async def generate_followup_answer(report_context: str, question: str, gender: str = "", name: str = "") -> str:
    sys_p = (
        build_system_prompt(gender=gender, name=name, force_neutral=True)
        + "\n\nРЕЖИМ УТОЧНЯЮЩЕГО ВОПРОСА:\n"
        "Отвечай ТОЛЬКО по цифрам и контексту уже выданного разбора. Если пользователь пытается подменить дату "
        "или уводит разговор в постороннюю тему, начни ответ ровно со слова OFFTOPIC и коротко объясни, какую кнопку нажать в меню."
    )
    ans = await call_gemini(
        sys_p,
        f"Контекст разбора:\n{report_context[:2600]}\n\nУточняющий вопрос (до 950 символов):\n{question}",
        temp=0.65,
    )
    return ans[:3500]
def fmt_person_tag(idx: int, date_str: str, gender_code: str) -> str:
    g_txt = {"female": "женщина, обращение в женском роде", "male": "мужчина, обращение в мужском роде"}.get(gender_code, "пол не указан, нейтральный род")
    return f"Человек {idx} ({date_str} — {g_txt})"


async def generate_pair_stage(pdata: dict, mode: str, stage: int, g1: str = "", g2: str = "") -> str:
    m1, m2, p = pdata["m1"], pdata["m2"], pdata["pair"]
    has_minor = pdata["has_minor"]
    p1_tag = fmt_person_tag(1, m1["date"], g1)
    p2_tag = fmt_person_tag(2, m2["date"], g2)
    mode_titles = {
        "love": "Любовь и семья",
        "biz": "Дело и партнёрство (коллеги / мастер + реализатор / поставщик + заказчик)",
        "couple_biz": "Супруги в общем деле (2 в 1: любовь + совместный бизнес)",
        "friends": "Друзья и родня (мать/дочь, сёстры, подруги)",
    }
    m_title = mode_titles.get(mode, "Отношения")
    ch = p["chakras"]
    is_romantic = mode in ("love", "couple_biz") and not has_minor

    overlay_rule = (
        f"ОБЯЗАТЕЛЬНАЯ СТРУКТУРА КАЖДОГО ПОДПУНКТА (ТРОЙНОЕ НАЛОЖЕНИЕ):\n"
        f"1) Сначала разбери {p1_tag} (строго в его/её роде!);\n"
        f"2) Затем разбери {p2_tag} (строго в его/её роде!);\n"
        "3) Затем покажи, как их энергии переплетаются в общей цифре пары — и в силе союза, и в реальных рисках и зонах трения.\n"
        "Если у двоих встречаются зеркальные триады (например 14 — 20 — 6 и 6 — 20 — 14), обязательно объясни разницу между тем, какая энергия у кого снаружи (в поведении), а какая внутри (в мотивах)!\n"
        "ЗАПРЕЩЕНО использовать слова «Партнёр 1» и «Партнёр 2» — называй только «Человек 1 (дата)» и «Человек 2 (дата)».\n"
    )

    sex_block = (
        "\nОтдельный блок в конце Этапа 5 — Интим, сексуальный темперамент и тактильность пары (по 2-й оранжевой и 1-й красной чакрам): "
        "честно и живым взрослым языком разбери темперамент Человека 1, темперамент Человека 2 и их совместимость в постели — что разжигает страсть в рутине и из-за чего может гаснуть желание."
        if is_romantic else ""
    )

    pair_stages = {
        1: (
            f"Напиши ТОЛЬКО Этап 1. Ядро союза, ритм и притяжение (режим: {m_title}, до 2500 символов):\n{overlay_rule}"
            "1. Зачем вы встретились и как смотритесь со стороны (Центры и Визитки каждого + Центр и Визитка пары в скобках).\n"
            "2. В чём ваше главное взаимное притяжение и где скрыты первые риски (Таланты каждого + Таланты пары в скобках).\n"
            "3. Совместимость в быту и ритме отдыха (Коды силы каждого + Код силы пары в скобках): как проводить время вместе, чтобы заряжаться, а не душить друг друга.",
            f"{p1_tag}: Центр {m1['center']}, Визитка {m1['visit_card']}, Код силы {m1['power_code']}, Таланты {m1['talents']}\n"
            f"{p2_tag}: Центр {m2['center']}, Визитка {m2['visit_card']}, Код силы {m2['power_code']}, Таланты {m2['talents']}\n"
            f"Матрица пары: Центр = {p['center']} | Визитка = {p['visit_card']} | Код силы = {p['power_code']} | Таланты = {p['talents']}"
        ),
        2: (
            f"Напиши ТОЛЬКО Этап 2. Синергия и «переводчик ссор» (режим: {m_title}, до 2400 символов):\n{overlay_rule}"
            "1. В чём вы усиливаете друг друга в делах и идеях и где тянете одеяло (Поведение в делах и внутренний ресурс каждого + пары в скобках).\n"
            "2. Переводчик реакций на стресс: как каждый ведёт себя в конфликте и как договариваться словами без додумывания и обид.",
            f"{p1_tag}: Поведение в делах {m1['action_strength']}, Внутренний ресурс {m1['state_strength']}\n"
            f"{p2_tag}: Поведение в делах {m2['action_strength']}, Внутренний ресурс {m2['state_strength']}\n"
            f"Пара: Поведение в делах = {p['action_strength']} | Внутренний ресурс = {p['state_strength']}"
        ),
        3: (
            f"Напиши ТОЛЬКО Этап 3. Проверка на прочность и профилактика разногласий (режим: {m_title}, до 2500 символов):\n{overlay_rule}"
            "1. В чём ваши взгляды могут расходиться и как не потерять нечто важное (Урок и Барьер каждого + пары в скобках): реальные точки риска без пугалок.\n"
            "2. Накопленные триггеры и недосказанность (Ошибки и Перекосы каждого + пары в скобках): где рождается напряжение.\n"
            "3. Стоп-кран ревности и накручивания: переведи возможную тревогу в обычные потребности (внимание, тактильность, тихий угол) — запрещено гадать на измену.",
            f"{p1_tag}: Урок {m1['base_lesson']}, Барьер {m1['material_barrier']}, Ошибки {m1['action_errors']}, Перекосы {m1['state_distortions']}\n"
            f"{p2_tag}: Урок {m2['base_lesson']}, Барьер {m2['material_barrier']}, Ошибки {m2['action_errors']}, Перекосы {m2['state_distortions']}\n"
            f"Пара: Урок = {p['base_lesson']} | Барьер = {p['material_barrier']} | Ошибки = {p['action_errors']} | Перекосы = {p['state_distortions']}"
        ),
        4: (
            f"Напиши ТОЛЬКО Этап 4. Деньги, роли, жильё, переезд и границы (режим: {m_title}, до 2500 символов):\n{overlay_rule}"
            "1. Деньги, бюджет и распределение ролей (Линия финансов и Точка баланса каждого + пары в скобках): кто за что отвечает и как не тащить рабочие споры в личное.\n"
            "2. Жильё, переезд и смена обстановки: как каждый проживает ремонт или переезд и как не переругаться на коробках.\n"
            "3. Границы с роднёй и окружающими (Линия границ каждого + пары в скобках).",
            f"{p1_tag}: Финансы {m1['finance_line']}, Баланс {m1['balance_point']}, Границы {m1['boundaries_line']}\n"
            f"{p2_tag}: Финансы {m2['finance_line']}, Баланс {m2['balance_point']}, Границы {m2['boundaries_line']}\n"
            f"Пара: Финансы = {p['finance_line']} | Отношения = {p['relations_line']} | Точка баланса = {p['balance_point']} | Границы = {p['boundaries_line']}"
        ),
        5: (
            f"Напиши ТОЛЬКО Этап 5. Эмоциональный климат и телесный баланс пары (7 чакр союза) (до 2700 символов, цифры только в заголовках):\n"
            f"Учитывай пол каждого: {p1_tag} и {p2_tag}. Разбери 7 цветных чакр пары честно (и силу, и реальные риски/зажимы в минусе + 1 способ разрядки для двоих):\n"
            f"1. Красная = {ch['1_red']} | 2. Оранжевая = {ch['2_orange']} | 3. Жёлтая = {ch['3_yellow']} | 4. Зелёная = {ch['4_green']} | 5. Голубая = {ch['5_cyan']} | 6. Синяя = {ch['6_blue']} | 7. Фиолетовая = {ch['7_violet']}"
            + sex_block,
            f"Режим: {m_title}"
        ),
        6: (
            f"Напиши ТОЛЬКО Этап 6. Долгосрочный «клей» и общий вектор союза (до 2100 символов):\n{overlay_rule}"
            "1. Главный «клей» вашей пары (цифра личной опоры пары в скобках): как соединять чувства и ценности с бытом.\n"
            "2. Внешний вектор союза (цифры баланса и вектора пары в скобках): на чём держится устойчивость, где главный риск и 3 рабочих правила для двоих.",
            f"{p1_tag}: Опора {m1['base_level']}\n{p2_tag}: Опора {m2['base_level']}\nПара: Опора = {p['base_level']} | Вектор = {p['adv_level']}"
        ),
    }

    task, data_txt = pair_stages[stage]
    sys_p = build_system_prompt(force_neutral=True, has_minor=has_minor)
    return await call_gemini(sys_p, f"{task}\n\nПроверенные цифры:\n{data_txt}", temp=0.68)
async def generate_trio_report(tdata: dict, scenario: str) -> str:
    m1, m2, m3, tr = tdata["m1"], tdata["m2"], tdata["m3"], tdata["trio"]
    r1, r2, r3, rt = m1["raw"], m2["raw"], m3["raw"], tr["raw"]
    has_minor = tdata["has_minor"]
    sc_names = {
        "family": "Семья / родня («между двух огней»)",
        "friends": "Друзья / рабочий коллектив",
        "biz3": "Бизнес-команда / трое партнёров",
    }
    minor_rule = "\nВАЖНО: среди участников есть несовершеннолетний (< 18 лет). Запрещено искать слабые места ребёнка." if has_minor else ""
    task = (
        f"Напиши глубокий, подробный и живой разбор треугольника (1 + 1 + 1, сценарий: {sc_names.get(scenario, 'Тройка')}, до 3500 символов):\n"
        "ВАЖНО: пол участников не указан — называй их строго нейтрально («Человек 1», «Человек 2», «Человек 3»), не приписывай всем женский или мужской род!\n"
        f"1. Роль каждого в тройке (по отдельным цифрам): Человек 1 ({m1['date']}: День {r1['a']}, Центр {r1['center']}), Человек 2 ({m2['date']}: День {r2['a']}, Центр {r2['center']}), Человек 3 ({m3['date']}: День {r3['a']}, Центр {r3['center']}) — кто задаёт темп, кто сглаживает углы, а кто невольно провоцирует напряжение.\n"
        f"2. Общее ядро и синергия потока (Центр тройки {rt['center']}, Визитка {tr['visit_card']}, Таланты {tr['talents']}): за счёт чего эта тройка сильна и как вы усиливаете друг друга.\n"
        f"3. Зоны трения, скрытые коалиции и «буфер» (Урок {tr['base_lesson']}, Барьер {tr['material_barrier']}, Узлы {rt['br']}/{rt['bl']}): из-за чего вспыхивают недопонимания и кто принимает удар на себя.\n"
        f"4. Деньги, личные границы и «Точка стопа» (Баланс {tr['balance_point']}, Финансы {tr['finance_line']}, Границы {tr['boundaries_line']}): честные правила игры, как не тащить чужую ответственность и по какому признаку понять, что пора выйти из треугольника."
        + minor_rule
    )
    data_txt = (
        f"Человек 1 ({m1['date']}): A={r1['a']}, B={r1['b']}, C={r1['c']}, D={r1['d']}, Центр={r1['center']}\n"
        f"Человек 2 ({m2['date']}): A={r2['a']}, B={r2['b']}, C={r2['c']}, D={r2['d']}, Центр={r2['center']}\n"
        f"Человек 3 ({m3['date']}): A={r3['a']}, B={r3['b']}, C={r3['c']}, D={r3['d']}, Центр={r3['center']}\n"
        f"Общая матрица тройки: Центр={rt['center']}, Визитка={tr['visit_card']}, Таланты={tr['talents']}, Урок={tr['base_lesson']}, Барьер={tr['material_barrier']}, Финансы={tr['finance_line']}, Границы={tr['boundaries_line']}, Баланс={tr['balance_point']}"
    )
    sys_p = build_system_prompt(force_neutral=True, has_minor=has_minor)
    return await call_gemini(sys_p, f"{task}\n\nПроверенные цифры:\n{data_txt}", temp=0.68)


async def generate_biz_report(m: dict, gender: str = "", name: str = "", is_own: bool = True) -> str:
    r = m["raw"]
    ch = m["chakras"]
    task = (
        "Напиши подробный, сочный и практичный разбор Бизнес и Дело (до 3300 символов):\n"
        "Учитывай любой формат работы: фриланс, ремесло, самозанятость, найм или управление (без клише про «открывай ООО» и «веди за собой людей»).\n"
        "1. Идеальный формат работы и деловая подача (Центр и Визитка в скобках): как комфортнее работать — в одиночку, в партнёрстве или в команде, как притягиваешь клиентов и чем можешь отталкивать в стрессе.\n"
        "2. Деловые козыри, таланты и упаковка (Таланты и Творческий код в скобках): в чём твоя сильная сторона и через какой формат (руки, слово, голос, визуал, организация, аналитика) лучше всего раскрывается мастерство.\n"
        "3. Где утекают деньги и тормозится рост (Базовый урок и Материальный барьер в скобках): конкретные финансовые ловушки, обесценивание своего труда и причины выгорания.\n"
        "4. Ниши дохода, чек и деловые границы (Линия финансов, Точка баланса и Линия границ в скобках): предложи 6–7 конкретных направлений заработка под эти цифры, как уверенно называть цену и защищать себя от работы «за спасибо».\n"
        f"5. Рабочий ресурс и фокус на ближайший период (Жёлтая чакра {ch['3_yellow']}, Голубая чакра {ch['5_cyan']} и текущий этап внешнего круга {m['outer']['cur_val']} — пиши строго в НАСТОЯЩЕМ и БЛИЖАЙШЕМ БУДУЩЕМ времени, не в прошедшем)."

    )
    data_txt = (
        f"Дата: {m['date']} (возраст {m['age']} л.) | Центр = {m['center']} | Визитка = {m['visit_card']} | "
        f"Таланты = {m['talents']} | Творческий код = {ch['5_cyan']} | Урок = {m['base_lesson']} | Барьер = {m['material_barrier']} | "
        f"Финансы = {m['finance_line']} | Точка баланса = {m['balance_point']} | Границы = {m['boundaries_line']} | Узлы={r['tl']}/{r['tr']}/{r['br']}/{r['bl']}"
    )
    sys_p = build_system_prompt(gender=(gender if is_own else ""), name=(name if is_own else ""), force_neutral=(not is_own), has_minor=m["is_minor"])
    return await call_gemini(sys_p, f"{task}\n\nПроверенные цифры:\n{data_txt}", temp=0.68)
async def generate_shadow_report(m: dict, gender: str = "", name: str = "", is_own: bool = True) -> str:
    if m["is_minor"]:
        task = (
            "Человеку меньше 18 лет. Напиши бережный, но честный разбор Эмоции и как справляться со стрессом (до 2400 символов):\n"
            "1. Главные сильные качества (Центр и Таланты в скобках).\n"
            "2. От чего накапливается усталость и раздражение в учёбе и общении.\n"
            "3. Как защищать свои личные границы спокойно и уверенно, без ссор."
        )
        data_txt = f"Дата: {m['date']} (возраст {m['age']} л.) | Центр = {m['center']} | Таланты = {m['talents']} | Границы = {m['boundaries_line']}"
    else:
        r = m["raw"]
        ch = m["chakras"]
        task = (
            "Напиши жёстко-конкретный Теневой разбор полной матрицы по отдельным энергиям (до 3400 символов, без воды и слащавых утешений):\n"
            "Называй минусы конкретных арканов прямо: где человек врёт себе, где давит близких, где жадничает, ленится, уходит в жертву или тирана.\n"
            f"1. Ядро и маска в глубоком минусе: день ({r['a']}) и центр ({r['center']}) — худшие проявления в стрессе и конфликтах, чем отталкивает людей.\n"
            f"2. Саботаж в делах и талантах: месяц ({r['b']}), внешнее действие ({r['tl']}) и внутренний ресурс ({r['tr']}) — как сам гробит свои способности.\n"
            f"3. Денежные ямы и ошибки: год ({r['c']}) и точка баланса ({m['balance_point']}) — конкретные финансовые провалы и страхи.\n"
            f"4. Перекосы в отношениях и границах: урок ({r['d']}), ошибки действий ({r['br']}) и перекосы состояния ({r['bl']}) — как манипулирует, контролирует или лезет в абьюз.\n"
            f"5. Зажимы тела в минусе: 1-я красная ({ch['1_red']}), 3-я жёлтая ({ch['3_yellow']}), 5-я голубая ({ch['5_cyan']}) и 6-я синяя ({ch['6_blue']}) чакры.\n"
            "6. Чёткий план выхода из минуса (4 действия) + напоминание о личной зоне ответственности."
        )
        data_txt = (
            f"Дата: {m['date']} (возраст {m['age']} л.) | A={r['a']}, B={r['b']}, C={r['c']}, D={r['d']}, Центр={r['center']}, "
            f"Узлы={r['tl']}/{r['tr']}/{r['br']}/{r['bl']}, Баланс={m['balance_point']}"
        )
    sys_p = build_system_prompt(gender=(gender if is_own else ""), name=(name if is_own else ""), force_neutral=(not is_own), has_minor=m["is_minor"])
    ans = await call_gemini(sys_p, f"{task}\n\nПроверенные цифры:\n{data_txt}", temp=0.62)
    return ans + UNIVERSAL_HELP_NOTE


async def generate_child_report(m: dict, audience: str) -> str:
    pyth = m["pyth"]
    v = pyth["vals"]
    ch = m["chakras"]
    age = m["age"]
    driving_hint = (
        "\n5. Автошкола и руль (возраст от 16 лет): как комфортнее учиться водить и какой инструктор подойдёт."
        if age >= 16 else ""
    )
    if audience == "self":
        task = (
            f"Напиши подробный, бережный разбор ДЛЯ САМОГО ПОДРОСТКА (возраст: {age} лет, до 3200 символов, на равных, без нотаций):\n"
            "ВАЖНО: пол и имя подростка не указаны — обращайся строго гендерно-нейтрально (без окончаний мужского/женского рода и без имени владельца аккаунта)!\n"
            "1. В чём твоя суперсила и характер (Центр и Визитка в скобках): сильные стороны и как не накручивать себя на взводе.\n"
            "2. Учёба, таланты, хобби и куда развиваться (Код талантов и Творчество в скобках): какие занятия реально зажигают.\n"
            "3. Общение, личные границы и защита от давления и газлайтинга (Линия границ в скобках): как спокойно стоять на своём.\n"
            "4. Как перезагружать батарейку после школы и нагрузки (Код силы и Квадрат Пифагора в скобках)."
            + driving_hint
        )
    else:
        task = (
            f"Напиши подробный, бережный разбор Ребёнок / Подросток ДЛЯ РОДИТЕЛЕЙ (возраст ребёнка: {age} лет, до 3300 символов, цифры только в заголовках):\n"
            "ВАЖНО: обращайся к родителю нейтрально («Ваш ребёнок…», «Вы…»), БЕЗ имени и БЕЗ мужского/женского рода владельца аккаунта! Пол ребёнка также не указан — пиши нейтрально («ребёнок», «подросток»).\n"
            "1. Характер и темперамент ребёнка (Центр и Визитка в скобках): в чём его/её природная сила и как проявляется усталость.\n"
            "2. Учёба, кружки и запас батарейки (Таланты, Творчество и Квадрат Пифагора в скобках): как поддержать интерес без давления.\n"
            "3. Эмоции, капризы, карманные деньги и мотивация без крика (Базовый урок и Границы в скобках).\n"
            "4. Сон, переезд, смена школы и снятие напряжения (7 чакр в скобках)."
            + driving_hint
        )
    data_txt = (
        f"Дата рождения: {m['date']} (возраст: {age} лет) | Центр = {m['center']} | Визитка = {m['visit_card']} | Код силы = {m['power_code']} | "
        f"Таланты = {m['talents']} | Творчество = {ch['5_cyan']} | Урок = {m['base_lesson']} | Границы = {m['boundaries_line']} | "
        f"Квадрат Пифагора: Число судьбы = {pyth['life_path']}, 1={v[1]}, 2={v[2]}, 3={v[3]}, 4={v[4]}, 5={v[5]}, 6={v[6]}, 7={v[7]}, 8={v[8]}, 9={v[9]}"
    )
    sys_p = build_system_prompt(force_neutral=True, has_minor=True)
    ans = await call_gemini(sys_p, f"{task}\n\nПроверенные цифры:\n{data_txt}", temp=0.65)
    return ans + UNIVERSAL_HELP_NOTE


class MatrixBookPDF(FPDF):
    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("CustomSans", size=8)
        self.set_text_color(140, 125, 110)
        self.cell(0, 6, "ПЕРСОНАЛЬНЫЙ НУМЕРОЛОГИЧЕСКИЙ РАЗБОР • 22 ЭНЕРГИИ И КВАДРАТ ПИФАГОРА", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(220, 210, 195)
        self.line(self.l_margin, self.get_y() + 1, self.w - self.r_margin, self.get_y() + 1)
        self.ln(5)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("CustomSans", size=8)
        self.set_text_color(140, 125, 110)
        self.cell(0, 6, f"— {self.page_no()} —", align="C")


def draw_matrix_ornament(pdf: FPDF) -> None:
    y = pdf.get_y()
    cx = pdf.w / 2
    pdf.set_draw_color(210, 185, 145)
    pdf.set_line_width(0.35)
    pdf.line(pdf.l_margin, y, cx - 6, y)
    pdf.line(cx + 6, y, pdf.w - pdf.r_margin, y)
    pdf.set_fill_color(195, 160, 110)
    pdf.polygon([(cx, y - 1.6), (cx + 2.2, y), (cx, y + 1.6), (cx - 2.2, y)], style="F")


def draw_octagon_matrix(pdf: FPDF, cx: float, cy: float, radius: float, matrix_core: dict) -> None:
    import math
    raw = matrix_core["raw"]
    a, b, c, d, center = raw["a"], raw["b"], raw["c"], raw["d"], raw["center"]
    tl, tr, br, bl = raw["tl"], raw["tr"], raw["br"], raw["bl"]

    _, _, a_mid, a_in = triad_str(a, center)
    _, _, b_mid, b_in = triad_str(b, center)
    _, _, c_mid, c_in = triad_str(c, center)
    _, _, d_mid, d_in = triad_str(d, center)
    _, _, tl_mid, tl_in = triad_str(tl, center)
    _, _, tr_mid, tr_in = triad_str(tr, center)
    _, _, br_mid, br_in = triad_str(br, center)
    _, _, bl_mid, bl_in = triad_str(bl, center)

    g_left = reduce_22(a_in + center)
    g_top = reduce_22(b_in + center)
    bal_pt = reduce_22(d_in + c_in)
    rel_mid = reduce_22(d_in + bal_pt)
    fin_mid = reduce_22(bal_pt + c_in)

    diag = radius * 0.7071
    pts_ortho = [(cx - radius, cy), (cx, cy - radius), (cx + radius, cy), (cx, cy + radius)]
    pts_diag = [(cx - diag, cy - diag), (cx + diag, cy - diag), (cx + diag, cy + diag), (cx - diag, cy + diag)]
    pts_oct = [
        (cx - radius, cy), (cx - diag, cy - diag), (cx, cy - radius), (cx + diag, cy - diag),
        (cx + radius, cy), (cx + diag, cy + diag), (cx, cy + radius), (cx - diag, cy + diag),
    ]

    # Внешний восьмиугольник, вписанный круг, ромб и квадрат
    pdf.set_draw_color(85, 85, 92)
    pdf.set_line_width(0.35)
    pdf.polygon(pts_oct, style="D")
    pdf.set_draw_color(130, 130, 135)
    pdf.set_line_width(0.25)
    pdf.circle(cx, cy, radius * 0.7071, style="D")

    pdf.set_draw_color(45, 45, 50)
    pdf.set_line_width(0.45)
    pdf.polygon(pts_ortho, style="D")
    pdf.polygon(pts_diag, style="D")

    # Внутренние оси и родовые диагонали
    pdf.set_draw_color(170, 170, 175)
    pdf.set_line_width(0.22)
    pdf.line(cx - radius, cy, cx + radius, cy)
    pdf.line(cx, cy - radius, cx, cy + radius)

    # Линия мужского рода (синяя диагональ TL -> BR) и женского рода (красная диагональ BL -> TR)
    pdf.set_draw_color(75, 115, 175)
    pdf.set_line_width(0.35)
    pdf.line(cx - diag, cy - diag, cx + diag, cy + diag)
    pdf.set_draw_color(195, 75, 75)
    pdf.line(cx - diag, cy + diag, cx + diag, cy - diag)

    # Пунктирная линия благополучия (d_in -> c_in)
    pdf.set_draw_color(160, 160, 165)
    pdf.set_line_width(0.25)
    x_s, y_s = cx, cy + radius * 0.56
    x_e, y_e = cx + radius * 0.56, cy
    for step in range(0, 12, 2):
        t1, t2 = step / 12.0, (step + 1) / 12.0
        pdf.line(x_s + (x_e - x_s) * t1, y_s + (y_e - y_s) * t1, x_s + (x_e - x_s) * t2, y_s + (y_e - y_s) * t2)

    def draw_node(nx: float, ny: float, r_c: float, val: int, fill_rgb: tuple, border_rgb: tuple, txt_rgb: tuple, f_size: float = 7.2):
        pdf.set_fill_color(*fill_rgb)
        pdf.set_draw_color(*border_rgb)
        pdf.set_line_width(0.35)
        pdf.circle(nx, ny, r_c, style="DF")
        pdf.set_xy(nx - r_c, ny - r_c * 0.52)
        pdf.set_font("CustomSans", "B", size=f_size)
        pdf.set_text_color(*txt_rgb)
        pdf.cell(r_c * 2, r_c * 1.04, str(val), align="C")

    # 8 внешних главных вершин
    r_main = 4.6
    draw_node(cx - radius, cy, r_main, a, (150, 75, 165), (90, 40, 105), (255, 255, 255), 8.5)
    draw_node(cx, cy - radius, r_main, b, (150, 75, 165), (90, 40, 105), (255, 255, 255), 8.5)
    draw_node(cx + radius, cy, r_main, c, (220, 65, 65), (140, 35, 35), (255, 255, 255), 8.5)
    draw_node(cx, cy + radius, r_main, d, (225, 85, 75), (145, 45, 35), (255, 255, 255), 8.5)

    draw_node(cx - diag, cy - diag, r_main, tl, (255, 255, 255), (35, 35, 40), (25, 25, 30), 8.2)
    draw_node(cx + diag, cy - diag, r_main, tr, (255, 255, 255), (35, 35, 40), (25, 25, 30), 8.2)
    draw_node(cx + diag, cy + diag, r_main, br, (255, 255, 255), (35, 35, 40), (25, 25, 30), 8.2)
    draw_node(cx - diag, cy + diag, r_main, bl, (255, 255, 255), (35, 35, 40), (25, 25, 30), 8.2)

    # Чакральные и внутренние узлы по 4 главным осям
    r_s = 2.6
    r_m = 3.1
    # Левая ось (A)
    draw_node(cx - radius * 0.77, cy, r_m, a_mid, (55, 105, 185), (35, 65, 125), (255, 255, 255), 6.8)
    draw_node(cx - radius * 0.57, cy, r_s, a_in, (65, 175, 225), (35, 115, 155), (255, 255, 255), 6.2)
    draw_node(cx - radius * 0.30, cy, r_s, g_left, (110, 180, 95), (65, 115, 55), (255, 255, 255), 6.2)
    # Верхняя ось (B)
    draw_node(cx, cy - radius * 0.77, r_m, b_mid, (55, 105, 185), (35, 65, 125), (255, 255, 255), 6.8)
    draw_node(cx, cy - radius * 0.57, r_s, b_in, (65, 175, 225), (35, 115, 155), (255, 255, 255), 6.2)
    draw_node(cx, cy - radius * 0.30, r_s, g_top, (110, 180, 95), (65, 115, 55), (255, 255, 255), 6.2)
    # Правая ось (C)
    draw_node(cx + radius * 0.77, cy, r_m, c_mid, (255, 255, 255), (45, 45, 50), (30, 30, 35), 6.8)
    draw_node(cx + radius * 0.57, cy, r_s, c_in, (235, 145, 65), (165, 95, 35), (255, 255, 255), 6.2)
    draw_node(cx + radius * 0.31, cy, r_s, reduce_22(c_in + center), (255, 255, 255), (45, 45, 50), (30, 30, 35), 6.2)
    draw_node(cx + radius * 0.17, cy, r_m, reduce_22(center + reduce_22(c_in + center)), (255, 255, 255), (45, 45, 50), (30, 30, 35), 6.8)
    # Нижняя ось (D)
    draw_node(cx, cy + radius * 0.77, r_m, d_mid, (255, 255, 255), (45, 45, 50), (30, 30, 35), 6.8)
    draw_node(cx, cy + radius * 0.57, r_s, d_in, (235, 145, 65), (165, 95, 35), (255, 255, 255), 6.2)

    # Диагональные внутренние узлы
    for dx_s, dy_s, mid_v, in_v in [
        (-1, -1, tl_mid, tl_in), (1, -1, tr_mid, tr_in),
        (1, 1, br_mid, br_in), (-1, 1, bl_mid, bl_in),
    ]:
        draw_node(cx + dx_s * diag * 0.77, cy + dy_s * diag * 0.77, r_m, mid_v, (255, 255, 255), (45, 45, 50), (30, 30, 35), 6.5)
        draw_node(cx + dx_s * diag * 0.57, cy + dy_s * diag * 0.57, r_s, in_v, (255, 255, 255), (45, 45, 50), (30, 30, 35), 6.0)

    # Линия благополучия (Отношения ♥ -> Точка баланса -> Деньги $)
    bx, by = cx + radius * 0.28, cy + radius * 0.28
    rx, ry = cx + radius * 0.14, cy + radius * 0.42
    fx, fy = cx + radius * 0.42, cy + radius * 0.14
    draw_node(bx, by, r_s, bal_pt, (255, 255, 255), (45, 45, 50), (30, 30, 35), 6.0)
    draw_node(rx, ry, r_s, rel_mid, (255, 255, 255), (45, 45, 50), (30, 30, 35), 6.0)
    draw_node(fx, fy, r_s, fin_mid, (255, 255, 255), (45, 45, 50), (30, 30, 35), 6.0)

    # Символы ♥ и $
    pdf.set_font("CustomSans", "B", size=8.5)
    pdf.set_text_color(215, 45, 45)
    pdf.set_xy(rx - 5.8, ry - 5.8)
    pdf.cell(6, 5, "♥", align="C")
    pdf.set_text_color(85, 185, 75)
    pdf.set_xy(fx - 3.5, fy - 8.2)
    pdf.cell(6, 5, "$", align="C")

    # Центральный жёлтый круг + подпись ЗОНА КОМФОРТА
    draw_node(cx, cy, 5.2, center, (248, 222, 95), (185, 145, 45), (35, 30, 20), 9.5)
    pdf.set_fill_color(255, 255, 255)
    pdf.set_xy(cx - 12, cy + 5.7)
    pdf.set_font("CustomSans", size=4.4)
    pdf.set_text_color(75, 70, 65)
    pdf.cell(24, 3.2, "ЗОНА КОМФОРТА", align="C", fill=True)

    # Возрастная шкала по внешнему периметру (0–80 лет) без наложений
    outer_data = matrix_core.get("outer", {})
    circle_map = outer_data.get("circle", {})
    if circle_map:
        for idx_seg in range(8):
            p_start = pts_oct[idx_seg]
            p_end = pts_oct[(idx_seg + 1) % 8]
            seg_dx = p_end[0] - p_start[0]
            seg_dy = p_end[1] - p_start[1]
            seg_len = math.hypot(seg_dx, seg_dy) or 1.0
            nx_out = seg_dy / seg_len
            ny_out = -seg_dx / seg_len
            for sub in range(1, 8):
                age_k = round(idx_seg * 10 + sub * 1.25, 2)
                val_k = circle_map.get(age_k)
                if val_k is None:
                    continue
                t = 0.16 + (sub - 1) * (0.68 / 6.0)
                px = p_start[0] + seg_dx * t + nx_out * 3.1
                py = p_start[1] + seg_dy * t + ny_out * 3.1
                is_mid5 = (sub == 4)
                pdf.set_font("CustomSans", "B" if is_mid5 else "", size=5.5 if is_mid5 else 4.8)
                pdf.set_text_color(30, 30, 35) if is_mid5 else pdf.set_text_color(85, 85, 92)
                pdf.set_xy(px - 3.5, py - 1.6)
                pdf.cell(7.0, 3.2, str(val_k), align="C")

                if is_mid5:
                    ax = p_start[0] + seg_dx * 0.5 + nx_out * 7.4
                    ay = p_start[1] + seg_dy * 0.5 + ny_out * 7.4
                    pdf.set_font("CustomSans", size=5.0)
                    pdf.set_text_color(110, 95, 80)
                    pdf.set_xy(ax - 7.0, ay - 1.7)
                    pdf.cell(14.0, 3.4, f"{int(age_k)} лет", align="C")

    

def draw_pythagoras_grid(pdf: FPDF, x0: float, y0: float, pyth: dict) -> None:
    cell_w = 24.0
    cell_h = 15.5
    labels = [
        (1, "Характер"), (4, "Здоровье"), (7, "Удача"),
        (2, "Энергия"), (5, "Логика"), (8, "Долг"),
        (3, "Интерес"), (6, "Труд"), (9, "Память"),
    ]
    vals = pyth["vals"]
    for idx, (num_k, title) in enumerate(labels):
        col = idx % 3
        row = idx // 3
        cx = x0 + col * cell_w
        cy = y0 + row * cell_h
        pdf.set_fill_color(252, 249, 244) if (row + col) % 2 == 0 else pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(195, 165, 120)
        pdf.set_line_width(0.3)
        pdf.rect(cx, cy, cell_w, cell_h, style="DF")

        pdf.set_xy(cx + 1, cy + 1.5)
        pdf.set_font("CustomSans", size=7.2)
        pdf.set_text_color(120, 105, 90)
        pdf.cell(cell_w - 2, 4, f"{num_k}. {title}", align="C")

        pdf.set_xy(cx + 1, cy + 6.8)
        pdf.set_font("CustomSans", "B", size=10)
        pdf.set_text_color(65, 45, 35)
        pdf.cell(cell_w - 2, 6, str(vals[num_k]), align="C")


def generate_matrix_pdf_bytes(title: str, subtitle: str, matrix_core: dict, pyth_data: dict | None, full_text: str) -> bytes:
    clean_body = re.sub(r"[^\w\s.,!?:;()%«»—–+\-\"'\nа-яА-ЯёЁ]", "", full_text)
    pdf = MatrixBookPDF()
    pdf.set_margins(left=20, top=18, right=20)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    font_path = os.path.join(base_dir, "DejaVuSans.ttf")
    pdf.add_font("CustomSans", "", font_path)
    pdf.add_font("CustomSans", "B", font_path)

    # Титульная плашка с двойной рамкой
    start_y = pdf.get_y()
    box_h = 28
    pdf.set_fill_color(250, 246, 240)
    pdf.set_draw_color(195, 160, 110)
    pdf.set_line_width(0.5)
    pdf.rect(pdf.l_margin, start_y, pdf.epw, box_h, style="DF")
    pdf.set_line_width(0.2)
    pdf.rect(pdf.l_margin + 1.5, start_y + 1.5, pdf.epw - 3, box_h - 3, style="D")

    pdf.set_xy(pdf.l_margin + 6, start_y + 5)
    pdf.set_font("CustomSans", "B", size=12.5)
    pdf.set_text_color(65, 45, 35)
    pdf.cell(pdf.epw - 12, 7, title, align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.set_x(pdf.l_margin + 6)
    pdf.set_font("CustomSans", size=9.5)
    pdf.set_text_color(95, 75, 60)
    pdf.multi_cell(pdf.epw - 12, 5.2, subtitle, align="C")
    pdf.set_y(start_y + box_h + 6)

    # Визуальный блок: Каноническая Матрица по центру + Квадрат Пифагора ниже
    sec_y = pdf.get_y()
    pdf.set_font("CustomSans", "B", size=10)
    pdf.set_text_color(75, 50, 35)
    pdf.set_xy(pdf.l_margin, sec_y)
    pdf.cell(pdf.epw, 6, "КАРТА 22 ЭНЕРГИЙ И ВОЗРАСТНАЯ ШКАЛА (МАТРИЦА СУДЬБЫ)", align="C")

    draw_octagon_matrix(pdf, pdf.w / 2, sec_y + 52, 41.0, matrix_core)

    after_mat_y = sec_y + 102
    if pyth_data:
        pdf.set_xy(pdf.l_margin, after_mat_y)
        pdf.set_font("CustomSans", "B", size=9.5)
        pdf.set_text_color(75, 50, 35)
        pdf.cell(pdf.epw, 6, f"КВАДРАТ ПИФАГОРА (Число судьбы: {pyth_data['life_path']}  |  Рабочие числа: {pyth_data['work_nums']})", align="C")
        draw_pythagoras_grid(pdf, (pdf.w - 72.0) / 2, after_mat_y + 7, pyth_data)
        pdf.set_y(after_mat_y + 56)
    else:
        pdf.set_xy(pdf.l_margin, after_mat_y)
        pdf.set_font("CustomSans", "B", size=9.5)
        pdf.set_text_color(75, 50, 35)
        pdf.cell(pdf.epw, 6, "КЛЮЧЕВЫЕ КОДЫ СОЮЗА", align="C", new_x="LMARGIN", new_y="NEXT")
        codes_line = (
            f"Центр союза: {matrix_core['center']}  |  Визитка: {matrix_core['visit_card']}  |  "
            f"Таланты: {matrix_core['talents']}  |  Финансы: {matrix_core['finance_line']}  |  Баланс: {matrix_core['balance_point']}"
        )
        pdf.set_font("CustomSans", size=8.8)
        pdf.set_text_color(55, 45, 38)
        pdf.multi_cell(pdf.epw, 5.2, codes_line, align="C")
        pdf.set_y(pdf.get_y() + 3)

    draw_matrix_ornament(pdf)
    pdf.ln(6)

    # Основной текст разбора
    for para in clean_body.split("\n"):
        line = para.strip()
        if not line:
            pdf.ln(3.2)
            continue
        if line.startswith((
            "Все открытые части этого разбора",
            "Готовая именная PDF-книга",
            "Полная именная PDF-книга",
            "А если захочешь посмотреть текущий",
        )):
            continue

        pdf.set_x(pdf.l_margin)
        is_stage_head = any(line.startswith(p) for p in ("ЛИЧНЫЙ РАЗБОР", "РАЗБОР ПАРЫ", "РАЗБОР ТРЕУГОЛЬНИКА", "БИЗНЕС И ДЕЛО", "ТЕНЕВОЙ РАЗБОР", "РЕБЁНОК", "ОТВЕТ НА ТВОЙ ВОПРОС", "УТОЧНЯЮЩИЙ ВОПРОС"))
        is_sub_head = bool(re.match(r"^[1-9]\.\s+[А-ЯЁ]", line))

        if is_stage_head:
            pdf.ln(5)
            pdf.set_fill_color(246, 240, 232)
            pdf.set_font("CustomSans", "B", size=11)
            pdf.set_text_color(75, 45, 30)
            pdf.multi_cell(pdf.epw, 7.2, f"  {line}", fill=True)
            pdf.ln(2.5)
        elif is_sub_head:
            pdf.ln(3)
            pdf.set_font("CustomSans", "B", size=10.3)
            pdf.set_text_color(115, 65, 35)
            pdf.multi_cell(pdf.epw, 6.2, line)
            pdf.ln(1)
        elif line.startswith("Как помочь себе:") or line.startswith("ОТВЕТ ПО РАЗБОРУ:"):
            pdf.ln(2)
            pdf.set_fill_color(242, 247, 243)
            pdf.set_draw_color(165, 195, 175)
            pdf.set_font("CustomSans", "B", size=9.6)
            pdf.set_text_color(45, 85, 60)
            pdf.multi_cell(pdf.epw, 6, f"  ➜ {line}", border="L", fill=True)
            pdf.ln(2)
        else:
            pdf.set_font("CustomSans", size=9.8)
            pdf.set_text_color(38, 38, 42)
            pdf.multi_cell(pdf.epw, 6, line)

    pdf.ln(8)
    draw_matrix_ornament(pdf)
    pdf.ln(4)
    pdf.set_font("CustomSans", "B", size=9)
    pdf.set_text_color(95, 75, 60)
    pdf.set_x(pdf.l_margin)
    pdf.cell(0, 5, "Мастерская осознанного Таро, Нумерологии и ловцов снов  |  vetkasnov.ru", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("CustomSans", size=8.5)
    pdf.set_text_color(120, 115, 110)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        pdf.epw,
        4.8,
        "Разбор сформирован ИИ по авторским схемам мастерской, носит информационно-развлекательный и рекомендательный характер, "
        "не является гарантией событий и не заменяет консультацию врача, психолога, юриста или финансового советника.",
        align="C",
    )
    return bytes(pdf.output())

class MatrixForm(StatesGroup):
    waiting_own_date = State()
    waiting_other_date = State()
    waiting_free_q = State()
    waiting_followup_q = State()
    waiting_pair_p1 = State()
    waiting_pair_p2 = State()
    waiting_trio_p1 = State()
    waiting_trio_p2 = State()
    waiting_trio_p3 = State()
    waiting_biz_date = State()
    waiting_shadow_date = State()
    waiting_child_date = State()
    waiting_custom_name = State()


SAVE_HINT_PARTIAL = (
    "\n\n📄 Готовая именная PDF-книга со всеми 6 пунктами, схемой и ответами на твои вопросы станет доступна сразу после открытия всех 6 этапов."
)

SAVE_HINT = (
    "\n\n📄 Полная именная PDF-книга со всеми открытыми разделами и ответами на твои вопросы уже собрана — скачай её по кнопке ниже."
    "\n\n🌌 А если захочешь посмотреть текущий период или ситуацию через карты Таро — заглядывай в @tarot12domov_bot: "
    "там большой астро-таро разбор сразу по всем 12 сферам жизни с 2 личными вопросами и PDF-книгой."
)


MENU_BUTTONS = {
    "🎁 Код дня (Бесплатно)",
    "🧬 Личный разбор (6 пунктов)",
    "👥 Разбор пары (2 даты)",
    "🔺 Треугольник (1+1+1)",
    "💼 Бизнес и Дело",
    "🌑 Теневой разбор",
    "🧸 Ребёнок / Подросток",
    "✍️ Свой вопрос",
    "💳 Баланс и Профиль",
    "🌌 Наша экосистема",
}

STAGE_NAMES = {
    1: "1. Кто ты, отдых и хобби (+ Квадрат Пифагора)",
    2: "2. Таланты, творчество, хобби, чуйка и руль",
    3: "3. Скрытые привычки, которые забирают силы",
    4: "4. Деньги, дело по душе, отношения и границы",
    5: "5. Стресс в теле, сексуальность и 7 чакр",
    6: "6. Главные задачи жизни, переезд и прогноз на год",
}

PAIR_STAGE_NAMES = {
    1: "1. Ядро союза, ритм и притяжение",
    2: "2. Синергия и «переводчик ссор»",
    3: "3. Проверка на прочность и профилактика",
    4: "4. Деньги, роли, жильё, переезд и границы",
    5: "5. Эмоциональный климат, интим и 7 чакр пары",
    6: "6. Долгосрочный «клей» и вектор союза",
}


def main_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="🎁 Код дня (Бесплатно)"), KeyboardButton(text="🧬 Личный разбор (6 пунктов)")],
            [KeyboardButton(text="👥 Разбор пары (2 даты)"), KeyboardButton(text="🔺 Треугольник (1+1+1)")],
            [KeyboardButton(text="💼 Бизнес и Дело"), KeyboardButton(text="🌑 Теневой разбор")],
            [KeyboardButton(text="🧸 Ребёнок / Подросток"), KeyboardButton(text="✍️ Свой вопрос")],
            [KeyboardButton(text="💳 Баланс и Профиль"), KeyboardButton(text="🌌 Наша экосистема")],
        ],
        resize_keyboard=True,
    )


def buy_keyboard(archive_count: int = 0):
    rows = []
    if archive_count > 0:
        rows.append([InlineKeyboardButton(text=f"📚 Мои разборы в PDF ({archive_count} из 5)", callback_data="my_pdf_archive")])
    rows.extend([
        [InlineKeyboardButton(text="👤 Указать / сменить пол", callback_data="ask_gender"), InlineKeyboardButton(text="✏️ Изменить имя", callback_data="ask_name")],
        [InlineKeyboardButton(text="🔄 Изменить мою дату рождения", callback_data="change_own_date")],
        [InlineKeyboardButton(text="🧬 1 разбор (любой раздел + 2 вопроса) — 150 ⭐", callback_data="mbuy_1")],
        [InlineKeyboardButton(text="✨ Пакет «3 разбора» — 380 ⭐", callback_data="mbuy_3")],
        [InlineKeyboardButton(text="🌟 Пакет «Вся семья / 7 разборов» — 750 ⭐", callback_data="mbuy_7")],
        [InlineKeyboardButton(text="🟣 Пополнить ⭐ через Kupikod (Карта / СБП)", url="https://" + "kupikod." + "com" + "/console/telegram")],
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def ecosystem_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🌌 Большой расклад: 12 домов Таро", url=HOUSES_BOT_URL)],
            [InlineKeyboardButton(text="🔮 Таро и Сны с ИИ (расклады и сны)", url=TARO_BOT_URL)],
            [InlineKeyboardButton(text="🕸 Авторские ловцы снов (мастерская)", url=DREAMCATCHERS_URL)],
        ]
    )


def gender_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👩 Женский", callback_data="set_gender_female"), InlineKeyboardButton(text="👨 Мужской", callback_data="set_gender_male")],
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="set_gender_skip")],
        ]
    )


def cancel_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")]])


def followup_keyboard(left_q: int) -> InlineKeyboardMarkup:
    rows = []
    if left_q > 0:
        rows.append([InlineKeyboardButton(text=f"💬 Уточняющий вопрос ({left_q} из 2)", callback_data="ask_followup")])
    rows.append([InlineKeyboardButton(text="📄 Скачать разбор в PDF", callback_data="download_matrix_pdf")])
    rows.append([InlineKeyboardButton(text="💬 Оставить отзыв о разборе", url=REVIEWS_URL)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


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


def save_active_pair(user_id: int, p1: str, p2: str, mode: str, g1: str, g2: str):
    payload = json.dumps({"p1": p1, "p2": p2, "mode": mode, "g1": g1, "g2": g2}, ensure_ascii=False)
    cursor.execute("UPDATE users SET active_pair_json = ? WHERE user_id = ?", (payload, user_id))
    conn.commit()


def get_active_pair(user_id: int) -> dict | None:
    cursor.execute("SELECT active_pair_json FROM users WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row or not row[0]:
        return None
    try:
        data = json.loads(row[0])
        if data.get("p1") and data.get("p2"):
            return data
    except Exception:
        pass
    return None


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
        first_line = next((ln.strip() for ln in report_text.splitlines() if ln.strip()), "Разбор")
        clean_title = re.sub(r"\s*•.*$", "", first_line).strip()
        archive_report(user_id, clean_title, report_text, is_append=False)
    else:
        cursor.execute(
            "UPDATE users SET last_report = ?, followups_left = ? WHERE user_id = ?",
            (report_text, left, user_id),
        )
        archive_report(user_id, "", report_text, is_append=True)
    conn.commit()


LAST_SPEND_TS: dict[int, float] = {}


def spend_balance(user_id: int) -> bool:
    if user_id in ADMIN_IDS:
        return True
    now_t = datetime.now().timestamp()
    if (now_t - LAST_SPEND_TS.get(user_id, 0.0)) < 5.0:
        return False
    _, _, bal, _, _, _, _ = get_user_row(user_id)
    if bal <= 0:
        return False
    LAST_SPEND_TS[user_id] = now_t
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
        f"🌌 {greet} в нашу единую экосистему разборов и поддержки!\n\n"
        "Ты сейчас в главном аналитическом центре — ИИ-Нумерологе (Матрица и Квадрат Пифагора):\n\n"
        "🎁 Бесплатный старт:\n"
        "• Стартовый портрет (Характер + полный Квадрат Пифагора с ячейками и линиями) и ежедневный «Код дня»\n\n"
        "👤 Для себя и реализации:\n"
        "• 🧬 Личный разбор (6 пунктов) — отдых, хобби, таланты, руль, деньги, темперамент, переезд и прогноз на год\n"
        "• 💼 Бизнес и Дело — идеальный формат работы, упаковка, ниши дохода и денежные утечки\n"
        "• 🌑 Теневой разбор — честный рентген минусовых энергий и план выхода в ресурс\n\n"
        "👨‍👩‍👧‍👦 Для отношений и семьи:\n"
        "• 👥 Разбор пары (2 даты) — Любовь, Дело, Супруги в бизнесе, Друзья и родня\n"
        "• 🔺 Треугольник (1+1+1) — общий поток семьи, друзей или рабочей тройки\n"
        "• 🧸 Ребёнок / Подросток — учёба, кружки без крика, адаптация и границы\n\n"
                "📄 Именная PDF-книга в каждом платном разборе:\n"
        "• В финале любого платного разбора бот автоматически соберёт красивую персональную книгу в PDF со схемой 22 энергий, Квадратом Пифагора и ответами на твои вопросы (последние 5 книг всегда хранятся в твоём профиле).\n\n"
        "✨ Другие проекты нашей экосистемы (кнопка «🌌 Наша экосистема» внизу):\n"
        "• 🌌 Большой расклад: 12 домов (@tarot12domov_bot) — глубокий астро-таро срез по всем сферам жизни с 2 вопросами и PDF-книгой;\n"
        "• 🔮 Таро и Сны с ИИ (@taro_snov_bot) — быстрые расклады на ситуации и толкование снов;\n"
        "• 🕸 Авторские ловцы снов (vetkasnov.ru) — ручная работа для спокойного сна и уюта.\n\n"
        f"{date_line}\n"
        f"💳 Баланс разборов: {bal_label}\n"
        "⚙️ Изменить имя, пол или дату рождения можно в разделе «💳 Баланс и Профиль»."
        "\n\n🤖 Все разборы ИИ собирает строго по авторским методикам, трактовкам и многолетним наработкам мастера нашей мастерской.\n"
        "ℹ️ Материалы носят информационно-развлекательный и рекомендательный характер, не являются прогнозом со 100% гарантией "
        "и не заменяют консультацию врача, психолога, юриста или финансового советника."
    )


@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    parts = (message.text or "").split(maxsplit=1)
    raw_ref = parts[1].strip() if len(parts) > 1 else ""
    clean_ref = re.sub(r"[^a-zA-Z0-9_\-]", "", raw_ref)[:40] or "organic"
    auto_name = clean_tg_name(message.from_user.first_name)
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, username, birth_date, last_daily_date, paid_readings, free_intro_used, custom_name, ref_source) VALUES (?, ?, '', '', 0, 0, ?, ?)",
        (message.from_user.id, message.from_user.username, auto_name, clean_ref),
    )
    conn.commit()

    bdate, _, _, _, _, _, _ = get_user_row(message.from_user.id)
    await message.answer(welcome_text(message.from_user.id), reply_markup=main_keyboard())
    if not bdate:
        sample_kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text="👀 Посмотреть пример стартового разбора", callback_data="show_sample_intro")]]
        )
        await message.answer(
            "✍️ Введи свою дату рождения в формате ДД.ММ.ГГГГ (например, 15.08.1992), чтобы получить бесплатный стартовый разбор 👇\n\n"
            "Или сначала посмотри короткий пример, как выглядит разбор:",
            reply_markup=sample_kb,
        )
        await state.set_state(MatrixForm.waiting_own_date)

@dp.callback_query(F.data == "show_sample_intro")
async def cb_show_sample_intro(callback: types.CallbackQuery):
    await callback.answer()
    await callback.message.answer(
        "👀 ПРИМЕР ФРАГМЕНТА РАЗБОРА (дата: 15.08.1992)\n\n"
        "🧬 Ядро характера и Центр силы (6 — Влюблённые):\n"
        "Ты человек атмосферы, вкуса и тонкой настройки на людей. Ты мгновенно считываешь фальшь и умеешь создавать вокруг себя пространство, куда хочется возвращаться. Главная ловушка этой энергии — хронические сомнения и привычка откладывать решение, пытаясь сделать идеально для всех, кроме себя.\n\n"
        "🎭 Визитная карточка и ресурс (15 — 21 — 6):\n"
        "С первого взгляда ты производишь впечатление человека с сильной харизмой и широким кругозором (15 и 21). Тебе тесно в жёстких рамках и рутине — деньги и драйв приходят там, где есть масштаб, живое общение и свобода выбора. Но стоит запереть себя в скучный график «от звонка до звонка», как энергия уходит в раздражение.\n\n"
        "📐 Квадрат Пифагора (111, 22, 55, 999):\n"
        "• Характер 111 — сильная воля без деспотизма: ты не давишь, но продавить тебя почти невозможно;\n"
        "• Интуиция 55 + Память 999 — цепкий ум, который сам собирает пазл из мелочей и заранее чувствует подвох в сделках и отношениях.\n\n"
        "📄 А в полном платном разборе (6 сфер + 2 личных вопроса) бот собирает всё это в именную PDF-книгу со схемами на 8–10 страниц.\n\n"
        "✍️ Теперь введи свою дату рождения в формате ДД.ММ.ГГГГ — и я бесплатно соберу твой стартовый портрет 👇"
    )


@dp.callback_query(F.data == "m_cancel")
async def cb_cancel(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer("Отменено")
    await state.clear()
    await callback.message.edit_text("👌 Действие отменено. Выбирай раздел в меню внизу 👇")


@dp.callback_query(F.data == "ask_gender")
async def cb_ask_gender(callback: types.CallbackQuery):
    await callback.answer()
    await callback.message.answer("👤 Выбери свой пол, чтобы бот обращался максимально естественно 👇", reply_markup=gender_keyboard())


@dp.callback_query(F.data.startswith("set_gender_"))
async def cb_set_gender(callback: types.CallbackQuery):
    await callback.answer()
    val = callback.data.replace("set_gender_", "")
    uid = callback.from_user.id
    if val in ("female", "male"):
        cursor.execute("UPDATE users SET gender = ? WHERE user_id = ?", (val, uid))
        conn.commit()
        await callback.message.edit_text(
            f"✅ Сохранил пол: {gender_label(val)}. Теперь разборы будут в точном роде!\n"
            "⚙️ Поменять имя, пол или дату в любой момент можно в разделе «💳 Баланс и Профиль»."
        )
    else:
        await callback.message.edit_text("👌 Оставил нейтральное обращение. Изменить пол и имя можно в разделе «💳 Баланс и Профиль».")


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
        is_typo_window = (changes == 1 and (now_ts - last_ts) <= 900)
        if not is_typo_window and changes >= 2 and (now_ts - last_ts) < 7 * 86400:
            days_left = max(1, 7 - (now_ts - last_ts) // 86400)
            await callback.message.answer(
                f"⏳ Основную дату профиля можно менять не чаще 1 раза в 7 дней (следующая смена через {days_left} дн.).\n\n"
                "Отправь ссылку на бота другу — для него первый разбор тоже бесплатный 👇",
                reply_markup=share_bot_keyboard(),
            )
            return
    await callback.message.answer("📅 Введи свою правильную дату рождения в формате ДД.ММ.ГГГГ (например, 15.08.1992) 👇", reply_markup=cancel_keyboard())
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
        await deliver_personal_stage(message, uid, bdate_str, stage=1, is_free_intro=True, refund_on_fail=False)
        cursor.execute("UPDATE users SET free_intro_used = 1 WHERE user_id = ?", (uid,))
        conn.commit()
    else:
        await message.answer(f"✅ Дата рождения обновлена на {bdate_str}!", reply_markup=main_keyboard())
        
def personal_stage_kb(current_stage: int, is_free_intro: bool = False, left_q: int = 0) -> InlineKeyboardMarkup:
    rows = []
    if is_free_intro and current_stage == 1:
        rows.append([InlineKeyboardButton(text="🔓 Открыть остальные 5 пунктов (пункт 2 из 6)", callback_data="unlock_personal_from_2")])
    elif current_stage < 6:
        nxt = current_stage + 1
        rows.append([InlineKeyboardButton(text=f"👉 Открыть пункт {STAGE_NAMES[nxt]}", callback_data=f"mstage_{nxt}")])
    else:
        rows.append([InlineKeyboardButton(text="📅 Разобрать другую дату", callback_data="ask_other_date")])
    if not is_free_intro:
        rows.append([InlineKeyboardButton(text="📋 Выбрать любой из 6 пунктов", callback_data="show_stages_toc")])
        if current_stage == 6:
            rows.append([InlineKeyboardButton(text="📄 Скачать полную книгу в PDF", callback_data="download_matrix_pdf")])
            rows.append([InlineKeyboardButton(text="💬 Оставить отзыв о разборе", url=REVIEWS_URL)])
        if left_q > 0:
            rows.append([InlineKeyboardButton(text=f"💬 Уточняющий вопрос ({left_q} из 2)", callback_data="ask_followup")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def deliver_personal_stage(target_msg: types.Message, uid: int, date_str: str, stage: int, is_free_intro: bool = False, refund_on_fail: bool = False):
    parsed = parse_date_str(date_str)
    if not parsed:
        await target_msg.answer("📅 Сначала введи дату рождения в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())
        return
    bdate, _, _, _, _, gender, cname = get_user_row(uid)
    is_other = bool(bdate and date_str != bdate)
    wait_msg = await target_msg.answer(f"🕯 Готовлю для {date_str}: {STAGE_NAMES[stage]}...")
    try:
        m = calculate_matrix_verified(*parsed)
        raw_text = await generate_personal_stage(m, stage, gender=gender, name=cname, force_neutral=is_other)
        header = f"🧬 ЛИЧНЫЙ РАЗБОР ({date_str}) • {STAGE_NAMES[stage].upper()} ({stage} из 6)\n\n"
        hint_txt = "" if is_free_intro else (SAVE_HINT if stage == 6 else SAVE_HINT_PARTIAL)
        clean_body = header + raw_text + hint_txt
        if is_free_intro and stage == 1:
            save_followup_state(uid, clean_body, 2, update_ts=True)
            left_q = 0
            footer = "\n\n👇 Хочешь открыть остальные 5 пунктов (творчество и хобби, стиль за рулём, привычки, деньги и границы, 7 чакр и темперамент, переезд и прогноз)? Нажми кнопку ниже:"
        else:
            if stage == 1:
                save_followup_state(uid, clean_body, 2, update_ts=True)
            else:
                prev_rep, cur_left = get_followup_state(uid)
                if prev_rep:
                    save_followup_state(uid, f"{prev_rep}\n\n{clean_body}", cur_left, update_ts=False)
            _, left_q = get_followup_state(uid)
            footer = (
                f"\n\n👇 Нажми кнопку ниже, чтобы открыть пункт «{STAGE_NAMES[stage + 1]}» (доплачивать не нужно):"
                if stage < 6 else "\n\n✅ Все 6 пунктов Личного разбора завершены!"
            )
        chunks = split_chunks(clean_body + footer, limit=3850)
        kb = personal_stage_kb(stage, is_free_intro=is_free_intro, left_q=left_q)
        for attempt in range(2):
            try:
                await wait_msg.edit_text(chunks[0], reply_markup=kb if len(chunks) == 1 else None)
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 0.5)
        for idx, ch in enumerate(chunks[1:], 1):
            await asyncio.sleep(0.35)
            for attempt in range(2):
                try:
                    await target_msg.answer(ch, reply_markup=kb if idx == len(chunks) - 1 else None)
                    break
                except TelegramRetryAfter as e:
                    await asyncio.sleep(e.retry_after + 0.5)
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
    rows.append([InlineKeyboardButton(text="📄 Скачать PDF по открытым пунктам", callback_data="download_matrix_pdf")])
    await callback.message.answer(f"📋 Оглавление разбора ({target_date}) 👇", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data == "unlock_personal_full")
async def cb_unlock_personal_full(callback: types.CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    bdate, _, _, _, _, _, _ = get_user_row(uid)
    if not parse_date_str(bdate):
        return
    if not spend_balance(uid):
        await callback.message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    cursor.execute("UPDATE users SET active_matrix_date = ? WHERE user_id = ?", (bdate, uid))
    conn.commit()
    await deliver_personal_stage(callback.message, uid, bdate, stage=1, is_free_intro=False, refund_on_fail=True)

@dp.callback_query(F.data == "unlock_personal_from_2")
async def cb_unlock_personal_from_2(callback: types.CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    bdate, _, _, _, _, _, _ = get_user_row(uid)
    if not parse_date_str(bdate):
        return
    if not spend_balance(uid):
        await callback.message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    cursor.execute("UPDATE users SET active_matrix_date = ? WHERE user_id = ?", (bdate, uid))
    conn.commit()
    await deliver_personal_stage(callback.message, uid, bdate, stage=2, is_free_intro=False, refund_on_fail=True)

@dp.message(F.text == "🧬 Личный разбор (6 пунктов)")
async def menu_personal(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, _, bal, _, active_date, _, _ = get_user_row(uid)
    if not parse_date_str(bdate):
        await message.answer("📅 Сначала напиши свою дату рождения в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())
        await state.set_state(MatrixForm.waiting_own_date)
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else f"1 разбор (баланс: {bal})"
    rows = []
    _, left_q_chk = get_followup_state(uid)
    if parse_date_str(active_date) and left_q_chk > 0 and "1. Кто ты, отдых и хобби" not in get_followup_state(uid)[0]:
        rows.append([InlineKeyboardButton(text=f"▶️ Продолжить активный разбор ({active_date}) — бесплатно", callback_data="show_stages_toc")])
    rows.append([InlineKeyboardButton(text=f"✅ Мой разбор ({bdate}) - {cost_tag}", callback_data="unlock_personal_full")])
    rows.append([InlineKeyboardButton(text=f"🗓 Разобрать другого человека - {cost_tag}", callback_data="ask_other_date")])
    rows.append([InlineKeyboardButton(text="✏️ Ошибка в дате? Изменить мою дату", callback_data="change_own_date")])
    rows.append([InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")])
    await message.answer(
        f"🧬 ЛИЧНЫЙ РАЗБОР (6 ПУНКТОВ + КВАДРАТ ПИФАГОРА + PDF-КНИГА)\n\n"
        "Внутри: отдых и хобби, таланты и стиль за рулём, скрытые привычки, дело по душе и границы, 7 чакр и темперамент, переезд и прогноз на год + 2 уточняющих вопроса и готовая именная PDF-книга.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )



ACTIVE_PERSONAL_STEPS: set[tuple[int, int]] = set()


@dp.callback_query(F.data.startswith("mstage_"))
async def cb_next_stage(callback: types.CallbackQuery):
    uid = callback.from_user.id
    stage = int(callback.data.split("_")[1])
    lock_key = (uid, stage)
    if lock_key in ACTIVE_PERSONAL_STEPS:
        await callback.answer("Этот пункт уже собирается, подожди пару секунд...")
        return
    await callback.answer()
    bdate, _, _, _, active_date, _, _ = get_user_row(uid)
    target_date = active_date or bdate
    if parse_date_str(target_date):
        ACTIVE_PERSONAL_STEPS.add(lock_key)
        try:
            await deliver_personal_stage(callback.message, uid, target_date, stage=stage, is_free_intro=False, refund_on_fail=False)
        finally:
            ACTIVE_PERSONAL_STEPS.discard(lock_key)



@dp.callback_query(F.data == "ask_other_date")
async def cb_ask_other_date(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    uid = callback.from_user.id
    _, _, bal, _, _, _, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await callback.message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    await state.set_state(MatrixForm.waiting_other_date)
    await callback.message.answer("📅 Введи дату рождения человека в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_other_date, ~F.text.in_(MENU_BUTTONS))
async def process_other_date(message: types.Message, state: FSMContext):
    parsed = parse_date_str(message.text or "")
    if not parsed:
        await message.answer("❌ Не распознал дату. Введи в формате ДД.ММ.ГГГГ 👇", reply_markup=cancel_keyboard())
        return
    other_str = f"{parsed[0]:02d}.{parsed[1]:02d}.{parsed[2]}"
    await state.update_data(confirm_other_date=other_str)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Всё верно ({other_str}), запускаем", callback_data="go_other_date")],
            [InlineKeyboardButton(text="✏️ Изменить дату", callback_data="ask_other_date")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(f"🔍 Проверь дату перед списанием разбора: {other_str}\nВсё верно? 👇", reply_markup=kb)


@dp.callback_query(F.data == "go_other_date")
async def cb_go_other_date(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    other_str = data.get("confirm_other_date", "")
    if not parse_date_str(other_str):
        return
    uid = callback.from_user.id
    if not spend_balance(uid):
        await state.clear()
        await callback.message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    await state.clear()
    cursor.execute("UPDATE users SET active_matrix_date = ? WHERE user_id = ?", (other_str, uid))
    conn.commit()
    await deliver_personal_stage(callback.message, uid, other_str, stage=1, is_free_intro=False, refund_on_fail=True)


@dp.message(F.text == "👥 Разбор пары (2 даты)")
async def menu_pair(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    _, _, bal, _, _, _, _ = get_user_row(uid)
    active_p = get_active_pair(uid)
    if uid not in ADMIN_IDS and bal <= 0 and not active_p:
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else f"1 разбор (баланс: {bal})"
    rows = []
    if active_p:
        rows.append([InlineKeyboardButton(text=f"▶️ Продолжить активный разбор ({active_p['p1']} + {active_p['p2']}) — бесплатно", callback_data="show_pair_toc")])
    rows.append([InlineKeyboardButton(text="❤️ Супруги / любовники", callback_data="pmode_love")])
    rows.append([InlineKeyboardButton(text="🤝 Друзья / родственники", callback_data="pmode_friends")])
    rows.append([InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")])
    await message.answer(
        f"👥 РАЗБОР ПАРЫ (6 ЭТАПОВ + 2 ВОПРОСА + PDF-КНИГА • {cost_tag})\n\n"
        "Разбираем каждого отдельно и переплетение в общей карте пары (плюсы, минусы, быт, деньги и личное) + именная PDF-книга со схемой союза в конце. Выбери связку 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(F.data.startswith("pmode_"))
async def cb_pair_mode(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    mode = callback.data.replace("pmode_", "")
    bdate, _, _, _, _, _, _ = get_user_row(callback.from_user.id)
    await state.update_data(pair_mode=mode)
    if parse_date_str(bdate):
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=f"👤 Моя дата ({bdate}) + второй человек", callback_data="pair_use_own")],
                [InlineKeyboardButton(text="📅 Ввести две другие даты", callback_data="pair_two_custom")],
                [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
            ]
        )
        await callback.message.answer("Чьи даты берём для разбора пары? 👇", reply_markup=kb)
    else:
        await state.set_state(MatrixForm.waiting_pair_p1)
        await callback.message.answer("📅 Введи дату рождения Человека 1 (ДД.ММ.ГГГГ) 👇", reply_markup=cancel_keyboard())


@dp.callback_query(F.data == "pair_use_own")
async def cb_pair_use_own(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    bdate, _, _, _, _, gender, _ = get_user_row(callback.from_user.id)
    await state.update_data(p1_date=bdate)
    if gender in ("female", "male"):
        await state.update_data(g1=gender)
        await state.set_state(MatrixForm.waiting_pair_p2)
        await callback.message.answer(
            f"✅ Для Человека 1 ({bdate}) взял твой пол из профиля ({gender_label(gender)}).\n"
            "📅 Теперь введи дату рождения Человека 2 (ДД.ММ.ГГГГ) 👇",
            reply_markup=cancel_keyboard(),
        )
        return
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👩 Женщина", callback_data="pg1_female"), InlineKeyboardButton(text="👨 Мужчина", callback_data="pg1_male")],
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="pg1_skip")],
        ]
    )
    await callback.message.answer(f"👤 Укажи пол для Человека 1 ({bdate}) 👇", reply_markup=kb)


@dp.callback_query(F.data == "pair_two_custom")
async def cb_pair_two_custom(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(MatrixForm.waiting_pair_p1)
    await callback.message.answer("📅 Введи дату рождения Человека 1 (ДД.ММ.ГГГГ) 👇", reply_markup=cancel_keyboard())

@dp.message(MatrixForm.waiting_pair_p1, ~F.text.in_(MENU_BUTTONS))
async def process_pair_p1(message: types.Message, state: FSMContext):
    parsed = parse_date_str(message.text or "")
    if not parsed:
        await message.answer("❌ Введи дату в формате ДД.ММ.ГГГГ:", reply_markup=cancel_keyboard())
        return
    d1_str = f"{parsed[0]:02d}.{parsed[1]:02d}.{parsed[2]}"
    await state.update_data(p1_date=d1_str)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👩 Женщина", callback_data="pg1_female"), InlineKeyboardButton(text="👨 Мужчина", callback_data="pg1_male")],
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="pg1_skip")],
        ]
    )
    await message.answer(f"👤 Укажи пол для Человека 1 ({d1_str}) 👇", reply_markup=kb)

@dp.callback_query(F.data.startswith("pg1_"))
async def cb_pair_g1(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    g1 = callback.data.replace("pg1_", "")
    await state.update_data(g1="" if g1 == "skip" else g1)
    await state.set_state(MatrixForm.waiting_pair_p2)
    await callback.message.answer("📅 Теперь введи дату рождения Человека 2 (ДД.ММ.ГГГГ) 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_pair_p2, ~F.text.in_(MENU_BUTTONS))
async def process_pair_p2(message: types.Message, state: FSMContext):
    parsed2 = parse_date_str(message.text or "")
    if not parsed2:
        await message.answer("❌ Введи дату в формате ДД.ММ.ГГГГ:", reply_markup=cancel_keyboard())
        return
    p2_str = f"{parsed2[0]:02d}.{parsed2[1]:02d}.{parsed2[2]}"
    await state.update_data(p2_date=p2_str)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👩 Женщина", callback_data="pg2_female"), InlineKeyboardButton(text="👨 Мужчина", callback_data="pg2_male")],
            [InlineKeyboardButton(text="⏭ Пропустить", callback_data="pg2_skip")],
        ]
    )
    await message.answer(f"👤 Укажи пол для Человека 2 ({p2_str}) 👇", reply_markup=kb)


@dp.callback_query(F.data.startswith("pg2_"))
async def cb_pair_g2(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    g2_raw = callback.data.replace("pg2_", "")
    g2 = "" if g2_raw == "skip" else g2_raw
    await state.update_data(g2=g2)
    data = await state.get_data()
    p1_str, p2_str = data.get("p1_date", ""), data.get("p2_date", "")
    g1 = data.get("g1", "")
    mode = data.get("pair_mode", "love")

    if mode in ("love", "couple_biz") and g1 in ("female", "male") and g1 == g2:
        await state.clear()
        await callback.message.edit_text(ILLEGAL_REPLY)
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Всё верно, запускаем разбор", callback_data="go_pair_run")],
            [InlineKeyboardButton(text="✏️ Ввести даты заново", callback_data="pair_two_custom")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await callback.message.answer(
        f"🔍 Проверь данные пары перед списанием разбора:\n"
        f"• Человек 1: {p1_str} ({gender_label(g1)})\n"
        f"• Человек 2: {p2_str} ({gender_label(g2)})\n\n"
        "Всё верно? 👇",
        reply_markup=kb,
    )


@dp.callback_query(F.data == "go_pair_run")
async def cb_go_pair_run(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    p1_str, p2_str = data.get("p1_date", ""), data.get("p2_date", "")
    if not parse_date_str(p1_str) or not parse_date_str(p2_str):
        return
    uid = callback.from_user.id
    if not spend_balance(uid):
        await state.clear()
        await callback.message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    mode = data.get("pair_mode", "love")
    g1, g2 = data.get("g1", ""), data.get("g2", "")
    await state.clear()
    save_active_pair(uid, p1_str, p2_str, mode, g1, g2)
    await deliver_pair_stage(callback.message, uid, p1_str, p2_str, mode, stage=1, g1=g1, g2=g2, refund_on_fail=True)
async def deliver_pair_stage(target_msg: types.Message, uid: int, p1_str: str, p2_str: str, mode: str, stage: int, g1: str = "", g2: str = "", refund_on_fail: bool = False):
    parsed1, parsed2 = parse_date_str(p1_str), parse_date_str(p2_str)
    if not parsed1 or not parsed2:
        return
    wait_msg = await target_msg.answer(f"👥 Готовлю для пары {p1_str} + {p2_str}: {PAIR_STAGE_NAMES[stage]}...")
    try:
        pdata = calculate_pair_matrix(parsed1, parsed2)
        raw_text = await generate_pair_stage(pdata, mode, stage, g1=g1, g2=g2)
        header = f"👥 РАЗБОР ПАРЫ ({p1_str} + {p2_str}) • {PAIR_STAGE_NAMES[stage].upper()} ({stage}/6)\n\n"
        hint_txt = SAVE_HINT if stage == 6 else SAVE_HINT_PARTIAL
        clean_body = header + raw_text + hint_txt
        if stage == 1:
            save_followup_state(uid, clean_body, 2, update_ts=True)
        else:
            prev_rep, cur_left = get_followup_state(uid)
            if prev_rep:
                save_followup_state(uid, f"{prev_rep}\n\n{clean_body}", cur_left, update_ts=False)
        _, left_q = get_followup_state(uid)
        rows = []
        if stage < 6:
            rows.append([InlineKeyboardButton(text=f"👉 Этап {PAIR_STAGE_NAMES[stage + 1]}", callback_data=f"pstage_{stage + 1}")])
        rows.append([InlineKeyboardButton(text="📋 Выбрать любой из 6 этапов пары", callback_data="show_pair_toc")])
        if stage == 6:
            rows.append([InlineKeyboardButton(text="📄 Скачать полную книгу в PDF", callback_data="download_matrix_pdf")])
            rows.append([InlineKeyboardButton(text="💬 Оставить отзыв о разборе", url=REVIEWS_URL)])
        if left_q > 0:
            rows.append([InlineKeyboardButton(text=f"💬 Уточняющий вопрос ({left_q} из 2)", callback_data="ask_followup")])
        footer = (
            f"\n\n👇 Нажми кнопку ниже, чтобы открыть «{PAIR_STAGE_NAMES[stage + 1]}» (доплачивать не нужно):"
            if stage < 6 else "\n\n✅ Все 6 этапов разбора пары завершены!"
        )
        chunks = split_chunks(clean_body + footer, limit=3850)
        kb = InlineKeyboardMarkup(inline_keyboard=rows)
        await wait_msg.edit_text(chunks[0], reply_markup=kb if len(chunks) == 1 else None)
        for idx, ch in enumerate(chunks[1:], 1):
            await target_msg.answer(ch, reply_markup=kb if idx == len(chunks) - 1 else None)
    except Exception as e:
        if refund_on_fail:
            refund_balance(uid)
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), разбор возвращён на баланс.")


@dp.callback_query(F.data == "show_pair_toc")
async def cb_show_pair_toc(callback: types.CallbackQuery):
    await callback.answer()
    ap = get_active_pair(callback.from_user.id)
    if not ap:
        await callback.message.answer("⏳ Активный разбор пары не найден. Нажми «👥 Разбор пары (2 даты)» в меню 👇")
        return
    rows = [[InlineKeyboardButton(text=f"📖 {PAIR_STAGE_NAMES[i]}", callback_data=f"pstage_{i}")] for i in range(1, 7)]
    rows.append([InlineKeyboardButton(text="📄 Скачать PDF по открытым этапам", callback_data="download_matrix_pdf")])
    await callback.message.answer(f"📋 Этапы оплаченного разбора пары ({ap['p1']} + {ap['p2']}) 👇", reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@dp.callback_query(F.data.startswith("pstage_"))
async def cb_pair_next_stage(callback: types.CallbackQuery):
    await callback.answer()
    stage = int(callback.data.split("_")[1])
    uid = callback.from_user.id
    ap = get_active_pair(uid)
    if not ap:
        await callback.message.answer("⏳ Активный разбор пары не найден. Нажми «👥 Разбор пары (2 даты)» в меню 👇")
        return
    await deliver_pair_stage(
        callback.message, uid, ap["p1"], ap["p2"],
        ap.get("mode", "love"), stage=stage, g1=ap.get("g1", ""), g2=ap.get("g2", ""), refund_on_fail=False
    )


@dp.message(F.text == "🔺 Треугольник (1+1+1)")
async def menu_trio(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    _, _, bal, _, _, _, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else f"1 разбор (баланс: {bal})"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="👨‍👩‍👧 Семья / родня («между двух огней»)", callback_data="trio_family")],
            [InlineKeyboardButton(text="🤝 Друзья / рабочий коллектив", callback_data="trio_friends")],
            [InlineKeyboardButton(text="💼 Бизнес-команда / трое партнёров", callback_data="trio_biz3")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(
        f"🔺 ТРЕУГОЛЬНИК (ЕДИНЫЙ ПОТОК 1 + 1 + 1 • {cost_tag})\n\n"
        "Подробный разбор ролей каждого в тройке, синергии, скрытых коалиций, денег и «Точки стопа» (+ 2 уточняющих вопроса). Выбери сценарий 👇",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("trio_"))
async def cb_trio_start(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    sc = callback.data.replace("trio_", "")
    await state.update_data(trio_sc=sc)
    await state.set_state(MatrixForm.waiting_trio_p1)
    await callback.message.answer("📅 Введи дату рождения Человека 1 (ДД.ММ.ГГГГ) 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_trio_p1, ~F.text.in_(MENU_BUTTONS))
async def process_trio_p1(message: types.Message, state: FSMContext):
    p = parse_date_str(message.text or "")
    if not p:
        await message.answer("❌ Введи дату в формате ДД.ММ.ГГГГ:", reply_markup=cancel_keyboard())
        return
    await state.update_data(t1=f"{p[0]:02d}.{p[1]:02d}.{p[2]}")
    await state.set_state(MatrixForm.waiting_trio_p2)
    await message.answer("📅 Теперь введи дату Человека 2 (ДД.ММ.ГГГГ) 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_trio_p2, ~F.text.in_(MENU_BUTTONS))
async def process_trio_p2(message: types.Message, state: FSMContext):
    p = parse_date_str(message.text or "")
    if not p:
        await message.answer("❌ Введи дату в формате ДД.ММ.ГГГГ:", reply_markup=cancel_keyboard())
        return
    await state.update_data(t2=f"{p[0]:02d}.{p[1]:02d}.{p[2]}")
    await state.set_state(MatrixForm.waiting_trio_p3)
    await message.answer("📅 И введи дату Человека 3 (ДД.ММ.ГГГГ) 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_trio_p3, ~F.text.in_(MENU_BUTTONS))
async def process_trio_p3(message: types.Message, state: FSMContext):
    p3 = parse_date_str(message.text or "")
    if not p3:
        await message.answer("❌ Введи дату в формате ДД.ММ.ГГГГ:", reply_markup=cancel_keyboard())
        return
    t3_str = f"{p3[0]:02d}.{p3[1]:02d}.{p3[2]}"
    await state.update_data(t3=t3_str)
    data = await state.get_data()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Всё верно, запускаем разбор", callback_data="go_trio_run")],
            [InlineKeyboardButton(text="✏️ Ввести даты заново", callback_data=f"trio_{data.get('trio_sc', 'family')}")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(
        f"🔍 Проверь три даты перед списанием разбора:\n"
        f"• Человек 1: {data.get('t1', '')}\n"
        f"• Человек 2: {data.get('t2', '')}\n"
        f"• Человек 3: {t3_str}\n\n"
        "Всё верно? 👇",
        reply_markup=kb,
    )


@dp.callback_query(F.data == "go_trio_run")
async def cb_go_trio_run(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    t1_str, t2_str, t3_str = data.get("t1", ""), data.get("t2", ""), data.get("t3", "")
    p1, p2, p3 = parse_date_str(t1_str), parse_date_str(t2_str), parse_date_str(t3_str)
    if not p1 or not p2 or not p3:
        return
    uid = callback.from_user.id
    if not spend_balance(uid):
        await state.clear()
        await callback.message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    sc = data.get("trio_sc", "family")
    await state.clear()
    wait_msg = await callback.message.answer(f"🔺 Считаю общий поток тройки {t1_str} + {t2_str} + {t3_str}...")
    try:
        tdata = calculate_trio_matrix(p1, p2, p3)
        ans = await generate_trio_report(tdata, sc)
        full_rep = f"🔺 РАЗБОР ТРЕУГОЛЬНИКА ({t1_str} + {t2_str} + {t3_str})\n\n{ans}"
        save_followup_state(uid, full_rep, 2, update_ts=True)
        hint = "\n\n💡 Доступны 2 уточняющих вопроса в течение 3 дней — кнопка под сообщением."
        chunks = split_chunks(full_rep + hint, limit=3850)
        kb = followup_keyboard(2)
        await wait_msg.edit_text(chunks[0], reply_markup=kb if len(chunks) == 1 else None)
        for idx, ch in enumerate(chunks[1:], 1):
            await callback.message.answer(ch, reply_markup=kb if idx == len(chunks) - 1 else None)
    except Exception as e:
        refund_balance(uid)
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), разбор возвращён на баланс.")
@dp.message(F.text == "💼 Бизнес и Дело")
async def menu_biz(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, _, bal, _, _, _, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else f"1 разбор (баланс: {bal})"
    rows = []
    if parse_date_str(bdate):
        rows.append([InlineKeyboardButton(text=f"💼 Мой разбор ({bdate}) — {cost_tag}", callback_data="biz_own")])
    rows.append([InlineKeyboardButton(text=f"📅 Для другой даты — {cost_tag}", callback_data="biz_other")])
    rows.append([InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")])
    await message.answer(
        "💼 БИЗНЕС И ДЕЛО (ФРИЛАНС, РЕМЕСЛО, НАЙМ И СВОЁ ДЕЛО)\n\n"
        "Подробный разбор идеального формата работы, козырей и упаковки, точек утечки денег, ниш дохода и деловых границ (+ 2 уточняющих вопроса) 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(F.data == "biz_own")
async def cb_biz_own(callback: types.CallbackQuery):
    await callback.answer()
    bdate, _, _, _, _, _, _ = get_user_row(callback.from_user.id)
    if parse_date_str(bdate):
        await run_biz(callback.message, callback.from_user.id, bdate)


@dp.callback_query(F.data == "biz_other")
async def cb_biz_other(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(MatrixForm.waiting_biz_date)
    await callback.message.answer("📅 Введи дату рождения для делового разбора (ДД.ММ.ГГГГ) 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_biz_date, ~F.text.in_(MENU_BUTTONS))
async def process_biz_date(message: types.Message, state: FSMContext):
    p = parse_date_str(message.text or "")
    if not p:
        await message.answer("❌ Введи дату в формате ДД.ММ.ГГГГ:", reply_markup=cancel_keyboard())
        return
    d_str = f"{p[0]:02d}.{p[1]:02d}.{p[2]}"
    await state.update_data(biz_confirm_date=d_str)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Всё верно ({d_str}), запускаем", callback_data="go_biz_other")],
            [InlineKeyboardButton(text="✏️ Изменить дату", callback_data="biz_other")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(f"🔍 Проверь дату перед списанием разбора: {d_str}\nВсё верно? 👇", reply_markup=kb)


@dp.callback_query(F.data == "go_biz_other")
async def cb_go_biz_other(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    d_str = data.get("biz_confirm_date", "")
    await state.clear()
    if parse_date_str(d_str):
        await run_biz(callback.message, callback.from_user.id, d_str)


async def run_biz(target_msg: types.Message, uid: int, date_str: str):
    p = parse_date_str(date_str)
    if not p:
        return
    if not spend_balance(uid):
        await target_msg.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    bdate, _, _, _, _, gender, cname = get_user_row(uid)
    is_own = (date_str == bdate)
    wait_msg = await target_msg.answer(f"💼 Готовлю деловой разбор для {date_str}...")
    try:
        m = calculate_matrix_verified(*p)
        ans = await generate_biz_report(m, gender=gender, name=cname, is_own=is_own)
        full_rep = f"💼 БИЗНЕС И ДЕЛО ({date_str})\n\n{ans}"
        save_followup_state(uid, full_rep, 2, update_ts=True)
        hint = "\n\n💡 Доступны 2 уточняющих вопроса в течение 3 дней — кнопка под сообщением."
        chunks = split_chunks(full_rep + hint, limit=3850)
        kb = followup_keyboard(2)
        await wait_msg.edit_text(chunks[0], reply_markup=kb if len(chunks) == 1 else None)
        for idx, ch in enumerate(chunks[1:], 1):
            await target_msg.answer(ch, reply_markup=kb if idx == len(chunks) - 1 else None)
    except Exception as e:
        refund_balance(uid)
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), разбор возвращён на баланс.")


@dp.message(F.text == "🌑 Теневой разбор")
async def menu_shadow(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, _, bal, _, _, _, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else f"1 разбор (баланс: {bal})"
    rows = []
    if parse_date_str(bdate):
        rows.append([InlineKeyboardButton(text=f"🌑 Мой теневой разбор ({bdate}) — {cost_tag}", callback_data="sh_own")])
    rows.append([InlineKeyboardButton(text=f"📅 Для другой даты — {cost_tag}", callback_data="sh_other")])
    rows.append([InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")])
    await message.answer(
        "🌑 ТЕНЕВОЙ РАЗБОР (МИНУС ОТДЕЛЬНЫХ ЭНЕРГИЙ)\n\n"
        "Жёстко-конкретный разбор без воды и слащавости: где мы реально косячим, сливаем деньги, давим близких или уходим в позицию жертвы — и как вытащить себя в плюс (+ 2 вопроса) 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(F.data == "sh_own")
async def cb_sh_own(callback: types.CallbackQuery):
    await callback.answer()
    bdate, _, _, _, _, _, _ = get_user_row(callback.from_user.id)
    if parse_date_str(bdate):
        await run_shadow(callback.message, callback.from_user.id, bdate)


@dp.callback_query(F.data == "sh_other")
async def cb_sh_other(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(MatrixForm.waiting_shadow_date)
    await callback.message.answer("📅 Введи дату рождения (ДД.ММ.ГГГГ) 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_shadow_date, ~F.text.in_(MENU_BUTTONS))
async def process_shadow_date(message: types.Message, state: FSMContext):
    p = parse_date_str(message.text or "")
    if not p:
        await message.answer("❌ Введи дату в формате ДД.ММ.ГГГГ:", reply_markup=cancel_keyboard())
        return
    d_str = f"{p[0]:02d}.{p[1]:02d}.{p[2]}"
    await state.update_data(sh_confirm_date=d_str)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Всё верно ({d_str}), запускаем", callback_data="go_sh_other")],
            [InlineKeyboardButton(text="✏️ Изменить дату", callback_data="sh_other")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(f"🔍 Проверь дату перед списанием разбора: {d_str}\nВсё верно? 👇", reply_markup=kb)


@dp.callback_query(F.data == "go_sh_other")
async def cb_go_sh_other(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    d_str = data.get("sh_confirm_date", "")
    await state.clear()
    if parse_date_str(d_str):
        await run_shadow(callback.message, callback.from_user.id, d_str)


async def run_shadow(target_msg: types.Message, uid: int, date_str: str):
    p = parse_date_str(date_str)
    if not p:
        return
    if not spend_balance(uid):
        await target_msg.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    bdate, _, _, _, _, gender, cname = get_user_row(uid)
    is_own = (date_str == bdate)
    wait_msg = await target_msg.answer(f"🌑 Готовлю теневой разбор по отдельным энергиям для {date_str}...")
    try:
        m = calculate_matrix_verified(*p)
        ans = await generate_shadow_report(m, gender=gender, name=cname, is_own=is_own)
        full_rep = f"🌑 ТЕНЕВОЙ РАЗБОР ({date_str})\n\n{ans}"
        save_followup_state(uid, full_rep, 2, update_ts=True)
        hint = "\n\n💡 Доступны 2 уточняющих вопроса в течение 3 дней — кнопка под сообщением."
        chunks = split_chunks(full_rep + hint, limit=3850)
        kb = followup_keyboard(2)
        await wait_msg.edit_text(chunks[0], reply_markup=kb if len(chunks) == 1 else None)
        for idx, ch in enumerate(chunks[1:], 1):
            await target_msg.answer(ch, reply_markup=kb if idx == len(chunks) - 1 else None)
    except Exception as e:
        refund_balance(uid)
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), разбор возвращён на баланс.")


@dp.message(F.text == "🧸 Ребёнок / Подросток")
async def menu_child(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    _, _, bal, _, _, _, _ = get_user_row(uid)
    if uid not in ADMIN_IDS and bal <= 0:
        await message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    cost_tag = "Безлимит" if uid in ADMIN_IDS else f"1 разбор (баланс: {bal})"
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"👨‍👩‍👧 Для родителей — {cost_tag}", callback_data="child_parent")],
            [InlineKeyboardButton(text=f"🧑 Для подростка — {cost_tag}", callback_data="child_self")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(
        "🧸 МАТРИЦА РЕБЁНКА И ПОДРОСТКА\n\n"
        "Подробный, бережный разбор без взрослого хардкора: характер, учёба и кружки без крика, запас энергии, переезд/смена школы и защита границ (+ 2 вопроса). Выбери формат 👇",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("child_"))
async def cb_child_aud(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    aud = callback.data.replace("child_", "")
    await state.update_data(child_aud=aud)
    await state.set_state(MatrixForm.waiting_child_date)
    await callback.message.answer("📅 Введи дату рождения ребёнка или подростка (ДД.ММ.ГГГГ) 👇", reply_markup=cancel_keyboard())


@dp.message(MatrixForm.waiting_child_date, ~F.text.in_(MENU_BUTTONS))
async def process_child_date(message: types.Message, state: FSMContext):
    p = parse_date_str(message.text or "")
    if not p:
        await message.answer("❌ Введи дату в формате ДД.ММ.ГГГГ:", reply_markup=cancel_keyboard())
        return
    c_str = f"{p[0]:02d}.{p[1]:02d}.{p[2]}"
    await state.update_data(child_confirm_date=c_str)
    data = await state.get_data()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=f"✅ Всё верно ({c_str}), запускаем", callback_data="go_child_run")],
            [InlineKeyboardButton(text="✏️ Изменить дату", callback_data=f"child_{data.get('child_aud', 'parent')}")],
            [InlineKeyboardButton(text="❌ Отмена / В меню", callback_data="m_cancel")],
        ]
    )
    await message.answer(f"🔍 Проверь дату перед списанием разбора: {c_str}\nВсё верно? 👇", reply_markup=kb)


@dp.callback_query(F.data == "go_child_run")
async def cb_go_child_run(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    data = await state.get_data()
    c_str = data.get("child_confirm_date", "")
    p = parse_date_str(c_str)
    if not p:
        return
    uid = callback.from_user.id
    if not spend_balance(uid):
        await state.clear()
        await callback.message.answer("🌙 На балансе 0 разборов. Выбери пакет ниже 👇", reply_markup=buy_keyboard())
        return
    aud = data.get("child_aud", "parent")
    await state.clear()
    wait_msg = await callback.message.answer(f"🧸 Готовлю бережный разбор для {c_str}...")
    try:
        m = calculate_matrix_verified(*p)
        ans = await generate_child_report(m, aud)
        full_rep = f"🧸 РЕБЁНОК / ПОДРОСТОК ({c_str})\n\n{ans}"
        save_followup_state(uid, full_rep, 2, update_ts=True)
        hint = "\n\n💡 Доступны 2 уточняющих вопроса в течение 3 дней — кнопка под сообщением."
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
        cost_tag = "Безлимит" if uid in ADMIN_IDS else f"1 разбор (баланс: {bal})"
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
    guard_msg = check_safety_guard(q_txt)
    if guard_msg:
        await state.clear()
        await message.answer(guard_msg, reply_markup=main_keyboard())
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
        today_str = datetime.now().strftime("%d.%m.%Y")
        data_txt = (
            f"Сегодняшняя дата: {today_str}. Дата рождения: {m['date']} (возраст {m['age']} л.) | Центр: {m['center']} | Визитка: {m['visit_card']} | Таланты: {m['talents']} | "
            f"Урок: {m['base_lesson']} | Барьер: {m['material_barrier']} | Финансы: {m['finance_line']} | Отношения: {m['relations_line']} | Внешний круг: {m['outer']['cur_val']}"
        )
        sys_p = build_system_prompt(gender=gender, name=cname, force_neutral=False, has_minor=m["is_minor"])
        ans = await call_gemini(
            sys_p,
            f"Ответь конкретно, живо и бережно (до 1900 символов) на вопрос: {q_txt[:600]}.\n"
            "ПРАВИЛО ВРЕМЕНИ: строго соблюдай время вопроса — о прошлом пиши в прошедшем времени, о текущей точке — в настоящем, о планах и перспективах — строго в БУДУЩЕМ времени.\n\n"
            f"Проверенные цифры:\n{data_txt}",
            temp=0.68,
        )
        full_rep = f"✍️ ОТВЕТ НА ТВОЙ ВОПРОС ({m['date']})\n\n{ans}"
        if m["is_minor"] or any(w in q_txt.lower() for w in ("трав", "буллинг", "газлайт", "агресс", "суицид", "жить не хочу", "депресс")):
            full_rep += UNIVERSAL_HELP_NOTE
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
    await callback.message.answer(f"💬 Напиши уточняющий вопрос строго по теме этого разбора (осталось {left} из 2) 👇", reply_markup=cancel_keyboard())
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
    guard_msg = check_safety_guard(q_txt)
    if guard_msg:
        await state.clear()
        await message.answer(guard_msg, reply_markup=main_keyboard())
        return
    if re.search(r"\b\d{1,2}[./\-]\d{1,2}[./\-]\d{4}\b", q_txt):
        await message.answer("⚠️ Уточняющие вопросы работают только по текущему разбору. Для другой даты выбери нужный раздел в меню 👇", reply_markup=cancel_keyboard())
        return
    _, _, _, _, _, gender, cname = get_user_row(uid)
    wait_msg = await message.answer("🕯 Смотрю ответ по текущему разбору...")
    try:
        ans = await generate_followup_answer(report_ctx, q_txt, gender=gender, name=cname)
        if ans.startswith("OFFTOPIC"):
            clean_msg = ans.replace("OFFTOPIC", "", 1).strip(" :.-")
            await wait_msg.edit_text(f"⚠️ {clean_msg or 'Этот вопрос относится к другой теме. Выбери раздел в меню 👇'}", reply_markup=cancel_keyboard())
            return
        new_left = left - 1
        updated_ctx = f"{report_ctx}\n\n💬 Уточняющий вопрос: {q_txt}\n\n{ans}"
        save_followup_state(uid, updated_ctx, new_left, update_ts=False)
        await state.clear()
        chunks = split_chunks(f"💬 ОТВЕТ ПО РАЗБОРУ:\n\n{ans}", limit=3850)
        kb = followup_keyboard(new_left)
        await wait_msg.edit_text(chunks[0], reply_markup=kb if len(chunks) == 1 else None)
        for idx, ch in enumerate(chunks[1:], 1):
            await message.answer(ch, reply_markup=kb if idx == len(chunks) - 1 else None)
    except Exception as e:
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), попробуй ещё раз.")

async def send_pdf_from_text(target_msg: types.Message, uid: int, rep_text: str):
    cursor.execute("SELECT birth_date, active_matrix_date FROM users WHERE user_id = ?", (uid,))
    u_row = cursor.fetchone()
    bdate, active_d = (u_row[0] or "", u_row[1] or "") if u_row else ("", "")

    dates_found = re.findall(r"\b(\d{2}\.\d{2}\.\d{4})\b", rep_text[:160])
    if len(dates_found) >= 2 and "РАЗБОР ПАРЫ" in rep_text[:120]:
        p1, p2 = parse_date_str(dates_found[0]), parse_date_str(dates_found[1])
        if not p1 or not p2:
            await target_msg.answer("Не удалось определить даты пары для схемы.")
            return
        pdata = calculate_pair_matrix(p1, p2)
        core = pdata["pair"]
        pyth = None
        pdf_title = "НУМЕРОЛОГИЧЕСКИЙ РАЗБОР СОВМЕСТИМОСТИ ПАРЫ"
        pdf_sub = f"Даты: {dates_found[0]} + {dates_found[1]}  |  Центр союза: {core['center']}"
        fname = f"Matrica_Pary_{dates_found[0]}_{dates_found[1]}.pdf"
    else:
        target_d_str = dates_found[0] if dates_found else (active_d or bdate)
        parsed = parse_date_str(target_d_str)
        if not parsed:
            await target_msg.answer("Не удалось определить дату для схемы.")
            return
        core = calculate_matrix_verified(*parsed)
        pyth = core["pyth"]
        pdf_title = "ПЕРСОНАЛЬНЫЙ НУМЕРОЛОГИЧЕСКИЙ РАЗБОР"
        pdf_sub = f"Дата рождения: {target_d_str}  |  Число судьбы: {pyth['life_path']}  |  Центр силы: {core['center']}"
        fname = f"Matrica_{target_d_str.replace('.', '_')}.pdf"

    pdf_bytes = await asyncio.to_thread(generate_matrix_pdf_bytes, pdf_title, pdf_sub, core, pyth, rep_text)
    doc = types.BufferedInputFile(pdf_bytes, filename=fname)
    await target_msg.answer_document(
        document=doc,
        caption="📄 Твоя персональная нумерологическая книга с индивидуальной схемой 22 энергий и Квадратом Пифагора готова!",
    )


@dp.callback_query(F.data == "download_matrix_pdf")
async def cb_download_matrix_pdf(callback: types.CallbackQuery):
    uid = callback.from_user.id
    cursor.execute("SELECT last_report FROM users WHERE user_id = ?", (uid,))
    row = cursor.fetchone()
    rep_text = (row[0] or "") if row else ""
    if not rep_text:
        await callback.answer("Сначала открой любой разбор, чтобы собрать книгу.", show_alert=True)
        return
    await callback.answer("Рисую твою схему и собираю PDF-книгу...")
    await send_pdf_from_text(callback.message, uid, rep_text)


@dp.callback_query(F.data == "my_pdf_archive")
async def cb_my_pdf_archive(callback: types.CallbackQuery):
    await callback.answer()
    uid = callback.from_user.id
    cursor.execute("SELECT id, title, created_ts FROM reports_history WHERE user_id = ? ORDER BY id DESC LIMIT 5", (uid,))
    items = cursor.fetchall()
    if not items:
        await callback.message.answer("📂 Архив пока пуст — здесь автоматически сохраняются твои 5 последних платных разборов.")
        return
    rows = []
    for rep_id, title, ts in items:
        dt_str = datetime.fromtimestamp(ts).strftime("%d.%m") if ts else ""
        btn_label = f"📄 {title} ({dt_str})" if dt_str else f"📄 {title}"
        rows.append([InlineKeyboardButton(text=btn_label[:60], callback_data=f"archpdf_{rep_id}")])
    rows.append([InlineKeyboardButton(text="❌ Закрыть", callback_data="m_cancel")])
    await callback.message.answer(
        "📚 МОИ РАЗБОРЫ В PDF (последние 5 разборов)\n\nНажми на нужный разбор, чтобы скачать его красивой книгой 👇",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(F.data.startswith("archpdf_"))
async def cb_archpdf_download(callback: types.CallbackQuery):
    uid = callback.from_user.id
    rep_id = int(callback.data.split("_")[1])
    cursor.execute("SELECT report_text FROM reports_history WHERE id = ? AND user_id = ?", (rep_id, uid))
    row = cursor.fetchone()
    if not row or not row[0]:
        await callback.answer("Этот разбор уже удалён из архива.", show_alert=True)
        return
    await callback.answer("Собираю PDF-книгу из архива...")
    await send_pdf_from_text(callback.message, uid, row[0])


@dp.message(F.text == "🎁 Код дня (Бесплатно)")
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
        sys_p = build_system_prompt(gender=gender, name=cname, force_neutral=False, has_minor=m["is_minor"])
        report = await call_gemini(
            sys_p,
            f"Дай короткий, живой Код дня на сегодня ({now.strftime('%d.%m.%Y')}, до 900 символов) строго в НАСТОЯЩЕМ и БЛИЖАЙШЕМ БУДУЩЕМ времени (на предстоящий день): "
            "1) На что сделать ставку; 2) Где не тратить нервы; 3) Приятное действие на день.\n\nЦифры:\n" + data_txt,
            temp=0.65,
        )

        cursor.execute("UPDATE users SET last_daily_date = ? WHERE user_id = ?", (today_str, uid))
        conn.commit()
        await wait_msg.edit_text(f"🎁 ТВОЙ КОД ДНЯ НА {now.strftime('%d.%m.%Y')}\n\n{report}")
    except Exception as e:
        await wait_msg.edit_text(f"⚠️ Сбой связи ({e}), попробуй ещё раз.")
        
@dp.message(F.text == "💳 Баланс и Профиль")
async def show_balance(message: types.Message, state: FSMContext):
    await state.clear()
    uid = message.from_user.id
    bdate, _, bal, _, _, gender, cname = get_user_row(uid)
    cursor.execute("SELECT COUNT(*) FROM reports_history WHERE user_id = ?", (uid,))
    arch_cnt = next(iter(cursor.fetchone()), 0)
    bal_label = "Безлимит (Админ)" if uid in ADMIN_IDS else f"{bal} шт."
    await message.answer(
        f"👤 Имя: {cname or 'не указано'} | Пол: {gender_label(gender)}\n"
        f"📅 Сохранённая дата: {bdate or 'не указана'}\n"
        f"💳 Твой баланс: {bal_label}\n\n"
        "• 🎁 «Код дня» — бесплатно 1 раз в сутки;\n"
        "• 🧬 1 разбор с баланса = любой платный модуль (Личный 6 пунктов / Пара / Треугольник 1+1+1 / Бизнес / Тень / Ребёнок / Свой вопрос) + 2 уточнения + готовая именная PDF-книга в конце.\n\n"
        "🐣 Как пополнить ⭐ за 30 секунд без регистрации:\n"
        "1️⃣ Скопируй свой никнейм в Telegram (без @).\n"
        "2️⃣ Нажми «🟣 Пополнить ⭐ через Kupikod» ниже, вставь ник и оплати картой РФ или СБП.\n"
        "3️⃣ Выбери пакет ниже 👇\n\n"
        "⚠️ Мы не являемся владельцами сторонних платёжных площадок (включая Kupikod) и не несём ответственности за их работу.",
        reply_markup=buy_keyboard(archive_count=arch_cnt),
    )


@dp.callback_query(F.data.startswith("mbuy_"))
async def process_buy(callback: types.CallbackQuery):
    await callback.answer()
    pack = callback.data.replace("mbuy_", "")
    tariffs = {
        "1": ("1 разбор (любой раздел + 2 вопроса)", "Глубокий разбор + 2 уточняющих вопроса", 150, "m_pack_1"),
        "3": ("Пакет «3 разбора»", "3 разбора на себя, пару, детей и дело", 380, "m_pack_3"),
        "7": ("Пакет «Вся семья / 7 разборов»", "7 разборов на всю семью", 750, "m_pack_7"),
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
    sp = message.successful_payment
    uid = message.from_user.id
    charge_id = sp.telegram_payment_charge_id or f"mat_{uid}_{int(datetime.now().timestamp())}"
    cursor.execute("SELECT 1 FROM payments WHERE charge_id = ?", (charge_id,))
    if cursor.fetchone():
        return
    add_map = {"m_pack_1": 1, "m_pack_3": 3, "m_pack_7": 7}
    added = add_map.get(sp.invoice_payload, 0)
    stars_paid = sp.total_amount
    cursor.execute(
        "INSERT INTO payments (charge_id, user_id, amount, payload, created_ts) VALUES (?, ?, ?, ?, ?)",
        (charge_id, uid, stars_paid, sp.invoice_payload or "", int(datetime.now().timestamp())),
    )
    cursor.execute("UPDATE users SET paid_readings = COALESCE(paid_readings, 0) + ? WHERE user_id = ?", (added, uid))
    conn.commit()
    _, _, new_bal, _, _, _, _ = get_user_row(uid)
    await message.answer(f"✨ Оплата прошла успешно! Начислено: +{added}. Баланс: {new_bal} шт.", reply_markup=main_keyboard())
    if NOTIFY_ENABLED:
        uname = f"@{message.from_user.username}" if message.from_user.username else "без ника"
        for notify_id in (610828745, 1273001338):
            try:
                await bot.send_message(notify_id, f"💰 Оплата в 22 Энергиях: {uname} (ID: {uid}) -> +{added} разборов за {stars_paid} ⭐")
            except Exception:
                pass



NOTIFY_ENABLED = True


@dp.message(F.text == "/notify")
async def toggle_notify(message: types.Message):
    global NOTIFY_ENABLED
    if message.from_user.id not in ADMIN_IDS:
        return
    NOTIFY_ENABLED = not NOTIFY_ENABLED
    await message.answer(f"Уведомления об оплатах в Нумерологе {'включены 🔔' if NOTIFY_ENABLED else 'выключены 🔕'}.")


@dp.message(F.text == "🌌 Наша экосистема")
async def show_ecosystem(message: types.Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "🌌 ЕДИНАЯ ЭКОСИСТЕМА РАЗБОРОВ И МАСТЕРСКАЯ\n\n"
        "Мы создали пространство, где каждая задача закрывается своим точным инструментом:\n\n"
        "• 🔢 ИИ-Нумеролог (ты сейчас здесь) — глубокая карта личности, совместимость пары, дети, треугольники, бизнес и теневые стороны;\n"
        "• 🌌 Большой расклад: 12 домов (@tarot12domov_bot) — глубокий астро-таро срез на период, любовь, деньги или сложную ситуацию с доп. картами, 2 личными вопросами и именной PDF-книгой;\n"
        "• 🔮 Таро и Сны с ИИ (@taro_snov_bot) — быстрые расклады на конкретные ситуации и двухшаговое толкование снов (1-й сон бесплатно);\n"
        "• 🕸 Авторские ловцы снов (vetkasnov.ru) — ручная работа на лесных ветках с камнями и перьями для спокойного сна и уюта дома 👇",
        reply_markup=ecosystem_keyboard(),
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
    cursor.execute("SELECT COALESCE(SUM(amount), 0) FROM payments")
    stars_sum = next(iter(cursor.fetchone()), 0)

    cursor.execute(
        "SELECT COALESCE(NULLIF(u.ref_source, ''), 'organic') AS src, "
        "COUNT(DISTINCT u.user_id) AS u_cnt, "
        "COUNT(DISTINCT p.user_id) AS buyers, "
        "COALESCE(SUM(p.amount), 0) AS stars "
        "FROM users u LEFT JOIN payments p ON u.user_id = p.user_id "
        "GROUP BY src ORDER BY stars DESC, u_cnt DESC LIMIT 12"
    )
    rows = cursor.fetchall()
    src_lines = ["\n📈 ТРАФИК И ОКУПАЕМОСТЬ (ТОП-12):"]
    for src, u_cnt, buyers, stars in rows:
        conv = round((buyers / u_cnt) * 100, 1) if u_cnt else 0.0
        src_lines.append(f"• {src}: {u_cnt} юз. | {buyers} пок. ({conv}%) | {stars} ⭐")

    await message.answer(
        f"📊 СТАТИСТИКА НУМЕРОЛОГА:\n"
        f"• Всего: {total} | С датой: {with_date}\n"
        f"• Остаток разборов: {bal_sum}\n"
        f"• Принято оплат: {stars_sum} ⭐"
        + "\n".join(src_lines)
    )


@dp.message(F.text.startswith("/give_bonus"))
async def cmd_give_bonus(message: types.Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split()
    if len(parts) < 3:
        await message.answer("Формат: /give_bonus <user_id> <количество_разборов>\nПример: /give_bonus 123456789 1")
        return
    try:
        target_uid = int(parts[1])
        cnt = int(parts[2])
    except ValueError:
        await message.answer("ID и количество должны быть числами.")
        return
    cursor.execute(
        "INSERT OR IGNORE INTO users (user_id, username, birth_date, last_daily_date, paid_readings, free_intro_used) VALUES (?, '', '', '', 0, 0)",
        (target_uid,),
    )
    cursor.execute("UPDATE users SET paid_readings = COALESCE(paid_readings, 0) + ? WHERE user_id = ?", (cnt, target_uid))
    conn.commit()
    await message.answer(f"✅ Начислено +{cnt} разборов пользователю {target_uid}.")
    try:
        await bot.send_message(target_uid, f"🎁 Тебе начислен бонус от мастерской «Ветка Снов»: +{cnt} разбор(ов) на баланс! Выбирай любой раздел в меню 👇")
    except Exception:
        pass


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
    cursor.execute("DELETE FROM reports_history WHERE user_id = ?", (message.from_user.id,))
    conn.commit()
    await message.answer("♻️ Профиль обнулён! Нажми /start, чтобы пройти путь нового пользователя 👇")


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

@dp.message(F.text.startswith("/broadcast"))
async def cmd_broadcast(message: types.Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = (message.text or "").split(maxsplit=2)
    if len(parts) < 3 or parts[1] not in ("all", "free", "paid"):
        await message.answer(
            "Формат: /broadcast <сегмент> <текст>\n"
            "Сегменты:\n"
            "• all — всем в базе\n"
            "• free — кто ещё не покупал\n"
            "• paid — кто уже оплачивал"
        )
        return
    seg, text_to_send = parts[1], parts[2].strip()
    if seg == "all":
        cursor.execute("SELECT user_id FROM users")
    elif seg == "paid":
        cursor.execute("SELECT DISTINCT user_id FROM payments")
    else:
        cursor.execute("SELECT user_id FROM users WHERE user_id NOT IN (SELECT DISTINCT user_id FROM payments)")
    uids = [r[0] for r in cursor.fetchall()]
    status_msg = await message.answer(f"📣 Запускаю рассылку ({seg}) по {len(uids)} пользователям...")
    sent, blocked = 0, 0
    for uid in uids:
        try:
            await bot.send_message(uid, text_to_send)
            sent += 1
        except Exception:
            blocked += 1
        await asyncio.sleep(0.05)
    await status_msg.edit_text(f"✅ Рассылка ({seg}) завершена!\n• Доставлено: {sent}\n• Не доставлено (блок/удалён): {blocked}")

async def main():
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
