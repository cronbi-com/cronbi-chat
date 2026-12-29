# CronBI Sohbet: geliştirme yönergesi

<!-- eposta:basla -->
## E-posta kuralı: test edilmiş standart

Bu kural proje sahibinin 29 Aralık 2026 Salı günkü kalıcı kararıdır. Kural e-posta ile ilgili bütün geliştirmelerde geçerlidir. Şablon, imza, otomasyon, bildirim ve gönderim kodu buna dahildir.

- İşe başlamadan önce [e-posta standardı](docs/EPOSTA-STANDARDI.md) belgesini okuyun ve uygulayın.
- Belgedeki kurallar denendi ve karara bağlandı. Onları baştan tartışmayın.
- Yeni bir yöntemi önce gerçek posta programında deneyin. Sonra kararı proje sahibine sorun.
- Logoyu beyaz zeminli PNG yapın ve e-postaya CID ile ekleyin. SVG, `data:image` ve dış resim göndermeyin.
- Resme marka adını taşıyan `alt` yazısı, `width` ve `height` yazın.
- Logo eklenirken hata çıkarsa e-posta yine gitsin.
- E-posta 320 pikselde taşmasın ve koyu modda okunsun. Yazı en az 14 piksel olsun.
- Düz metin sürümünü ve abonelikten çıkma bağlantısını koruyun.
- Dış resmi ve `data:image` resmini yakalayan bir test bulunsun.
- Ham iletiyi denetleyin. Komut: `python3 scripts/eposta/eposta_denetle.py ileti.eml`
- Deneme e-postasını müşteriye göndermeyin.
- Denenmeyen posta programlarını PR metnine yazın.
<!-- eposta:bitir -->
