from frappe.tests import UnitTestCase

from cronbi_chat.bridge import signature

KEY = "test-signing-key"  # noqa: S105 - a made-up value used only in this test
BODY = b'{"event_id": "e-1"}'
SHARED_VECTOR = "v1=76a8864a8d4f3097ea696983caf813af5a69f26b142339da3baf22aee2241376"


class TestSignature(UnitTestCase):
	def test_round_trip(self):
		value = signature.sign(KEY, "a-sirketi", "1700000000", "e-1", BODY)
		self.assertTrue(value.startswith("v1="))
		self.assertTrue(signature.verify(KEY, "a-sirketi", "1700000000", "e-1", BODY, value))

	def test_changed_body_fails(self):
		value = signature.sign(KEY, "a-sirketi", "1700000000", "e-1", BODY)
		self.assertFalse(signature.verify(KEY, "a-sirketi", "1700000000", "e-1", BODY + b" ", value))

	def test_changed_event_id_fails(self):
		value = signature.sign(KEY, "a-sirketi", "1700000000", "e-1", BODY)
		self.assertFalse(signature.verify(KEY, "a-sirketi", "1700000000", "e-2", BODY, value))

	def test_changed_timestamp_fails(self):
		value = signature.sign(KEY, "a-sirketi", "1700000000", "e-1", BODY)
		self.assertFalse(signature.verify(KEY, "a-sirketi", "1700000001", "e-1", BODY, value))

	def test_changed_source_fails(self):
		value = signature.sign(KEY, "a-sirketi", "1700000000", "e-1", BODY)
		self.assertFalse(signature.verify(KEY, "b-sirketi", "1700000000", "e-1", BODY, value))

	def test_non_ascii_signature_fails_without_an_error(self):
		self.assertFalse(signature.verify(KEY, "a-sirketi", "1700000000", "e-1", BODY, "v1=\xff"))

	def test_shared_vector_with_the_crm_side(self):
		# The CRM repository holds the same vector. The two sides must not drift apart.
		value = signature.sign(
			"ornek-imza-anahtari-0123456789abcdef",
			"a-sirketi",
			"1798000000",
			"ornek-1",
			b'{"event_id": "ornek-1", "type": "ticket.created"}',
		)
		self.assertEqual(value, SHARED_VECTOR)

	def test_other_key_fails(self):
		value = signature.sign(KEY, "a-sirketi", "1700000000", "e-1", BODY)
		self.assertFalse(signature.verify("other-key", "a-sirketi", "1700000000", "e-1", BODY, value))

	def test_empty_key_or_signature_fails(self):
		self.assertFalse(signature.verify("", "a-sirketi", "1700000000", "e-1", BODY, "v1=abc"))
		self.assertFalse(signature.verify(KEY, "a-sirketi", "1700000000", "e-1", BODY, ""))

	def test_timestamp_window(self):
		self.assertTrue(signature.timestamp_is_fresh("1000", now=1000 + 299))
		self.assertTrue(signature.timestamp_is_fresh("1000", now=1000 - 299))
		self.assertFalse(signature.timestamp_is_fresh("1000", now=1000 + 301))
		self.assertFalse(signature.timestamp_is_fresh("not-a-number", now=1000))
