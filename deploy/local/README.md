# Yerel kurulum

Bu klasör yerel deneme ortamını kurar. Bu ortam canlı yayın için değildir.

## Ortamda ne var?

| Parça | Sürüm |
|---|---|
| Frappe | 16.68.0 |
| Raven | 3.3.0 |
| cronbi_chat | 0.1.0 |
| Python | 3.14.10 |
| Node.js | 24.22.3 |
| MariaDB | 11.8.9 |
| Redis | 7.4.12 |

Sürümler 23 Aralık 2026 Çarşamba günü çalışan ortamdan okundu.

Proje adı `cronbi-raven` adıdır. Site adı `chat.localhost` adıdır. Adres `http://chat.localhost:8520` adresidir.

## Bilmeniz gerekenler

- Raven 3.3.0, Frappe 16.56.0 ile açılmaz. Frappe 16.68.0 ile açılır.
- İmaj `frappe/erpnext:v16.55.0` imajını taban alır. İmaj derlenirken Frappe 16.68.0 sürümüne yükselir.
- ERPNext bench'ten çıkarılır. Sitede yalnız Frappe, Raven ve cronbi_chat vardır.
- Zamanlayıcı servisi bilerek yoktur. Bu ortamda zamanlanmış iş çalışmaz.
- Bu yüzden Raven'in hatırlatmaları ve ileri tarihli mesajları bu ortamda gönderilmez.
- Parolalar `.env` dosyasındadır. Bu dosya depoya girmez.

## Kurulum adımları

1. Parola dosyasını üretin: `bash deploy/local/ortam-olustur.sh`
2. İmajı derleyin: `docker compose -f deploy/local/compose.yml build`
3. Ortamı başlatın: `docker compose -f deploy/local/compose.yml up -d`
4. Tarayıcıda `http://chat.localhost:8520/raven` adresini açın.

İlk derleme yaklaşık 2 GB disk alanı ister. Derlemeden önce boş alanı ölçün.

## Kanalları kurmak

Kanallar ve üyeler özel bir JSON dosyasından kurulur. Örnek dosya `cronbi_chat/setup/structure.example.json` dosyasıdır.

Gerçek dosyayı `ozel/` klasörüne koyun. Bu klasör depoya girmez.

```bash
docker compose -f deploy/local/compose.yml exec backend bench --site chat.localhost execute cronbi_chat.setup.structure.apply_file --kwargs '{"path": "/home/frappe/frappe-bench/apps/cronbi_chat/ozel/yapi.json"}'
```

Komutu ikinci kez çalıştırmak güvenlidir. İkinci çalıştırma yeni kayıt eklemez.

## Testleri çalıştırmak

```bash
docker compose -f deploy/local/compose.yml exec backend bench --site chat.localhost set-config allow_tests true
```

```bash
docker compose -f deploy/local/compose.yml exec backend bench --site chat.localhost run-tests --app cronbi_chat
```

## Ortamı durdurmak

```bash
docker compose -f deploy/local/compose.yml stop
```
