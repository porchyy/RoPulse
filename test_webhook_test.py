import json
import unittest
from unittest.mock import patch

import webhook_test


class WebhookTestTests(unittest.TestCase):
    @patch("webhook_test.urllib.request.urlopen")
    def test_sends_message_and_requests_confirmation(self, urlopen):
        urlopen.return_value.__enter__.return_value.status = 200
        status = webhook_test.send_test("https://discord.com/api/webhooks/123/token")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), "DiscordBot (https://github.com/porchyy/RoPulse, 1.0)")
        self.assertEqual(status, 200)
        self.assertIn("wait=true", request.full_url)
        self.assertIn("connection successful", json.loads(request.data)["content"])

    def test_rejects_other_hosts(self):
        with self.assertRaises(ValueError):
            webhook_test.send_test("https://example.com/api/webhooks/123/token")


if __name__ == "__main__":
    unittest.main()
