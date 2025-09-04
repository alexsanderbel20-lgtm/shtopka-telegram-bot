import os
import asyncio
import logging
from typing import Optional, List
from telegram import Update
from telegram.constants import ChatAction
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    from openai import OpenAI
except Exception as e:
    raise RuntimeError("OpenAI SDK is required. Install with: pip install openai") from e

OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
oai = OpenAI()  # reads OPENAI_API_KEY from env

def _parse_ids(env: Optional[str]) -> Optional[List[int]]:
    if not env: return None
    ids = []
    for p in env.split(","):
        p = p.strip()
        if not p: continue
        try: ids.append(int(p))
        except ValueError: logger.warning("Bad user id in ALLOWED_USER_IDS: %s", p)
    return ids or None

ALLOWED_USER_IDS = _parse_ids(os.getenv("ALLOWED_USER_IDS"))

async def ask_llm(text: str) -> str:
    resp = oai.responses.create(
        model=OPENAI_MODEL,
        input=[{"role":"user","content":[{"type":"text","text":text}]}],
    )
    return (resp.output_text or "").strip() or "…"

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    await update.message.reply_text(f"Привет, {u.first_name if u and u.first_name else 'друг'}! Напиши сообщение — отвечу.\n/help — помощь.")

async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Команды:\n/start — приветствие\n/help — помощь\nПросто отправь текст — отвечу.")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text: return
    u = update.effective_user
    if ALLOWED_USER_IDS and (u is None or u.id not in ALLOWED_USER_IDS):
        await update.message.reply_text("Доступ к боту ограничен.")
        return
    await update.message.chat.send_action(ChatAction.TYPING)
    try:
        ans = await ask_llm(update.message.text.strip())
    except Exception as e:
        logger.exception("LLM error: %s", e)
        await update.message.reply_text("Ошибка запроса к модели. Попробуй позже.")
        return
    MAXLEN = 4000
    if len(ans) <= MAXLEN:
        await update.message.reply_text(ans)
    else:
        cur = 0; buf=[]
        for line in ans.splitlines(True):
            if cur + len(line) > MAXLEN:
                await update.message.reply_text("".join(buf)); buf=[line]; cur=len(line)
            else:
                buf.append(line); cur += len(line)
        if buf: await update.message.reply_text("".join(buf))

async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    logger.exception("Unhandled error: %s", context.error)

def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token: raise RuntimeError("TELEGRAM_BOT_TOKEN is missing")
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_error_handler(on_error)
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)

if __name__ == "__main__":
    main()
