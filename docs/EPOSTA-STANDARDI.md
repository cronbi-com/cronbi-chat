# E-posta geliştirme standardı

Bu standart proje sahibinin 29 Aralık 2026 Salı günkü kalıcı kararıdır. Standart e-posta ile ilgili bütün geliştirmelerde geçerlidir. Şablon, imza, otomasyon ve gönderim bunlardan yalnız birkaçıdır. Standardı yalnız proje sahibinin açık yeni kararı değiştirir.

## Test, sonra karar

- Aşağıdaki kurallar denendi ve karara bağlandı. Onları baştan tartışmayın.
- Her kuralın yanında dayanağı yazar.
- Yeni bir yöntem önermeden önce yöntemi gerçek posta programında deneyin.
- Sonucu ve tarihi bu dosyaya yazın. Sonra kararı proje sahibine sorun.
- Denenmemiş bir programda “çalışıyor” demeyin.

Dayanak sözlerinin anlamı şudur:

- **Gerçek kutuda denendi:** Sonuç gerçek posta programında görüldü.
- **Tarayıcıda ölçüldü:** Sonuç WebKit ve Chromium'da ölçüldü.
- **Kodda test edildi:** Kural otomatik testle korunuyor.
- **Karar:** Proje sahibi ya da ekip bu yolu seçti. Ayrı bir deneme yok.

## Logo ve resim kuralları

| Kural | Dayanak |
| --- | --- |
| Logoyu PNG yapın ve e-postaya CID ile ekleyin. | Gerçek kutuda denendi: Gmail, Outlook ve SOGo web |
| `data:image` resmi göndermeyin. Üç kutu da logoyu göstermedi. Outlook uyarı verdi. | Gerçek kutuda denendi |
| E-postaya SVG koymayın. | Kaynak: caniemail.com ve SOGo kaynak kodu |
| Dışarıdan resim, yazı tipi, stil ve izleme resmi yüklemeyin. | Karar, kodda test edildi |
| Açık ve koyu modda aynı logoyu kullanın. İki logolu yöntemde Outlook logoyu kaybetti. | Gerçek kutuda denendi |
| Köşesi yuvarlak beyaz zemini PNG'nin içine koyun. Şeffaf logo Apple Mail'in koyu modunda okunmadı. | Gerçek kutuda denendi |
| Boşluğu da PNG'nin içine koyun. HTML'de logonun çevresine ikinci boşluk koymayın. | Karar |
| `alt` yazısına marka adını yazın. Marka adını logonun yanına ikinci kez yazmayın. | Karar, kodda test edildi |
| Resme `width` ve `height` yazın. PNG iki kat büyüktür ve ölçüsüz resim büyük görünebilir. | Karar, kurulu Outlook'ta denenmedi |

### Logo ölçüleri

Yanlarda 16, üstte ve altta 12 piksel boşluk olur. Köşe yuvarlaklığı 8 pikseldir. PNG, ekrandaki boyutun iki katıdır.

| Marka | Ekrandaki boyut |
| --- | --- |
| Segika | 144 x 56 piksel |
| iStoc | 116 x 56 piksel |
| Thoptan | 162 x 56 piksel |
| CronBI | 193 x 52 piksel |

Yeni bir marka için `scripts/eposta/logo_hazirla.py` betiğini kullanın. Sondaki sayı logonun ekrandaki yüksekliğidir.

```bash
python3 scripts/eposta/logo_hazirla.py logo.png logo-eposta.png 32
```

## Yazı ve yerleşim kuralları

| Kural | Dayanak |
| --- | --- |
| E-posta 320 piksel genişlikte yana taşmasın. En uzun metinle ve bütün dillerle ölçün. | Tarayıcıda ölçüldü |
| Logonun yanındaki yazıya `white-space:nowrap` vermeyin. Dar ekranda yazıyı logonun altına alın. | Tarayıcıda ölçüldü: 128 örnekten 43'ü taşıyordu |
| Okunan her yazı en az 14 piksel olsun. Projenin sınırı daha büyükse onu uygulayın. | Karar |
| Yazının rengini ve zeminini açıkça yazın. | Tarayıcıda ölçüldü |
| Koyu tema kuralı varsa sınıfsız paragrafı ve bağlantıyı da kapsasın. Kapsamazsa yazı koyu zeminde kaybolur. | Tarayıcıda ölçüldü |
| Koyu modda yazı kontrastı en az 4,5 olsun. | Standart: WCAG 2.2 AA |
| Arapçayı ayrı deneyin. Logo ve metin sağdan başlamalıdır. | Tarayıcıda ölçüldü |
| E-postada Frappe, ERPNext ya da başka altyapı adı bulunmasın. | Karar, kodda test edildi |

## Gönderim kuralları

| Kural | Dayanak |
| --- | --- |
| Logo eklenirken hata çıkarsa e-posta yine gitsin. Hatayı günlüğe yazın. Parola ve kod e-postası logo yüzünden durmasın. | Kodda test edildi |
| Her e-postaya düz metin sürümü ekleyin. Düz metinde resim kodu kalmasın. | Kodda test edildi |
| HTML ile resimleri `multipart/related` içinde gönderin. Resim parçası `inline` olsun ve `Content-ID` taşısın. | Gerçek kutuda denendi |
| Gövdeyi değiştiren kod, abonelikten çıkma bağlantısını bozmasın. | Kodda test edildi |
| Ekler, takvim daveti ve alıcılar değişmeden kalsın. | Kodda test edildi |
| Bütün gönderim yollarını denetleyin. Kuyruk, SMTP ve Mailgun ayrı yollardır. | Kodda test edildi, gerçek Mailgun ile denenmedi |
| Şablon değişince kuyrukta bekleyen e-posta eski biçimde gider. Yayından önce kuyruğa bakın. | Kodun davranışı |
| Deneme e-postasını müşteriye göndermeyin. Yalnız kendi deneme adreslerinizi kullanın. | Karar |

## İmza ve otomasyon

- E-posta imzası da bu kurallara uyar. İmzadaki logo da beyaz zeminli PNG olur.
- Pano ek parça taşıyamaz. Kopyalanıp yapıştırılan imzada resim HTML'in içinde kalır.
- Yapıştırılan imzayı göndermeden önce kendi adresinize deneme gönderin. Ham iletide `cid:` arayın.
- SOGo'nun yapıştırılan resmi CID'ye çevirdiği yalnız kaynak kodunda görüldü. Gerçek gönderimle denenmedi.
- Otomatik e-posta da aynı ortak kabuktan geçer. Yeni bir şablon için ayrı logo kodu yazmayın.

## Hazır kod

Yeni kod yazmadan önce bu dosyalara bakın.

| Proje | Dosya |
| --- | --- |
| cronbi-chat | `cronbi_chat/setup/mail.py` |
| crm | `sales_partner_core/crm/eposta_resmi.py` ve `eposta_kabugu.py` |
| segika-web | `src/lib/eposta-sablonu.ts` |
| tradehub_core | `tradehub_core/notifications/email_logo.py` ve `email_layout.py` |

Frappe'de bütün e-postalar `make_email_body_message` kancasından geçer. cronbi-chat ve tradehub_core logoyu bu kancada ekler.

## İşin sırası

1. Değişiklik için önce başarısız olan bir test yazın.
2. Değişikliği ortak kabukta yapın.
3. Ham iletiyi `.eml` olarak kaydedin ve denetim betiğini çalıştırın.

   ```bash
   python3 scripts/eposta/eposta_denetle.py ileti.eml
   ```

4. E-postayı 320 ve 900 pikselde açın. Açık ve koyu modda bakın.
5. Resim yüklenmezse ne göründüğüne bakın.
6. Proje sahibi izin verirse gerçek posta kutularında deneyin.
7. Denenmeyen programları teslim notuna yazın.

Betik hata verirse e-postayı yayına almayın. Her projede aynı kontrolü yapan bir test bulunsun.

## Henüz denenmeyenler

- Gmail'in ve Outlook'un kendi koyu teması
- Telefondaki Gmail, Outlook ve iPhone Mail uygulamaları
- Bilgisayara kurulan eski Outlook ve Yahoo
- Gerçek Mailgun gönderimi
- Dört projenin yeni kodu, canlı yayından sonra gerçek posta kutularında

## Bilinen sınır

Resim yüklenmezse Safari ailesi marka adı yerine boş çerçeve gösterir. Chromium marka adını gösterir. Bu sonuç tarayıcıda ölçüldü.
