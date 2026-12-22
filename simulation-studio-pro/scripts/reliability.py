"""R3 • Sentetik arşivde iki ayrı grubun gözlenen hizmet ve onarım süreleri.

Saatler ortak başlangıçtan itibaren tam sayıdır. Her ekipman [baş, son)
boyunca hizmette veya teyitli arıza nedeniyle duruştadır. Kapalı iş emrinin
bitişi hizmete dönüş anıdır. İlk olay, gözlem başlangıcından itibaren ölçülür.
"""
import re
from collections import Counter


def _hour(value, limit):
    if type(value) is not int or not 0 <= value <= limit:
        raise ValueError("Saat, dönem sınırları içinde bir doğal sayı olmalıdır.")
    return value


def _row(row, fields, ids, limit):
    if type(row) is not dict or row.keys() != set(fields.split()):
        raise ValueError(f"Beklenen alanlar {fields}")
    key = row["id"]
    if type(key) is not str or not re.fullmatch(r"[A-Z][A-Z0-9-]{0,23}", key) or key in ids:
        raise ValueError("Geçersiz veya tekrarlanan kayıt kimliği.")
    ids.add(key)
    for field, value in row.items():
        if field == "saat" or field.endswith("_saat"):
            _hour(value, limit)


def _equipment(unit, start, limit, ids):
    _row(unit, "id bas_saat son_saat kayit_saat hizmet_saat olaylar", ids, limit)
    begin, end = unit["bas_saat"], unit["son_saat"]
    if not start <= begin < end <= unit["kayit_saat"]:
        raise ValueError("Ekipmanın gözlem veya kayıt zamanı geçersiz.")
    events = unit["olaylar"]
    if type(events) is not list or len(events) > 100:
        raise ValueError("Ekipman başına en çok 100 olay içeren liste gerekir.")
    failures, seen = [], set()
    for event in events:
        kind = event.get("tur") if type(event) is dict else None
        if kind not in ("ariza", "bildirim"):
            raise ValueError("Olay türü ariza veya bildirim olmalıdır.")
        extra = " teyit_saat is_emri" if kind == "ariza" else ""
        _row(event, "id tur saat kayit_saat" + extra, ids, limit)
        at = event["saat"]
        if not begin <= at < end or event["kayit_saat"] < at or (kind, at) in seen:
            raise ValueError("Olay zamanı geçersiz veya olay yinelenmiş.")
        seen.add((kind, at))
        if kind == "bildirim":
            continue
        order = event["is_emri"]
        _row(order, "id bas_saat son_saat kayit_saat", ids, limit)
        repair, back = order["bas_saat"], order["son_saat"]
        if not (event["kayit_saat"] <= event["teyit_saat"] <= repair < back <= end
                and back <= order["kayit_saat"]):
            raise ValueError("Arıza teyidi, onarım veya kapanış zamanı tutarsız.")
        failures.append((at, repair, back))

    failures.sort()
    ready, down, active = begin, 0, 0
    for at, repair, back in failures:
        if at <= ready:
            raise ValueError("Her arıza öncesinde pozitif hizmet süresi gerekir.")
        down += back - at
        active += back - repair
        ready = back
    if unit["hizmet_saat"] + down != end - begin:
        raise ValueError("Hizmet ve duruş toplamı gözlem süresiyle uyuşmuyor.")
    return {
        "id": unit["id"], "maruziyet_saat": unit["hizmet_saat"],
        "durus_saat": down, "onarim_saat": active,
        "ariza": len(failures), "bildirim": len(events) - len(failures),
        "ilk_takip_saat": (failures[0][0] if failures else end) - begin,
    }


def _kaplan_meier(rows):
    # Aynı saatte sansürlenenler o saatin risk kümesindedir.
    failed = Counter(r["ilk_takip_saat"] for r in rows if r["ariza"])
    censored = Counter(r["ilk_takip_saat"] for r in rows if not r["ariza"])
    risk, survival = len(rows), 1.0
    table = []
    for t in sorted(failed.keys() | censored.keys()):
        survival *= (risk - failed[t]) / risk
        table.append({"saat": t, "risk": risk, "ariza": failed[t],
                      "sansur": censored[t], "sagkalim": survival})
        risk -= failed[t] + censored[t]
    return table


def _period(units, start, limit, ids):
    if type(units) is not list or not 1 <= len(units) <= 100:
        raise ValueError("Dönemde 1 ile 100 arasında ekipman gerekir.")
    rows = [_equipment(unit, start, limit, ids) for unit in units]
    totals = {key: sum(row[key] for row in rows) for key in
              ("maruziyet_saat", "durus_saat", "onarim_saat", "ariza", "bildirim")}
    hours, failures = totals["maruziyet_saat"], totals["ariza"]
    first = sum(row["ariza"] > 0 for row in rows)
    return {
        **totals, "bas_saat": start, "son_saat": limit, "ekipman": len(rows),
        "ekipman_detay": rows, "sansur": len(rows) - first, "tekrar": failures - first,
        "ariza_1000_saat": 1000 * failures / hours,
        "mttr_saat": totals["onarim_saat"] / failures if failures else None,
        "kullanilabilirlik": hours / (hours + totals["durus_saat"]),
        "yasam": _kaplan_meier(rows),
    }


def analyze(record: dict) -> dict:
    """İki ayrık sentetik dönemi özetler. Geçersiz kesitte ValueError verir."""
    keys = {"sema", "veri", "kesim_saat", "kontrol_saat", "arsiv", "dis_donem"}
    if (type(record) is not dict or record.keys() != keys
            or record["sema"] != "arsiv-1" or record["veri"] != "sentetik"):
        raise ValueError("Yalnız arsiv-1 şemasında sentetik kesit kabul edilir.")
    end = _hour(record["kontrol_saat"], 1_000_000)
    cut = _hour(record["kesim_saat"], end)
    if not 0 < cut < end:
        raise ValueError("Kesim iki pozitif süreli dönem ayırmalıdır.")
    ids = set()
    base = _period(record["arsiv"], 0, cut, ids)
    check = _period(record["dis_donem"], cut, end, ids)
    return {
        "veri": "sentetik", "saha_onayi": False, **base,
        "dis_donem": check,
        "fark_1000_saat": check["ariza_1000_saat"] - base["ariza_1000_saat"],
        "sinir": "Yalnız gözlenen sentetik dönemler. Tahmin ve uygunluk değerlendirmesi yapılmadı.",
    }
