# Yayın notu

Bu not, sohbet sitesini canlıya alacak ekip içindir. Bu depodan hiçbir şey canlıya kendiliğinden çıkmaz.

Notta kişi adı yoktur. Görevler rol adıyla yazılmıştır.

## Durum

- Bu uygulama yalnız yerel ortamda denendi.
- Frappe Press üzerinde kurulum denenmedi. Aşağıdaki Press adımları tasarımdır.
- CRM sitelerindeki gönderici ve paneldeki sohbet ekranı yazıldı. İkisi de CRM deposundadır ve yalnız yerelde denendi.
- `chat.cronbi.com` adresinde site yoktu. Bu, 24 Aralık 2026 Perşembe günü denetlendi.

## Roller

| Rol | İşi |
|---|---|
| Yayın sorumlusu | Siteyi Frappe Press ve Jenkins ile kurar ve günceller. |
| DevOps mühendisi | Sunucuyu, ağ ayarını ve güvenliği hazırlar. Sonucu doğrular. |
| Alan adı sorumlusu | DNS kaydını alan adı sağlayıcısında açar. |
| Sohbet yöneticisi | Kişileri Raven'de kanallara ekler ve kanallardan çıkarır. |
| Sistem yöneticisi | Kaynak kayıtlarını sohbet sitesinde, bağlantı ayarlarını CRM sitelerinde girer. |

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

1. DevOps mühendisi sunucu gereksinimlerini ve DNS kaydının değerini hazırlar.
2. Alan adı sorumlusu DNS kaydını açar.
3. Yayın sorumlusu siteyi kurar.
4. Sistem yöneticisi kaynak kayıtlarını ve CRM ayarlarını girer.
5. Sohbet yöneticisi kanallardaki kişileri denetler.
6. DevOps mühendisi sonucu doğrular.

## DNS kaydı

Alan adı sorumlusu şu kaydı açar. Değerleri DevOps mühendisi verir.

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

Komut telefon bildirimini de düzenler. Raven Cloud hesabı yoksa bildirim servisi kapanır. Komut bunu yapmazsa her mesaj bir hata kaydı yazar. Hesap açılırsa “Raven Settings” ekranında servisi yeniden “Raven” yapın.

Sihirbazlar bitmezse sohbet yöneticisi sohbet yerine “izniniz yok” ekranını görür. Bu durum 24 Aralık 2026 Perşembe günü yerelde görüldü. Komut sorunu giderdi.

Bu komutu kişiler sohbete girmeden önce çalıştırın. Komut sitenin saat dilimini değiştirir. Saat dilimi sonradan değişirse kişiler birkaç saat giriş kodu alamayabilir.

Kurulum sırasında uygulama tek oturum için bir OAuth istemcisi açar. Adı “Cronbi Chat SSO” adıdır.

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
- Yönetici grubundaki kişi her kanalın yöneticisi olur. Grup adı `yonetici` adıdır.
- `cronbi_chat_apply_structure` ayarı 0 ise komut bu işi yapmaz.
- Bu akış sıfırdan açılan yerel bir sitede denendi. Frappe Press üzerinde denenmedi.

## Kişiler ve e-posta

- Kanal kurulumu kişilere e-posta göndermez. Kurulum, hesabı hoş geldiniz e-postası olmadan açar.
- Canlıda davet e-postası göndermek ayrı bir karardır. Karar proje sahibindedir.
- Canlıda ilk `bench migrate` komutu listedeki 12 kişinin hesabını açar. Hesapların parolası olmaz.

## Kaynak kayıtları (sistem yöneticisi)

Her CRM sitesi için bir “Cronbi Chat Source” kaydı açın.

1. “Source Key” alanına sitenin kısa adını yazın.
2. “Base URL” alanına sitenin adresini yazın.
3. “Signing Key” alanına en az 32 karakterlik rastgele bir anahtar yazın. Aynı anahtarı CRM sitesine de yazın.
4. “Routes” tablosuna her proje için bir kanal yazın.
5. Tek oturum için “Single Sign-On Enabled” kutusunu işaretleyin.
6. “Allowed Origins” alanına panelin adresini yazın. Örneğin `https://panel.ornek.com`.
7. “Sign-On Channels” tablosuna o sitenin giriş kanallarını yazın.
8. Kaydedince ekrandaki kişi adlarını okuyun. Bu kişiler o panelden sohbete girebilir. Yabancı bir ad varsa kişiyi kanaldan çıkarın.

Önerilen giriş kanalları şunlardır. Son karar proje sahibindedir.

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

Beşinci adımdaki adres, kaynak kaydındaki “Base URL” değeriyle başlamalıdır. Yoksa destek bildirimi durur.

CRM sitesinde `short` kuyruğunun işçisi çalışmalıdır. Bildirimleri bu işçi gönderir.

## Eski sürümden geçen site

Eski sürümde her kaynağın ayrı bir kişi listesi vardı. O liste kalktı.

1. Yayın sorumlusu `bench migrate` komutunu çalıştırır.
2. Komut, giriş kanalı olmayan panelin adını yazar. O panelden kimse giremez.
3. Sistem yöneticisi o kaynağın “Sign-On Channels” tablosunu doldurur.

## Doğrulama (DevOps mühendisi)

| Denetim | Beklenen sonuç |
|---|---|
| Sohbet sitesinin `/api/method/ping` adresi | `pong` yanıtı gelir. |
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

1. Sorun yalnız köprüdeyse sohbet yöneticisi ilgili kaynak kaydında “Enabled” kutusunu kapatır. Bildirimler durur, sohbet çalışmaya devam eder.
2. Sorun yalnız tek oturumdaysa sohbet yöneticisi “Single Sign-On Enabled” kutusunu kapatır. Açık oturumlar sonraki istekte biter.
3. Sorun uygulamanın kendisindeyse yayın sorumlusu uygulamayı önceki sürüme döndürür.
4. Uygulamayı siteden kaldırmak Raven'i ve mesajları silmez. Bu davranışı canlıda denemedim. Önce yedek alın.

## Henüz bilinmeyenler

- Press'in bu depoyu `cronbi_chat` klasörüne kopyalayıp kopyalamadığı.
- Press'in vekil sunucusunun başka adresten gelen canlı bağlantıya (socket) izin verip vermediği.
- Vekil sunucunun arkasında istemci IP adresinin doğru görünüp görünmediği. Hız sınırı bu adrese göre çalışır.
- Telefon bildirimi için Raven Cloud hesabının açılıp açılmayacağı.
