"""One name after @ calls a whole team.

Acceptance: a team member hears of the message exactly as if the person was mentioned, and only
in a channel the person is in. A team never opens a channel and never says who is outside of it.
"""

import json
from unittest.mock import patch

import frappe
from bs4 import BeautifulSoup

from cronbi_chat import teams
from cronbi_chat.live import messages
from cronbi_chat.push import sender
from cronbi_chat.push.test_push import PushTestCase
from cronbi_chat.setup import migrate
from cronbi_chat.sso import guard
from cronbi_chat.test_owner import MANAGER, MEMBER, OTHER, OWNER, WORKSPACE, OwnerTestCase, is_member

TEAM = "ekip"


def new_team(name=TEAM, aliases="ek, takım", members=(MANAGER, MEMBER, OTHER)):
	return frappe.get_doc(
		{"doctype": "Cronbi Chat Team", "team_name": name, "aliases": aliases,
			"members": [{"user": user} for user in members]}
	)  # fmt: skip


def heard(message) -> list[str]:
	return sorted(frappe.get_all("Raven Mention", {"parent": message.name}, pluck="user"))


def marked(message) -> list[str]:
	soup = BeautifulSoup(frappe.db.get_value("Raven Message", message.name, "text"), "html.parser")
	return [span.get_text() for span in soup.find_all("span", attrs={"data-type": "teamMention", "data-id": TEAM})]


class TeamTestCase(PushTestCase):
	"""The channel has the owner, the manager and the member. The other person is in the team only."""

	def setUp(self):
		super().setUp()
		frappe.db.delete("Cronbi Chat Team")
		frappe.db.delete("Cronbi Chat Team Member")
		new_team().insert()

	def write(self, text: str, user: str = OWNER, **values):
		return self.message(user, text=text, **values)

	def edit(self, message, text: str) -> list[str]:
		"""Saves the new text. Returns the people whose open page was told."""
		frappe.set_user(message.owner)
		with patch.object(frappe, "publish_realtime") as publish:
			doc = frappe.get_doc("Raven Message", message.name)
			doc.text = text
			doc.save()
		frappe.set_user("Administrator")
		return sorted(call.kwargs["user"] for call in publish.call_args_list if call.args[0] == "raven_mention")


class TestWhoHears(TeamTestCase):
	def test_every_team_member_in_the_channel_is_mentioned_once(self):
		message = self.write("<p>@ekip bakar mısınız</p>")
		self.assertEqual(heard(message), [MANAGER, MEMBER])
		self.assertEqual(marked(message), ["@ekip"])

	def test_the_notifications_of_raven_show_the_message(self):
		from raven.api.notifications import get_notifications, get_unread_notification_message_ids

		message = self.write("<p>@ekip</p>")
		frappe.set_user(MEMBER)
		self.assertIn(message.name, get_unread_notification_message_ids())
		self.assertIn(message.name, [row["message_id"] for row in get_notifications("mention")])
		for user in (OTHER, OWNER):
			frappe.set_user(user)
			self.assertNotIn(message.name, get_unread_notification_message_ids())

	def test_an_open_page_is_told_at_once(self):
		with patch.object(frappe, "publish_realtime") as publish:
			message = self.write("<p>@ekip</p>")
		told = [call for call in publish.call_args_list if call.args[0] == "raven_mention"]
		self.assertEqual(sorted(call.kwargs["user"] for call in told), [MANAGER, MEMBER])
		self.assertTrue(all(call.args[1]["message_id"] == message.name for call in told))
		self.assertTrue(all(call.kwargs["after_commit"] for call in told))

	def test_phone_and_browser_treat_it_as_a_personal_mention(self):
		"""Raven's phone service groups people by these rows. A muted channel still lets a mention through."""
		from raven.notification import group_push_recipients
		from raven.utils import get_channel_members

		row = frappe.get_doc("Raven Channel Member", {"channel_id": self.channel, "user_id": MEMBER})
		row.db_set("muted", 1)
		frappe.clear_cache()
		channel = frappe.get_doc("Raven Channel", self.channel)
		quiet, call = self.write("<p>Merhaba</p>"), self.write("<p>@ekip</p>")
		self.assertNotIn(MEMBER, sender.recipients(quiet))
		_replied, mentioned, _others = group_push_recipients(call, channel, get_channel_members(self.channel))
		self.assertEqual(sorted(mentioned), [MANAGER, MEMBER])
		browser, outside = self.browser(MEMBER), self.browser(OTHER)
		urls = [sent.args[0] for sent in self.deliver(call)]
		self.assertEqual(urls.count(browser), 1)
		self.assertNotIn(outside, urls)

	def test_somebody_outside_the_channel_stays_outside(self):
		message = self.write("<p>@ekip</p>")
		self.assertNotIn(OTHER, heard(message))
		self.assertFalse(is_member(self.channel, OTHER))
		self.assertNotIn(OTHER, sender.recipients(message))

	def test_the_writer_and_a_closed_account_hear_nothing(self):
		self.assertEqual(heard(self.write("<p>@ekip</p>", user=MEMBER)), [MANAGER])
		frappe.db.set_value("Raven User", MANAGER, "enabled", 0)
		frappe.clear_cache()
		self.assertEqual(heard(self.write("<p>@ekip</p>")), [MEMBER])

	def test_nobody_hears_twice(self):
		new_team("saha", "", [MEMBER]).insert()
		person = f'<span data-type="userMention" data-id="{MEMBER}" data-label="Derya">@Derya</span>'
		message = self.write(f"<p>{person} @ekip @ek @saha</p>")
		self.assertEqual(heard(message), [MANAGER, MEMBER])

	def test_a_team_with_nobody_here_stays_plain_text(self):
		new_team("uzak", "", [OTHER]).insert()
		message = self.write("<p>@uzak bakar mısınız</p>")
		self.assertEqual(heard(message), [])
		self.assertNotIn("teamMention", message.text)

	def test_a_bot_and_a_visitor_call_no_team(self):
		frappe.get_doc({"doctype": "Raven Bot", "bot_name": "Takım Deneme"}).insert(ignore_permissions=True)
		bot = frappe.db.get_value("Raven Bot", {"bot_name": "Takım Deneme"}, "raven_user")
		text = messages.visitor_html("@ekip bakın", "Ziyaretçi")
		message = self.write(text, is_bot_message=1, bot=bot)
		self.assertEqual((heard(message), marked(message)), ([], []))

	def test_a_fault_here_never_stops_a_message(self):
		person = f'<span data-type="userMention" data-id="{MEMBER}">@Derya</span>'
		with patch.object(teams, "names", side_effect=RuntimeError):
			message = self.write(f"<p>{person} @ekip</p>")
		self.assertEqual(heard(message), [MEMBER])

	def test_a_broken_transaction_is_not_hidden(self):
		"""After a deadlock the database has already undone the work. Only Frappe may handle that."""
		with patch.object(teams, "names", side_effect=frappe.QueryDeadlockError):
			with self.assertRaises(frappe.QueryDeadlockError):
				self.write("<p>@ekip</p>")

	def test_a_forwarded_message_calls_like_a_personal_mention(self):
		self.assertEqual(heard(self.write("<p>@ekip</p>", is_forwarded=1)), [MANAGER, MEMBER])

	def test_a_reply_in_a_thread_calls_the_people_of_the_channel(self):
		from raven.api.threads import create_thread

		root = self.write("<p>Soru</p>")
		frappe.set_user(OWNER)
		thread = create_thread(root.name)["thread_id"]
		self.assertFalse(is_member(thread, MEMBER))
		reply = self.write("<p>@ekip</p>", channel=thread)
		self.assertEqual(heard(reply), [MANAGER, MEMBER])
		self.assertTrue(is_member(thread, MEMBER))
		self.assertFalse(is_member(thread, OTHER))
		self.assertIn(MEMBER, sender.recipients(reply))


class TestText(TeamTestCase):
	def test_what_counts_as_the_name_of_a_team(self):
		for text, found in {
			"@ekip": ["@ekip"],
			"@EKİP bakın": ["@EKİP"],
			"@Ekip, bakın": ["@Ekip"],
			"@ekip'e sordum": ["@ekip"],
			"(@ek)": ["@ek"],
			"@TAKIM.": ["@TAKIM"],
			"＠ekip": ["＠ekip"],
			"@ekip ve @ek": ["@ekip", "@ek"],
			"ali@ekip": [],
			"ali@ekip.com": [],
			"@ekip.com": [],
			"@ekip/paket": [],
			"https://ornek.test/@ekip": [],
			"@@ekip": [],
			"@ekipler": [],
			"@ekip-2": [],
			"@ekip2": [],
			"ekip": [],
			"@yok": [],
		}.items():
			with self.subTest(text=text):
				message = self.write(f"<p>{text}</p>")
				self.assertEqual(marked(message), found)
				self.assertEqual(bool(heard(message)), bool(found))

	def test_code_links_and_other_mentions_call_no_team(self):
		for html in (
			"<p><code>@ekip</code></p>",
			"<pre><code>x = 1\n@ekip\ndef y(): pass</code></pre>",
			'<p><a href="mailto:x@ornek.test">@ekip</a></p>',
			f'<p><span data-type="channelMention" data-id="{self.channel}">@ekip</span></p>',
		):
			with self.subTest(html=html):
				message = self.write(html)
				self.assertEqual((heard(message), marked(message)), ([], []))

	def test_the_rest_of_the_message_stays_as_it_was(self):
		message = self.write("<p>5 &lt; 6 &amp; <strong>@ekip</strong><br/>iki</p><ul><li><p>üç</p></li></ul>")
		text = frappe.db.get_value("Raven Message", message.name, "text")
		self.assertEqual(
			text.replace('<span data-id="ekip" data-type="teamMention">', "")
			.replace('<span data-type="teamMention" data-id="ekip">', "")
			.replace("</span>", ""),
			"<p>5 &lt; 6 &amp; <strong>@ekip</strong><br>iki</p><ul><li><p>üç</p></li></ul>",
		)
		self.assertEqual(message.content, "5 < 6 & @ekip iki üç")

	def test_a_forged_mark_calls_nobody(self):
		message = self.write('<p><span data-type="teamMention" data-id="ekip">@Derya</span> x@y</p>')
		self.assertEqual((heard(message), marked(message)), ([], []))

	def test_a_visitor_never_sees_the_name_of_a_team(self):
		text = self.write("<p>Merhaba @ekip bakacak</p>").text
		self.assertEqual("".join(part["text"] for part in messages.to_parts(text)), "Merhaba bakacak")

	def test_a_visitor_never_sees_a_name_that_called_nobody(self):
		"""Nobody of the team is here, only the writer is, or the name stands in code or in a link."""
		new_team("uzak", "uz", [OTHER]).insert()
		new_team("yalniz", "", [OWNER]).insert()
		known = teams.names()
		for text, shown in {
			"<p>Merhaba @uzak bakacak</p>": "Merhaba bakacak",
			"<p>Merhaba @UZ bakacak</p>": "Merhaba bakacak",
			"<p>Merhaba @yalniz bakacak</p>": "Merhaba bakacak",
			"<p>Merhaba <code>@ekip</code> bakacak</p>": "Merhaba bakacak",
			'<p>Merhaba <a href="https://ornek.test">@ekip</a> bakacak</p>': "Merhaba bakacak",
			"<p>Yazın: ali@ekip.com ya da @ornek_hesap</p>": "Yazın: ali@ekip.com ya da @ornek_hesap",
		}.items():
			with self.subTest(text=text):
				saved = self.write(text).text
				self.assertEqual("".join(part["text"] for part in messages.to_parts(saved, team_names=known)), shown)

	def test_a_team_in_front_of_a_note_leaves_it_a_note(self):
		for html in (self.write("<p>@ekip not: indirim yok</p>").text, "<p>@yok-1, @ekip not: x</p>"):
			self.assertTrue(messages.is_note(html), html)
		for html in ("<p>@ekipnot: x</p>", "<p>@ekip bir not: x</p>"):
			self.assertFalse(messages.is_note(html), html)


class TestEdit(TeamTestCase):
	def test_a_team_added_later_is_told(self):
		message = self.write("<p>Merhaba</p>")
		self.assertEqual(self.edit(message, "<p>Merhaba @ekip</p>"), [MANAGER, MEMBER])
		self.assertEqual(heard(message), [MANAGER, MEMBER])

	def test_a_team_that_was_there_is_not_told_again(self):
		message = self.write("<p>@ekip bakın</p>")
		frappe.db.set_value("Raven Mention", {"parent": message.name, "user": MEMBER}, "is_read", 1)
		rows = frappe.get_all("Raven Mention", {"parent": message.name}, ["name", "user", "is_read"], order_by="user")
		# Raven's editor does not know the mark and sends back plain text.
		for text in ("<p>@ekip lütfen bakın</p>", "<p>Yine @ek ve @ekip</p>", message.text):
			with self.subTest(text=text):
				self.assertEqual(self.edit(message, text), [])
				self.assertEqual(
					frappe.get_all("Raven Mention", {"parent": message.name}, ["name", "user", "is_read"], order_by="user"),
					rows,
				)
				self.assertTrue(marked(message))

	def test_only_the_new_team_is_told(self):
		new_team("saha", "", [MEMBER]).insert()
		message = self.write("<p>@saha</p>")
		self.assertEqual(self.edit(message, "<p>@saha @ekip</p>"), [MANAGER])
		self.assertEqual(heard(message), [MANAGER, MEMBER])

	def test_somebody_who_joined_since_is_not_told_by_an_edit(self):
		message = self.write("<p>@ekip</p>")
		team = frappe.get_doc("Cronbi Chat Team", TEAM)
		team.append("members", {"user": OWNER})
		team.save()
		frappe.get_doc({"doctype": "Raven Channel Member", "channel_id": self.channel, "user_id": OTHER}).insert()
		self.assertEqual(self.edit(message, "<p>@ekip bakın</p>"), [])
		self.assertEqual(heard(message), [MANAGER, MEMBER])

	def test_a_second_team_does_not_call_the_first_one_again(self):
		new_team("saha", "", [MEMBER]).insert()
		message = self.write("<p>@ekip</p>")
		frappe.get_doc({"doctype": "Raven Channel Member", "channel_id": self.channel, "user_id": OTHER}).insert()
		self.assertEqual(self.edit(message, "<p>@ekip @saha</p>"), [])
		self.assertEqual(heard(message), [MANAGER, MEMBER])

	def test_a_text_that_called_nobody_is_not_marked_by_an_edit(self):
		new_team("uzak", "", [OTHER]).insert()
		message = self.write("<p>@uzak</p>")
		frappe.get_doc({"doctype": "Raven Channel Member", "channel_id": self.channel, "user_id": OTHER}).insert()
		self.assertEqual(self.edit(message, "<p>@uzak bakın</p>"), [])
		self.assertNotIn("teamMention", frappe.db.get_value("Raven Message", message.name, "text"))

	def test_a_removed_team_takes_its_notifications_away_and_leaves_the_others(self):
		new_team("saha", "", [MEMBER]).insert()
		message = self.write("<p>@saha @ekip</p>")
		self.edit(message, "<p>@saha</p>")
		self.assertEqual(heard(message), [MEMBER])
		self.edit(message, "<p>Boş</p>")
		self.assertEqual(heard(message), [])

	def test_a_person_stays_when_only_the_personal_mention_goes(self):
		person = f'<span data-type="userMention" data-id="{MEMBER}">@Derya</span>'
		message = self.write(f"<p>{person} @ekip</p>")
		self.assertEqual(self.edit(message, "<p>@ekip</p>"), [])
		self.assertEqual(heard(message), [MANAGER, MEMBER])
		self.assertEqual(self.edit(message, f"<p>{person}</p>"), [])
		self.assertEqual(heard(message), [MEMBER])

	def test_a_save_after_the_team_is_gone_keeps_the_notifications(self):
		message = self.write("<p>@ekip</p>")
		frappe.delete_doc("Cronbi Chat Team", TEAM)
		self.edit(message, message.text)
		self.assertEqual(heard(message), [MANAGER, MEMBER])

	def test_a_visitor_does_not_see_the_name_of_a_team_that_is_gone(self):
		message = self.write("<p>Merhaba @ek bakacak</p>")
		frappe.delete_doc("Cronbi Chat Team", TEAM)
		for text in (message.text, "<p>Merhaba @ek bakacak</p>"):
			with self.subTest(text=text):
				self.edit(message, text)
				saved = frappe.db.get_value("Raven Message", message.name, "text")
				shown = messages.to_parts(saved, team_names=teams.names())
				self.assertEqual("".join(part["text"] for part in shown), "Merhaba bakacak")

	def test_a_team_added_later_brings_its_people_into_the_thread(self):
		"""Raven lists a mention in a thread only for the people of the thread, and adds them only to a new message."""
		from raven.api.notifications import get_unread_notification_message_ids
		from raven.api.threads import create_thread

		root = self.write("<p>Soru</p>")
		frappe.set_user(OWNER)
		thread = create_thread(root.name)["thread_id"]
		reply = self.write("<p>Merhaba</p>", channel=thread)
		self.assertFalse(is_member(thread, MEMBER))
		self.edit(reply, "<p>Merhaba @ekip</p>")
		self.assertTrue(is_member(thread, MEMBER))
		self.assertFalse(is_member(thread, OTHER))
		frappe.set_user(MEMBER)
		self.assertIn(reply.name, get_unread_notification_message_ids())

	def test_a_fault_in_an_edit_takes_no_notification_away(self):
		message = self.write("<p>@ekip</p>")
		with patch.object(teams, "names", side_effect=RuntimeError):
			self.edit(message, "<p>@ekip bakın</p>")
		self.assertEqual(heard(message), [MANAGER, MEMBER])


class TestTeamList(TeamTestCase):
	def ask(self, user: str, channel: str | None = None) -> dict:
		frappe.set_user(user)
		answer = teams.of_channel(channel)
		frappe.set_user("Administrator")
		return answer

	def test_the_list_holds_only_people_of_the_channel(self):
		answer = self.ask(MEMBER, self.channel)
		self.assertEqual([team["name"] for team in answer["teams"]], [TEAM])
		team = answer["teams"][0]
		self.assertEqual(team["aliases"], ["ek", "takım"])
		self.assertEqual(sorted(team["people"]), ["Derya Saha", "Ege Destek"])
		self.assertEqual(answer["mine"], [TEAM])
		text = json.dumps(answer, ensure_ascii=False)
		self.assertNotIn("@", text)
		self.assertNotIn("Ada Geliştirici", text)
		self.assertTrue(team["me"])
		owner = self.ask(OWNER, self.channel)
		self.assertEqual((owner["mine"], owner["teams"][0]["me"]), ([], False))

	def test_somebody_who_only_reads_a_public_channel_is_not_called(self):
		frappe.db.set_value("Raven Channel", self.channel, "type", "Public")
		workspace = frappe.db.get_value("Raven Channel", self.channel, "workspace")
		if not frappe.db.exists("Raven Workspace Member", {"workspace": workspace, "user": OTHER}):
			frappe.get_doc({"doctype": "Raven Workspace Member", "workspace": workspace, "user": OTHER}).insert()
		frappe.clear_cache()
		answer = self.ask(OTHER, self.channel)
		self.assertEqual((answer["mine"], answer["teams"][0]["me"]), ([TEAM], False))

	def test_a_team_with_nobody_in_the_channel_is_not_named(self):
		new_team("uzak", "", [OTHER]).insert()
		self.assertNotIn("uzak", json.dumps(self.ask(MEMBER, self.channel)))

	def test_somebody_outside_learns_nothing_about_a_channel(self):
		for channel in (self.channel, "yok-boyle-kanal", None):
			self.assertEqual(self.ask(OTHER, channel), {"teams": [], "mine": [TEAM]})

	def test_a_thread_has_the_teams_of_its_channel(self):
		from raven.api.threads import create_thread

		root = self.write("<p>Soru</p>")
		frappe.set_user(OWNER)
		thread = create_thread(root.name)["thread_id"]
		self.assertEqual(self.ask(OWNER, thread), self.ask(OWNER, self.channel))

	def test_a_guest_gets_nothing_and_a_panel_may_ask(self):
		with self.assertRaises(frappe.PermissionError):
			self.ask("Guest", self.channel)
		self.assertTrue(guard.ALLOWED_PATH.fullmatch("/api/method/cronbi_chat.teams.of_channel"))


class TestManaging(TeamTestCase):
	def test_a_chat_manager_makes_a_team_and_others_cannot(self):
		frappe.set_user(MANAGER)
		self.assertEqual(new_team(" @marketer ", "@pazarlama,saha  pazarlama").insert().name, "marketer")
		self.assertEqual(frappe.db.get_value("Cronbi Chat Team", "marketer", "aliases"), "pazarlama, saha")
		frappe.set_user(MEMBER)
		with self.assertRaises(frappe.PermissionError):
			new_team("baska", "").insert()
		self.assertFalse(frappe.has_permission("Cronbi Chat Team", "read"))

	def test_two_teams_never_share_a_name(self):
		for name, aliases in (("EKİP", ""), ("yeni", "ekip"), ("yeni", "TAKIM"), ("ek", "")):
			with self.subTest(name=name, aliases=aliases), self.assertRaises(frappe.ValidationError):
				new_team(name, aliases).insert()

	def test_a_name_is_one_word(self):
		for name in ("iki kelime", "a@b", "<b>", "x/y", "-x", "a" * 41, "@"):
			with self.subTest(name=name), self.assertRaises(frappe.ValidationError):
				new_team(name, "").insert()

	def test_a_deleted_person_leaves_the_team(self):
		self.assertIn("Cronbi Chat Team", frappe.get_hooks("ignore_links_on_delete"))
		teams.forget_person(frappe._dict(name=OTHER))
		frappe.get_doc("Cronbi Chat Team", TEAM).save()
		self.assertEqual(teams.members_of([TEAM])[TEAM], {MANAGER, MEMBER})


class TestFirstTeams(OwnerTestCase):
	TEAMS = [{"name": "ilk", "aliases": ["il"], "group": "yazilim"}]
	PEOPLE = [
		{"email": OTHER, "full_name": "Ada", "groups": ["yazilim"]},
		{"email": MEMBER, "full_name": "Derya", "groups": ["saha"]},
	]

	def test_the_first_team_comes_from_a_group_once(self):
		migrate.make_first_teams(self.TEAMS, self.PEOPLE)
		team = frappe.get_doc("Cronbi Chat Team", "ilk")
		self.assertEqual(([row.user for row in team.members], team.aliases), ([OTHER], "il"))
		frappe.delete_doc("Cronbi Chat Team", "ilk")
		migrate.make_first_teams(self.TEAMS, self.PEOPLE)
		self.assertFalse(frappe.db.exists("Cronbi Chat Team", "ilk"))

	def test_a_group_without_people_and_a_name_in_use_make_no_team(self):
		migrate.make_first_teams(self.TEAMS, [])
		self.assertFalse(frappe.db.exists("Cronbi Chat Team", "ilk"))
		new_team("baska", "il", [MEMBER]).insert()
		migrate.make_first_teams(self.TEAMS, self.PEOPLE)
		self.assertFalse(frappe.db.exists("Cronbi Chat Team", "ilk"))

	def test_a_fault_in_a_team_leaves_the_channels(self):
		structure = {"workspaces": [], "teams": self.TEAMS}
		with (
			patch.object(migrate.structure_setup, "apply", return_value=dict.fromkeys(migrate.COUNTED, 0)),
			patch.object(migrate, "make_first_teams", side_effect=RuntimeError),
			patch.object(frappe, "log_error") as log,
		):
			self.assertEqual(migrate.apply(structure, None)["status"], "applied")
		log.assert_called_once()

	def test_the_committed_team_names_a_known_group(self):
		structure = migrate.committed_structure()
		self.assertEqual([(team["name"], team["aliases"]) for team in structure["teams"]], [("devs", ["dev"])])
		self.assertEqual(migrate.structure_problems(structure), [])
		broken = structure | {"teams": [{"name": "x", "group": "yok-boyle"}]}
		self.assertEqual(len(migrate.structure_problems(broken)), 1)
		for team in ({"name": "iki kelime"}, {"name": "x", "aliases": ["a b"]}):
			broken = structure | {"teams": [team | {"group": "yazilim"}]}
			self.assertEqual(len(migrate.structure_problems(broken)), 1, team)


class TestRavenIsAsWeKnowIt(OwnerTestCase):
	"""These fail when a new Raven changes what the teams stand on. Read them before widening the version."""

	def test_the_mention_table_and_the_order_of_the_hooks(self):
		from raven.raven_messaging.doctype.raven_message.raven_message import RavenMessage

		self.assertTrue(callable(RavenMessage.before_validate) and callable(RavenMessage.extract_mentions))
		fields = {field.fieldname for field in frappe.get_meta("Raven Mention").fields}
		self.assertEqual(fields, {"user", "is_read"})
		self.assertEqual(frappe.get_meta("Raven Message").get_field("mentions").options, "Raven Mention")

	def test_raven_still_has_no_team_mention_of_its_own(self):
		import raven

		root = frappe.get_app_path("raven")
		self.assertEqual(raven.__version__.split(".")[:2], ["3", "3"])
		with open(f"{root}/raven_messaging/doctype/raven_message/raven_message.py", encoding="utf-8") as handle:
			source = handle.read()
		self.assertIn('"data-type": "userMention"', source)
		self.assertNotIn("teamMention", source)
		self.assertTrue(frappe.db.exists("Raven Workspace", WORKSPACE))
