# Tek oturum

Bu belge tek oturumun nasıl çalıştığını anlatır.

Proje sahibi 23 Aralık 2026 Çarşamba günü “İmzalı belirteç” yöntemini seçti. Keycloak kullanılmaz.

## İstek

Bir kişi panele giriş yapınca sohbete de giriş yapmış olmalı. Kişi ikinci kez parola yazmamalı.

Birden çok adres vardır: CRM panellerinin adresleri ve sohbet sitesinin adresi. Örneğin `panel.a-sirketi.example` ve `sohbet.example`.

Tarayıcı bir çerezi yalnız kendi alan adına gönderir. Bu adreslerin alan adları farklıdır. Bu yüzden ortak çerez kullanılamaz.

## Terimler

- Belirteç, kısa süre geçerli bir giriş anahtarıdır. İngilizcesi “token” sözüdür.
- Kod, bir kez kullanılan ve 60 saniye geçerli bir belirteçtir.
- Kaynak, sohbet sitesindeki CRM sitesi kaydıdır.

## Akış

1. Kişi panele giriş yapar.
2. Panelin backend'i sohbet sitesine imzalı bir istek gönderir. İstek kişinin e-posta adresini ve panelin adresini taşır.
3. Sohbet sitesi imzayı, kişiyi ve panelin adresini denetler.
4. Sohbet sitesi panelin backend'ine bir kod verir. Kod 60 saniye geçerlidir.
5. Panelin backend'i kodu tarayıcıya bir yanıtın gövdesinde verir.
6. Tarayıcı kodu sohbet sitesine gönderir. Sohbet sitesi kodu bir kez kabul eder.
7. Sohbet sitesi tarayıcıya 1 saat geçerli bir oturum belirteci verir.
8. Paneldeki sohbet ekranı bu belirteçle çalışır.

## Kişi nasıl eşleşir?

Kişi e-posta adresiyle eşleşir. Ayrı bir kimlik numarası yoktur.

- Bütün sitelerde aynı e-posta aynı kişidir. Büyük ve küçük harf fark etmez.
- Bir kişi iki sitede farklı e-posta kullanıyorsa sohbette iki ayrı kişi olur. Tek istisna kişi listesindeki eski adrestir.
- Panel eski adresi gönderebilir. Kişi listesinde bu adres `former_email` alanında yazıyorsa kişi yeni adresli hesabına girer.
- Eski adresin sohbette kendi hesabı varsa bu eşleme çalışmaz. Eski adres listede başka bir kişiye yazıldıysa da çalışmaz.
- Panelde e-posta değişirse ve sohbet yeni adresi bilmiyorsa kişinin sohbet girişi durur. Yönetici adresi sohbet sitesinde de değiştirmelidir.

## Panele kim girebilir?

Kişi ve yetki tek yerden yönetilir. O yer Raven'deki kanal üyeliğidir.

Her kaynak kaydında bir “Giriş kanalları” tablosu vardır. İngilizce adı “Sign-On Channels” adıdır. Bu tablodaki kanallara giriş kanalı denir.

- Giriş kanalına üye olan kişi o panelden sohbete girer.
- Kanaldan çıkarılan kişi artık o panelden giremez.
- Giriş kanalı “Private” türünde olmalıdır.
- Bir kanal normalde yalnız bir kaynağın giriş kanalı olur.
- Sistem yöneticisi bir kanalı iki panele birden açabilir. Bunun için satırdaki “Başka panelle ortak” kutusunu işaretler. Sohbet yöneticisi bu kutuyu değiştiremez.
- Giriş kanalına kişiyi yalnız sohbet yöneticisi ekler. Yönetici bunu sohbet sitesinde yapar.
- Panelden açılan oturum giriş kanalına kişi ekleyemez.
- Kanal bir kaynağa bağlanınca ekran o anda kimlerin girebildiğini yazar. Yönetici bu adları okumalıdır.

Örneğin bir saha çalışanı işe başladı. Yönetici Raven'de iki adım yapar:

1. Yönetici kişiyi çalışma alanına ekler.
2. Yönetici kişiyi saha kanalına ekler.

Kişi saha panelinden sohbete girer. Başka bir ayar gerekmez.

### Değişiklik ne kadar sürede etkin olur?

Süreler 24 Aralık 2026 Perşembe günü yerel ortamda ölçüldü.

| Değişiklik | Paneldeki sohbet | Sohbet sitesinin kendi ekranı |
|---|---|---|
| Kişi yeni kanala eklendi. | En çok 15 saniye | 0,1 saniye |
| Kişi kapalı duran bir kanaldan çıkarıldı. | En çok 15 saniye | 0,1 saniye |
| Kişi açık duran kanaldan çıkarıldı. | Yaklaşık 5 saniye | 0,1 saniye |
| Kişi son kanalından çıkarıldı. | Yaklaşık 5 saniye | 0,1 saniye |
| Kapalı sohbetin kişisi yeniden eklendi. | Yaklaşık 1 dakika | Ölçülmedi |

Bu süreler ekranın süresidir. Sunucu izni her istekte denetler. Çıkarılan kişi ekran değişmeden önce de yeni mesaj alamaz.

Tarayıcı sekmesi arkadaysa ekran yenilenmez. Kişi sekmeye dönünce ekran yenilenir.

## Hesabı olmayan kişi

Sohbet sitesi kendiliğinden hesap açmaz. Sohbet sitesinde hesabı olmayan kişi kod alamaz.

Bu durumda panel sohbeti gizler ve hata ekranı göstermez.

Hesabın kendiliğinden açılıp açılmayacağı ayrı bir karardır. Karar proje sahibindedir.

## Güvenlik kuralları

| Kural | Nasıl sağlanır? |
|---|---|
| Kod kısa ömürlüdür. | Kod 60 saniye geçerlidir. |
| Kod tek kullanımlıktır. | Sohbet sitesi kullanılan kodu “kullanıldı” olarak işaretler. |
| Başarısız deneme kodu bitirir. | Yanlış adresten ya da geç gelen deneme kodu geçersiz yapar. |
| Kod kişiye, kaynağa ve panel adresine bağlıdır. | Tarayıcı kodu başka adresteki sayfadan kullanamaz. |
| Bir site başka sitenin kişisi adına giriş yapamaz. | Her kaynağın kendi giriş kanalları vardır. Bu kanallara üye olmayan kişi kod alamaz. |
| Devre dışı kişi giriş yapamaz. | Sohbet sitesi kişiyi kod verirken ve kod kullanılırken denetler. |
| Oturum her istekte yeniden denetlenir. | Kişi giriş kanalından çıkarsa, devre dışı kalırsa ya da kaynak kapanırsa oturum o anda biter. |
| Oturum belirteci yalnız sohbete erişir. | Belirteç sohbet uçları ve sohbet dosyaları dışındaki her adresten 403 yanıtı alır. |
| Belirteç daha uzun ömürlü bir belirtece çevrilemez. | Frappe'nin giriş uçları bu belirtece kapalıdır. |
| Site yöneticisi bu yolla giriş yapamaz. | `Administrator` hesabı ve “System Manager” rolündeki kişi kod alamaz. |
| Aynı istek iki kez kullanılamaz. | Her isteğin tekil kimliği kaydedilir. İkinci istek reddedilir. |
| Her sitenin imza anahtarı ayrıdır. | Sohbet sitesi aynı anahtarı ikinci bir kaynağa yazdırmaz. |
| Anahtar kesintisiz değiştirilebilir. | Eski anahtar 1 saat daha geçerli kalır. Süre en çok 7 gün olabilir. |
| Süresi biten eski anahtar geri gelmez. | Sohbet sitesi süresi biten anahtarı siler. |
| Saat kayması payı vardır. | İsteğin zamanı en çok 300 saniye farklı olabilir. |
| Hız sınırı vardır. | Bir IP adresi dakikada en çok 120 kod isteği ve 60 kod kullanma isteği gönderir. |
| Kişi başına sınır vardır. | Bir kişi bir siteden 10 dakikada en çok 60 kod alır. Site bu sayıyı `cronbi_chat_sso_codes_per_person` ayarıyla değiştirebilir. |
| Kod adres çubuğunda kalmaz. | Kod yalnız istek ve yanıt gövdesinde taşınır. Adreste gelen kod reddedilir. |
| Kod ve belirteç kayıtlarda düz yazı olarak durmaz. | Denetim kaydı kodun ve belirtecin yalnız özetini saklar. |
| Panel sohbet sitesini kişinin çereziyle çağıramaz. | Sohbet sitesi çerez taşıyan başka adres isteğine izin vermez. |

## Denetim kaydı

Kayıt türünün adı “Cronbi Chat SSO Code” adıdır.

- İmzası doğru olan her kod isteği kayda yazılır.
- Her ret, nedeniyle birlikte yazılır. Örneğin “not-allowed” ya da “disabled”.
- Başarısız her kod kullanma denemesi, nedeniyle ve IP adresiyle yazılır.
- İmzası yanlış olan istek veritabanına yazılmaz. Böyle istek yalnız dosya günlüğüne yazılır. Neden: herkes böyle istek gönderebilir ve veritabanını doldurabilir.
- Var olmayan bir kodla yapılan deneme hiçbir yere yazılmaz.

## Bilmeniz gereken sınırlar

- Sohbet sitesi her panelin “bu kişi giriş yaptı” sözüne güvenir. Bir panelin sunucusu ele geçerse saldırgan o panelin giriş kanallarındaki kişiler adına sohbete girebilir.
- Panel sayfasına zararlı kod sızarsa sonuç aynıdır. O kod, o anda giriş yapmış kişinin sohbetini okuyabilir.
- Sohbet yöneticisi bütün kanallara üyedir. Bu yüzden her panelin sunucusu yönetici adına da sohbete girebilir. O oturum giriş kanalına kişi ekleyemez.
- Panel adresi kuralı yalnız tarayıcıyı durdurur. Kodu ele geçiren bir program adresi taklit edebilir. Bu yüzden kod 60 saniye geçerlidir ve tek kullanımlıktır.
- Oturum belirtecini Frappe'nin hazır kaydı saklar. Frappe bu belirteci veritabanında düz yazı olarak saklar.
- Oturum belirteci tarayıcının belleğinde durmalıdır. Panel belirteci kalıcı depoya yazmamalıdır.
- Hız sınırı IP adresi başınadır. Aynı çıkış adresini paylaşan siteler sınırı da paylaşır.
- Denetim kayıtları için saklama süresi yoktur. Süreli silme zamanlanmış iş ister. Bu karar proje sahibindedir.
- İmza, isteğin amacını kapsamaz. Amaç gövdededir. Bugün bunun bir açığı yoktur, çünkü iki isteğin gövdesi birbirine benzemez.

## Anahtar değiştirme adımları

Bu işi sistem yöneticisi yapar. Sohbet yöneticisi anahtar alanını görmez. Kayıtlı anahtarı ekrandan kimse okuyamaz.

1. Yönetici sohbet sitesinde kaynak kaydını açar.
2. Yönetici yeni anahtarı “İmza anahtarı” alanına yazar ve kaydı kaydeder.
3. Sohbet sitesi eski anahtarı kendiliğinden 1 saat daha geçerli tutar.
4. CRM sitesinin yöneticisi bu 1 saat içinde yeni anahtarı CRM sitesine yazar.
5. Süre bitince eski anahtar geçersiz olur. Sohbet sitesi eski anahtarı sonraki kayıtta siler.

Yönetici süreyi “Önceki anahtarın son geçerlilik zamanı” alanından uzatabilir. Süre en çok 7 gün olabilir.

## Sohbet sitesinin kendi adresi

Bu adreste Raven doğrudan çalışır. Kök adres ve giriş ekranı kişiyi Raven'e götürür. Bu adreste giriş yapan kişi Raven'e de giriş yapmış olur.

## Yazılan ve yazılmayan parçalar

- Sohbet sitesindeki iki uç yazıldı: kod verme ve kodu kullanma.
- Belirteci sohbetle sınırlayan koruma yazıldı.
- Panellerin başka adresten istek göndermesine izin veren parça yazıldı. İzinli adres kaynak kaydındaki listeden gelir.
- CRM sitesindeki kod isteme ucu yazıldı.
- Paneldeki sohbet ekranı yazıldı.

## Bağımsız inceleme

Bağımsız bir inceleyici bu kodu 23 Aralık 2026 Çarşamba günü okudu. İnceleyici 1 yüksek, 6 orta ve 14 düşük önemde bulgu yazdı.

En önemli bulgu şuydu: oturum belirteci sitenin bütün uçlarına erişebiliyordu. Bunu yerelde denedim ve doğruladım. Sonra belirteci sohbet uçlarıyla sınırladım. Aynı denemeyi yineledim: beş deneme de 403 yanıtı aldı.

Giriş kanalı kodunu ikinci bir bağımsız inceleyici 24 Aralık 2026 Perşembe günü okudu. İnceleyici 4 önemli ve 3 küçük bulgu yazdı. Yedi bulgu da düzeltildi ve testleri yazıldı.

Bu son düzeltmeler yeniden incelenmedi.

## Yerelde denemek

`scripts/sso_check.py` betiği akışın tamamını dener. Betik kodu ve belirteci ekrana yazmaz.
