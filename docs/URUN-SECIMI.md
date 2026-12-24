# Mesaja ürün ekleme

Bu belge, ekip üyesinin sohbette “/” yazarak nasıl ürün eklediğini anlatır.

Ürünler sohbet sitesinde durmaz. Ürünler bağlı CRM ya da TradeHub sitesinde durur. Sohbet sitesi ürünü o siteden sorar.

## Kişi ne yapar?

1. Kişi mesaj kutusuna `/ürün` ve ürünün adını yazar. Örnek: `/ürün kalem`
2. Sistem bulunan ürünleri kutunun üstünde listeler.
3. Kişi listeden bir ürün seçer.
4. Sistem ürünün adını, kodunu ve bağlantısını mesaja ekler.
5. Kişi mesajı kendisi gönderir.

Kısa yol da vardır. Kişi `/kalem` yazarsa sistem “kalem” sözünü arar.
Kısa yolda sistem ilk satırı kendisi seçmez. Kişi satırı oklarla, fareyle ya da dokunarak seçer.
Bu sayede “100 TL /adet” yazan kişi Enter tuşuna basınca mesajı düz yazı olarak gider.

Liste şu iki yerde aynı biçimde çalışır:

- Raven'in kendi sayfasında
- Panele gömülen sohbet modülünde

| Tuş | Ne olur? |
|---|---|
| Yukarı ve aşağı ok | Kişi listede gezer. |
| Enter ya da Tab | Sistem işaretli ürünü mesaja ekler. |
| Ctrl ya da Cmd ile Enter | Sistem işaretli ürünü mesaja ekler. |
| Escape | Liste kapanır. Yazı kalır. |

İşaretli satır varken Enter tuşu mesajı göndermez.

“/” işareti yalnız satır başında ya da boşluktan sonra komuttur. `a/b` ve `https://` listeyi açmaz.

## Aramayı açmak

Kaynakları kuran komut aramayı iStoc ve Thoptan için açar. Segika için arama kapalıdır.

Aramayı elle açmak için şu adımları uygulayın:

1. Sohbet sitesinde ilgili `Cronbi Chat Source` kaydını açın.
2. “Ürün araması açık” kutusunu işaretleyin.
3. Aşağıdaki iki alanı gerekiyorsa doldurun.
4. Kaydı kaydedin.

| Alan | Ne zaman doldurulur? | Örnek |
|---|---|---|
| “Ürün sitesinin adresi” | Ürünlerin durduğu site, kaydın taban adresinde değilse | `https://erp.ornek.com` |
| “Ürün bağlantısı adresleri” | Ürün sayfaları ya da resimleri başka adresteyse | `https://www.ornek.com` |

Bir kanal birden çok siteye bağlı olabilir. iStoc ve Thoptan aynı Helpdesk kanalını kullanır. Sistem o zaman bütün siteleri aynı anda arar. Listede her ürünün yanında sitesinin adı yazar. Bir site yanıt vermezse öteki sitenin ürünleri yine görünür.

Kanalın kaynağını sistem kendisi bulur. Önce kanala yönlenen projeye bakar. Yönlendirme yoksa giriş kanallarına bakar.

Kanalın ürün kaynağı yoksa “/” düz yazıdır.

Arama açıkken ürün sitesinin adresi `https` ile başlamalıdır. Taban adres de bu kurala uyar.

## Birden çok projesi olan ürün sitesi

Stok ürününün kaydında proje yazmaz. Bu yüzden sistem ürünün hangi projeye ait olduğunu bilemez.
Ürün sitesinde birden çok proje varsa stok ürünleri ilk kurulumda çıkmaz. Vitrin ilanları çıkar.

Yönetici her projeyi bir şirkete ya da depolara bağlar. Bağlantıyı ürün sitesinin ayar dosyasına yazar.
Ayarın adı `sp_stok_kapsami` olur:

```json
{
  "sp_stok_kapsami": {
    "a-projesi": {"sirket": "A Ticaret", "fiyat_listesi": "A Satış"},
    "b-projesi": {"depolar": ["B Depo - B"]}
  }
}
```

| Bilgi | Anlamı |
|---|---|
| `sirket` | ERPNext'teki şirketin adı. Sistem o şirketin depolarındaki ürünleri gösterir. Ürünün varsayılanlarında şirket yazıyorsa ürün yine çıkar. |
| `depolar` | Depoların tam adları. Sistem yalnız bu depolardaki ürünü ve stoku gösterir. Grup deposu yazmayın. |
| `fiyat_listesi` | Projenin satış listesi. Yazmazsanız sistem sitenin genel satış listesini okur. |

- Her projede `sirket` ya da `depolar` bulunmalıdır.
- Projenin ayarı yoksa ya da yanlışsa o projede stok ürünü çıkmaz.
- Kanal yalnız giriş kanalıysa projesi bilinmez. Çok projeli sitede o kanalda stok ürünü çıkmaz.
- Tek projeli sitede bu ayar gerekmez.

## Sohbet sitesinin ucu

Adres: `POST /api/method/cronbi_chat.products.search.search`

| Girdi | Anlamı |
|---|---|
| `channel` | Kanalın ya da konu dizisinin kimliği |
| `text` | Aranan metin. En çok 100 karakter olur. Boş metin son ürünleri getirir. |

Yanıtlar şunlardır:

```json
{"available": false}
{"available": true}
{"available": true, "products": [{"kind": "listing", "code": "KLM-1", "title": "Kalem", "price": "12 ₺ + KDV", "stock": "Stokta 5 adet", "image": "", "link": "https://www.ornek.com/urun/kalem"}]}
{"available": true, "products": [], "error": "unavailable"}
```

- Kanala birden çok site bağlıysa ürünün `site` alanı da gelir. Örnek: `"site": "istoc.com"`
- `error` yalnız hiç ürün bulunmadığında ve bir site yanıt vermediğinde gelir.
- `text` yoksa uç yalnız kanalda ürün olup olmadığını söyler. Uç o zaman ürün sitesine gitmez.
- `error` geldiğinde ekran “Ürünler şu anda aranamıyor.” yazar.
- Kanalın üyesi olmayan kişi arama yaparsa 403 alır. `text` yoksa yanıt `{"available": false}` olur.
- Konu dizisinde ana kanalın üyeliğine bakılır. Giriş yapmayan kişi her zaman 403 alır.
- Bir kişi dakikada en çok 90 istek gönderir.
- Uç panelin kısa ömürlü oturum belirteciyle de çalışır.

## Ürün sitesinin ucu

Sohbet sitesi şu adrese imzalı bir `POST` isteği gönderir:

`<ürün sitesi>/api/method/sales_partner_core.rest.yonlendir?yol=sohbet/urunler`

```json
{"purpose": "products.search", "request_id": "tekil kimlik", "query": "kalem", "project": "a-projesi", "limit": 8}
```

- İmza ve başlıklar `docs/KOPRU.md` belgesindeki imzayla aynıdır. `request_id` değeri `X-Cronbi-Event-Id` başlığındadır.
- `purpose` değeri imzanın içindedir. Bu yüzden başka iş için atılan imza burada geçmez.
- Ürün sitesi bir kimliği bir kez kabul eder.
- Anahtar değişirken ürün sitesi 401 verebilir. Sohbet sitesi o zaman önceki anahtarla bir kez daha dener.
- Arama süresi dolarsa ve hiç ürün bulunmazsa ürün sitesi 503 verir.
- Aramayı kimin yaptığı ürün sitesine gitmez.
- Yanıt `{"products": [...]}` biçimindedir. Ürünün yedi alanı yukarıdaki örnekte görünür.

Başka bir site de bu ucu yazarsa sohbete ürün verebilir.
Ürün sitesi ortak anahtarı bilir. Aynı anahtar CRM'in taleplerini ve sohbet girişini de imzalar.
Bu yüzden ürün sitesi, CRM kadar güvendiğiniz bir site olmalıdır.

## Güvenlik

- Sohbet sitesi yanıta güvenmez. Her alanı temizler ve kısaltır.
- Bağlantı ve resim yalnız kaynağın kendi adreslerinde olabilir. Başka adresteki ürün listeye girmez.
- Sohbet sitesi yönlendirme izlemez. En çok 64 KB yanıt okur.
- Bağlantı 2 saniyede kurulmazsa sistem vazgeçer. Site 4 saniye hiç veri göndermezse de vazgeçer.
- Sistem yanıtın gövdesini isteğin başından sonraki 6. saniyeye kadar okur.
- Başlıkları çok yavaş gönderen site bu süreyi uzatabilir. Toplam süre için kesin sınır yoktur.
- Site kapalıysa ya da bozuksa sistem o siteye 10 saniye yeni arama göndermez.
- Tek bir arama reddedilirse bu bekleme başlamaz.
- Sohbet sitesi aranan metni günlüğe yazmaz.

## Raven sayfasına nasıl eklenir?

Raven'in mesaj kutusunda eklenti yeri yoktur. Uygulama, girişli kişinin `/raven` sayfasına küçük bir betik ekler. Raven'in kodu değişmez.

- Eklemeyi `cronbi_chat/products/page.py` yapar.
- Betik `cronbi_chat/public/urun-secimi/raven.js` dosyasıdır.
- Betik sayfayı tanımazsa hiçbir şey yapmaz. Mesaj kutusu eskisi gibi çalışır.
- Betik Raven 3.3.0 ile denendi. Raven'i yükseltince denetimi yeniden çalıştırın.
- Sürümü aldıktan sonra `bench build --app cronbi_chat` ve `bench migrate` çalıştırın. İlk komut betiğin klasörünü yayına açar.

## Modülün kopyaları

Asıl dosyalar `frontend/sohbet-modulu/` klasöründedir. Raven sayfası ve CRM paneli bu dosyaların kopyasını kullanır.
`ozet.json` her dosyanın özetini taşır. Özet, kopyanın değişip değişmediğini gösterir.

Modülü değiştirdikten ya da dalları birleştirdikten sonra şu komutu çalıştırın:

```bash
node frontend/araclar/modul-ozeti.mjs --hedef <crm deposu>/frontend/public/sohbet-modul
```

Komut özeti yazar ve kopyaları yeniler. `--hedef` yazmazsanız komut yalnız bu depoyu yeniler.

Kopya eskiyse iki depoda da test kalır:

- Bu depoda `frontend/testler/modul-ozeti.test.mjs`
- CRM deposunda `frontend/src/modul/derleme/sohbetOzeti.test.ts`

## Testler

```bash
bench --site deneme-siteniz run-tests --module cronbi_chat.products.test_search
bench --site deneme-siteniz run-tests --module cronbi_chat.products.test_page
node --test frontend/testler/urun-komutu.test.mjs frontend/testler/modul-ozeti.test.mjs
node frontend/testler/urun-secimi-denetimi.mjs chromium
node frontend/testler/urun-secimi-denetimi.mjs webkit
```

Son iki komut gerçek bir ürün sitesi ve sohbet sitesi ister. Ayarlar dosyanın başında yazar.

## Bilinen sınırlar

- Raven'in telefon uygulamaları kendi sayfasını taşır. Betik o sayfaya ulaşmaz. Telefonda tarayıcıyı kullanın.
- Bir siteden kanala birden çok proje yönleniyorsa arama ilk projenin vitrin adresini kullanır.
- Bir kanalda en çok 3 site aranır.
- Segika kanalında TradeHub ürünü çıkmaz. Her kaynak yalnız kendi sitesini arar.
- Stok ürününün herkese açık sayfası yoksa bağlantı ürün kaydına gider. Bu sayfa ürün sitesinde giriş ister.
- Modülde ürün adının içini değiştirirseniz bağlantı silinir. Ad düz yazı olarak kalır.
- Mesajdaki ad sonradan değişmez. Güncel bilgi bağlantının açtığı sayfadadır.
