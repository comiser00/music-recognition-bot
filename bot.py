# نسخه نهایی و کامل - آماده برای استقرار روی Railway

import os
import logging
import json
import requests
import yt_dlp
from dotenv import load_dotenv

from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from telegram.request import HTTPXRequest

# --- بخش ضروری برای استقرار روی Railway ---
# این بخش محتوای کوکی را از متغیرهای سرور می‌خواند و فایل cookies.txt را ایجاد می‌کند
cookie_content = os.getenv("COOKIE_FILE_CONTENT")
if cookie_content:
    try:
        with open("cookies.txt", "w", encoding='utf-8') as f:
            f.write(cookie_content)
        logging.info("فایل cookies.txt با موفقیت از متغیر محیطی ساخته شد.")
    except Exception as e:
        logging.error(f"خطا در ساخت فایل cookies.txt از متغیر محیطی: {e}")
# ------------------------------------

# این خط برای خواندن فایل .env هنگام تست روی کامپیوتر شخصی است
load_dotenv()

# --- مرحله ۱: بارگذاری توکن‌ها و تنظیمات اولیه ---
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
AUDD_TOKEN = os.getenv("AUDD_API_TOKEN")

if not TELEGRAM_TOKEN or not AUDD_TOKEN:
    print("خطا: لطفاً توکن‌های ربات تلگرام و AudD.io را در فایل .env یا متغیرهای محیطی سرور تنظیم کنید.")
    exit()

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


# --- مرحله ۲: تعریف دستورات ربات (Handlers) ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_name = update.effective_user.first_name
    await update.message.reply_html(
        f"سلام {user_name}! 👋\n\nیک پیام صوتی یا فایل آهنگ برای من بفرست تا آن را شناسایی و برایت ارسال کنم.",
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "کافیه یک فایل صوتی، ویدیو یا پیام صوتی برای من بفرستی. من آهنگ را پیدا کرده و فایل آن را برایت ارسال می‌کنم.")


async def recognize_audio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message

    if message.audio:
        file_id = message.audio.file_id
    elif message.voice:
        file_id = message.voice.file_id
    elif message.video:
        file_id = message.video.file_id
    else:
        return

    processing_message = None
    try:
        processing_message = await message.reply_text("🔍 در حال تحلیل موسیقی...")

        audio_file = await context.bot.get_file(file_id)
        file_path = f"{file_id}.tmp"
        await audio_file.download_to_drive(file_path)

        with open(file_path, 'rb') as f:
            data = {'api_token': AUDD_TOKEN, 'return': 'apple_music,spotify'}
            files = {'file': f}
            response = requests.post('https://api.audd.io/', data=data, files=files, timeout=30)

        result_data = response.json()
        os.remove(file_path)

        if result_data.get('status') == 'success' and result_data.get('result') is not None:
            result = result_data['result']
            title = result.get('title', 'Unknown Title')
            artist = result.get('artist', 'Unknown Artist')

            await processing_message.edit_text(
                f"✅ آهنگ پیدا شد: **{artist} - {title}**\n\n📥 در حال آماده‌سازی برای ارسال...", parse_mode='Markdown')

            downloaded_file_path = None
            source = None
            search_query = f"{artist} {title}"

            try:
                logger.info(f"تلاش برای دانلود '{search_query}' از یوتیوب...")
                ydl_opts_youtube = {
                    'format': 'bestaudio[ext=m4a]/bestaudio/best',
                    'outtmpl': f'%(id)s.%(ext)s',
                    'quiet': True,
                    'default_search': 'ytsearch1',
                    'cookiefile': 'cookies.txt',
                }
                with yt_dlp.YoutubeDL(ydl_opts_youtube) as ydl:
                    info = ydl.extract_info(search_query, download=True)
                    if not (info and ('entries' in info and info['entries'])):
                        raise ValueError("نتیجه‌ای در یوتیوب پیدا نشد.")
                    entry = info['entries'][0]
                    downloaded_file_path = ydl.prepare_filename(entry)
                    source = "YouTube"

            except Exception as youtube_error:
                logger.warning(f"دانلود از یوتیوب ناموفق بود: {youtube_error}")
                downloaded_file_path = None

                try:
                    logger.info(f"تلاش برای دانلود '{search_query}' از SoundCloud...")
                    await processing_message.edit_text(
                        f"⚠️ جستجو در یوتیوب ناموفق بود.\n\n🔄 در حال تلاش از طریق SoundCloud...", parse_mode='Markdown')

                    ydl_opts_soundcloud = {
                        'format': 'bestaudio/best',
                        'outtmpl': f'%(id)s.%(ext)s',
                        'quiet': True,
                        'default_search': 'scsearch1',
                        'cookiefile': 'cookies.txt',
                    }
                    with yt_dlp.YoutubeDL(ydl_opts_soundcloud) as ydl:
                        info = ydl.extract_info(search_query, download=True)
                        if not (info and ('entries' in info and info['entries'])):
                            raise ValueError("نتیجه‌ای در SoundCloud پیدا نشد.")
                        entry = info['entries'][0]
                        downloaded_file_path = ydl.prepare_filename(entry)
                        source = "SoundCloud"

                except Exception as soundcloud_error:
                    logger.error(f"دانلود از SoundCloud نیز ناموفق بود: {soundcloud_error}")
                    await processing_message.edit_text(f"✅ آهنگ پیدا شد: **{artist} - {title}**\n\n"
                                                       f"❌ متاسفانه در پیدا کردن فایل صوتی از تمام منابع شکست خوردم.")
                    return

            if downloaded_file_path and os.path.exists(downloaded_file_path):
                logger.info(f"آهنگ با موفقیت از {source} دانلود شد: {downloaded_file_path}")
                try:
                    await context.bot.send_audio(
                        chat_id=update.effective_chat.id,
                        audio=open(downloaded_file_path, 'rb'),
                        title=title,
                        performer=artist,
                        reply_to_message_id=message.message_id
                    )
                    await processing_message.delete()
                finally:
                    os.remove(downloaded_file_path)
        else:
            await processing_message.edit_text("❌ متاسفانه نتونستم این آهنگ رو پیدا کنم.")

    except Exception as e:
        logger.error(f"خطایی در حین پردازش کلی رخ داد: {e}", exc_info=True)
        if processing_message:
            await processing_message.edit_text("یک خطای داخلی رخ داد. لطفاً بعداً دوباره تلاش کنید.")
        else:
            await message.reply_text("یک خطای داخلی رخ داد. لطفاً بعداً دوباره تلاش کنید.")


# --- مرحله ۳: تابع اصلی برای اجرای ربات ---

def main() -> None:
    """این تابع ربات را استارت می‌زند و آن را در حال اجرا نگه می‌دارد."""
    print("ربات در حال آماده‌سازی برای اجرا...")

    request = HTTPXRequest(connect_timeout=10, read_timeout=30)
    application = Application.builder().token(TELEGRAM_TOKEN).request(request).build()

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(MessageHandler(filters.AUDIO | filters.VOICE | filters.VIDEO, recognize_audio))

    print("ربات با موفقیت اجرا شد. برای متوقف کردن Ctrl+C را فشار دهید.")
    application.run_polling()


if __name__ == '__main__':
    main()
# A small change to trigger new deployment