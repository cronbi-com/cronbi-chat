from frappe.tests import UnitTestCase

from cronbi_chat.ai import interface


class TestInterface(UnitTestCase):
	def request(self, **overrides):
		values = {
			"quality": "hizli",
			"purpose": "ticket-summary",
			"messages": [
				{"role": "system", "content": "Özetle."},
				{"role": "user", "content": "Müşteri: Fatura adresi yanlış.\nTemsilci: Düzelttik."},
			],
		}
		values.update(overrides)
		return interface.AIRequest(**values)

	def test_unknown_quality_is_refused(self):
		with self.assertRaises(ValueError):
			self.request(quality="en-iyi")

	def test_request_needs_messages(self):
		with self.assertRaises(ValueError):
			self.request(messages=[])

	def test_sample_provider_never_claims_to_be_live(self):
		response = interface.SampleProvider().complete(self.request())

		self.assertFalse(response.live)
		self.assertEqual(response.provider, interface.SAMPLE_PROVIDER)
		self.assertEqual(response.key_label, "")
		self.assertEqual(response.tool_calls, [])
		self.assertEqual(response.usage, {"input_tokens": 0, "output_tokens": 0})
		self.assertTrue(response.text.strip())

	def test_sample_provider_is_deterministic(self):
		first = interface.SampleProvider().complete(self.request())
		second = interface.SampleProvider().complete(self.request())
		self.assertEqual(first.text, second.text)

	def test_default_provider_is_the_sample_until_a_real_one_is_registered(self):
		self.assertIsInstance(interface.get_provider(), interface.SampleProvider)

	def test_response_cannot_carry_a_key(self):
		self.assertNotIn("key", {name for name in interface.AIResponse.__dataclass_fields__ if name != "key_label"})

	def test_label_tells_sample_from_live(self):
		sample = interface.SampleProvider().complete(self.request())
		self.assertEqual(interface.output_label(sample), "Sample output")
		live = interface.AIResponse(text="x", provider="anthropic", model="m", live=True, key_label="A-1")
		self.assertEqual(interface.output_label(live), "AI output")
