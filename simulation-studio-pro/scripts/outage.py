"""Y3 sentetik planlarında tek bir kaynağın geçici kapasite kaybı."""

import site_plan
from horizon import gerekli


def matrix(site):
    """Doğrulanmış planların her yılı için devredeki kaynakları ve açıkları getir."""
    result = site_plan.calculate(site)
    plans = {}
    fields = ("yil", "gun", "talep", "normal", "ortak", "kapasite", "butce_ok")
    for code, plan in result["planlar"].items():
        years = []
        for row in plan["yillar"]:
            resources = site_plan.capacity(site, row["kademe"], plan["dagitim"])
            year = {key: row[key] for key in fields}
            year.update(kaynak=resources, dar=row["dar"].copy())
            years.append(year)
        plans[code] = years
    return dict(kaynaklar=site_plan.LABELS.copy(), limit=site["sinir"],
                ortak_gun=site["ortak_gun"], planlar=plans,
                secim=result["en_iyi"], saha_onayi=False)


def evaluate(data, plan, year, resource, days, loss, common):
    """Seçili takvim yılının başında kesinti uygula. Tam kapanma için loss=None."""
    gerekli(type(data) is dict and type(data.get("planlar")) is dict,
            "Plan matrisi gerekli.")
    gerekli(type(plan) is str and plan in data["planlar"], "Plan kodu geçersiz.")
    gerekli(type(year) is int, "Takvim yılı tam sayı olmalı.")
    row = next((r for r in data["planlar"][plan] if r["yil"] == year), None)
    gerekli(row is not None, "Yıl plan döneminin dışında.")
    gerekli(type(resource) is str and resource in row["kaynak"], "Kaynak kodu geçersiz.")
    gerekli(type(days) is int and 0 <= days <= row["gun"],
            "Kesinti süresi sıfır ile yılın gün sayısı arasında bir tam sayı olmalı.")
    gerekli(loss is None or (type(loss) is int and 0 <= loss <= 10000),
            "Kapasite kaybı 0–10000 arası bir tam sayı veya tam kapanma olmalı.")
    gerekli(type(common) is bool, "Ortak kesinti seçimi mantıksal değer olmalı.")

    # Sıfır gün seçilse de kesinti sırasındaki varsayımsal kapasiteyi göster.
    resources = row["kaynak"].copy()
    resources[resource] = 0 if loss is None else max(0, resources[resource] - loss)
    ceiling = min(resources.values())
    common_days = data["ortak_gun"] if common else 0
    before = row["ortak"] if common else row["normal"]
    limit = data["limit"]

    def annual(duration):
        # Kesintinin kapsadığı günleri temel hesaptan çıkarıp aynı günleri
        # yeni tavanla hesapla. Ortak kayıp, iki hesapta da sistem düzeyindedir.
        overlap = min(duration, common_days)
        old = site_plan.loss(row["talep"], row["kapasite"], duration, overlap)
        new = site_plan.loss(row["talep"], ceiling, duration, overlap)
        return before + new - old

    # Süre uzadıkça açık azalamaz. Başlangıç uygunsuzsa alt uç -1 kalır.
    lower, upper = -1, row["gun"] + 1
    while upper - lower > 1:
        middle = (lower + upper) // 2
        if annual(middle) <= limit:
            lower = middle
        else:
            upper = middle

    after = annual(days)
    return dict(once=before, sonra=after, ek=after - before,
                kalan=resources[resource], tavan=ceiling,
                dar=[key for key, value in resources.items() if value == ceiling],
                sinir_ici=after <= limit, ortak_kesisim=min(days, common_days),
                azami_gun=lower)
