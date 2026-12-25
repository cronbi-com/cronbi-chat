"""Only the chat owner opens channels, workspaces and direct messages. Managers add and remove people.

Acceptance: nobody else can start a private conversation, not with the owner either. Once the owner
has started one, both sides write in it. People talk only in the channels they were added to.
"""

import frappe
from frappe.tests import IntegrationTestCase

from cronbi_chat import owner
from cronbi_chat.bridge.test_receiver import channel_id
from cronbi_chat.setup import structure
from cronbi_chat.setup.test_structure import example_config

OWNER = "yonetici@ornek.test"
MANAGER = "destek2@ornek.test"
MEMBER = "saha1@ornek.test"
OTHER = "gelistirici1@ornek.test"
WORKSPACE = "Test Helpdesk"
RULE = "Only the chat owner|yalnız sohbetin sahibi"


def config_with_manager() -> dict:
	config = example_config()
	return config | {"admins": [OWNER, MANAGER], "owners": [OWNER]}


def is_member(channel: str, user: str) -> bool:
	return bool(frappe.db.exists("Raven Channel Member", {"channel_id": channel, "user_id": user}))


def direct_channel(first: str, second: str) -> str | None:
	pair = {"is_direct_message": 1, "dm_user_1": ["in", [first, second]], "dm_user_2": ["in", [first, second]]}
	return next(
		(row.name for row in frappe.get_all("Raven Channel", pair, ["name", "dm_user_1", "dm_user_2"])
			if {row.dm_user_1, row.dm_user_2} == {first, second}),
		None,
	)


class OwnerTestCase(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		# The site under test may have its real owner already, and Raven caches members of rolled back tests.
		frappe.db.delete("Has Role", {"role": owner.OWNER_ROLE})
		frappe.clear_cache()
		structure.apply(config_with_manager())
		self.channel = channel_id("b-sirketi-crm")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.clear_document_cache("Raven Channel", self.channel)

	def refused(self):
		return self.assertRaisesRegex(frappe.PermissionError, RULE)

	def open_channel(self, **fields):
		return frappe.get_doc(
			{"doctype": "Raven Channel", "workspace": WORKSPACE, "channel_name": "yeni ekip", "type": "Private"}
			| fields
		).insert()


class TestOpening(OwnerTestCase):
	def test_the_owner_opens_a_channel_and_a_workspace(self):
		frappe.set_user(OWNER)
		self.assertTrue(is_member(self.open_channel().name, OWNER))
		workspace = frappe.get_doc({"doctype": "Raven Workspace", "workspace_name": "Yeni Alan", "type": "Private"})
		self.assertTrue(workspace.insert().name)

	def test_nobody_else_opens_a_channel(self):
		for user in (MEMBER, MANAGER):
			frappe.set_user(user)
			for kind in ("Private", "Public", "Open"):
				with self.subTest(user=user, kind=kind), self.assertRaises(frappe.PermissionError):
					self.open_channel(type=kind)

	def test_a_manager_opens_no_workspace(self):
		frappe.set_user(MANAGER)
		with self.refused():
			frappe.get_doc({"doctype": "Raven Workspace", "workspace_name": "Yeni Alan", "type": "Private"}).insert()

	def test_a_manager_deletes_no_channel_and_no_workspace(self):
		for doctype, name in (("Raven Channel", self.channel), ("Raven Workspace", WORKSPACE)):
			with self.subTest(doctype=doctype):
				frappe.set_user(OWNER)
				self.assertTrue(frappe.has_permission(doctype, "delete", name))
				frappe.set_user(MANAGER)
				self.assertTrue(frappe.has_permission(doctype, "write", name))
				with self.assertRaises(frappe.PermissionError):
					frappe.delete_doc(doctype, name)
				self.assertTrue(frappe.db.exists(doctype, name))

	def test_a_reply_thread_is_still_open_to_every_member(self):
		from raven.api.threads import create_thread

		frappe.set_user(MEMBER)
		message = frappe.get_doc(
			{"doctype": "Raven Message", "channel_id": self.channel, "text": "<p>Soru</p>", "message_type": "Text"}
		).insert()
		self.assertTrue(frappe.db.exists("Raven Channel", create_thread(message.name)["thread_id"]))


class TestDirectMessages(OwnerTestCase):
	def start(self, user: str, other: str) -> str:
		from raven.api.raven_channel import create_direct_message_channel

		frappe.set_user(user)
		return create_direct_message_channel(other)

	def write(self, user: str, channel: str):
		frappe.set_user(user)
		return frappe.get_doc(
			{"doctype": "Raven Message", "channel_id": channel, "text": "<p>Merhaba</p>", "message_type": "Text"}
		).insert()

	def test_nobody_else_starts_one_not_even_with_the_owner(self):
		for user, other in ((MEMBER, OTHER), (MEMBER, OWNER), (MANAGER, MEMBER), (MANAGER, OWNER)):
			with self.subTest(user=user, other=other):
				with self.refused():
					self.start(user, other)
				self.assertIsNone(direct_channel(user, other))

	def test_after_the_owner_started_it_both_sides_write(self):
		channel = self.start(OWNER, MEMBER)
		self.assertTrue(self.write(OWNER, channel).name)
		self.assertEqual(self.start(MEMBER, OWNER), channel)
		self.assertTrue(self.write(MEMBER, channel).name)
		frappe.set_user(OTHER)
		self.assertFalse(frappe.has_permission("Raven Channel", "read", channel))

	def test_notes_to_oneself_stay_possible(self):
		self.assertTrue(self.start(MEMBER, MEMBER))

	def test_flags_sent_by_a_browser_do_not_open_a_way_around(self):
		frappe.set_user(MEMBER)
		for flags in (
			{"is_direct_message": 1, "is_self_message": 1},
			{"is_direct_message": 1, "is_thread": 1},
			{"is_self_message": 1, "is_thread": 1},
			{"is_direct_message": 1, "is_dm_thread": 1},
			{"is_dm_thread": 1},
		):
			with self.subTest(flags=flags), self.assertRaises(frappe.PermissionError):
				frappe.get_doc(
					{"doctype": "Raven Channel", "channel_name": f"{MEMBER} _ {OTHER}", "type": "Private"} | flags
				).insert()

	def test_a_flag_written_as_text_opens_nothing(self):
		"""`"0"` is true for Python and false for the database. Raven lets a thread carry the name of a message."""
		for user in (MEMBER, MANAGER):
			frappe.set_user(user)
			message = frappe.get_doc(
				{"doctype": "Raven Message", "channel_id": self.channel, "text": "<p>Soru</p>", "message_type": "Text"}
			).insert()
			for flags in ({"is_thread": "0"}, {"is_dm_thread": "0", "is_thread": "0"}):
				for kind in ("Private", "Open"):
					with self.subTest(user=user, flags=flags, kind=kind), self.refused():
						self.open_channel(type=kind, channel_name=message.name, **flags)
			with self.subTest(user=user), self.refused():
				self.open_channel(channel_name=f"{user} _ {user}", type="Open", is_direct_message="0")

	def test_what_stays_free_is_never_open_to_everybody(self):
		frappe.set_user(MEMBER)
		for fields in ({"channel_name": f"{MEMBER} _ {MEMBER}", "is_self_message": 1}, {"is_thread": 1}):
			with self.subTest(fields=fields), self.assertRaises(frappe.PermissionError):
				self.open_channel(type="Open", **fields)
		message = frappe.get_doc(
			{"doctype": "Raven Message", "channel_id": self.channel, "text": "<p>Soru</p>", "message_type": "Text"}
		).insert()
		thread = self.open_channel(channel_name=message.name, is_thread=1, type="Open")
		self.assertEqual(frappe.db.get_value("Raven Channel", thread.name, "type"), "Private")

	def test_a_note_to_oneself_never_becomes_a_conversation(self):
		frappe.set_user(MEMBER)
		for flag in (1, "1"):
			with self.subTest(flag=flag):
				frappe.db.delete("Raven Channel", {"dm_user_1": MEMBER, "dm_user_2": MEMBER})
				note = self.open_channel(
					channel_name=f"{MEMBER} _ {MEMBER}", is_direct_message=flag, dm_user_1=MEMBER, dm_user_2=OTHER
				)
				stored = frappe.db.get_value("Raven Channel", note.name, ["dm_user_1", "dm_user_2"])
				self.assertEqual(stored, (MEMBER, MEMBER))
				with self.assertRaises(frappe.PermissionError):
					frappe.get_doc(
						{"doctype": "Raven Channel Member", "channel_id": note.name, "user_id": OTHER}
					).insert(ignore_permissions=True)
				for change in ({"dm_user_2": OTHER}, {"dm_user_2": OTHER, "is_direct_message": "1"}):
					doc = frappe.get_doc("Raven Channel", note.name).update(change)
					try:
						doc.save(ignore_permissions=True)
					except (frappe.PermissionError, frappe.ValidationError):
						pass
					self.assertEqual(frappe.db.get_value("Raven Channel", note.name, "dm_user_2"), MEMBER)

	def test_a_bot_may_write_to_a_person(self):
		bot = frappe.get_doc({"doctype": "Raven Bot", "bot_name": "Yazma Denemesi"}).insert(ignore_permissions=True)
		frappe.set_user(MEMBER)
		self.assertTrue(bot.create_direct_message_channel(OTHER))


class TestPeopleOfAChannel(OwnerTestCase):
	def add(self, actor: str, user: str, channel: str | None = None):
		from raven.api.raven_channel_member import add_channel_members

		frappe.set_user(actor)
		add_channel_members(channel or self.channel, [user])

	def remove(self, actor: str, user: str):
		from raven.api.raven_channel_member import remove_channel_member

		frappe.set_user(actor)
		remove_channel_member(user, self.channel)

	def test_owner_and_manager_add_and_remove_anybody_in_every_channel(self):
		for actor in (OWNER, MANAGER):
			with self.subTest(actor=actor):
				self.add(actor, "destek1@ornek.test")
				self.assertTrue(is_member(self.channel, "destek1@ornek.test"))
				self.remove(actor, "destek1@ornek.test")
				self.assertFalse(is_member(self.channel, "destek1@ornek.test"))

	def test_an_ordinary_member_adds_and_removes_nobody(self):
		with self.assertRaisesRegex(frappe.PermissionError, "Only a chat manager can add|yalnız sohbet yöneticisi"):
			self.add(MEMBER, "destek1@ornek.test")
		with self.assertRaises(frappe.PermissionError):
			self.remove(MEMBER, MANAGER)

	def test_nobody_joins_an_open_channel_alone(self):
		frappe.set_user(OWNER)
		channel = frappe.get_doc(
			{"doctype": "Raven Channel", "workspace": WORKSPACE, "channel_name": "herkese acik", "type": "Public"}
		).insert()
		frappe.set_user(MEMBER)
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc({"doctype": "Raven Channel Member", "channel_id": channel.name, "user_id": MEMBER}).insert()


	def thread(self, user: str) -> str:
		from raven.api.threads import create_thread

		frappe.set_user(user)
		message = frappe.get_doc(
			{"doctype": "Raven Message", "channel_id": self.channel, "text": "<p>Soru</p>", "message_type": "Text"}
		).insert()
		return create_thread(message.name)["thread_id"]

	def test_a_thread_holds_people_of_its_channel_only(self):
		"""Otherwise a thread would be a private conversation with anybody of the workspace."""
		thread = self.thread(MEMBER)
		with self.assertRaisesRegex(frappe.PermissionError, "people of the channel|kanaldaki kişiler"):
			frappe.get_doc(
				{"doctype": "Raven Channel Member", "channel_id": thread, "user_id": "destek1@ornek.test"}
			).insert(ignore_permissions=True)
		frappe.get_doc({"doctype": "Raven Channel Member", "channel_id": thread, "user_id": MANAGER}).insert(
			ignore_permissions=True
		)

	def test_whoever_is_taken_out_of_a_channel_is_out_of_its_threads(self):
		thread = self.thread(MEMBER)
		self.assertTrue(is_member(thread, MEMBER))
		self.remove(OWNER, MEMBER)
		self.assertFalse(is_member(thread, MEMBER))

	def test_nobody_moves_the_own_membership_into_a_conversation_of_others(self):
		"""Raven lets everybody edit the own membership record."""
		from raven.api.raven_channel import create_direct_message_channel

		frappe.set_user(OWNER)
		private = create_direct_message_channel(OTHER)
		thread = self.thread(MANAGER)
		for user, target in ((MEMBER, private), (MANAGER, private), (OTHER, thread)):
			own = frappe.db.get_value("Raven Channel Member", {"user_id": user, "channel_id": ["!=", target]})
			frappe.set_user(user)
			row = frappe.get_doc("Raven Channel Member", own)
			row.channel_id = target
			with self.subTest(user=user, target=target), self.assertRaises(frappe.PermissionError):
				row.save()
			frappe.set_user("Administrator")
			self.assertFalse(user != OTHER and is_member(target, user))

	def test_only_a_manager_opens_a_private_channel_to_everybody(self):
		"""Raven makes the oldest member the admin when the last admin leaves."""
		frappe.db.set_value("Raven Channel Member", {"channel_id": self.channel, "user_id": MEMBER}, "is_admin", 1)
		frappe.cache.delete_value(f"raven:channel_members:{self.channel}")
		frappe.set_user(MEMBER)
		doc = frappe.get_doc("Raven Channel", self.channel)
		doc.type = "Open"
		with self.assertRaises(frappe.PermissionError):
			doc.save()

	def test_a_channel_never_turns_into_a_direct_message(self):
		for user in (MANAGER, OWNER):
			frappe.set_user(user)
			doc = frappe.get_doc("Raven Channel", self.channel)
			doc.is_direct_message = 1
			doc.channel_name = f"{user} _ {MEMBER}"
			with self.subTest(user=user), self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
				doc.save()


class TestTheRole(OwnerTestCase):
	def test_a_closed_account_is_no_owner(self):
		frappe.db.delete("Has Role", {"role": owner.OWNER_ROLE})
		frappe.clear_cache()
		frappe.db.set_value("User", OWNER, "enabled", 0)
		owner.ensure_owner([OWNER, MANAGER])
		self.assertIn(owner.OWNER_ROLE, frappe.get_roles(MANAGER))
		self.assertFalse(frappe.db.exists("Has Role", {"parent": OWNER, "role": owner.OWNER_ROLE}))

	def test_a_list_without_an_owner_makes_no_manager_the_owner(self):
		self.assertEqual(structure.build_plan(config_with_manager() | {"owners": []}).owners, [])
		self.assertEqual(structure.build_plan(example_config()).owners, structure.build_plan(example_config()).admins)

	def test_only_the_owner_carries_it(self):
		self.assertIn(owner.OWNER_ROLE, frappe.get_roles(OWNER))
		self.assertNotIn(owner.OWNER_ROLE, frappe.get_roles(MANAGER))
		self.assertIn("Raven Admin", frappe.get_roles(MANAGER))

	def test_a_site_that_lost_its_owner_gets_one_again(self):
		frappe.db.delete("Has Role", {"role": owner.OWNER_ROLE})
		frappe.clear_cache()
		structure.apply(config_with_manager(), only_new=True)
		self.assertIn(owner.OWNER_ROLE, frappe.get_roles(OWNER))

	def test_an_owner_chosen_on_the_site_is_kept(self):
		frappe.db.delete("Has Role", {"role": owner.OWNER_ROLE})
		frappe.clear_cache()
		frappe.get_doc("User", MANAGER).add_roles(owner.OWNER_ROLE)
		structure.apply(config_with_manager(), only_new=True)
		self.assertNotIn(owner.OWNER_ROLE, frappe.get_roles(OWNER))

	def test_new_workspaces_show_the_new_channel_button_to_admins_only(self):
		config = config_with_manager()
		config["workspaces"].append({"name": "Test Yeni Alan", "channels": []})
		structure.apply(config)
		self.assertEqual(
			frappe.db.get_value("Raven Workspace", "Test Yeni Alan", "only_admins_can_create_channels"), 1
		)
