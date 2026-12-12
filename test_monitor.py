import json
import unittest
import json
import threading
import http.client
from unittest.mock import patch

import monitor


class FakeResponse:
    status = 204

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class MonitorTests(unittest.TestCase):
    def test_game_data_expires_only_after_first_update(self):
        self.assertFalse(monitor.game_data_expired(None, 0, 100))
        self.assertFalse(monitor.game_data_expired({"name": "Player"}, 100, 159))
        self.assertTrue(monitor.game_data_expired({"name": "Player"}, 100, 160))

    @patch("monitor.urllib.request.urlopen", return_value=FakeResponse())
    def test_disconnect_alert_identifies_uncertain_status(self, send):
        monitor.send_disconnect_alert("https://discord.com/api/webhooks/1/token", {"name": "Player"})
        payload = json.loads(send.call_args.args[0].data)
        self.assertIn("may have disconnected", payload["embeds"][0]["description"])
        self.assertEqual(payload["embeds"][0]["fields"][0]["value"], "Player")

    @patch("monitor.send_webhook", side_effect=OSError("network down"))
    @patch("monitor.capture_window", side_effect=RuntimeError("no window"))
    def test_both_capture_and_send_failure_are_reported(self, capture, send):
        with self.assertRaisesRegex(RuntimeError, "no window"):
            monitor.send_cycle("https://discord.com/api/webhooks/1/token", {}, threading.Event())

    @patch("monitor.window_process_name", side_effect=["notepad.exe", "robloxplayerbeta.exe"])
    @patch("monitor.ImageGrab.grab")
    def test_find_game_after_another_window_with_same_title(self, grab, owner):
        with patch("monitor.ctypes.windll.user32.FindWindowExW", side_effect=[123, 456]), \
             patch("monitor.ctypes.windll.user32.IsIconic", return_value=0):
            monitor.capture_window()
        grab.assert_called_once_with(window=456)

    def test_receiver_requires_token_and_valid_data(self):
        server = monitor.ThreadingHTTPServer(("127.0.0.1", 0), monitor.Receiver)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            payload = json.dumps({"name": "Player", "display_name": "Player", "place": "Map", "uptime": "00:01:00", "ping": "20 ms"})
            connection.request("POST", "/status", payload, {"Authorization": "Bearer wrong"})
            self.assertEqual(connection.getresponse().status, 403)
            connection.close()
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request("POST", "/status", "{", {"Authorization": "Bearer " + monitor.TOKEN})
            self.assertEqual(connection.getresponse().status, 400)
            connection.close()
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request("POST", "/status", "x" * 4097, {"Authorization": "Bearer " + monitor.TOKEN})
            self.assertEqual(connection.getresponse().status, 400)
            connection.close()
            connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
            connection.request("POST", "/status", payload, {"Authorization": "Bearer " + monitor.TOKEN})
            self.assertEqual(connection.getresponse().status, 204)
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    def test_next_send_wait_uses_start_time(self):
        self.assertEqual(monitor.next_send_delay(100, 115), 585)
        self.assertEqual(monitor.next_send_delay(100, 800), 0)

    @patch("monitor.send_webhook")
    @patch("monitor.capture_window")
    def test_stop_during_capture_does_not_send(self, capture, send):
        stopped = monitor.threading.Event()
        capture.side_effect = lambda: (stopped.set(), b"image")[1]
        monitor.send_cycle("https://discord.com/api/webhooks/1/token", {}, stopped)
        send.assert_not_called()

    @patch("monitor.send_webhook")
    @patch("monitor.capture_window", side_effect=RuntimeError("no window"))
    def test_capture_failure_is_reported(self, capture, send):
        self.assertEqual(monitor.send_cycle("https://discord.com/api/webhooks/1/token", {}, threading.Event()), "no window")
        self.assertEqual(send.call_args.args[3], "no window")

    @patch("monitor.window_process_name", return_value="notepad.exe", create=True)
    @patch("monitor.ImageGrab.grab")
    def test_untrusted_window_is_never_captured(self, grab, owner):
        with patch("monitor.ctypes.windll.user32.FindWindowExW", side_effect=[123, 0]), \
             patch("monitor.ctypes.windll.user32.IsIconic", return_value=0):
            with self.assertRaises(RuntimeError):
                monitor.capture_window()
        grab.assert_not_called()

    def test_malformed_webhook_url_is_rejected(self):
        self.assertFalse(monitor.valid_webhook_url("https://[invalid"))
        self.assertTrue(monitor.valid_webhook_url("https://discord.com/api/webhooks/123/token"))

    @patch("monitor.urllib.request.urlopen", return_value=FakeResponse())
    def test_webhook_contains_embed_and_image(self, send):
        monitor.send_webhook("https://discord.com/api/webhooks/1/token", {"name": "Player"}, b"image-data", "")
        request = send.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), "DiscordBot (https://github.com/porchyy/RoPulse, 1.0)")
        self.assertIn(b'"value": "Player"', request.data)
        self.assertIn(b"attachment://roblox.jpg", request.data)
        self.assertIn(b"image-data", request.data)

    @patch("monitor.urllib.request.urlopen", return_value=FakeResponse())
    def test_webhook_reports_capture_failure(self, send):
        monitor.send_webhook("https://discord.com/api/webhooks/1/token", {}, None, "no window")
        body = send.call_args.args[0].data
        self.assertIn(b"no window", body)
        self.assertNotIn(b"files[0]", body)


if __name__ == "__main__":
    unittest.main()
