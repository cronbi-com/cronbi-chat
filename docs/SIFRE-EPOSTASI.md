# Şifre e-postası gelmezse

Bu not `chat.cronbi.com` sitesini yöneten kişiler içindir. Bilgiler 28 Aralık 2026 Pazartesi günü canlı sitede ölçüldü.

## Kısa cevap

Sitede giden posta hesabı var ve çalışıyor. E-postalar `noreply@cronbi.com` adresinden çıkıyor. Mailgun kurmak gerekmiyor.

Site güvenlik için her durumda “gönderdik” yazar. Bu yazı e-postanın gittiğini göstermez.

## Olası nedenler

| Neden | Ne yapılır? |
|---|---|
| Kişi eski e-posta adresini yazıyor. | Kişi yeni adresini yazar. Yeni sürümde e-posta eski adres yazılınca da yeni adrese gider. |
| Kişinin posta kutusu yok. | Posta sunucusunu yöneten kişi kutuyu açar. |
| Bağlantının süresi doldu. Süre 20 dakikadır. | Kişi yeni bağlantı ister ve hemen açar. |
| Kişi birden çok bağlantı istedi. | Yalnız son bağlantı çalışır. |
| E-posta istenmeyen klasöründe. | Kişi o klasöre bakar. |

Kişi giriş ekranına da yeni adresini yazmalıdır. Eski adresle giriş çalışmaz.

## Nedeni bulma

Bu adımları sistem yöneticisi yapar.

1. `https://chat.cronbi.com/desk/email-queue` adresini açın.
2. Kişinin yeni adresini arayın.
3. Sonucu bu tabloyla karşılaştırın:

| Görülen | Anlamı |
|---|---|
| Kayıt yok | Site bu adreste hesap bulamadı. Kişinin adresini denetleyin. |
| “Sent” | Posta sunucusu e-postayı aldı. Kişi posta kutusuna bakar. |
| “Error” | Kaydı açın ve hatayı okuyun. “User unknown” yazısı posta kutusunun olmadığını gösterir. |

## Bağlantıyı elle verme

Bu yolu yalnız sohbetin sahibi kullanır.

1. `https://chat.cronbi.com/desk/raven-user` adresini açın.
2. Kişinin kaydına girin.
3. “Parola bağlantısı” düğmesine basın.
4. Bağlantıyı yalnız o kişiye gönderin.

Bağlantı bir kez çalışır ve 20 dakika geçerlidir. Yeni bağlantı eskisini geçersiz yapar.

Not gerçek okurla denenmedi.
