#!/usr/bin/env python3
"""Yerel deneme sunucusu. Canlıda kullanılmaz.

İki iş yapar:
1. `frontend/` klasörünü durağan dosya olarak sunar.
2. `/sohbet-yerel/kod` adresinde CRM backend'inin yerini tutar: sohbet sitesinden imzalı istekle
   tek kullanımlık kod ister ve kodu tarayıcıya verir.

Gerçek kurulumda 2. işi CRM sitesinin kendi backend'i yapar ve kişiyi kendi oturumundan bilir.
Bu sunucu kişiyi ortam değişkeninden alır. İmza anahtarını özel dosyadan okur.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

KOK = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(KOK))

from cronbi_chat.bridge import signature  # noqa: E402

SOHBET = os.environ.get("SOHBET_ADRESI", "http://127.0.0.1:8520")
SOHBET_HOST = os.environ.get("SOHBET_HOST", "chat.localhost:8520")
KAYNAK = os.environ.get("SOHBET_KAYNAK", "segika")
KISI = os.environ.get("SOHBET_KISI", "ornek.destek@ornek.test")
PORT = int(os.environ.get("PORT", "8530"))
# Başka porttaki yerel panel de kod isteyebilir. Yanıt yalnız bu bilgisayardaki bir adrese açılır.
YEREL_ADRES = re.compile(r"^http://(127\.0\.0\.1|localhost|[a-z0-9-]+\.localhost):\d{2,5}$")
ANAHTARLAR = Path(os.environ.get("SOHBET_KAYNAK_DOSYASI", KOK / "ozel" / "kaynaklar.json"))


def kod_iste(panel_adresi: str) -> tuple[int, dict]:
	kaynak = next(
		satir
		for satir in json.loads(ANAHTARLAR.read_text(encoding="utf-8"))["sources"]
		if satir["source_key"] == KAYNAK
	)
	kimlik = str(uuid.uuid4())
	govde = json.dumps(
		{"purpose": "sso.issue", "request_id": kimlik, "email": KISI, "origin": panel_adresi}
	).encode()
	zaman = str(int(time.time()))
	istek = urllib.request.Request(
		SOHBET + "/api/method/cronbi_chat.sso.exchange.issue_code",
		data=govde,
		method="POST",
		headers={
			"Host": SOHBET_HOST,
			"Content-Type": "application/json",
			signature.HEADER_SOURCE: KAYNAK,
			signature.HEADER_TIMESTAMP: zaman,
			signature.HEADER_EVENT_ID: kimlik,
			signature.HEADER_SIGNATURE: signature.sign(kaynak["signing_key"], KAYNAK, zaman, kimlik, govde),
		},
	)
	try:
		with urllib.request.urlopen(istek, timeout=15) as yanit:  # noqa: S310 - yerel deneme
			return 200, {"kod": json.loads(yanit.read())["message"]["code"]}
	except urllib.error.HTTPError as hata:
		return hata.code, {}
	except (urllib.error.URLError, TimeoutError):
		return 502, {}


class Sunucu(SimpleHTTPRequestHandler):
	def __init__(self, *args, **kwargs):
		super().__init__(*args, directory=str(KOK / "frontend"), **kwargs)

	def do_POST(self):
		if self.path != "/sohbet-yerel/kod":
			self.send_error(404)
			return
		# Kod yalnız aynı adresteki sayfaya verilir.
		adres = self.headers.get("Origin") or ""
		durum, govde = kod_iste(adres)
		veri = json.dumps(govde).encode()
		self.send_response(durum)
		self.send_header("Content-Type", "application/json")
		self.send_header("Cache-Control", "no-store")
		self.send_header("Content-Length", str(len(veri)))
		self._baska_adrese_ac(adres)
		self.end_headers()
		self.wfile.write(veri)

	def do_OPTIONS(self):
		self.send_response(204 if self.path == "/sohbet-yerel/kod" else 404)
		self._baska_adrese_ac(self.headers.get("Origin") or "")
		self.send_header("Access-Control-Allow-Methods", "POST")
		self.send_header("Content-Length", "0")
		self.end_headers()

	def _baska_adrese_ac(self, adres: str) -> None:
		"""Kod isteği başka bir yerel porttan geldiyse tarayıcı yanıtı okuyabilsin. Kodu yine sohbet sitesi denetler."""
		if YEREL_ADRES.match(adres):
			self.send_header("Access-Control-Allow-Origin", adres)
			self.send_header("Access-Control-Allow-Credentials", "true")
			self.send_header("Vary", "Origin")

	def end_headers(self):
		self.send_header("Cache-Control", "no-store")
		super().end_headers()

	def log_message(self, *args):
		pass


if __name__ == "__main__":
	ThreadingHTTPServer(("127.0.0.1", PORT), Sunucu).serve_forever()
