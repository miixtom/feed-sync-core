import tempfile
import unittest
from pathlib import Path
from notification_memory import Memory

KEY = b"unit-test-key-not-a-real-secret"

class MemoryTests(unittest.TestCase):
    def test_persistence_and_drop(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "state.json"
            memory = Memory(path, KEY, day=100)
            self.assertTrue(memory.eligible("PL", "1413822", 100))
            memory.mark_sent("PL", "1413822", 100)
            memory.save()
            restored = Memory(path, KEY, day=101)
            self.assertFalse(restored.eligible("PL", "1413822", 100))
            self.assertFalse(restored.eligible("PL", "1413822", 98))
            self.assertTrue(restored.eligible("PL", "1413822", 75))
            self.assertTrue(restored.eligible("DE", "1413822", 100))
            self.assertNotIn("1413822", path.read_text())

    def test_expiry(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "state.json"
            memory = Memory(path, KEY, day=100)
            memory.mark_sent("PL", "123", 100)
            memory.save()
            self.assertTrue(Memory(path, KEY, day=107).eligible("PL", "123", 100))

    def test_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "state.json"
            memory = Memory(path, KEY, day=100)
            memory.mark_sent("PL", "123", 100)
            memory.save()
            with self.assertRaises(ValueError):
                Memory(path, b"another-test-key-not-a-secret", day=100)


    def test_observe_only_significant_new_low(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "observations.json"
            memory = Memory(path, KEY, day=100)
            self.assertEqual(memory.observe("PL", "123", None), "unknown")
            self.assertEqual(memory.observe("PL", "123", 100), "new")
            self.assertEqual(memory.observe("PL", "123", 120), "unchanged")
            self.assertEqual(memory.observe("PL", "123", 98), "unchanged")
            memory.save()
            restored = Memory(path, KEY, day=101)
            self.assertEqual(restored.observe("PL", "123", 75), "lower_band")
            self.assertEqual(restored.observe("PL", "123", 75), "unchanged")
            self.assertEqual(restored.observe("DE", "123", 75), "new")

    def test_continuously_seen_offer_retains_low(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "state.json"
            memory = Memory(path, KEY, day=100)
            memory.observe("PL", "123", 100)
            memory.save()
            for day in (106, 112):
                memory = Memory(path, KEY, day=day)
                self.assertEqual(memory.observe("PL", "123", 110), "unchanged")
                memory.save()
            self.assertEqual(Memory(path, KEY, day=113).observe("PL", "123", 75), "lower_band")

if __name__ == "__main__":
    unittest.main()
