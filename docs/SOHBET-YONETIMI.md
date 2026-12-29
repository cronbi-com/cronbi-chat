# Sohbet nasıl yönetilir?

Bu rehber sohbetin sahibi ve sohbet yöneticisi içindir. Adres `https://chat.cronbi.com` adresidir.

## Kim ne yapar?

| İş | Sohbetin sahibi | Sohbet yöneticisi | Diğer kişiler |
|---|---|---|---|
| Kanal ya da çalışma alanı açmak | Yapar | Yapamaz | Yapamaz |
| Kanal ya da çalışma alanı silmek | Yapar. Canlı destek görüşmesi olan kanal silinmez. | Yapamaz | Yapamaz |
| Özel yazışma başlatmak | Yapar | Yapamaz | Yapamaz |
| Yeni kişi eklemek | Yapar | Yapar | Yapamaz |
| Kişiyi kanala eklemek ve kanaldan çıkarmak | Yapar | Yapar | Yapamaz |
| Takım kurmak ve üyelerini değiştirmek | Yapar | Yapar | Yapamaz |
| Hesabı kapatmak ve yeniden açmak | Yapar | Yapar | Yapamaz |
| Canlı desteği açmak ve saatini değiştirmek | Yapar | Yapar | Yapamaz |

Özel yazışmanın kuralı şudur:

- Özel yazışmayı yalnız sohbetin sahibi başlatır.
- Sahip yazışmayı başlatınca karşıdaki kişi yanıt verebilir.
- O kişi bundan sonra sahibe istediği zaman yazabilir.
- Diğer kişiler birbirine özel mesaj yazamaz. Kişiler ekli oldukları kanalda yazışır.

Bir kişi kanaldan çıkarılırsa o kanalın konularından da çıkar. Konu, bir mesajın altındaki yazışmadır.

## Yeni kişiyi ekleme

Kişiyi “segika” ya da “thoptan” diye ayrıca tanımlamazsınız. Kişinin kanalı, hangi panele gireceğini belirler.

| Kişiyi bu kanala ekleyin | Kişi sohbeti burada görür |
|---|---|
| Helpdesk alanındaki `segika-crm` | crm.segika.com |
| Helpdesk alanındaki `thoptan-istoc-crm` | istoc.com ve thoptan.com |
| Departmanlar alanındaki `thoptan-marketing-saha` | istoc.com ve thoptan.com |
| Girişimler alanındaki `istoç-thoptan` | istoc.com ve thoptan.com |
| Başka bir kanal | Yalnız chat.cronbi.com |

Adımlar şunlardır:

1. `https://chat.cronbi.com/desk/cronbi-chat-source` adresini açın.
2. “Kişi ekleyin” düğmesine basın. Telefonda bu düğme üç noktalı menüdedir.
3. Kişinin e-posta adresini ve adını yazın.
4. Kişinin gireceği çalışma alanlarını işaretleyin.
5. “Kişiyi ekleyin” düğmesine basın.
6. Raven içinde kanalı açın.
7. Kişiyi kanala ekleyin.

Kişinin panelde de hesabı olmalıdır. İki hesabın e-posta adresi aynı olmalıdır. Kişi panele girince sohbeti orada görür. Panelde yalnız kendi kanallarını görür.

## Yeni bir kanalı panelde açma

Yeni açtığınız kanal önce hiçbir paneli açmaz. Kanalın üyeleri panele sohbet için girsin isterseniz şunları yapın:

1. `https://chat.cronbi.com/desk/cronbi-chat-source` adresini açın.
2. Panelin kaydına girin. Örneğin `segika` kaydını açın.
3. “Giriş kanalları” tablosuna kanalı ekleyin.
4. Kaydı saklayın.
5. Ekranda çıkan adları okuyun. Bu kişiler artık o panelden sohbete girebilir.

## Parola verme

Panelden giren kişi sohbet için parola istemez. `chat.cronbi.com` adresinden giren kişi parola ister.

1. `https://chat.cronbi.com/desk/raven-user` adresini açın.
2. Kişinin kaydına girin.
3. “Parola bağlantısı” düğmesine basın.
4. Bağlantıyı yalnız o kişiye gönderin. Bağlantı bir kez çalışır. Süresi ekranda yazar.

Sohbet yöneticisi bu bağlantıyı yalnız hiç kullanılmamış hesap için alır. Diğer kişilere bağlantıyı sohbetin sahibi verir. Örneğin kişi parolasını unutmuş olabilir. Kişi sohbete önce panelden girmiş de olabilir.

## İşten ayrılanın hesabını kapatma

1. `https://chat.cronbi.com/desk/raven-user` adresini açın.
2. Kişinin kaydına girin.
3. “Hesabı kapatın” düğmesine basın.
4. “Evet” düğmesine basın.

Kişi hemen sohbetten çıkar. Panelden de sohbete giremez. Eski mesajları kalır. Kişi geri dönerse “Hesabı açın” düğmesine basın. Kişi eski kanallarına döner.

Sohbet yöneticisi başka bir yöneticinin hesabını kapatamaz. O hesabı sohbetin sahibi kapatır.

## Takım adıyla seslenme

Mesajda takımın adını yazınca takımın kanaldaki üyeleri bildirim alır. Örneğin `@devs` yazın. `@dev` de aynı takımı çağırır.

- `@` yazınca takım, kişilerle aynı listede çıkar. Adı elle de yazabilirsiniz.
- Bildirim yalnız o kanalın üyesi olan kişilere gider. Takım kimseyi kanala eklemez.
- Mesajda takım adı vurgulu görünür. Takımdaysanız adın yanında “(siz de)” yazar.
- Mesajdaki takım adına basın. Takımın o kanaldaki üyeleri görünür.
- Mesajı yazan kişiye bildirim gitmez.
- Takımdan kimse kanalda değilse ad düz yazı olarak kalır. Bildirim gitmez.
- Mesajı başka kanala iletirseniz takımın o kanaldaki üyeleri de bildirim alır.
- Site ziyaretçisi canlı destekte takım adını görmez.
- Mesajı sonradan düzenleyip takım adı ekleyebilirsiniz. O zaman bildirim sohbetin içindeki listeye düşer. Telefon çalmaz. Kişi adını sonradan eklemek de böyle çalışır.

Takımı sohbet yöneticisi ve sistem yöneticisi değiştirir:

1. `https://chat.cronbi.com/desk/cronbi-chat-team` adresini açın.
2. Yeni takım için “Ekle” düğmesine basın. Var olan takım için takımın adına basın.
3. “Takım adı” alanına tek sözcük yazın. Örneğin `marketer` yazın.
4. İsterseniz “Diğer adlar” alanına aynı takımın diğer adlarını yazın. Adların arasına virgül koyun.
5. “Kişiler” tablosuna üyeleri ekleyin.
6. Kaydı saklayın.

Takımın adı sonradan değişmez. Adı değiştirmek için takımı silin ve yeni takım açın.

İlk takım `devs` takımıdır. Sunucu bu takımı bir kez kurar. Üyeleri yazılım grubundan alır.

## Bildirim alma

1. `https://chat.cronbi.com` adresine girin.
2. “Bildirimleri aç” düğmesine basın.
3. Tarayıcı izin sorarsa izin verin.

Sayfa kapalıyken de bildirim gelir. Bunun için bilgisayarda tarayıcı açık olmalıdır.

iPhone ve iPad için önce şunları yapın:

1. `https://chat.cronbi.com` adresini Safari'de açın.
2. “Paylaş” düğmesine basın. Düğmeyi görmüyorsanız önce “…” düğmesine basın.
3. “Ana Ekrana Ekle” seçeneğine basın. Seçeneği görmüyorsanız önce “Daha Fazla” seçeneğine basın.
4. Sohbeti ana ekrandaki simgeden açın.
5. Yeniden giriş yapın. Ana ekrandaki sohbet, Safari'deki girişinizi bilmez.
6. “Bildirimleri aç” düğmesine basın.

Kişi sohbetten çıkış yaparsa o tarayıcıya bildirim gelmez. Oturumun süresi dolunca da bildirim durur. Kişi yeniden girince bildirim yeniden başlar. Sessize alınan kanal da bildirim göndermez. O kanalda size yanıt verilirse bildirim gelir.

Bildirimi panelden giren kişi de alabilir. O kişi `chat.cronbi.com` adresine parolayla girer ve bildirimi açar.

## Telefonda sohbeti yenileme

Bu özellik sohbeti ana ekrandan açınca çalışır.

1. Sayfanın en üst kısmına parmağınızı koyun.
2. Parmağınızı aşağı çekin.
3. “Bırakın, yenilensin” yazınca parmağınızı kaldırın.

Yeni mesajlar gelir. Açık kanal değişmez. Yarım kalan yazınız silinmez.

Mesaj listesini aşağı çekince eski mesajlar görünür. Bu yüzden mesajların ortasında yenileme başlamaz.

## Dosya gönderme

Bir dosya en çok 25 MB olabilir. Sunucu dosyayı kaydetmeden önce virüs taraması yapar. Dosya kutusunda taramanın sonucu yazar.

Dosyada virüs varsa dosya kaydedilmez. Kutuda “Virüs bulundu, dosya kaydedilmedi” yazar. Bu dosyayı başka yoldan da göndermeyin.

Virüs taramasını DevOps mühendisi açar. Tarama açılmadan önce kutuda sonuç yazmaz.

## Bağlantı önizlemesi

Mesajdaki bağlantının altında önizleme kartı çıkmaz. Bu kural bütün bağlantılar için geçerlidir. Video, harita ve toplantı bağlantıları da buna dahildir.

Bağlantı mesajda durur ve basınca açılır. Yüklenen resimler, dosyalar, alıntılar ve belge kartları görünür.

Kural eski mesajlar için de geçerlidir. Yayın sırasında sunucu onları kendisi düzeltir. Sizin bir şey yapmanız gerekmez.

Mesaj yazılınca sunucu bağlantının sayfasını açmaz. Kanal ayarındaki bağlantı listesi eski resimleri göstermeye devam eder.

Raven'in ayarlarında bağlantı önizlemesi seçeneği durur. Bu seçenek artık bir şeyi değiştirmez.

## Canlı destek görüşmesini silme

Görüşmeler son mesajdan 3 yıl sonra kendiliğinden silinir. Ziyaretçi daha önce silinmesini isterse şunları yapın:

1. Raven'de görüşmeyi bulun.
2. Görüşmenin tarihini not edin.
3. `https://chat.cronbi.com/desk/cronbi-chat-live-conversation` adresini açın.
4. O tarihteki kaydı açın.
5. “Görüşmeyi açın” düğmesiyle doğru görüşme olduğunu denetleyin.
6. “Yazıları silin” düğmesine basın.

Silinen yazılar geri gelmez. Silme tarihi kayıtta kalır. Bu tarih kişisel bilgi içermez.
