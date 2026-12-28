# Sohbet sitesinin e-posta kurulumu

Bu not yayın sorumlusu içindir. Not, `chat.cronbi.com` sitesinin şifre e-postasını açar.

## Sorun

Kişi “Parolamı unuttum” bağlantısına basar. Site “gönderdik” yazar. E-posta gelmez.

Sitede giden posta hesabı yoksa bu olur. Site güvenlik için her durumda aynı yazıyı gösterir. Gerçek hatayı yalnız “Error Log” kaydına yazar. Kaydın adı “Password reset email could not be sent” olur.

Bu davranış 28 Aralık 2026 Pazartesi günü yerel sitede ölçüldü:

| Durum | Kuyruğa giren e-posta | Hata kaydı |
|---|---|---|
| Posta hesabı yok | 0 | 1 |
| Posta hesabı var | 1 | 0 |

Posta hesabı varken bağlantılı e-posta deneme kutusuna geldi. Kod değişikliği gerekmez.

## 1. Mailgun'da alan adını açın

1. Mailgun hesabına girin.
2. `mg.cronbi.com` alan adını ekleyin.
3. Bölge olarak Avrupa'yı (EU) seçin.
4. Mailgun'ın gösterdiği DNS kayıtlarını kopyalayın.

`cronbi.com` adresinin kendi posta kayıtlarına dokunmayın. O kayıtlar şirketin gelen postasını taşır.

## 2. DNS kayıtlarını ekleyin

`cronbi.com` alan adının DNS sunucuları Amazon Route 53'tedir. Kayıtları orada ekleyin.

| Tür | Ad | Değer |
|---|---|---|
| TXT | `mg.cronbi.com` | Mailgun'ın verdiği SPF değeri |
| TXT | Mailgun'ın verdiği DKIM adı | Mailgun'ın verdiği DKIM değeri |

Sonra Mailgun'da “Verify” düğmesine basın. İki kayıt da onaylanınca devam edin.

## 3. Posta hesabını siteye yazın

1. Mailgun'da `mg.cronbi.com` için bir SMTP kullanıcısı açın.
2. `https://chat.cronbi.com/desk/email-account` adresini sistem yöneticisi olarak açın.
3. Yeni kayıt ekleyin ve şu alanları doldurun:

| Alan | Değer |
|---|---|
| Email Address | `bildirim@mg.cronbi.com` |
| Email Account Name | `CronBI Sohbet` |
| Enable Outgoing | Açık |
| Default Outgoing | Açık |
| Enable Incoming | Kapalı |
| Outgoing Server | `smtp.eu.mailgun.org` |
| Port | `587` |
| Use TLS | Açık |
| Use different Email ID | Açık |
| Alternative Email ID | Mailgun'daki SMTP kullanıcısının adı |
| Password | Mailgun'daki SMTP kullanıcısının şifresi |

4. Kaydedin. Ayar yanlışsa Frappe kaydetmez ve hatayı yazar.

Şifreyi depoya, sohbete ya da e-postaya yazmayın.

## 4. Deneyin

1. `https://chat.cronbi.com/login` adresinde “Parolamı unuttum” bağlantısına basın.
2. Kendi e-posta adresinizi yazın.
3. E-postanın geldiğini ve bağlantının açıldığını görün.

E-posta gelmezse şu üç yere sırayla bakın:

1. `https://chat.cronbi.com/desk/email-queue` adresinde kaydın durumunu okuyun.
2. Kayıt “Not Sent” durumunda bekliyorsa zamanlayıcının açık olduğunu denetleyin.
3. Kayıt hiç yoksa `https://chat.cronbi.com/desk/error-log` adresindeki son hatayı okuyun.

## E-posta açılana kadar

Sohbetin sahibi bağlantıyı elle verebilir:

1. `https://chat.cronbi.com/desk/raven-user` adresini açın.
2. Kişinin kaydına girin.
3. “Parola bağlantısı” düğmesine basın.
4. Bağlantıyı yalnız o kişiye gönderin. Bağlantı bir kez çalışır ve canlıda 20 dakika geçerlidir.

Mailgun ve canlı site bu notla henüz denenmedi. Adımlar gerçek okurla denenmedi.
