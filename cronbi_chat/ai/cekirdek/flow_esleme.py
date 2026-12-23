"""Frappe'nin kendi sağlayıcı ayarını bu katmanın türlerine çevirir. Saf işlevlerdir, Frappe'yi içe aktarmaz.

Frappe 16.60.0 sürümünden beri yapay zekâ ayarını "Flow" modülünde tutar. Frappe 15'te bu modül yoktur.
Eşlenen kayıt ve alanlar (Frappe 16.68.0, `frappe/flow/doctype/flow_provider/flow_provider.json`):

| `Flow Provider` alanı | Bu katmandaki karşılığı |
|---|---|
| `provider` (kaydın adı) | `SaglayiciAyari.kod` |
| `api` (yalnız özel sağlayıcıda dolu) | `SaglayiciAyari.api` |
| `base_url` | `SaglayiciAyari.taban_adres` |
| `enabled` | `SaglayiciAyari.etkin` |
| `api_key` (Password) | sağlayıcının ilk anahtarı. Değeri depo `get_password` ile okur. |

`Flow Settings.small_model` hızlı kademeye, `Flow Settings.default_model` dengeli kademeye yazılır.
Model adı Frappe'de `sağlayıcı/model` biçimindedir.

Satırları uygulamanın deposu okur ve bu işlevlere sözlük olarak verir.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import saglayicilar
from .turler import AnahtarBilgisi, SaglayiciAyari

FLOW_ANAHTAR_ETIKETI = "Frappe ekranındaki anahtar"
FLOW_KIMLIK_ONEKI = "flow:"
# Frappe ekranındaki anahtar sağlayıcının ilk anahtarıdır. Kendi eklediğimiz anahtarlar ondan sonra gelir.
FLOW_ANAHTAR_SIRASI = -1000
# `Flow Model` kaydı kendi anahtarını taşıyabilir. Frappe 16'da bir sağlayıcının ek anahtarlarının yeri orasıdır.
FLOW_MODEL_KIMLIK_ONEKI = "flowmodel:"
FLOW_MODEL_ETIKET_ONEKI = "Frappe modeli: "
# Model anahtarları sağlayıcı kaydındaki anahtardan sonra, kendi eklediğimiz anahtarlardan önce gelir.
FLOW_MODEL_ILK_SIRA = -900


@dataclass(frozen=True)
class FlowSonucu:
    saglayicilar: list
    # Eşlenemeyen sağlayıcılar: `{"kod": ..., "neden": ...}`.
    atlananlar: list


def _model_ayir(model_kimligi: str | None) -> tuple:
    """`sağlayıcı/model` metnini ikiye ayırır. Model adı ilk eğik çizgiden sonraki bütün metindir."""
    if not isinstance(model_kimligi, str) or "/" not in model_kimligi:
        return None, None
    kod, model = model_kimligi.split("/", 1)
    return kod.strip(), model.strip() or None


def flow_saglayicilari(satirlar: list, kucuk_model: str | None = None, varsayilan_model: str | None = None) -> FlowSonucu:
    """`Flow Provider` satırlarını sağlayıcı ayarına çevirir. Sıra satırların sırasıdır."""
    kademe_modelleri: dict = {}
    for kademe, kimlik in (("hizli", kucuk_model), ("dengeli", varsayilan_model)):
        kod, model = _model_ayir(kimlik)
        if kod and model:
            kademe_modelleri.setdefault(kod, {})[kademe] = model
    sonuc, atlananlar = [], []
    for sira, satir in enumerate(satirlar):
        kod = str(satir.get("provider") or satir.get("name") or "")
        varsayilan = saglayicilar.varsayilan_ayar(kod)
        api = satir.get("api") or (varsayilan.api if varsayilan else "")
        taban = satir.get("base_url") or (varsayilan.taban_adres if varsayilan else "")
        if not api:
            atlananlar.append({"kod": kod, "neden": "Bu sağlayıcının konuşma biçimi bilinmiyor."})
            continue
        ayar = SaglayiciAyari(
            kod=kod,
            api=api,
            taban_adres=taban,
            etkin=bool(satir.get("enabled")),
            sira=sira,
            modeller={**(varsayilan.modeller if varsayilan else {}), **kademe_modelleri.get(kod, {})},
            secenekler=dict(varsayilan.secenekler) if varsayilan else {},
        )
        hata = saglayicilar.ayar_hatasi(ayar)
        if hata:
            atlananlar.append({"kod": kod, "neden": hata})
            continue
        sonuc.append(ayar)
    return FlowSonucu(saglayicilar=sonuc, atlananlar=atlananlar)


def birlestir(kendi: list, flow: list) -> list:
    """Kendi sağlayıcı kayıtlarımızı Frappe ekranındaki sağlayıcılarla birleştirir.

    - Sırayı, açık ya da kapalı olmayı ve yazılı kademe modellerini kendi kaydımız belirler.
    - Kendi kaydımızda boş kalan adres ve kademe modeli Frappe ekranından ve varsayılandan dolar.
    - Yalnız Frappe ekranında olan sağlayıcı kendi kayıtlarımızdan sonra gelir.
    """
    flow_sozlugu = {s.kod: s for s in flow}
    sirali = sorted(kendi, key=lambda s: (s.sira, s.kod))
    birlesik = []
    for k in sirali:
        f = flow_sozlugu.pop(k.kod, None)
        if f is None:
            birlesik.append(k)
            continue
        yazili = {kademe: model for kademe, model in k.modeller.items() if isinstance(model, str) and model.strip()}
        birlesik.append(replace(k, taban_adres=k.taban_adres or f.taban_adres, modeller={**f.modeller, **yazili}))
    sonraki_sira = max((s.sira for s in sirali), default=-1) + 1
    for ek, f in enumerate(s for s in flow if s.kod in flow_sozlugu):
        birlesik.append(replace(f, sira=sonraki_sira + ek))
    return birlesik


def model_saglayicisi(satir: dict) -> str | None:
    """`Flow Model` satırının sağlayıcısı: bağlı `provider`, yoksa `model_id` değerinin ilk parçası."""
    if satir.get("provider"):
        return str(satir["provider"])
    kod, model = _model_ayir(satir.get("model_id"))
    return kod if kod and model else None


def flow_model_anahtari(ad: str, saglayici: str, sira: int = 0) -> AnahtarBilgisi:
    """`Flow Model` kaydındaki anahtarın bu katmandaki kaydı. `sira` modelin Frappe'deki sırasıdır."""
    return AnahtarBilgisi(
        kimlik=f"{FLOW_MODEL_KIMLIK_ONEKI}{ad}",
        saglayici=saglayici,
        etiket=f"{FLOW_MODEL_ETIKET_ONEKI}{ad}",
        sira=FLOW_MODEL_ILK_SIRA + sira,
    )


def tekrarsizlar(sirali: list) -> list:
    """Aynı anahtar değeri iki yerde yazılıysa bir kez sayılır. Girdi `(kimlik, parmak izi)` listesidir, sıralıdır.

    İlk gelen kalır. Böylece aynı hesabın sınırı iki ayrı anahtar gibi sayılmaz ve boşuna denenmez.
    Parmak izi `None` olan kayıt her zaman kalır.
    """
    gorulen: set = set()
    kalan = []
    for kimlik, parmak in sirali:
        if parmak is not None and parmak in gorulen:
            continue
        if parmak is not None:
            gorulen.add(parmak)
        kalan.append(kimlik)
    return kalan


def flow_anahtari(kod: str) -> AnahtarBilgisi:
    """Frappe ekranında girilen anahtarın bu katmandaki kaydı. Durumu ve son dört harfi depo doldurur."""
    return AnahtarBilgisi(kimlik=f"{FLOW_KIMLIK_ONEKI}{kod}", saglayici=kod, etiket=FLOW_ANAHTAR_ETIKETI, sira=FLOW_ANAHTAR_SIRASI)
