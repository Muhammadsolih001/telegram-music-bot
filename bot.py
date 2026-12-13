from keep_alive import start_24_7
start_24_7()

import os
import telebot
import yt_dlp
from telebot import types

BOT_TOKEN = os.getenv('BOT_TOKEN')

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN muhit o'zgaruvchisi topilmadi!")

bot = telebot.TeleBot(BOT_TOKEN)

@bot.message_handler(commands=['start', 'help'])

def send_welcome(message):
    welcome_text = (
        "Assalomu alaykum! Musiqa botiga xush kelibsiz.\n"
        "Menga qo'shiq nomini yoki ijrochisini yuboring, men uni sizga topib beraman!"
    )
    bot.reply_to(message, welcome_text)

@bot.message_handler(func=lambda message: True)

def search_and_download_music(message):
    query = message.text
    msg = bot.reply_to(message, f"🔍 \"{query}\" qidirilmoqda va yuklab olinmoqda...")

    ydl_opts = {
        'format': 'bestaudio/best',
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '192',
        }],
        'outtmpl': 'downloads/%(id)s.%(ext)s',
        'noplaylist': True,
        'default_search': 'ytsearch1',
        'quiet': True
    }

    try:
        os.makedirs('downloads', exist_ok=True)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query, download=True)
            if 'entries' in info:
                info = info['entries'][0]
            
            audio_id = info['id']
            audio_file = f"downloads/{audio_id}.mp3"
            title = info.get('title', 'Musiqa')
            performer = info.get('uploader', 'Noma\'lum')

            if os.path.exists(audio_file):
                with open(audio_file, 'rb') as audio:
                    bot.send_audio(message.chat.id, audio, title=title, performer=performer)
                bot.delete_message(message.chat.id, msg.message_id)
                os.remove(audio_file)
            else:
                bot.edit_message_text("❌ Musiqani qayta ishlashda xatolik yuz berdi.", message.chat.id, msg.message_id)
    except Exception as e:
        bot.edit_message_text(f"❌ Xatolik yuz berdi: {str(e)}", message.chat.id, msg.message_id)

if __name__ == '__main__':
    print("Bot ishga tushdi...")
    bot.infinity_polling()
