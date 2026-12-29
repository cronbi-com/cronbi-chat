"""Logonun çevresine eşit boşluk ve yuvarlak köşeli beyaz zemin ekler. Çıktı ekrandaki boyutun iki katıdır.

Kullanım: python3 logo_hazirla.py <kaynak.png> <çıktı.png> <logonun ekrandaki yüksekliği>
"""
import sys

from PIL import Image, ImageChops, ImageDraw

KAT, YATAY, DIKEY, KOSE = 2, 16, 12, 8


def hazirla(kaynak, cikti, yukseklik):
    logo = Image.open(kaynak).convert("RGBA")
    beyaz = Image.new("RGBA", logo.size, "white")
    # Dosyanın kendi boş kenarı atılır. Böylece boşluk bütün logolarda aynı olur.
    fark = ImageChops.difference(Image.alpha_composite(beyaz, logo).convert("RGB"), beyaz.convert("RGB"))
    kutu = fark.convert("L").point(lambda p: 255 if p > 8 else 0).getbbox()
    if not kutu:
        sys.exit("HATA: Logo beyaz zeminde görünmüyor.")
    logo = logo.crop(kutu)
    en = round(logo.width * yukseklik * KAT / logo.height)
    en += en % 2
    logo = logo.resize((en, yukseklik * KAT), Image.Resampling.LANCZOS)
    zemin = Image.new("RGBA", (en + 2 * YATAY * KAT, (yukseklik + 2 * DIKEY) * KAT))
    ImageDraw.Draw(zemin).rounded_rectangle((0, 0, zemin.width - 1, zemin.height - 1), KOSE * KAT, fill="white")
    zemin.alpha_composite(logo, (YATAY * KAT, DIKEY * KAT))
    zemin.save(cikti, optimize=True)
    return zemin.width // KAT, zemin.height // KAT


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    en, boy = hazirla(sys.argv[1], sys.argv[2], int(sys.argv[3]))
    print(sys.argv[2], "ekranda", en, "x", boy)
