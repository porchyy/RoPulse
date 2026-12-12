import json
import unittest
from unittest.mock import patch

import monitor


class FakeResponse:
    status = 204

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass


class MonitorTests(unittest.TestCase):
    @patch("monitor.urllib.request.urlopen", return_value=FakeResponse())
    def test_webhook_contains_embed_and_image(self, send):
        monitor.send_webhook("https://discord.com/api/webhooks/1/token", {"name": "Player"}, b"image-data", "")
        request = send.call_args.args[0]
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
