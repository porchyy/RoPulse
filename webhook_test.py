import getpass
import json
import urllib.error
import urllib.parse
import urllib.request


def send_test(url):
    try:
        parts = urllib.parse.urlsplit(url)
        if (parts.scheme != "https" or parts.hostname != "discord.com"
                or not parts.path.startswith("/api/webhooks/") or parts.username or parts.password
                or parts.port not in (None, 443)):
            raise ValueError("Invalid Discord webhook URL")
        params = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
        params = [(key, value) for key, value in params if key != "wait"] + [("wait", "true")]
        url = urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(params), ""))
    except ValueError:
        raise ValueError("Invalid Discord webhook URL") from None
    payload = json.dumps({"content": "RoPulse webhook test: connection successful.", "allowed_mentions": {"parse": []}}).encode("utf-8")
    request = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "User-Agent": "DiscordBot (https://github.com/porchyy/RoPulse, 1.0)"}, method="POST")
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.status


def main():
    url = getpass.getpass("Paste Discord webhook URL (input is hidden): ").strip()
    try:
        status = send_test(url)
        print(f"Sent successfully (HTTP {status}). Check your Discord channel.")
    except urllib.error.HTTPError as exc:
        print(f"Discord rejected the request (HTTP {exc.code}). Check the webhook URL and channel settings.")
    except ValueError as exc:
        print(str(exc))
    except (urllib.error.URLError, OSError):
        print("Connection failed. Check your internet connection and try again.")


if __name__ == "__main__":
    main()
