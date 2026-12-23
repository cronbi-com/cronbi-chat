# Cronbi Chat

Bu depo Raven'in kendisi değildir. Bu depo, Raven ile çalışan bir entegrasyon uygulamasıdır. Raven ayrı bir projedir ve lisansı AGPL-3.0 lisansıdır. Raven'in deposu şuradadır: <https://github.com/frappe/raven>

Raven açık kaynak bir ekip sohbeti uygulamasıdır. Cronbi Chat, Raven'in yanına kurulan bir Frappe uygulamasıdır. Bu depoda Raven'in kaynak kodundan hiçbir dosya yoktur.

## Bu uygulama ne yapar?

1. Kanalları ve üyelikleri bir ayar dosyasından kurar.
2. CRM sitelerinden gelen destek bildirimlerini doğru kanala yazar.
3. Bir paneldeki kişiyi ikinci parola sormadan sohbete sokar. Buna tek oturum denir.
4. Sohbete AI yardımı ekler. Örneğin bir destek talebini özetler.

Uygulama Raven'i değiştirmez. Raven ayrı kurulur ve ayrı güncellenir.

## Sürümler

| Parça | Sürüm |
|---|---|
| Frappe | 16.68.0 ve sonrası |
| Raven | 3.3.0 |
| Python | 3.10 ve sonrası |

Raven 3.3.0, Frappe 16.56.0 ile açılmadı. Bu yüzden alt sınır 16.68.0 sürümüdür.

## Kurulum

Dikkat: bu deponun adı `raven` adıdır. Raven'in bench içindeki klasörünün adı da `raven` adıdır.

Bu depoyu `bench get-app` komutuyla kurmayın. Komut, Raven'in klasörünün üstüne yazmayı sorar. “Evet” derseniz Raven silinir.

Bunun yerine şu adımları izleyin. Komutları bench klasöründe çalıştırın.

1. Önce Raven'i kurun.
2. Bu depoyu uygulamanın adıyla kopyalayın:

```bash
git clone https://github.com/cronbi-com/raven apps/cronbi_chat
```

3. Uygulamayı Python ortamına kurun:

```bash
./env/bin/pip install -e apps/cronbi_chat
```

4. `sites/apps.txt` dosyasının sonuna `cronbi_chat` satırını ekleyin.
5. Uygulamayı siteye kurun:

```bash
bench --site siteniz install-app cronbi_chat
```

İlk dört adım geçici bir kapta denendi. Frappe Press üzerinde kurulum denenmedi.

Yerel deneme ortamının adımları `deploy/local/README.md` dosyasındadır.

## Belgeler

| Belge | Konu |
|---|---|
| `docs/KOPRU.md` | CRM sitesi sohbet sitesine nasıl bildirim gönderir? |
| `docs/TEK-OTURUM.md` | Tek oturum nasıl çalışır? |
| `docs/AI-ONERI.md` | AI özellikleri ve kuralları |
| `docs/YAYIN-NOTU.md` | Canlıya alma adımları ve zamanlayıcının hazır işleri |
| `docs/DEVIR.md` | İşin durumu: biten, kalan ve test sonuçları |

## Gizlilik

Gerçek kişi adları, e-posta adresleri, parolalar ve API anahtarları bu depoya girmez. Bu bilgiler `ozel/` klasöründe ve site ayarında durur. `ozel/` klasörü depoya eklenmez.

Depodaki örneklerde geçen kişi adları ve adresler uydurmadır.

## Güvenlik açığı bildirmek

Güvenlik açığını herkese açık bir kayıtla bildirmeyin. GitHub'daki “Security” sekmesinden özel bildirim gönderin.

## Lisans

Bu deponun lisansı MIT lisansıdır. Lisans metni `LICENSE` dosyasındadır.

Raven'in lisansı AGPL-3.0 lisansıdır. Bu uygulamayı Raven ile birlikte çalıştırdığınızda Raven için Raven'in kendi lisans koşulları geçerlidir. Bu cümle bir hukuk görüşü değildir.
