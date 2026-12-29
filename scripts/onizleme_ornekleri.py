"""`onizleme-denetimi.mjs` için uydurma mesajlar yazar. Yalnız yerel deneme sitesi içindir.

Çalıştırma (bench'in `sites` klasöründe):
    ../env/bin/python ../apps/cronbi_chat/scripts/onizleme_ornekleri.py chat.localhost

Son satır denetime verilecek değerleri yazar. Hiçbir adrese istek gitmez: önizleme kaydı elle yazılır.
"""

import json
import sys

import frappe
from frappe.utils.password import update_password
from raven.api.threads import create_thread


def _kur():
	frappe.set_user("Administrator")
	kisi, parola, alan = "onizleme@ornek.test", frappe.generate_hash(length=20), "Onizleme"
	adres = "https://ornek.test/gorev/1"
	video = "https://www.youtube.com/watch?v=abcdefghijk"
	metin = f'<p>Görev <b>ORNEK-1</b> için yeni yorum: <a href="{adres}">{adres}</a></p>'
	if not frappe.db.exists("User", kisi):
		frappe.get_doc(
			{"doctype": "User", "email": kisi, "first_name": "Ada", "last_name": "Örnek",
				"send_welcome_email": 0, "roles": [{"role": rol} for rol in ("Raven User", "Raven Admin", "Cronbi Chat Owner")]}
		).insert()  # fmt: skip
	update_password(kisi, parola)
	frappe.db.delete("Raven Link Preview", {"url": adres})
	frappe.get_doc(
		{"doctype": "Raven Link Preview", "url": adres, "provider": "Other", "status": "Fetched",
			"title": "Örnek tanıtım başlığı", "description": "Örnek tanıtım yazısı", "site_name": "ornek.test",
			"image": "/assets/frappe/images/frappe-framework-logo.png", "image_width": 1200, "image_height": 630}
	).insert(ignore_permissions=True)  # fmt: skip
	frappe.db.commit()

	frappe.set_user(kisi)
	if not frappe.db.exists("Raven Workspace", alan):
		frappe.get_doc({"doctype": "Raven Workspace", "workspace_name": alan, "type": "Private"}).insert()
	kanal = frappe.get_doc(
		{"doctype": "Raven Channel", "workspace": alan, "type": "Private",
			"channel_name": f"onizleme-{frappe.generate_hash(length=6)}"}
	).insert()  # fmt: skip

	def yaz(kanal_adi=kanal.name, **alanlar):
		return frappe.get_doc(
			{
				"doctype": "Raven Message",
				"channel_id": kanal_adi,
				"message_type": "Text",
				"text": metin,
				**alanlar,
			}
		).insert()

	# Bu kural gelmeden önce yazılmış mesajlar. Alanı veritabanında eski hâline döndürüyoruz.
	eski = [yaz(), yaz(text=f'<p>Video: <a href="{video}">{video}</a></p>')]
	yanit = yaz(text="<p>Bu bir yanıttır.</p>", is_reply=1, linked_message=eski[0].name)
	belge = yaz(text="<p>Belge kartı</p>", link_doctype="User", link_document=kisi)

	resim = frappe.get_doc(
		{"doctype": "File", "file_name": "ornek-resim.png", "is_private": 1,
			"content": open(frappe.get_app_path("frappe", "public", "images", "frappe-framework-logo.png"), "rb").read()}
	).insert()  # fmt: skip
	yuklenen = yaz(message_type="Image", text=metin, file=resim.file_url, image_width=400, image_height=200)

	kok = yaz(text="<p>Konu dizisinin ilk mesajı</p>")
	konu = create_thread(kok.name)["thread_id"]
	dizide = yaz(konu)

	frappe.set_user("Administrator")
	if not frappe.db.exists("Raven Bot", "Örnek Bot"):
		frappe.get_doc({"doctype": "Raven Bot", "bot_name": "Örnek Bot"}).insert()
	bot = frappe.get_doc("Raven Bot", "Örnek Bot").send_message(kanal.name, metin)

	frappe.db.set_value(
		"Raven Message",
		{"name": ("in", [m.name for m in eski])},
		"hide_link_preview",
		0,
		update_modified=False,
	)
	frappe.db.commit()
	print(
		"ORNEK=" + json.dumps(
			{"kisi": kisi, "parola": parola, "alan": alan, "kanal": kanal.name, "konu": konu, "adres": adres,
				"eski": eski[0].name, "video": eski[1].name, "yanit": yanit.name, "belge": belge.name,
				"resim": yuklenen.name, "dizide": dizide.name, "bot": bot}
		)
	)  # fmt: skip


if __name__ == "__main__":
	site = sys.argv[1]
	if not site.endswith(".localhost"):
		raise SystemExit("Yalnız yerel deneme sitesinde çalışır.")
	frappe.init(site)
	frappe.connect()
	_kur()
