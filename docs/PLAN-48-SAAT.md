# 48 saatlik plan: sohbet tarafı

Bu plan 23 Aralık 2026 Çarşamba günü yazıldı.

Proje sahibi 48 saat içinde bütün ürün için şunu istedi: 320 piksel öncelikli, açık ve koyu temalı, hareket kurallarına uyan, AI-first bir yapı.

Bu plan yalnız sohbet tarafını kapsar: bu depo ve gömülebilir sohbet modülü. CRM ekranlarını, hakedişi ve CRM'in AI çekirdeğini başka kollar yürütür.

## Ölçüt

Her iş ekran görüntüsüyle ve ölçümle doğrulanır. Ölçüm, hesaplanmış stil değeridir. Göz kararı yeterli sayılmaz.

| Konu | Ölçüt |
|---|---|
| Ekran | Önce 320 × 480 piksel (iPhone 4). Sonra 360, 375, 390, yatay telefon, tablet ve masaüstü. |
| Yazı | En küçük okunur yazı 14 piksel. Gövde 16 piksel. Yazı tipi Outfit. |
| Dokunma hedefi | En az 44 piksel. |
| Boşluk | Yan boşluk 16 piksel. Mesajlar arası boşluk 12 piksel. Değerler tek dosyadaki değişkenlerden gelir. |
| Karşıtlık | Metin için en az 4,5. Açık ve koyu temada ayrı ölçülür. |
| Hareket | Süre sıfırdan büyük. Eğri `cubic-bezier(.65, 0, .35, 1)`. Az hareket tercihinde geçiş kapalı. |
| Odak | Öğeyi çevreleyen halka yok. Görünür odak yalnız Tab ile açılır. |
| AI | Her AI çıktısı kapsamı, modu, kaynağı ve “Örnek çıktı” ya da “AI çıktısı” etiketini gösterir. |

## İşler

| Sıra | İş | Durum |
|---|---|---|
| 1 | Modülün 320 × 480 piksel ölçüm testi | Bitti |
| 2 | Modülde açık ve koyu tema | Bitti |
| 3 | Modülde alıntılı yanıt | Bitti |
| 4 | Telefonda tam ekran sohbet: mesaj kutusu her zaman ekranın içinde | CRM'in yerel kopyasında bitti. Kod o depoya henüz gönderilmedi. |
| 5 | Modülde tepkiler | Sırada |
| 6 | Modülde dosya ve resim gönderme | Sırada |
| 7 | Modülde bahsetme, düzenleme ve silme | Sırada |
| 8 | Talep özetinin ekranı: kapsam, mod, kaynak ve etiket | Sırada |
| 9 | Yanıt taslağı: insan düzeltir ve gönderir | Sırada |
| 10 | Kanal özeti: kaçırılan mesajların özeti | Sırada |
| 11 | AI saklama katmanı: Frappe'nin `Flow Provider` kayıtlarının üstünde | Bitti. Sahte sağlayıcıyla denendi. `Flow Model` eşlemesi çekirdeğin ikinci turunu bekliyor. |
| 12 | 360, 375, 390, yatay telefon ve tablet ölçümleri | Sırada |
| 13 | Raven'in kendi ekranının 320 piksel ölçümü ve bulgu listesi | Sırada |
| 14 | Yeni kodun bağımsız incelemesi | Sırada |

## Frappe'nin resmî AI altyapısı

Frappe 16.68 içinde `frappe.flow` adlı resmî bir AI modülü vardır. Modülü yerel sitede okudum.

- Sağlayıcı kaydı `Flow Provider`, model kaydı `Flow Model` adını taşır.
- Her `Flow Model` kaydı kendi API anahtarını taşıyabilir. Böylece bir sağlayıcı için birden çok anahtar girilebilir.
- Modül Anthropic, OpenAI ve Gemini biçimlerini destekler.
- Çalışma kaydı araç çağrılarını, insan onayını ve kullanım sayısını tutar.
- Bilgi tabanı pdf, xlsx, docx ve resim okur ve metni parçalara böler.
- Anahtar sınırı dolunca sıradaki anahtara kendiliğinden geçiş görmedim. Bu parça ortak AI çekirdeğinden gelecek.
- Modül ayrı bir süreç ister. Bu süreç Frappe Press üzerinde denenmedi.

Sohbet sitesinde AI anahtarlarının kaynağı bu hazır kayıtlar olacak.

## Bu planın dışında kalanlar

- Canlı sitelere yükleme. Bunu yayın sorumlusu yapar.
- CRM ve hakediş ekranları.
- `sales_partner_core` içindeki AI çekirdeği.

## Bilinen riskler

- 48 saat, on dört işin hepsi için dar olabilir. Sıra, en çok kullanılan faydadan başlar.
- Raven'in kendi ekranı bu deponun kodu değildir. Onda bulunan kusuru ancak Raven'e katkı olarak düzeltebiliriz.
- Gerçek telefon ve gerçek Safari ile deneme bu ortamda yapılamıyor.
