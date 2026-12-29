"""atolye_sina: sızıntısızlık, basit yöntemler, yetersiz-veri, hüküm ve yazı-tura."""
import copy
from datetime import date
from pathlib import Path
import random
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
import atolye
import atolye_sina
import atolye_vaka as vaka


class SinaTest(unittest.TestCase):
    def test_kesim_sonrasi_sizmaz(self):
        v1 = vaka.veri_uret()
        kesim = vaka.an(2026, 3, 1)
        v2 = copy.deepcopy(v1)
        v2["filo"].append({"arac": "ARK099", "tur": "TUR_ANA", "bas": kesim + 60, "son": None})
        v2["filo"][0]["son"] = kesim + 1440
        v2["ariza"].append({"arac": "ARK002", "ariza": kesim, "giris": kesim + 60, "donus": kesim + 600, "yer": "YER_ANA"})
        for k in v2["kayit"]:
            if k["gun"] >= vaka.gun(2026, 3, 1):
                k["karsilanan"] = 0
        m1, m2 = atolye.kur(v1, kesim, (2026, 3)), atolye.kur(v2, kesim, (2026, 3))
        self.assertEqual((m1, atolye.kestir(m1), atolye_sina.basit(v1, kesim, m1)), (m2, atolye.kestir(m2), atolye_sina.basit(v2, kesim, m2)))

    def test_basit_elle_ve_cift_dusme_yok(self):
        kesim = vaka.an(2026, 4, 1)
        filo = [{"arac": f"A{i}", "tur": "T1", "bas": vaka.an(2026, 1, 1), "son": None} for i in range(1, 6)]
        ariza = [{"arac": "A1", "ariza": vaka.an(2026, 1, 2, 7) + i * 10080, "giris": vaka.an(2026, 1, 2, 8) + i * 10080, "donus": vaka.an(2026, 1, 2, 11) + i * 10080, "yer": "Y1"} for i in range(10)]
        bakim = [{"arac": "A1", "giris": ariza[0]["ariza"] + 30, "sure": 240, "yer": "Y1"}]
        kayit = [{"gun": vaka.gun(2026, 3, 2) + i, "tur": "T1", "istenen": 5, "karsilanan": 4 if i in (0, 7, 8) else 5} for i in range(10)]
        veri = {"plan": [{"an": vaka.an(2026, 4, 6, 8), "sure": 60, "tur": "T1", "adet": 4}], "filo": filo, "bakim": bakim, "ariza": ariza,
                "yer": [{"secenek": 1, "yer": "Y1", "adet": 1, "ac": 0, "kapa": 0, "gunler": frozenset(range(7))}], "kayit": kayit}
        p_a, p_b, p_c = atolye_sina.basit(veri, kesim, atolye.kur(veri, kesim, (2026, 4)))
        self.assertAlmostEqual(p_a[(6, 0)], (3 + 0.5) / 11)
        self.assertAlmostEqual(p_b[(6, 0)], (2 + 0.5) / 3)
        self.assertEqual(p_c[(6, 0)], 0.0)

    def test_yetersiz_veri_ve_hukum(self):
        temel = vaka.veri_uret()
        v_iki = copy.deepcopy(temel)
        v_iki["plan"] = [p for p in v_iki["plan"] if p["an"] < vaka.an(2026, 3, 1)]
        v_iki["kayit"] = [k for k in v_iki["kayit"] if k["gun"] < vaka.gun(2026, 3, 1)]
        v_az_h = copy.deepcopy(temel)
        v_az_h["plan"] = [p for p in v_az_h["plan"] if date.fromordinal(p["an"] // 1440).day <= 9]
        v_az_k = copy.deepcopy(temel)
        v_az_k["kayit"] = [k for k in v_az_k["kayit"] if vaka.gun(2026, 1, 1) <= k["gun"] < vaka.gun(2026, 4, 1)
                           and (date.fromordinal(k["gun"]).day <= 9 or k["gun"] in (vaka.gun(2026, 1, 31), vaka.gun(2026, 2, 28), vaka.gun(2026, 3, 31)))]
        for ad, v in (("iki_ay", v_iki), ("az_hucre", v_az_h), ("az_kayit", v_az_k)):
            s = atolye_sina.sina(v)
            self.assertEqual((s["hukum"], s["puan"]), ("yetersiz-veri", None), ad)
        self.assertEqual(atolye_sina.hukum([[[1.0, 1.0, 1.0]]] * 3), "yetersiz-veri")
        self.assertEqual(atolye_sina.hukum([[[0.2, 0.2, 0.2], [0.2, 0.2, 0.2]]] * 3), "daha-iyi")
        self.assertEqual(atolye_sina.hukum([[[-0.2, 0.0, 0.0], [-0.2, 0.0, 0.0]]] * 3), "daha-kotu")
        self.assertEqual(atolye_sina.hukum([[[0.3, 0.3, 0.3], [0.3, 0.3, 0.3]]] * 3 + [[[-0.01, -0.01, -0.01], [0.0, 0.0, 0.0]]]), "ayirt-edilemedi")

    def test_yazi_tura_daha_iyi_yok(self):
        temel = vaka.veri_uret()
        temel["plan"] = [p for p in temel["plan"] if p["an"] < vaka.an(2026, 4, 1)]
        temel["kayit"] = [k for k in temel["kayit"] if k["gun"] < vaka.gun(2026, 4, 1)]
        for tohum in range(5):
            r, v = random.Random(100 + tohum), copy.deepcopy(temel)
            for k in v["kayit"]:
                k["karsilanan"] = 4 if r.random() < 0.5 else 5
            self.assertNotEqual(atolye_sina.sina(v)["hukum"], "daha-iyi", tohum)


if __name__ == "__main__":
    unittest.main()
