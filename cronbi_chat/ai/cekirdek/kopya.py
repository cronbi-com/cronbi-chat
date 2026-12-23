"""Çekirdek klasörünün özet listesini üretir ve denetler.

Klasör başka bir uygulamaya kopyalanınca kopyanın değişmediği bu listeyle kanıtlanır.

Kullanım (klasörün üst paketinden):
    python3 -m <paket>.cekirdek.kopya uret       # kaynak depoda: `kopya.json` dosyasını yeniden yazar
    python3 -m <paket>.cekirdek.kopya denetle    # kopyada: fark varsa 1 ile çıkar ve farkı yazar

Liste her `.py` dosyasının SHA-256 özetini taşır. `kopya.json` ve `__pycache__` listeye girmez.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

KLASOR = Path(__file__).resolve().parent
LISTE = KLASOR / "kopya.json"
ACIKLAMA = (
    "Bu liste yapay zekâ çekirdeğinin dosya özetleridir. Klasörü elle düzenlemeyin. "
    "Değişikliği kaynak depoda yapın, listeyi `kopya uret` ile yenileyin, sonra klasörü yeniden kopyalayın."
)
KAYNAK = "sales-partner-core: sales_partner_core/yapay_zeka/cekirdek"


def ozetler() -> dict:
    return {
        dosya.name: hashlib.sha256(dosya.read_bytes()).hexdigest()
        for dosya in sorted(KLASOR.glob("*.py"))
    }


def surum() -> str:
    from . import SURUM

    return SURUM


def uret() -> dict:
    icerik = {"aciklama": ACIKLAMA, "kaynak": KAYNAK, "surum": surum(), "dosyalar": ozetler()}
    LISTE.write_text(json.dumps(icerik, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return icerik


def farklar() -> list:
    """Listeyle klasör arasındaki farkları döner. Liste boşsa kopya değişmemiştir."""
    if not LISTE.exists():
        return ["kopya.json dosyası yok."]
    beklenen = json.loads(LISTE.read_text(encoding="utf-8"))["dosyalar"]
    simdiki = ozetler()
    sonuc = [f"Eksik dosya: {ad}" for ad in beklenen if ad not in simdiki]
    sonuc += [f"Fazla dosya: {ad}" for ad in simdiki if ad not in beklenen]
    sonuc += [f"Değişen dosya: {ad}" for ad in beklenen if ad in simdiki and beklenen[ad] != simdiki[ad]]
    return sonuc


def main(girdiler: list) -> int:
    komut = girdiler[0] if girdiler else ""
    if komut == "uret":
        icerik = uret()
        print(f"{len(icerik['dosyalar'])} dosyanın özeti yazıldı: {LISTE}")
        return 0
    if komut == "denetle":
        bulunan = farklar()
        for satir in bulunan:
            print(satir)
        print("Kopya değişmemiş." if not bulunan else f"{len(bulunan)} fark bulundu.")
        return 1 if bulunan else 0
    print("Kullanım: kopya uret | kopya denetle")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
