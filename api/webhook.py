# language: Python 3.12
# file: api/webhook.py
# runtime: Vercel Serverless Function
# note: pure stdlib — no deps, cold start cepet, gak butuh requirements

import json
import os
import urllib.request
import urllib.error

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
API_KEY        = os.environ["AI_API_KEY"]
BASE_URL       = os.environ.get("AI_BASE_URL", "https://bansos.gratis/v1")
MODEL          = os.environ.get("AI_MODEL", "deepseek-v4.1-flash-1017")

SYSTEM_PROMPT = "Kamu asisten AI yang membantu dan ramah. Jawab ringkas, jelas, bahasa Indonesia."


def send_message(chat_id: int, text: str):
    """Kirim pesan balik ke Telegram — chunk ke 4000 char (limit 4096)."""
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    for chunk in [text[i:i + 4000] for i in range(0, len(text), 4000)]:
        try:
            payload = json.dumps({
                "chat_id": chat_id,
                "text": chunk,
                "parse_mode": "Markdown",
            }).encode()
            req = urllib.request.Request(
                url, data=payload,
                headers={"Content-Type": "application/json"},
            )
            urllib.request.urlopen(req, timeout=8)
        except Exception:
            # fallback tanpa markdown
            payload = json.dumps({"chat_id": chat_id, "text": chunk}).encode()
            req = urllib.request.Request(
                url, data=payload,
                headers={"Content-Type": "application/json"},
            )
            try:
                urllib.request.urlopen(req, timeout=8)
            except Exception:
                pass


def ask_ai(text: str) -> str:
    """Panggil AI provider — OpenAI-compatible chat completions."""
    url = f"{BASE_URL}/chat/completions"
    payload = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
    }).encode()
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=9) as resp:
            data = json.loads(resp.read().decode())
            return data["choices"][0]["message"]["content"] or "(kosong)"
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:200]
        return f"⚠️ AI error {e.code}: {body}"
    except Exception as e:
        return f"⚠️ error: {type(e).__name__}: {e}"


def handler(request, response):
    """Entry point Vercel — semua route masuk ke sini."""
    if request.method == "GET":
        return response.status(200).send("Telegram bot webhook aktif.")

    if request.method != "POST":
        return response.status(405).send("Method not allowed")

    # parse body
    try:
        body = request.body
        if isinstance(body, bytes):
            body = body.decode("utf-8")
        update = json.loads(body)
    except Exception:
        return response.status(200).send("ok")

    message = update.get("message") or update.get("edited_message")
    if not message:
        return response.status(200).send("ok")

    chat_id = message.get("chat", {}).get("id")
    text = (message.get("text") or "").strip()
    if not chat_id or not text:
        return response.status(200).send("ok")

    # /start
    if text == "/start":
        send_message(
            chat_id,
            f"hai! bot aktif.\nmodel: {MODEL}\n\nketik apa aja buat mulai."
        )
        return response.status(200).send("ok")

    # /model
    if text == "/model":
        send_message(chat_id, f"model aktif: {MODEL}")
        return response.status(200).send("ok")

    # pesan biasa → tanya AI
    reply = ask_ai(text)
    send_message(chat_id, reply)
    return response.status(200).send("ok")
