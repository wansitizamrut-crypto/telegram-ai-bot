# language: Python 3.11
# file: main.py
# runtime: Docker / Koyeb
# deps: python-telegram-bot>=21.6, openai>=1.54
# note: polling mode — bot connect langsung ke Telegram, no public URL

import asyncio
import logging
import os

from openai import OpenAI
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("bot")

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
API_KEY        = os.environ["AI_API_KEY"]
BASE_URL       = os.environ.get("AI_BASE_URL", "https://bansos.gratis/v1")
MODEL          = os.environ.get("AI_MODEL", "deepseek-v4.1-flash-1017")

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

SYSTEM_PROMPT = "Kamu asisten AI yang membantu dan ramah. Jawab ringkas, jelas, bahasa Indonesia."

# simple rate limiter — 20 RPM = 1 request per 3 detik (biar gak kena 429)
_last_call = 0.0
MIN_INTERVAL = 3.0


async def throttle():
    """Pastiin jeda antar request AI minimal 3 detik."""
    global _last_call
    now = asyncio.get_event_loop().time()
    wait = MIN_INTERVAL - (now - _last_call)
    if wait > 0:
        await asyncio.sleep(wait)
    _last_call = asyncio.get_event_loop().time()


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"hai! bot aktif.\nmodel: `{MODEL}`\n\nketik apa aja buat mulai.",
        parse_mode="Markdown",
    )


async def cmd_model(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"model aktif: `{MODEL}`", parse_mode="Markdown")


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()
    if not text:
        return

    await update.message.chat.send_action("typing")

    try:
        await throttle()
        resp = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
        )
        reply = resp.choices[0].message.content or "(kosong)"
    except Exception as e:
        log.exception("AI call failed")
        reply = f"⚠️ error: {type(e).__name__}: {e}"

    # Telegram limit 4096 char per message
    for chunk in [reply[i:i + 4000] for i in range(0, len(reply), 4000)]:
        try:
            await update.message.reply_text(chunk, parse_mode="Markdown")
        except Exception:
            await update.message.reply_text(chunk)


async def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("model", cmd_model))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    log.info("bot polling aktif · model=%s · base=%s", MODEL, BASE_URL)

    await app.initialize()
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)

    # jalan terus — Koyeb/Docker yang atur hidup-mati
    try:
        await asyncio.Event().wait()
    finally:
        log.info("shutdown")
        await app.updater.stop()
        await app.stop()
        await app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
