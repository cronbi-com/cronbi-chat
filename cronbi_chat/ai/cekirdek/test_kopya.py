"""Özet listesi güncel mi? Frappe ve ağ gerekmez.

Çalıştırma: `python3.12 -m unittest sales_partner_core.yapay_zeka.cekirdek.test_kopya`

Çekirdekte bir dosya değişince liste yeniden üretilmelidir: `python3 -m <paket>.cekirdek.kopya uret`.
Bu test kopyalanan klasörde de çalışır: kopya değiştiyse test başarısız olur.
"""

from __future__ import annotations

import unittest

from . import kopya
from .sinama import ag_kilidini_kur

ag_kilidini_kur()


class OzetListesi(unittest.TestCase):
    def test_liste_klasorle_ayni(self):
        self.assertEqual(kopya.farklar(), [])

    def test_liste_butun_dosyalari_tasir(self):
        self.assertEqual(sorted(kopya.ozetler()), sorted(p.name for p in kopya.KLASOR.glob("*.py")))
        self.assertIn("havuz.py", kopya.ozetler())


if __name__ == "__main__":
    unittest.main()
