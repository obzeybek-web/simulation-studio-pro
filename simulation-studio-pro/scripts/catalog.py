"""T14b · Yerel katalog. Dış başvuru hiçbir koşulda kayıt veya çalışma izni vermez."""
from hashlib import sha256
from pathlib import Path

KOK = Path(__file__).resolve().parent
DOSYALAR = {
    "operations.py": "e21e80375b089a814e3d7b5a4f4afda4adf06b4fc944b4afb758c7d2ef7b32d2",
    "reader.py": "1dde2b15734fa2c8713c54f010dacb598831c38ac51e57bd02fd7d06507c0cb1",
}
KIMLIK = {"kimlik": "operations.queue", "surum": "0.3.0", "sema": "queue-1", "birim": "dk"}
ESIK = 0

# A ve B sırasıyla gelir, ikisi de t=0 anında hazırdır. Elle sayılan (iş, başı, sonu).
BEKLENEN = {
    (1, 1, "fifo"):  [("A", 0, 1), ("B", 1, 2)],
    (1, 1, "short"): [("A", 0, 1), ("B", 1, 2)],
    (1, 2, "fifo"):  [("A", 0, 1), ("B", 1, 3)],
    (1, 2, "short"): [("A", 0, 1), ("B", 1, 3)],
    (2, 1, "fifo"):  [("A", 0, 2), ("B", 2, 3)],
    (2, 1, "short"): [("B", 0, 1), ("A", 1, 3)],
    (2, 2, "fifo"):  [("A", 0, 2), ("B", 2, 4)],
    (2, 2, "short"): [("A", 0, 2), ("B", 2, 4)],
}


def basvuru(kayit):
    """Yalnız karantina yanıtı verir. Veri tutmaz, dışarıdan yöntem kabul etmez."""
    neden = ("Dış başvuruya izin yok." if type(kayit) is dict and kayit == KIMLIK
             else "Kimlik, sürüm, şema, birim veya alan uyuşmazlığı.")
    return dict(durum="karantina", izin=False, neden=neden)


def bilesen():
    # Adlar ve özetler uygulamayla gelir. İstekten dosya, modül veya işlev adı alınmaz.
    for ad, beklenen in DOSYALAR.items():
        yol = KOK / ad
        if yol.is_symlink() or sha256(yol.read_bytes()).hexdigest() != beklenen:
            raise ValueError("Kaynak bütünlüğü bozuk.")
    import operations
    import reader
    if (Path(operations.__file__).resolve() != KOK / "operations.py"
            or Path(reader.__file__).resolve() != KOK / "reader.py"
            or operations.reader is not reader):
        raise ValueError("Bileşen veya bağımlılık yerel değil.")
    return operations.queue


def sinama():
    kuyruk = bilesen()
    satirlar = []
    for a in (1, 2):
        for b in (1, 2):
            for kural in ("fifo", "short"):
                beklenen = BEKLENEN[a, b, kural]
                isler = [dict(id=ad, duration=sure, arrival=0, eligible=["R"])
                         for ad, sure in (("A", a), ("B", b))]
                model = dict(schema="queue-1", unit="dk", horizon=4, shifts={"R": [[0, 4]]}, jobs=isler)
                sonuc = kuyruk(model, kural)
                iz = sorted(sonuc["trace"], key=lambda s: s["start"])
                gozlenen = [(s["id"], s["start"], s["end"]) for s in iz]
                if (gozlenen != beklenen or sonuc["completed"] != 2
                        or any(s["resource"] != "R" or s["wait"] != s["start"] for s in iz)):
                    raise ValueError("Aktarım kapalı. Elle hesaplanan iz ile uyuşmuyor.")
                satirlar.append(dict(sureler=[a, b], kural=kural, beklenen=beklenen, gozlenen=gozlenen))
    return dict(evren="R vardiyası [0,4), ufuk 4 dk. A ve B varışı 0, süreleri ayrı ayrı 1 veya 2 dk. "
                       "Giriş sırası A, B. Kurallar fifo ve short.",
                denemeler=satirlar, durum_sayisi=len(satirlar), onceden_belirlenen_esik=ESIK,
                ek_yanlis_karar=0, ust_sinir=0,
                sinir="Üst sınır yalnız bu sekiz sıra ve zaman karşılaştırması için geçerli. Genellenemez.")


def katalog():
    teyit = sinama()
    return dict(**KIMLIK, alan="Tek kaynaklı kesintisiz hizmet kuyruğu",
                alanlar=["schema", "unit", "horizon", "shifts", "jobs"],
                is_alanlari=["id", "arrival", "duration", "eligible"],
                sahip="Simulation Studio Pro yerel projesi", onceki_surum=None,
                izin="Yalnız yerleşik sekiz sentetik durumun bu projede yeniden sınanması.",
                yasak="Yeni veri veya bileşen aktarımı, özel içerik, öğrenilmiş değer, otomatik onay ve yayın.",
                haklar="Yerel proje içi. Dış dağıtım yok.",
                bagimliliklar=["Python 3.12 standart kitaplığı", "reader.py"],
                sha256=DOSYALAR.copy(),
                kabul=dict(kapsam="P1 atıfları önceki bağımlılığa aittir. 0.6.0 okuyucusuyla yalnız sekiz yerleşik durum yeniden sınanır.",
                           onceki_okuyucu_sha256="96127e5fc19e519cc60f8586c35e81af2ff2cf001f7866a4180786c353a675a1",
                           q3_on_muhur_sha256="39345de1235db00aca829843a45f8f174704720c15e3c6aac85efe333a771b31",
                           t15a_sha256="7fdd9aaad9469237a7a59a8a1e31f68274192b6f4d7b26c4c2abd992d660215d"),
                dis_kayit="Karantina. Kayıt eklenemez.", aktarim=teyit)
