# file: api/webhook.py
# runtime: Vercel Python (@vercel/python)
# pure stdlib — gak butuh requirements

import json
import os
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler


TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
API_KEY        = os.environ["AI_API_KEY"]
BASE_URL       = os.environ.get("AI_BASE_URL", "https://bansos.gratis/v1")
MODEL          = os.environ.get("AI_MODEL", "deepseek-v4.1-flash-1017")

SYSTEM_PROMPT = "Kamu asisten AI yang membantu dan ramah. Jawab ringkas, jelas, bahasa Indonesia."

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)


def send_message(chat_id: int, text: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    for chunk in [text[i:i + 4000] for i in range(0, len(text), 4000)]:
        for parse_mode in ("Markdown", None):
            payload = {"chat_id": chat_id, "text": chunk}
            if parse_mode:
                payload["parse_mode"] = parse_mode
            try:
                req = urllib.request.Request(
                    url,
                    data=json.dumps(payload).encode(),
                    headers={
                        "Content-Type": "application/json",
                        "User-Agent": BROWSER_UA,
                    },
                )
                urllib.request.urlopen(req, timeout=8)
                break
            except Exception:
                continue


def _ai_request(payload: dict, extra_headers: dict):
    url = f"{BASE_URL.rstrip('/')}/chat/completions"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}",
        "User-Agent": BROWSER_UA,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
        "Origin": BASE_URL.rstrip("/"),
        "Referer": BASE_URL.rstrip("/") + "/",
    }
    headers.update(extra_headers)

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=9) as resp:
        return json.loads(resp.read().decode())


def ask_ai(text: str) -> str:
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        "stream": False,
    }

    last_err = None

    # percobaan 1: header browser penuh
    # percobaan 2: tambah referer openai-style (kalau provider pakai CF extra check)
    # percobaan 3: minim header standar
    attempts = [
        {},
        {"HTTP-Referer": "https://ryooxitbot.vercel.app",
         "X-Title": "RyooXit Bot"},
        {"X-Requested-With": "XMLHttpRequest"},
    ]

    for extra in attempts:
        try:
            data = _ai_request(payload, extra)
            return data["choices"][0]["message"]["content"] or "(kosong)"
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode()[:300]
            except Exception:
                body = ""
            last_err = f"AI error {e.code}: {body}"
            # 401/403/1010 → coba attempt berikutnya dengan header beda
            if e.code in (401, 403, 429, 500, 502, 503, 504):
                continue
            break
        except Exception as e:
            last_err = f"{type(e).__name__}: {e}"
            continue

    return f"⚠️ {last_err}"


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("Telegram bot webhook aktif.".encode())

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            update = json.loads(raw.decode("utf-8"))
        except Exception:
            self._reply("ok")
            return

        message = update.get("message") or update.get("edited_message")
        if message:
            chat_id = message.get("chat", {}).get("id")
            text = (message.get("text") or "").strip()

            if chat_id and text:
                if text == "/start":
                    send_message(
                        chat_id,
                        f"hai! bot aktif.\nmodel: {MODEL}\n\nketik apa aja buat mulai."
                    )
                elif text == "/model":
                    send_message(chat_id, f"model aktif: {MODEL}")
                else:
                    send_message(chat_id, ask_ai(text))

        self._reply("ok")

    def _reply(self, text: str):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(text.encode())

    def log_message(self, fmt, *args):
        pass
