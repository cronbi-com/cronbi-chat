#!/usr/bin/env python3
"""Walk through single sign-on against a chat site over HTTP. For local checks only.

It plays both roles: the panel's backend (signed request for a one-time code)
and the browser on the panel address (redeems the code, then calls Raven).
It prints status codes and channel names. It never prints the code or the token.

Example:
  python3 scripts/sso_check.py --url http://127.0.0.1:8520 --host chat.localhost:8520 \\
    --sources ozel/kaynaklar.json --source a-sirketi --email kisi@ornek.test \\
    --origin http://panel.localhost:5620
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cronbi_chat.bridge import signature  # noqa: E402


def call(url: str, headers: dict, data: bytes | None = None, method: str = "POST"):
	request = urllib.request.Request(url, data=data, headers=headers, method=method)
	try:
		with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - local check tool
			return response.status, dict(response.headers), response.read().decode()
	except urllib.error.HTTPError as error:
		return error.code, dict(error.headers), error.read().decode()


def main() -> int:
	parser = argparse.ArgumentParser()
	for name in ("--url", "--sources", "--source", "--email", "--origin"):
		parser.add_argument(name, required=True)
	parser.add_argument("--host", default="")
	parser.add_argument("--redeem-origin", default="", help="Redeem from this address instead.")
	args = parser.parse_args()

	base = args.url.rstrip("/")
	host = {"Host": args.host} if args.host else {}
	sources = json.loads(Path(args.sources).read_text(encoding="utf-8"))["sources"]
	source = next(row for row in sources if row["source_key"] == args.source)

	request_id = str(uuid.uuid4())
	raw = json.dumps(
		{"purpose": "sso.issue", "request_id": request_id, "email": args.email, "origin": args.origin}
	).encode()
	timestamp = str(int(time.time()))
	status, _headers, text = call(
		f"{base}/api/method/cronbi_chat.sso.exchange.issue_code",
		{
			**host,
			"Content-Type": "application/json",
			signature.HEADER_SOURCE: args.source,
			signature.HEADER_TIMESTAMP: timestamp,
			signature.HEADER_EVENT_ID: request_id,
			signature.HEADER_SIGNATURE: signature.sign(
				source["signing_key"], args.source, timestamp, request_id, raw
			),
		},
		raw,
	)
	message = json.loads(text).get("message") or {}
	print("1 kod isteği:", status, "kod alındı" if message.get("ok") else message.get("error"))
	if not message.get("ok"):
		return 0
	code = message["code"]

	origin = args.redeem_origin or args.origin
	browser = {**host, "Origin": origin, "Content-Type": "application/json"}
	redeem_url = f"{base}/api/method/cronbi_chat.sso.exchange.redeem_code"

	status, headers, _text = call(
		redeem_url,
		{**host, "Origin": origin, "Access-Control-Request-Method": "POST",
		 "Access-Control-Request-Headers": "content-type"},
		method="OPTIONS",
	)
	print("2 ön istek:", status, "izin verilen adres:", headers.get("Access-Control-Allow-Origin", "yok"))

	status, headers, text = call(redeem_url, browser, json.dumps({"code": code}).encode())
	message = json.loads(text).get("message") or {}
	print("3 kodu kullanma:", status, "oturum açıldı" if message.get("ok") else message.get("error"),
	      "| izin verilen adres:", headers.get("Access-Control-Allow-Origin", "yok"))

	status, _headers, text = call(redeem_url, browser, json.dumps({"code": code}).encode())
	print("4 aynı kod yeniden:", status, (json.loads(text).get("message") or {}).get("error"))
	if not message.get("ok"):
		return 0

	status, headers, text = call(
		f"{base}/api/method/raven.api.raven_channel.get_all_channels",
		{**host, "Origin": origin, "Authorization": f"Bearer {message['access_token']}"},
		method="GET",
	)
	channels = sorted(row["name"] for row in (json.loads(text).get("message") or {}).get("channels", []))
	print("5 kanal listesi:", status, message.get("user"), channels)
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
