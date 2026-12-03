import asyncio, json, re, os
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, WebAppInfo, ReplyKeyboardMarkup, KeyboardButton

TOKEN = "СЮДА_ТОКЕН_ОТ_BOTFATHER"
PUBLIC_URL = "https://ТВОЙ_ДОМЕН_НА_ХОСТИНГЕ"  # например с Render / Railway
DB_FILE = "schedule_8v.json"

DEFAULT_DATA = {
    "Пн": [
        {"num": 1, "name": "Разговоры о важном", "room": "14"},
        {"num": 2, "name": "Алгебра", "room": "30"},
        {"num": 3, "name": "Русский язык", "room": "14"},
        {"num": 4, "name": "География", "room": "29"},
        {"num": 5, "name": "Биология", "room": "21"},
        {"num": 6, "name": "Литература", "room": "14"}
    ],
    "Вт": [
        {"num": 1, "name": "Физика", "room": "23"},
        {"num": 2, "name": "Геометрия", "room": "30"},
        {"num": 3, "name": "Русский язык", "room": "14"},
        {"num": 4, "name": "Английский язык", "room": "26"},
        {"num": 5, "name": "История", "room": "25"},
        {"num": 6, "name": "Физкультура", "room": "зал"}
    ],
    "Ср": [
        {"num": 1, "name": "Алгебра", "room": "30"},
        {"num": 2, "name": "Химия", "room": "22"},
        {"num": 3, "name": "Русский язык", "room": "14"},
        {"num": 4, "name": "Литература", "room": "14"},
        {"num": 5, "name": "Обществознание", "room": "25"},
        {"num": 6, "name": "Английский язык", "room": "26"}
    ],
    "Чт": [
        {"num": 1, "name": "Геометрия", "room": "30"},
        {"num": 2, "name": "Физика", "room": "23"},
        {"num": 3, "name": "Биология", "room": "21"},
        {"num": 4, "name": "География", "room": "29"},
        {"num": 5, "name": "Труд (технология)", "room": "10"},
        {"num": 6, "name": "Физкультура", "room": "зал"}
    ],
    "Пт": [
        {"num": 3, "name": "Физика", "room": ""},
        {"num": 4, "name": "Информатика", "room": "19"},
        {"num": 5, "name": "История", "room": "25"},
        {"num": 6, "name": "Химия", "room": "22"}
    ]
}

DAYS_MAP = {
    "пн": "Пн", "понедельник": "Пн",
    "вт": "Вт", "вторник": "Вт",
    "ср": "Ср", "среда": "Ср", "среду": "Ср",
    "чт": "Чт", "четверг": "Чт",
    "пт": "Пт", "пятница": "Пт", "пятницу": "Пт"
}

ALIASES = {
    "инфа": "Информатика", "информатика": "Информатика",
    "физика": "Физика", "химия": "Химия", "история": "История",
    "русский": "Русский язык", "алгебра": "Алгебра",
    "геометрия": "Геометрия", "литра": "Литература", "литература": "Литература",
    "био": "Биология", "биология": "Биология",
    "геогра": "География", "география": "География",
    "англ": "Английский язык", "английский": "Английский язык",
    "физра": "Физкультура", "физкультура": "Физкультура"
}

def load_db():
    if not os.path.exists(DB_FILE):
        save_db(DEFAULT_DATA)
    with open(DB_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def save_db(data):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def norm_subj(raw: str) -> str:
    low = raw.strip().lower()
    return ALIASES.get(low, raw.strip().capitalize())

def apply_changes(text: str) -> str:
    db = load_db()
    low = text.lower()
    target_day = None
    for k, v in DAYS_MAP.items():
        if re.search(rf"\b{k}\b", low):
            target_day = v
            break
    if not target_day:
        return "Напиши день недели в сообщении (например: `пятница: инфа 19, физика без каб, нет русского`)"

    lessons = db.get(target_day, [])
    body = re.sub(r"^[^:]+:\s*", "", text.strip())
    parts = [p.strip() for p in re.split(r"[,;\n]+", body) if p.strip()]
    log = []

    for p in parts:
        pl = p.lower()
        # Удаление урока: "нет русского" / "без физики" / "- химия"
        m_del = re.match(r"^(?:нет|без|убрать|-)\s+(.+)$", pl)
        if m_del:
            subj = norm_subj(m_del.group(1))
            lessons = [x for x in lessons if subj.lower() not in x["name"].lower()]
            log.append(f"❌ убрал {subj}")
            continue

        # Урок без кабинета: "физика без каб"
        m_noroom = re.match(r"^(.+?)\s+без\s+каб(?:инета)?$", pl)
        if m_noroom:
            subj = norm_subj(m_noroom.group(1))
            found = next((x for x in lessons if subj.lower() in x["name"].lower()), None)
            if found:
                found["room"] = ""
            else:
                lessons.append({"num": len(lessons) + 1, "name": subj, "room": ""})
            log.append(f"🔄 {subj} (без каб.)")
            continue

        # С номером урока: "3 физика 19" или "4 инфа без каб"
        m_num = re.match(r"^(\d+)\s+(.+?)(?:\s+(\d+|зал))?$", pl)
        if m_num:
            num = int(m_num.group(1))
            subj = norm_subj(m_num.group(2))
            room = m_num.group(3) or ""
            lessons = [x for x in lessons if x["num"] != num]
            lessons.append({"num": num, "name": subj, "room": room})
            lessons.sort(key=lambda x: x["num"])
            log.append(f"✅ {num} ур. {subj} ({room or 'без каб.'})")
            continue

        # Просто "инфа 19"
        m_room = re.match(r"^(.+?)\s+(\d+|зал)$", pl)
        if m_room:
            subj = norm_subj(m_room.group(1))
            room = m_room.group(2)
            found = next((x for x in lessons if subj.lower() in x["name"].lower()), None)
            if found:
                found["room"] = room
            else:
                lessons.append({"num": len(lessons) + 1, "name": subj, "room": room})
            log.append(f"🔄 {subj} → каб. {room}")

    db[target_day] = [x for x in lessons if x.get("name") and x["name"] != "---"]
    save_db(db)
    return f"Обновил **{target_day}** 8-в:\n" + ("\n".join(log) if log else "Ничего не распознал 💀")

# --- Мини-сервер для виджета и API ---
HTML_PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>8-в Расписание</title>
<style>
body{background:#0f1117;color:#f3f4f6;font-family:system-ui,sans-serif;padding:16px;max-width:480px;margin:auto}
.tabs{display:flex;gap:6px;margin-bottom:14px}
.tab{flex:1;padding:10px;border:0;border-radius:10px;background:#1c202b;color:#9ca3af;font-weight:700}
.tab.active{background:#3b82f6;color:#fff}
.card{background:#181b24;padding:12px 14px;border-radius:12px;margin-bottom:8px;display:flex;justify-content:space-between;align-items:center}
.room{background:#262b38;padding:4px 10px;border-radius:8px;font-weight:700;color:#60a5fa}
</style></head><body>
<h2>8-в Класс • Расписание</h2>
<div class="tabs" id="tabs"></div><div id="list"></div>
<script>
let data={}, cur="Пт";
async function init(){
  data = await (await fetch('/api/schedule')).json();
  const days = Object.keys(data);
  if(!days.includes(cur)) cur = days[0];
  render();
}
function render(){
  document.getElementById('tabs').innerHTML = Object.keys(data).map(d =>
    `<button class="tab ${d===cur?'active':''}" onclick="cur='${d}';render()">${d}</button>`).join('');
  document.getElementById('list').innerHTML = (data[cur]||[]).map(l =>
    `<div class="card"><div><b>${l.num}. ${l.name}</b></div><div class="room">${l.room?'каб. '+l.room:'—'}</div></div>`).join('');
}
init();
</script></body></html>"""

async def handle_index(request):
    return web.Response(text=HTML_PAGE, content_type="text/html")

async def handle_api(request):
    return web.json_response(load_db())

bot = Bot(TOKEN)
dp = Dispatcher()

@dp.message(F.text == "/start")
async def start_cmd(m: Message):
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📅 Открыть 8-в", web_app=WebAppInfo(url=PUBLIC_URL))]],
        resize_keyboard=True
    )
    await m.answer(
        "Кидай замены текстом, например:\n`пятница: инфа 19, история 25, химия 22, физика без каб, нет русского`\nИли `/reset` чтобы вернуть базу.",
        reply_markup=kb, parse_mode="Markdown"
    )

@dp.message(F.text == "/reset")
async def reset_cmd(m: Message):
    save_db(DEFAULT_DATA)
    await m.answer("База 8-в сброшена на стандартную ✌")

@dp.message(F.text)
async def on_text(m: Message):
    res = apply_changes(m.text)
    await m.answer(res, parse_mode="Markdown")

async def main():
    app = web.Application()
    app.router.add_get("/", handle_index)
    app.router.add_get("/api/schedule", handle_api)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(os.getenv("PORT", 8080))).start()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
