import ctypes
import io
import json
import ntpath
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ctypes import wintypes
from tkinter import Button, Entry, Label, StringVar, Tk, simpledialog, messagebox

from PIL import ImageGrab

PORT = 8765
INTERVAL = 600
HEARTBEAT_TIMEOUT = 60
TOKEN = secrets.token_urlsafe(24)
state = {"data": None, "received": 0.0}
state_lock = threading.Lock()
stop = threading.Event()


def valid_webhook_url(url):
    try:
        parsed = urllib.parse.urlsplit(url)
        return parsed.scheme == "https" and parsed.hostname == "discord.com" and parsed.path.startswith("/api/webhooks/")
    except ValueError:
        return False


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


def window_process_name(hwnd):
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    pid = wintypes.DWORD()
    if not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
        return ""
    handle = kernel32.OpenProcess(0x1000, False, pid.value)
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(32768)
        path = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)):
            return ""
        return ntpath.basename(path.value).lower()
    finally:
        kernel32.CloseHandle(handle)


def capture_window():
    user32 = ctypes.windll.user32
    user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_wchar_p, ctypes.c_wchar_p]
    user32.FindWindowExW.restype = wintypes.HWND
    user32.IsIconic.argtypes = [ctypes.c_void_p]
    hwnd = None
    while True:
        hwnd = user32.FindWindowExW(None, hwnd, None, "Roblox")
        if not hwnd:
            raise RuntimeError("Roblox window not found or minimized")
        if not user32.IsIconic(hwnd) and window_process_name(hwnd) in ("robloxplayerbeta.exe", "windows10universal.exe"):
            break
    image = ImageGrab.grab(window=hwnd)
    image.thumbnail((1920, 1080))
    output = io.BytesIO()
    image.convert("RGB").save(output, format="JPEG", quality=80)
    return output.getvalue()


def send_webhook(url, data, screenshot, capture_error):
    fields = [
        {"name": title, "value": data.get(key, "Unavailable"), "inline": True}
        for title, key in [("Player Name", "name"), ("Display Name", "display_name"),
                           ("Map", "place"), ("Uptime", "uptime"), ("Ping", "ping")]
    ]
    embed = {"title": "🟢 Roblox Monitor", "color": 0x2ECC71, "fields": fields}
    if screenshot:
        embed["image"] = {"url": "attachment://roblox.jpg"}
    else:
        embed["description"] = "Screenshot unavailable: " + capture_error[:500]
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


def send_disconnect_alert(url, data):
    payload = json.dumps({
        "embeds": [{
            "title": "🔴 Roblox connection lost",
            "description": "No game update for 60 seconds. Roblox may have disconnected, or the status script may have stopped.",
            "color": 0xE74C3C,
            "fields": [{"name": "Player", "value": data["name"] or "Unavailable"}],
        }],
        "allowed_mentions": {"parse": []},
    }).encode("utf-8")
    request = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(request, timeout=20) as response:
        if not 200 <= response.status < 300:
            raise RuntimeError(f"HTTP {response.status}")


def game_data_expired(data, received, now):
    return data is not None and now - received >= HEARTBEAT_TIMEOUT


def next_send_delay(started, now):
    return max(0, INTERVAL - (now - started))


def send_cycle(url, data, stopped):
    try:
        screenshot, capture_error = capture_window(), ""
    except Exception as exc:
        screenshot, capture_error = None, str(exc)
    if stopped.is_set():
        return None
    try:
        send_webhook(url, data or {}, screenshot, capture_error)
    except Exception as exc:
        if capture_error:
            raise RuntimeError(f"{exc} — Screenshot unavailable: {capture_error}") from exc
        raise
    return capture_error


def main():
    root = Tk()
    root.title("Roblox Discord Monitor")
    root.geometry("540x250")
    url = simpledialog.askstring("Discord Webhook", "Enter Discord Webhook URL:", show="*", parent=root)
    if not url:
        root.destroy()
        return
    if not valid_webhook_url(url):
        messagebox.showerror("Webhook", "Please enter a valid Discord Webhook URL")
        root.destroy()
        return
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Receiver)
    except OSError as exc:
        messagebox.showerror("Could not start", f"Could not open port {PORT}: {exc}")
        root.destroy()
        return
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    status = StringVar(value="Starting")
    connection = StringVar(value="Waiting for game data")
    Label(root, text="Capturing Roblox and sending to Discord every 10 minutes").pack(pady=8)
    Label(root, text="Copy this token into the Luau script:").pack()
    token_field = Entry(root, width=40, font=("Consolas", 10))
    token_field.insert(0, TOKEN)
    token_field.config(state="readonly")
    token_field.pack()
    Label(root, textvariable=status, wraplength=500).pack(pady=8)
    Label(root, textvariable=connection, wraplength=500).pack()

    def update_connection():
        with state_lock:
            connected = state["data"] is not None and not game_data_expired(state["data"], state["received"], time.monotonic())
        connection.set("Game data received" if connected else "Waiting for game data or data expired")
        root.after(1000, update_connection)

    update_connection()

    def close():
        stop.set()
        server.shutdown()
        server.server_close()
        root.destroy()

    Button(root, text="Stop", command=close).pack()
    root.protocol("WM_DELETE_WINDOW", close)

    def watch_disconnect():
        alerted = False
        retry_at = 0
        while not stop.wait(5):
            now = time.monotonic()
            with state_lock:
                data, received = state["data"], state["received"]
            if not game_data_expired(data, received, now):
                alerted = False
                retry_at = 0
            elif not alerted and now >= retry_at:
                try:
                    send_disconnect_alert(url, data)
                    alerted = True
                except Exception as exc:
                    retry_after = 60
                    if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
                        try:
                            retry_after = max(retry_after, float(exc.headers.get("Retry-After", 0)))
                        except (TypeError, ValueError):
                            pass
                    retry_at = time.monotonic() + retry_after
                    if not stop.is_set():
                        root.after(0, status.set, "Disconnect alert failed: " + str(exc))

    def worker():
        while not stop.is_set():
            started = time.monotonic()
            with state_lock:
                data = state["data"] if not game_data_expired(state["data"], state["received"], time.monotonic()) else None
            try:
                capture_error = send_cycle(url, data, stop)
                if capture_error is None:
                    break
                result = "Sent" if data else "Sent — waiting for game data"
                if capture_error:
                    result += " — Screenshot unavailable: " + capture_error
            except Exception as exc:
                result = "Send failed: " + str(exc)
            if not stop.is_set():
                root.after(0, status.set, result)
            stop.wait(next_send_delay(started, time.monotonic()))

    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=watch_disconnect, daemon=True).start()
    root.mainloop()


if __name__ == "__main__":
    main()
