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
from cronbi_chat.ai.cekirdek import hatalar, havuz, uretim
from cronbi_chat.ai.cekirdek.havuz import HavuzAyari
from cronbi_chat.ai.cekirdek.turler import CagriBaglami, Istek, Mesaj
from cronbi_chat.ai.depo import FrappeDepo

ROLES = {"user": "kullanici", "assistant": "asistan"}
# A web request must not wait long for a slow provider.
WEB_SETTINGS = HavuzAyari(toplam_sure=45.0)


def transport():
	"""The transport a pool call uses. `None` means the core's real one. Tests replace this function."""
	return None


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
				tasiyici=self.transport or transport(),
				ayar=WEB_SETTINGS,
			)
		except hatalar.YapayZekaKullanilamaz as unavailable:
			return interface.SampleProvider(fallback=uretim.neden_kodu(unavailable.kod)).complete(request)
		except hatalar.IstekReddedildi as refused:
			return interface.SampleProvider(fallback=uretim.neden_kodu(refused.sinif)).complete(request)
		return interface.AIResponse(
			text=answer.metin,
			provider=answer.saglayici,
			model=answer.model,
			live=True,
			key_label=answer.anahtar_etiketi,
			usage={"input_tokens": answer.kullanim.girdi, "output_tokens": answer.kullanim.cikti},
		)


def provider_for_site() -> tuple:
	"""`(the pool, "")` if this site has a provider with a usable key. Otherwise `(None, why not)`."""
	depo = FrappeDepo()
	try:
		if not depo.acik_mi():
			return None, uretim.NEDEN_KAPALI
		if not depo.has_usable_key():
			return None, uretim.NEDEN_ANAHTAR_YOK
		return PoolProvider(depo), ""
	except Exception:
		frappe.log_error(title="Cronbi Chat: the AI key pool could not be read")
		return None, uretim.NEDEN_KULLANILAMIYOR
