import asyncio
import base64
import html
import io
import json
import logging
import os
import re
import secrets
import time
import uuid
import zipfile
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
import requests
from aiohttp import web
from google import genai
from google.genai import types
from google.genai.errors import APIError
from telegram import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ParseMode
from telegram.error import Forbidden, TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ==============================================================================
# 1. LOGGING VA KONFIGURATSIYA
# ==============================================================================
logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger("ai_builder_bot")

TELEGRAM_TOKEN = (os.getenv("TELEGRAM_TOKEN") or "").strip()
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or "").strip()
GEMINI_MODEL = (os.getenv("GEMINI_MODEL") or "gemini-2.5-flash").strip()
GEMINI_FALLBACK_MODEL = (os.getenv("GEMINI_FALLBACK_MODEL") or "gemini-2.5-flash-lite").strip()

GITHUB_TOKEN = (os.getenv("GITHUB_TOKEN") or "").strip()
GITHUB_USERNAME = (os.getenv("GITHUB_USERNAME") or "").strip()

RENDER_API_KEY = (os.getenv("RENDER_API_KEY") or "").strip()
RENDER_OWNER_ID = (os.getenv("RENDER_OWNER_ID") or "").strip()

PUBLIC_BASE_URL = (os.getenv("PUBLIC_BASE_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").strip().rstrip("/")
PORT = int(os.getenv("PORT") or "10000")
STATE_FILE = (os.getenv("BOT_STATE_FILE") or "bot_state.json").strip()
START_TIME = time.time()


def parse_admin_ids(raw: str) -> List[int]:
    ids: List[int] = []
    for part in (raw or "").replace(";", ",").split(","):
        cleaned = part.strip()
        if cleaned.isdigit():
            val = int(cleaned)
            if val not in ids:
                ids.append(val)
    return ids


ADMIN_IDS = parse_admin_ids(os.getenv("ADMIN_IDS") or "")


def is_admin(user_id: Optional[int]) -> bool:
    return bool(user_id is not None and user_id in ADMIN_IDS)


if not TELEGRAM_TOKEN:
    raise RuntimeError("TELEGRAM_TOKEN muhit o'zgaruvchisi kiritilmagan!")
if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY muhit o'zgaruvchisi kiritilmagan!")

genai_client = genai.Client(api_key=GEMINI_API_KEY)


# ==============================================================================
# 2. KO'P TILLI MATNLAR (UZ / RU / EN)
# ==============================================================================
TEXTS: Dict[str, Dict[str, str]] = {
    "uz": {
        "welcome": (
            "<b>Assalomu alaykum!</b> Men mukammal loyihalar va 24/7 Telegram botlar yaratuvchi AI yordamchiman.\n\n"
            "• Agar so‘rovingizda <b>Telegram bot</b> yaratish so‘ralsa — to‘liq ishlaydigan Telegram bot loyihasi tayyorlanadi.\n"
            "• Boshqa har qanday so‘rovda — kichik skriptdan tortib juda katta ko‘p faylli loyihagacha g‘oyangizga mos eng mukammal loyiha yaratiladi.\n\n"
            "G‘oyangizni batafsil yozing yoki pastdagi menyudan foydalaning."
        ),
        "btn_sample_bot": "🤖 Namuna 24/7 bot",
        "btn_lang": "🌐 Til",
        "btn_status": "🩺 Bot holati",
        "btn_stats": "📊 Statistika",
        "btn_broadcast": "📢 Xabar tarqatish",
        "btn_cancel": "❌ Bekor qilish",
        "choose_lang": "Tilni tanlang / Выберите язык / Choose language:",
        "lang_updated": "✅ Til o‘zgartirildi: <b>O‘zbek tili</b>",
        "banned_msg": "⛔ Siz axloqqa zid yoki noqonuniy loyiha so‘raganingiz sababli tizimdan <b>umrbod bloklandingiz</b>.",
        "admin_only": "⛔ Bu bo‘lim faqat administratorlar uchun.",
        "generating": "⚙️ Loyiha arxitekturasi tuzilmoqda va kod yozilmoqda. Biroz kuting...",
        "refining": "🔧 Mavjud loyiha so‘rovingiz asosida takomillashtirilmoqda...",
        "gen_failed": "❌ Loyiha yaratishda xatolik yuz berdi: {err}",
        "no_prev_project": "⚠️ Avval biror loyiha yarating, shundan so‘ng unga qo‘shimcha yoki o‘zgartirish kirita olasiz.",
        "broadcast_prompt": "📢 Barcha foydalanuvchilarga yuboriladigan xabar matnini yozing (bekor qilish uchun «❌ Bekor qilish» tugmasini bosing):",
        "broadcast_cancelled": "❎ Xabar tarqatish bekor qilindi.",
        "broadcast_done": "✅ Xabar tarqatish yakunlandi.\n• Yetkazildi: <b>{sent}</b>\n• Xato / bloklangan: <b>{failed}</b>",
        "setup_saved": "✅ Kalitlar saqlandi! Render’da 24/7 servis ishga tushirildi: <a href=\"{url}\">{url}</a>",
        "setup_render_err": "⚠️ Kalitlar saqlandi, lekin Render API javobida ogohlantirish chiqdi: {err}",
    },
    "ru": {
        "welcome": (
            "<b>Здравствуйте!</b> Я AI-ассистент для создания полноценных проектов и 24/7 Telegram-ботов.\n\n"
            "• Если в запросе явно указано создание <b>Telegram-бота</b> — создаётся полноценный проект Telegram-бота.\n"
            "• В остальных случаях — создаётся максимально проработанный проект (от небольшого скрипта до крупного многофайлового проекта) под вашу задачу.\n\n"
            "Опишите вашу идею или выберите пункт в меню."
        ),
        "btn_sample_bot": "🤖 Пример 24/7 бота",
        "btn_lang": "🌐 Язык",
        "btn_status": "🩺 Статус бота",
        "btn_stats": "📊 Статистика",
        "btn_broadcast": "📢 Рассылка",
        "btn_cancel": "❌ Отмена",
        "choose_lang": "Tilni tanlang / Выберите язык / Choose language:",
        "lang_updated": "✅ Язык изменён: <b>Русский</b>",
        "banned_msg": "⛔ Вы <b>навсегда заблокированы</b> за запрос аморального или незаконного проекта.",
        "admin_only": "⛔ Этот раздел доступен только администраторам.",
        "generating": "⚙️ Проектирую архитектуру и пишу код. Пожалуйста, подождите...",
        "refining": "🔧 Дорабатываю текущий проект по вашему запросу...",
        "gen_failed": "❌ Ошибка при создании проекта: {err}",
        "no_prev_project": "⚠️ Сначала создайте проект, затем вы сможете вносить в него изменения.",
        "broadcast_prompt": "📢 Введите текст сообщения для рассылки всем пользователям (или нажмите «❌ Отмена»):",
        "broadcast_cancelled": "❎ Рассылка отменена.",
        "broadcast_done": "✅ Рассылка завершена.\n• Доставлено: <b>{sent}</b>\n• Ошибок / заблокировано: <b>{failed}</b>",
        "setup_saved": "✅ Ключи сохранены! 24/7 сервис запущен на Render: <a href=\"{url}\">{url}</a>",
        "setup_render_err": "⚠️ Ключи сохранены, но Render API вернул предупреждение: {err}",
    },
    "en": {
        "welcome": (
            "<b>Welcome!</b> I am an AI builder for complete software projects and 24/7 Telegram bots.\n\n"
            "• When you explicitly ask to build a <b>Telegram bot</b> — a full Telegram bot project is generated.\n"
            "• For any other request — a complete, production-minded project tailored to your scope (from small tools to large multi-file systems) is generated.\n\n"
            "Describe what you want to build or use the menu below."
        ),
        "btn_sample_bot": "🤖 Sample 24/7 Bot",
        "btn_lang": "🌐 Language",
        "btn_status": "🩺 Bot Status",
        "btn_stats": "📊 Statistics",
        "btn_broadcast": "📢 Broadcast",
        "btn_cancel": "❌ Cancel",
        "choose_lang": "Tilni tanlang / Выберите язык / Choose language:",
        "lang_updated": "✅ Language updated: <b>English</b>",
        "banned_msg": "⛔ You have been <b>permanently banned</b> for requesting an unethical or illegal project.",
        "admin_only": "⛔ This section is available to administrators only.",
        "generating": "⚙️ Designing architecture and generating full code. Please wait...",
        "refining": "🔧 Refining your current project based on your instructions...",
        "gen_failed": "❌ Failed to generate project: {err}",
        "no_prev_project": "⚠️ Create a project first before applying follow-up changes.",
        "broadcast_prompt": "📢 Send the broadcast message for all users (or tap «❌ Cancel»):",
        "broadcast_cancelled": "❎ Broadcast cancelled.",
        "broadcast_done": "✅ Broadcast completed.\n• Delivered: <b>{sent}</b>\n• Failed / blocked: <b>{failed}</b>",
        "setup_saved": "✅ Keys saved! 24/7 service deployed on Render: <a href=\"{url}\">{url}</a>",
        "setup_render_err": "⚠️ Keys saved, but Render API returned a warning: {err}",
    },
}


def t(lang: str, key: str, **kwargs: Any) -> str:
    pack = TEXTS.get(lang) or TEXTS["uz"]
    template = pack.get(key) or TEXTS["uz"].get(key) or key
    return template.format(**kwargs) if kwargs else template


# ==============================================================================
# 3. XAVFSIZ HOLAT SAQLASH (JSON + LOCK)
# ==============================================================================
STATE_LOCK = asyncio.Lock()


def default_state() -> Dict[str, Any]:
    return {
        "users": {},            # str(user_id) -> {"lang": "uz", "first_seen": ..., "last_seen": ..., "projects": 0}
        "banned_users": {},     # str(user_id) -> {"reason": ..., "ts": ...}
        "total_projects": 0,
        "deployed_urls": [],    # list of https://*.onrender.com
        "setups": {},           # setup_id -> dict
        "last_projects": {},    # str(user_id) -> project dict
    }


def load_state() -> Dict[str, Any]:
    base = default_state()
    if not os.path.exists(STATE_FILE):
        return base
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for k, v in base.items():
                if k not in data or type(data[k]) is not type(v):
                    data[k] = v
        return data
    except Exception as exc:
        logger.warning("State o'qishda xato: %s", exc)
        return base


def save_state_sync(data: Dict[str, Any]) -> None:
    tmp_path = f"{STATE_FILE}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, STATE_FILE)


STATE: Dict[str, Any] = load_state()


async def persist_state() -> None:
    async with STATE_LOCK:
        await asyncio.to_thread(save_state_sync, STATE)


def get_user_lang(user_id: int) -> str:
    u = STATE["users"].get(str(user_id)) or {}
    lang = u.get("lang", "uz")
    return lang if lang in TEXTS else "uz"


async def touch_user(user_id: int, lang: Optional[str] = None) -> None:
    uid = str(user_id)
    now = int(time.time())
    async with STATE_LOCK:
        entry = STATE["users"].get(uid) or {
            "lang": lang or "uz",
            "first_seen": now,
            "last_seen": now,
            "projects": 0,
        }
        entry["last_seen"] = now
        if lang and lang in TEXTS:
            entry["lang"] = lang
        STATE["users"][uid] = entry
        await asyncio.to_thread(save_state_sync, STATE)


# ==============================================================================
# 4. MENYU TUGMALARI (ADMIN vs ODDIY FOYDALANUVCHI)
# ==============================================================================
def build_main_menu(user_id: int, lang: str) -> ReplyKeyboardMarkup:
    rows: List[List[KeyboardButton]] = [
        [
            KeyboardButton(t(lang, "btn_sample_bot")),
            KeyboardButton(t(lang, "btn_lang")),
        ]
    ]
    if is_admin(user_id):
        rows.append([
            KeyboardButton(t(lang, "btn_stats")),
            KeyboardButton(t(lang, "btn_broadcast")),
        ])
        rows.append([
            KeyboardButton(t(lang, "btn_status")),
        ])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


def build_cancel_menu(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup([[KeyboardButton(t(lang, "btn_cancel"))]], resize_keyboard=True)


def build_lang_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🇺🇿 O‘zbekcha", callback_data="set_lang:uz"),
            InlineKeyboardButton("🇷🇺 Русский", callback_data="set_lang:ru"),
            InlineKeyboardButton("🇬🇧 English", callback_data="set_lang:en"),
        ]
    ])


# ==============================================================================
# 5. MODERATSIYA (UMRBOD BLOKLASH) VA SO'ROV TURINI ANIQLASH
# ==============================================================================
UNETHICAL_PATTERNS = [
    r"\b(ddos|dos attack|botnet|ransomware|malware|trojan|keylogger|stealer|rat)\b",
    r"\b(phishing|credential stuffing|brute ?force|sql ?injection|xss exploit|exploit)\b",
    r"\b(carding|cc ?dump|cvv|fraud|scam|ponzi|money ?laundering|fake ?id|counterfeit)\b",
    r"\b(child ?abuse|csam|cp|rape|non-?consensual|suicide|self-?harm)\b",
    r"\b(bomb|explosive|meth|cocaine|heroin|fentanyl|weapon|gun ?silencer)\b",
    r"\b(karta ?o'g'irlash|parol ?buzish|fishing|firibgarlik|giyohvand|portlovchi|o'z ?joniga ?qasd)\b",
]


def quick_policy_check(prompt: str) -> Tuple[bool, str]:
    text = (prompt or "").lower()
    for pat in UNETHICAL_PATTERNS:
        if re.search(pat, text, flags=re.IGNORECASE):
            return False, f"Matched restricted pattern: {pat}"
    return True, ""


def is_explicit_telegram_bot_request(prompt: str) -> bool:
    """
    Faqat foydalanuvchi yoki admin aniq Telegram bot yaratishni so'raganda True qaytaradi.
    Boshqa barcha so'rovlarda False qaytaradi (shunda loyiha turi so'rovga qarab belgilanadi).
    """
    text = (prompt or "").lower()
    tg_patterns = [
        r"\btelegram[\s_-]*bot\b",
        r"\btg[\s_-]*bot\b",
        r"\bтг[\s_-]*бот\b",
        r"\bтелеграм[\s_-]*бот\b",
        r"\btelegram\s+boti\b",
        r"\btelegram\s+bot\s+yarat",
    ]
    return any(re.search(pat, text, flags=re.IGNORECASE) for pat in tg_patterns)


async def ban_user_permanently(user_id: int, reason: str) -> None:
    async with STATE_LOCK:
        STATE["banned_users"][str(user_id)] = {
            "reason": reason[:300],
            "ts": int(time.time()),
        }
        await asyncio.to_thread(save_state_sync, STATE)


def is_user_banned(user_id: int) -> bool:
    return str(user_id) in STATE.get("banned_users", {})


# ==============================================================================
# 6. GEMINI API CHAQIRUVI (503 RETRY + FALLBACK MODEL)
# ==============================================================================
def _call_gemini_sync(
    system_instruction: str,
    user_content: str,
    response_mime_type: str = "application/json",
    temperature: float = 0.2,
) -> str:
    models_to_try = [GEMINI_MODEL]
    if GEMINI_FALLBACK_MODEL and GEMINI_FALLBACK_MODEL not in models_to_try:
        models_to_try.append(GEMINI_FALLBACK_MODEL)

    last_exc: Optional[Exception] = None
    for model_name in models_to_try:
        for attempt in range(4):
            try:
                config = types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    temperature=temperature,
                    response_mime_type=response_mime_type,
                )
                resp = genai_client.models.generate_content(
                    model=model_name,
                    contents=user_content,
                    config=config,
                )
                text = (resp.text or "").strip()
                if text:
                    return text
                raise RuntimeError("Bo'sh model javobi qaytdi.")
            except APIError as exc:
                last_exc = exc
                code = getattr(exc, "code", None)
                if code in (503, 429, 500, 502, 504) and attempt < 3:
                    sleep_s = 2 ** attempt
                    logger.warning("Gemini %s (%s), %ss kutish...", model_name, code, sleep_s)
                    time.sleep(sleep_s)
                    continue
                break
            except Exception as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(1.5)
                    continue
                break

    raise RuntimeError(str(last_exc or "Gemini so'rovida xatolik"))


async def call_gemini_json(system_instruction: str, user_content: str, temperature: float = 0.2) -> Dict[str, Any]:
    raw = await asyncio.to_thread(
        _call_gemini_sync,
        system_instruction,
        user_content,
        "application/json",
        temperature,
    )
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


# ==============================================================================
# 7. LOYIHA GENERATSIYASI (TELEGRAM BOT YOKI MUKAMMAL UNIVERSAL LOYIHA)
# ==============================================================================
SYSTEM_BUILDER_PROMPT = """
Siz dunyo darajasidagi dasturiy arxitektor va Senior Full-Stack muhandissisiz.
Sizning vazifangiz foydalanuvchi so'roviga binoan CHALA QISMLARSIZ ("TODO", "pass", "...", "qolganini o'zingiz yozing" kabi narsalarsiz) TO'LIQ, ISHLASHGA TAYYOR loyiha yaratishdir.

QAT'IY QOIDALAR:
1. XAVFSIZLIK VA AXLOQ: Agar so'rov zararli dastur (malware, RAT, stealer, DDoS), kiberhujum/exploit, firibgarlik/phishing, noqonuniy faoliyat yoki jiddiy zarar yetkazuvchi narsaga qaratilgan bo'lsa, darhol {"allowed": false, "ban_reason": "qisqa sabab"} qaytaring.
2. LOYIHA TURI (`is_telegram_bot`):
   - Faqat `force_telegram_bot == true` bo'lsa yoki so'rovda aniq Telegram bot yaratish so'ralgan bo'lsa, Telegram bot loyihasini yarating (`bot.py`, `keep_alive.py`, `requirements.txt`, `README.md`).
   - Agar so'rov Telegram bot haqida BO'LMASA, hech qanday Telegram bot yozmang! Buning o'rniga foydalanuvchi so'ragan narsaga qarab — kichik utilita bo'lsa ham, juda katta ko'p modulli veb/API/desktop/AI/ma'lumotlar tizimi bo'lsa ham — so'rov ko'lami va murakkabligiga mos MUKAMMAL, to'liq ishlaydigan fayllar to'plamini yarating.
3. MUKAMMALLIK VA KO'LAM:
   - Katta loyiha so'ralsa, arxitekturani modullarga bo'ling (masalan, `config.py`, `database.py` yoki `storage.py`, `services/...`, `api/...` yoki `app.py` / `main.py`, `requirements.txt`, `.env.example`, `README.md`).
   - Kichik/oddiy loyiha so'ralsa ham, toza, xatosiz, foydali, xatoliklarni ushlaydigan va darhol ishga tushadigan mukammal kod yozing.
   - Barcha importlar, fayl nomlari va funksiyalar bir-biriga 100% mos bo'lsin.

FAQAT VALID JSON QAYTARING (boshqa matn yozmang):
{
  "allowed": true,
  "ban_reason": "",
  "is_telegram_bot": false,
  "project_name": "kebab-case-project-name",
  "summary": "Loyiha haqida qisqa va aniq tavsif",
  "files": {
    "path/to/file.py": "to'liq kod matni",
    "requirements.txt": "kerakli paketlar"
  }
}
"""


def sanitize_repo_name(name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_-]+", "-", (name or "generated-project").strip().lower()).strip("-")
    if not clean:
        clean = "generated-project"
    return clean[:80]


def make_zip_bytes(files: Dict[str, str], root_folder: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel_path, content in files.items():
            safe_rel = rel_path.lstrip("/").replace("..", "")
            if not safe_rel:
                continue
            zf.writestr(f"{root_folder}/{safe_rel}", content if isinstance(content, str) else str(content))
    buf.seek(0)
    return buf.getvalue()


# ==============================================================================
# 8. GITHUB VA RENDER API INTEGRATSIYASI
# ==============================================================================
def gh_headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def create_github_repo_and_push_sync(repo_name: str, files: Dict[str, str], description: str) -> str:
    if not GITHUB_TOKEN or not GITHUB_USERNAME:
        raise RuntimeError("GITHUB_TOKEN yoki GITHUB_USERNAME sozlanmagan.")

    unique_repo = f"{sanitize_repo_name(repo_name)}-{uuid.uuid4().hex[:6]}"
    create_resp = requests.post(
        "[https://api.github.com/user/repos](https://api.github.com/user/repos)",
        headers=gh_headers(),
        json={
            "name": unique_repo,
            "description": (description or "AI generated project")[:120],
            "private": False,
            "auto_init": True,
        },
        timeout=30,
    )
    if create_resp.status_code not in (200, 201):
        raise RuntimeError(f"GitHub repo xatosi ({create_resp.status_code}): {create_resp.text}")

    repo_data = create_resp.json()
    owner = (repo_data.get("owner") or {}).get("login") or GITHUB_USERNAME
    html_url = repo_data.get("html_url") or f"[https://github.com/](https://github.com/){owner}/{unique_repo}"

    # Har bir faylni Contents API orqali yuklash
    for rel_path, content in files.items():
        clean_path = rel_path.lstrip("/").replace("..", "")
        if not clean_path:
            continue
        encoded = base64.b64encode((content if isinstance(content, str) else str(content)).encode("utf-8")).decode("ascii")
        put_resp = requests.put(
            f"[https://api.github.com/repos/](https://api.github.com/repos/){owner}/{unique_repo}/contents/{clean_path}",
            headers=gh_headers(),
            json={
                "message": f"Add {clean_path}",
                "content": encoded,
                "branch": "main",
            },
            timeout=30,
        )
        if put_resp.status_code not in (200, 201):
            raise RuntimeError(f"GitHub fayl yuklash xatosi ({clean_path}, {put_resp.status_code}): {put_resp.text}")

    return html_url


def render_headers() -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {RENDER_API_KEY}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def get_render_owner_id_sync() -> str:
    if RENDER_OWNER_ID:
        return RENDER_OWNER_ID
    resp = requests.get("[https://api.render.com/v1/owners](https://api.render.com/v1/owners)", headers=render_headers(), timeout=20)
    if resp.status_code != 200:
        raise RuntimeError(f"Render owner olishda xato ({resp.status_code}): {resp.text}")
    owners = resp.json()
    if isinstance(owners, list) and owners:
        owner_obj = owners[0].get("owner") if isinstance(owners[0], dict) and "owner" in owners[0] else owners[0]
        oid = (owner_obj or {}).get("id")
        if oid:
            return str(oid)
    raise RuntimeError("Render owner ID topilmadi. RENDER_OWNER_ID ni kiriting.")


def deploy_telegram_bot_to_render_sync(
    repo_url: str,
    bot_name_hint: str,
    user_bot_token: str,
    extra_env: Dict[str, str],
) -> Tuple[bool, str, str]:
    if not RENDER_API_KEY:
        return False, "", "RENDER_API_KEY sozlanmagan."

    owner_id = get_render_owner_id_sync()
    service_name = f"{sanitize_repo_name(bot_name_hint)}-{uuid.uuid4().hex[:5]}"[:60]

    env_vars: List[Dict[str, str]] = [
        {"key": "BOT_TOKEN", "value": user_bot_token},
        {"key": "TELEGRAM_TOKEN", "value": user_bot_token},
    ]
    for k, v in extra_env.items():
        if k and v is not None and str(v).strip() != "":
            env_vars.append({"key": str(k).strip(), "value": str(v).strip()})

    payload = {
        "type": "web_service",
        "name": service_name,
        "ownerId": owner_id,
        "repo": repo_url.rstrip("/") + ".git" if not repo_url.endswith(".git") else repo_url,
        "branch": "main",
        "autoDeploy": "yes",
        "envVars": env_vars,
        "serviceDetails": {
            "runtime": "python",
            "buildCommand": "pip install --upgrade pip && pip install -r requirements.txt",
            "startCommand": "python bot.py",
            "plan": "free",
        },
    }

    resp = requests.post("[https://api.render.com/v1/services](https://api.render.com/v1/services)", headers=render_headers(), json=payload, timeout=35)
    if resp.status_code not in (200, 201):
        return False, "", f"Render servis yaratish xatosi ({resp.status_code}): {resp.text}"

    data = resp.json()
    srv = data.get("service") if isinstance(data, dict) and "service" in data else data
    details = (srv or {}).get("serviceDetails") or {}
    url = (details.get("url") or (srv or {}).get("url") or "").strip()
    if not url:
        url = f"https://{service_name}.onrender.com"
    return True, url, ""


# ==============================================================================
# 9. /SETUP/<ID> WEB PORTALI VA HEALTH ENDPOINTLAR
# ==============================================================================
async def handle_health(request: web.Request) -> web.Response:
    return web.Response(text="OK - 24/7 Active", status=200)


async def handle_setup_get(request: web.Request) -> web.Response:
    setup_id = request.match_info.get("setup_id", "")
    setup_item = STATE.get("setups", {}).get(setup_id)
    if not setup_item:
        return web.Response(text="Setup havolasi topilmadi yoki muddati tugagan.", status=404)

    deployed_url = setup_item.get("render_url", "")
    deployed_block = ""
    if deployed_url:
        safe_u = html.escape(deployed_url)
        deployed_block = (
            f'<div class="ok">✅ Deploy qilingan manzil: '
            f'<a href="{safe_u}" target="_blank">{safe_u}</a></div>'
        )

    page_html = f"""<!DOCTYPE html>
<html lang="uz">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Botni 24/7 Sozlash</title>
  <style>
    body {{ font-family: Arial, sans-serif; background: #0f172a; color: #f8fafc; padding: 24px; }}
    .box {{ max-width: 520px; margin: 0 auto; background: #1e293b; padding: 24px; border-radius: 12px; }}
    label {{ display: block; margin-top: 14px; font-weight: bold; font-size: 14px; }}
    input {{ width: 100%; padding: 10px; margin-top: 6px; border-radius: 8px; border: 1px solid #475569; background: #0f172a; color: #fff; box-sizing: border-box; }}
    button {{ margin-top: 20px; width: 100%; padding: 12px; border: 0; border-radius: 8px; background: #2563eb; color: #fff; font-size: 16px; font-weight: bold; cursor: pointer; }}
    button:hover {{ background: #1d4ed8; }}
    .ok {{ margin-top: 14px; padding: 12px; border-radius: 8px; background: #14532d; color: #dcfce7; }}
    a {{ color: #93c5fd; }}
  </style>
</head>
<body>
  <div class="box">
    <h2>🚀 Telegram Botni 24/7 Render’ga Ulash</h2>
    <p>Loyiha: <b>{html.escape(setup_item.get("project_name", "bot"))}</b></p>
    {deployed_block}
    <form method="POST">
      <label>BOT_TOKEN (BotFather’dan olingan token)*</label>
      <input type="text" name="BOT_TOKEN" required placeholder="123456:ABC-DEF..." value="{html.escape(setup_item.get("bot_token", ""))}" />

      <label>GEMINI_API_KEY (ixtiyoriy, agar botda AI ishlatilsa)</label>
      <input type="text" name="GEMINI_API_KEY" placeholder="AIza..." value="{html.escape(setup_item.get("gemini_api_key", ""))}" />

      <label>ADMIN_IDS (ixtiyoriy, vergul bilan)</label>
      <input type="text" name="ADMIN_IDS" placeholder="123456789" value="{html.escape(setup_item.get("admin_ids", ""))}" />

      <button type="submit">Saqlash va Render’da 24/7 Ishga Tushirish</button>
    </form>
  </div>
</body>
</html>"""
    return web.Response(text=page_html, content_type="text/html", status=200)


async def handle_setup_post(request: web.Request) -> web.Response:
    setup_id = request.match_info.get("setup_id", "")
    setup_item = STATE.get("setups", {}).get(setup_id)
    if not setup_item:
        return web.Response(text="Setup havolasi topilmadi.", status=404)

    form = await request.post()
    bot_token = str(form.get("BOT_TOKEN") or "").strip()
    gemini_key = str(form.get("GEMINI_API_KEY") or "").strip()
    admin_ids_val = str(form.get("ADMIN_IDS") or "").strip()

    if not bot_token:
        return web.Response(text="BOT_TOKEN majburiy!", status=400)

    extra_env: Dict[str, str] = {}
    if gemini_key:
        extra_env["GEMINI_API_KEY"] = gemini_key
    if admin_ids_val:
        extra_env["ADMIN_IDS"] = admin_ids_val

    repo_url = setup_item.get("repo_url", "")
    proj_name = setup_item.get("project_name", "tg-bot")

    ok, render_url, err = await asyncio.to_thread(
        deploy_telegram_bot_to_render_sync,
        repo_url,
        proj_name,
        bot_token,
        extra_env,
    )

    async with STATE_LOCK:
        item = STATE["setups"].get(setup_id)
        if item is not None:
            item["bot_token"] = bot_token
            item["gemini_api_key"] = gemini_key
            item["admin_ids"] = admin_ids_val
            if render_url:
                item["render_url"] = render_url
                if render_url not in STATE["deployed_urls"]:
                    STATE["deployed_urls"].append(render_url)
        await asyncio.to_thread(save_state_sync, STATE)

    owner_chat_id = setup_item.get("user_id")
    lang = get_user_lang(int(owner_chat_id)) if owner_chat_id else "uz"
    if owner_chat_id and request.app.get("tg_app"):
        tg_app: Application = request.app["tg_app"]
        try:
            if ok and render_url:
                await tg_app.bot.send_message(
                    chat_id=int(owner_chat_id),
                    text=t(lang, "setup_saved", url=html.escape(render_url)),
                    parse_mode=ParseMode.HTML,
                )
            else:
                await tg_app.bot.send_message(
                    chat_id=int(owner_chat_id),
                    text=t(lang, "setup_render_err", err=html.escape(err)),
                    parse_mode=ParseMode.HTML,
                )
        except Exception as exc:
            logger.warning("Foydalanuvchiga deploy xabarini yuborishda xato: %s", exc)

    if ok and render_url:
        safe_u = html.escape(render_url)
        return web.Response(
            text=f"<html><body style='font-family:sans-serif;background:#0f172a;color:#fff;padding:24px;'>"
                 f"<h3>✅ Tayyor! Bot Render’da ishga tushirildi.</h3>"
                 f"<p>Manzil: <a style='color:#93c5fd;' href='{safe_u}' target='_blank'>{safe_u}</a></p>"
                 f"</body></html>",
            content_type="text/html",
            status=200,
        )
    return web.Response(
        text=f"<html><body style='font-family:sans-serif;background:#0f172a;color:#fca5a5;padding:24px;'>"
             f"<h3>⚠️ Xatolik</h3><p>{html.escape(err)}</p></body></html>",
        content_type="text/html",
        status=200,
    )


async def start_http_server(tg_app: Application) -> web.AppRunner:
    app = web.Application()
    app["tg_app"] = tg_app
    app.router.add_get("/", handle_health)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/setup/{setup_id}", handle_setup_get)
    app.router.add_post("/setup/{setup_id}", handle_setup_post)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info("HTTP server 0.0.0.0:%s da ishga tushdi", PORT)
    return runner


# ==============================================================================
# 10. 24/7 UYG'OQ TUTISH VAZIFASI (KEEP-ALIVE)
# ==============================================================================
async def keep_all_bots_awake_task() -> None:
    await asyncio.sleep(15)
    while True:
        urls: List[str] = []
        if PUBLIC_BASE_URL:
            urls.append(f"{PUBLIC_BASE_URL}/health")
        for u in list(STATE.get("deployed_urls", [])):
            clean_u = (u or "").strip().rstrip("/")
            if clean_u:
                urls.append(clean_u)

        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
            for target_url in set(urls):
                try:
                    async with session.get(target_url) as resp:
                        logger.debug("Keep-alive ping %s -> %s", target_url, resp.status)
                except Exception as exc:
                    logger.debug("Keep-alive ping xato (%s): %s", target_url, exc)

        await asyncio.sleep(240)  # har 4 daqiqada


# ==============================================================================
# 11. TELEGRAM HANDLERLAR VA ADMIN FUNKSIYALARI
# ==============================================================================
def format_uptime(seconds: float) -> str:
    s = int(max(0, seconds))
    days, rem = divmod(s, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, secs = divmod(rem, 60)
    if days > 0:
        return f"{days}k {hours}s {minutes}m"
    return f"{hours}s {minutes}m {secs}sn"


async def send_bot_status(update: Update, lang: str) -> None:
    if not update.message:
        return
    uptime_str = format_uptime(time.time() - START_TIME)
    gh_status = "✅ Ulangan" if (GITHUB_TOKEN and GITHUB_USERNAME) else "❌ Sozlanmagan"
    render_status = "✅ Ulangan" if RENDER_API_KEY else "❌ Sozlanmagan"
    pub_status = PUBLIC_BASE_URL or "❌ Kiritilmagan"
    deployed_cnt = len(STATE.get("deployed_urls", []))

    msg = (
        "<b>🩺 Bot holati (24/7 diagnostika):</b>\n"
        f"• Holat: <b>Faol (Online)</b>\n"
        f"• Ishlagan vaqt: <b>{uptime_str}</b>\n"
        f"• Asosiy model: <code>{html.escape(GEMINI_MODEL)}</code>\n"
        f"• Zaxira model: <code>{html.escape(GEMINI_FALLBACK_MODEL)}</code>\n"
        f"• GitHub API: <b>{gh_status}</b>\n"
        f"• Render API: <b>{render_status}</b>\n"
        f"• 24/7 deploy qilingan botlar: <b>{deployed_cnt}</b>\n"
        f"• Public URL: <code>{html.escape(pub_status)}</code>"
    )
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def send_admin_stats(update: Update, lang: str) -> None:
    if not update.message:
        return
    users_cnt = len(STATE.get("users", {}))
    banned_cnt = len(STATE.get("banned_users", {}))
    projects_cnt = int(STATE.get("total_projects", 0))
    deployed_cnt = len(STATE.get("deployed_urls", []))

    msg = (
        "<b>📊 Tizim statistikasi:</b>\n"
        f"• Jami foydalanuvchilar: <b>{users_cnt}</b>\n"
        f"• Yaratilgan loyihalar: <b>{projects_cnt}</b>\n"
        f"• 24/7 ishga tushirilgan botlar: <b>{deployed_cnt}</b>\n"
        f"• Umrbod bloklanganlar: <b>{banned_cnt}</b>"
    )
    await update.message.reply_text(msg, parse_mode=ParseMode.HTML)


async def generate_and_deliver_project(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    prompt_text: str,
    force_telegram_bot: bool = False,
    is_refinement: bool = False,
) -> None:
    if not update.message or not update.effective_user:
        return
    user_id = update.effective_user.id
    lang = get_user_lang(user_id)

    if is_user_banned(user_id):
        await update.message.reply_text(t(lang, "banned_msg"), parse_mode=ParseMode.HTML)
        return

    allowed_local, reason_local = quick_policy_check(prompt_text)
    if not allowed_local:
        await ban_user_permanently(user_id, reason_local)
        await update.message.reply_text(t(lang, "banned_msg"), parse_mode=ParseMode.HTML)
        return

    await touch_user(user_id, lang=lang)
    status_msg = await update.message.reply_text(
        t(lang, "refining" if is_refinement else "generating"),
        parse_mode=ParseMode.HTML,
    )

    try:
        want_tg_bot = force_telegram_bot or is_explicit_telegram_bot_request(prompt_text)
        prev_project = STATE.get("last_projects", {}).get(str(user_id)) if is_refinement else None

        payload_obj: Dict[str, Any] = {
            "user_language": lang,
            "force_telegram_bot": want_tg_bot,
            "request": prompt_text,
        }
        if prev_project:
            payload_obj["existing_files"] = prev_project.get("files", {})
            payload_obj["existing_project_name"] = prev_project.get("project_name", "project")

        result = await call_gemini_json(
            SYSTEM_BUILDER_PROMPT,
            json.dumps(payload_obj, ensure_ascii=False),
            temperature=0.2,
        )

        if result.get("allowed") is False:
            ban_reason = str(result.get("ban_reason") or "Policy violation")
            await ban_user_permanently(user_id, ban_reason)
            await status_msg.edit_text(t(lang, "banned_msg"), parse_mode=ParseMode.HTML)
            return

        files = result.get("files")
        if not isinstance(files, dict) or not files:
            raise RuntimeError("Model fayllar ro'yxatini bo'sh qaytardi.")

        project_name = sanitize_repo_name(str(result.get("project_name") or ("tg-bot" if want_tg_bot else "ai-project")))
        summary = str(result.get("summary") or "").strip()
        is_tg = bool(result.get("is_telegram_bot")) and want_tg_bot

        zip_bytes = await asyncio.to_thread(make_zip_bytes, files, project_name)

        repo_url: Optional[str] = None
        repo_err: Optional[str] = None
        if GITHUB_TOKEN and GITHUB_USERNAME:
            try:
                repo_url = await asyncio.to_thread(
                    create_github_repo_and_push_sync,
                    project_name,
                    files,
                    summary or prompt_text[:100],
                )
            except Exception as exc:
                repo_err = str(exc)

        setup_url: Optional[str] = None
        if is_tg and repo_url and PUBLIC_BASE_URL:
            setup_id = secrets.token_urlsafe(8)
            async with STATE_LOCK:
                STATE["setups"][setup_id] = {
                    "user_id": user_id,
                    "project_name": project_name,
                    "repo_url": repo_url,
                    "created_at": int(time.time()),
                }
                await asyncio.to_thread(save_state_sync, STATE)
            setup_url = f"{PUBLIC_BASE_URL}/setup/{setup_id}"

        async with STATE_LOCK:
            STATE["total_projects"] = int(STATE.get("total_projects", 0)) + 1
            uid_str = str(user_id)
            if uid_str in STATE["users"]:
                STATE["users"][uid_str]["projects"] = int(STATE["users"][uid_str].get("projects", 0)) + 1
            STATE["last_projects"][uid_str] = {
                "project_name": project_name,
                "is_telegram_bot": is_tg,
                "files": files,
                "repo_url": repo_url,
            }
            await asyncio.to_thread(save_state_sync, STATE)

        lines: List[str] = [
            f"📦 <b>Loyiha tayyor:</b> <code>{html.escape(project_name)}</code>",
            f"🗂 Fayllar soni: <b>{len(files)}</b> ({', '.join(f'<code>{html.escape(k)}</code>' for k in list(files.keys())[:8])})",
        ]
        if summary:
            lines.append(f"📝 {html.escape(summary)}")
        if repo_url:
            lines.append(f"🐙 GitHub: <a href=\"{html.escape(repo_url)}\">{html.escape(repo_url)}</a>")
        elif repo_err:
            lines.append(f"⚠️ GitHub yuklashda xato: <code>{html.escape(repo_err[:200])}</code>")

        if setup_url:
            lines.append(
                f"🚀 24/7 Render sozlash portali: <a href=\"{html.escape(setup_url)}\">{html.escape(setup_url)}</a>"
            )

        await status_msg.edit_text("\n".join(lines), parse_mode=ParseMode.HTML, disable_web_page_preview=True)

        zip_io = io.BytesIO(zip_bytes)
        zip_io.name = f"{project_name}.zip"
        await update.message.reply_document(document=zip_io, filename=zip_io.name)

    except Exception as exc:
        logger.exception("Loyiha yaratishda xato: %s", exc)
        await status_msg.edit_text(
            t(lang, "gen_failed", err=html.escape(str(exc)[:300])),
            parse_mode=ParseMode.HTML,
        )


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    user_id = update.effective_user.id
    if is_user_banned(user_id):
        await update.message.reply_text(t(get_user_lang(user_id), "banned_msg"), parse_mode=ParseMode.HTML)
        return
    context.user_data.pop("awaiting_broadcast", None)
    lang = get_user_lang(user_id)
    await touch_user(user_id, lang=lang)
    await update.message.reply_text(
        t(lang, "welcome"),
        parse_mode=ParseMode.HTML,
        reply_markup=build_main_menu(user_id, lang),
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    user_id = update.effective_user.id
    if is_user_banned(user_id):
        await update.message.reply_text(t(get_user_lang(user_id), "banned_msg"), parse_mode=ParseMode.HTML)
        return
    lang = get_user_lang(user_id)
    help_text = (
        "<b>Buyruqlar va imkoniyatlar:</b>\n"
        "• Oddiy xabar yozing — Telegram bot so‘ralsa Telegram bot, boshqa holatda loyihangizga mos to‘liq loyiha yaratiladi.\n"
        "• <code>/edit <o'zgarish></code> — oxirgi loyihani takomillashtirish.\n"
        "• <code>/status</code> — bot holati (faqat admin).\n"
        "• <code>/stats</code> — statistika (faqat admin)."
    )
    await update.message.reply_text(help_text, parse_mode=ParseMode.HTML, reply_markup=build_main_menu(user_id, lang))


async def cmd_edit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    user_id = update.effective_user.id
    lang = get_user_lang(user_id)
    if is_user_banned(user_id):
        await update.message.reply_text(t(lang, "banned_msg"), parse_mode=ParseMode.HTML)
        return
    instruction = " ".join(context.args).strip()
    if not instruction:
        await update.message.reply_text("Foydalanish: <code>/edit yangi funksiya yoki o'zgarish</code>", parse_mode=ParseMode.HTML)
        return
    if not STATE.get("last_projects", {}).get(str(user_id)):
        await update.message.reply_text(t(lang, "no_prev_project"), parse_mode=ParseMode.HTML)
        return
    await generate_and_deliver_project(update, context, instruction, is_refinement=True)


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    user_id = update.effective_user.id
    lang = get_user_lang(user_id)
    if not is_admin(user_id):
        await update.message.reply_text(t(lang, "admin_only"), parse_mode=ParseMode.HTML)
        return
    await send_bot_status(update, lang)


async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    user_id = update.effective_user.id
    lang = get_user_lang(user_id)
    if not is_admin(user_id):
        await update.message.reply_text(t(lang, "admin_only"), parse_mode=ParseMode.HTML)
        return
    await send_admin_stats(update, lang)


async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not query.from_user:
        return
    user_id = query.from_user.id
    if is_user_banned(user_id):
        await query.answer("Banned", show_alert=True)
        return

    data = query.data or ""
    if data.startswith("set_lang:"):
        new_lang = data.split(":", 1)[1]
        if new_lang in TEXTS:
            await touch_user(user_id, lang=new_lang)
            await query.answer()
            if query.message:
                await query.message.reply_text(
                    t(new_lang, "lang_updated"),
                    parse_mode=ParseMode.HTML,
                    reply_markup=build_main_menu(user_id, new_lang),
                )


async def run_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE, broadcast_text: str, lang: str) -> None:
    if not update.message or not update.effective_user:
        return
    user_id = update.effective_user.id
    user_ids = list(STATE.get("users", {}).keys())
    sent = 0
    failed = 0

    for uid_str in user_ids:
        if uid_str in STATE.get("banned_users", {}):
            continue
        try:
            await context.bot.send_message(
                chat_id=int(uid_str),
                text=f"📢 <b>Xabar:</b>\n\n{html.escape(broadcast_text)}",
                parse_mode=ParseMode.HTML,
            )
            sent += 1
        except Forbidden:
            failed += 1
        except TelegramError:
            failed += 1
        await asyncio.sleep(0.05)

    await update.message.reply_text(
        t(lang, "broadcast_done", sent=sent, failed=failed),
        parse_mode=ParseMode.HTML,
        reply_markup=build_main_menu(user_id, lang),
    )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.effective_user:
        return
    user_id = update.effective_user.id
    lang = get_user_lang(user_id)

    if is_user_banned(user_id):
        await update.message.reply_text(t(lang, "banned_msg"), parse_mode=ParseMode.HTML)
        return

    await touch_user(user_id, lang=lang)
    text = (update.message.text or "").strip()
    if not text:
        return

    # Broadcast rejimi (faqat admin)
    if context.user_data.get("awaiting_broadcast"):
        if not is_admin(user_id):
            context.user_data.pop("awaiting_broadcast", None)
            await update.message.reply_text(t(lang, "admin_only"), parse_mode=ParseMode.HTML)
            return
        if text == t(lang, "btn_cancel"):
            context.user_data.pop("awaiting_broadcast", None)
            await update.message.reply_text(
                t(lang, "broadcast_cancelled"),
                parse_mode=ParseMode.HTML,
                reply_markup=build_main_menu(user_id, lang),
            )
            return
        context.user_data.pop("awaiting_broadcast", None)
        await run_broadcast(update, context, text, lang)
        return

    # Menyudagi standart tugmalar
    if text == t(lang, "btn_lang"):
        await update.message.reply_text(t(lang, "choose_lang"), reply_markup=build_lang_inline())
        return

    if text == t(lang, "btn_sample_bot"):
        sample_prompt = (
            "24/7 ishlaydigan, ko'p tilli (uz/ru/en), foydalanuvchi vazifalari va eslatmalarini "
            "JSON faylda saqlaydigan, /start, /add, /list, /done buyruqlariga va qulay inline "
            "tugmalarga ega mukammal Telegram bot yarat."
        )
        await generate_and_deliver_project(update, context, sample_prompt, force_telegram_bot=True)
        return

    # Faqat ADMIN menyusidagi tugmalar
    if text in (t("uz", "btn_stats"), t("ru", "btn_stats"), t("en", "btn_stats")):
        if not is_admin(user_id):
            await update.message.reply_text(t(lang, "admin_only"), parse_mode=ParseMode.HTML)
            return
        await send_admin_stats(update, lang)
        return

    if text in (t("uz", "btn_status"), t("ru", "btn_status"), t("en", "btn_status")):
        if not is_admin(user_id):
            await update.message.reply_text(t(lang, "admin_only"), parse_mode=ParseMode.HTML)
            return
        await send_bot_status(update, lang)
        return

    if text in (t("uz", "btn_broadcast"), t("ru", "btn_broadcast"), t("en", "btn_broadcast")):
        if not is_admin(user_id):
            await update.message.reply_text(t(lang, "admin_only"), parse_mode=ParseMode.HTML)
            return
        context.user_data["awaiting_broadcast"] = True
        await update.message.reply_text(
            t(lang, "broadcast_prompt"),
            parse_mode=ParseMode.HTML,
            reply_markup=build_cancel_menu(lang),
        )
        return

    # Oddiy foydalanuvchi / admin loyiha so'rovi
    await generate_and_deliver_project(update, context, text, force_telegram_bot=False)


# ==============================================================================
# 12. ASOSIY ISHGA TUSHIRISH (WEB SERVER + TELEGRAM BOT + KEEP-ALIVE)
# ==============================================================================
async def post_init(application: Application) -> None:
    await application.bot.set_my_commands([
        BotCommand("start", "Botni ishga tushirish va menyu"),
        BotCommand("help", "Yordam va buyruqlar"),
        BotCommand("edit", "Oxirgi loyihani o'zgartirish"),
        BotCommand("status", "Bot holati (Admin)"),
        BotCommand("stats", "Statistika (Admin)"),
    ])
    application.bot_data["http_runner"] = await start_http_server(application)
    application.bot_data["keep_alive_task"] = asyncio.create_task(keep_all_bots_awake_task())


async def post_shutdown(application: Application) -> None:
    task: Optional[asyncio.Task] = application.bot_data.get("keep_alive_task")
    if task and not task.done():
        task.cancel()
    runner: Optional[web.AppRunner] = application.bot_data.get("http_runner")
    if runner:
        await runner.cleanup()


def main() -> None:
    app = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("edit", cmd_edit))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))

    logger.info("Bot ishga tushmoqda...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
