"""Check that an OpenAI API key works by sending "hello" via Chat Completions.

Key lookup order:
  1. OPENAI_API_KEY environment variable
  2. OPENAI_API_KEY in uepp/.env

Usage:
  python scripts/check_openai_key.py [--model gpt-4o-mini]
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


def load_key() -> str | None:
    key = os.environ.get("OPENAI_API_KEY")
    if key:
        return key.strip()
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line.startswith("OPENAI_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="gpt-4o-mini")
    args = parser.parse_args()

    key = load_key()
    if not key:
        print("FAIL: OPENAI_API_KEY not found in environment or .env")
        return 1
    print(f"Using key: {key[:7]}...{key[-4:]}  (model: {args.model})")

    body = json.dumps({
        "model": args.model,
        "messages": [{"role": "user", "content": "hello"}],
        "max_tokens": 20,
    }).encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        try:
            detail = json.loads(detail)["error"]["message"]
        except Exception:
            pass
        print(f"FAIL: HTTP {e.code} - {detail}")
        return 1
    except urllib.error.URLError as e:
        print(f"FAIL: network error - {e.reason}")
        return 1

    reply = data["choices"][0]["message"]["content"]
    print("PASS: key is valid")
    print(f"Reply: {reply}")
    print(f"Tokens used: {data.get('usage', {}).get('total_tokens')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
