"""Regression examples at the public command boundary."""
import sys
import json
import tempfile
import unittest
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import lab
import reader
import routing

MIXED = ("1 bin 500", "1 BİN 500", "1bin 500", "bin 500", "bir milyon 500",
         "iki yüz 30", "1 milyon 2 bin 300", "1\u00a0bin\u202f500", "1 saat 20",
         "1 BIN 500", "1 bin, 500", "1 bin\u200b 500", "1 bin ve 500", "1bin500", "1 bin-500")


class TimeNotation(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", "-X", "utf8",
                               ROOT/"scripts"/"lab.py", *args], capture_output=True)

    def test_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)/"süre.csv"
            for duration, cutoff, ok in [("1.000", "1", False), ("1", "1.000", False),
                                         ("1", "1,000", False), ("1 500", "1", False),
                                         ("1000", "1", True), ("1,5 saat", "00:01", True)]:
                with self.subTest(duration=duration, cutoff=cutoff):
                    source.write_text("tür;kimlik;zaman;son;süre;uygun;geçiş;bilgi\n"
                                      "kaynak;A;5;5;;;0;0\n"
                                      f"görev;G;10;;{duration};A;;0\n", encoding="utf8")
                    r = self.cli("kesfet", "--dosya", source, "--yerel-izin",
                                 "--baslangic", "2027-01-01T00:00+03:00", "--kesim", cutoff)
                    self.assertEqual(r.returncode, 0 if ok else 2, r.stderr)
                    if not ok:
                        self.assertFalse(r.stdout)
                    else:
                        self.assertEqual(json.loads(r.stdout)["profile"]["tasks"], 1)

    def test_grouped_text(self):
        for value in ("1 . 500", "1 , 500", "1\u200b500", "1’500", "1. 500", "1 500", "1\u00a0500", "1\u202f500", "1 000 500", "1\t500", "1.000", "1,000", *MIXED):
            msg = f"A’yı {value} dakika erkene al ve görevleri karşılaştır"
            for sub in ("yorumla", "yonlendir", "kesfet"):
                with self.subTest(value=value, sub=sub):
                    a = lab.main([sub, msg] if sub == "yorumla" else [sub, "--amac", msg])
                    p = a if sub == "yorumla" else a.get("profile",a)["taslak"]
                    self.assertTrue(p["inceleme"])
                    for key in ("dakika","birim","hedef","onerilen_erken_dk"):
                        self.assertIsNone(p[key], key)
                    self.assertFalse(p["calistir"] or p["dosya_izni"] or p["kapsamli_izin"])
                    if sub != "yorumla":
                        old = a["intent"] if sub == "yonlendir" else a["profile"]["parsed"]
                        self.assertEqual((old["review"], old["shift"], old["target"]), (True, None, None))
            for sub in ("dene","butce","yuk"):
                with self.subTest(value=value, sub=sub), self.assertRaises(ValueError):
                    lab.main([sub,"--amac",msg])
            with self.subTest(value=value, sub="sor"), self.assertRaises(ValueError):
                lab.main(["sor", "rail", msg])

    def test_legacy_intent(self):
        for num in ("1 . 500", "1 , 500", "1\u200b500", "1’500", "1. 500", "1 500", "1.000", "1,000", *MIXED):
            with self.subTest(num=num):
                p = routing.intent(f"A’yı {num} dakika erkene al ve görevleri karşılaştır")
                self.assertTrue(p["review"])
                self.assertIsNone(p["shift"])
                self.assertIsNone(p["target"])

    def test_valid_names_and_durations(self):
        for name, suffix, duration, expected in (("Kabin", "i", "1500 dakika", 1500),
                                                  ("Onur", "u", "1,5 saat", 90),
                                                  ("Bin", "i", "5 dk", 5)):
            with self.subTest(name=name):
                msg = f"{name}’{suffix} {duration} erkene al ve görevleri karşılaştır"
                p = lab.intent(msg)
                self.assertEqual((p["inceleme"], p["hedef"], p["onerilen_erken_dk"]), (False, name, expected))
                old = routing.intent(msg)
                self.assertEqual((old["review"], old["target"], old["shift"]), (False, name, expected))
        self.assertEqual(routing.intent("Kabin 5 dk erken")["shift"], 5)
        p = lab.intent("Ekip eklemeden beklemeyi 5 dk azalt")
        self.assertEqual((p["inceleme"], p["dakika"], p["yeni_kaynak_yasak"]), (False, 5, True))

    def test_reader(self):
        for raw in ("1.000","1,000","2.000 saat","1,500 saat","1 500","1\u202f500 dk"):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                reader.minutes(raw)
        for raw, expected in (("1,5 saat",90),("1.5 saat",90),("1000",1000),("09:00",540),("1",1)):
            self.assertEqual(reader.minutes(raw),expected)
        self.assertEqual(reader.parse_money("1.000,50 TL",2027)["kurus"],100050)

if __name__ == "__main__":
    unittest.main()
