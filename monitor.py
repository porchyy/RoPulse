import ctypes
import io
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from tkinter import Button, Entry, Label, StringVar, Tk, simpledialog, messagebox

from PIL import ImageGrab

PORT = 8765
INTERVAL = 600
TOKEN = secrets.token_urlsafe(24)
state = {"data": None, "received": 0.0}
state_lock = threading.Lock()
stop = threading.Event()


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/status" or self.headers.get("Authorization") != "Bearer " + TOKEN:
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError("invalid size")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("invalid data")
            for key in ("name", "display_name", "place", "uptime", "ping"):
                if not isinstance(data.get(key), str) or len(data[key]) > 256:
                    raise ValueError("invalid field")
            with state_lock:
                state.update(data=data, received=time.monotonic())
        except (ValueError, UnicodeError, json.JSONDecodeError):
            self.send_error(400)
            return
        self.send_response(204)
        self.end_headers()

    def log_message(self, format, *args):
        pass


def capture_window():
    user32 = ctypes.windll.user32
    user32.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
    user32.FindWindowW.restype = ctypes.c_void_p
    user32.IsIconic.argtypes = [ctypes.c_void_p]
    hwnd = user32.FindWindowW(None, "Roblox")
    if not hwnd or user32.IsIconic(hwnd):
        raise RuntimeError("ไม่พบหน้าต่าง Roblox หรือหน้าต่างถูกย่อ")
    image = ImageGrab.grab(window=hwnd)
    image.thumbnail((1920, 1080))
    output = io.BytesIO()
    image.convert("RGB").save(output, format="JPEG", quality=80)
    return output.getvalue()


def send_webhook(url, data, screenshot, capture_error):
    fields = [
        {"name": title, "value": data.get(key, "ไม่พร้อมใช้งาน"), "inline": True}
        for title, key in [("Player Name", "name"), ("Display Name", "display_name"),
                           ("แมพ", "place"), ("เวลาออนไลน์", "uptime"), ("Ping", "ping")]
    ]
    embed = {"title": "🟢 สถานะ Roblox", "color": 0x2ECC71, "fields": fields}
    if screenshot:
        embed["image"] = {"url": "attachment://roblox.jpg"}
    else:
        embed["description"] = "จับภาพไม่ได้: " + capture_error[:500]
    payload = json.dumps({"embeds": [embed], "allowed_mentions": {"parse": []}}, ensure_ascii=False).encode("utf-8")
    boundary = "----RobloxMonitor" + secrets.token_hex(16)
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"payload_json\"\r\n"
            "Content-Type: application/json\r\n\r\n").encode() + payload + b"\r\n"
    if screenshot:
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"files[0]\"; "
                 "filename=\"roblox.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n").encode() + screenshot + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    request = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}, method="POST")
    with urllib.request.urlopen(request, timeout=20) as response:
        if not 200 <= response.status < 300:
            raise RuntimeError(f"HTTP {response.status}")


def main():
    root = Tk()
    root.title("Roblox Discord Monitor")
    root.geometry("540x220")
    url = simpledialog.askstring("Discord Webhook", "ใส่ Discord Webhook URL:", show="*", parent=root)
    if not url:
        root.destroy()
        return
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "discord.com" or not parsed.path.startswith("/api/webhooks/"):
        messagebox.showerror("Webhook", "กรุณาใส่ Discord Webhook URL ที่ถูกต้อง")
        root.destroy()
        return
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Receiver)
    except OSError as exc:
        messagebox.showerror("เริ่มโปรแกรมไม่ได้", f"เปิดพอร์ต {PORT} ไม่ได้: {exc}")
        root.destroy()
        return
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    status = StringVar(value="กำลังเริ่มทำงาน")
    Label(root, text="กำลังจับภาพ Roblox และส่ง Discord ทุก 10 นาที").pack(pady=8)
    Label(root, text="คัดลอกรหัสนี้ไปใส่ในสคริปต์ Luau:").pack()
    token_field = Entry(root, width=40, font=("Consolas", 10))
    token_field.insert(0, TOKEN)
    token_field.config(state="readonly")
    token_field.pack()
    Label(root, textvariable=status, wraplength=500).pack(pady=8)

    def close():
        stop.set()
        server.shutdown()
        server.server_close()
        root.destroy()

    Button(root, text="หยุดโปรแกรม", command=close).pack()
    root.protocol("WM_DELETE_WINDOW", close)

    def worker():
        while not stop.is_set():
            with state_lock:
                data = state["data"] if time.monotonic() - state["received"] < 60 else None
            try:
                screenshot, capture_error = capture_window(), ""
            except Exception as exc:
                screenshot, capture_error = None, str(exc)
            try:
                send_webhook(url, data or {}, screenshot, capture_error)
                result = "ส่งแล้ว" if data else "ส่งแล้ว — ยังไม่ได้รับข้อมูลจากสคริปต์ในเกม"
            except Exception as exc:
                result = "ส่งไม่สำเร็จ: " + str(exc)
            if not stop.is_set():
                root.after(0, status.set, result)
            stop.wait(INTERVAL)

    threading.Thread(target=worker, daemon=True).start()
    root.mainloop()


if __name__ == "__main__":
    main()
