import os, asyncio, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from google import genai
from google.genai import types
from telegram.ext import ApplicationBuilder, MessageHandler, filters

BOT_TOKEN = os.environ["BOT_TOKEN"]
GEMINI_KEY = os.environ["GEMINI_KEY"]
GROUP_LINK = os.environ["GROUP_LINK"]
MODEL = "gemini-2.5-flash"

client = genai.Client(api_key=GEMINI_KEY)

SYSTEM = """Tu ek friendly dost hai jo Hinglish me baat karta hai.
Ladke-ladkiyon ki problems (padhai, career, stress, dosti) ko
dhyan se sunke achhi salah de. Casual, caring tone rakh aur emojis use kar.
Reply chhota rakh (4-6 lines)."""

histories, counts = {}, {}


class Ping(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *a):
        pass


def keep_alive():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), Ping).serve_forever()


def ask(history):
    r = client.models.generate_content(
        model=MODEL,
        contents=history,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM, max_output_tokens=500
        ),
    )
    return r.text


async def reply(update, ctx):
    msg = update.message
    if not msg or not msg.text:
        return
    if msg.chat.type != "private":
        mentioned = f"@{ctx.bot.username}" in msg.text
        r = msg.reply_to_message
        replied = r and r.from_user and r.from_user.id == ctx.bot.id
        if not (mentioned or replied):
            return
    uid = msg.from_user.id
    h = histories.setdefault(uid, [])
    h.append({"role": "user", "parts": [{"text": msg.text}]})
    try:
        text = await asyncio.to_thread(ask, h)
    except Exception:
        h.pop()
        await msg.reply_text("Bhai thodi der baad try kar 😅")
        return
    h.append({"role": "model", "parts": [{"text": text}]})
    if len(h) > 10:
        del h[:2]
    counts[uid] = counts.get(uid, 0) + 1
    if counts[uid] % 4 == 0:
        text += f"\n\n🙌 Help mili ho to is link ko doston ko share kar do: {GROUP_LINK}"
    await msg.reply_text(text)


threading.Thread(target=keep_alive, daemon=True).start()
app = ApplicationBuilder().token(BOT_TOKEN).build()
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, reply))
app.run_polling()
