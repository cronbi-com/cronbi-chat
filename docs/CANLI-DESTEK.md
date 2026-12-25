# Canlı destek

Bu belge canlı desteği anlatır. Bir ziyaretçi web sitesinde “Canlı destek” kulakçığını açar ve mesaj yazar. Ekip bu mesaja Raven'de yanıt verir. Ziyaretçi yanıtı aynı sayfada görür.

Terimler şunlardır:

- Kulakçık, sayfanın kenarında duran küçük düğmedir.
- Site, segika.com gibi herkese açık bir web sitesidir.
- Konu, Raven'de bir mesajın altındaki yazışmadır.

## Siteyi açma

İlk iki adımı sistem yöneticisi yapar. Kalan adımları sohbet yöneticisi de yapabilir. İzinli adresleri yalnız sistem yöneticisi değiştirir.

1. Sohbet sitesinde `bench --site <site> migrate` komutunu çalıştırın. Komut `segika`, `istoc` ve `thoptan` kayıtlarını kapalı olarak ekler. Komut CRM kanalını da seçer.
2. Aşağıdaki “Kurulum denetimi” bölümünü uygulayın.
3. “Canlı destek sitesi” listesini açın. İngilizce adı “Cronbi Chat Live Site” kaydıdır.
4. Açacağınız sitenin kaydına girin.
5. “Raven kanalı” alanını denetleyin. Alan boşsa özel bir kanal seçin.
6. Yanıt verecek kişilerin bu kanalda olduğunu denetleyin.
7. “İzinli adresler” alanını denetleyin. Her satırda bir adres olur. Örneğin `https://istoc.com` yazın.
8. “Gizlilik metni adresi” alanını denetleyin.
9. “Etkin” kutusunu işaretleyin ve kaydı saklayın.

Komutun seçtiği kanallar şunlardır:

| Site | Raven kanalı |
|---|---|
| segika.com | `helpdesk-segika-crm` |
| istoc.com | `helpdesk-thoptan-istoc-crm` |
| thoptan.com | `helpdesk-thoptan-istoc-crm` |

Komut var olan kaydı değiştirmez. Kanalı değiştirirseniz sonraki kurulum seçiminizi korur.

Kaydın alanları şunlardır:

| Alan | Adı | Zorunlu mu? | Ne işe yarar? |
|---|---|---|---|
| `site_key` | Site anahtarı | Evet | Betik etiketindeki `data-site` değeridir. |
| `title` | Başlık | Evet | Ekip konuda bu adı görür. |
| `enabled` | Etkin | Hayır | Kutu işaretliyse canlı destek açıktır. |
| `channel` | Raven kanalı | Açmak için evet | Yeni görüşmeler bu kanala düşer. Kanal özel olmalıdır. |
| `bot` | Bot | Açmak için evet | Ziyaretçinin mesajını bu bot yazar. Hazır değer “Canlı Destek” botudur. |
| `allowed_origins` | İzinli adresler | Açmak için evet | Kulakçık yalnız bu adreslerde çalışır. |
| `privacy_url` | Gizlilik metni adresi | Açmak için evet | Ziyaretçi bağlantıyı ilk mesajdan önce görür. |
| `welcome_text` | Karşılama cümlesi | Hayır | Panelin ilk cümlesidir. |
| `open_days`, `opens_at`, `closes_at` | Açık günler, Açılış saati, Kapanış saati | Hayır | Saatler boşsa canlı destek hep açık görünür. |
| `saturday_opens_at`, `saturday_closes_at` | Cumartesi açılış saati, Cumartesi kapanış saati | Hayır | Alanlar boşsa cumartesi de aynı saatler geçerlidir. |
| `outside_hours_text` | Çalışma saati dışı cümlesi | Hayır | Çalışma saati dışında görünür. |

Karşılama cümlesi, çalışma saati cümlesi ve gizlilik adresinin birer İngilizce alanı da vardır. Türkçe dışındaki dillerde bu alanlar kullanılır.

Kurulum çalışma saatlerini hazır yazar. Saatler Türkiye saatidir:

| Gün | Saat |
|---|---|
| Pazartesiden cumaya kadar | 09:00 ile 17:00 arası |
| Cumartesi | 09:00 ile 13:00 arası |
| Pazar | Kapalı |

Ziyaretçi kapalı saatte de mesaj bırakabilir. Ekip mesajı Raven'de görür ve açılınca yanıt verir.

Kapatmak için “Etkin” kutusunun işaretini kaldırın. O andan sonra yeni mesaj gelmez. Sitede gezen bir ziyaretçi kulakçığı en çok 5 dakika daha görebilir. Açık kalan sayfada kulakçık, sayfa yenilenene kadar durur.

## Ekip nasıl yanıt verir?

1. Kanala “Yeni canlı destek görüşmesi” mesajı düşer. Mesajda site adı, sayfa adresi ve ilk mesaj vardır.
2. Mesajın altındaki konuyu açın.
3. Yanıtınızı konuya yazın. Ziyaretçi yanıtı birkaç saniye içinde görür.

Şu kurallara dikkat edin:

- Ziyaretçi konuya yazdığınız her yazıyı görür.
- Yalnız ekibin göreceği mesajın başına `not:` yazın. Örneğin `not: bu müşteriye dün kargo gönderdik` yazın.
- Bir nota verilen yanıt da not sayılır. Ziyaretçi o yanıtı görmez. Raven'in yanıtla düğmesi için de böyledir.
- Ziyaretçi yalnız ilk adınızı görür.
- İletilen mesajlar ziyaretçiye ulaşmaz.
- Bir mesajı düzeltirseniz ziyaretçideki mesaj da değişir.
- Bir mesajı silerseniz mesaj ziyaretçiden de kalkar. Ziyaretçi mesajı daha önce okumuş olabilir.
- Sildiğiniz mesaja bir ekip arkadaşınız yanıt vermiş olabilir. O yanıt da ziyaretçiden kalkar. Çünkü silinen mesaj bir not olabilirdi.
- Bir nottaki `not:` sözünü silerseniz mesaj ziyaretçiye gider. Birlikte gönderilen dosyalar da gider.

### Ziyaretçiye PDF ve resim gönderme

1. Dosyayı konuya ekleyin. Raven'in kendi dosya düğmesini kullanın.
2. İsterseniz yanına bir yazı yazın.
3. Mesajı gönderin. Ziyaretçi dosyayı kulakçıkta görür ve indirir.

| Dosya | Ziyaretçi alır mı? |
|---|---|
| PDF | Evet |
| PNG, JPG, WEBP ve GIF resimleri | Evet |
| Word, Excel, CSV, ses ve video | Hayır |
| iPhone'un HEIC resmi | Hayır. Resmi önce JPG yapın. |
| 10 MB'tan büyük dosya | Hayır |

- 2 MB'a kadar olan resim mesajın içinde görünür. Daha büyük resmi ziyaretçi “İndir” düğmesiyle alır.
- Ziyaretçi dosyanın adını da görür. Göndermeden önce dosyanın adına bakın.
- Dosyayı yalnız ekip görecekse yanına yazdığınız yazıya `not:` ile başlayın.
- Bir nota dosyayla yanıt verirseniz o dosya da ziyaretçiye gitmez.
- Dosyayla birlikte giden notu tek başına silemezsiniz. Önce dosyayı silin. Not tek başına silinseydi dosya ziyaretçiye giderdi.
- Bir nota verilen yanıtta da aynı kural geçerlidir.
- Yanlış dosya gönderirseniz dosyanın mesajını silin. Ziyaretçi dosyayı daha önce indirmiş olabilir.

Ziyaretçi ekibe dosya gönderemez.

### Ziyaretçiye randevu bağlantısı gönderme

1. CRM'de kişinin randevu bağlantısını oluşturun ve kopyalayın.
2. Bağlantıyı konuya yapıştırın ve gönderin.
3. Ziyaretçi uzun adres yerine “Randevu saatinizi seçin” düğmesini görür.
4. Ziyaretçi düğmeye basar. Randevu sayfası yeni sekmede açılır.

- Bağlantının yanına bir cümle yazabilirsiniz. Cümle düğmenin üstünde görünür.
- Düğme yalnız tanınan bir CRM adresi için çıkar. Adres, etkin bir `Cronbi Chat Source` kaydında yazılı olmalıdır.
- Tanınmayan adres sıradan bir bağlantı olarak görünür.
- Ziyaretçinin yazdığı adres hiçbir zaman düğme olmaz.
- Bağlantı kişiye özeldir. Başka bir ziyaretçiye göndermeyin.

### Konuya kimler eklenir?

Kanaldaki kişiler yeni konuya kendiliğinden eklenir. En çok 50 kişi eklenir. Kanalı sessize alan kişi eklenmez.

Bir kişi kanaldan çıkarsa o kanalın canlı destek konularından da çıkar. Kanala sonradan giren kişi eski konulara eklenmez.

Raven bir kanalı başka çalışma alanına taşırken kişileri farklı bir yolla çıkarır. O zaman konulardaki kişileri elle çıkarın.

## Siteye ekleme

İki yol vardır. İlk yolu öneririz.

### Dosyaları sitenin kendisi verir

1. Bu depodaki `cronbi_chat/public/canli-destek/` klasöründen beş dosyayı kopyalayın:
   - `kulakcik.js`
   - `kulakcik.css`
   - `ortak.css`
   - `panel.js`
   - `panel.css`
2. Dosyaları sitenin `/canli-destek/` klasörüne koyun. Beş dosya yan yana durmalıdır.
3. Sayfaya şu satırı ekleyin:

   ```html
   <script async src="/canli-destek/kulakcik.js" data-site="istoc" data-sohbet="https://chat.cronbi.com"></script>
   ```

4. Sitenin CSP kuralındaki `connect-src` listesine `https://chat.cronbi.com` adresini ekleyin. CSP, sayfanın hangi adreslerle konuşacağını söyleyen kuraldır.

Dosyalar satır içi stil ve satır içi betik kullanmaz. `script-src 'self'` ve `style-src 'self'` yeterlidir.

Yeni sürümde beş dosyayı birlikte değiştirin. `kulakcik.js` dosyasını uzun süre önbellekte tutmayın.

### Dosyaları sohbet sitesi verir

```html
<script async src="https://chat.cronbi.com/assets/cronbi_chat/canli-destek/kulakcik.js" data-site="segika"></script>
```

Bu yolda CSP kuralında `script-src`, `style-src` ve `connect-src` listelerine sohbet adresini ekleyin.

### Etiketin değerleri

| Değer | Ne yazılır? |
|---|---|
| `data-site` | Site anahtarı. Bu değer yoksa kulakçık kendiliğinden başlamaz. |
| `data-sohbet` | Sohbet sitesinin adresi. Yoksa betiğin kendi adresi kullanılır. |
| `data-tema` | `acik`, `koyu` ya da `sistem`. Hazır değer `sistem`. |
| `data-dil` | `tr`, `en`, `ar` ya da `ru`. Hazır değer `tr`. Arapça ve Rusçada metinler İngilizcedir. |
| `data-kulakcik` | `yok` yazarsanız kulakçık görünmez. Paneli sitenin kendi düğmesi açar. |

### Betikle kullanma

```js
CronbiDestek.baslat({ site: 'istoc', sohbet: 'https://chat.cronbi.com', dil: 'tr', kulakcik: false });
CronbiDestek.ac();
CronbiDestek.kapat();
CronbiDestek.kaldir();
```

`baslat` aynı değerlerle yeniden çağrılırsa bir şey yapmaz. Değerler değiştiyse kulakçığı baştan kurar.

Durum değişince `window` üzerinde `cronbi-destek:durum` olayı çıkar. Olayın `detail` değeri şöyledir:

```js
{ hazir: true, acik: false, okunmamis: 0 }
```

`hazir` değeri `false` ise canlı destek kapalıdır. Kendi düğmenizi o zaman gizleyin.

### Görünüm

Site şu değişkenleri `:root` üzerinde yazabilir:

| Değişken | Ne işe yarar? |
|---|---|
| `--cronbi-destek-vurgu` | Kulakçığın ve düğmenin rengi |
| `--cronbi-destek-vurgu-ustu` | O rengin üstündeki yazının rengi |
| `--cronbi-destek-zemin` | Panelin zemini |
| `--cronbi-destek-metin` | Panelin yazı rengi |
| `--cronbi-destek-baslik-zemin` | Panelin üst bölümünün rengi. Koyu bir renk yazın. |
| `--cronbi-destek-baslik-metin` | Üst bölümün yazı rengi |
| `--cronbi-destek-isaret` | Başlıktaki noktanın ve halkaların rengi |
| `--cronbi-destek-yazi` | Yazı tipi. Hazır değer Outfit'tir. |
| `--cronbi-destek-yaricap` | Köşe yuvarlaklığı |
| `--cronbi-destek-dikey` | Kulakçığın yüksekliği. Hazır değer `60%`. |
| `--cronbi-destek-alt-bosluk` | Alt kenardan uzaklık. Örneğin alt menünün yüksekliği. |
| `--cronbi-destek-katman` | Kulakçığın katmanı. Hazır değer `1000`. |
| `--cronbi-destek-panel-katman` | Açık panelin katmanı. Yoksa kulakçığın katmanı kullanılır. |

Panel açılınca sitenin üstüne yüzde 50 siyah bir örtü gelir. Arkadaki sayfa 2 piksel bulanıklaşır ve kullanılamaz. Ziyaretçi paneli üç yolla kapatır:

- “Kapat” düğmesine basar.
- Örtüye basar.
- Escape tuşuna basar.

Yazılan metin panel kapanınca silinmez. Örtünün rengi ve bulanıklığı `ortak.css` dosyasındaki `--kd-ortu` ve `--kd-ortu-bulanik` değerleridir.

Renkleri çift olarak yazın. `vurgu` yazarsanız `vurgu-ustu` da yazın. `zemin` yazarsanız `metin` de yazın. `baslik-zemin` yazarsanız `baslik-metin` de yazın. Koyu tema da aynı değişkenleri kullanır.

Outfit dosyası bu klasörde yoktur. Yazı tipini site kendi stil dosyasıyla verir. Site vermezse tarayıcı sistemin yazı tipini kullanır.

## Sınırlar

Sınırlar kötüye kullanımı durdurur.

| Sınır | Değer |
|---|---|
| Bir adresin bütün istekleri | 1 dakikada 600 |
| Bir adresin yeni görüşmeleri | 10 dakikada 10, bir günde 60 |
| Bir adresin mesajları | 10 dakikada 60 |
| Bir sitenin yeni görüşmeleri | 1 saatte 2000 |
| Bir görüşmenin mesajları | 1 dakikada 20 |
| Bir görüşmede ziyaretçinin bütün mesajları | 300 |
| Bir mesajın uzunluğu | 2000 karakter |

IPv6 kullanan bir cihazın bütün adresleri tek adres sayılır. Aynı geniş IPv6 ağından bir saatte en çok 200 yeni görüşme açılır.

Ziyaretçi 24 saat bir şey yapmazsa görüşme biter. Sonraki mesaj yeni bir görüşme açar.

## Kurulum denetimi

Adres sınırları ziyaretçinin gerçek adresine göre çalışır. Bu yüzden siteyi açmadan önce Frappe'nin gördüğü adresi denetleyin.

Frappe 16.68.0 adresi şöyle bulur:

- Bağlantı internetteki bir adresten geliyorsa o adresi kullanır. `X-Forwarded-For` başlığına bakmaz.
- Bağlantı özel ağdaki bir vekil sunucudan geliyorsa başlığı sağdan sola okur. Özel ağda olmayan ilk adresi kullanır.

Vekil sunucu, istekleri siteye ileten sunucudur. Ziyaretçi başlığa uydurma bir adres yazabilir. Vekil sunucu gerçek adresi sona eklerse uydurma adres işe yaramaz. Vekil sunucu ziyaretçinin başlığını hiç değiştirmeden iletirse uydurma adres geçerli olur.

Şu adımları uygulayın:

1. Ofis ağından sohbet sitesine yanlış parolayla girmeyi deneyin.
2. Aynı denemeyi telefonun mobil internetiyle yapın.
3. Şu komutla uydurma adresi deneyin:

   ```bash
   curl -s -o /dev/null -H 'X-Forwarded-For: 203.0.113.200' -H 'Content-Type: application/json' -d '{"usr":"deneme@ornek.test","pwd":"yanlis"}' https://chat.cronbi.com/api/method/login
   ```

4. Sohbet sitesinde “Aktivite Günlüğü” listesini açın. Listenin İngilizce adı “Activity Log” sözüdür.
5. Son üç kaydın “IP Adresi” alanına bakın.

Sonucu şöyle okuyun:

- İlk iki kayıtta iki farklı internet adresi varsa ayar doğrudur.
- İlk iki kayıtta aynı adres varsa vekil sunucu gerçek adresi iletmiyor. Siteyi açmadan önce vekil sunucunun ayarını düzeltin.
- Üçüncü kayıtta `203.0.113.200` varsa uydurma adres geçiyor. Siteyi açmadan önce vekil sunucunun ayarını düzeltin.

Frappe yalnız özel ağ adresi görürse adres sınırları 20 kat genişler. Çünkü o adres bütün ziyaretçilerin ortak adresidir. O zaman `cronbi_chat` günlüğüne günde bir uyarı yazılır.

MariaDB 11.6 ve sonrasında `innodb_snapshot_isolation` ayarı açık gelir. Bu ayar aynı anda gelen iki isteği hatayla durdurabilir. Veritabanında `innodb_snapshot_isolation=OFF` yazın.

## Gizlilik

- Ziyaretçinin mesajları yalnız Raven'de durur.
- Canlı destek kayıtları mesaj metnini, adı ve IP adresini içermez.
- Ziyaretçinin anahtarı veritabanında yalnız özet olarak durur. Özetten anahtar geri bulunamaz.
- Tarayıcı deposunda görüşmenin anahtarı ve iki tarih durur. Mesajlar orada durmaz.
- Sekme açıkken sitenin destek ayarı da tarayıcıda durur. Bu ayarda kişisel bilgi yoktur.
- Sayfa adresi Raven'e sorgu bölümü olmadan yazılır.
- Kulakçık çerez kullanmaz.

Saklama süresi şöyledir. Proje sahibi en az 3 yıla 25 Aralık 2026 Cuma günü karar verdi.

| Ne zaman? | Ne olur? |
|---|---|
| Son hareketten 30 gün sonra | Görüşmeyi ziyaretçinin tarayıcısına bağlayan bilgi silinir. Mesajlar kalır. |
| Son mesajdan 3 yıl sonra | Mesajlar, dosyalar ve konu kalıcı olarak silinir. |
| Silmeden sonra | Silme tarihini gösteren bir satır kalır. Satırda ad, mesaj ve adres yoktur. |

Kimse ziyaretçi mesajını, canlı destek konusunu ve o kanalı Raven'de elle silemez. Ziyaretçi silme isterse sohbet yöneticisi görüşme kaydındaki “Yazıları silin” düğmesini kullanır. Adımlar `docs/SOHBET-YONETIMI.md` dosyasındadır.

Ekip bir ziyaretçi mesajını başka bir kanala iletirse o kopya kalır. O kopyayı ekip kendisi siler.

Yedeklerdeki eski kopyalar bu silmenin dışındadır. Yedeğin kendi süresi dolunca o kopyalar da gider.

Sitenin gizlilik metni şunları söylemelidir:

- Canlı destekte yazılan mesajlar ve ad ekibin sohbet sisteminde saklanır.
- Mesajların saklama süresi ve silme isteğinin nasıl yapılacağı.
- Görüşmenin sürmesi için tarayıcıda bir anahtar durur.

### Gizlilik metni için hazır yazı

Bu yazı bir taslaktır. Hukukçu onaylamadan yayınlamayın. Köşeli ayraçları doldurun.

> **Canlı destek**
>
> Canlı destekte yazdığınız mesajları, isterseniz yazdığınız adı ve bulunduğunuz sayfanın adresini işleriz. Bu bilgileri sorunuza yanıt vermek için kullanırız.
>
> Mesajları [şirketin adı] ekibi okur. Ekip size dosya gönderebilir. Mesajlar ve dosyalar [ülke] içindeki sunucuda durur.
>
> Mesajları son mesajdan sonra 3 yıl saklarız. Süre dolunca mesajları ve dosyaları kalıcı olarak sileriz.
>
> Görüşmenin sürmesi için tarayıcınızda bir anahtar durur. Çerez kullanmayız.
>
> Mesajlarınızın bir kopyasını ya da silinmesini isteyebilirsiniz. Bunun için [e-posta adresi] adresine yazın. En geç 30 gün içinde yanıt veririz.

Hukukçu şunlara karar verir:

- Bilgileri işlemenin yasal dayanağı nedir?
- 3 yıllık süre bu iş için uygun mudur?
- Sunucu yurt dışındaysa hangi sözleşme gerekir? Türkiye'deki kural, imzadan sonraki 5 iş günü içinde kuruma bildirim ister.
- Avrupa Birliği'nden ziyaretçi varsa metne ne eklenir?

Kaynaklar:

- [Kişisel verilerin silinmesi yönetmeliği](https://www.kvkk.gov.tr/Icerik/5441/KISISEL-VERILERIN-SILINMESI-YOK-EDILMESI-VEYA-ANONIM-HALE-GETIRILMESI-HAKKINDA-YONETMELIK)
- [Yurt dışına aktarım sözleşmesi duyurusu](https://www.kvkk.gov.tr/Icerik/8170/Yurt-Disina-Kisisel-Veri-Aktariminda-Kullanilacak-Standart-Sozlesmelerde-Dikkat-Edilmesi-Gereken-Hususlara-Iliskin-Kamuoyu-Duyurusu)

## Temizlik

Zamanlanmış iş yoktur. Temizlik, bir ziyaretçinin isteği gelince en çok dakikada bir çalışır.

- 30 dakika sessiz kalan görüşmenin konusuna bir satır yazılır. İstek gelmezse satır daha geç yazılır.
- Süresi dolan görüşmeler aynı anda silinir. Bir seferde en çok 3 görüşme silinir. Her `bench migrate` komutu da bu silmeyi yapar.

## Uçlar

Bütün uçlar `POST /api/method/cronbi_chat.live.api.<ad>` biçimindedir. Gövde JSON'dur. Anahtar yalnız gövdede gider.

| Uç | Gövde | Yanıt |
|---|---|---|
| `config` | `site`, `lang` | `welcome`, `privacy_url`, `open`, `outside_hours`, `max_text` |
| `start` | `site`, `text`, `client_id`, `name`, `page` | `token`, `cursor`, `messages` |
| `send` | `site`, `token`, `text`, `client_id`, `cursor` | `cursor`, `messages` |
| `poll` | `site`, `token`, `cursor` | `cursor`, `messages` |
| `file` | `site`, `token`, `message` | Dosyanın kendisi |
| `close` | `site`, `token` | Yalnız `ok` |

- `messages` değeri `null` ise bir şey değişmemiştir. Değer doluysa ekranda görünecek bütün mesajları taşır.
- Mesajın parçaları düz yazıdır. Hiçbir yanıt HTML taşımaz.
- Randevu bağlantısının parçasında `"kind": "appointment"` alanı da vardır. Eski `panel.js` bu alanı tanımaz ve sıradan bağlantı gösterir.
- Dosyalı mesajda `file` alanı vardır. Alan dosyanın adını, türünü ve boyutunu taşır. Dosyanın adresi hiçbir yanıtta yoktur.
- `file` ucu yalnız ziyaretçinin kendi listesindeki dosyayı verir. İçerik PDF ya da resim değilse dosyayı vermez.
- Bir görüşme dakikada en çok 120 dosya isteyebilir.
- Aynı `client_id` ile gelen ikinci istek mesajı ikinci kez yazmaz.

| Durum kodu | `code` | Anlamı |
|---|---|---|
| 400 | `invalid` | İstek yanlış yazılmış. |
| 403 | `unavailable` | Site kapalı, adres izinli değil ya da kişi giriş yapmış. |
| 404 | `no-file` | Dosya yok ya da ziyaretçiye gitmez. |
| 409 | `full` | Görüşme 300 mesaja ulaştı. |
| 410 | `gone` | Görüşme bitmiş ya da anahtar yanlış. |
| 413 | `too-large` | Gövde 16 KB sınırını aştı. |
| 429 | `too-many` | Sınır aşıldı. `retry_after` saniye sonra yeniden deneyin. |
| 503 | `unavailable` | Beklenmeyen bir hata oldu. |

`config` ucu kapalı sitede 200 kodunu ve `ok: false` değerini verir. Böylece sitenin her sayfasında tarayıcı hatası çıkmaz. Bozuk JSON'u Frappe 417 koduyla geri çevirir.

## Testler

Backend testleri test sitesinde çalışır:

```bash
bench --site <test-sitesi> run-tests --app cronbi_chat
```

HTTP ve tarayıcı denetimleri yerel bir sohbet sitesiyle konuşur. Gereken ortam değişkenleri denetim dosyalarının başında ve `frontend/testler/canli-destek-ortak.mjs` dosyasında yazılıdır.

```bash
node frontend/testler/canli-destek-http-denetimi.mjs
node frontend/testler/canli-destek-denetimi.mjs chromium
node frontend/testler/canli-destek-denetimi.mjs webkit
```

Tarayıcı bildiriminin denetimi ayrıdır. Gereken ortam değişkenleri dosyanın başında yazılıdır.

```bash
node frontend/testler/bildirim-denetimi.mjs gorunum chromium
node frontend/testler/bildirim-denetimi.mjs gorunum webkit
node frontend/testler/bildirim-denetimi.mjs gercek
```
