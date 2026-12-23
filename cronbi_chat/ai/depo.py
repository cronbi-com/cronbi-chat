"""The storage side of the shared AI core, on Frappe 16.

The core in `cekirdek/` is a copy from the CRM project and is never edited
here. It talks to a site through nine functions. This file is those nine
functions for this site.

Where things come from:
- Providers are Frappe's own `Flow Provider` records. The key typed on that
  screen is the provider's first key. Its value is read there at call time and
  is never copied.
- More keys for the same provider are `Cronbi Chat AI Key` records. This is
  what makes several keys per provider and automatic hand-over possible.
- Key state, hand-overs and usage are this app's own records.

State, hand-over and usage writes are committed at once, so they stay even if
the caller's transaction is rolled back later. A key that just hit its limit
must not look fresh again because some unrelated save failed.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

import frappe
from frappe.utils import cint, flt, today
from frappe.utils.password import get_decrypted_password

from cronbi_chat.ai.cekirdek import flow_esleme, guvenlik
from cronbi_chat.ai.cekirdek.turler import (
	DURUM_HAZIR,
	DURUMLAR,
	AnahtarBilgisi,
	AnahtarDurumu,
	CagriBaglami,
	GecisKaydi,
	GunlukSinir,
	KullanimKaydi,
)

SETTINGS = "Cronbi Chat AI Settings"
KEY = "Cronbi Chat AI Key"
TRANSITION = "Cronbi Chat AI Transition"
USAGE = "Cronbi Chat AI Usage"
FLOW_PROVIDER = "Flow Provider"
STATE_FIELDS = [
	"status",
	"status_until",
	"consecutive_errors",
	"circuit_until",
	"circuit_count",
	"limit_count",
	"last_used",
	"last_error_class",
]
KEY_FIELDS = ["name", "provider", "label", "source", "sort_order", "enabled", "allowed_models", "last_four", "secret_version", *STATE_FIELDS]


def add_key(provider: str, label: str, api_key: str, sort_order: int = 0) -> str:
	"""Add one more key for a provider. Returns the key's id, never its value."""
	frappe.only_for("System Manager")
	name = f"{provider}:{label}"
	frappe.get_doc(
		{
			"doctype": KEY,
			"name": name,
			"provider": provider,
			"label": label,
			"source": "own",
			"api_key": api_key,
			"sort_order": sort_order,
			"enabled": 1,
			"last_four": guvenlik.son_dort(api_key),
			"secret_version": 1,
			"status": DURUM_HAZIR,
		}
	).insert(ignore_permissions=True)
	return name


class FrappeDepo:
	"""The nine functions the core asks for. See `cekirdek/depo.py` for the contract."""

	def acik_mi(self) -> bool:
		saved = frappe.db.get_singles_dict(SETTINGS)
		return bool(cint(saved.get("enabled", 1)))

	def simdi(self) -> float:
		return time.time()

	def saglayicilar(self) -> list:
		if not frappe.db.exists("DocType", FLOW_PROVIDER):
			return []
		rows = frappe.get_all(
			FLOW_PROVIDER, fields=["name", "provider", "enabled", "base_url", "api"], order_by="creation asc"
		)
		return flow_esleme.flow_saglayicilari([dict(row) for row in rows]).saglayicilar

	def anahtarlar(self, saglayici: str) -> list:
		keys = []
		key_flow = self._flow_value(saglayici)
		if key_flow:
			state = self._state_row(flow_esleme.FLOW_KIMLIK_ONEKI + saglayici, saglayici)
			keys.append(
				replace(
					flow_esleme.flow_anahtari(saglayici),
					durum=_state(state),
					sir_surumu=cint(state.secret_version),
					son_dort=guvenlik.son_dort(key_flow),
				)
			)
		rows = frappe.get_all(
			KEY, filters={"provider": saglayici, "source": "own"}, fields=KEY_FIELDS, order_by="sort_order asc, label asc"
		)
		keys.extend(
			AnahtarBilgisi(
				kimlik=row.name,
				saglayici=row.provider,
				etiket=row.label,
				sira=cint(row.sort_order),
				etkin=bool(cint(row.enabled)),
				izinli_modeller=tuple(m.strip() for m in (row.allowed_models or "").splitlines() if m.strip()),
				durum=_state(row),
				sir_surumu=cint(row.secret_version),
				son_dort=row.last_four or "",
			)
			for row in rows
		)
		return keys

	def anahtar_degeri(self, anahtar_kimligi: str) -> str:
		if anahtar_kimligi.startswith(flow_esleme.FLOW_KIMLIK_ONEKI):
			key_value = self._flow_value(anahtar_kimligi[len(flow_esleme.FLOW_KIMLIK_ONEKI) :])
		else:
			key_value = get_decrypted_password(KEY, anahtar_kimligi, "api_key", raise_exception=False)
		return key_value or ""

	def durum_guncelle(
		self, anahtar_kimligi: str, degistir: Callable[[AnahtarDurumu], AnahtarDurumu], sir_surumu: int | None = None
	) -> AnahtarDurumu:
		if anahtar_kimligi.startswith(flow_esleme.FLOW_KIMLIK_ONEKI):
			self._state_row(anahtar_kimligi, anahtar_kimligi[len(flow_esleme.FLOW_KIMLIK_ONEKI) :])
		# The row is locked between the read and the write, never during a model call.
		row = frappe.db.get_value(KEY, anahtar_kimligi, ["secret_version", *STATE_FIELDS], as_dict=True, for_update=True)
		if not row:
			return AnahtarDurumu()
		old = _state(row)
		if sir_surumu is not None and sir_surumu != cint(row.secret_version):
			return old
		new = degistir(old)
		frappe.db.set_value(
			KEY,
			anahtar_kimligi,
			{
				"status": new.durum,
				"status_until": new.bitis or 0,
				"consecutive_errors": new.ardisik_hata,
				"circuit_until": new.devre_bitis or 0,
				"circuit_count": new.devre_sayaci,
				"limit_count": new.sinir_sayaci,
				"last_used": new.son_kullanim or 0,
				"last_error_class": new.son_hata_sinifi,
			},
			update_modified=False,
		)
		_keep()
		return new

	def gecis_yaz(self, kayit: GecisKaydi) -> None:
		frappe.get_doc(
			{
				"doctype": TRANSITION,
				"at": _local(kayit.zaman),
				"user": kayit.kullanici,
				"feature": kayit.ozellik,
				"from_provider": kayit.onceki_saglayici,
				"from_key": kayit.onceki_anahtar,
				"to_provider": kayit.sonraki_saglayici,
				"to_key": kayit.sonraki_anahtar,
				"reason": kayit.neden,
				"wait_until": kayit.bekleme_bitis or 0,
			}
		).insert(ignore_permissions=True)
		_keep()

	def kullanim_yaz(self, kayit: KullanimKaydi) -> None:
		at = _local(kayit.zaman)
		frappe.get_doc(
			{
				"doctype": USAGE,
				"at": at,
				"day": at.date(),
				"user": kayit.kullanici,
				"feature": kayit.ozellik,
				"provider": kayit.saglayici,
				"model": kayit.model,
				"key_label": kayit.anahtar_etiketi,
				"input_tokens": kayit.girdi_belirtec,
				"output_tokens": kayit.cikti_belirtec,
				"result": kayit.sonuc,
				"duration_ms": kayit.sure_ms,
				"attempt": kayit.deneme,
			}
		).insert(ignore_permissions=True)
		_keep()

	def gunluk_sinir(self, baglam: CagriBaglami) -> GunlukSinir:
		saved = frappe.db.get_singles_dict(SETTINGS)
		done_today = {"day": today(), "result": "tamam"}
		return GunlukSinir(
			proje_siniri=max(0, cint(saved.get("daily_site_limit"))),
			proje_sayisi=frappe.db.count(USAGE, done_today),
			kullanici_siniri=max(0, cint(saved.get("daily_user_limit"))),
			kullanici_sayisi=frappe.db.count(USAGE, {**done_today, "user": baglam.kullanici}) if baglam.kullanici else 0,
		)

	def has_usable_key(self) -> bool:
		"""Is there at least one enabled provider with at least one enabled key?"""
		for provider in self.saglayicilar():
			if provider.etkin and any(key.etkin for key in self.anahtarlar(provider.kod)):
				return True
		return False

	def _flow_value(self, provider: str) -> str:
		if not frappe.db.exists(FLOW_PROVIDER, provider):
			return ""
		return get_decrypted_password(FLOW_PROVIDER, provider, "api_key", raise_exception=False) or ""

	def _state_row(self, key_id: str, provider: str):
		"""The state row of a key that lives on Frappe's own screen. Made on first use."""
		row = frappe.db.get_value(KEY, key_id, ["secret_version", *STATE_FIELDS], as_dict=True)
		if row:
			return row
		frappe.get_doc(
			{
				"doctype": KEY,
				"name": key_id,
				"provider": provider,
				"label": flow_esleme.FLOW_ANAHTAR_ETIKETI,
				"source": "flow",
				"sort_order": flow_esleme.FLOW_ANAHTAR_SIRASI,
				"enabled": 1,
				"status": DURUM_HAZIR,
			}
		).insert(ignore_permissions=True)
		_keep()
		return frappe.db.get_value(KEY, key_id, ["secret_version", *STATE_FIELDS], as_dict=True)


def _state(row) -> AnahtarDurumu:
	def moment(value) -> float | None:
		number = flt(value)
		return number if number > 0 else None

	return AnahtarDurumu(
		durum=row.status if row.status in DURUMLAR else DURUM_HAZIR,
		bitis=moment(row.status_until),
		ardisik_hata=cint(row.consecutive_errors),
		devre_bitis=moment(row.circuit_until),
		devre_sayaci=cint(row.circuit_count),
		sinir_sayaci=cint(row.limit_count),
		son_kullanim=moment(row.last_used),
		son_hata_sinifi=row.last_error_class or None,
	)


def _local(stamp: float) -> datetime:
	return frappe.utils.get_datetime(frappe.utils.convert_utc_to_system_timezone(datetime.utcfromtimestamp(stamp))).replace(tzinfo=None)


def _keep() -> None:
	"""Make the write final now. Tests keep everything in one transaction and roll it back."""
	if not frappe.flags.in_test:
		frappe.db.commit()  # nosemgrep: this write must outlive the caller's transaction
