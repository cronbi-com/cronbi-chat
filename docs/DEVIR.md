### Devir notu

Bu not 23 Aralık 2026 Çarşamba günü yazıldı. İşi devralan kişi önce bu notu okur.

Yerel ortama ait ayrıntılar bu notta yoktur. O ayrıntılar depoya girmeyen özel notta durur.

## Biten adımlar

1. Yerel deneme ortamı kuruldu. Ortamda Frappe 16.68.0, Raven 3.3.0 ve bu uygulama çalışır.
2. Kanal kurulumu yazıldı. Kanallar ve üyelikler bir ayar dosyasından kurulur.
3. CRM köprüsünün sohbet tarafı yazıldı. Alıcı imzalı bildirimi doğru kanala yazar.
4. Tek oturumun sohbet tarafı yazıldı. Yöntem imzalı belirteç değişimidir.
5. AI arayüzü, örnek uyarlayıcı ve talep özetinin backend'i yazıldı.
6. Köprü ve tek oturum kodu bağımsız inceleyiciye okutuldu. Bulgular düzeltildi.
7. Kaynak kurulumu tek oturum ayarını da kuruyor. Kurulum hesabı olmayan kişiyi listeye almıyor.
8. Kanal yapısı ve kişi listesi depoya girdi. Her `bench migrate` komutu ikisini de siteye uyguluyor. Bir site kendi listesini kullanabilir.
9. Gömülebilir sohbet modülünün ilk sürümü yazıldı: kanal listesi, mesajlar, mesaj gönderme ve alıntılı yanıt.
10. Modüle açık ve koyu tema eklendi. Modül 320 × 480 piksel ekranda ölçümle denetleniyor.
11. Sohbet tarafının 48 saatlik planı `docs/PLAN-48-SAAT.md` dosyasına yazıldı.
12. Ortak AI çekirdeği kopyalandı ve Frappe 16 saklama katmanı yazıldı. Birden çok anahtar ve kendiliğinden geçiş sahte sağlayıcıyla çalışıyor.

13. Web siteleri için canlı destek yazıldı. Backend, kulakçık, kurulum denetimi ve sınırlar `docs/CANLI-DESTEK.md` dosyasındadır. İş `feat/canli-destek` dalındadır.

## Kalan adımlar

1. CRM sitesindeki gönderici: kanca, ayar kaydı ve gönderim kutusu.
2. CRM sitesindeki “kod iste” ucu.
3. Sohbet modülünün panellere yerleştirilmesi. CRM frontend'inde sohbet ekranı `feat/sohbet-ekrani` dalında commit'lendi. Dal yereldedir, gönderilmedi ve birleştirilmedi.
4. Modülde olmayan Raven faydaları: tepkiler, dosya gönderme, bahsetme, düzenleme, silme ve arama.
5. Gerçek API anahtarıyla deneme, özetin ekranı ve yanıt taslağı.
6. Yayın notu yazıldı. Not Frappe Press üzerinde denenmedi.

## Dal ve commit

- Depo <https://github.com/cronbi-com/cronbi-chat> adresindedir. Ana dal `main` dalıdır.
- Son commit'i `git log -1` komutu gösterir. Süren iş `feat/kurulum-ve-yayin-notu` dalındadır.
- CRM tarafının kodu ayrı depodadır. O kod henüz gönderilmedi.

## Test sonucu

| Denetim | Sonuç |
|---|---|
| Birim testleri | 36 testin 36'sı geçti. |
| Site testleri | 135 testin 135'i geçti. |
| Ortak AI çekirdeğinin kendi testleri | 266 testin 266'sı Frappe 16 ortamında geçti. Kopya denetimi geçti. |
| AI bozma denemesi | 20 bozmanın 20'sini testler yakaladı. |
| Gerçek `bench migrate`, sıfırdan site | Düz `bench migrate` 5 çalışma alanı, 15 kanal ve 12 kişi kurdu. Yineleme kayıt eklemedi. E-posta gitmedi, parola verilmedi. |
| Sohbet modülü, izole Chromium ve WebKit | 80 adımın 80'i geçti. Ekranlar 320 × 480, 320 × 640 ve 1280 × 800 pikseldir. Açık ve koyu tema ayrı ölçüldü. |
| CRM içindeki sohbet ekranı, izole Chromium ve WebKit | 24 adımın 24'ü geçti. Açık ve koyu tema ayrı denendi. |
| Bilerek bozma | 30 bozmanın 30'unu testler yakaladı. |
| Köprü, gerçek HTTP | 21 isteğin 21'i beklenen yanıtı verdi. |
| Tek oturum, gerçek HTTP | 19 denemenin 19'u beklenen yanıtı verdi. |
| Aynı kod, 20 eşzamanlı istek | Yalnız 1 istek kabul edildi. |
| Kanal ekranı, izole Chromium | 27 adımın 27'si geçti. Genişlikler 320, 390 ve 1280 pikseldir. |
| Kanal ekranı, izole WebKit | 27 adımın 24'ü geçti. Kalan 3 adım Raven'in kendi konsol hatasıdır. |
| Tek oturum, izole Chromium ve WebKit | 9 adımın 9'u geçti. Sayfa başka adresteydi. |
| Canlı destek dahil bütün uygulama, 24 Aralık 2026 Perşembe günü | 517 testin 517'si geçti. |
| Canlı destek, gerçek HTTP | 28 denetimin 28'i geçti. Aynı anda gelen istekler de denendi. |
| Canlı destek, izole Chromium ve WebKit | Chromium'da 147, WebKit'te 146 adımın hepsi geçti. Sayfa sıkı CSP ile yayınlandı. |

Test komutu `deploy/local/README.md` dosyasındadır.

## Denenmeyenler

- Gerçek Chrome, Safari ve gerçek telefon ile denenmedi. WebKit sonucu Safari sonucu değildir.
- 360 ve 375 piksel genişlikte denenmedi.
- Çalışan bir CRM sitesinden gönderim denenmedi.
- Frappe Press üzerinde kurulum denenmedi.
- Raven'in kendi testleri çalıştırılmadı.
- Biçim denetimi (ruff) çalıştırılmadı.
- İnceleme düzeltmeleri ikinci kez incelenmedi.
- CI yoktur. Bütün sonuçlar yerel sonuçtur.

## Açık kalan inceleme bulguları

- Konu dizisine yazılan yanıt kanal üyelerine bildirim göndermeyebilir. Ekranda denenmedi.
- Bilinmeyen kaynak ile bilinen kaynağın yanıt süresi farklıdır.
- Hız sınırı IP adresi başınadır.
- Kanal kurulumu yalnız eksik kaydı ekler. Var olan kanalın türünü değiştirmez.
- Olay ve denetim kayıtları için saklama süresi yoktur.
- Kayıt türü tanımları elle yazıldı.
- Köprü ve tek oturum uçlarını otomatik test çalıştırmaz. O uçlar elle denendi.
- İmza, isteğin amacını kapsamaz. Amaç gövdededir.

## Verilen kararlar

| Konu | Karar |
|---|---|
| Depo biçimi | Raven çatallanmaz. Bu depo ayrı bir uygulamadır. |
| Lisans | MIT |
| Tek oturum | İmzalı belirteç değişimi. Keycloak yok. |
| AI sağlayıcısı | Anthropic, OpenAI ve Gemini eklenebilir. Her sağlayıcı için birden çok anahtar olur. |
| Canlıda zamanlayıcı | Frappe'nin kendi zamanlayıcısı açık kalır. Bu uygulama yeni zamanlanmış iş eklemez. |

## Önemli teknik bulgular

- Raven'in kendi ekranı başka adresteki bir panele gömülemez. Raven'de gömme kipi yoktur.
- Raven'in gelen webhook'u imza denetlemez. Bu yüzden bu uygulama kendi imzalı alıcısını taşır.
- Raven'in hazır AI botu yalnız OpenAI ve OpenAI uyumlu adreslerle çalışır.
- Sistem hesabı (Administrator) özel kanalları göremez. Bu, Raven'in doğru davranışıdır.
- Yeni kullanıcı ilk girişte Raven'in “Profilinizi oluşturun” ekranını görür.
- Telefon bildirimi Raven Cloud aktarma hizmetini ister.
- Deponun eski adı `raven` idi. O adla `bench get-app` komutu Raven'in üstüne yazmayı soruyordu. Ad `cronbi-chat` oldu ve komut artık Raven'e dokunmuyor.
- Başka adresten gelen canlı bağlantı (socket) sunucu ayarına bağlıdır. Paneldeki sohbet yeni mesajı kısa aralıkla soracak.

## Sıradaki tek adım

CRM sitesinde kancaları, ayar kaydını ve gönderim kutusunu yazın.
