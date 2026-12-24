"""Yapay zekâ katmanının çekirdeği.

Bu klasör saf Python'dur: yalnız standart kitaplığı ve `requests` paketini kullanır.
Klasör Frappe'yi ve bu uygulamanın başka dosyalarını içe aktarmaz. İçerideki dosyalar birbirini göreli yolla içe aktarır.
Klasör başka bir uygulamaya olduğu gibi kopyalanabilir. Kopyanın değişmediğini `kopya.json` dosyası gösterir.
"""

SURUM = "0.1.0"


def load_tests(loader, tests, pattern):
    """`python -m unittest discover` bu paketi yüklerken bu işlevi çağırır. Uygulama kodu çağırmaz.

    İşlev önce ağ kilidini kurar: hiçbir test gerçek sağlayıcıya gidemez. Sonra klasördeki testleri yükler.
    Kilit `sinama.py` dosyasındadır. Her test dosyası kilidi ayrıca kendisi de kurar.
    """
    from pathlib import Path

    from . import sinama

    sinama.ag_kilidini_kur()
    klasor = Path(__file__).resolve().parent
    # Paketin kökü paket adından hesaplanır: klasör başka uygulamaya kopyalanınca da doğru çıkar.
    kok = klasor.parents[len(__name__.split(".")) - 1]
    tests.addTests(loader.discover(start_dir=str(klasor), pattern=pattern or "test_*.py", top_level_dir=str(kok)))
    return tests
