# Gömülebilir sohbet modülü

Bu klasör, bir panelin içine yerleşen sohbet ekranını taşır. Ekran Raven'in HTTP uçlarıyla konuşur.

Raven'in kendi ekranı ana sohbet deneyimidir ve sohbet sitesinde çalışır. Bu modül o ekranın yerine geçmez. Modül, panelden çıkmadan sohbete bakmak ve yazmak içindir.

Bu klasörde Raven'in frontend kodundan kopya yoktur.

## Dosyalar

| Dosya | İşi |
|---|---|
| `sohbet-modulu/kayit.js` | Panelin yüklediği giriş dosyası. Modülü `window.CronbiSohbet` adına yazar. |
| `sohbet-modulu/sohbet-modulu.js` | Modülün kendisi: oturum, kanal listesi, konuşma ve yazma kutusu. Bağımlılığı yoktur. |
| `sohbet-modulu/ortak.js` | Dosyaların ortak kullandığı küçük işlevler. |
| `sohbet-modulu/icerik.js` | Mesajın güvenli gösterimi, gönderilecek HTML ve düzenlenecek metin. |
| `sohbet-modulu/mesaj-listesi.js` | Mesaj listesi. Yenilemede değişmeyen mesaja dokunmaz. |
| `sohbet-modulu/mesaj-eylemleri.js` ve `mesaj-eylemleri.css` | Tepkiler, küçük menü ve silme onayı. |
| `sohbet-modulu/dosya.js` ve `dosya.css` | Dosya gönderme sırası, ilerleme, iptal ve hata. |
| `sohbet-modulu/dosya-goster.js` | Gelen resmi gösterme ve dosyayı indirme. |
| `sohbet-modulu/taslak.js` | Yarım mesajın kuralları. Gönderme bitince yalnız giden yazı temizlenir. |
| `sohbet-modulu/seslenme.js` | “@” ile açılan kişi ve takım listesi. |
| `sohbet-modulu/arama.js` ve `arama.css` | Mesajlarda arama. Yalnız kişi arama kutusuna girince indirilir. |
| `sohbet-modulu/sohbet-modulu.css` | Telefon ekranına göre temel stil. |
| `sohbet-modulu/masaustu.js` ve `masaustu.css` | Geniş ekran katmanı. Yalnız geniş ekranda indirilir. |
| `sohbet-modulu/urun-secimi.js` ve `urun-secimi.css` | “/” ile açılan ürün listesi. Raven sayfası da aynı kodu kullanır. |
| `deneme/` | Yerel deneme sayfası ve CRM backend'inin yerini tutan yerel vekil. |
| `testler/modul-denetimi.mjs` | Tarayıcı testi. Çalışan bir sohbet sitesi ister. |
| `testler/yetki-denetimi.mjs` | Yetki değişince ekranın ne yaptığını dener. Sohbet sitesi istemez. |
| `testler/panel-sohbet-denetimi.mjs` | Dosya, seslenme, arama, düzenleme, silme ve tepkinin tarayıcı testi. Sohbet sitesi istemez. |
| `testler/panel-sohbet.test.mjs` | Aynı özelliklerin tarayıcı istemeyen kuralları. |
| `testler/sahte-sohbet.mjs` | Testin taklit paneli ve taklit sohbet sitesi. Elle bakmak için de açılır. |
| `araclar/modul-ozeti.mjs` | Modülün özetini yazar ve kopyalarını yeniler. |
| `testler/modul-ozeti.test.mjs` | Özet ve kopyalar güncel mi? |
| `testler/urun-komutu.test.mjs` | “/” komutunun kuralları. Tarayıcı istemez. |
| `testler/urun-secimi-denetimi.mjs` | Ürün listesinin modüldeki ve Raven sayfasındaki tarayıcı testi. |

## Modül şu anda ne yapıyor?

- Kişiyi panelden tek oturumla sohbete sokar.
- Kişinin üyesi olduğu kanalları ve okunmamış mesaj sayısını gösterir.
- Mesajları gösterir ve yeni mesajı 5 saniyede bir sorar.
- Mesaj gönderir.
- Kişi başka kanala geçince yarım mesajı, yanıtı ve hazır dosyaları saklar. Sayfa yenilenince bunlar silinir.
- Bir mesajı alıntılayarak yanıtlar. Alıntılanan mesaj yanıtın üstünde görünür.
- Konu dizisini açar.
- “/” ile ürün arar ve ürünü mesaja bağlantı olarak ekler. Ayrıntılar `docs/URUN-SECIMI.md` belgesindedir.
- Dosya ve resim gönderir. Gelen resmi gösterir, gelen dosyayı indirir.
- “@” ile kanaldaki kişiye ya da takıma seslenir. Size seslenen mesajda “Size seslenildi” yazar.
- Yalnız üyesi olduğunuz kanallarda mesaj arar. Bulunan mesajı kendi yerinde açar.
- Kişinin kendi mesajını düzenler ve siler. Silmeden önce onay ister.
- Mesaja tepki ekler ve kişinin kendi tepkisini kaldırır.
- Sohbet açılamazsa hata göstermez, panele gizlenmesini söyler.
- Kişi açık kanaldan çıkarılırsa kanalın mesajlarını yaklaşık 5 saniyede ekrandan kaldırır.
- Kişinin izni tümüyle kalkarsa bütün mesajları ekrandan kaldırır ve panele haber verir.
- Açık ve koyu temayı destekler. Panel temayı `tema` seçeneğiyle ya da `temaAyarla` işleviyle seçer.
- Panel renkleri ve yazı tipini kendi kimliğine bağlayabilir. Bunun için modülün yerleştiği öğeye `--cronbi-sohbet-` ile başlayan değişkenleri yazar.
- Değişken adları şunlardır: `zemin`, `zemin-ikinci`, `zemin-secili`, `metin`, `metin-ikinci`, `vurgu`, `vurgu-ustu`, `cizgi`, `hata` ve `yazi`.
- Örneğin panel `--cronbi-sohbet-zemin` değişkenine kendi yüzey rengini verir. Panel bir değişkeni yazmazsa modül kendi rengini kullanır.

## Dosyaların kuralları

- Bir dosya en çok 25 MB olabilir. Modül daha büyük dosyayı göndermeden reddeder.
- Dosyalar sırayla gider. Yazı, ilk dosyanın açıklaması olur.
- Modül her dosyayı `is_private` alanıyla özel gönderir. Bu alan olmazsa dosya herkese açık olur.
- Virüs taramasını sunucu yapar. Tarama programı yanıt vermezse sunucu dosyayı kabul etmez.
- Kişi başka kanala geçince süren yükleme durmaz. Dosya seçildiği kanala gider.
- O yükleme başarısız olursa kanalın satırında “Dosya gönderilemedi” yazar.
- Panel modülü kaldırınca süren yükleme durur. Örneğin kişi panelde başka sayfaya geçince dosya gitmez.
- Kişi kanaldan çıkarılırsa modül o kanalın yarım mesajını ve dosyalarını siler.
- Dosyanın tümü gittikten sonra bağlantı koparsa “Dosya gitmiş olabilir. Önce mesajlara bakın.” yazar.
- Virüslü ve çok büyük dosyada “Yeniden dene” düğmesi çıkmaz.
- Aynı içerikli dosya başka adla gönderilirse ekranda ilk dosyanın adı görünür. Bu, Frappe'nin davranışıdır.
- Modül dosyayı yalnız `cronbi_chat.panel.files.read` ucundan okur.
- Modül yalnız PNG, JPEG, GIF ve WebP resmini çizer. Türü sunucu dosyanın içeriğinden bulur.
- Öteki dosyalar yalnız iner. PDF, SVG ve HTML dosyası panelde açılmaz.
- 5 MB üstündeki resim kendiliğinden inmez. Kişi “Resmi göster” düğmesine basar.
- Modül resmi `data:` adresiyle çizer. İstoç ve Thoptan panelleri `blob:` adresli resme izin vermez.

## Gönderme sürerken

- Mesaj sunucuya giderken kişi kanaldan çıkabilir. Sonuç gelene kadar o kanalda “Gönder” düğmesi kapalı kalır.
- Mesaj gönderilemezse kişi bunu bulunduğu ekranda okur. Kanalın satırında da “Mesaj gönderilemedi” yazar.
- Yanıt yolda kaybolursa “Mesaj gitmiş olabilir. Önce mesajlara bakın.” yazar.
- Düzenlenen mesaj bu arada silinirse yazı kutuda kalır. Yazı yeni mesaj olarak gitmez.
- Açık konu dizisi silinirse modül üst kanala döner. Üst kanalın yarım mesajı ve yüklemesi sürer.

## Takımlar

Takım listesi `cronbi_chat.teams.of_channel` ucundan gelir. Uç yoksa liste yalnız kişileri gösterir. Modül metne düz `@devs` yazar. Takımın etiketini sunucu koyar.

Takımın `me` alanı, seslenmenin soran kişiye ulaşıp ulaşmadığını söyler. `me` yoksa modül `mine` listesine bakar.

## Eski sohbet sunucusu

Panel ile sohbet sunucusu aynı anda güncellenmez. Modül, `cronbi_chat.panel` ve `cronbi_chat.teams` uçları olmayan sunucuyla da çalışır.

- Arama, düzenleme ve dosya açma yerinde “Bu özellik henüz hazır değil.” yazar.
- Öteki işler eskisi gibi çalışır.
- Modül olmayan ucu en az 10 dakika yeniden sormaz.

## Modülde henüz olmayanlar

Raven'in ekranındaki şu faydalar modülde yoktur:

- anket,
- canlı “yazıyor” bilgisi,
- kalın yazı ve liste gibi biçimler,
- özel biçimli mesajı düzenleme,
- gönderilmiş dosyanın açıklamasını düzenleme,
- hazır listede olmayan emojiyle yeni tepki verme,
- son 40 mesajdan eskisine kaydırarak gitme. Eski mesaja arama ile gidilir.

Bu faydalar için kişi Raven'in kendi ekranını kullanır.

## Panele yerleştirme

```html
<script type="module" src="/sohbet-modul/kayit.js"></script>
```

```js
const baglanti = window.CronbiSohbet.sohbetModulunuBagla(oge, {
  sohbetAdresi: 'https://sohbet.ornek.com',
  modulAdresi: '/sohbet-modul/',
  kodAl: async () => kod, // panelin backend'inden tek kullanımlık kod
  gizle: () => {}, // sohbet açılamazsa panel sohbeti gizler
  tema: 'sistem', // 'sistem', 'acik' ya da 'koyu'
});
baglanti.kaldir();
```

`kodAl` işlevinin sonucu sohbetin kapanıp kapanmayacağını belirler:

- İzin yoksa `null` dönün. Modül mesajları hemen ekrandan kaldırır ve `gizle` işlevini çağırır.
- Panelin sunucusuna ulaşılamadıysa `fetch` hatasını yakalamayın. Modül ekranı korur ve 15 saniye sonra yeniden dener.
- Panelin sunucusu 5xx ya da 429 döndüyse hatayı `durum` alanıyla fırlatın. Örneğin `throw Object.assign(new Error(), { durum: 503 })` yazın.
- Panel ağ hatasında da `null` dönerse modül bunu “izin yok” sayar ve sohbeti kapatır.
- Bu kural açılıştan sonrası içindir. Sohbet hiç açılamazsa modül her durumda gizlenir.

Oturum belirteci yalnız bellekte durur. Belirteç adrese, çereze ve tarayıcı deposuna yazılmaz.

## Testi çalıştırmak

1. Yerel sohbet sitesini başlatın.
2. Yerel vekili başlatın: `python3 frontend/deneme/panel_vekili.py`
3. Testi çalıştırın: `node frontend/testler/modul-denetimi.mjs chromium`

Test `@playwright/test` paketini ister. Paketin yerini `PLAYWRIGHT_KOK` ortam değişkeniyle verebilirsiniz.

Sohbet sitesi istemeyen testler:

```
node --test frontend/testler/*.test.mjs
node frontend/testler/yetki-denetimi.mjs chromium
node frontend/testler/panel-sohbet-denetimi.mjs chromium
```

- `chromium` yerine `webkit` yazabilirsiniz.
- `KANIT=<klasör>` verirseniz son test ekran görüntülerini o klasöre yazar.
- `YALNIZ=arama` gibi bir değer verirseniz yalnız adı eşleşen bölüm çalışır.
- `PARCA=1/3` verirseniz bölümlerin üçte biri çalışır. Böylece testi üç süreçte koşabilirsiniz.
- Taklit paneli elle açmak için `node frontend/testler/sahte-sohbet.mjs` komutunu çalıştırın. Komut adresi yazar.

Taklit panel, İstoç panelinin güvenlik başlığını taşır. Taklit sohbet sitesi ayrı adrestedir.

## CRM frontend'inde yerelde açmak

CRM frontend'i sohbeti iki ortam değişkeniyle açar. Değişkenleri CRM çalışma kopyasının `.env.local` dosyasına yazın. Bu dosya depoya girmez.

```
VITE_SOHBET_ADRESI=http://chat.localhost:8520
VITE_SOHBET_KOD_UCU=http://127.0.0.1:8530/sohbet-yerel/kod
```

1. Yerel sohbet sitesini başlatın.
2. `frontend/deneme/panel_vekili.py` dosyasını çalıştırın. Bu dosya CRM backend'inin yerini tutar.
3. CRM frontend'inin adresini sohbet sitesindeki kaynağın izinli adreslerine ekleyin. Örneğin adres `http://127.0.0.1:5621` olur.
4. CRM frontend'ini başlatın ve “Sohbet” sayfasını açın.

Değişken yazılmazsa ekran “Sohbet şu anda kullanılamıyor.” yazar. Canlıda ikinci değişken yazılmaz, çünkü kodu CRM'in kendi backend'i verir. O uç CRM deposunda `sohbet/kod_ucu.py` dosyasındadır.
