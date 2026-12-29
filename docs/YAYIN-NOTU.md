# Yayın notu

Bu not, sohbet sitesini canlıya alacak ekip içindir. Bu depodan hiçbir şey canlıya kendiliğinden çıkmaz.

Notta kişi adı yoktur. Görevler rol adıyla yazılmıştır.

## Kurulum sabahı

Adımları sırayla yapın. Bir adımın sonucu farklıysa sonraki adıma geçmeyin.

Komutları yayın sorumlusu sunucudaki bench klasöründe çalıştırır. Başka bir rolün işi adımda yazar.

**1. Depodaki dalı denetleyin.** Bu not `main` dalında duruyorsa dal hazırdır. Durmuyorsa önce dal birleştirilir.

**2. Press'te site açın.** Site adı `chat.cronbi.com` olsun. Frappe sürümü en az 16.68.0 olsun. Ayrıntılar “Kurulum adımları” bölümündedir.

**3. Siteye yalnız iki uygulama kurun.** Önce `raven`, sonra `cronbi_chat` kurun. Sonra listeyi okuyun.

```bash
bench --site chat.cronbi.com list-apps
```

Listede yalnız `frappe`, `raven` ve `cronbi_chat` görünmelidir.

**4. Kanalları ve kişileri kurun.**

```bash
bench --site chat.cronbi.com migrate
```

Çıktıda “Cronbi Chat channel structure: applied for 12 people” satırı görünmelidir. Komut kimseye e-posta göndermez.

**5. Kurulum sihirbazlarını bitirin.**

```bash
bench --site chat.cronbi.com execute cronbi_chat.setup.structure.complete_site_setup --kwargs '{"site": {}}'
```

Son satırda `"frappe": "completed"` ve `"raven": "completed"` yazmalıdır.

**6. Sitenin adresini denetleyin.**

```bash
bench --site chat.cronbi.com execute frappe.utils.get_url
```

Komut `https://chat.cronbi.com` yazmalıdır. Başka adres yazarsa Press'te sitenin ana adresini düzeltin.

**7. Panellerin kaynaklarını kurun.** Komut üç kaynak açar: `segika`, `istoc` ve `thoptan`. iStoc ve Thoptan ayrı sitelerdir. Bu yüzden her birinin kaynağı ve anahtarı ayrıdır.

```bash
bench --site chat.cronbi.com execute cronbi_chat.setup.sources.prepare --kwargs '{"folder": "/home/frappe/anahtar"}'
```

`created` listesinde kaynak adları görünmelidir. Her kaynağın anahtarı `/home/frappe/anahtar` klasöründe ayrı bir dosyadadır. Anahtar ekrana yazılmaz.

**8. CRM sitelerinin ayarını girin.** Bu adımı her CRM sitesinin sistem yöneticisi yapar.

Önce sitenin yeni sürümü canlıda olmalıdır. Yayın sorumlusu şu sürümleri canlıya alır:

| Site | Canlıya çıkacak depolar |
|---|---|
| istoc.com ve thoptan.com | `tradehub_core`, `admin-panel` ve `tradehubfront` |
| crm.segika.com | `cronbi-com/crm` |

Sonra sistem yöneticisi şu adımları uygular:

1. O sitenin anahtar dosyasını açın. Örneğin Segika'nın dosyası `segika.txt` dosyasıdır.
2. CRM sitesinde “SP Sohbet Ayarlari” kaydını açın.
3. Dosyadaki değerleri aynı adlı alanlara yazın ve kaydı kaydedin.
4. CRM sitesinin `sp_on_yuz_adresi` ayarını denetleyin. Değer, dosyadaki ilk panel adresi olmalıdır.

Bu adımdan sonra giriş kanalının üyesi panelde sohbeti görmelidir.

**9. Anahtar dosyalarını silin.** Önce bütün CRM sitelerinde sekizinci adımı bitirin. Press yeni sürümde kabı değiştirirse dosyalar kaybolur. Anahtar kaybolursa “Anahtar değiştirme adımları” bölümünü uygulayın. O bölüm `docs/TEK-OTURUM.md` dosyasındadır.

```bash
rm -r /home/frappe/anahtar
```

**10. Kişilerin girişini hazırlayın.** İlk 12 hesabın parolası yoktur. Panelden giren kişi parola istemez. `chat.cronbi.com` adresinden giren kişi parola ister.

Sitede giden e-posta hesabı varsa kişi parolasını kendisi belirler. Kişi giriş sayfasında “Şifrenizi mi unuttunuz?” yazısına basar. Bağlantı e-postayla gelir. O zaman aşağıdaki komut gerekmez.

Şu komut parolası olmayan herkese bir parola yazar. Komutu ilk `bench migrate` komutundan sonra çalıştırın:

```bash
bench --site chat.cronbi.com execute cronbi_chat.setup.passwords.prepare --kwargs '{"folder": "/home/frappe/parola"}'
```

1. `/home/frappe/parola/parolalar.txt` dosyasını açın.
2. Her kişiye yalnız kendi satırlarını iletin.
3. Kişiden ilk girişte parolasını değiştirmesini isteyin.
4. Bütün parolalar iletilince klasörü silin:

   ```bash
   rm -r /home/frappe/parola
   ```

Komut parolaları ekrana yazmaz. Komutu yeniden çalıştırabilirsiniz. Parolası olan kişinin parolası değişmez. Bir kişiye yeni parola vermek isterseniz komuta kişinin adresini ekleyin:

```bash
bench --site chat.cronbi.com execute cronbi_chat.setup.passwords.prepare --kwargs '{"folder": "/home/frappe/parola", "users": ["kisi@ornek.com"]}'
```

**11. Virüs taramasını açın ve siteyi deneyin.** Tarama için DevOps mühendisi önce `docs/VIRUS-TARAMASI.md` belgesindeki dört adımı uygular. Tarama açılmazsa dosyalar taranmadan kaydedilir.

| Deneme | Beklenen sonuç |
|---|---|
| Girişsiz kişi `https://chat.cronbi.com` adresini açar. | Giriş ekranı açılır. |
| Kişi giriş yapar. | Raven açılır. `/desk` açılmaz. |
| Kişi bir kanala mesaj yazar. | Mesaj kanalda görünür. |
| Kişi “Bildirimleri aç” düğmesine basar. Başka biri mesaj yazar. | Kişiye tarayıcı bildirimi gelir. |
| Kişi sohbete PDF ekler. | Kutuda önce “Virüs taraması yapılıyor”, sonra “Virüs bulunmadı” yazar. |
| Kişi sohbeti telefonun ana ekranından açar. Sayfanın üst kısmını aşağı çeker. | “Yenileniyor” yazısı çıkar. Yeni mesajlar gelir. |
| Kişi soldaki çalışma alanlarına bakar. | Beş alanın da kendi simgesi vardır. |
| Kişi panelde sohbeti açar. | Aynı kanal ve aynı mesaj görünür. |
| CRM'de bir deneme talebi açılır. | Bildirim ilgili Helpdesk kanalına düşer. |
| Kişi “thoptan istoc crm” kanalında `/ürün` ve bir ürün adı yazar. | Ürün listesi açılır. |

Ürün listesi boşsa ürün sitesinde birden çok proje olabilir. `docs/URUN-SECIMI.md` belgesinin “Birden çok projesi olan ürün sitesi” bölümünü uygulayın.

**12. Canlı desteği açın.** Kayıtlar kapalı olarak hazırdır. Kanalları ve çalışma saatleri de seçilidir. Önce `docs/CANLI-DESTEK.md` belgesinin “Kurulum denetimi” bölümünü uygulayın. Sonra “Canlı destek sitesi” listesinde her sitenin “Etkin” kutusunu işaretleyin.

| Site | Kulakçığın görünmesi için başka ne gerekir? |
|---|---|
| istoc.com ve thoptan.com | Mağazanın yeni sürümü canlıya çıkar. |
| segika.com | Sitenin deposunda `SEGIKA_CANLI_DESTEK_URL` değişkenine `https://chat.cronbi.com` yazılır. Site yeniden yayınlanır. |

Kulakçık yalnız kutu işaretliyken görünür. Sohbet sitesi kapalıysa site eskisi gibi çalışır.

Kulakçığı önce test sitesinde denemek isterseniz şu adımları uygulayın:

1. `istoc` kaydını açın.
2. “İzinli adresler” alanına yeni bir satırda `https://alpha.istoc.com` yazın.
3. “Etkin” kutusunu işaretleyin ve kaydı saklayın.
4. Test sitesini açın ve kulakçıktan bir mesaj yazın.
5. Mesajı Raven'de Helpdesk alanının “thoptan istoc crm” kanalında görün ve yanıtlayın.
6. Deneme bitince eklediğiniz satırı silin.

Thoptan için `thoptan` kaydını ve `https://alpha.thoptan.com` adresini kullanın.

## Bu sitede ne var?

Sitede yalnız Raven ve Cronbi Chat uygulamaları vardır. Frappe bu iki uygulamanın temelidir. Bu siteye CRM, ERPNext ya da başka uygulama kurmayın.

- Sitenin kök adresi Raven'i açar.
- Girişten sonra da Raven açılır.
- Sohbet yöneticisi yönetim ekranını elle açar. Adres `https://chat.cronbi.com/desk/cronbi-chat-source` adresidir.

## Test siteleri

Test sitesinin veritabanı ayrıdır. Bu yüzden test sitesine ayrı kaynak ve ayrı anahtar verin. Test adresini canlı kaynağa eklemeyin.

| Test sitesi | Kaynak adı |
|---|---|
| `https://alpha.istoc.com` | `istoc-test` |
| `https://alpha.thoptan.com` | `thoptan-test` |

```bash
bench --site chat.cronbi.com execute cronbi_chat.setup.sources.prepare --kwargs '{"folder": "/home/frappe/anahtar", "names": ["istoc-test", "thoptan-test"]}'
```

- Test kaynakları yalnız Helpdesk alanındaki “panel deneme” kanalını açar. Canlı kanallar test panelinden girişe izin vermez.
- Test edecek kişiyi sohbet yöneticisi “panel deneme” kanalına ekler.
- Kişi test panelinden girince kendi bütün kanallarını görür. Bu yüzden kanala yalnız ekipten kişi ekleyin.
- Test bitince kaynak kaydında “Etkin” kutusunu kapatın.

Panel adresleri `cronbi_chat/setup/data/sources.json` dosyasındadır. Yeni bir panel için bu dosyaya kayıt ekleyin. Dosyaya anahtar yazmayın.

Kaynak komutunu yeniden çalıştırabilirsiniz. Komut var olan kaynağın anahtarını ve ayarını değiştirmez.

## Durum

- Bu uygulama yalnız yerel ortamda denendi.
- Frappe Press üzerinde kurulum denenmedi. Aşağıdaki Press adımları tasarımdır.
- CRM sitelerindeki gönderici ve paneldeki sohbet ekranı yazıldı. İkisi de CRM deposundadır ve yalnız yerelde denendi.
- `chat.cronbi.com` adresinin DNS kaydı ve sertifikası çalışıyor. Press'te site henüz yok. Bu, 24 Aralık 2026 Perşembe günü ölçüldü.

## Roller

| Rol | İşi |
|---|---|
| Yayın sorumlusu | Siteyi Frappe Press ve Jenkins ile kurar ve günceller. |
| DevOps mühendisi | Sunucuyu, ağ ayarını ve güvenliği hazırlar. Sonucu doğrular. |
| Alan adı sorumlusu | DNS kaydını gerekirse alan adı sağlayıcısında açar. |
| Sohbet yöneticisi | Kişileri, grupları ve kanalları yönetir. Bildirimin gideceği kanalı ve panelin giriş kanalını seçer. |
| Sistem yöneticisi | Kaynağı kurar, imza anahtarını girer ve CRM ayarlarını yazar. |

### Sohbetin sahibi

Sohbetin sahibi “Cronbi Chat Owner” rolünü taşır. Kanalı, çalışma alanını ve özel yazışmayı yalnız bu kişi açar. İlk kurulum rolü `yonetici` grubundaki kişiye verir. Kişi ayrılırsa sistem yöneticisi rolü yeni sahibe verir. Yeni sahip “Raven Admin” rolünü de taşımalıdır. Günlük işlerin rehberi `docs/SOHBET-YONETIMI.md` dosyasıdır.

### Sohbet yöneticisi neleri yapabilir?

Sohbet yöneticisinin rolü “Raven Admin” rolüdür. Bu kişiye “System Manager” rolü vermeyin. O rolü taşıyan kişi panelden sohbete giremez.

Bu rolü yalnız güvendiğiniz kişiye verin. Raven bu role bildirim şablonu yazma izni verir. Şablon sitedeki başka kayıtları okuyabilir.

| İş | Sohbet yöneticisi | Sistem yöneticisi |
|---|---|---|
| Yeni kişi eklemek | Yapar | Yapar |
| Kişiyi alana ve kanala eklemek ya da çıkarmak | Yapar | Yapar |
| Projenin bildirim kanalını seçmek | Yapar | Yapar |
| Panelin giriş kanalını seçmek | Yapar | Yapar |
| Kaynağı kapatmak ve açmak | Yapar | Yapar |
| Panelin adreslerini değiştirmek | Yalnız okur | Yapar |
| İmza anahtarını değiştirmek | Yapamaz | Yapar |
| İmza anahtarını okumak | Okuyamaz | Ekrandan okuyamaz |
| Bir kanalı iki panele birden açmak | Yapamaz | Yapar |
| Yeni kaynak açmak ya da kaynak silmek | Yapamaz | Yapar |
| Hesabı kapatmak ve yeniden açmak | Yapar. Başka bir yöneticinin hesabını kapatamaz. | Yapar |
| Kanal ve çalışma alanı açmak | Yapamaz. Bunu sohbetin sahibi yapar. | Yapamaz. Rolü önce kendine vermelidir. |
| Canlı desteği açmak ve saatini değiştirmek | Yapar | Yapar |

Yeni kişi eklemek için sohbet yöneticisi şunları yapar:

1. `https://chat.cronbi.com/desk/cronbi-chat-source` adresini açın.
2. “Kişi ekleyin” düğmesine basın. Telefonda bu düğme üç noktalı menüdedir.
3. Kişinin e-posta adresini ve adını yazın.
4. Kişinin gireceği çalışma alanlarını işaretleyin.
5. “Kişiyi ekleyin” düğmesine basın.
6. Raven içinde kanalı açın ve kişiyi kanala ekleyin.

Raven'in kendi “Kullanıcı Ekle” düğmesi yalnız sistem yöneticisine görünür. Bu yüzden uygulamaya ayrı bir düğme kondu.

## Gereken sürümler

| Parça | Sürüm |
|---|---|
| Frappe | 16.68.0 ve sonrası |
| Raven | 3.3.0 |
| Bu uygulama | `main` dalı |

Raven 3.3.0, Frappe 16.56.0 ile açılmadı. Frappe'yi 16.68.0 sürümünün altına kurmayın.

## Depo adı

Bu deponun adı `cronbi-chat` adıdır. Uygulamanın bench içindeki klasör adı `cronbi_chat` olur.

Deponun eski adı `raven` idi. O ad Raven'in bench klasörüyle çakışıyordu. Ad 23 Aralık 2026 Çarşamba günü değişti.

Yayın sorumlusu yine de deneme ortamında iki uygulamanın ayrı klasörde durduğunu denetler.

## Sıra

1. DevOps mühendisi sunucu gereksinimlerini hazırlar ve DNS sonucunu doğrular.
2. Alan adı sorumlusu yalnız DevOps mühendisi isterse DNS kaydı açar.
3. Yayın sorumlusu siteyi kurar.
4. Sistem yöneticisi kaynak kayıtlarını ve CRM ayarlarını girer.
5. Sohbet yöneticisi kanallardaki kişileri denetler.
6. DevOps mühendisi sonucu doğrular.

## DNS kaydı

Ayrı bir DNS kaydı gerekli görünmüyor. Şunlar 24 Aralık 2026 Perşembe günü ölçüldü:

- `cronbi.com` alan adında bütün alt adları karşılayan bir kayıt var.
- `chat.cronbi.com` bugün `46.225.233.132` adresine gidiyor.
- Adresin sertifikası çalışıyor.
- Adres, Press'in “yeni site” sayfasına yönleniyor. Eksik olan tek şey Press'teki sitedir.

Site başka bir sunucuya kurulursa ayrı kayıt gerekir. O zaman alan adı sorumlusu şu kaydı açar. Değerleri DevOps mühendisi verir.

| Alan | Değer |
|---|---|
| Kayıt türü | `<A ya da CNAME>` |
| Ad | `<sohbet sitesinin alt alan adı>` |
| Değer | `<sunucunun IP adresi ya da Press'in verdiği hedef ad>` |
| TTL | `<saniye, örneğin 600>` |

Kayıt açıldıktan sonra alan adı sorumlusu DevOps mühendisine haber verir.

## Kurulum adımları (yayın sorumlusu)

1. Press'te Frappe 16 ile yeni bir bench açın. Frappe sürümü en az 16.68.0 olsun.
2. Bench'e Raven'i ekleyin. Kaynak `https://github.com/frappe/raven`, etiket `v3.3.0`.
3. Bench'e bu uygulamayı ekleyin. Kaynak `https://github.com/cronbi-com/cronbi-chat`, dal `main`.
4. Deneme ortamında iki uygulamanın da ayrı klasörde durduğunu denetleyin.
5. Siteyi açın ve iki uygulamayı siteye kurun: önce `raven`, sonra `cronbi_chat`.
6. Sitede zamanlayıcının açık olduğunu denetleyin.
7. İki kurulum sihirbazını aşağıdaki komutla bitirin.
8. Sunucunun önündeki vekil sunucuda istek boyutu sınırını ayarlayın. Öneri 1 MB'tır. Dosya yükleme adresleri bu sınırın dışında kalır.

```bash
bench --site chat.cronbi.com execute cronbi_chat.setup.structure.complete_site_setup --kwargs '{"site": {}}'
```

Komut Raven'in kendi bildirim servisini de düzenler. Raven Cloud hesabı yoksa o servis kapanır. Komut bunu yapmazsa her mesaj bir hata kaydı yazar.

Çalışma alanlarının simgelerini `bench migrate` komutu yerleştirir. Ayrı bir işlem gerekmez.

Tarayıcı bildirimini bu uygulama gönderir. Ayrı bir hesap gerekmez. Bunun için iki koşul vardır:

- `short` kuyruğunun işçisi çalışmalıdır.
- Sunucu, tarayıcıların bildirim servislerine çıkabilmelidir. Servisler Google, Apple, Mozilla ve Microsoft'a aittir. Bağlantı 443 numaralı kapıdan çıkar.

Bildirimi kapatmak isterseniz “Tarayıcı bildirimi ayarları” kaydını açın. “Etkin” kutusunun işaretini kaldırın.

Sihirbazlar bitmezse sohbet yöneticisi sohbet yerine “izniniz yok” ekranını görür. Bu durum 24 Aralık 2026 Perşembe günü yerelde görüldü. Komut sorunu giderdi.

Bu komutu kişiler sohbete girmeden önce çalıştırın. Komut sitenin saat dilimini değiştirir. Saat dilimi sonradan değişirse kişiler birkaç saat giriş kodu alamayabilir.

Kurulum sırasında uygulama tek oturum için bir OAuth istemcisi açar. Adı “Cronbi Chat SSO” adıdır.

## Telefon uygulamasına bildirim

Raven'in telefon uygulaması bildirimi yalnız Raven Cloud üzerinden alır. Raven Cloud, Raven ekibinin bildirim hizmetidir. Adresi `https://cloud.ravenchat.ai` adresidir. Hesap yoksa telefona bildirim gelmez.

Bu işi sohbetin sahibi yapar:

1. `https://cloud.ravenchat.ai` adresinde şirket hesabı açın.
2. “API Keys” sayfasında “Generate API Keys” düğmesine basın.
3. `https://chat.cronbi.com/desk/cronbi-chat-source` adresini açın.
4. “Telefon bildirimini bağla” düğmesine basın. Telefonda bu düğme üç noktalı menüdedir.
5. İki anahtarı yapıştırın. Anahtarları başka kimseye göndermeyin.
6. “Bağla” düğmesine basın.

Uygulama siteyi Raven Cloud'a kaydeder. Sonra telefonların listesini gönderir. Raven Cloud anahtarı kabul etmezse hiçbir ayar değişmez.

Bilmeniz gerekenler:

- Mesajın yazısı da bildirimle birlikte Raven Cloud'a gider.
- Sitede `developer_mode` ayarı 1 ise bildirim gitmez.
- Herkes telefon uygulamasını kapatıp yeniden açmalıdır. Uygulama izin isterse izin vermelidir.
- Tarayıcı bildirimi çalışmaya devam eder. Tarayıcıda Raven'in bildirimini açan kişiye bu uygulama ayrıca bildirim göndermez.

## Zamanlayıcı

Proje sahibi 23 Aralık 2026 Çarşamba günü şu kararı verdi: canlı sitede Frappe'nin kendi zamanlayıcısı açık kalır.

- Bu karar yalnız Frappe'nin ve Raven'in hazır işlerini kapsar.
- Bu uygulama zamanlanmış iş eklemez. Uygulamanın `scheduler_events` kaydı boştur.
- Zamanlayıcı kapalı olursa Raven'in hatırlatmaları ve ileri tarihli mesajları gönderilmez.

Aşağıdaki liste yerel siteden okundu. Kaynak, Frappe 16.68.0 ve Raven 3.3.0 sürümlerinin `scheduler_events` kayıtlarıdır. Listede Frappe'nin 43 işi ve Raven'in 8 işi vardır.

| Uygulama | Sıklık | İş |
|---|---|---|
| frappe | `0/5 * * * *` | `frappe.email.doctype.notification.notification.trigger_offset_alerts` |
| frappe | `0/5 * * * *` | `frappe.automation_engine.scheduler.process_cron` |
| frappe | `0/5 * * * *` | `frappe.automation_engine.drainer.drain_due` |
| frappe | `0/5 * * * *` | `frappe.flow.triggers.dispatch_scheduled` |
| frappe | `0/15 * * * *` | `frappe.email.doctype.email_account.email_account.notify_unreplied` |
| frappe | `0/15 * * * *` | `frappe.utils.global_search.sync_global_search` |
| frappe | `0/15 * * * *` | `frappe.deferred_insert.save_to_db` |
| frappe | `0/15 * * * *` | `frappe.automation.doctype.reminder.reminder.send_reminders` |
| frappe | `0/15 * * * *` | `frappe.model.utils.link_count.update_link_count` |
| frappe | `0/15 * * * *` | `frappe.utils.telemetry.pulse.client.send_queued_events` |
| frappe | `0/10 * * * *` | `frappe.email.doctype.email_account.email_account.pull` |
| frappe | `0 */3 * * *` | `frappe.search.sqlite_search.build_index_if_not_exists` |
| frappe | `0 6 * * *` | `frappe.core.doctype.security_settings.security_settings_alert.check_security_txt_expiry` |
| frappe | Her zamanlayıcı turunda | `frappe.email.queue.flush` |
| frappe | Her zamanlayıcı turunda | `frappe.email.queue.retry_sending_emails` |
| frappe | Her zamanlayıcı turunda | `frappe.monitor.flush` |
| frappe | Her zamanlayıcı turunda | `frappe.integrations.doctype.google_calendar.google_calendar.sync` |
| frappe | Saatte bir | `frappe.automation_engine.scheduler.process_date_based` |
| frappe | Saatte bir | `frappe.integrations.frappe_providers.trial_feedback.retry_pending_feedback` |
| frappe | Saatte bir (bakım) | `frappe.model.utils.user_settings.sync_user_settings` |
| frappe | Saatte bir (bakım) | `frappe.desk.page.backups.backups.delete_downloadable_backups` |
| frappe | Saatte bir (bakım) | `frappe.desk.form.document_follow.send_hourly_updates` |
| frappe | Saatte bir (bakım) | `frappe.website.doctype.personal_data_deletion_request.personal_data_deletion_request.process_data_deletion_request` |
| frappe | Saatte bir (bakım) | `frappe.core.doctype.prepared_report.prepared_report.expire_stalled_report` |
| frappe | Saatte bir (bakım) | `frappe.twofactor.delete_all_barcodes_for_users` |
| frappe | Saatte bir (bakım) | `frappe.oauth.delete_oauth2_data` |
| frappe | Saatte bir (bakım) | `frappe.website.doctype.web_page.web_page.check_publish_status` |
| frappe | Saatte bir (bakım) | `frappe.desk.utils.delete_old_exported_report_files` |
| frappe | Günde bir | `frappe.desk.doctype.event.event.send_event_digest` |
| frappe | Günde bir | `frappe.email.doctype.notification.notification.trigger_daily_alerts` |
| frappe | Günde bir | `frappe.desk.form.document_follow.send_daily_updates` |
| frappe | Günde bir | `frappe.flow.knowledge.ingest.sync_due_sources` |
| frappe | Günde bir (bakım) | `frappe.email.doctype.auto_email_report.auto_email_report.send_daily` |
| frappe | Günde bir (bakım) | `frappe.desk.notifications.clear_notifications` |
| frappe | Günde bir (bakım) | `frappe.sessions.clear_expired_sessions` |
| frappe | Günde bir (bakım) | `frappe.website.doctype.personal_data_deletion_request.personal_data_deletion_request.remove_unverified_record` |
| frappe | Günde bir (bakım) | `frappe.automation.doctype.auto_repeat.auto_repeat.make_auto_repeat_entry` |
| frappe | Günde bir (bakım) | `frappe.core.doctype.log_settings.log_settings.run_log_clean_up` |
| frappe | Günde bir (bakım) | `frappe.automation_engine.drainer.purge_queue` |
| frappe | Günde bir (bakım) | `frappe.core.doctype.user_invitation.user_invitation.mark_expired_invitations` |
| frappe | Haftada bir | `frappe.desk.form.document_follow.send_weekly_updates` |
| frappe | Haftada bir | `frappe.utils.change_log.check_for_update` |
| frappe | Ayda bir | `frappe.email.doctype.auto_email_report.auto_email_report.send_monthly` |
| raven | Günde bir (bakım) | `raven.scheduler.daily.sync_invalid_tokens` |
| raven | Günde bir (bakım) | `raven.raven_cloud_notifications.sync_users_tokens_to_raven_cloud` |
| raven | `0 2 21-31 12 *` | `raven.year_recap.build.build_in_december` |
| raven | `0 2 1-5 1 *` | `raven.year_recap.build.build_in_january` |
| raven | `*/5 * * * *` | `raven.scheduler.close_expired_polls.close_expired_polls` |
| raven | `*/5 * * * *` | `raven.scheduler.send_reminders.send_due_reminders` |
| raven | `*/5 * * * *` | `raven.scheduler.send_scheduled_messages.send_due_messages` |
| raven | `*/5 * * * *` | `raven.scheduler.clear_expired_statuses.clear_expired_statuses` |

Bilmeniz gereken üç iş:

- `frappe.email.queue.flush` kuyruktaki e-postaları gönderir. Sitede giden e-posta hesabı varsa e-posta gerçekten gider.
- `frappe.oauth.delete_oauth2_data` iptal edilmiş oturum belirteçlerini siler.
- `raven.raven_cloud_notifications.sync_users_tokens_to_raven_cloud` Raven Cloud hesabı yoksa iş yapmaz. Bu davranışı denemedim.

## Kanal yapısı ve kişiler canlıya nasıl gider?

Kanal yapısı depodadır: `cronbi_chat/setup/data/structure.json`. Bu dosyada çalışma alanları, kanallar ve grup adları vardır. Dosyada kişi yoktur.

Her `bench migrate` komutu bu yapıyı siteye uygular. Komut yalnız eksik kaydı ekler. Komut hiçbir kaydı silmez.

Kişi listesi yalnız ilk kurulum içindir. Kurulumdan sonra kişiler Raven'de yönetilir. Raven'de kanaldan çıkarılan kişiyi sonraki komut geri eklemez.

Kişi listesi de depodadır: `cronbi_chat/setup/data/people.json`. Listede ad, iş e-postası ve grup vardır. Proje sahibi bu kararı 23 Aralık 2026 Çarşamba günü verdi.

Yayın sorumlusu için adımlar:

1. `bench migrate` komutunu çalıştırın.
2. Komutun çıktısındaki “Cronbi Chat channel structure” satırını okuyun. Satır yalnız sayıları yazar.
3. Sorun varsa `bench --site <site> execute cronbi_chat.setup.migrate.check` komutunu çalıştırın.

Bir site kendi kişi listesini kullanabilir. Bunun için üç site ayarı vardır:

| Site ayarı | Değer |
|---|---|
| `cronbi_chat_people` | Sitenin kendi kişi listesi. Bu ayar varsa depodaki liste kullanılmaz. |
| `cronbi_chat_people_file` | Sunucudaki bir JSON dosyasının yolu. Dosyada `people` listesi vardır. |
| `cronbi_chat_use_committed_people` | 0 ise site depodaki listeyi kullanmaz. |

Bilmeniz gerekenler:

- Kişi listesi kapalıysa komut yalnız çalışma alanlarını ve kanalları kurar.
- Kişi listesi bozuksa komut hiçbir şeyi değiştirmez ve göç durmaz.
- Komut kimseye e-posta göndermez ve kimseye parola vermez.
- `yonetici` grubundaki kişi sohbetin sahibi olur.
- `moderator` grubundaki kişi sohbet yöneticisi olur. İki gruptaki kişiler de her kanalın yöneticisidir.
- Bu roller hesap ilk açılırken verilir. Var olan hesaba sistem yöneticisi rol verir.
- `cronbi_chat_apply_structure` ayarı 0 ise komut bu işi yapmaz.
- Bu akış sıfırdan açılan yerel bir sitede denendi. Frappe Press üzerinde denenmedi.

## Kişiler ve e-posta

- Kanal kurulumu kişilere e-posta göndermez. Kurulum, hesabı hoş geldiniz e-postası olmadan açar.
- Canlıda davet e-postası göndermek ayrı bir karardır. Karar proje sahibindedir.
- Canlıda ilk `bench migrate` komutu listedeki 13 kişinin hesabını açar. Hesapların parolası olmaz. Parolaları “Kurulum sabahı” bölümündeki onuncu adım verir.

### Kişinin e-posta adresi değişirse

Listede kişinin `email` alanına yeni adresi yazın. Eski adresi `former_email` alanına yazın.

- `bench migrate` komutu hesabı yeni adrese taşır. Parola, kanallar ve yazışmalar hesapla birlikte taşınır.
- Kişi bundan sonra yalnız yeni adresiyle giriş yapar.
- Yeni adresle açılmış bir hesap zaten varsa komut iki hesaba da dokunmaz.
- Panel hesabı eski adresle kalabilir. Kişi panelden sohbete yine girer. Sohbet, eski adresi yeni hesaba bağlar.
- Panel hesapları yeni adrese geçene kadar `former_email` alanını silmeyin. Silerseniz kişi panelden sohbete giremez.
- Eski adresi başka bir kişiye verirseniz önce `former_email` alanını silin. Silmezseniz ve yeni kişi listede yoksa, yeni kişi panelden eski kişinin hesabına girebilir.

### E-postaların görünüşü

Şifre, giriş ve yeni hesap e-postaları CronBI logosuyla gider. Yazıları Türkçedir. Giriş sayfasında da aynı logo vardır.

- Logo e-postayla birlikte gizli bir parça olarak gider. Bu yönteme CID denir.
- E-posta programı dışarıdan resim yüklemez. Bu yüzden resim uyarısı çıkmaz.
- Resim kapalıysa logonun yerinde “CronBI” yazısı durur. Safari ailesi bu yazı yerine boş çerçeve gösterir.
- Logoyu parçaya `cronbi_chat/setup/mail.py` dosyasındaki `attach_pictures` işlevi çevirir.
- E-posta hesabının alt yazısına konan resim gönderilmez. Resmin yerine açıklaması yazılır.
- Sistem e-postanın açılıp açılmadığını izlemez.
- E-postadaki logo `cronbi_chat/templates/emails/brand.html` dosyasındadır.

- `bench migrate` komutu adı, logoyu, sekme simgesini ve sayfa altı yazısını “Web Sitesi Ayarları” kaydına yazar.
- Komut yalnız boş alanları doldurur. Sitede seçilmiş bir logo ya da ad değişmez.
- Logo dosyaları `cronbi_chat/public/marka/` klasöründedir.
- Gönderen adını bu komut değiştirmez. Gönderen adı “E-posta Hesabı” kaydındadır.

## Kaynak kayıtları (sistem yöneticisi)

Kaynakları “Kurulum sabahı” bölümündeki yedinci adım kurar. Bu bölüm elle kurulum içindir.

Ekran Türkçe ise alan adları şöyledir:

| Türkçe ad | İngilizce ad | Değer |
|---|---|---|
| Kaynak adı | Source Key | Sitenin kısa adı |
| Panelin ana adresi | Base URL | Panelin adresi |
| İmza anahtarı | Signing Key | En az 32 karakterlik rastgele anahtar |
| Bildirim yolları | Routes | Her proje için bir kanal |
| Panelden giriş açık | Single Sign-On Enabled | İşaretli |
| İzinli adresler | Allowed Origins | Her satırda bir panel adresi |
| Giriş kanalları | Sign-On Channels | Panele girişi açan özel kanallar |
| Başka panelle ortak | Shared With Another Panel | Kanal iki panele açılıyorsa işaretli |

Kaydedince ekrandaki kişi adlarını okuyun. Bu kişiler o panelden sohbete girebilir. Yabancı bir ad varsa kişiyi kanaldan çıkarın.

Komutun kurduğu giriş kanalları şunlardır. Son karar proje sahibindedir.

| Panel | Giriş kanalı |
|---|---|
| Segika | Helpdesk alanındaki `segika-crm` |
| iStoc ve Thoptan | Helpdesk alanındaki `thoptan-istoc-crm` |
| iStoc ve Thoptan | Departmanlar alanındaki `thoptan-marketing-saha` |
| iStoc ve Thoptan | Girişimler alanındaki `istoç-thoptan` |

Yazılım ekibinin kanalı bu tabloda yoktur. Yazılım ekibi sohbete sohbet sitesinin kendi adresinden girer.

Anahtarı e-postayla ya da sohbetle göndermeyin. Anahtarı parola yöneticisiyle paylaşın.

## CRM sitelerindeki ayarlar (sistem yöneticisi)

Her CRM sitesinde “SP Sohbet Ayarlari” kaydını doldurun. Alanları CRM deposundaki `docs/KURULUM-PRESS.md` dosyası anlatır.

1. “Sohbet sitesinin adresi” alanına `https://chat.cronbi.com` yazın.
2. “Bu sitenin sohbetteki kaynak adı” alanına kaynak kaydındaki kısa adı yazın.
3. “Panelin adresleri” alanına kişinin tarayıcıda gördüğü adresi yazın.
4. “İmza anahtarı” alanına kaynak kaydındaki anahtarı yazın.
5. Sitenin `sp_on_yuz_adresi` ayarına panelin adresini yazın. Örneğin `https://crm.ornek.com`.

Beşinci adımdaki adres, kaynak kaydındaki “Panelin ana adresi” değeriyle başlamalıdır. Yoksa destek bildirimi durur.

CRM sitesinde `short` kuyruğunun işçisi çalışmalıdır. Bildirimleri bu işçi gönderir.

## Eski sürümden geçen site

Eski sürümde her kaynağın ayrı bir kişi listesi vardı. O liste kalktı.

1. Yayın sorumlusu `bench migrate` komutunu çalıştırır.
2. Komut, giriş kanalı olmayan panelin adını yazar. O panelden kimse giremez.
3. Sohbet yöneticisi o kaynağın “Giriş kanalları” tablosunu doldurur.

## Doğrulama (DevOps mühendisi)

| Denetim | Beklenen sonuç |
|---|---|
| Sohbet sitesinin `/api/method/ping` adresi | `pong` yanıtı gelir. |
| Sohbet sitesinin kök adresi | Site 302 ile `/raven` adresine yönlenir. |
| Sohbet sitesinin `/raven` adresi | Giriş ekranı ya da sohbet açılır. |
| `scripts/send_test_event.py` ile deneme olayı | Bildirim doğru kanala düşer. |
| Aynı deneme olayı ikinci kez | Yanıt `duplicate` olur. Kanala ikinci mesaj düşmez. |
| `scripts/sso_check.py` ile tek oturum | Beş adım da beklenen yanıtı verir. |
| Giriş kanalına üye olmayan kişiyle tek oturum | Yanıt 403 olur. |
| Bir kişiyi giriş kanalından çıkarmak | Paneldeki sohbet yaklaşık 5 saniyede kapanır. |
| CRM'de yeni bir deneme talebi | Bildirim doğru kanala düşer. |
| Zamanlayıcı | Sitede zamanlayıcı açık görünür. |

Deneme betikleri anahtarı özel bir dosyadan okur. Bu dosyayı sunucuda bırakmayın.

## Geri alma

1. Sorun yalnız köprüdeyse sohbet yöneticisi ilgili kaynak kaydında “Etkin” kutusunu kapatır. Bildirimler durur, sohbet çalışmaya devam eder.
2. Sorun yalnız tek oturumdaysa sohbet yöneticisi “Panelden giriş açık” kutusunu kapatır. Açık oturumlar sonraki istekte biter.
3. Sorun uygulamanın kendisindeyse yayın sorumlusu uygulamayı önceki sürüme döndürür.
4. Uygulamayı siteden kaldırmak Raven'i ve mesajları silmez. Bu davranışı canlıda denemedim. Önce yedek alın.

## Henüz bilinmeyenler

- Bildirimin gerçek iPhone'da gelip gelmediği. iPhone simülatörü bildirim kaydını kabul etmiyor. Bunu canlıda bir iPhone ile deneyin.
- Aşağı çekince yenilemenin gerçek Android telefondaki davranışı.
- Press'in bu depoyu `cronbi_chat` klasörüne kopyalayıp kopyalamadığı.
- Press'in vekil sunucusunun başka adresten gelen canlı bağlantıya (socket) izin verip vermediği.
- Vekil sunucunun arkasında istemci IP adresinin doğru görünüp görünmediği. Hız sınırı bu adrese göre çalışır.
- Raven Cloud hizmetinin ücreti ve bildirim sınırı. Resmî belgede ikisi de yazmıyor.
