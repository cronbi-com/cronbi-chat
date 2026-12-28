### Devir notu

Bu not 28 Aralık 2026 Pazartesi günü yenilendi. İşi devralan kişi önce bu notu okur.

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
13. Kişi ve yetki tek yerden yönetiliyor. Panele kimin gireceğini Raven'deki kanal üyeliği belirliyor.
14. CRM sitesindeki kod isteme ucu ve paneldeki sohbet ekranı yazıldı.
15. CRM göndericisi yazıldı: kancalar, gönderim kutusu, arka plan gönderimi ve elle yeniden gönderme. Kod CRM'in ana dalındadır.
16. İzni kalkan kişinin ekranı yaklaşık 5 saniyede kapanıyor.
17. Sitenin kök adresi ve giriş ekranı Raven'e gidiyor.
18. Sohbet yöneticisi “System Manager” rolü olmadan kaynakları düzenliyor ve yeni kişi ekliyor. İmza anahtarını göremiyor.
19. Panelden açılan oturum yalnız sohbet işlevlerini çağırıyor. `cmd` ve `method` alanlarıyla başka işlev çağırma yolu kapandı.
20. Bilinen panellerin kaynaklarını tek komut kuruyor. Komut anahtarı rastgele üretiyor ve özel bir dosyaya yazıyor.
21. Web siteleri için canlı destek yazıldı. Backend, kulakçık, kurulum denetimi ve sınırlar `docs/CANLI-DESTEK.md` dosyasındadır. Kod `main` dalındadır.
22. Kanalı, çalışma alanını ve özel yazışmayı yalnız sohbetin sahibi açıyor. Kişiyi kanala yalnız sohbet yöneticisi ekliyor.
23. Sohbet yöneticisi hesap kapatıyor, açıyor ve ilk parola bağlantısını veriyor. İlk parolaları tek komut hazırlıyor.
24. Canlı desteğin cumartesi saati ve 3 yıllık saklama süresi eklendi.
25. Ekip canlı destek ziyaretçisine PDF ve resim gönderiyor. Kurallar `docs/CANLI-DESTEK.md` dosyasındadır.
26. Tarayıcı bildirimleri yazıldı. Bildirim Raven Cloud hesabı istemiyor.
27. Beş çalışma alanının simgesi eklendi. Alanın ilk harfi artık görünmüyor.
28. Ana ekrandan açılan sohbet aşağı çekince yenileniyor. Yarım yazı ve açık kanal korunuyor.
29. Sunucu yüklenen her dosyada virüs taraması yapıyor. Kurallar `docs/VIRUS-TARAMASI.md` dosyasındadır.
30. Takım adıyla seslenme yazıldı. `@devs` yazınca takımın kanaldaki üyeleri bildirim alıyor. Kurallar `docs/SOHBET-YONETIMI.md` dosyasındadır. Tarayıcı denetimi `scripts/takim-denetimi.mjs` dosyasındadır. Gerçek telefon ve gerçek ekran okuyucu denenmedi.
31. Paneldeki sohbet dosya gönderiyor, kişiye sesleniyor ve arıyor. Kişi kendi mesajını düzenliyor, siliyor ve tepki veriyor.

## Kalan adımlar

1. CRM deposundaki `feat/sohbet-tamamlama` dalının birleştirilmesi. Dal yereldedir ve gönderilmedi.
2. `chat.cronbi.com` sitesinin Press'te kurulması. Adımlar `docs/YAYIN-NOTU.md` dosyasının “Kurulum sabahı” bölümündedir.
3. Yeni sohbet modülünün CRM deposuna kopyalanması. Komut `frontend/README.md` dosyasındadır.
4. Gerçek API anahtarıyla deneme, özetin ekranı ve yanıt taslağı.
5. Yayın notu yazıldı. Not Frappe Press üzerinde denenmedi.

## Dal ve commit

- Depo <https://github.com/cronbi-com/cronbi-chat> adresindedir. Ana dal `main` dalıdır.
- Son commit'i `git log -1` komutu gösterir. Süren iş `feat/sohbet-yonetimi` dalındadır. Bu dal `feat/birlesik` dalının üstüne kuruludur.
- CRM tarafının kodu ayrı depodadır. Kalan düzeltmeler `feat/sohbet-tamamlama` dalındadır.

## Test sonucu

| Denetim | Sonuç |
|---|---|
| Birim testleri | 47 testin 47'si geçti. |
| Site testleri | 280 testin 279'u geçti. Kalan 1 test canlı destek kurulumunun testidir. Testin düzeltmesi `d290e9b` commit'indedir. |
| Yetki değişikliği, izole Chromium ve WebKit | Her tarayıcıda 14 adımın 14'ü geçti. |
| Üç grup, iki panel ve sohbet sitesi, baştan sona | 22 adımın 22'si geçti. |
| Talep olayları, gerçek kuyruk ve HTTP | Olaylar doğru kanala gitti. Sohbet sitesi kapalıyken talepler kaydedildi. |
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
| Sohbet sitesinin kendi ekranı, izole Chromium ve WebKit | Her tarayıcıda 25 adımın 25'i geçti. Kök adres, giriş, kanal açma ve mesaj yazma denendi. Genişlikler 320, 390, 844, 768 ve 1280 pikseldir. 360 ve 375 pikselde ayrıca 10 adımın 10'u geçti. |
| Sohbet yöneticisinin işleri, izole Chromium ve WebKit | Her tarayıcıda 9 adımın 9'u geçti. |
| Tek oturum, izole Chromium ve WebKit | 9 adımın 9'u geçti. Sayfa başka adresteydi. |
| Canlı destek dahil bütün uygulama, 24 Aralık 2026 Perşembe günü | 517 testin 517'si geçti. |
| Bütün uygulama, 25 Aralık 2026 Cuma günü | 727 testin 727'si geçti. |
| Tarayıcı bildirimi, izole Chromium ve WebKit | Her tarayıcıda 13 adımın 13'ü geçti. Google Chrome ile gerçek bildirimde 6 adımın 6'sı geçti. Sayfa kapalıyken de bildirim geldi. |
| Aşağı çekince yenileme, izole Chromium ve WebKit | Her tarayıcıda 33 adımın 33'ü geçti. iPhone simülatöründe ana ekrandan da çalıştı. |
| Virüs taraması, gerçek ClamAV, izole Chromium ve WebKit | Her tarayıcıda 17 adımın 17'si geçti. 24,9 MB'lık dosya yaklaşık 1,5 saniyede tarandı ve yüklendi. |
| Çalışma alanı simgeleri | İzole Chromium ve WebKit ile bakıldı. Genişlikler 320 ve 1280 pikseldi. Açık ve koyu temada beş simge de göründü. |
| Canlı destek, gerçek HTTP | 36 denetimin 36'sı geçti. Aynı anda gelen istekler de denendi. |
| Canlı destek, izole Chromium ve WebKit | Chromium'da 208, WebKit'te 207 adımın hepsi geçti. Sayfa sıkı CSP ile yayınlandı. |
| Canlı destekte dosya, iPhone simülatörü, iOS 26.5 Safari | Resim göründü. PDF kendi adıyla indi. Gerçek telefonda denenmedi. |
| Bütün uygulama, 28 Aralık 2026 Pazartesi günü | 835 testin 835'i geçti. |
| Paneldeki yeni özellikler, gerçek yerel sunucu | Chromium'da ve WebKit'te 19 adımın 19'u geçti. Takım adı `@devs` de denendi. |
| Paneldeki yeni özellikler, taklit sunucu | Chromium'da ve WebKit'te 412 adımın 412'si geçti. |
| Modülün eski denetimi, gerçek yerel sunucu | Chromium'da ve WebKit'te 82 adımın 82'si geçti. |
| Panel uçlarını bilerek bozma | 16 bozmanın 15'ini testler yakaladı. Kalan bozmada ikinci denetim işi yine durdurdu. |

Test komutu `deploy/local/README.md` dosyasındadır.

## Denenmeyenler

- Gerçek Chrome, Safari ve gerçek telefon ile denenmedi. WebKit sonucu Safari sonucu değildir.
- Sohbet modülü 360 ve 375 piksel genişlikte denenmedi. Sohbet sitesinin kendi ekranı bu genişliklerde denendi.
- Canlı CRM sitesinden gönderim denenmedi. Yerel CRM sitesinden gönderim denendi.
- TradeHub'ın kendi frontend'iyle süre ölçülmedi. Ölçümde iStoc kaynağına bağlı CRM paneli kullanıldı.
- Frappe Press üzerinde kurulum denenmedi.
- Raven'in kendi testleri çalıştırılmadı.
- Biçim denetimi (ruff) yalnız değişen klasörlerde çalıştırıldı. Sorun kalmadı.
- Son inceleme 25 Aralık 2026 Cuma günü yapıldı. Bulunan kusurlar düzeltildi ve testleri yazıldı.
- Bildirim gerçek iPhone, Android ve Windows üzerinde denenmedi. Google Chrome ile gerçek bildirim alındı.
- iPhone simülatörü bildirim iznini verdi, ama bildirim kaydını kabul etmedi. Bu yüzden iPhone bildirimi gerçek telefonda denenmelidir.
- Aşağı çekince yenileme gerçek telefonda denenmedi.
- Virüs taraması canlı sunucuda denenmedi. Canlı site bu sürümü henüz çalıştırmıyor.
- Paneldeki yeni özellikler gerçek telefonda ve ekran okuyucuyla denenmedi. Gerçek virüs taramasıyla da denenmedi.
- CI yoktur. Bütün sonuçlar yerel sonuçtur.

## Açık kalan inceleme bulguları

- Bir kişi aynı adlı iki dosyayı aynı anda yüklerse Frappe dosyaları karıştırabilir. Biri hata verir ya da bozuk kaydedilir. Kusur Frappe'nin kendi yükleme kodundadır.
- Aynı içerikli dosya başka adla yeniden gönderilirse ekranda ilk dosyanın adı çıkar. Frappe aynı içeriği iki kez saklamaz.
- “/” ile ürün seçimi bu değişiklikten sonra denenmedi. Yerelde ürün sitesi yoktu. Ürün seçimi dosyaları değişmedi.
- Kişi eski adresiyle şifre isteyince e-posta yeni adresine gider. Eski adresle giriş yine çalışmaz. Ayrıntı `docs/SIFRE-EPOSTASI.md` dosyasındadır.
- Paneldeki sohbet doğrudan mesajları göstermez. Arama da doğrudan mesajlara bakmaz.
- Aşağı çekme hareketinin düğmesi yoktur. Parmağını sürükleyemeyen kişi sayfayı kapatıp yeniden açmalıdır.
- Konu dizisine yazılan yanıt kanal üyelerine bildirim göndermeyebilir. Ekranda denenmedi.
- Bilinmeyen kaynak ile bilinen kaynağın yanıt süresi farklıdır.
- Hız sınırı IP adresi başınadır.
- Kanal kurulumu yalnız eksik kaydı ekler. Var olan kanalın türünü değiştirmez.
- Olay ve denetim kayıtları için saklama süresi yoktur. Canlı destek kayıtlarının süresi 3 yıldır.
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
- Raven'in kendi telefon uygulaması bildirim için Raven Cloud ister. Tarayıcı bildirimi istemez.
- Deponun eski adı `raven` idi. O adla `bench get-app` komutu Raven'in üstüne yazmayı soruyordu. Ad `cronbi-chat` oldu ve komut artık Raven'e dokunmuyor.
- Web sunucusu özel dosyayı başka adresteki bir sayfaya okutmaz. Panel bu yüzden dosyayı `cronbi_chat.panel.files.read` ucundan alır.
- Raven'in kendi araması üye olunmayan açık kanalları da gösterir. Panel bu yüzden `cronbi_chat.panel.messages.search` ucunu kullanır.
- Başka adresten gelen canlı bağlantı (socket) sunucu ayarına bağlıdır. Paneldeki sohbet yeni mesajı kısa aralıkla soracak.

## Sıradaki tek adım

CRM deposundaki `feat/sohbet-tamamlama` dalını birleştirin ve yerel sitede `bench migrate` çalıştırın.
