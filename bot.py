import os
import json
import logging
import asyncio
from keep_alive import start_24_7

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQueryResultAudio,
    InputTextMessageContent
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    InlineQueryHandler,
    ContextTypes,
    filters
)
import yt_dlp

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv('BOT_TOKEN')
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN muhit o'zgaruvchisi topilmadi!")

USERS_FILE = 'users.json'
FAV_FILE = 'favorites.json'

def load_json(filename):
    try:
        if os.path.exists(filename):
            with open(filename, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception as e:
        logger.error(f"{filename} faylini o'qishda xatolik: {e}")
    return {}

def save_json(filename, data):
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
    except Exception as e:
        logger.error(f"{filename} fayliga yozishda xatolik: {e}")

LANGUAGES = {
    'uz': {
        'welcome': "Assalomu alaykum! Musiqa botiga xush kelibsiz.\nMenga qo'shiq nomini yoki ijrochisini yuboring, men uni sizga topib beraman!",
        'help': "ℹ️ Foydalanish yo'riqnomasi:\n\n1. Menga istalgan qo'shiq nomi yoki ijrochisini yuboring.\n2. Chiqqan natijalardan o'zingizga yoqqanini tanlang.\n3. Sevimlilarga qo'shish tugmasi orqali qo'shiqlarni saqlang.\n4. Tilni o'zgartirish uchun /start buyrug'idan foydalaning.",
        'lang_selected': "Til O'zbek tiliga o'zgartirildi 🇺🇿",
        'search_prompt': "🔍 \"{query}\" qidirilmoqda...",
        'not_found': "❌ Hech qanday musiqa topilmadi.",
        'error': "❌ Xatolik yuz berdi. Iltimos keyinroq urinib ko'ring.",
        'downloading': "📥 Musiqa yuklab olinmoqda va yuborilmoqda...",
        'added_fav': "⭐ Qo'shiq sevimlilarga qo'shildi!",
        'already_fav': "⭐ Bu qo'shiq allaqachon sevimlilaringizda bor!",
        'no_favs': "📂 Sevimli qo'shiqlaringiz ro'shyxati bo'sh.",
        'fav_title': "⭐ Sizning sevimli qo'shiqlaringiz:",
        'btn_search': "🔍 Qidirish",
        'btn_favs': "⭐ Sevimlilar",
        'btn_lang': "🌐 Til",
        'btn_help': "ℹ️ Yordam",
        'btn_back': "🔙 Orqaga",
        'btn_download': "📥 Yuklab olish",
        'btn_add_fav': "⭐ Sevimlilarga qo'shish"
    },
    'ru': {
        'welcome': "Здравствуйте! Добро пожаловать в музыкального бота.\nОтправьте мне название песни или исполнителя, и я найду ее для вас!",
        'help': "ℹ️ Руководство пользователя:\n\n1. Отправьте название любой песни или исполнителя.\n2. Выберите нужный результат из списка.\n3. Сохраняйте треки в избранное.\n4. Используйте /start для смены языка.",
        'lang_selected': "Язык изменен на русский 🇷🇺",
        'search_prompt': "🔍 Ищем \"{query}\"...",
        'not_found': "❌ Музыка не найдена.",
        'error': "❌ Произошла ошибка. Пожалуйста, попробуйте позже.",
        'downloading': "📥 Музыка загружается и отправляется...",
        'added_fav': "⭐ Трек добавлен в избранное!",
        'already_fav': "⭐ Этот трек уже в вашем избранном!",
        'no_favs': "📂 Ваш список избранного пуст.",
        'fav_title': "⭐ Ваши любимые треки:",
        'btn_search': "🔍 Поиск",
        'btn_favs': "⭐ Избранное",
        'btn_lang': "🌐 Язык",
        'btn_help': "ℹ️ Помощь",
        'btn_back': "🔙 Назад",
        'btn_download': "📥 Скачать",
        'btn_add_fav': "⭐ В избранное"
    },
    'en': {
        'welcome': "Hello! Welcome to the music bot.\nSend me a song name or artist, and I will find it for you!",
        'help': "ℹ️ User guide:\n\n1. Send any song name or artist.\n2. Select your favorite track from the results.\n3. Save tracks to favorites.\n4. Use /start to change language.",
        'lang_selected': "Language changed to English 🇬🇧",
        'search_prompt': "🔍 Searching for \"{query}\"...",
        'not_found': "❌ No music found.",
        'error': "❌ An error occurred. Please try again later.",
        'downloading': "📥 Downloading and sending music...",
        'added_fav': "⭐ Track added to favorites!",
        'already_fav': "⭐ This track is already in your favorites!",
        'no_favs': "📂 Your favorites list is empty.",
        'fav_title': "⭐ Your favorite tracks:",
        'btn_search': "🔍 Search",
        'btn_favs': "⭐ Favorites",
        'btn_lang': "🌐 Language",
        'btn_help': "ℹ️ Help",
        'btn_back': "🔙 Back",
        'btn_download': "📥 Download",
        'btn_add_fav': "⭐ Add to Favorites"
    }
}

def get_user_lang(user_id):
    users = load_json(USERS_FILE)
    return users.get(str(user_id), 'uz')

def set_user_lang(user_id, lang):
    users = load_json(USERS_FILE)
    users[str(user_id)] = lang
    save_json(USERS_FILE, users)

def get_main_keyboard(lang):
    t = LANGUAGES.get(lang, LANGUAGES['uz'])
    keyboard = [
        [InlineKeyboardButton(t['btn_favs'], callback_data='menu_favs'),
         InlineKeyboardButton(t['btn_lang'], callback_data='menu_lang')],
        [InlineKeyboardButton(t['btn_help'], callback_data='menu_help')]
    ]
    return InlineKeyboardMarkup(keyboard)

def get_lang_keyboard():
    keyboard = [
        [
            InlineKeyboardButton("O'zbekcha 🇺🇿", callback_data='lang_uz'),
            InlineKeyboardButton("Русский 🇷🇺", callback_data='lang_ru'),
            InlineKeyboardButton("English 🇬🇧", callback_data='lang_en')
        ],
        [InlineKeyboardButton("🔙 Orqaga", callback_data='menu_start')]
    ]
    return InlineKeyboardMarkup(keyboard)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    lang = get_user_lang(user.id)
    t = LANGUAGES.get(lang, LANGUAGES['uz'])
    
    if update.message:
        await update.message.reply_text(t['welcome'], reply_markup=get_main_keyboard(lang))
    elif update.callback_query:
        query = update.callback_query
        await query.answer()
        await query.edit_message_text(t['welcome'], reply_markup=get_main_keyboard(lang))

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    lang = get_user_lang(user.id)
    t = LANGUAGES.get(lang, LANGUAGES['uz'])
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(t['btn_back'], callback_data='menu_start')]])
    
    if update.message:
        await update.message.reply_text(t['help'], reply_markup=keyboard)
    elif update.callback_query:
        query = update.callback_query
        await query.answer()
        await query.edit_message_text(t['help'], reply_markup=keyboard)

async def language_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Iltimos tilni tanlang / Пожалуйста, выберите язык / Please select language:", reply_markup=get_lang_keyboard())

async def set_language_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    lang = query.data.split('_')[1]
    user_id = query.from_user.id
    set_user_lang(user_id, lang)
    t = LANGUAGES.get(lang, LANGUAGES['uz'])
    await query.edit_message_text(t['lang_selected'], reply_markup=get_main_keyboard(lang))

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    user = update.effective_user
    lang = get_user_lang(user.id)
    t = LANGUAGES.get(lang, LANGUAGES['uz'])
    
    msg = await update.message.reply_text(t['search_prompt'].format(query=text))
    
    ydl_opts = {
        'format': 'bestaudio/best',
        'noplaylist': True,
        'default_search': 'ytsearch5',
        'quiet': True,
        'socket_timeout': 10
    }
    
    try:
        loop = asyncio.get_running_loop()
        def search():
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                return ydl.extract_info(text, download=False)
        
        info = await loop.run_in_executor(None, search)
        entries = info.get('entries', [])
        if not entries:
            await context.bot.edit_message_text(t['not_found'], chat_id=msg.chat_id, message_id=msg.message_id)
            return
        
        keyboard = []
        for entry in entries[:5]:
            title = entry.get('title', 'Unknown')
            video_id = entry.get('id', '')
            duration = entry.get('duration', 0)
            mins, secs = divmod(duration, 60)
            dur_str = f"{mins}:{secs:02d}"
            button_text = f"🎵 {title[:40]} ({dur_str})"
            keyboard.append([InlineKeyboardButton(button_text, callback_data=f"dl_{video_id}")])
        
        keyboard.append([InlineKeyboardButton(t['btn_back'], callback_data='menu_start')])
        await context.bot.edit_message_text(
            f"🔍 \"{text}\" uchun natijalar:",
            chat_id=msg.chat_id,
            message_id=msg.message_id,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except Exception as e:
        logger.error(f"Search error: {e}")
        await context.bot.edit_message_text(t['error'], chat_id=msg.chat_id, message_id=msg.message_id)

async def download_and_send_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    lang = get_user_lang(user_id)
    t = LANGUAGES.get(lang, LANGUAGES['uz'])
    
    data = query.data
    if data.startswith('dl_'):
        video_id = data.split('_')[1]
        url = f"https://www.youtube.com/watch?v={video_id}"
        
        await query.edit_message_text(t['downloading'])
        
        os.makedirs('downloads', exist_ok=True)
        ydl_opts = {
            'format': 'bestaudio/best',
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'mp3',
                'preferredquality': '192',
            }],
            'outtmpl': f'downloads/{video_id}.%(ext)s',
            'noplaylist': True,
            'quiet': True,
            'socket_timeout': 15
        }
        
        try:
            loop = asyncio.get_running_loop()
            def download():
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    return ydl.extract_info(url, download=True)
            
            await loop.run_in_executor(None, download)
            audio_file = f"downloads/{video_id}.mp3"
            
            if os.path.exists(audio_file):
                with open(audio_file, 'rb') as audio:
                    info_dict = yt_dlp.YoutubeDL({'quiet': True}).extract_info(url, download=False)
                    title = info_dict.get('title', 'Musiqa')
                    performer = info_dict.get('uploader', 'Noma\'lum')
                    
                    fav_keyboard = InlineKeyboardMarkup([
                        [InlineKeyboardButton(t['btn_add_fav'], callback_data=f"fav_add_{video_id}")],
                        [InlineKeyboardButton(t['btn_back'], callback_data='menu_start')]
                    ])
                    
                    await context.bot.send_audio(
                        chat_id=query.message.chat_id,
                        audio=audio,
                        title=title,
                        performer=performer,
                        reply_markup=fav_keyboard
                    )
                await query.message.delete()
                os.remove(audio_file)
            else:
                await query.edit_message_text(t['error'])
        except Exception as e:
            logger.error(f"Download error: {e}")
            try:
                await query.edit_message_text(t['error'])
            except:
                pass

async def add_favorite(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    lang = get_user_lang(user_id)
    t = LANGUAGES.get(lang, LANGUAGES['uz'])
    
    video_id = query.data.split('_')[2]
    url = f"https://www.youtube.com/watch?v={video_id}"
    
    favorites = load_json(FAV_FILE)
    user_favs = favorites.get(str(user_id), [])
    
    if any(item['id'] == video_id for item in user_favs):
        await query.answer(t['already_fav'], show_alert=True)
        return
    
    try:
        ydl_opts = {'quiet': True, 'socket_timeout': 10}
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            title = info.get('title', 'Musiqa')
            performer = info.get('uploader', 'Noma\'lum')
            
            user_favs.append({'id': video_id, 'title': title, 'performer': performer, 'url': url})
            favorites[str(user_id)] = user_favs
            save_json(FAV_FILE, favorites)
            await query.answer(t['added_fav'], show_alert=True)
    except Exception as e:
        logger.error(f"Add favorite error: {e}")
        await query.answer(t['error'], show_alert=True)

async def show_favorites(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    lang = get_user_lang(user_id)
    t = LANGUAGES.get(lang, LANGUAGES['uz'])
    
    favorites = load_json(FAV_FILE)
    user_favs = favorites.get(str(user_id), [])
    
    if not user_favs:
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(t['btn_back'], callback_data='menu_start')]])
        await query.edit_message_text(t['no_favs'], reply_markup=keyboard)
        return
    
    keyboard = []
    for item in user_favs[:10]:
        keyboard.append([InlineKeyboardButton(f"🎵 {item['title'][:40]}", callback_data=f"dl_{item['id']}")])
    keyboard.append([InlineKeyboardButton(t['btn_back'], callback_data='menu_start')])
    
    await query.edit_message_text(t['fav_title'], reply_markup=InlineKeyboardMarkup(keyboard))

async def inline_query(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.inline_query.query
    if not query:
        return
    
    ydl_opts = {
        'format': 'bestaudio/best',
        'noplaylist': True,
        'default_search': 'ytsearch5',
        'quiet': True,
        'socket_timeout': 10
    }
    
    try:
        loop = asyncio.get_running_loop()
        def search():
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                return ydl.extract_info(query, download=False)
        
        info = await loop.run_in_executor(None, search)
        entries = info.get('entries', [])
        results = []
        
        for entry in entries:
            video_id = entry.get('id')
            title = entry.get('title', 'Musiqa')
            performer = entry.get('uploader', 'Noma\'lum')
            url = f"https://www.youtube.com/watch?v={video_id}"
            
            results.append(
                InlineQueryResultAudio(
                    id=video_id,
                    audio_url=url,
                    title=title,
                    performer=performer
                )
            )
        
        await update.inline_query.answer(results, cache_time=5)
    except Exception as e:
        logger.error(f"Inline query error: {e}")

def main():
    start_24_7()
    
    application = Application.builder().token(BOT_TOKEN).build()
    
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("favorites", show_favorites))
    
    application.add_handler(CallbackQueryHandler(start, pattern='^menu_start$'))
    application.add_handler(CallbackQueryHandler(help_command, pattern='^menu_help$'))
    application.add_handler(CallbackQueryHandler(language_menu, pattern='^menu_lang$'))
    application.add_handler(CallbackQueryHandler(show_favorites, pattern='^menu_favs$'))
    application.add_handler(CallbackQueryHandler(set_language_callback, pattern='^lang_(uz|ru|en)$'))
    application.add_handler(CallbackQueryHandler(download_and_send_audio, pattern='^dl_'))
    application.add_handler(CallbackQueryHandler(add_favorite, pattern='^fav_add_'))
    
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_handler(InlineQueryHandler(inline_query))
    
    logger.info("Bot ishga tushdi...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()
