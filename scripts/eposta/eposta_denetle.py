"""Ham e-postayı (.eml) e-posta standardına göre denetler. Hata varsa 1 ile çıkar.

Kullanım: python3 eposta_denetle.py ileti.eml [ileti2.eml ...]
Yalnız Python'un kendi kitaplığını kullanır. E-posta göndermez, internete bağlanmaz.
"""
import re
import sys
from email import message_from_bytes, policy
from html.parser import HTMLParser

YUKLEYEN = {"picture", "source", "video", "audio", "iframe", "object", "embed", "script"}


class Sayfa(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.resimler, self.hatalar = [], []
        self.feed(html)

    def handle_starttag(self, ad, ozellik):
        o = {k: v or "" for k, v in ozellik}
        if ad == "img":
            self.resimler.append(o)
        elif ad in ("svg", "image"):
            self.hatalar.append("E-postada SVG var.")
        elif ad in YUKLEYEN or (ad == "link" and o.get("href")):
            self.hatalar.append(f"<{ad}> etiketi dışarıdan içerik yükleyebilir.")
        if o.get("background"):
            self.hatalar.append(f"<{ad}> etiketinde background resmi var.")
        if o.get("srcset"):
            self.hatalar.append(f"<{ad}> etiketinde srcset var.")

    handle_startendtag = handle_starttag


def denetle(ham):
    ileti = message_from_bytes(ham, policy=policy.default)
    govde = ileti.get_body(("html",))
    if govde is None:
        return []  # düz metin e-postada resim olmaz
    html = govde.get_content()
    sayfa = Sayfa(html)
    hatalar = list(sayfa.hatalar)
    if re.search(r"url\(\s*['\"]?(?!#)|@import", re.sub(r"<!--.*?-->", "", html, flags=re.S), re.I):
        hatalar.append("Stil içinde url() ya da @import var.")
    parcalar = {str(p["Content-ID"]).strip("<> "): p for p in ileti.walk() if p["Content-ID"]}
    for r in sayfa.resimler:
        adres = r.get("src", "")
        if not adres.startswith("cid:"):
            tur = "data: resmi" if adres.startswith("data:") else "dışarıdan yüklenen resim"
            hatalar.append(f"E-postada {tur} var: {adres[:60]}")
            continue
        if not r.get("alt", "").strip():
            hatalar.append(f"Resmin alt yazısı yok: {adres}")
        if not (r.get("width") and r.get("height")):
            hatalar.append(f"Resmin width ve height ölçüsü yok: {adres}")
        parca = parcalar.get(adres[4:])
        if parca is None:
            hatalar.append(f"Bu resmin ek parçası yok: {adres}")
        elif parca.get_content_type() not in ("image/png", "image/jpeg", "image/gif"):
            hatalar.append(f"Resim parçasının türü uygun değil: {parca.get_content_type()}")
        elif parca.get_content_disposition() != "inline":
            hatalar.append(f"Resim parçası inline değil: {adres}")
    duz = ileti.get_body(("plain",))
    if duz is None:
        hatalar.append("Düz metin sürümü yok.")
    elif re.search(r"data:image|cid:", duz.get_content()):
        hatalar.append("Düz metin sürümünde resim kodu kalmış.")
    return hatalar


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    kotu = 0
    for yol in sys.argv[1:]:
        with open(yol, "rb") as dosya:
            hatalar = denetle(dosya.read())
        kotu += bool(hatalar)
        print(f"{'HATA' if hatalar else 'UYGUN'} {yol}")
        for h in dict.fromkeys(hatalar):
            print("  -", h)
    sys.exit(1 if kotu else 0)
