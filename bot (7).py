import os, re, json, time, math, html, sqlite3, threading
import urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = os.environ["BOT_TOKEN"]
API_KEY = os.environ["API_KEY"]
API_URL = os.getenv("API_URL", "https://smmsb.uz/ArgoServiceBot/api/v2")
ADMIN = int(os.getenv("ADMIN_ID", "8585172516"))
TEST = os.getenv("TEST_MODE", "false").lower() == "true"   # true qilinsa API'ga buyurtma yuborilmaydi
TZ = timezone(timedelta(hours=5))
esc = html.escape

PG = os.getenv("DATABASE_URL")   # Supabase; bo'lmasa vaqtinchalik SQLite
lock = threading.RLock()

def connect():
    if not PG:
        c = sqlite3.connect(os.getenv("DB_PATH", "bot.db"), check_same_thread=False, isolation_level=None)
        c.row_factory = sqlite3.Row
        return c
    import psycopg2, psycopg2.extras
    c = psycopg2.connect(PG, cursor_factory=psycopg2.extras.RealDictCursor, connect_timeout=15)
    c.autocommit = True
    return c

db = connect()

def run(sql, a):
    if PG:
        sql = re.sub(r"\buser\b", '"user"', sql).replace("?", "%s")   # user — Postgres'da band so'z
    c = db.cursor()
    c.execute(sql, a or None) if PG else c.execute(sql, a)
    return c.fetchall() if c.description else c

def q(sql, *a):
    global db
    with lock:
        try:
            return run(sql, a)
        except Exception:
            if not (PG and db.closed): raise
            db = connect()   # uzilgan ulanish; faqat o'qish so'rovi qayta bajariladi
            if not sql.lstrip().startswith("SELECT"): raise
            return run(sql, a)

def one(sql, *a):
    r = q(sql, *a)
    return r[0] if r else None

ID = "BIGSERIAL PRIMARY KEY" if PG else "INTEGER PRIMARY KEY"
for s in f"""users(id BIGINT PRIMARY KEY, username TEXT, bal BIGINT DEFAULT 0)
kv(k TEXT PRIMARY KEY, v TEXT)
cats(id {ID}, name TEXT UNIQUE)
services(id BIGINT PRIMARY KEY, cat BIGINT, name TEXT, mn BIGINT, mx BIGINT, price DOUBLE PRECISION, active INTEGER)
orders(id {ID}, user BIGINT, sid BIGINT, name TEXT, link TEXT, qty BIGINT, cost BIGINT, ext TEXT, status TEXT, date TEXT)
pays(id {ID}, user BIGINT, method TEXT, amount BIGINT, status TEXT, date TEXT)
chans(chat TEXT PRIMARY KEY, link TEXT, req INTEGER)
reqs(chat TEXT, user BIGINT, UNIQUE(chat,user))
items(id {ID}, kind TEXT, name TEXT, icon TEXT, price BIGINT, mn BIGINT, descr TEXT, link TEXT, file TEXT, photos TEXT)
sales(id {ID}, user BIGINT, kind TEXT, item BIGINT, title TEXT, qty BIGINT, cost BIGINT, target TEXT, status TEXT, date TEXT)""".split("\n"):
    q("CREATE TABLE IF NOT EXISTS " + s)
    if PG:   # Supabase ochiq API'si orqali jadvallarni o'qib bo'lmasin
        q(f"ALTER TABLE {s.split('(')[0]} ENABLE ROW LEVEL SECURITY")

def get(k, d=None):
    r = one("SELECT v FROM kv WHERE k=?", k)
    return json.loads(r["v"]) if r else d

def put(k, v):
    q("INSERT INTO kv VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", k, json.dumps(v))

def now():
    return datetime.now(TZ).strftime("%d.%m.%Y %H:%M")

# ---------- Telegram va SMM API ----------
# ---------- Tillar: chiqayotgan matn qabul qiluvchining tiliga o'giriladi ----------
# Har qator: o'zbekcha | ruscha | inglizcha. {x} — o'zgaruvchi qism.
USER_TR = """
🍊 <b>Apelsin SMM</b> botiga xush kelibsiz!|🍊 Добро пожаловать в бот <b>Apelsin SMM</b>!|🍊 Welcome to <b>Apelsin SMM</b> bot!
👇 Kerakli bo‘limni tanlang:|👇 Выберите нужный раздел:|👇 Choose a section:
Botimiz {x} dizaynda turibdi|Сейчас у бота {x} оформление|The bot is using the {x} theme
qishgi|зимнее|winter
bahorgi|весеннее|spring
yozgi|летнее|summer
kuzgi|осеннее|autumn
🛍 Xizmatlar|🛍 Услуги|🛍 Services
💰 Hisobni to‘ldirish|💰 Пополнить счёт|💰 Top up
👤 Hisobim|👤 Мой счёт|👤 My account
📦 Buyurtmalarim|📦 Мои заказы|📦 My orders
👛 TG Hamyon|👛 TG Кошелёк|👛 TG Wallet
✅ Isbot kanal|✅ Канал отзывов|✅ Proof channel
🇺🇿 Uzbek xizmatlar|🇺🇿 Узбекские услуги|🇺🇿 Uzbek services
🔥 Tekin xizmatlar|🔥 Бесплатные услуги|🔥 Free services
💳 Karta orqali to‘ldirish|💳 Пополнить картой|💳 Top up by card
🎁 Gift orqali to‘ldirish|🎁 Пополнить подарком|🎁 Top up with a gift
📋 Kartani nusxalash|📋 Скопировать карту|📋 Copy card number
✅ To‘lov qildim|✅ Я оплатил|✅ I have paid
🎁 Gift tashladim|🎁 Я отправил подарок|🎁 I sent a gift
✅ Tasdiqlash|✅ Подтвердить|✅ Confirm
✅ Tekshirish|✅ Проверить|✅ Check
⬅️ Orqaga|⬅️ Назад|⬅️ Back
👨‍💻 Admin bilan bog‘lanish|👨‍💻 Связаться с админом|👨‍💻 Contact admin
2️⃣ 2-bo‘lim|2️⃣ Раздел 2|2️⃣ Section 2
📢 Kanal sotib olish|📢 Купить канал|📢 Buy a channel
👥 Guruh sotib olish|👥 Купить группу|👥 Buy a group
💻 Kod sotib olish|💻 Купить код|💻 Buy code
🔄 Yangilash|🔄 Обновить|🔄 Refresh
🎓 Kursga yozilish|🎓 Записаться на курс|🎓 Join a course
🛒 Sotib olish|🛒 Купить|🛒 Buy
🚀 Botga o‘tish|🚀 Перейти в бот|🚀 Open the bot
🔼 Yig‘ish|🔼 Свернуть|🔼 Collapse
🔽 Yoyish|🔽 Развернуть|🔽 Expand
✏️ Boshqa miqdor|✏️ Другое количество|✏️ Other amount
🛍 Platformani tanlang:|🛍 Выберите платформу:|🛍 Choose a platform:
📂 Bo‘limni tanlang:|📂 Выберите категорию:|📂 Choose a category:
📋 Xizmatni tanlang:|📋 Выберите услугу:|📋 Choose a service:
💵 1000 ta: {x}|💵 За 1000: {x}|💵 Per 1000: {x}
⬇️ Minimal: {x}|⬇️ Минимум: {x}|⬇️ Minimum: {x}
⬆️ Maksimal: {x}|⬆️ Максимум: {x}|⬆️ Maximum: {x}
🔗 Havolani yuboring:|🔗 Отправьте ссылку:|🔗 Send the link:
⏳ Bu xizmatga hali narx qo‘yilmagan.|⏳ Для этой услуги ещё нет цены.|⏳ No price set for this service yet.
🔢 Miqdorni yozing ({x}):|🔢 Введите количество ({x}):|🔢 Enter the quantity ({x}):
🔢 {x} ta|🔢 {x} шт.|🔢 {x} pcs
⚠️ To‘g‘ri son kiriting.|⚠️ Введите правильное число.|⚠️ Enter a valid number.
❌ Hisobingizda mablag‘ yetarli emas.|❌ Недостаточно средств на счёте.|❌ Not enough balance.
✅ Buyurtma #{x} qabul qilindi!|✅ Заказ #{x} принят!|✅ Order #{x} accepted!
‼️❌ Buyurtma ayrim sabablarga ko‘ra bajarilmadi. Pulingiz qaytarildi ✅|‼️❌ Заказ не выполнен по некоторым причинам. Деньги возвращены ✅|‼️❌ The order could not be completed. Your money has been refunded ✅
Xatolikni tuzatish uchun @vip_rizo bilan bog‘laning 🌐|Чтобы исправить ошибку, свяжитесь с @vip_rizo 🌐|To fix the problem, contact @vip_rizo 🌐
✍️ Adminga xatoni yozing (rasm ham yuborishingiz mumkin):|✍️ Опишите проблему админу (можно с фото):|✍️ Describe the problem to the admin (photos are fine):
✅ Xabaringiz adminga yuborildi.|✅ Ваше сообщение отправлено админу.|✅ Your message was sent to the admin.
2️⃣ Ikkinchi bo‘lim:|2️⃣ Второй раздел:|2️⃣ Second section:
📦 Buyurtmalaringiz:|📦 Ваши заказы:|📦 Your orders:
🎓 Kursni tanlang:|🎓 Выберите курс:|🎓 Choose a course:
💻 Bot kodini tanlang:|💻 Выберите код бота:|💻 Choose bot code:
✅ Xarid #{x} amalga oshdi!|✅ Покупка #{x} выполнена!|✅ Purchase #{x} completed!
⏳ Buyurtma #{x} adminga yuborildi.|⏳ Заказ #{x} отправлен админу.|⏳ Order #{x} sent to the admin.
🎉 Buyurtma #{x} yetkazib berildi!|🎉 Заказ #{x} доставлен!|🎉 Order #{x} delivered!
🎉 Buyurtma #{x} bajarildi!|🎉 Заказ #{x} выполнен!|🎉 Order #{x} completed!
⏳ Hali tayyor emas|⏳ Пока не готово|⏳ Not ready yet
⏳ Hali qo‘shilmagan|⏳ Пока не добавлено|⏳ Not added yet
💰 Balans: {x}|💰 Баланс: {x}|💰 Balance: {x}
📭 Buyurtmalar yo‘q.|📭 Заказов нет.|📭 No orders yet.
💰 To‘lov usulini tanlang:|💰 Выберите способ оплаты:|💰 Choose a payment method:
💳 Karta raqami:|💳 Номер карты:|💳 Card number:
Pul o‘tkazib, pastdagi tugmani bosing.|Переведите деньги и нажмите кнопку ниже.|Transfer the money, then press the button below.
<code>hali kiritilmagan</code>|<code>ещё не указан</code>|<code>not set yet</code>
🎁 Gift narxlari:|🎁 Цены подарков:|🎁 Gift prices:
🧸 Ayiqcha — 2500|🧸 Мишка — 2500|🧸 Teddy bear — 2500
❤️ Yurakcha — 2500|❤️ Сердечко — 2500|❤️ Heart — 2500
Shu narxlarda giftni @apelsinsmm_relayer ga yuboring.|Отправьте подарок по этим ценам на @apelsinsmm_relayer.|Send the gift at these prices to @apelsinsmm_relayer.
💵 Miqdor qancha? (so‘mda yozing)|💵 Какая сумма? (в сумах)|💵 How much? (in UZS)
📸 Skrinshot tashlang:|📸 Отправьте скриншот:|📸 Send a screenshot:
⏳ So‘rovingiz adminga yuborildi.|⏳ Ваш запрос отправлен админу.|⏳ Your request was sent to the admin.
✅ Hisobingizga {x} qo‘shildi!|✅ На ваш счёт добавлено {x}!|✅ {x} added to your balance!
❌ To‘lov rad etildi.|❌ Платёж отклонён.|❌ Payment rejected.
🔔 Botdan foydalanish uchun kanallarga obuna bo‘ling:|🔔 Подпишитесь на каналы, чтобы пользоваться ботом:|🔔 Subscribe to the channels to use the bot:
📢 Kanal {x}|📢 Канал {x}|📢 Channel {x}
🧾 <b>Buyurtma #{x}</b>|🧾 <b>Заказ #{x}</b>|🧾 <b>Order #{x}</b>
🆔 Xizmat ID: {x}|🆔 ID услуги: {x}|🆔 Service ID: {x}
🔢 Miqdor: {x}|🔢 Количество: {x}|🔢 Quantity: {x}
💵 Narx: {x}|💵 Цена: {x}|💵 Price: {x}
💵 Narxi: {x}|💵 Цена: {x}|💵 Price: {x}
📅 Sana: {x}|📅 Дата: {x}|📅 Date: {x}
📊 Holat: <b>{x}</b>|📊 Статус: <b>{x}</b>|📊 Status: <b>{x}</b>
kutilmoqda|в ожидании|pending
bajarilmoqda|выполняется|in progress
tugallangan|завершён|completed
bekor qilingan|отменён|canceled
qisman bajarilgan|выполнен частично|partially completed
bajarilmadi|не выполнен|failed
tekshirilmoqda|проверяется|being checked
✅ Yangilandi|✅ Обновлено|✅ Updated
Holat o‘zgarmagan|Статус не изменился|Status unchanged
↩️ #{x}: {y} qaytarildi.|↩️ #{x}: возвращено {y}.|↩️ #{x}: {y} refunded.
"""
ADMIN_TR = """
⚙️ <b>Admin panel</b>|⚙️ <b>Админ-панель</b>|⚙️ <b>Admin panel</b>
⚙️ <b>Admin panel</b> (TEST rejim)|⚙️ <b>Админ-панель</b> (тест)|⚙️ <b>Admin panel</b> (test mode)
🌐 Til o‘zgartirish|🌐 Сменить язык|🌐 Change language
🌐 Admin panel tilini tanlang:|🌐 Выберите язык админ-панели:|🌐 Choose the admin panel language:
🔤 Tugma matnlari|🔤 Тексты кнопок|🔤 Button texts
📝 Bot xabarlari|📝 Сообщения бота|📝 Bot messages
💵 Narx qo‘yish|💵 Задать цены|💵 Set prices
🔄 API’dan yangilash|🔄 Обновить из API|🔄 Sync from API
📢 Majburiy obuna|📢 Обязательная подписка|📢 Required channels
🔐 Zayavkali obuna|🔐 Подписка по заявке|🔐 Join-request channels
🗑 Kanal o‘chirish|🗑 Удалить канал|🗑 Remove channel
💳 Karta raqami|💳 Номер карты|💳 Card number
🎁 Gift narxlari|🎁 Цены подарков|🎁 Gift prices
📨 Xabar yuborish|📨 Рассылка|📨 Broadcast
🔘 Tugmalar on/off|🔘 Кнопки вкл/выкл|🔘 Buttons on/off
🧾 Tasdiqlangan pullar|🧾 Подтверждённые платежи|🧾 Approved payments
📊 Statistika|📊 Статистика|📊 Statistics
🏆 Eng faol haridor|🏆 Топ покупателей|🏆 Top buyers
📂 Ikkinchi bo‘lim|📂 Второй раздел|📂 Second section
📂 <b>Ikkinchi bo‘lim</b>|📂 <b>Второй раздел</b>|📂 <b>Second section</b>
🎨 Fasl dizayni|🎨 Сезонный дизайн|🎨 Season theme
🖌 Ranglarni o‘zgartirish|🖌 Изменить цвета|🖌 Change colors
🎨 Fasl dizaynini tanlang:|🎨 Выберите сезонный дизайн:|🎨 Choose a season theme:
❄️ Qishgi|❄️ Зимний|❄️ Winter
🌺 Bahorgi|🌺 Весенний|🌺 Spring
☀️ Yozgi|☀️ Летний|☀️ Summer
🍁 Kuzgi|🍁 Осенний|🍁 Autumn
Dizaynsiz|Без дизайна|No theme
Qaysi menyu rangi?|Цвет какого меню?|Which menu color?
🖌 {x} — rangni tanlang:|🖌 {x} — выберите цвет:|🖌 {x} — choose a color:
Namuna: hozirgi rang|Образец: текущий цвет|Sample: current color
Asosiy menyu|Главное меню|Main menu
Platformalar ro‘yxati|Список платформ|Platform list
Tekin|Бесплатные|Free
Buyurtmalar|Заказы|Orders
2-bo‘lim|Раздел 2|Section 2
Gift oynasi|Окно подарков|Gift screen
Majburiy obuna|Обязательная подписка|Required channels
Admin panel|Админ-панель|Admin panel
🟢 Yashil|🟢 Зелёный|🟢 Green
🔵 Ko‘k|🔵 Синий|🔵 Blue
🔴 Qizil|🔴 Красный|🔴 Red
⚪ Rangsiz|⚪ Без цвета|⚪ No color
2-bo‘lim narxlari:|Цены раздела 2:|Section 2 prices:
{x} narxini so‘mda yozing (0 — narxni olib tashlash):|Введите цену «{x}» в сумах (0 — убрать цену):|Enter the price of {x} in UZS (0 removes it):
Qaysi tugma?|Какая кнопка?|Which button?
Qaysi xabar?|Какое сообщение?|Which message?
Yangi tugma matnini yuboring (premium emoji mumkin):|Отправьте новый текст кнопки (можно премиум-эмодзи):|Send the new button text (premium emoji allowed):
Hozirgi ko‘rinishi:|Как выглядит сейчас:|Current version:
Yangi matnni yuboring. {qavsdagi} so‘zlarni saqlang:|Отправьте новый текст. Сохраните слова в {скобках}:|Send the new text. Keep the words in {braces}:
<code>yo‘q</code>|<code>нет</code>|<code>none</code>
Har qatorga: <code>xizmat_ID narx</code> (1000 tasi, so‘mda)|В каждой строке: <code>ID_услуги цена</code> (за 1000, в сумах)|One per line: <code>service_ID price</code> (per 1000, UZS)
Masalan:|Например:|Example:
ID lar xizmat tugmasida ko‘rinadi.|ID видны на кнопках услуг.|IDs are shown on the service buttons.
✅ API’dan {x} ta xizmat olindi.|✅ Из API получено услуг: {x}.|✅ {x} services loaded from the API.
❌ API xatosi: {x}|❌ Ошибка API: {x}|❌ API error: {x}
Botni kanalga admin qiling, so‘ng kanalni yuboring:|Сделайте бота админом канала и отправьте канал:|Make the bot a channel admin, then send the channel:
@username yoki -100... ID|@username или ID -100...|@username or -100... ID
O‘chirish uchun bosing:|Нажмите, чтобы удалить:|Tap to remove:
🗑 O‘chirildi|🗑 Удалено|🗑 Removed
Botni isbot kanalga admin qiling va @username yuboring:|Сделайте бота админом канала отзывов и отправьте @username:|Make the bot an admin of the proof channel and send @username:
Karta raqamini yuboring:|Отправьте номер карты:|Send the card number:
Gift narxlari ro‘yxatini to‘liq yuboring:|Отправьте весь список цен подарков:|Send the full gift price list:
Hammaga yuboriladigan xabarni yuboring:|Отправьте сообщение для рассылки:|Send the message to broadcast:
📨 Yuborildi: {x}|📨 Отправлено: {x}|📨 Sent: {x}
Bosib yoqing / o‘chiring:|Нажмите, чтобы включить / выключить:|Tap to turn on / off:
Bo‘sh|Пусто|Empty
📊 Foydalanuvchilar: {x}|📊 Пользователи: {x}|📊 Users: {x}
📦 Buyurtmalar: {x}|📦 Заказы: {x}|📦 Orders: {x}
✅ Bajarilgan: {x}|✅ Выполнено: {x}|✅ Completed: {x}
💰 Tasdiqlangan: {x}|💰 Подтверждено: {x}|💰 Approved: {x}
🏆 Eng faol haridorlar:|🏆 Топ покупателей:|🏆 Top buyers:
#{x}: ✅ tasdiqlandi|#{x}: ✅ подтверждено|#{x}: ✅ approved
#{x}: ❌ rad etildi|#{x}: ❌ отклонено|#{x}: ❌ rejected
Javobingizni yozing:|Напишите ответ:|Write your reply:
✅ Javob yuborildi.|✅ Ответ отправлен.|✅ Reply sent.
❌ Yuborilmadi.|❌ Не отправлено.|❌ Not sent.
To‘g‘ri summani yozing:|Введите правильную сумму:|Enter the correct amount:
💰 To‘lov #{x}|💰 Платёж #{x}|💰 Payment #{x}
To‘lov #{x}: {y}|Платёж #{x}: {y}|Payment #{x}: {y}
❌ Rad etish|❌ Отклонить|❌ Reject
✏️ Summani o‘zgartirish|✏️ Изменить сумму|✏️ Change amount
🆘 Murojaat: {x}|🆘 Обращение: {x}|🆘 Support request: {x}
✍️ Javob berish|✍️ Ответить|✍️ Reply
🛒 <b>Yangi sotuv #{x}</b>|🛒 <b>Новая продажа #{x}</b>|🛒 <b>New sale #{x}</b>
🛒 <b>Yangi SMM buyurtma #{x}</b>|🛒 <b>Новый SMM-заказ #{x}</b>|🛒 <b>New SMM order #{x}</b>
🎯 Kimga: {x}|🎯 Кому: {x}|🎯 To: {x}
✅ Bajarildi|✅ Выполнено|✅ Done
❌ Bekor (pul qaytadi)|❌ Отменить (с возвратом)|❌ Cancel (refund)
#{x}: ✅ bajarildi|#{x}: ✅ выполнено|#{x}: ✅ done
#{x}: ❌ bekor, pul qaytarildi|#{x}: ❌ отменено, деньги возвращены|#{x}: ❌ canceled, refunded
⚠️ #{x}: API javob bermadi, panelda tekshiring. {y}|⚠️ #{x}: API не ответил, проверьте в панели. {y}|⚠️ #{x}: API did not answer, check the panel. {y}
API xatosi #{x}: {y}|Ошибка API #{x}: {y}|API error #{x}: {y}
⚠️ Isbot kanalga yuborilmadi: {x}|⚠️ Не отправлено в канал отзывов: {x}|⚠️ Not posted to the proof channel: {x}
⚠️ @username yoki https://t.me/... yuboring.|⚠️ Отправьте @username или https://t.me/...|⚠️ Send @username or https://t.me/...
✅ Saqlandi.|✅ Сохранено.|✅ Saved.
Nomini matn qilib yuboring.|Отправьте название текстом.|Send the name as text.
Rasm yuboring.|Отправьте фото.|Send a photo.
🖼 {x} ta rasm. Yana yuboring yoki Orqaga bosing.|🖼 Фото: {x}. Отправьте ещё или нажмите Назад.|🖼 {x} photos. Send more or press Back.
⚠️ Noto‘g‘ri, qayta yuboring.|⚠️ Неверно, отправьте ещё раз.|⚠️ Invalid, send again.
Matn yuboring.|Отправьте текст.|Send text.
❌ Matnda xato, saqlanmadi.|❌ Ошибка в тексте, не сохранено.|❌ Text error, not saved.
{x} ta xizmatga narx qo‘yildi.|Цены заданы для услуг: {x}.|Price set for {x} services.
❌ Kanal topilmadi.|❌ Канал не найден.|❌ Channel not found.
❌ Botni kanalga admin qiling.|❌ Сделайте бота админом канала.|❌ Make the bot a channel admin.
💵 {x} (narx)|💵 {x}|💵 {x}
💵 narx yo‘q|💵 цены нет|💵 no price
havola yo‘q|нет ссылки|no link
🔗 havola yo‘q|🔗 нет ссылки|🔗 no link
📁 fayl bor, 🖼 {x} ta rasm|📁 файл есть, фото: {x}|📁 file added, photos: {x}
📁 fayl yo‘q, 🖼 {x} ta rasm|📁 файла нет, фото: {x}|📁 no file, photos: {x}
🔢 Minimum: {x} ta|🔢 Минимум: {x} шт.|🔢 Minimum: {x} pcs
🧹 Rasmlarni tozalash|🧹 Очистить фото|🧹 Clear photos
🗑 O‘chirish|🗑 Удалить|🗑 Delete
✏️ Nomi|✏️ Название|✏️ Name
💵 Narxi|💵 Цена|💵 Price
📝 Ma’lumot|📝 Описание|📝 Description
🔗 Havola|🔗 Ссылка|🔗 Link
🖼 Rasm qo‘shish|🖼 Добавить фото|🖼 Add photo
📁 Fayl|📁 Файл|📁 File
🔢 Minimum|🔢 Минимум|🔢 Minimum
➕ Qo‘shish|➕ Добавить|➕ Add
{x} ro‘yxati:|Список: {x}|{x} list:
Kurs|Курс|Course
Bot kodi|Код бота|Bot code
⭐ Stars kanali|⭐ Канал Stars|⭐ Stars channel
🎁 Gift kanali|🎁 Канал подарков|🎁 Gift channel
🎓 Kurslar|🎓 Курсы|🎓 Courses
💻 Kodlar|💻 Коды|💻 Codes
💵 Boshqa narxlar|💵 Другие цены|💵 Other prices
🧾 Sotuvlar tarixi|🧾 История продаж|🧾 Sales history
Kanalni yuboring (@username yoki https://t.me/...):|Отправьте канал (@username или https://t.me/...):|Send the channel (@username or https://t.me/...):
Yangi mahsulot nomini yozing:|Введите название товара:|Enter the new product name:
Nomini yuboring (premium emoji mumkin):|Отправьте название (можно премиум-эмодзи):|Send the name (premium emoji allowed):
Narxini yozing (so‘mda):|Введите цену (в сумах):|Enter the price (UZS):
Minimum sonini yozing:|Введите минимум:|Enter the minimum:
Ma’lumot matnini yuboring:|Отправьте описание:|Send the description:
Havolani yuboring (https://...):|Отправьте ссылку (https://...):|Send the link (https://...):
Kod faylini yuboring (hujjat sifatida):|Отправьте файл кода (как документ):|Send the code file (as a document):
Rasmlarni yuboring:|Отправьте фото:|Send the photos:
"""

LANGS = {"uz": "🇺🇿 O‘zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English"}

def build(src):
    exact, rules = {}, []
    for line in src.strip().split("\n"):
        uz, ru, en = line.split("|")
        names = re.findall(r"\{([xy])\}", uz)
        if not names:
            exact[uz] = {"ru": ru, "en": en}
        else:
            rx = re.escape(uz)
            for n in names:
                rx = rx.replace("\\{%s\\}" % n, "(?P<%s>.+?)" % n)
            rules.append((re.compile(rx), {"ru": ru, "en": en}))
    # aniqroq (uzunroq) qoliplar oldin tekshiriladi
    rules.sort(key=lambda r: -len(r[0].pattern))
    return exact, rules

USER_TABLE, ADMIN_TABLE = build(USER_TR), build(ADMIN_TR)

def find(line, lang, table):
    exact, rules = table
    if line in exact: return exact[line][lang]
    for rx, out in rules:
        m = rx.fullmatch(line)
        if m:
            s = out[lang]
            for k, v in m.groupdict().items():
                s = s.replace("{%s}" % k, find(v, lang, table) or v)
            return s
    return None

def tr(s, plan):
    """plan: [(jadval, til), ...]"""
    plan = [(t, l) for t, l in plan if l in ("ru", "en")]
    if not plan: return s
    out = []
    for line in s.split("\n"):
        mark = line[:2] if line[:2] in ("✅ ", "❌ ") else ""
        head, sep, tail = line.partition(" — ")
        for table, lang in plan:
            new = find(line, lang, table)
            if new is None and mark:
                rest = find(line[2:], lang, table)
                new = mark + rest if rest else None
            if new is None and sep and find(head, lang, table):
                new = find(head, lang, table) + sep + tail
            if new is not None:
                line = new
                break
        out.append(line)
    money_word = {"ru": "сум", "en": "UZS"}[plan[0][1]]
    return "\n".join(out).replace("so‘m", money_word)

LANG_CACHE = {}

def lang_of(key):
    if key not in LANG_CACHE: LANG_CACHE[key] = get(key, "uz")
    return LANG_CACHE[key]

def set_lang(key, value):
    put(key, value); LANG_CACHE[key] = value

def plan_for(chat, admin_button=False):
    user = lang_of(f"lang:{chat}")
    if chat != ADMIN: return [(USER_TABLE, user)]
    admin = lang_of("alang")
    if admin_button: return [(ADMIN_TABLE, admin), (USER_TABLE, admin)]
    return [(USER_TABLE, user), (ADMIN_TABLE, admin)]

def localize(method, p):
    if method == "answerCallbackQuery":
        chat = getattr(ctx, "user", None)
        return {**p, "text": tr(p["text"], plan_for(chat))} if chat and p.get("text") else p
    if method not in ("sendMessage", "editMessageText", "sendPhoto", "sendDocument"): return p
    chat = p.get("chat_id")
    if not isinstance(chat, int): return p   # isbot kanal o'zbekcha qoladi
    p = dict(p)
    for f in ("text", "caption"):
        if f in p: p[f] = tr(p[f], plan_for(chat))
    kb = p.get("reply_markup", {}).get("inline_keyboard")
    if kb:
        p["reply_markup"] = {"inline_keyboard": [[{**b, "text": tr(b["text"],
            plan_for(chat, b.get("callback_data", "").startswith("a:")))} for b in row] for row in kb]}
    return p

def pick_language(uid):
    send(uid, "🌐 Tilni tanlang / Выберите язык / Choose a language",
         [[btn(v, "main", "l:" + k)] for k, v in LANGS.items()])

def decorate(method, p):
    """Fasl emojisini xabar va tugmalar oxiriga qo'shadi."""
    if method not in ("sendMessage", "editMessageText"): return p
    season = SEASONS.get(get("season"))
    if not season: return p
    p = {**p, "text": p["text"] + " " + season[1]}
    kb = p.get("reply_markup", {}).get("inline_keyboard")
    if kb:
        p["reply_markup"] = {"inline_keyboard": [[{**b, "text": b["text"] + " " + season[1]} for b in row] for row in kb]}
    return p

def tg(method, **p):
    p = decorate(method, localize(method, p))
    req = urllib.request.Request(f"https://api.telegram.org/bot{TOKEN}/{method}",
        json.dumps(p).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=70) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        res = json.load(e)
    except Exception as e:
        res = {"ok": False, "description": str(e)}
    print(method, res.get("description"))
    return res

def api(action, **p):
    data = urllib.parse.urlencode({"key": API_KEY, "action": action, **p}).encode()
    req = urllib.request.Request(API_URL, data, {"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)

def sync():
    items = api("services")
    if not isinstance(items, list):
        raise ValueError(str(items)[:200])
    with lock:
        q("UPDATE services SET active=0")
        for x in items:
            # monetizatsiya ko'rishlari qo'shilmaydi (reklama beruvchilarni aldash)
            if "monetiz" in (x["category"] + x["name"]).lower():
                continue
            q("INSERT INTO cats(name) VALUES(?) ON CONFLICT DO NOTHING", x["category"])
            cid = one("SELECT id FROM cats WHERE name=?", x["category"])["id"]
            sid = int(x["service"])
            q("INSERT INTO services(id) VALUES(?) ON CONFLICT DO NOTHING", sid)
            name = " ".join(x["name"].split())
            q("UPDATE services SET cat=?,name=?,mn=?,mx=?,active=1 WHERE id=?",
              cid, name, int(x["min"]), int(x["max"]), sid)
    return len(items)

# ---------- Tahrirlanadigan tugma va xabarlar ----------
BTN = {"services": "🛍 Xizmatlar", "topup": "💰 Hisobni to‘ldirish", "balance": "👤 Hisobim",
       "orders": "📦 Buyurtmalarim", "nft": "🎁 NFT Gift Market", "wallet": "👛 TG Hamyon",
       "proof": "✅ Isbot kanal", "tg": "✈️ Telegram", "ig": "📸 Instagram", "tt": "🎵 TikTok",
       "yt": "▶️ YouTube", "uz": "🇺🇿 Uzbek xizmatlar", "free": "🔥 Tekin xizmatlar",
       "card": "💳 Karta orqali to‘ldirish", "gift": "🎁 Gift orqali to‘ldirish",
       "copy": "📋 Kartani nusxalash", "paid": "✅ To‘lov qildim", "gifted": "🎁 Gift tashladim",
       "confirm": "✅ Tasdiqlash", "check": "✅ Tekshirish", "gobot": "🚀 Botga o‘tish", "back": "⬅️ Orqaga",
       "support": "👨‍💻 Admin bilan bog‘lanish", "sec2": "2️⃣ 2-bo‘lim", "stars": "⭐ Stars",
       "premium": "💎 Premium", "s_gift": "🎁 Gift", "s_channel": "📢 Kanal sotib olish",
       "s_group": "👥 Guruh sotib olish", "s_code": "💻 Kod sotib olish", "refresh": "🔄 Yangilash", "course": "🎓 Kursga yozilish", "buy": "🛒 Sotib olish", "expand": "🔽 Yoyish",
       "collapse": "🔼 Yig‘ish", "other": "✏️ Boshqa miqdor"}
MSG = {
    "start": "🍊 <b>Apelsin SMM</b> botiga xush kelibsiz!\n\n👇 Kerakli bo‘limni tanlang:",
    "services": "🛍 Platformani tanlang:", "cats": "📂 Bo‘limni tanlang:", "list": "📋 Xizmatni tanlang:",
    "service": "📌 <b>{name}</b>\n\n💵 1000 ta: {price}\n⬇️ Minimal: {min}\n⬆️ Maksimal: {max}\n\n🔗 Havolani yuboring:",
    "noprice": "⏳ Bu xizmatga hali narx qo‘yilmagan.",
    "qty": "🔢 Miqdorni yozing ({min} – {max}):",
    "confirm": "🧾 <b>{name}</b>\n🔗 {link}\n🔢 {qty} ta\n💵 {price}",
    "badnum": "⚠️ To‘g‘ri son kiriting.", "nomoney": "❌ Hisobingizda mablag‘ yetarli emas.",
    "accepted": "✅ Buyurtma #{id} qabul qilindi!", "failed": "‼️❌ Buyurtma ayrim sabablarga ko‘ra bajarilmadi. Pulingiz qaytarildi ✅\n\nXatolikni tuzatish uchun @vip_rizo bilan bog‘laning 🌐",
    "support": "✍️ Adminga xatoni yozing (rasm ham yuborishingiz mumkin):",
    "sent": "✅ Xabaringiz adminga yuborildi.", "sec2": "2️⃣ Ikkinchi bo‘lim:",
    "myorders": "📦 Buyurtmalaringiz:",
    "shop_stars": "⭐ Stars miqdorini tanlang:", "shop_gift": "🎁 Giftni tanlang:",
    "shop_course": "🎓 Kursni tanlang:", "shop_code": "💻 Bot kodini tanlang:",
    "starsq": "✏️ Nechta Stars kerak? (kamida 50)", "giftq": "🔢 Nechta? (kamida {min} ta)",
    "target": "👤 Kimga yuborilsin? Username yozing (masalan @username):",
    "bought": "✅ Xarid #{id} amalga oshdi!", "queued": "⏳ Buyurtma #{id} adminga yuborildi.",
    "delivered": "🎉 Buyurtma #{id} yetkazib berildi!", "notready": "⏳ Hali tayyor emas",
    "done": "🎉 Buyurtma #{id} bajarildi!",
    "balance": "👤 ID: <code>{id}</code>\n💰 Balans: {bal}", "noorders": "📭 Buyurtmalar yo‘q.",
    "topup": "💰 To‘lov usulini tanlang:",
    "card": "💳 Karta raqami:\n<code>{card}</code>\n\nPul o‘tkazib, pastdagi tugmani bosing.",
    "gift": "🎁 Gift narxlari:\n\n{gifts}\n\nShu narxlarda giftni @apelsinsmm_relayer ga yuboring.",
    "amount": "💵 Miqdor qancha? (so‘mda yozing)", "shot": "📸 Skrinshot tashlang:",
    "wait": "⏳ So‘rovingiz adminga yuborildi.", "approved": "✅ Hisobingizga {sum} qo‘shildi!",
    "rejected": "❌ To‘lov rad etildi.", "soon": "⏳ Hali qo‘shilmagan",
    "sub": "🔔 Botdan foydalanish uchun kanallarga obuna bo‘ling:",
    "proof": "👤 <b>Buyurtma beruvchi:</b> {user}\n📦 <b>Buyurtma:</b> {order}\n✅ <b>Holati:</b> bajarilgan\n💵 <b>Narxi:</b> {price}\n📅 <b>Sana:</b> {date}",
}

def text(key, **kw):
    s = get("m:" + key, MSG[key])
    for k, v in kw.items():
        s = s.replace("{%s}" % k, str(v))
    return s

def money(v):
    return f"{int(v):,}".replace(",", " ") + " so‘m"

# style: success=yashil, primary=ko'k, danger=qizil, None=rangsiz
# fasl: (admin tugmasi, emoji, salomlashuvdagi nomi)
SEASONS = {"winter": ("❄️ Qishgi", "❄️☃️", "qishgi"), "spring": ("🌺 Bahorgi", "🌺🌷", "bahorgi"),
           "summer": ("☀️ Yozgi", "☀️🌞", "yozgi"), "autumn": ("🍁 Kuzgi", "🍁🍂", "kuzgi")}
# rang guruhi: (nomi, boshlang'ich rang). Telegram faqat 3 rang va "rangsiz"ni beradi.
GROUPS = {"main": ("Asosiy menyu", "success"), "services": ("Platformalar ro‘yxati", "primary"),
          "tg": ("Telegram", "primary"), "ig": ("Instagram", "danger"), "tt": ("TikTok", None),
          "yt": ("YouTube", "danger"), "uz": ("Uzbek", None), "free": ("Tekin", "primary"),
          "orders": ("Buyurtmalar", "primary"), "sec2": ("2-bo‘lim", "primary"), "gift": ("Gift oynasi", "primary"),
          "sub": ("Majburiy obuna", "primary"), "admin": ("Admin panel", "primary")}
COLORS = {"success": "🟢 Yashil", "primary": "🔵 Ko‘k", "danger": "🔴 Qizil", "none": "⚪ Rangsiz"}
SEC2_PRICED = ("premium", "s_channel", "s_group")

def btn(label, style=None, data=None, **extra):
    b = {"text": label[:60], **extra}
    if data: b["callback_data"] = data
    if style in GROUPS:
        style = get("colors", {}).get(style, GROUPS[style][1])
    if style in ("primary", "success", "danger"): b["style"] = style
    return b

def B(key, style=None, data=None, **extra):
    v = get("b:" + key, {"text": BTN[key]})
    if v.get("icon"): extra["icon_custom_emoji_id"] = v["icon"]
    return btn(v["text"], style, data, **extra)

def on(key):
    return key not in get("off", [])

ctx = threading.local()   # bosilgan tugma turgan xabar: menyu o'sha joyda o'zgaradi

def send(chat, s, rows=None, **p):
    if rows is not None:
        p["reply_markup"] = {"inline_keyboard": rows}
        cur = getattr(ctx, "cur", None)
        if cur and cur[0] == chat:
            ctx.cur = None
            r = tg("editMessageText", chat_id=chat, message_id=cur[1], text=s, parse_mode="HTML",
                   link_preview_options={"is_disabled": True}, **p)
            if r.get("ok") or "not modified" in r.get("description", ""): return r
    return tg("sendMessage", chat_id=chat, text=s, parse_mode="HTML",
              link_preview_options={"is_disabled": True}, **p)

def to_html(s, ents):
    """Admin yuborgan matnni (premium emoji bilan) HTML'ga aylantiradi."""
    raw = s.encode("utf-16-le")
    opens, closes = {}, {}
    tags = {"bold": "b", "italic": "i", "underline": "u", "strikethrough": "s", "code": "code",
            "pre": "pre", "blockquote": "blockquote", "spoiler": "tg-spoiler"}
    for e in sorted(ents, key=lambda e: (e["offset"], -e["length"])):
        t = e["type"]
        if t == "custom_emoji": o, c = f'<tg-emoji emoji-id="{e["custom_emoji_id"]}">', "</tg-emoji>"
        elif t == "text_link": o, c = f'<a href="{esc(e["url"])}">', "</a>"
        elif t in tags: o, c = f"<{tags[t]}>", f"</{tags[t]}>"
        else: continue
        opens.setdefault(e["offset"], []).append(o)
        closes.setdefault(e["offset"] + e["length"], []).insert(0, c)
    out, pos = "", 0
    for p in sorted(set(opens) | set(closes)):
        out += esc(raw[pos*2:p*2].decode("utf-16-le"), quote=False)
        out += "".join(closes.get(p, [])) + "".join(opens.get(p, []))
        pos = p
    return out + esc(raw[pos*2:].decode("utf-16-le"), quote=False)

# ---------- Menyular ----------
PLATFORMS = {k: k for k in ("tg", "ig", "tt", "yt", "uz", "free")}

def platform(name):
    n = name.lower()
    if "tekin" in n: return "free"
    if "uzbek xizmat" in n: return "uz"
    for key, word in (("ig", "insta"), ("tt", "tiktok"), ("yt", "youtube")):
        if word in n: return key
    return "tg"

def pairs(buttons):
    return [buttons[i:i+2] for i in range(0, len(buttons), 2)]

def show(uid, s, rows, mid=None):
    """mid berilsa yangi xabar emas, o'sha xabarning o'zi o'zgaradi."""
    if not mid: return send(uid, s, rows)
    return tg("editMessageText", chat_id=uid, message_id=mid, text=s, parse_mode="HTML",
              link_preview_options={"is_disabled": True}, reply_markup={"inline_keyboard": rows})

SOON2 = SEC2_PRICED
SEC2 = ("stars", "premium", "s_gift", "s_channel", "s_group", "s_code", "course")
STATUS = {"new": "kutilmoqda", "pending": "kutilmoqda", "in progress": "bajarilmoqda",
          "processing": "bajarilmoqda", "completed": "tugallangan", "canceled": "bekor qilingan",
          "partial": "qisman bajarilgan", "error": "bajarilmadi", "unknown": "tekshirilmoqda"}

def orders_menu(uid, mid=None):
    rows = [[btn(f"#{r['id']} — {r['name']}", "orders", f"o:{r['id']}")]
            for r in q("SELECT * FROM orders WHERE user=? ORDER BY id DESC LIMIT 10", uid)]
    show(uid, text("myorders" if rows else "noorders"), rows + [[B("back", "orders", "back1")]], mid)

def order_view(uid, oid, mid):
    o = one("SELECT * FROM orders WHERE id=? AND user=?", oid, uid)
    if not o: return {}
    s = (f"🧾 <b>Buyurtma #{o['id']}</b>\n\n📌 {esc(o['name'])}\n🆔 Xizmat ID: {o['sid']}\n"
         f"🔗 {esc(o['link'])}\n🔢 Miqdor: {o['qty']}\n💵 Narx: {money(o['cost'])}\n📅 Sana: {o['date']}\n"
         f"📊 Holat: <b>{STATUS.get(o['status'].lower(), esc(o['status']))}</b>")
    return show(uid, s, [[B("refresh", "orders", f"r:{oid}")], [B("back", "orders", "ol")]], mid)

def main_menu(uid, mid=None):
    items = [B(k, "main", k) for k in ("services", "topup", "balance", "orders", "nft", "wallet") if on(k)]
    link = get("proof_link")
    if on("proof"):
        items.append(B("proof", "main", url=link) if link else B("proof", "main", "proof"))
    extra = [B(k, "main", k) for k in ("support", "sec2") if on(k)]
    season = SEASONS.get(get("season"))
    note = f"\n\nBotimiz {season[2]} dizaynda turibdi" if season else ""
    show(uid, text("start") + note, pairs(items) + ([extra] if extra else []), mid)

def missing(uid):
    out = []
    for c in q("SELECT * FROM chans"):
        r = tg("getChatMember", chat_id=c["chat"], user_id=uid)
        if r.get("ok") and r["result"]["status"] in ("member", "administrator", "creator"): continue
        if c["req"] and one("SELECT 1 FROM reqs WHERE chat=? AND user=?", c["chat"], uid): continue
        out.append(c)
    return out

def subscribed(uid):
    need = missing(uid) if uid != ADMIN else []
    if need:
        rows = [[btn(f"📢 Kanal {i}", "sub", url=c["link"])] for i, c in enumerate(need, 1)]
        send(uid, text("sub"), rows + [[B("check", "sub", "check")]])
    return not need

# ---------- Admin ----------
def admin_menu():
    items = [("🔤 Tugma matnlari", "a:btns"), ("📝 Bot xabarlari", "a:msgs"),
             ("💵 Narx qo‘yish", "a:price"), ("🔄 API’dan yangilash", "a:sync"),
             ("📢 Majburiy obuna", "a:sub:0"), ("🔐 Zayavkali obuna", "a:sub:1"),
             ("🗑 Kanal o‘chirish", "a:chans"), ("✅ Isbot kanal", "a:proof"),
             ("💳 Karta raqami", "a:card"), ("🎁 Gift narxlari", "a:gifts"),
             ("📨 Xabar yuborish", "a:cast"), ("🔘 Tugmalar on/off", "a:toggle"),
             ("🧾 Tasdiqlangan pullar", "a:history"), ("📊 Statistika", "a:stats"),
             ("🏆 Eng faol haridor", "a:top"), ("📂 Ikkinchi bo‘lim", "a:shop"),
             ("🎨 Fasl dizayni", "a:season"), ("🖌 Ranglarni o‘zgartirish", "a:color"), ("🌐 Til o‘zgartirish", "a:lang")]
    send(ADMIN, "⚙️ <b>Admin panel</b>" + (" (TEST rejim)" if TEST else ""),
         pairs([btn(t, "admin", d) for t, d in items]))

state = {}

def back_admin():
    return [[B("back", "admin", "a:home")]]

def ask(uid, prompt, *st):
    state[uid] = st
    admin = uid == ADMIN and st[0] not in ("link", "qty", "amount", "shot", "support", "starsq", "giftq", "target")
    send(uid, prompt, back_admin() if admin else [[B("back", None, "home")]])

def broadcast(chat, mid):
    ok = 0
    for u in q("SELECT id FROM users"):
        ok += bool(tg("copyMessage", chat_id=u["id"], from_chat_id=chat, message_id=mid).get("ok"))
        time.sleep(0.05)
    send(ADMIN, f"📨 Yuborildi: {ok}")

def admin_cb(d):
    p = d.split(":")
    a = p[1]
    if shop_admin(p): return
    if a == "lang":
        if len(p) > 2 and p[2] in LANGS:
            set_lang("alang", p[2]); return admin_menu()
        send(ADMIN, "🌐 Admin panel tilini tanlang:",
             [[btn(("✅ " if lang_of("alang") == k else "") + v, "admin", "a:lang:" + k)] for k, v in LANGS.items()] + back_admin())
        return
    if a == "home": admin_menu()
    elif a == "season":
        if len(p) > 2: put("season", p[2])
        cur = get("season")
        rows = [[btn(("✅ " if cur == k else "") + v[0], "admin", "a:season:" + k)] for k, v in SEASONS.items()]
        rows.append([btn(("" if cur in SEASONS else "✅ ") + "Dizaynsiz", "admin", "a:season:off")])
        send(ADMIN, "🎨 Fasl dizaynini tanlang:", rows + back_admin())
    elif a == "color":
        if len(p) == 2:
            send(ADMIN, "Qaysi menyu rangi?", pairs([btn(v[0], k, "a:color:" + k) for k, v in GROUPS.items()]) + back_admin())
        else:
            if len(p) > 3:
                put("colors", {**get("colors", {}), p[2]: p[3]})
            send(ADMIN, f"🖌 {GROUPS[p[2]][0]} — rangni tanlang:",
                 pairs([btn(v, k, f"a:color:{p[2]}:{k}") for k, v in COLORS.items()]) +
                 [[btn("Namuna: hozirgi rang", p[2], "a:color:" + p[2])], [B("back", "admin", "a:color")]])
    elif a == "sp":
        if len(p) > 2:
            return ask(ADMIN, f"{BTN[p[2]]} narxini so‘mda yozing (0 — narxni olib tashlash):", "sp", p[2])
        prices = get("sec2_prices", {})
        send(ADMIN, "2-bo‘lim narxlari:", [[btn(BTN[k] + (f" — {money(prices[k])}" if prices.get(k) else ""), "admin", "a:sp:" + k)]
             for k in SEC2_PRICED] + back_admin())
    elif a == "btns":
        send(ADMIN, "Qaysi tugma?", pairs([btn(get("b:"+k, {"text": v})["text"], "admin", "a:eb:"+k) for k, v in BTN.items()]) + back_admin())
    elif a == "msgs":
        send(ADMIN, "Qaysi xabar?", pairs([btn(k, "admin", "a:em:"+k) for k in MSG]) + back_admin())
    elif a == "eb":
        ask(ADMIN, "Yangi tugma matnini yuboring (premium emoji mumkin):", "btn", p[2])
    elif a == "em":
        ask(ADMIN, "Hozirgi ko‘rinishi:\n\n" + text(p[2]) + "\n\n———\nYangi matnni yuboring. {qavsdagi} so‘zlarni saqlang:\n<code>" + esc(" ".join(re.findall(r"\{\w+\}", MSG[p[2]])) or "yo‘q") + "</code>", "msg", p[2])
    elif a == "price":
        ask(ADMIN, "Har qatorga: <code>xizmat_ID narx</code> (1000 tasi, so‘mda)\nMasalan:\n117 15000\n188 9000\n\nID lar xizmat tugmasida ko‘rinadi.", "price")
    elif a == "sync":
        try: send(ADMIN, f"✅ API’dan {sync()} ta xizmat olindi.", back_admin())
        except Exception as e: send(ADMIN, "❌ API xatosi: " + esc(str(e)), back_admin())
    elif a == "sub":
        ask(ADMIN, "Botni kanalga admin qiling, so‘ng kanalni yuboring:\n@username yoki -100... ID", "chan", int(p[2]))
    elif a == "chans":
        send(ADMIN, "O‘chirish uchun bosing:", [[btn(c["chat"], "admin", "a:del:"+c["chat"])] for c in q("SELECT * FROM chans")] + back_admin())
    elif a == "del":
        q("DELETE FROM chans WHERE chat=?", p[2]); send(ADMIN, "🗑 O‘chirildi", back_admin())
    elif a == "proof": ask(ADMIN, "Botni isbot kanalga admin qiling va @username yuboring:", "proof")
    elif a == "card": ask(ADMIN, "Karta raqamini yuboring:", "card")
    elif a == "gifts": ask(ADMIN, "Gift narxlari ro‘yxatini to‘liq yuboring:", "gifts")
    elif a == "cast": ask(ADMIN, "Hammaga yuboriladigan xabarni yuboring:", "cast")
    elif a == "toggle":
        if len(p) > 2:
            off = set(get("off", [])); off ^= {p[2]}; put("off", list(off))
        keys = ["services","topup","balance","orders","nft","wallet","proof","card","gift","support","sec2",*SEC2, *PLATFORMS]
        send(ADMIN, "Bosib yoqing / o‘chiring:", pairs([btn(("✅ " if on(k) else "❌ ") + BTN[k], "admin", "a:toggle:"+k) for k in keys]) + back_admin())
    elif a == "history":
        rows = q("SELECT * FROM pays WHERE status='ok' ORDER BY id DESC LIMIT 30")
        send(ADMIN, "\n".join(f"#{r['id']} | <code>{r['user']}</code> | {r['method']} | {money(r['amount'])} | {r['date']}" for r in rows) or "Bo‘sh", back_admin())
    elif a == "stats":
        s = one("""SELECT (SELECT COUNT(*) FROM users) u, (SELECT COUNT(*) FROM orders) o,
            (SELECT COUNT(*) FROM orders WHERE status='Completed') d,
            (SELECT COALESCE(SUM(amount),0) FROM pays WHERE status='ok') p""")
        send(ADMIN, f"📊 Foydalanuvchilar: {s['u']}\n📦 Buyurtmalar: {s['o']}\n✅ Bajarilgan: {s['d']}\n💰 Tasdiqlangan: {money(s['p'])}", back_admin())
    elif a == "top":
        rows = q("""SELECT user, COUNT(*) n, SUM(cost) s FROM orders WHERE status NOT IN ('Canceled','Error')
            GROUP BY user ORDER BY s DESC LIMIT 10""")
        send(ADMIN, "🏆 Eng faol haridorlar:\n" + "\n".join(f"{i}. <code>{r['user']}</code> — {r['n']} ta, {money(r['s'])}" for i, r in enumerate(rows, 1)), back_admin())
    elif a in ("ok", "no"):
        pay = one("SELECT * FROM pays WHERE id=?", int(p[2]))
        new = "ok" if a == "ok" else "no"
        if q("UPDATE pays SET status=? WHERE id=? AND status='wait'", new, pay["id"]).rowcount:
            if a == "ok":
                q("UPDATE users SET bal=bal+? WHERE id=?", pay["amount"], pay["user"])
                send(pay["user"], text("approved", sum=money(pay["amount"])))
            else: send(pay["user"], text("rejected"))
            send(ADMIN, f"#{pay['id']}: " + ("✅ tasdiqlandi" if a == "ok" else "❌ rad etildi"))
    elif a == "reply":
        ask(ADMIN, "Javobingizni yozing:", "reply", int(p[2]))
    elif a == "amt":
        ask(ADMIN, "To‘g‘ri summani yozing:", "amt", int(p[2]))

# ---------- Do'kon: stars, gift, kurs, kod ----------
KINDS = {"course": "Kurs", "code": "Bot kodi", "gift": "Gift", "stars": "Stars"}
MENU_KEY = {"course": "course", "code": "s_code", "gift": "s_gift", "stars": "stars"}
STARS = (50, 100, 150, 200, 250, 300, 400, 500)
STARS_MORE = (750, 1000, 1500, 2000, 2500, 3000, 5000, 10000)

def seed():
    if get("seeded"): return
    for kind, name, price, mn in (
            ("course", "🇬🇧 Ingliz tili kursi", None, 1), ("course", "🐍 Python kursi", None, 1),
            ("course", "🇷🇺 Rus tili kursi", None, 1), ("code", "🤖 SMM bot kodi", None, 1),
            ("code", "⭐ Stars sotuvchi bot kodi", None, 1), ("gift", "🧸 Ayiqcha", 4000, 4),
            ("gift", "❤️ Yurakcha", 4000, 4), ("gift", "🎁 Box", 7000, 2), ("gift", "💐 50 talik gift", 12500, 1)):
        q("INSERT INTO items(kind,name,price,mn) VALUES(?,?,?,?)", kind, name, price, mn)
    put("seeded", True)

def item(iid):
    return one("SELECT * FROM items WHERE id=?", iid)

def item_btn(x, style, data):
    label = x["name"] + (f" — {money(x['price'])}" if x["price"] is not None else "")
    return btn(label, style, data, **({"icon_custom_emoji_id": x["icon"]} if x["icon"] else {}))

def to_sec2():
    return [B("back", "sec2", "sec2")]

def shop_menu(uid, kind):
    rows = [[item_btn(x, "sec2", f"i:{x['id']}")] for x in q("SELECT * FROM items WHERE kind=? ORDER BY id", kind)]
    send(uid, text("shop_" + kind), rows + [to_sec2()])

def owned(uid, iid):
    return one("SELECT 1 AS x FROM sales WHERE user=? AND item=? AND status='done'", uid, iid)

def deliver(uid, x):
    if x["kind"] == "course":
        return send(uid, f"🎓 {esc(x['name'])}\n🔗 {esc(x['link'])}").get("ok")
    return tg("sendDocument", chat_id=uid, document=x["file"], caption="💻 " + x["name"]).get("ok")

def item_view(uid, x):
    if x["kind"] == "code":
        photos = json.loads(x["photos"] or "[]")
        for p in photos[:10]:
            tg("sendPhoto", chat_id=uid, photo=p)
        if photos: ctx.cur = None   # karta rasmlar ostida chiqsin
    s = f"<b>{esc(x['name'])}</b>\n\n{x['descr'] or ''}"
    if x["price"] is not None: s += f"\n\n💵 Narxi: {money(x['price'])}"
    send(uid, s, [[B("buy", "sec2", f"bi:{x['id']}")], [B("back", "sec2", MENU_KEY[x['kind']])]])

def confirm_buy(uid, kind, iid, title, qty, cost, target):
    state[uid] = ("buy", kind, iid, title, qty, cost, target)
    s = f"🧾 <b>{esc(title)}</b>\n🔢 {qty}\n" + (f"👤 {esc(target)}\n" if target else "") + f"💵 {money(cost)}"
    send(uid, s, [[B("confirm", "sec2", "buy")], to_sec2()])

def buy(uid):
    st = state.get(uid)
    if not st or st[0] != "buy": return
    state.pop(uid)
    _, kind, iid, title, qty, cost, target = st
    if not q("UPDATE users SET bal=bal-? WHERE id=? AND bal>=?", cost, uid, cost).rowcount:
        return send(uid, text("nomoney"), [[B("topup", "main", "topup")], to_sec2()])
    auto = kind in ("course", "code")
    sid = q("INSERT INTO sales(user,kind,item,title,qty,cost,target,status,date) VALUES(?,?,?,?,?,?,?,?,?) RETURNING id",
            uid, kind, iid, title, qty, cost, target, "done" if auto else "wait", now())[0]["id"]
    if auto and not deliver(uid, item(iid)):
        q("UPDATE sales SET status='canceled' WHERE id=?", sid)
        q("UPDATE users SET bal=bal+? WHERE id=?", cost, uid)
        return send(uid, text("failed"), [to_sec2()])
    send(uid, text("bought" if auto else "queued", id=sid), [to_sec2()])
    if auto: proof(uid, title, cost, now())
    u = one("SELECT username FROM users WHERE id=?", uid)
    send(ADMIN, f"🛒 <b>Yangi sotuv #{sid}</b>\n👤 <code>{uid}</code> @{u['username'] or '-'}\n📦 {esc(title)}\n"
                f"🔢 {qty}\n💵 {money(cost)}" + (f"\n🎯 Kimga: {esc(target)}" if target else ""),
         None if auto else [[btn("✅ Bajarildi", "admin", f"a:sd:{sid}"), btn("❌ Bekor (pul qaytadi)", "admin", f"a:sx:{sid}")]])

def shop_cb(uid, d, p):
    if d in ("course", "s_code"):
        shop_menu(uid, {"course": "course", "s_code": "code"}[d])
    elif p[0] in ("i", "bi"):
        x = item(int(p[1]))
        if not x or x["kind"] == "gift" or not on(MENU_KEY[x["kind"]]): return True
        ready = x["price"] is not None and (x["kind"] != "course" or x["link"]) and (x["kind"] != "code" or x["file"])
        if p[0] == "i": item_view(uid, x)
        elif owned(uid, x["id"]): deliver(uid, x)   # avval olgan bo'lsa qayta pul yechilmaydi
        elif ready: confirm_buy(uid, x["kind"], x["id"], x["name"], 1, x["price"], "")
        else: send(uid, text("notready"), [to_sec2()])
    elif d == "buy": buy(uid)
    else: return False
    return True

def shop_input(uid, m):
    kind, *a = state[uid]
    s = (m.get("text") or "").strip()
    num = int(s.replace(" ", "")) if re.fullmatch(r"\d[\d ]{0,8}", s) else 0
    if kind == "chlink" and uid == ADMIN:
        if not re.fullmatch(r"(https://t\.me/|@)[\w+/-]{4,}", s): send(uid, "⚠️ @username yoki https://t.me/... yuboring.")
        else:
            put("ch:" + a[0], "https://t.me/" + s[1:] if s.startswith("@") else s); state.pop(uid)
            send(uid, "✅ Saqlandi.", back_admin())
    elif uid == ADMIN and kind == "newitem":
        if not s: send(uid, "Nomini matn qilib yuboring.")
        else:
            iid = q("INSERT INTO items(kind,name,mn) VALUES(?,?,1) RETURNING id", a[0], s[:60])[0]["id"]
            state.pop(uid); item_admin(iid)
    elif uid == ADMIN and kind == "edit":
        iid, field = a
        if field == "photos":
            if not m.get("photo"): return send(uid, "Rasm yuboring.") and True
            x = item(iid)
            photos = json.loads(x["photos"] or "[]") + [m["photo"][-1]["file_id"]]
            q("UPDATE items SET photos=? WHERE id=?", json.dumps(photos[-10:]), iid)
            send(uid, f"🖼 {len(photos[-10:])} ta rasm. Yana yuboring yoki Orqaga bosing.", [[btn("⬅️ Orqaga", "admin", f"a:it:{iid}")]])
            return True
        value = None
        if field == "file": value = m.get("document", {}).get("file_id")
        elif field in ("price", "mn"): value = num if num or (field == "price" and s == "0") else None
        elif field == "link": value = s if s.startswith("https://") or s.startswith("http://") else None
        elif field == "descr" and s: value = to_html(m["text"], m.get("entities", []))
        elif field == "name" and s:
            v = button_value(m); value = v["text"]
            q("UPDATE items SET icon=? WHERE id=?", v.get("icon"), iid)
        if value is None: send(uid, "⚠️ Noto‘g‘ri, qayta yuboring.")
        else:
            q(f"UPDATE items SET {field}=? WHERE id=?", value, iid)
            state.pop(uid); item_admin(iid)
    else: return False
    return True

def item_admin(iid):
    x = item(iid)
    if not x: return
    fields = [("✏️ Nomi", "name"), ("💵 Narxi", "price")]
    fields += {"course": [("📝 Ma’lumot", "descr"), ("🔗 Havola", "link")],
               "code": [("📝 Ma’lumot", "descr"), ("🖼 Rasm qo‘shish", "photos"), ("📁 Fayl", "file")],
               "gift": [("🔢 Minimum", "mn")]}[x["kind"]]
    s = f"<b>{esc(x['name'])}</b>\n💵 {money(x['price']) if x['price'] is not None else 'narx yo‘q'}"
    if x["kind"] == "course": s += f"\n🔗 {esc(x['link'] or 'havola yo‘q')}"
    if x["kind"] == "code": s += f"\n📁 {'fayl bor' if x['file'] else 'fayl yo‘q'}, 🖼 {len(json.loads(x['photos'] or '[]'))} ta rasm"
    if x["kind"] == "gift": s += f"\n🔢 Minimum: {x['mn']} ta"
    rows = pairs([btn(t, "admin", f"a:ie:{iid}:{f}") for t, f in fields])
    if x["kind"] == "code": rows.append([btn("🧹 Rasmlarni tozalash", "admin", f"a:ic:{iid}")])
    rows.append([btn("🗑 O‘chirish", "admin", f"a:id:{iid}")])
    send(ADMIN, s, rows + [[btn("⬅️ Orqaga", "admin", "a:il:" + x["kind"])]])

def item_list(kind):
    rows = [[item_btn(x, "admin", f"a:it:{x['id']}")] for x in q("SELECT * FROM items WHERE kind=? ORDER BY id", kind)]
    rows.append([btn("➕ Qo‘shish", "admin", "a:in:" + kind)])
    send(ADMIN, KINDS[kind] + " ro‘yxati:", rows + [[btn("⬅️ Orqaga", "admin", "a:shop")]])

def shop_admin(p):
    a = p[1]
    if a == "shop":
        items = [("⭐ Stars kanali", "a:ch:stars"), ("🎓 Kurslar", "a:il:course"), ("💻 Kodlar", "a:il:code"),
                 ("🎁 Gift kanali", "a:ch:s_gift"), ("💵 Boshqa narxlar", "a:sp"), ("🧾 Sotuvlar tarixi", "a:sales")]
        send(ADMIN, "📂 <b>Ikkinchi bo‘lim</b>", pairs([btn(t, "admin", d) for t, d in items]) + back_admin())
    elif a == "ch": ask(ADMIN, "Kanalni yuboring (@username yoki https://t.me/...):", "chlink", p[2])
    elif a == "il": item_list(p[2])
    elif a == "it": item_admin(int(p[2]))
    elif a == "in": ask(ADMIN, "Yangi mahsulot nomini yozing:", "newitem", p[2])
    elif a == "ie":
        hint = {"name": "Nomini yuboring (premium emoji mumkin):", "price": "Narxini yozing (so‘mda):",
                "mn": "Minimum sonini yozing:", "descr": "Ma’lumot matnini yuboring:", "link": "Havolani yuboring (https://...):",
                "file": "Kod faylini yuboring (hujjat sifatida):", "photos": "Rasmlarni yuboring:"}
        ask(ADMIN, hint[p[3]], "edit", int(p[2]), p[3])
    elif a == "ic":
        q("UPDATE items SET photos=NULL WHERE id=?", int(p[2])); item_admin(int(p[2]))
    elif a == "id":
        x = item(int(p[2]))
        if x:
            q("DELETE FROM items WHERE id=?", x["id"]); item_list(x["kind"])
    elif a == "sales":
        rows = q("SELECT * FROM sales ORDER BY id DESC LIMIT 25")
        mark = {"done": "✅", "wait": "⏳", "canceled": "❌"}
        s = "\n".join(f"{mark[r['status']]} #{r['id']} <code>{r['user']}</code> {esc(r['title'])} ×{r['qty']} — {money(r['cost'])} {r['target']} | {r['date']}" for r in rows)
        send(ADMIN, s[:3800] or "Bo‘sh", [[btn("⬅️ Orqaga", "admin", "a:shop")]])
    elif a in ("sd", "sx"):
        r = one("SELECT * FROM sales WHERE id=?", int(p[2]))
        if r and q("UPDATE sales SET status=? WHERE id=? AND status='wait'", "done" if a == "sd" else "canceled", r["id"]).rowcount:
            if a == "sd":
                send(r["user"], text("delivered", id=r["id"]))
                proof(r["user"], f"{r['title']} — {r['qty']} ta", r["cost"], r["date"])
            else:
                q("UPDATE users SET bal=bal+? WHERE id=?", r["cost"], r["user"])
                send(r["user"], text("failed"))
            send(ADMIN, f"#{r['id']}: " + ("✅ bajarildi" if a == "sd" else "❌ bekor, pul qaytarildi"))
    else: return False
    return True

# ---------- Kiritilgan matnlar ----------
def button_value(m):
    s = m["text"].strip()
    e = next((e for e in m.get("entities", []) if e["type"] == "custom_emoji"), None)
    if not e: return {"text": s[:60]}
    raw = m["text"].encode("utf-16-le")
    rest = raw[:e["offset"]*2] + raw[(e["offset"]+e["length"])*2:]
    return {"text": rest.decode("utf-16-le").strip() or "•", "icon": e["custom_emoji_id"]}

def on_input(uid, m):
    if shop_input(uid, m): return
    st = state[uid]; kind = st[0]
    s = (m.get("text") or "").strip()
    ents = m.get("entities", [])
    num = int(s.replace(" ", "")) if re.fullmatch(r"\d[\d ]{0,11}", s) else 0

    if kind == "link":
        if not s or len(s) > 300: return
        sv = one("SELECT * FROM services WHERE id=?", st[1])
        return ask(uid, text("qty", min=sv["mn"], max=sv["mx"]), "qty", st[1], s)
    if kind == "qty":
        sv = one("SELECT * FROM services WHERE id=?", st[1])
        if not sv["mn"] <= num <= sv["mx"] or sv["price"] is None:
            return send(uid, text("badnum"))
        cost = math.ceil(sv["price"] * num / 1000)
        state[uid] = ("confirm", st[1], st[2], num, cost)
        return send(uid, text("confirm", name=esc(sv["name"]), link=esc(st[2]), qty=num, price=money(cost)),
                    [[B("confirm", "main", "confirm")], [B("back", "main", "home")]])
    if kind == "amount":
        if not num: return send(uid, text("badnum"))
        return ask(uid, text("shot"), "shot", st[1], num)
    if kind == "shot":
        photo = m.get("photo")
        if not photo: return send(uid, text("shot"))
        pid = q("INSERT INTO pays(user,method,amount,status,date) VALUES(?,?,?,'wait',?) RETURNING id", uid, st[1], st[2], now())[0]["id"]
        state.pop(uid)
        tg("sendPhoto", chat_id=ADMIN, photo=photo[-1]["file_id"], parse_mode="HTML",
           caption=f"💰 To‘lov #{pid}\n👤 <code>{uid}</code> @{m['from'].get('username','-')}\n{st[1]}: {money(st[2])}",
           reply_markup={"inline_keyboard": [[btn("✅ Tasdiqlash", "admin", f"a:ok:{pid}"), btn("❌ Rad etish", "admin", f"a:no:{pid}")],
                                             [btn("✏️ Summani o‘zgartirish", "admin", f"a:amt:{pid}")]]})
        return send(uid, text("wait"))

    if kind == "support":
        state.pop(uid)
        send(ADMIN, f"🆘 Murojaat: <code>{uid}</code> @{m['from'].get('username') or '-'}")
        tg("copyMessage", chat_id=ADMIN, from_chat_id=uid, message_id=m["message_id"],
           reply_markup={"inline_keyboard": [[btn("✍️ Javob berish", "admin", f"a:reply:{uid}")]]})
        return send(uid, text("sent"), [[B("back", "main", "home")]])

    if uid != ADMIN: return
    if kind == "reply":
        state.pop(uid)
        r = tg("copyMessage", chat_id=st[1], from_chat_id=uid, message_id=m["message_id"])
        return send(uid, "✅ Javob yuborildi." if r.get("ok") else "❌ Yuborilmadi.")
    if kind == "cast":
        state.pop(uid)
        return threading.Thread(target=broadcast, args=(uid, m["message_id"]), daemon=True).start()
    if not s: return send(uid, "Matn yuboring.")
    if kind == "btn":
        v = button_value(m)
        put("b:" + st[1], v)
    elif kind == "msg":
        lead = len(m["text"]) - len(m["text"].lstrip())
        new = to_html(m["text"], ents) if not lead else to_html(m["text"], ents).strip()
        if not send(uid, new).get("ok"): return send(uid, "❌ Matnda xato, saqlanmadi.")
        put("m:" + st[1], new)
    elif kind == "price":
        n = 0
        for line in s.splitlines():
            x = re.fullmatch(r"\s*(\d+)\s+(\d+(?:\.\d+)?)\s*", line)
            if x: n += q("UPDATE services SET price=? WHERE id=?", float(x[2]), int(x[1])).rowcount
        send(uid, f"{n} ta xizmatga narx qo‘yildi.")
    elif kind in ("chan", "proof"):
        r = tg("getChat", chat_id=s)
        if not r.get("ok"): return send(uid, "❌ Kanal topilmadi.")
        chat = str(r["result"]["id"]); name = r["result"].get("username")
        req = st[1] if kind == "chan" else 0
        link = f"https://t.me/{name}" if name and not req else None
        if not link:
            inv = tg("createChatInviteLink", chat_id=chat, creates_join_request=bool(req))
            if not inv.get("ok"): return send(uid, "❌ Botni kanalga admin qiling.")
            link = inv["result"]["invite_link"]
        if kind == "chan": q("INSERT INTO chans VALUES(?,?,?) ON CONFLICT(chat) DO UPDATE SET link=excluded.link, req=excluded.req", chat, link, req)
        else: put("proof_chat", chat); put("proof_link", link)
    elif kind == "card": put("card", s)
    elif kind == "gifts": put("gifts", to_html(m["text"], ents))
    elif kind == "sp":
        if not re.fullmatch(r"\d[\d ]{0,11}", s): return send(uid, text("badnum"))
        put("sec2_prices", {**get("sec2_prices", {}), st[1]: num})
    elif kind == "amt":
        if not num: return send(uid, text("badnum"))
        q("UPDATE pays SET amount=? WHERE id=? AND status='wait'", num, st[1])
        state.pop(uid)
        return send(uid, f"To‘lov #{st[1]}: {money(num)}",
                    [[btn("✅ Tasdiqlash", "admin", f"a:ok:{st[1]}"), btn("❌ Rad etish", "admin", f"a:no:{st[1]}")]])
    state.pop(uid)
    send(uid, "✅ Saqlandi.")

# ---------- Foydalanuvchi tugmalari ----------
def place_order(uid):
    st = state.get(uid)
    if not st or st[0] != "confirm": return
    state.pop(uid)
    _, sid, link, qty, cost = st
    sv = one("SELECT * FROM services WHERE id=?", sid)
    if not q("UPDATE users SET bal=bal-? WHERE id=? AND bal>=?", cost, uid, cost).rowcount:
        return send(uid, text("nomoney"), [[B("topup", "main", "topup")]])
    oid = q("INSERT INTO orders(user,sid,name,link,qty,cost,status,date) VALUES(?,?,?,?,?,?,'New',?) RETURNING id",
            uid, sid, sv["name"], link, qty, cost, now())[0]["id"]
    try:
        r = {"order": "TEST"} if TEST else api("add", service=sid, link=link, quantity=qty)
    except Exception as e:  # buyurtma ketgan bo'lishi mumkin, pul avtomatik qaytarilmaydi
        q("UPDATE orders SET status='Unknown' WHERE id=?", oid)
        send(ADMIN, f"⚠️ #{oid}: API javob bermadi, panelda tekshiring. {esc(str(e))}")
        return send(uid, text("accepted", id=oid), [[B("back", "main", "home")]])
    if not r.get("order"):
        q("UPDATE orders SET status='Error' WHERE id=?", oid)
        q("UPDATE users SET bal=bal+? WHERE id=?", cost, uid)
        send(ADMIN, f"API xatosi #{oid}: {esc(str(r))}")
        return send(uid, text("failed"), [[B("back", "main", "home")]])
    q("UPDATE orders SET ext=? WHERE id=?", str(r["order"]), oid)
    u = one("SELECT username FROM users WHERE id=?", uid)
    send(ADMIN, f"🛒 <b>Yangi SMM buyurtma #{oid}</b>\n👤 <code>{uid}</code> @{u['username'] or '-'}\n"
                f"📦 {esc(sv['name'])}\n🔢 {qty}\n💵 {money(cost)}\n🔗 {esc(link)}")
    send(uid, text("accepted", id=oid), [[B("back", "main", "home")]])

def on_cb(c):
    mid = c.get("message", {}).get("message_id")
    keep = c["data"].startswith(("a:reply:", "a:amt:", "a:ok:", "a:no:", "a:sd:", "a:sx:"))
    ctx.cur = None if keep or not mid else (c["from"]["id"], mid)
    try:
        route(c)
    finally:
        ctx.cur = None

def route(c):
    uid, d = c["from"]["id"], c["data"]
    key = d if d in BTN else None
    mid = c.get("message", {}).get("message_id")
    if d in ("nft", "wallet", "proof", "stars", "s_gift", *SOON2):
        return tg("answerCallbackQuery", callback_query_id=c["id"], text="⏳ Hali tayyor emas" if d in (*SOON2, "stars", "s_gift") else re.sub("<[^>]+>", "", text("soon")), show_alert=True)
    if d.startswith("l:") and d[2:] in LANGS:
        tg("answerCallbackQuery", callback_query_id=c["id"])
        set_lang(f"lang:{uid}", d[2:]); state.pop(uid, None)
        if subscribed(uid): main_menu(uid, mid)
        return
    if d.startswith("r:"):
        o = one("SELECT * FROM orders WHERE id=? AND user=?", int(d[2:]), uid)
        if o: refresh(o)
        r = order_view(uid, int(d[2:]), mid)
        note = "✅ Yangilandi" if r.get("ok") else "Holat o‘zgarmagan"
        return tg("answerCallbackQuery", callback_query_id=c["id"], text=note)
    tg("answerCallbackQuery", callback_query_id=c["id"])
    if d.startswith("a:"):
        if uid == ADMIN: state.pop(uid, None); admin_cb(d)
        return
    if not subscribed(uid) or (key and not on(key)): return
    p = d.split(":")
    if d not in ("confirm", "buy"): state.pop(uid, None)
    if shop_cb(uid, d, p): return
    if d in ("home", "check"): main_menu(uid)
    elif d == "confirm": place_order(uid)
    elif d == "services":
        items = [B(k, st, "p:"+k) for k, st in PLATFORMS.items() if on(k)]
        send(uid, text("services"), pairs(items) + [[B("back", "services", "home")]])
    elif p[0] == "p" and on(p[1]):
        st = PLATFORMS[p[1]]
        cats = q("SELECT DISTINCT c.id,c.name FROM cats c JOIN services s ON s.cat=c.id WHERE s.active=1 ORDER BY c.id")
        rows = [[btn(x["name"], st, f"c:{x['id']}:0")] for x in cats if platform(x["name"]) == p[1]]
        send(uid, text("cats"), rows + [[B("back", st, "services")]])
    elif p[0] == "c":
        cat = one("SELECT * FROM cats WHERE id=?", int(p[1])); plat = platform(cat["name"])
        st, page = PLATFORMS[plat], int(p[2])
        sv = q("SELECT * FROM services WHERE cat=? AND active=1 ORDER BY id", cat["id"])
        rows = []
        for x in sv[page*8:page*8+8]:
            price = f" — {money(x['price'])}" if x["price"] is not None else ""
            rows.append([btn(f"{x['id']}. {x['name']}{price}", st, f"s:{x['id']}")])
        nav = []
        if page: nav.append(btn("◀️", st, f"c:{cat['id']}:{page-1}"))
        if len(sv) > (page+1)*8: nav.append(btn("▶️", st, f"c:{cat['id']}:{page+1}"))
        send(uid, text("list"), rows + ([nav] if nav else []) + [[B("back", st, "p:"+plat)]])
    elif p[0] == "s":
        x = one("SELECT * FROM services WHERE id=? AND active=1", int(p[1]))
        if not x: return
        if x["price"] is None: return send(uid, text("noprice"), [[B("back", "services", "services")]])
        ask(uid, text("service", name=esc(x["name"]), price=money(x["price"]), min=x["mn"], max=x["mx"]), "link", x["id"])
    elif d == "balance":
        bal = one("SELECT bal FROM users WHERE id=?", uid)["bal"]
        send(uid, text("balance", id=uid, bal=money(bal)), [[B("topup", "main", "topup")], [B("back", "main", "home")]])
    elif d == "orders": orders_menu(uid)
    elif d == "ol": orders_menu(uid, mid)
    elif p[0] == "o": order_view(uid, int(p[1]), mid)
    elif d == "back1": main_menu(uid, mid)
    elif d == "sec2":
        prices, items = get("sec2_prices", {}), []
        for k in SEC2:
            if not on(k): continue
            link = get("ch:" + k) if k in ("stars", "s_gift") else None
            b = B(k, "sec2", url=link) if link else B(k, "sec2", k)
            if prices.get(k): b["text"] += " — " + money(prices[k])
            items.append(b)
        show(uid, text("sec2"), pairs(items) + [[B("back", "sec2", "back1")]], mid)
    elif d == "support": ask(uid, text("support"), "support")
    elif d == "topup":
        rows = [[B(k, "main", k)] for k in ("card", "gift") if on(k)]
        send(uid, text("topup"), rows + [[B("back", "main", "home")]])
    elif d == "card":
        card = get("card", "")
        rows = [[B("copy", "main", copy_text={"text": card})], [B("paid", "main", "pay:Karta")]] if card else []
        send(uid, text("card", card=esc(card or "hali kiritilmagan")), rows + [[B("back", "main", "topup")]])
    elif d == "gift":
        gifts = get("gifts", "🧸 Ayiqcha — 2500\n❤️ Yurakcha — 2500")
        send(uid, text("gift", gifts=gifts), [[B("gifted", "gift", "pay:Gift")], [B("back", "gift", "topup")]])
    elif p[0] == "pay": ask(uid, text("amount"), "amount", p[1])

def handle(u):
    if "chat_join_request" in u:
        r = u["chat_join_request"]
        return q("INSERT INTO reqs VALUES(?,?) ON CONFLICT DO NOTHING", str(r["chat"]["id"]), r["from"]["id"])
    x = u.get("message") or u.get("callback_query")
    if not x: return
    user = x["from"]
    ctx.user = user["id"]
    chat = x.get("chat") or x.get("message", {}).get("chat", {})
    if chat.get("type") != "private": return
    q("INSERT INTO users(id) VALUES(?) ON CONFLICT DO NOTHING", user["id"])
    q("UPDATE users SET username=? WHERE id=?", user.get("username"), user["id"])
    if "data" in x: return on_cb(x)
    uid, s = user["id"], x.get("text", "")
    if s.startswith("/start"):
        state.pop(uid, None)
        if get(f"lang:{uid}") is None: pick_language(uid)   # faqat birinchi marta
        elif subscribed(uid): main_menu(uid)
    elif s.startswith("/lang"):
        state.pop(uid, None)
        pick_language(uid)
    elif s == "/admin" and uid == ADMIN:
        state.pop(uid, None); admin_menu()
    elif uid in state and subscribed(uid): on_input(uid, x)

# ---------- Holatni tekshirish va isbot kanal ----------
def proof(uid, order, cost, date, note=""):
    chat = get("proof_chat")
    if not chat: return
    u = one("SELECT username FROM users WHERE id=?", uid)
    who = "@" + u["username"] if u["username"] else "ID " + str(uid)[:4] + "***"
    r = send(chat, note + text("proof", user=who, order=esc(order), price=money(cost), date=date),
             [[B("gobot", "main", url=f"https://t.me/{BOT}?start=proof")]])
    if not r.get("ok"):
        send(ADMIN, f"⚠️ Isbot kanalga yuborilmadi: {esc(r.get('description', ''))}")

def post_proof(o):
    proof(o["user"], f"{o['name']} — {o['qty']} ta", o["cost"], o["date"],
          "🧪 <b>TEST buyurtma</b>\n" if o["ext"] == "TEST" else "")

def watcher():
    while True:
        time.sleep(60)
        try:
            todo = q("SELECT * FROM orders WHERE status NOT IN ('Completed','Canceled','Partial','Error','Unknown') AND ext IS NOT NULL")
        except Exception as e:
            print("watcher", e); continue
        for o in todo:
            refresh(o)

FINAL = ("Completed", "Canceled", "Partial", "Error", "Unknown")

def refresh(o):
    if o["status"] in FINAL or not o["ext"]: return
    try:
        r = {"status": "Completed"} if o["ext"] == "TEST" else api("status", order=o["ext"])
        st = r.get("status")
        if not st: return
        if st.lower() in ("canceled", "cancelled"): st = "Canceled"
        # holatni faqat bitta oqim o'zgartira oladi (avto tekshiruv yoki Yangilash)
        if not q("UPDATE orders SET status=? WHERE id=? AND status=?", st, o["id"], o["status"]).rowcount: return
        if st == o["status"]: return
        if st == "Completed":
            send(o["user"], text("done", id=o["id"])); post_proof(o)
        elif st in ("Canceled", "Partial"):
            part = 1 if st == "Canceled" else min(1, float(r.get("remains", 0)) / o["qty"])
            back = int(o["cost"] * part)
            q("UPDATE users SET bal=bal+? WHERE id=?", back, o["user"])
            send(o["user"], text("failed") if st == "Canceled" else f"↩️ #{o['id']}: {money(back)} qaytarildi.")
    except Exception as e:
        print("refresh", o["id"], e)

class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
    do_HEAD = lambda self: (self.send_response(200), self.end_headers())
    def log_message(self, *a): pass

BOT = ""

def main():
    global BOT
    threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "10000"))), Health).serve_forever, daemon=True).start()
    print("baza:", "Supabase" if PG else "SQLite (deployda o'chadi)")
    seed()
    BOT = tg("getMe")["result"]["username"]
    tg("deleteWebhook")
    tg("setMyCommands", commands=[{"command": "start", "description": "Menyu"},
                                  {"command": "lang", "description": "Til / Язык / Language"}])
    try: print("xizmatlar:", sync())
    except Exception as e: print("sync:", e)
    threading.Thread(target=watcher, daemon=True).start()
    offset = 0
    while True:
        r = tg("getUpdates", offset=offset, timeout=50, allowed_updates=["message", "callback_query", "chat_join_request"])
        if not r.get("ok"): time.sleep(5); continue
        for u in r["result"]:
            offset = u["update_id"] + 1
            try: handle(u)
            except Exception as e: print("handle:", repr(e))

if __name__ == "__main__":
    main()
