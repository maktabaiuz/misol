#!/usr/bin/env python3
"""
Telegram Bot - Video → Dumaloq Video (Video Note) Konvertor
============================================================
Kerakli kutubxonalar:
    pip install python-telegram-bot==20.7
    sudo apt install ffmpeg  (yoki brew install ffmpeg)

Ishlatish:
    1. BOT_TOKEN ni o'zgartiring
    2. python telegram_bot.py
"""

import os
import asyncio
import subprocess
import tempfile
import logging

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ─── SOZLAMALAR ───────────────────────────────────────────────────────────────

BOT_TOKEN = "8706318463:AAGooBhv6nGQMaDjDWEXXYfkckkcfdprx8s"  # @BotFather dan oling

# Dumaloq video (video note) maksimal hajmi: 640x640, max 60 soniya
MAX_DIAMETER = 640   # piksel
MAX_DURATION = 60    # soniya (telegram cheklovi)

# ─── LOGGING ──────────────────────────────────────────────────────────────────

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ─── HANDLERLAR ───────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Foydalanuvchi /start bosganda ishlaydi."""
    user = update.effective_user
    await update.message.reply_text(
        f"👋 Xush kelibsiz, {user.first_name}!\n\n"
        "📹 Menga istalgan video yuboring — men uni "
        "dumaloq video formatiga (video note) aylantirib qaytaraman.\n\n"
        "⚠️ Eslatma: Video 60 soniyadan qisqa bo'lishi kerak."
    )


async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Foydalanuvchi video yuborganda ishlaydi."""
    message = update.message

    # Video yoki Document (video fayl) bo'lishi mumkin
    video = message.video or (
        message.document
        if message.document and message.document.mime_type.startswith("video/")
        else None
    )

    if video is None:
        await message.reply_text("❌ Iltimos, video fayl yuboring.")
        return

    # Davomiyligi tekshiramiz (faqat video uchun, document uchun mavjud emas)
    duration = getattr(video, "duration", None)
    if duration and duration > MAX_DURATION:
        await message.reply_text(
            f"⚠️ Video juda uzun ({duration} soniya).\n"
            f"Telegram video note uchun maksimal muddat {MAX_DURATION} soniya."
        )
        return

    processing_msg = await message.reply_text("⏳ Video qayta ishlanmoqda, iltimos kuting...")

    tmp_dir = tempfile.mkdtemp()
    input_path  = os.path.join(tmp_dir, "input.mp4")
    output_path = os.path.join(tmp_dir, "output.mp4")

    try:
        # 1. Videoni yuklab olamiz
        file = await context.bot.get_file(video.file_id)
        await file.download_to_drive(input_path)
        logger.info("Video yuklandi: %s", input_path)

        # 2. FFmpeg bilan dumaloq formatga aylantiramiz
        #    - crop: kvadrat qilib kesib olamiz (markazdan)
        #    - scale: 640x640 ga o'lchaymiz
        #    - vf: aylana niqob qo'shamiz (Telegram o'zi ham qo'shadi, lekin sof bo'lsin)
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-i", input_path,
            "-vf",
            (
                f"crop=min(iw\\,ih):min(iw\\,ih),"
                f"scale={MAX_DIAMETER}:{MAX_DIAMETER},"
                f"format=yuv420p"
            ),
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "23",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            output_path,
        ]

        result = subprocess.run(
            ffmpeg_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=300,
        )

        if result.returncode != 0:
            error_text = result.stderr.decode("utf-8", errors="replace")[-500:]
            logger.error("FFmpeg xatosi:\n%s", error_text)
            await processing_msg.edit_text(
                "❌ Video qayta ishlashda xato yuz berdi.\n"
                "Boshqa video yuboring yoki formati to'g'ri ekanligini tekshiring."
            )
            return

        logger.info("Video konvertatsiya qilindi: %s", output_path)

        # 3. Dumaloq video (video_note) sifatida yuboramiz
        with open(output_path, "rb") as video_file:
            await context.bot.send_video_note(
                chat_id=message.chat_id,
                video_note=video_file,
                length=MAX_DIAMETER,        # doira diametri (piksel)
                reply_to_message_id=message.message_id,
            )

        await processing_msg.edit_text("✅ Mana, dumaloq videongiz tayyor!")
        logger.info("Dumaloq video yuborildi.")

    except subprocess.TimeoutExpired:
        await processing_msg.edit_text(
            "⏱ Vaqt tugadi. Video juda katta yoki murakkab. "
            "Kichikroq video yuboring."
        )
    except Exception as e:
        logger.exception("Kutilmagan xato: %s", e)
        await processing_msg.edit_text(
            "❌ Xato yuz berdi. Iltimos qayta urinib ko'ring."
        )
    finally:
        # Vaqtinchalik fayllarni tozalaymiz
        for path in (input_path, output_path):
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
        try:
            os.rmdir(tmp_dir)
        except OSError:
            pass


async def handle_other(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Video bo'lmagan xabarlarga javob beradi."""
    await update.message.reply_text(
        "📹 Iltimos, video yuboring — men uni dumaloq formatga aylantiraman."
    )


# ─── MAIN ─────────────────────────────────────────────────────────────────────

def main() -> None:
    if BOT_TOKEN == "BU_YERGA_BOT_TOKENINGIZNI_KIRITING":
        print("❌ Xato: BOT_TOKEN ni o'zgartiring!")
        print("   @BotFather dan token olib, telegram_bot.py faylida BOT_TOKEN ga kiriting.")
        return

    app = Application.builder().token(BOT_TOKEN).build()

    # Handlerlarni ro'yxatdan o'tkazamiz
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.VIDEO | filters.Document.VIDEO, handle_video))
    app.add_handler(MessageHandler(~filters.VIDEO & ~filters.Document.VIDEO & ~filters.COMMAND, handle_other))

    logger.info("Bot ishga tushdi ✅")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()