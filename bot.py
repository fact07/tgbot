import os, time, asyncio, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from google import genai
from google.genai import types
from telegram.ext import ApplicationBuilder, MessageHandler, filters

BOT_TOKEN = os.environ["BOT_TOKEN"]
GEMINI_KEY = os.environ["GEMINI_KEY"]
GROUP_LINK = os.environ["GROUP_LINK"]

# Pehla model MODEL variable se, baaki backup agar pehla busy/band ho
MAIN_MODEL = os.environ.get("MODEL", "gemini-3.8-flash")
BACKUPS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash"]
MODELS = [MAIN_MODEL] + [m for m in BACKUPS if m != MAIN_MODEL]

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
    errors = []
    for model in MODELS:
        for attempt in range(2):
            try:
                r = client.models.generate_content(
                    model=model,
                    contents=history,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM, max_output_tokens=500
                    ),
                )
                return r.text or "Hmm, samajh nahi aaya bhai, dobara bol? 😅"
            except Exception as e:
                err = repr(e)
                print(f"GEMINI ERROR [{model}]:", err, flush=True)
                errors.append(f"{model}: {err[:120]}")
                if "503" in err or "UNAVAILABLE" in err:
                    time.sleep(1.5)  # busy hai, ek baar phir try
                    continue
                break  # 404/429 etc: agle model pe jao
    raise RuntimeError(" | ".join(errors))


async def reply(update, ctx):
    msg = update.message
    if not msg or not msg.text:
        return
    is_private = msg.chat.type == "private"
    if not is_private:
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
    except Exception as e:
        h.pop()
        note = "Bhai thodi der baad try kar 😅"
        if is_private:
            note += f"\n\n(debug: {str(e)[:350]})"
        await msg.reply_text(note)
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
