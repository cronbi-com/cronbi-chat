# Virüs taraması

Sohbete yüklenen her dosyayı sunucu tarar. Dosya taramadan önce kaydedilmez. Taramayı ClamAV adlı ücretsiz program yapar.

## Kişi ne görür?

| Durum | Dosya kutusundaki yazı | Dosyaya ne olur? |
|---|---|---|
| Tarama sürüyor | “Virüs taraması yapılıyor” | Dosya bekler. |
| Dosya temiz | “Virüs bulunmadı” | Dosya kaydedilir. |
| Dosyada virüs var | “Virüs bulundu, dosya kaydedilmedi” | Dosya kaydedilmez. |
| Tarama programı yanıt vermiyor | “Virüs taraması yapılamadı” | Dosya kaydedilmez. |

Yazı gerçek taramayı gösterir. Tarama programı kurulu değilse bu yazılar çıkmaz. O durumda dosyalar taranmadan kaydedilir.

## Kurulum (DevOps mühendisi)

ClamAV sunucusu sohbet sunucusuyla aynı özel ağda durmalıdır. Program en az 3 GB bellek ister.

1. ClamAV'ı başlatın:

   ```bash
   docker run -d --name clamav --restart unless-stopped --memory 4g -p <özel-ağ-adresi>:3310:3310 -v clamav-db:/var/lib/clamav clamav/clamav-debian:stable
   ```

2. Güvenlik duvarında 3310 numaralı kapıyı yalnız sohbet sunucusuna açın. Bu kapı internete açılmaz. Bağlantı şifresizdir ve parola istemez.
3. Adresi site ayarına yazın:

   ```bash
   bench --site chat.cronbi.com set-config cronbi_chat_clamav <özel-ağ-adresi>:3310
   ```

4. Bağlantıyı denetleyin:

   ```bash
   bench --site chat.cronbi.com execute cronbi_chat.antivirus.tell_state
   ```

Dördüncü adımda şu yanıt gelmelidir: `cronbi_chat: the virus scanner scans every file.`

ClamAV virüs listesini kendisi günceller. Bunun için sunucu internete çıkabilmelidir.

## Tarama programı durursa ne olur?

Yeni dosya yüklenmez. Mesajlar çalışmaya devam eder. Her reddedilen dosya “Error Log” listesine yazılır. Kayıtta dosyanın adı ve yükleyen kişi bulunur.

Taramayı kapatmak isterseniz ayarı boş yazın. Dosyalar o zaman taranmadan kaydedilir:

```bash
bench --site chat.cronbi.com set-config cronbi_chat_clamav ""
```

## Taramanın sınırları

- Program parolalı bir ZIP dosyasının içine bakamaz. Böyle bir dosya da “Virüs bulunmadı” sonucunu alır.
- Program 100 MB'tan büyük bir dosyanın içine bakmaz. Örneğin küçük bir ZIP açılınca 150 MB olabilir. Böyle bir ZIP de “Virüs bulunmadı” sonucunu alır.
- Bir tarama en çok 20 saniye sürer. Süre dolarsa dosya kaydedilmez.
- Tarama kurulmadan önce yüklenen dosyalar kendiliğinden taranmaz.
- Hiçbir virüs programı bütün virüsleri tanımaz.

## En büyük dosya boyutu

Bir dosya en çok 25 MB olabilir. Bu, Frappe'nin hazır ayarıdır. Büyük dosya sunucuyu yavaşlatır ve diski doldurur.

Sistem yöneticisi sınırı Raven ayarlarındaki dosya yükleme bölümünden değiştirir. Sınırı 100 MB üstüne çıkarmayın. ClamAV'ın hazır ayarı da 100 MB'ta durur. Vekil sunucu da en az aynı boyutta isteği geçirmelidir.

Canlı destek ziyaretçisi en çok 10 MB'lık dosyayı görür.
