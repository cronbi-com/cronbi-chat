# CRM ile sohbet arasındaki köprü

Bu belge, bir CRM sitesinin sohbet sitesine nasıl bildirim gönderdiğini anlatır.

## Temel kural

Tek bir sohbet sitesi vardır. Birden çok CRM sitesi bu siteye bildirim gönderir.

Her CRM sitesi sohbet sitesinde bir “kaynak” kaydıdır. Kayıt türünün adı `Cronbi Chat Source` adıdır.

Yeni bir CRM sitesi eklemek için kod yazılmaz. Sohbet sitesinde yeni bir kaynak kaydı açılır.

## Kaynak kaydındaki bilgiler

| Alan | Anlamı | Örnek |
|---|---|---|
| `source_key` | Sitenin kısa adı | `a-sirketi` |
| `base_url` | Sitenin adresi. Talep bağlantıları bu adresle başlamalıdır. | `https://a-sirketi.example` |
| `signing_key` | İki sitenin paylaştığı gizli imza anahtarı | En az 32 karakter |
| `bot` | Bildirimi yazan botun adı | `Destek Bildirimi` |
| `routes` | Hangi projenin hangi kanala yazacağı | `a-projesi` projesi `helpdesk-a-sirketi-crm` kanalına yazar |

İmza anahtarı depoya ve günlüğe yazılmaz. Sohbet sitesi anahtarı şifreli saklar.

Kaynak adı yalnız küçük harf, rakam, nokta, tire ve alt çizgi içerir. Proje adı büyük harf de içerebilir.

## İstek

CRM sitesi şu adrese `POST` isteği gönderir:

`/api/method/cronbi_chat.bridge.receiver.receive`

İstek dört başlık taşır:

| Başlık | Değer |
|---|---|
| `X-Cronbi-Source` | Kaynağın kısa adı |
| `X-Cronbi-Timestamp` | Gönderim anı, saniye olarak |
| `X-Cronbi-Event-Id` | Olayın tekil kimliği |
| `X-Cronbi-Signature` | İmza |

İmza şöyle hesaplanır:

1. Gövdenin SHA-256 özeti alınır.
2. Şu beş satır alt alta yazılır: `v1`, kaynak adı, zaman, olay kimliği, gövde özeti.
3. Bu metin imza anahtarıyla HMAC-SHA256 ile imzalanır.
4. Sonucun başına `v1=` yazılır.

Hesabın kodu `cronbi_chat/bridge/signature.py` dosyasındadır.

## Gövde

```json
{
  "event_id": "8d1f...",
  "type": "ticket.created",
  "project": "a-projesi",
  "occurred_at": "2026-12-23T14:00:00+03:00",
  "ticket": {
    "code": "TLP-0001",
    "subject": "Fatura adresi yanlış",
    "status": "Açık",
    "url": "https://a-sirketi.example/panel/crm/destek/TLP-0001"
  },
  "customer": { "name": "Örnek Müşteri" },
  "actor": { "name": "Örnek Temsilci" },
  "assignee": { "name": "Örnek Temsilci" },
  "text": "Mesajın ilk 1500 karakteri"
}
```

Beş olay türü vardır:

| Tür | Ne zaman gönderilir? |
|---|---|
| `ticket.created` | Yeni talep açılınca |
| `ticket.customer_message` | Müşteri mesaj yazınca |
| `ticket.agent_reply` | Temsilci müşteriye yanıt yazınca |
| `ticket.assigned` | Talep bir kişiye atanınca |
| `ticket.status_changed` | Talebin durumu değişince |

## Sohbet sitesi isteği nasıl denetler?

1. Gövde 64 KB'tan büyükse sohbet sitesi isteği reddeder.
2. Sohbet sitesi kaynağı, imzayı ve zamanı denetler. Zaman farkı en çok 300 saniye olabilir.
3. Sohbet sitesi gövdedeki alanları denetler.
4. Sohbet sitesi projenin kanalını kaynağın kendi listesinde arar.
5. Sohbet sitesi talep bağlantısının kaynağın adresiyle başladığını denetler.
6. Sohbet sitesi aynı olay kimliğini ikinci kez yazmaz.

Bir kaynak yalnız kendi listesindeki kanallara yazabilir. Böylece bir şirketin bildirimi başka şirketin kanalına düşmez.

## Yanıtlar

| Durum | Kod | Anlamı | Gönderici ne yapar? |
|---|---|---|---|
| 200 | `posted` | Bildirim kanala yazıldı. | Olayı bitmiş sayar. |
| 200 | `duplicate` | Bu olay daha önce yazılmıştı. | Olayı bitmiş sayar. |
| 400 | `invalid` | Gövde eksik ya da bozuk. | Yeniden denemez. Hatayı kaydeder. |
| 401 | `unauthorized` | Kaynak, imza ya da zaman geçersiz. | Saatini ve anahtarını denetler. |
| 409 | `retry` | Aynı talebin başka olayı işleniyor. | Yeniden dener. |
| 409 | | Yanıt gövdesi farklı olabilir. Örneğin Frappe'nin kendi hata gövdesi. | Yeniden dener. |
| 413 | `too-large` | Gövde çok büyük. | Yeniden denemez. |
| 429 | | Bir dakikada 600 istekten çok istek geldi. | Yeniden dener. |
| 422 | `no-route` | Bu projenin kanalı tanımlı değil. | Yeniden denemez. |
| 422 | `bad-link` | Talep bağlantısı kaynağın adresiyle başlamıyor. | Yeniden denemez. |
| 5xx | | Sohbet sitesi geçici olarak yanıt veremiyor. | Yeniden dener. |

Bilinmeyen kaynak ve yanlış imza aynı durum kodunu ve aynı gövdeyi alır. Yanıt süresi eşitlenmedi.

Sohbet sitesinin önündeki sunucu da istek boyutunu sınırlamalıdır. Sohbet sitesi gövdeyi okuduktan sonra ölçer.

## Kanalda ne görünür?

- Bir talebin ilk olayı kanala bir ana mesaj yazar. Mesajda talep kodu, konu, müşteri adı ve bağlantı vardır.
- Aynı talebin sonraki olayları bu mesajın konu dizisine yazılır.
- Bir kişi konu dizisini önceden açtıysa bot aynı diziye yazar.
- Ana mesaj silindiyse ya da projenin kanalı değiştiyse bot güncel kanala yeni bir ana mesaj yazar.
- Mesajın dili sitenin dil ayarından gelir. İsteği gönderenin dili mesajı değiştirmez.
- Müşterinin yazdığı metin güvenli hale getirilir. Metnin içindeki HTML çalışmaz.

## Yeniden deneme

Gönderici zamanlanmış iş kullanmaz. Tasarım şöyledir:

1. CRM sitesi olayı önce kendi “gönderim kutusu” kaydına yazar.
2. CRM sitesi olayı arka plan işiyle hemen gönderir.
3. Gönderim başarısız olursa kayıt “bekliyor” durumunda kalır.
4. Sonraki olay gönderilirken bekleyen kayıtlar da yeniden denenir.
5. Yönetici bekleyen kayıtları elle de yeniden gönderebilir.

Aynı olay kimliği iki kez gelirse sohbet sitesi bunu bir kez yazar. Bu yüzden yeniden denemek güvenlidir.

CRM tarafındaki gönderici yazıldı. Kod CRM deposunda `sales_partner_core/sohbet/gonderim.py` dosyasındadır.

Göndericinin davranışı şöyledir:

- Kutunun adı “SP Sohbet Gonderimi” kaydıdır. Kaydı yalnız sistem yöneticisi görür.
- Yönetici “Yeniden gönder” ya da “Bekleyenleri gönder” düğmesine basar. Bekleyen ve bırakılan olaylar yeniden gider.
- Sohbet sitesi kapalıysa gönderim durur. Sonraki olay ya da düğme bekleyenleri sırayla gönderir.
- Hata yalnız bir olaydaysa o talebin sonraki olayları bekler. Öteki taleplerin olayları gider.
- Yalnız kendisi hata veren olay 10 denemeden sonra bırakılır. Yönetici onu elle yeniden gönderir.
- Talebin projesi belli değilse olay gönderilmez. Böylece bildirim yanlış şirketin kanalına düşmez.
- Müşterinin e-posta adresi gönderilmez. Metindeki ve konudaki adresin yerine “[e-posta adresi]” yazılır.
- Giden olayın metni kutudan silinir. Giden kayıt 30 gün sonra silinir. Silme işini sonraki gönderim yapar.

Yeni olay gelmezse bekleyen olay da bekler. Sohbet sitesi uzun süre kapalı kaldıysa yönetici düğmeye basar.

## Yerelde denemek

`scripts/send_test_event.py` betiği imzalı bir deneme olayı gönderir. Betik anahtarı özel bir dosyadan okur.
