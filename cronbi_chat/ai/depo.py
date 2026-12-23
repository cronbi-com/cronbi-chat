"""The storage side of the shared AI core, on Frappe 16.

The core in `cekirdek/` is a copy from the CRM project and is never edited
here. It talks to a site through nine functions. This file is those nine
functions for this site.

Where things come from:
- Providers are Frappe's own `Flow Provider` records. The key typed on that
  screen is the provider's first key.
- A `Flow Model` record may carry a key of its own. In Frappe 16 that is the
  place for a provider's extra keys. Those keys come second.
- `Cronbi Chat AI Key` records are this app's own extra keys. They come last.
- A key on Frappe's screens is never copied. Its value is read there at call
  time. This app keeps only its state, in a row without the value.
- The same key value written in two places counts once.
- Key state, hand-overs and usage are this app's own records.

Frappe's screens have no version counter for a key. A short fingerprint of the
value stands in for it. When the key is replaced there, the old key's state no
longer applies.

Make a new `FrappeDepo` for every request. It remembers the provider list and
the fingerprints for its own lifetime. It never remembers state.

State, hand-over and usage writes are committed at once, so they stay even if
the caller's transaction is rolled back later. A key that just hit its limit
must not look fresh again because some unrelated save failed.
"""

from __future__ import annotations

import hashlib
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
FLOW_MODEL = "Flow Model"
FLOW_SETTINGS = "Flow Settings"
SOURCE_OWN = "own"
SOURCE_FLOW = "flow"
SOURCE_FLOW_MODEL = "flow-model"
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
			"source": SOURCE_OWN,
			"api_key": api_key,
			"sort_order": sort_order,
			"enabled": 1,
		}
	).insert(ignore_permissions=True)
	return name


def fingerprint(key_value: str) -> int:
	"""A number that changes when the key changes. Seven hex digits are 28 bits, so it fits an Int column."""
	return int(hashlib.sha256(key_value.encode()).hexdigest()[:7], 16)


def external_source(key_id: str) -> tuple | None:
	"""Does this key live on one of Frappe's own screens? Returns `(record type, record name, source)`."""
	if key_id.startswith(flow_esleme.FLOW_MODEL_KIMLIK_ONEKI):
		return FLOW_MODEL, key_id[len(flow_esleme.FLOW_MODEL_KIMLIK_ONEKI) :], SOURCE_FLOW_MODEL
	if key_id.startswith(flow_esleme.FLOW_KIMLIK_ONEKI):
		return FLOW_PROVIDER, key_id[len(flow_esleme.FLOW_KIMLIK_ONEKI) :], SOURCE_FLOW
	return None


def external_value(key_id: str) -> str | None:
	"""The value of a key on Frappe's own screen. Read in place every time, never copied."""
	doctype, name, _ = external_source(key_id)
	if not frappe.db.exists("DocType", doctype):
		return None
	return get_decrypted_password(doctype, name, "api_key", raise_exception=False) or None


def flow_provider_rows() -> list:
	if not frappe.db.exists("DocType", FLOW_PROVIDER):
		return []
	rows = frappe.get_all(FLOW_PROVIDER, fields=["name", "provider", "enabled", "base_url", "api"], order_by="creation asc")
	return [dict(row) for row in rows]


def flow_model_rows() -> list:
	"""Enabled chat models. The key field is not read here."""
	if not frappe.db.exists("DocType", FLOW_MODEL):
		return []
	rows = frappe.get_all(
		FLOW_MODEL,
		filters={"enabled": 1, "embedding": 0},
		fields=["name", "provider", "model_id", "base_url"],
		order_by="creation asc",
	)
	return [dict(row) for row in rows]


def flow_tier_models() -> tuple:
	"""`(small model, default model)` chosen in Frappe's own settings, as `provider/model`. Missing ones are `None`."""
	if not frappe.db.exists("DocType", FLOW_SETTINGS) or not frappe.db.exists("DocType", FLOW_MODEL):
		return None, None
	chosen = []
	for field in ("small_model", "default_model"):
		# Frappe 16.68 has no `default_model` field yet. A missing field is skipped.
		name = frappe.db.get_single_value(FLOW_SETTINGS, field) if frappe.get_meta(FLOW_SETTINGS).has_field(field) else None
		chosen.append(frappe.db.get_value(FLOW_MODEL, name, "model_id") if name else None)
	return tuple(chosen)


class FrappeDepo:
	"""The nine functions the core asks for. See `cekirdek/depo.py` for the contract."""

	def __init__(self):
		self._providers: list | None = None
		self._provider_enabled: dict = {}
		self._models: list = []
		# key id -> (fingerprint, last four characters). `None` when the value cannot be read.
		self._external: dict = {}
		self._own_fingerprints: dict = {}
		# Providers and models on Frappe's screens that this layer could not use, with the reason.
		self.skipped: list = []

	def acik_mi(self) -> bool:
		saved = frappe.db.get_singles_dict(SETTINGS)
		return bool(cint(saved.get("enabled", 1)))

	def simdi(self) -> float:
		return time.time()

	def saglayicilar(self) -> list:
		if self._providers is None:
			rows = flow_provider_rows()
			self._provider_enabled = {str(r.get("provider") or r.get("name")): bool(cint(r.get("enabled"))) for r in rows}
			models = flow_model_rows()
			# A model with a key of its own works without a provider record. Its provider joins the list.
			for code in dict.fromkeys(flow_esleme.model_saglayicisi(m) for m in models):
				if code and code not in self._provider_enabled:
					rows.append({"name": code, "provider": code, "enabled": 1, "api": "", "base_url": None})
			mapped = flow_esleme.flow_saglayicilari(rows, *flow_tier_models())
			self._providers = mapped.saglayicilar
			addresses = {p.kod: p.taban_adres.rstrip("/") for p in self._providers}
			skipped = list(mapped.atlananlar)
			for model in models:
				code = flow_esleme.model_saglayicisi(model)
				# A model on another address belongs to another server. Its key must not be sent to this one.
				if code in addresses and model.get("base_url") and model["base_url"].rstrip("/") != addresses[code]:
					skipped.append({"kod": f"model:{model['name']}", "neden": "The model's address differs from the provider's."})
				elif code in addresses:
					self._models.append(model)
			self.skipped = skipped
		return list(self._providers)

	def anahtarlar(self, saglayici: str) -> list:
		self.saglayicilar()
		rows = frappe.get_all(KEY, filters={"provider": saglayici}, fields=KEY_FIELDS, order_by="sort_order asc, label asc")
		states = {row.name: row for row in rows}
		skeletons = []
		if saglayici in self._provider_enabled:
			skeletons.append((flow_esleme.flow_anahtari(saglayici), self._provider_enabled[saglayici]))
		for order, model in enumerate(self._models):
			if flow_esleme.model_saglayicisi(model) == saglayici:
				skeletons.append((flow_esleme.flow_model_anahtari(model["name"], saglayici, order), True))
		if skeletons:
			# The state row is read by its name. A model's provider may have changed since the row was made.
			names = [skeleton.kimlik for skeleton, _ in skeletons]
			for row in frappe.get_all(KEY, filters={"name": ("in", names)}, fields=KEY_FIELDS):
				states[row.name] = row
		external = [self._external_key(skeleton, enabled, states.get(skeleton.kimlik)) for skeleton, enabled in skeletons]
		external = [key for key in external if key is not None]
		own = [_own_key(row) for row in rows if (row.source or SOURCE_OWN) == SOURCE_OWN]
		keys = sorted(external + own, key=lambda key: (key.sira, key.etiket))
		# The same value in two places counts once. The first one stays: Frappe's provider record, then its models, then ours.
		# A switched-off copy is not counted, so it cannot push a working one off the list.
		external_ids = {key.kimlik for key in external}
		marks = [(k.kimlik, k.sir_surumu if k.kimlik in external_ids else self._own_fingerprint(k)) for k in keys if k.etkin]
		kept = set(flow_esleme.tekrarsizlar(marks))
		return [key for key in keys if not key.etkin or key.kimlik in kept]

	def _external_key(self, skeleton: AnahtarBilgisi, enabled: bool, state_row) -> AnahtarBilgisi | None:
		"""A key on Frappe's own screen. The value stays there. The state comes from this app's row."""
		if skeleton.kimlik not in self._external:
			key_value = external_value(skeleton.kimlik)
			self._external[skeleton.kimlik] = (fingerprint(key_value), guvenlik.son_dort(key_value)) if key_value else None
			key_value = ""
		known = self._external[skeleton.kimlik]
		if known is None:
			return None
		# The state row carries the fingerprint of the key it was written for. A replaced key starts fresh.
		current = bool(state_row) and cint(state_row.secret_version) == known[0]
		return replace(
			skeleton,
			etkin=enabled,
			durum=_state(state_row) if current else AnahtarDurumu(),
			sir_surumu=known[0],
			son_dort=known[1],
		)

	def _own_fingerprint(self, key: AnahtarBilgisi) -> int | None:
		mark = (key.kimlik, key.sir_surumu)
		if mark not in self._own_fingerprints:
			key_value = get_decrypted_password(KEY, key.kimlik, "api_key", raise_exception=False)
			self._own_fingerprints[mark] = fingerprint(key_value) if key_value else None
			key_value = ""
		return self._own_fingerprints[mark]

	def anahtar_degeri(self, anahtar_kimligi: str) -> str:
		if external_source(anahtar_kimligi):
			key_value = external_value(anahtar_kimligi)
		else:
			key_value = get_decrypted_password(KEY, anahtar_kimligi, "api_key", raise_exception=False)
		if not key_value:
			# The core skips this key and moves on. An empty key is never sent to a provider.
			raise ValueError("The key's value could not be read.")
		return key_value

	def _open_state_row(self, key_id: str) -> None:
		"""Make the state row of a key that lives on Frappe's own screen. The row never holds the value."""
		doctype, name, source = external_source(key_id)
		if doctype == FLOW_MODEL:
			provider = next((flow_esleme.model_saglayicisi(m) for m in flow_model_rows() if m["name"] == name), None) or name
			skeleton = flow_esleme.flow_model_anahtari(name, provider)
		else:
			skeleton = flow_esleme.flow_anahtari(name)
		frappe.db.savepoint("cronbi_ai_state_row")
		try:
			frappe.get_doc(
				{
					"doctype": KEY,
					"name": key_id,
					"provider": skeleton.saglayici,
					"label": skeleton.etiket,
					"source": source,
					"sort_order": skeleton.sira,
					"enabled": 1,
					"status": DURUM_HAZIR,
				}
			).insert(ignore_permissions=True)
		except (frappe.DuplicateEntryError, frappe.UniqueValidationError, frappe.QueryDeadlockError):
			# Another request made the row at the same moment. That row is used.
			frappe.db.rollback(save_point="cronbi_ai_state_row")
		_keep()

	def durum_guncelle(
		self, anahtar_kimligi: str, degistir: Callable[[AnahtarDurumu], AnahtarDurumu], sir_surumu: int | None = None
	) -> AnahtarDurumu:
		external = external_source(anahtar_kimligi)
		if external and not frappe.db.exists(KEY, anahtar_kimligi):
			# The row is made before the locked read. Locking a row that is not there can deadlock two requests.
			self._open_state_row(anahtar_kimligi)
		# The row is locked between the read and the write, never during a model call.
		row = frappe.db.get_value(KEY, anahtar_kimligi, ["secret_version", *STATE_FIELDS], as_dict=True, for_update=True)
		if not row:
			# The key was deleted while the model call ran. There is no row to write. The call's result is not lost.
			_keep()
			return degistir(AnahtarDurumu())
		old = _state(row)
		version = cint(row.secret_version)
		if external:
			key_value = external_value(anahtar_kimligi)
			version = fingerprint(key_value) if key_value else None
			key_value = ""
			if version != cint(row.secret_version):
				# The key was replaced on Frappe's screen. The state in the row belongs to the old key.
				old = AnahtarDurumu()
		if sir_surumu is not None and sir_surumu != version:
			# The key changed in the meantime. A result for the old value does not mark the new one.
			_keep()
			return old
		new = degistir(old)
		fields = {
			"status": new.durum,
			"status_until": new.bitis or 0,
			"consecutive_errors": new.ardisik_hata,
			"circuit_until": new.devre_bitis or 0,
			"circuit_count": new.devre_sayaci,
			"limit_count": new.sinir_sayaci,
			"last_used": new.son_kullanim or 0,
			"last_error_class": new.son_hata_sinifi,
		}
		if external:
			fields["secret_version"] = version or 0
		frappe.db.set_value(KEY, anahtar_kimligi, fields, update_modified=False)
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
				"cache_read_tokens": kayit.onbellek_okuma,
				"cache_write_tokens": kayit.onbellek_yazma,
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


def _own_key(row) -> AnahtarBilgisi:
	return AnahtarBilgisi(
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
