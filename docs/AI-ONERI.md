# AI önerisi: sohbette ve CRM'de AI ne yapacak?

Bu belge bir öneridir. Kod henüz yazılmadı.

AI sağlayıcısı kararı 23 Aralık 2026 Çarşamba günü verildi.

## “AI first, alan seviyesine kadar” burada ne demek?

AI yalnız sohbet yanıtı yazmaz. AI, CRM kaydının tek tek alanlarını da doldurmayı önerir. Örneğin müşterinin mesajından telefon numarasını bulur ve “Telefon” alanına yazmayı önerir.

AI hiçbir kaydı kendi başına değiştirmez. Her değişikliği bir insan onaylar.

## Beş özellik

| No | Özellik | Kim kullanır? | İnsan ne yapar? |
|---|---|---|---|
| 1 | Talep özeti | Destek ekibi | Özeti okur. Özet yanlışsa “Yanlış” düğmesine basar. |
| 2 | Yanıt taslağı | Destek ekibi | Taslağı düzeltir ve “Gönder” düğmesine basar. |
| 3 | Alan doldurma | Satış ve destek ekibi | Önceki ve sonraki değeri görür. İstediği alanı onaylar. |
| 4 | Kanal özeti | Herkes | Kaçırdığı mesajların özetini okur. |
| 5 | Doğal dille arama | Herkes | Soruyu yazar. Yanıtı kaynaklarıyla birlikte görür. |

Birinci özelliğin backend'i yazıldı. Ekranı ve ikinci özellik sıradadır. Öteki üçü sonraki adımdır.

## Her AI ekranında görünecekler

Bu liste sizin AI-first arayüz kararlarınızdan gelir.

1. Kapsam görünür. Ekran hangi şirket, hangi proje ve hangi talep üzerinde çalıştığını yazar.
2. Mod görünür. Ekran “Ara”, “Sor”, “Taslak hazırla” ya da “İşlem yap” modunu yazar.
3. Kaynak görünür. Özetin altında hangi mesajlardan üretildiği ve mesajların saati yazar.
4. Gerçek adımlar görünür. Ekran yalnız gerçekten çalışan adımı gösterir. Uydurma ilerleme çubuğu yoktur.
5. Önce ve sonra görünür. Alan değişikliğinde eski değer ve yeni değer yan yana durur.
6. Karar insanındır. Gönderme, kaydetme ve kapatma işini insan onaylar.
7. Güven yüzdesi yoktur. Ekran süslü bir yüzde göstermez.

## Örnek ile gerçek AI nasıl ayrılır?

- API anahtarı yoksa ekran “Örnek çıktı” etiketi taşır. Bu çıktı gerçek AI çıktısı değildir.
- Örnek çıktı kural tabanlıdır. Örneğin talebin ilk ve son mesajını alt alta yazar.
- Anahtar gelince etiket “AI çıktısı” olur ve modelin adı yazılır.

## Sağlayıcı kararı

- Tek bir sağlayıcı seçilmez. Anthropic, OpenAI ve Gemini eklenebilir.
- Her sağlayıcı için birden çok API anahtarı girilebilir.
- Anahtarları yalnız süper yönetici girer.
- Hangi sağlayıcının öncelikli olacağı seçilebilir.
- Bir anahtarın sınırı dolunca sistem sıradaki anahtara kendiliğinden geçer.
- Frappe'nin kendi AI özelliği merkeze alınır.

## Teknik tasarım

- Sağlayıcı katmanını başka bir kol yazıyor. Katmanın yeri `sales_partner_core/yapay_zeka/` paketidir.
- `cronbi_chat` ayrı bir sağlayıcı katmanı yazmaz. `cronbi_chat` o katmanın arayüzünü kullanır.
- Bir özellik model adı istemez. Özellik bir kalite düzeyi ister. Örneğin “hızlı” ya da “dikkatli”.
- Yanıt üç bilgi taşır: sağlayıcının adı, modelin adı ve çıktının canlı olup olmadığı.
- Katman hazır olana kadar `cronbi_chat` içinde yalnız arayüz ve “örnek” uyarlayıcı durur. Bu uyarlayıcı AI çağırmaz.
- API anahtarı depoya, günlüğe ve rapora yazılmaz.
- AI yalnız o kişinin görebildiği mesajları ve kayıtları okur. Yetki denetimi sunucuda yapılır.
- Bir şirketin verisi başka şirketin isteğine girmez.

## Sağlayıcı paketi nasıl paylaşılacak?

Karar 23 Aralık 2026 Çarşamba günü verildi:

- Sağlayıcı çekirdeği saf Python olacak ve Frappe'ye bağlı olmayacak. Yeri `sales_partner_core/yapay_zeka/cekirdek/` klasörüdür.
- `cronbi_chat` bu klasörün bir kopyasını taşıyacak. Bir betik kopyanın değişmediğini özet listesiyle denetleyecek.
- Her site kendi anahtar havuzunu tutacak. Sohbet sitesi AI isteğini CRM sitesine göndermeyecek.
- Sohbet sitesinde saklama katmanını ben yazacağım: sağlayıcı ve anahtar kayıtları, şifreli anahtar alanı ve kullanım kaydı.
- Anahtarı sohbet sitesinin süper yöneticisi girecek. Anahtar hiçbir uçtan geri dönmeyecek.

## Ortak AI çekirdeği bu depoda

- Çekirdeğin kopyası `cronbi_chat/ai/cekirdek/` klasöründedir. Kaynağı CRM deposudur, commit `af097a6`.
- Kopyadaki dosyalar düzenlenmez. `python -m cronbi_chat.ai.cekirdek.kopya denetle` komutu kopyanın değişmediğini denetler.
- Çekirdek saf Python'dur ve Frappe'ye bağlı değildir. Çekirdeğin kendi 264 testi Frappe 16 ortamında geçti.
- Saklama katmanı `cronbi_chat/ai/depo.py` dosyasındadır.
- Sağlayıcılar Frappe'nin kendi `Flow Provider` kayıtlarıdır. O ekranda girilen anahtar sağlayıcının ilk anahtarıdır.
- Frappe'nin `Flow Model` kaydı kendi anahtarını taşıyabilir. Bu anahtarlar ikinci sırada gelir.
- Frappe ekranındaki anahtar kopyalanmaz. Değeri çağrı anında o ekrandaki kayıttan okunur.
- Aynı anahtar iki yere yazıldıysa havuz o anahtarı bir kez sayar.
- Bir anahtar yenilenince eski anahtarın durumu geçersiz olur. Yeni anahtar temiz başlar.
- Modelin adresi sağlayıcının adresinden farklıysa o modelin anahtarı havuza girmez.
- Frappe ayarında seçilen küçük model `hizli` kalite düzeyinin modelidir.
- Ek anahtarlar “Cronbi Chat AI Key” kaydına girilir. Böylece bir sağlayıcının birden çok anahtarı olur.
- Bir anahtarın sınırı dolunca havuz sıradaki anahtara kendiliğinden geçer. Geçiş “Cronbi Chat AI Transition” kaydına yazılır.
- Her çağrı “Cronbi Chat AI Usage” kaydına yazılır. Kayıtta istek ve yanıt metni yoktur, anahtar da yoktur.
- Kullanım kaydı önbellekten okunan ve önbelleğe yazılan girdi sayısını da tutar.
- Site ve kişi başına günlük sınır “Cronbi Chat AI Settings” kaydından verilir.
- Hiçbir anahtar yanıt veremezse özellik “Örnek çıktı” etiketli kural tabanlı çıktıyı gösterir.
- Her cevap `uretim` alanını taşır. Değeri `kural` ya da `model` olur. CRM de aynı iki değeri kullanır.
- Model yazamadıysa cevap `uretim_nedeni` alanında nedeni söyler. Örneğin neden `anahtar-yok` ya da `sinir-doldu` olur.
- AI testleri `cronbi_chat/ai/testing.py` dosyasındaki temel sınıfı kullanır. Bu sınıf testte gerçek sağlayıcıya giden her isteği reddeder.
- Temel sınıf çekirdeğin ağ kilidini kurar. Kilit kuruluyken hiçbir test gerçek sağlayıcıya bağlantı açamaz.
- Her AI test dosyası kilidi yüklenirken kendisi de kurar. Bu kuralı `cronbi_chat/ai/test_network_lock.py` denetler.

Bu parça yalnız sahte sağlayıcıyla denendi. Gerçek bir API anahtarıyla denenmedi.

Çekirdek büyük belgeyi bölüp anahtarlara dağıtabilir. Sohbet tarafı bu yeteneği henüz kullanmıyor. Bunun için gereken saklama arayüzü yazılmadı.

## Yazılan parçalar

- Arayüz `cronbi_chat/ai/interface.py` dosyasındadır. Özellik `hizli`, `dengeli` ya da `guclu` kalite düzeyini ister.
- “Örnek” uyarlayıcı aynı dosyadadır. Bu uyarlayıcı AI çağırmaz ve çıktısı her zaman “Örnek çıktı” etiketi taşır.
- Havuz bağlantısı `cronbi_chat/ai/pool.py` dosyasındadır.
- Talep özeti `cronbi_chat/ai/ticket_summary.py` dosyasındadır. Özet kapsamı, modu, kaynak mesajları ve etiketi birlikte döndürür.
- Özet hiçbir mesaj yazmaz ve hiçbir kaydı değiştirmez. Kanalın üyesi olmayan kişi özeti alamaz.
- Özetin ekranı henüz yok.

## Bilmeniz gereken sınır

Raven'in hazır AI botları yalnız OpenAI ve OpenAI uyumlu adreslerle çalışır. Claude desteği yoktur. Bu yüzden bu beş özellik Raven'in botlarını kullanmaz. Özellikler `cronbi_chat` katmanında çalışır.
