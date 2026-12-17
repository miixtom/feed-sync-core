import html
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import collector as c
from notification_memory import Memory
from signals import lead_reasons

KEY = b"test-only-lead-key-0123456789"


def deal(**updates):
    item = dict(threadId=1, title="Produkt testowy", price=100, nextBestPrice=120, isExpired=False)
    item.update(updates)
    return item


def result(leads, country="PL"):
    return dict(country=country, ok=True, currency="PLN" if country == "PL" else "EUR",
                base="https://www.pepper.pl" if country == "PL" else "https://www.mydealz.de", leads=leads)


def lead(ident="11", price=140.0, ref=595.0, title="Śniegowce damskie", reasons=("pasmo kursowe + Amazon",)):
    return dict(id=ident, title=title, price=price, ref=ref, reasons=list(reasons))


class Rule(unittest.TestCase):
    def test_reasons(self):
        amazon = {"merchant": {"merchantName": "Amazon"}}
        self.assertEqual(lead_reasons(deal(price=140, nextBestPrice=595, **amazon), "PL"), ["pasmo kursowe + Amazon"])
        self.assertEqual(lead_reasons(deal(price=140, nextBestPrice=595), "PL"), [])  # pasmo bez Amazona
        self.assertEqual(lead_reasons(deal(title="Błąd cenowy: buty"), "PL"), ["słowa błędu ceny"])
        self.assertEqual(lead_reasons(deal(title="Powerbank 65W 2 für 1"), "DE"), ["2 za 1"])
        self.assertEqual(lead_reasons(deal(title="Amazon Warehouse monitor"), "PL"), ["zwroty/powystawowe"])
        self.assertEqual(lead_reasons(deal(price=140, nextBestPrice=595, title="Marka Damen gefüttert"), "PL"),
                         ["pasmo kursowe + tytuł DE"])
        self.assertEqual(lead_reasons(deal(title="Marka Damen gefüttert"), "PL"), [])  # tytuł DE bez pasma
        self.assertEqual(lead_reasons(deal(title="Błąd cenowy", isExpired=True), "PL"), [])
        self.assertEqual(lead_reasons(deal(), "PL"), [])

    def test_collect_attaches_leads(self):
        items = [deal(threadId=7, price=140, nextBestPrice=595, merchant={"merchantName": "Amazon"}), deal(threadId=8)]
        body = '<div data-vue3="' + html.escape(json.dumps(items), quote=True) + '"></div>'
        with patch.object(c, "fetch_page", return_value=(200, body)):
            r = c.collect(("PL", "https://www.pepper.pl", "/nowe", "PLN"))
        self.assertEqual([x["id"] for x in r["leads"]], ["7"])


class Notify(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "state.json"
        self.memory = Memory(self.path, KEY)
        self.sent = []

    def tearDown(self):
        self.dir.cleanup()

    def run_once(self, leads, hour=1000, sender=None, memory=None):
        return c.notify_leads([result(leads)], memory or self.memory, sender or self.sent.append, hour=hour)

    def test_message(self):
        self.run_once([lead()])
        msg = self.sent[0]
        for part in ("trop PL", "Śniegowce damskie", "140", "595", "×4.25", "pasmo kursowe + Amazon",
                     "https://www.pepper.pl/visit/threadmain/11", "nie zweryfikowana"):
            self.assertIn(part, msg)

    def test_each_lead_once_across_runs(self):
        self.assertEqual(self.run_once([lead()])["sent"], 1)
        self.memory.save()
        again = Memory(self.path, KEY)
        self.assertEqual(c.notify_leads([result([lead()])], again, self.sent.append, hour=1001)["sent"], 0)
        self.assertEqual(len(self.sent), 1)
        # wyraźnie niższa cena tego samego wpisu: ponowne powiadomienie
        self.assertEqual(c.notify_leads([result([lead(price=100.0)])], again, self.sent.append, hour=1001)["sent"], 1)

    def test_same_id_in_other_country_is_separate(self):
        counts = c.notify_leads([result([lead()]), result([lead()], "DE")], self.memory, self.sent.append, hour=1)
        self.assertEqual(counts["sent"], 2)

    def test_hourly_limit(self):
        counts = self.run_once([lead(ident=str(i)) for i in range(8)], hour=5)
        self.assertEqual((counts["sent"], counts["limited"]), (5, 3))
        # następna godzina: pozostałe trzy
        counts = self.run_once([lead(ident=str(i)) for i in range(8)], hour=6)
        self.assertEqual((counts["sent"], counts["limited"]), (3, 0))
        self.assertEqual(len(self.sent), 8)

    def test_failed_send_is_retried(self):
        def broken(_):
            raise RuntimeError("telegram down")
        counts = self.run_once([lead()], sender=broken)
        self.assertEqual((counts["sent"], counts["failed"]), (0, 1))
        self.assertEqual(self.run_once([lead()])["sent"], 1)

    def test_failed_results_and_missing_leads(self):
        counts = c.notify_leads([dict(country="PL", ok=False), dict(result([]), leads=None)],
                                self.memory, self.sent.append, hour=1)
        self.assertEqual(counts, dict(sent=0, limited=0, failed=0))


class Main(unittest.TestCase):
    def run_main(self, argv, results, env=None):
        log = io.StringIO()
        with patch("sys.argv", ["collector", *argv]), patch("sys.stdout", new_callable=lambda: log), \
                patch.dict(os.environ, env or {}), \
                patch.object(c, "collect_safe", side_effect=lambda src: results[src[0]]), \
                patch.object(c, "send") as send:
            code = c.main()
        return code, log.getvalue(), send

    def test_logs_only_counts_and_flag_required(self):
        with tempfile.TemporaryDirectory() as d:
            state = str(Path(d) / "s.json")
            res = {"PL": dict(result([lead(title="Tajny tytuł")]), records=1, candidates=[], observations=[]),
                   "DE": dict(result([], "DE"), records=1, candidates=[], observations=[])}
            code, log, send = self.run_main(["--scan-only", "--observe-state", state, "--notify-leads"], res,
                                            {"OBSERVATION_SECRET": "test-only-secret-key"})
            self.assertEqual(code, 0)
            self.assertIn("Leads sent=1 limited=0 failed=0", log)
            self.assertNotIn("Tajny", log)
            self.assertNotIn("threadmain", log)
            send.assert_called_once()
            # bez flagi: brak wysyłki
            code, log, send = self.run_main(["--scan-only", "--observe-state", str(Path(d) / "t.json")], res,
                                            {"OBSERVATION_SECRET": "test-only-secret-key"})
            send.assert_not_called()
            self.assertNotIn("Leads", log)

    def test_flag_requires_observe_state(self):
        with patch("sys.argv", ["collector", "--scan-only", "--notify-leads"]), \
                patch("sys.stderr", new_callable=io.StringIO), self.assertRaises(SystemExit):
            c.main()


if __name__ == "__main__":
    unittest.main()
