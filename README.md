# Cronbi Chat

Bu depo Raven'in kendisi değildir. Bu depo, Raven ile çalışan bir entegrasyon uygulamasıdır. Raven ayrı bir projedir ve lisansı AGPL-3.0 lisansıdır. Raven'in deposu şuradadır: <https://github.com/frappe/raven>

Raven açık kaynak bir ekip sohbeti uygulamasıdır. Cronbi Chat, Raven'in yanına kurulan bir Frappe uygulamasıdır. Bu depoda Raven'in kaynak kodundan hiçbir dosya yoktur.

## Bu uygulama ne yapar?

1. Kanalları ve üyelikleri her `bench migrate` komutunda kurar. Kanal yapısı ve kişi listesi depodadır.
2. CRM sitelerinden gelen destek bildirimlerini doğru kanala yazar.
3. Bir paneldeki kişiyi ikinci parola sormadan sohbete sokar. Buna tek oturum denir.
4. Sohbete AI yardımı ekler. Örneğin bir destek talebini özetler.
5. Mesaj yazarken “/” ile bağlı sitedeki ürünü mesaja ekler.
6. Yeni mesajı tarayıcı bildirimiyle haber verir.
7. Kanal ve özel yazışma açmayı sohbetin sahibine bırakır.
8. Mesajdaki bağlantının altında önizleme kartı göstermez.
9. Sitenin kök adresini Raven'e yönlendirir. Bu yüzden uygulamayı yalnız sohbet sitesine kurun.

Uygulama Raven'i değiştirmez. Raven ayrı kurulur ve ayrı güncellenir.

## Sürümler

| Parça | Sürüm |
|---|---|
| Frappe | 16.68.0 ve sonrası |
| Raven | 3.3.0 |
| Python | 3.10 ve sonrası |

Raven 3.3.0, Frappe 16.56.0 ile açılmadı. Bu yüzden alt sınır 16.68.0 sürümüdür.

## Kurulum

Önce Raven'i kurun. Sonra bu uygulamayı kurun. Komutları bench klasöründe çalıştırın.

```bash
bench get-app https://github.com/cronbi-com/cronbi-chat --branch main
```

```bash
bench --site siteniz install-app cronbi_chat
```

İlk komut, Raven kurulu geçici bir kapta denendi. Komut uygulamayı `apps/cronbi_chat` klasörüne kurdu ve Raven'e dokunmadı.

Frappe Press üzerinde kurulum denenmedi.

Yerel deneme ortamının adımları `deploy/local/README.md` dosyasındadır.

## Belgeler

| Belge | Konu |
|---|---|
| `docs/SOHBET-YONETIMI.md` | Kişi, kanal, hesap ve bildirim nasıl yönetilir? |
| `docs/KOPRU.md` | CRM sitesi sohbet sitesine nasıl bildirim gönderir? |
| `docs/TEK-OTURUM.md` | Tek oturum nasıl çalışır? |
| `docs/CANLI-DESTEK.md` | Web sitesindeki canlı destek nasıl açılır ve çalışır? |
| `docs/VIRUS-TARAMASI.md` | Yüklenen dosya nasıl taranır ve tarama nasıl açılır? |
| `docs/URUN-SECIMI.md` | Mesaja “/” ile ürün nasıl eklenir? |
| `docs/AI-ONERI.md` | AI özellikleri ve kuralları |
| `docs/YAYIN-NOTU.md` | “Kurulum sabahı” listesi, canlıya alma adımları ve zamanlayıcının hazır işleri |
| `docs/DEVIR.md` | İşin durumu: biten, kalan ve test sonuçları |
| `frontend/README.md` | Panele gömülen sohbet modülü |
| `docs/PLAN-48-SAAT.md` | Sohbet tarafının 48 saatlik planı ve ölçütleri |

## Gizlilik

Parolalar, API anahtarları, imza anahtarları ve telefon numaraları bu depoya girmez. Bu bilgiler site ayarında durur.

Ekibin kişi listesi depodadır: `cronbi_chat/setup/data/people.json`. Listede ad, iş e-postası ve grup vardır. Proje sahibi bu kararı 23 Aralık 2026 Çarşamba günü verdi.

Testlerde ve örnek dosyalarda geçen `ornek.test` adresleri uydurmadır.

## Güvenlik açığı bildirmek

Güvenlik açığını herkese açık bir kayıtla bildirmeyin. GitHub'daki “Security” sekmesinden özel bildirim gönderin.

## Lisans

Bu deponun lisansı MIT lisansıdır. Lisans metni `LICENSE` dosyasındadır.

Raven'in lisansı AGPL-3.0 lisansıdır. Bu uygulamayı Raven ile birlikte çalıştırdığınızda Raven için Raven'in kendi lisans koşulları geçerlidir. Bu cümle bir hukuk görüşü değildir.
