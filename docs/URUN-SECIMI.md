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

Liste şu iki yerde aynı biçimde çalışır:

- Raven'in kendi sayfasında
- Panele gömülen sohbet modülünde

| Tuş | Ne olur? |
|---|---|
| Yukarı ve aşağı ok | Kişi listede gezer. |
| Enter ya da Tab | Sistem işaretli ürünü mesaja ekler. |
| Escape | Liste kapanır. Yazı kalır. |

Liste açıkken Enter tuşu mesajı göndermez.

“/” işareti yalnız satır başında ya da boşluktan sonra komuttur. `a/b` ve `https://` listeyi açmaz.

## Aramayı açmak

Aramayı sohbet yöneticisi açar. Arama ilk kurulumda kapalıdır.

1. Sohbet sitesinde ilgili `Cronbi Chat Source` kaydını açın.
2. “Ürün araması açık” kutusunu işaretleyin.
3. Aşağıdaki iki alanı gerekiyorsa doldurun.
4. Kaydı kaydedin.

| Alan | Ne zaman doldurulur? | Örnek |
|---|---|---|
| “Ürün sitesinin adresi” | Ürünlerin durduğu site, kaydın taban adresinde değilse | `https://erp.ornek.com` |
| “Ürün bağlantısı adresleri” | Ürün sayfaları ya da resimleri başka adresteyse | `https://www.ornek.com` |

Kanalın kaynağını sistem kendisi bulur. Önce kanala yönlenen projeye bakar. Yönlendirme yoksa giriş kanallarına bakar.

Kanalın ürün kaynağı yoksa “/” düz yazıdır.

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

- `text` yoksa uç yalnız kanalda ürün olup olmadığını söyler. Uç o zaman ürün sitesine gitmez.
- `error` geldiğinde ekran “Ürünler şu anda aranamıyor.” yazar.
- Kanalın üyesi olmayan kişi 403 alır. Konu dizisinde ana kanalın üyeliğine bakılır.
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
- Aramayı kimin yaptığı ürün sitesine gitmez.
- Yanıt `{"products": [...]}` biçimindedir. Ürünün yedi alanı yukarıdaki örnekte görünür.

Başka bir site de bu ucu yazarsa sohbete ürün verebilir.

## Güvenlik

- Sohbet sitesi yanıta güvenmez. Her alanı temizler ve kısaltır.
- Bağlantı ve resim yalnız kaynağın kendi adreslerinde olabilir. Başka adresteki ürün listeye girmez.
- Sohbet sitesi yönlendirme izlemez. En çok 64 KB yanıt okur.
- İstek en çok 6 saniye sürer. Hata olursa sistem o siteye 10 saniye yeni arama göndermez.
- Sohbet sitesi aranan metni günlüğe yazmaz.

## Raven sayfasına nasıl eklenir?

Raven'in mesaj kutusunda eklenti yeri yoktur. Uygulama, girişli kişinin `/raven` sayfasına küçük bir betik ekler. Raven'in kodu değişmez.

- Eklemeyi `cronbi_chat/products/page.py` yapar.
- Betik `cronbi_chat/public/urun-secimi/raven.js` dosyasıdır.
- Betik sayfayı tanımazsa hiçbir şey yapmaz. Mesaj kutusu eskisi gibi çalışır.
- Betik Raven 3.3.0 ile denendi. Raven'i yükseltince denetimi yeniden çalıştırın.
- Sürümü aldıktan sonra `bench build --app cronbi_chat` ve `bench migrate` çalıştırın. İlk komut betiğin klasörünü yayına açar.

Liste kodunun iki kopyası vardır. Asıl kopya `frontend/sohbet-modulu/` klasöründedir. Değişiklikten sonra iki dosyayı kopyalayın:

```bash
cp frontend/sohbet-modulu/urun-secimi.js frontend/sohbet-modulu/urun-secimi.css cronbi_chat/public/urun-secimi/
```

Kopyalar farklıysa `cronbi_chat.products.test_page` testi kalır.

## Testler

```bash
bench --site deneme-siteniz run-tests --module cronbi_chat.products.test_search
bench --site deneme-siteniz run-tests --module cronbi_chat.products.test_page
node --test frontend/testler/urun-komutu.test.mjs
node frontend/testler/urun-secimi-denetimi.mjs chromium
node frontend/testler/urun-secimi-denetimi.mjs webkit
```

Son iki komut gerçek bir ürün sitesi ve sohbet sitesi ister. Ayarlar dosyanın başında yazar.

## Bilinen sınırlar

- Raven'in telefon uygulamaları kendi sayfasını taşır. Betik o sayfaya ulaşmaz. Telefonda tarayıcıyı kullanın.
- Bir kanala birden çok proje yönleniyorsa arama ilk projenin vitrin adresini kullanır.
- Stok ürününün herkese açık sayfası yoksa bağlantı ürün kaydına gider. Bu sayfa ürün sitesinde giriş ister.
- Mesajdaki ad ve fiyat sonradan değişmez. Güncel bilgi bağlantının açtığı sayfadadır.
