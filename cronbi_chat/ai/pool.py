"""Connects this app's AI interface to the shared core's key pool.

A feature calls `interface.get_provider().complete(request)`. On a site with
at least one usable key that goes through the pool: several providers, several
keys per provider, and automatic hand-over when a key hits its limit.

If no key can answer, the feature still gets an answer: the rule-based sample,
marked as a sample. It is never passed off as AI.
"""

from __future__ import annotations

import frappe

from cronbi_chat.ai import interface
from cronbi_chat.ai.cekirdek import hatalar, havuz
from cronbi_chat.ai.cekirdek.havuz import HavuzAyari
from cronbi_chat.ai.cekirdek.turler import CagriBaglami, Istek, Mesaj
from cronbi_chat.ai.depo import FrappeDepo

ROLES = {"user": "kullanici", "assistant": "asistan"}
# A web request must not wait long for a slow provider.
WEB_SETTINGS = HavuzAyari(toplam_sure=45.0)


class PoolProvider:
	def __init__(self, depo: FrappeDepo | None = None):
		self.depo = depo or FrappeDepo()
		self.transport = None  # tests put a fake transport here

	def complete(self, request: interface.AIRequest) -> interface.AIResponse:
		system = "\n".join(m.get("content") or "" for m in request.messages if m.get("role") == "system")
		turns = tuple(
			Mesaj(rol=ROLES[m["role"]], metin=m.get("content") or "")
			for m in request.messages
			if m.get("role") in ROLES
		)
		context = CagriBaglami(proje=None, kullanici=frappe.session.user, ozellik=request.purpose)
		try:
			answer = havuz.calistir(
				self.depo,
				Istek(mesajlar=turns, sistem=system),
				request.quality,
				context,
				tasiyici=self.transport,
				ayar=WEB_SETTINGS,
			)
		except (hatalar.YapayZekaKullanilamaz, hatalar.IstekReddedildi):
			return interface.SampleProvider().complete(request)
		return interface.AIResponse(
			text=answer.metin,
			provider=answer.saglayici,
			model=answer.model,
			live=True,
			key_label=answer.anahtar_etiketi,
			usage={"input_tokens": answer.kullanim.girdi, "output_tokens": answer.kullanim.cikti},
		)


def provider_for_site() -> interface.Provider | None:
	"""The pool, if this site has a provider with a usable key. Otherwise nothing."""
	depo = FrappeDepo()
	try:
		return PoolProvider(depo) if depo.acik_mi() and depo.has_usable_key() else None
	except Exception:
		frappe.log_error(title="Cronbi Chat: the AI key pool could not be read")
		return None
