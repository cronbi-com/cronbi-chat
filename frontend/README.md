# Gömülebilir sohbet modülü

Bu klasör, bir panelin içine yerleşen sohbet ekranını taşır. Ekran Raven'in HTTP uçlarıyla konuşur.

Raven'in kendi ekranı ana sohbet deneyimidir ve sohbet sitesinde çalışır. Bu modül o ekranın yerine geçmez. Modül, panelden çıkmadan sohbete bakmak ve yazmak içindir.

Bu klasörde Raven'in frontend kodundan kopya yoktur.

## Dosyalar

| Dosya | İşi |
|---|---|
| `sohbet-modulu/kayit.js` | Panelin yüklediği giriş dosyası. Modülü `window.CronbiSohbet` adına yazar. |
| `sohbet-modulu/sohbet-modulu.js` | Modülün kendisi. Bağımlılığı yoktur. |
| `sohbet-modulu/sohbet-modulu.css` | Telefon ekranına göre temel stil. |
| `sohbet-modulu/masaustu.js` ve `masaustu.css` | Geniş ekran katmanı. Yalnız geniş ekranda indirilir. |
| `sohbet-modulu/urun-secimi.js` ve `urun-secimi.css` | “/” ile açılan ürün listesi. Raven sayfası da aynı kodu kullanır. |
| `deneme/` | Yerel deneme sayfası ve CRM backend'inin yerini tutan yerel vekil. |
| `testler/modul-denetimi.mjs` | Tarayıcı testi. Çalışan bir sohbet sitesi ister. |
| `testler/yetki-denetimi.mjs` | Yetki değişince ekranın ne yaptığını dener. Sohbet sitesi istemez. |
| `araclar/modul-ozeti.mjs` | Modülün özetini yazar ve kopyalarını yeniler. |
| `testler/modul-ozeti.test.mjs` | Özet ve kopyalar güncel mi? |
| `testler/urun-komutu.test.mjs` | “/” komutunun kuralları. Tarayıcı istemez. |
| `testler/urun-secimi-denetimi.mjs` | Ürün listesinin modüldeki ve Raven sayfasındaki tarayıcı testi. |

## Modül şu anda ne yapıyor?

- Kişiyi panelden tek oturumla sohbete sokar.
- Kişinin üyesi olduğu kanalları ve okunmamış mesaj sayısını gösterir.
- Mesajları gösterir ve yeni mesajı 5 saniyede bir sorar.
- Mesaj gönderir.
- Bir mesajı alıntılayarak yanıtlar. Alıntılanan mesaj yanıtın üstünde görünür.
- Konu dizisini açar.
- “/” ile ürün arar ve ürünü mesaja bağlantı olarak ekler. Ayrıntılar `docs/URUN-SECIMI.md` belgesindedir.
- Sohbet açılamazsa hata göstermez, panele gizlenmesini söyler.
- Kişi açık kanaldan çıkarılırsa kanalın mesajlarını yaklaşık 5 saniyede ekrandan kaldırır.
- Kişinin izni tümüyle kalkarsa bütün mesajları ekrandan kaldırır ve panele haber verir.
- Açık ve koyu temayı destekler. Panel temayı `tema` seçeneğiyle ya da `temaAyarla` işleviyle seçer.
- Panel renkleri ve yazı tipini kendi kimliğine bağlayabilir. Bunun için modülün yerleştiği öğeye `--cronbi-sohbet-` ile başlayan değişkenleri yazar.
- Değişken adları şunlardır: `zemin`, `zemin-ikinci`, `zemin-secili`, `metin`, `metin-ikinci`, `vurgu`, `vurgu-ustu`, `cizgi`, `hata` ve `yazi`.
- Örneğin panel `--cronbi-sohbet-zemin` değişkenine kendi yüzey rengini verir. Panel bir değişkeni yazmazsa modül kendi rengini kullanır.

## Modülde henüz olmayanlar

Raven'in ekranındaki şu faydalar modülde yoktur: tepkiler, dosya ve resim gönderme, bahsetme, mesaj düzenleme ve silme, arama, anket, canlı “yazıyor” bilgisi.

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

Oturum belirteci yalnız bellekte durur. Belirteç adrese, çereze ve tarayıcı deposuna yazılmaz.

## Testi çalıştırmak

1. Yerel sohbet sitesini başlatın.
2. Yerel vekili başlatın: `python3 frontend/deneme/panel_vekili.py`
3. Testi çalıştırın: `node frontend/testler/modul-denetimi.mjs chromium`

Test `@playwright/test` paketini ister. Paketin yerini `PLAYWRIGHT_KOK` ortam değişkeniyle verebilirsiniz.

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
