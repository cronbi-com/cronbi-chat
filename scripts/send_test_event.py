#!/usr/bin/env python3
"""Send one signed ticket event to a chat site over HTTP. For local checks only.

The signing key is read from a private JSON file, never from the command line,
so it does not end up in the shell history or in the process list.

Example:
  python3 scripts/send_test_event.py --url http://127.0.0.1:8520 --host chat.localhost \\
    --sources ozel/kaynaklar.json --source a-sirketi --project a-projesi \\
    --type ticket.created --code TLP-0001 --subject "Deneme talebi"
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


def main() -> int:
	parser = argparse.ArgumentParser()
	parser.add_argument("--url", required=True)
	parser.add_argument("--host", default="")
	parser.add_argument("--sources", required=True)
	parser.add_argument("--source", required=True)
	parser.add_argument("--project", required=True)
	parser.add_argument("--type", default="ticket.created")
	parser.add_argument("--code", default="TLP-0001")
	parser.add_argument("--subject", default="Deneme talebi")
	parser.add_argument("--status", default="Açık")
	parser.add_argument("--text", default="")
	parser.add_argument("--customer", default="Örnek Müşteri")
	parser.add_argument("--assignee", default="")
	parser.add_argument("--event-id", default="")
	parser.add_argument("--timestamp", default="")
	parser.add_argument("--tamper", action="store_true", help="Change the body after signing.")
	args = parser.parse_args()

	sources = json.loads(Path(args.sources).read_text(encoding="utf-8"))["sources"]
	source = next(row for row in sources if row["source_key"] == args.source)
	event_id = args.event_id or str(uuid.uuid4())
	body = {
		"event_id": event_id,
		"type": args.type,
		"project": args.project,
		"occurred_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
		"ticket": {
			"code": args.code,
			"subject": args.subject,
			"status": args.status,
			"url": f"{source['base_url']}/crm/destek/{args.code}",
		},
		"customer": {"name": args.customer},
	}
	if args.text:
		body["text"] = args.text
	if args.assignee:
		body["assignee"] = {"name": args.assignee}

	raw = json.dumps(body, ensure_ascii=False).encode()
	timestamp = args.timestamp or str(int(time.time()))
	headers = {
		"Content-Type": "application/json",
		signature.HEADER_SOURCE: args.source,
		signature.HEADER_TIMESTAMP: timestamp,
		signature.HEADER_EVENT_ID: event_id,
		signature.HEADER_SIGNATURE: signature.sign(source["signing_key"], args.source, timestamp, event_id, raw),
	}
	if args.host:
		headers["Host"] = args.host
	if args.tamper:
		raw = raw.replace(args.code.encode(), b"TLP-9999")

	request = urllib.request.Request(
		args.url.rstrip("/") + "/api/method/cronbi_chat.bridge.receiver.receive",
		data=raw,
		headers=headers,
		method="POST",
	)
	try:
		with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - local check tool
			print(response.status, response.read().decode())
	except urllib.error.HTTPError as error:
		print(error.code, error.read().decode())
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
