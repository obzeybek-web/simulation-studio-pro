"""Dakikalık olay motoru. Standart kütüphane, dış etki yok."""

from collections import Counter, deque
from datetime import datetime, timedelta
from itertools import groupby, product
from math import isfinite, log, sqrt
from random import Random
from re import fullmatch
from time import monotonic


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _int(value):
    return type(value) is int and abs(value) <= 2**53 - 1


def _amount(value):
    return type(value) in (int, float) and 0 <= value <= 2**53 - 1 and isfinite(value)


def _id(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def _minute(value):
    return type(value) is int and 0 <= value <= 10**7


def _ready(ready, keys):
    _check(isinstance(ready, dict) and ready.keys() == keys
           and all(_minute(x) for x in ready.values()),
           "Her kaynak için 0–10000000 arasında tek bir tam hazır olma dakikası gerekli.")


def validate(model):
    """Eksik alanı, çelişkiyi ve karar anından sonraki bilgiyi reddet."""
    _check(isinstance(model, dict) and type(model.get("schema")) is int
           and model["schema"] == 1, "Şema numarası 1 olmalı.")
    _check(_id(model.get("title")) and model.get("kind") in ("rail", "depot", "general")
           and model.get("source") in ("sentetik", "kullanıcı"),
           "Başlık, tür veya veri kaynağı eksik ya da hatalı.")
    stamp = model.get("origin")
    _check(isinstance(stamp, str) and fullmatch(r"\d{4}-\d\d-\d\dT00:00(?::00)?(?:Z|[+-]\d\d:[0-5]\d)", stamp),
           "Başlangıç saat dilimi içeren ISO 8601 gece yarısı olmalı.")
    origin = datetime.fromisoformat(stamp)
    _check(1900 <= origin.year <= 9900, "Başlangıç yılı aralık dışı.")
    cutoff = model.get("cutoff")
    _check(_minute(cutoff), "Geçerli karar dakikası gerekli.")
    keys = set()
    for section in ("resources", "tasks"):
        items = model.get(section)
        _check(isinstance(items, list) and items, f"{section} listesi boş olamaz.")
        seen = set()
        for item in items:
            _check(isinstance(item, dict) and _id(item.get("id")),
                   f"{section} içinde geçerli kimlik gerekli.")
            key = item["id"]
            _check(key not in seen, f"Yinelenen kimlik: {key}")
            seen.add(key)
            _check(_int(item.get("row")) and item["row"] > 0, f"{key}: satır numarası gerekli.")
            _check(_int(item.get("known")) and item["known"] <= cutoff,
                   f"{key}: bilgi zamanı eksik veya karar anından sonra.")
            if section == "resources":
                _check(_minute(item.get("ready")) and _minute(item.get("latest"))
                       and item["ready"] <= item["latest"]
                       and _int(item.get("transfer")) and item["transfer"] >= 0,
                       f"{key}: hazır olma aralığı veya geçiş süresi geçersiz.")
                _check(type(item.get("inferred", False)) is bool
                       and (not item.get("inferred") or item["ready"] < item["latest"]),
                       f"{key}: eksik zaman için açık bir aralık gerekli.")
                keys.add(key)
            else:
                _check(_minute(item.get("at")) and cutoff <= item["at"]
                       and _int(item.get("duration")) and item["duration"] > 0,
                       f"{key}: başlangıç veya süre geçersiz.")
                choices = item.get("eligible")
                _check(isinstance(choices, list) and choices
                       and all(_id(x) and x in keys for x in choices)
                       and len(set(choices)) == len(choices),
                       f"{key}: uygun kaynak listesi eksik, yinelenmiş veya tanımsız.")
    spec = model.get("reserve")
    if spec is not None:
        _check(isinstance(spec, dict) and keys == {"A", "B"} and len(model["tasks"]) == 1
               and model["tasks"][0]["id"] == spec.get("task")
               and set(model["tasks"][0]["eligible"]) == keys,
               "Rezervasyon için tek görev ve uygun A, B kaynakları gerekli.")
        _check(_amount(spec.get("fee")) and _amount(spec.get("loss"))
               and type(spec.get("dual")) is bool, "Ücret, kayıp ve çift rezervasyon izni gerekli.")
        worlds = spec.get("worlds")
        _check(isinstance(worlds, list) and 2 <= len(worlds) <= 800,
               "2–800 rezervasyon dünyası gerekli.")
        for world in worlds:
            _ready(world, keys)
        _check(len(worlds) > 2 or _minute(model["tasks"][0]["at"] + 1),
               "Ortak gecikme için üçüncü rezervasyon dünyası zaman sınırını aşıyor.")


def _matching(options, deadline=None):
    """Artıran yol araması. Aynı anda en fazla sayıda görevi karşıla."""
    owner, assigned = {}, {}
    for start in sorted(options, key=lambda task: (len(options[task]), task)):
        queue = deque([start])
        parent = {}
        while queue:
            if deadline:
                deadline()
            task = queue.popleft()
            for key in options[task]:
                if key in parent:
                    continue
                parent[key] = task
                if key in owner:
                    queue.append(owner[key])
                    continue
                while key is not None:
                    task = parent[key]
                    previous = assigned.get(task)
                    assigned[task] = key
                    owner[key] = task
                    key = previous
                queue.clear()
                break
    return assigned


def _compile(model):
    resources = {r["id"]: r for r in sorted(model["resources"], key=lambda r: r["id"])}
    tasks = sorted(model["tasks"], key=lambda t: (t["at"], t["id"]))
    groups = [(at, list(group)) for at, group in groupby(tasks, key=lambda t: t["at"])]
    return resources, groups


def _events(compiled, ready, allowed=None, deadline=None, *, misses=None, trace=True):
    resources, groups = compiled
    free = {key: value + resources[key]["transfer"] for key, value in ready.items()}
    events = []
    for at, group in groups:
        if deadline:
            deadline()
        # Tek görev ve tek kaynak varsa artıran yol aramasına gerek yok.
        single = len(group) == 1 and len(group[0]["eligible"]) == 1 and allowed is None
        if single:
            only = group[0]["eligible"][0]
        else:
            options = {}
            for task in group:
                usable = (k for k in task["eligible"] if free[k] <= at
                          and (allowed is None or k in allowed))
                options[task["id"]] = sorted(usable, key=lambda k: (free[k], k))
            assigned = _matching(options, deadline)
        for task in group:
            label = task["id"]
            key = (only if free[only] <= at else None) if single else assigned.get(label)
            end = at + task["duration"]
            if key is not None:
                free[key] = end + resources[key]["transfer"]
            elif misses is not None:
                misses[at // 1440] += 1
            if not trace:
                continue
            if key is not None:
                reason = f"{key} uygun ve geçişi tamamladı."
            elif not single and options[label]:
                reason = "Hazır kaynaklar aynı anda başka görevlere atandı."
            elif allowed is not None:
                reason = "Rezervasyon kapsamındaki kaynaklar yetişmedi."
            else:
                reason = "Uygun kaynakların hazır olma veya geçiş süresi dolmadı."
            events.append(dict(at=at, task=label, resource=key, reason=reason, end=end,
                               row=task["row"], resource_row=resources[key]["row"] if key else None,
                               available_again=free[key] if key else None))
    return events


def simulate(model, ready):
    """Verilen gerçekleşmede, rezervasyon kısıtı olmadan görev olaylarını verir."""
    validate(model)
    compiled = _compile(model)
    _ready(ready, set(compiled[0]))
    return _events(compiled, ready)


def _scene(compiled, ready, key, name, deadline, allowed=None, *, misses=None, trace=True):
    if misses is None:
        misses = Counter()
    events = _events(compiled, ready, allowed, deadline, misses=misses, trace=trace)
    return dict(id=key, name=name, ready=ready.copy(), events=events, missed=sum(misses.values()))


def _diff(pair):
    for a, b in zip(pair[0]["events"], pair[1]["events"], strict=True):
        if a["resource"] != b["resource"]:
            return dict(at=a["at"], task=a["task"], base=a["resource"], policy=b["resource"])
    return None


def _reserve(model, compiled, mode, seed, deadline):
    spec = model["reserve"]
    worlds = list(spec["worlds"])
    if len(worlds) == 2:
        worlds.append(dict.fromkeys(("A", "B"), model["tasks"][0]["at"] + 1))
    plans = {"A": ("A",), "B": ("B",)}
    if spec["dual"]:
        plans["A+B"] = ("A", "B")
    rows = []
    for i, ready in enumerate(worlds):
        scenes = {}
        for plan, allowed in plans.items():
            item = _scene(compiled, ready, plan, f"H{i+1} · {plan}", deadline, allowed)
            item.update(reserved=list(allowed), fee=spec["fee"] if plan == "A+B" else 0)
            item["cost"] = item["fee"] + item["missed"] * spec["loss"]
            scenes[plan] = item
        if not i:
            first_scenes = scenes
        rows.append(dict(id=f"H{i+1}", ready=dict(ready), stress=i >= 2,
                         synthetic=i >= len(spec["worlds"]),
                         cost={p: s["cost"] for p, s in scenes.items()},
                         missed={p: s["missed"] for p, s in scenes.items()}))
    means = {p: (rows[0]["cost"][p] + rows[1]["cost"][p]) / 2 for p in plans}
    single = min(("A", "B"), key=means.get)
    threshold = None
    switch = "Çift rezervasyona izin yok. Tekli planların beklenen maliyetini karşılaştır."
    if spec["dual"]:
        threshold = means[single] - spec["loss"] * sum(r["missed"]["A+B"] for r in rows[:2]) / 2
        switch = (f"Ek ücret {threshold:g} altında çift, üstünde tek rezervasyon seç. "
                  "Eşitlikte maliyetler başa baş.")
    order = sorted(plans, key=means.get)
    # Gösterilen ilk dünya değişmez. Öneriyi ve en iyi diğer planı göster.
    # Eşit maliyetli alternatiflerde farklı bir hizmet sonucu gösterene öncelik ver.
    best = order[0]
    other = min(order[1:], key=lambda p: (means[p], first_scenes[p]["missed"] == first_scenes[best]["missed"]))
    order = [best, other]
    pair = [first_scenes[other], first_scenes[best]]
    pair[0]["id"], pair[1]["id"] = "base", "policy"
    decision = dict(text=f"H1 ve H2 eşit ağırlıklı örnekte {order[0]} seç. "
                         f"Ortalama maliyet {means[order[0]]:g}.",
                    alternative=f"{order[1]} için ortalama maliyet {means[order[1]]:g}.",
                    switch=switch,
                    limit="Plan karar anında sabitlenir. Eşit ağırlık temsili. "
                          "H3 ve sonrası yalnız stres testi. İki kaynak da gecikirse ek ücret yine ödenir."
                          if spec["dual"] else "Eşit ağırlık temsili. H3 ve sonrası yalnız stres testi.")
    deadline()
    stats = dict(evaluations=len(plans)*len(rows), seed=seed, worlds=rows, threshold=threshold,
                 objective="İlk iki dünyada eşit ağırlıklı ortalama maliyeti en aza indir.",
                 mean_cost=means, weights=[0.5, 0.5], recommendation=order[0])
    return dict(mode=mode, scenarios=pair, first_diff=_diff(pair), stats=stats,
                decision=decision, counterexample=rows[2])


def _sample(resources, rng):
    return {k: rng.randint(r["ready"], r["latest"]) for k, r in resources.items()}


def _advance(ready, target, shift, cutoff):
    if target is None:
        return ready
    result = ready.copy()
    # Karardan önce hazır olmuş bir kaynağın geçmişini değiştirme.
    result[target] = min(ready[target], max(cutoff, ready[target] - shift))
    return result


def _summary(target, counts, n_tasks):
    n = len(counts)
    return dict(id="base" if target is None else "advance/" + target, target=target,
                mean_missed=sum(counts)/n, any_rate=sum(x > 0 for x in counts)/n,
                miss_rate=sum(counts)/(n*n_tasks), worst=max(counts))


def _accumulate(days, misses, trial):
    # Her gün için yalnız o koşuda açık varsa sayacı güncelle.
    for day, count in misses.items():
        row = days[day]
        row["hits"] += 1
        row["total"] += count
        if trial == 0:
            row["early"] = count
        elif trial == 1:
            row["late"] = count
        else:
            row["sample_hits"] += 1
            row["sample_total"] += count


def _design(mode, design, shift):
    options = {} if design is None else design
    _check(isinstance(options, dict) and options.keys() <= {"grid", "common", "budget", "holdout", "loss"},
           "Deney tasarımı sözlük olmalı ve yalnız tanımlı seçenekleri içermeli.")
    _check(not options or mode == "C", "Deney tasarımı seçenekleri yalnız C modunda kullanılabilir.")
    grid = options.get("grid", [shift])
    common = options.get("common", 0)
    budget = options.get("budget", 20000)
    holdout = options.get("holdout", .2)
    loss = options.get("loss", 1)
    _check(isinstance(grid, list) and 1 <= len(grid) <= 5
           and all(_int(x) and x >= 0 and (design is None or x <= 100000) for x in grid)
           and len(set(grid)) == len(grid), "1–5 farklı tam dakika gerekli (0–100000).")
    _check(_int(common) and 0 <= common <= 100000, "Ortak gecikme 0–100000 tam dakika olmalı.")
    _check(_int(budget) and 20 <= budget <= 20000, "Değerlendirme bütçesi 20–20000 olmalı.")
    _check(_amount(holdout) and .1 <= holdout <= .5, "Teyit payı 0,1–0,5 olmalı.")
    _check(_int(loss) and 1 <= loss <= 10**6, "Görev kaybı 1–1000000 tam puan olmalı.")
    return grid, common, budget, holdout, loss


def _exact_size(resources, limit):
    size = 1
    for r in resources.values():
        size *= r["latest"] - r["ready"] + 1
        if size > limit:
            return 0
    return size


def _worlds(resources, boundaries, seed, n, exact):
    yield from boundaries[:n]
    if n <= 2:
        return
    if exact:
        # Çarpım ancak tamamı bütçeye sığıyorsa oluşturulur.
        ranges = [range(r["ready"], r["latest"]+1) for r in resources.values()]
        for values in product(*ranges):
            world = dict(zip(resources, values))
            if world not in boundaries:
                yield world
    else:
        rng = Random(seed)
        for _ in range(n-2):
            yield _sample(resources, rng)


def run(model, mode="B", seed=42, trials=100, shift=10, target=None, seconds=60, delta=0.0,
        design=None):
    """A tek dünya, B sınırlı tarama, C ayrı tohumlu teyit. Amaç ortalama açığı azaltmak."""
    _check(_amount(seconds) and 0 < seconds <= (600 if mode == "C" else 60), "Süre bütçesi dışında.")
    stop = monotonic() + seconds

    def deadline():
        if monotonic() >= stop:
            raise ValueError("Süre sınırı doldu. Deneme sayısını azaltın veya süreyi artırın.")

    validate(model)
    _check(mode in ("A", "B", "C"), "Mod A, B veya C olmalı.")
    _check(_int(seed) and seed >= 0, "Tohum negatif olmayan tam sayı olmalı.")
    _check(_int(trials) and 1 <= trials <= (20000 if mode == "C" else 200),
           "Deneme sayısı A/B için 1–200, C için 1–20000 arasında olmalı.")
    _check(_int(shift) and shift >= 0 and _amount(delta), "Kaydırma veya karar eşiği geçersiz.")
    grid, common, budget, holdout, loss = _design(mode, design, shift)
    compiled = _compile(model)
    resources, _ = compiled
    _check(target is None or (_id(target) and target in resources), "Hedef kaynak tanımsız.")
    deadline()
    if model.get("reserve") is not None:
        _check(mode != "C" and target is None,
               "Rezervasyon örneği yalnız hedef belirtilmeyen A/B modunu destekler.")
        return _reserve(model, compiled, mode, seed, deadline)

    # Yalnız karar anında bilinen aralıkları ve uygunluğu kullanarak kısa liste hazırla.
    opportunities = dict.fromkeys(resources, 0)
    max_shift = max(grid)
    for task in model["tasks"]:
        for k in task["eligible"]:
            r = resources[k]
            due = task["at"] - r["transfer"]
            if model["cutoff"] <= due < r["latest"] and r["ready"] <= due + max_shift:
                opportunities[k] += 1
    ranked = sorted(resources, key=lambda k: (-opportunities[k], k))
    targets = [target] if target is not None else ranked[:1 if mode == "A" else 11]
    plans = [(None, 0)] + [(key, amount) for key in targets for amount in grid]
    available = budget - (4 if common else 0)
    scan_budget = available - max(2, round(available * holdout)) if mode == "C" else 2400
    n = 1 if mode == "A" else min(trials, scan_budget // len(plans))
    _check(n > 0, "Bütçe tüm adaylar ve teyit için yetersiz. Aday sayısını azaltın.")
    exact = _exact_size(resources, n) if design is not None and mode == "B" else 0
    n = exact or n
    cutoff = model["cutoff"]
    task_count = len(model["tasks"])
    uncertain = any(r["ready"] != r["latest"] for r in resources.values())

    def evaluate(world, plan, misses=None, trace=False):
        deadline()
        key, amount = plan
        ready = _advance(world, key, amount, cutoff)
        label, name = ("base", "Mevcut düzen") if key is None else ("policy", f"{key} en çok {amount} dk erken")
        if not trace:
            if misses is None:
                misses = Counter()
            _events(compiled, ready, deadline=deadline, misses=misses, trace=False)
            return sum(misses.values())
        return _scene(compiled, ready, label, name, deadline, misses=misses, trace=trace)

    records = [[] for _ in range(n)]
    day_sizes = Counter(task["at"] // 1440 for task in model["tasks"])
    boundaries = [{key: r[field] for key, r in resources.items()} for field in ("ready", "latest")]
    summaries = []
    chosen = None
    # Aynı tohumla aynı dünyaları her aday için sırayla üret. Yalnız mevcut
    # düzenin ve o ana kadarki en iyi adayın izleri ile takvimini sakla.
    for j, plan in enumerate(plans):
        totals = {day: dict(hits=0, total=0, early=0, late=0 if n >= 2 else None,
                            sample_hits=0, sample_total=0) for day in day_sizes}
        traces = []
        example = None
        for i, world in enumerate(_worlds(resources, boundaries, seed, n, exact)):
            misses = Counter()
            if i == 0 or (i == 1 and uncertain):
                scene = evaluate(world, plan, misses, trace=True)
                traces.append(scene)
                count = scene["missed"]
            else:
                count = evaluate(world, plan, misses)
            records[i].append(count)
            _accumulate(totals, misses, i)
            if j and count:
                extra = count - records[i][0]
                if example is None or extra > example["extra"]:
                    example = dict(ready=world, base_missed=records[i][0], policy_missed=count,
                                   extra=extra, trial=i+1)
        summary = _summary(plan[0], [row[j] for row in records], task_count)
        if design is not None:
            summary.update(shift=plan[1], mean_loss=summary["mean_missed"] * loss)
            if j and len(grid) > 1:
                summary["id"] += "/" + str(plan[1])
        summaries.append(summary)
        if not j:
            base_traces, base_days = traces, totals
        elif chosen is None or summary["mean_missed"] < summaries[chosen]["mean_missed"]:
            chosen, policy_traces, policy_days, counterexample = j, traces, totals, example
    selected, shift = plans[chosen]
    pair = [base_traces[0], policy_traces[0]]
    late = [base_traces[1], policy_traces[1]] if len(base_traces) == 2 else None
    origin = datetime.fromisoformat(model["origin"]).date()
    daily = [dict(day=day, date=(origin + timedelta(days=day)).isoformat(), tasks=day_sizes[day],
                  base=base_days[day], policy=policy_days[day]) for day in sorted(day_sizes)]
    gain = sum(r[0] - r[chosen] for r in records)/n
    confirmation = None
    lower = gain
    evaluations = n * len(plans)
    stress = None
    if mode == "C":
        # Teyit payı değerlendirme adedi üzerinden. Her yeni dünya iki plan gerektirir.
        fixed = (plans[0], plans[chosen])
        pair_ratio = holdout / (2 * (1 - holdout))
        m = min((available - evaluations)//2, max(1, round(evaluations * pair_ratio)))
        test_seed = seed ^ (1 << 52)
        test_rng = Random(test_seed)
        checks = []
        for _ in range(m):
            world = _sample(resources, test_rng)
            checks.append([evaluate(world, plan) for plan in fixed])
        mean = sum(a-b for a, b in checks)/m
        # Eşleştirilmiş fark [-görev sayısı, görev sayısı] aralığındadır.
        radius = task_count * sqrt(2*log(40)/m) if uncertain else 0
        lower = max(-task_count, mean-radius)
        confirmation = dict(trials=m, seed=test_seed, mean_gain=mean, records=checks,
                            interval=[lower, min(task_count, mean+radius)],
                            method="Hoeffding %95, bağımsız eşlemeli tekrarlar" if uncertain else "Sabit veri")
        evaluations += 2*m
        if common:
            stress = dict(delay=common)
            for label, boundary in zip(("early", "late"), boundaries):
                delayed = {k: value + common for k, value in boundary.items()}
                _ready(delayed, resources.keys())
                stress[label] = [evaluate(delayed, plan) for plan in fixed]
                evaluations += 2
    use = gain > delta and lower > delta
    change = f"{selected} kaynağını en çok {shift} dakika erkene al"
    limit = ("Erkene alma karar anıyla sınırlı. Aynı anda en fazla görev karşılanır. "
             "Gün geneli için en iyi sonuç garanti edilmez. Uygulanabilirlik ayrıca doğrulanmalı.")
    if uncertain:
        limit += " İlk sahneler en erken değerleri kullanır."
        if n >= 2:
            limit += " İkinci deneme en geç değerleri kullanır."
        if exact:
            limit += " Tüm dakika birleşimleri eşit ağırlıkla birer kez sayıldı."
        elif n > 2 or mode == "C":
            limit += (" Rastgele çekilişlerde aralıklardaki tam dakikalar bağımsız ve eşit olasılıklı "
                      "varsayılır. Bu varsayım saha verisiyle doğrulanmadı.")
    if mode != "A" and target is None and len(resources) > len(targets):
        limit += f" İlk hazır oluşla yetişilebilecek ek görev sayısına göre {len(targets)} kaynak tarandı."
    if mode == "C":
        limit += " Teyit alt sınırı " + f"{lower:.4g} görev."
    decision = dict(text=f"{change if use else 'Mevcut düzeni koru'}. "
                         f"Denemelerde ortalama açık azalması {gain:.4g} görev.",
                    alternative="Mevcut düzeni koru." if use else change + ".",
                    switch=f"Ortalama açık azalması {delta:g} görevi aşarsa değiştir."
                           + (" Teyit alt sınırı da aynı eşiği aşmalı." if mode == "C" else ""),
                    limit=limit)
    stats = dict(evaluations=evaluations, seed=seed, trials=n, requested_trials=trials, daily=daily,
                 candidates=summaries, records=records, confirmation=confirmation,
                 objective="Görev başına eşit ağırlıkla ortalama kaçırılan görev sayısını en aza indir.",
                 selected=selected, recommendation=selected if use else None, mean_gain=gain,
                 delta=delta, shift=shift, uncertain=uncertain, excluded=len(resources)-len(targets),
                 inferred=[k for k, r in resources.items() if r.get("inferred")])
    if design is not None:
        sample = sum(r[0] - r[chosen] for r in records[2:]) / (n-2) if n > 2 else None
        other = min((c for i, c in enumerate(summaries) if i and i != chosen),
                    key=lambda c: c["mean_missed"], default=None)
        inference = ("Ayrık eşit ağırlıklı tam sayım." if exact else
                     "Uçları içeren tarama saha beklentisi değildir.")
        if mode == "C":
            inference += (" Taramada sabitlenen aday ve mevcut düzen ayrı tohumlu tek grupta "
                          "karşılaştırıldı. Tek önceden seçilmiş kıyas için çoklu düzeltme gerekmez.")
            stats["objective"] = f"Görev başına {loss} puanla ortalama kayıp puanını en aza indir."
            if common:
                inference += " Ortak gecikme iki uçta ayrı sınandı, ortalamaya katılmadı."
        stats.update(chosen_index=chosen, exact=bool(exact), stress=stress, sample_gain=sample,
                     sensitivity=gain-sample if sample is not None else None,
                     loss_points=loss, runner_up=other, inference=inference)
        decision["limit"] += " " + inference
    deadline()
    return dict(mode=mode, scenarios=pair, stats=stats, decision=decision,
                late_scenarios=late, late_diff=_diff(late) if late else None,
                counterexample=counterexample, first_diff=_diff(pair))
