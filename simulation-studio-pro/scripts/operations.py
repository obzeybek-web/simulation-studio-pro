"""Gözlem ufku, tekil kaynak takvimleri ve öncelik kuralı bulunan yerel kuyruk."""
from pathlib import Path
import hashlib
import re
import reader
from reader import check


def number(x):
    return type(x) is int and 0 <= x <= 10**7


def label(x):
    return isinstance(x, str) and re.fullmatch(r"[\w][\w. /()-]{0,47}", x) is not None


def validate(model):
    check(type(model) is dict and set(model) == {"schema", "unit", "horizon", "shifts", "jobs"}
          and model["schema"] == "queue-1" and model["unit"] == "dk", "ŞEMA · queue-1 ve dk gerekli.")
    shifts, jobs = model["shifts"], model["jobs"]
    check(number(model["horizon"]) and model["horizon"] > 0, "ZAMAN · Ufuk geçersiz.")
    check(isinstance(shifts, dict) and 0 < len(shifts) <= 50, "VARDİYA · Kaynaklar eksik.")
    for key, slots in shifts.items():
        check(label(key) and type(slots) is list and 0 < len(slots) <= 366, "VARDİYA · Ad veya aralık eksik.")
        last = 0
        for s in slots:
            check(type(s) is list and len(s) == 2 and all(map(number, s)) and last <= s[0] < s[1],
                  "VARDİYA · Sıralı ve çakışmayan zamanlar gerekli.")
            last = s[1]
    check(type(jobs) is list and 0 < len(jobs) <= 500, "BOYUT · 1–500 iş gerekli.")
    found = set()
    for j in jobs:
        check(type(j) is dict and set(j) == {"id","arrival","duration","eligible"},
              "ŞEMA · İş alanları eksik veya fazla.")
        check(label(j["id"]) and j["id"] not in found, "KİMLİK · İş kimliği geçersiz.")
        found.add(j["id"])
        check(number(j["arrival"]) and number(j["duration"]) and j["duration"] > 0,
              "ZAMAN · Varış veya süre hatalı.")
        keys = j["eligible"]
        check(type(keys) is list and 0 < len(keys) <= len(shifts)
              and all(label(k) and k in shifts for k in keys) and len(keys) == len(set(keys)),
              "UYGUNLUK · Uygun tekil kaynakları doğrulayın.")


def queue(model, policy):
    """Takvimi bilen, yalnız gelmiş işleri gören, kesintisiz hizmet veren açgözlü kural."""
    validate(model)
    check(policy in ("fifo","short"), "Öncelik kuralı belirsiz.")
    stop = model["horizon"]
    shifts = model["shifts"]
    release = dict.fromkeys(shifts, 0)
    cursor = dict.fromkeys(shifts, 0)
    incoming = sorted([(j["arrival"], i, j) for i,j in enumerate(model["jobs"],1)
                       if j["arrival"] < stop])
    pending, starts = [], []
    def order(item):
        a, row, j = item
        return (j["duration"] if policy=="short" else 0, a, row)
    t = 0
    while t < stop:
        while incoming and incoming[0][0] <= t:
            pending.append(incoming.pop(0))
        available, future = {}, []
        if incoming:
            future.append(incoming[0][0])
        for k, slots in shifts.items():
            while cursor[k] < len(slots) and slots[cursor[k]][1] <= t:
                cursor[k] += 1
            if cursor[k] == len(slots):
                continue
            begin, end = slots[cursor[k]]
            if begin > t:
                future.append(begin)
            elif release[k] > t:
                future.append(release[k])
            else:
                available[k] = end
                future.append(end)
        for item in sorted(pending, key=order):
            arrival, row, j = item
            end = t+j["duration"]
            k = min((k for k in j["eligible"] if available.get(k,-1) >= end), default=None)
            if k is None:
                continue
            starts.append(dict(id=j["id"], row=row, arrival=arrival, start=t, end=end,
                               resource=k, wait=t-arrival, state="çıktı" if end<=stop else "işlemde"))
            release[k] = end
            del available[k]
            pending.remove(item)
            future.append(end)
        if not future:
            break
        t = min(future)
    waiting = [dict(id=j["id"],row=i,arrival=a,wait=stop-a,state="bekliyor") for a,i,j in pending]
    n = sum(j["arrival"] < stop for j in model["jobs"])
    done = sum(s["end"] <= stop for s in starts)
    active = len(starts)-done
    check(n == done+active+len(waiting), "DENGE · İş sayısı tutarsız.")
    trace = sorted(starts+waiting, key=lambda it: it["row"])
    return dict(rule=policy, arrivals=n, completed=done, active=active, waiting=len(waiting),
                not_yet=len(model["jobs"])-n, wait_sum=sum(r["wait"] for r in trace),
                max_wait=max((r["wait"] for r in trace), default=0), trace=trace)


def read(path, allow, raw=None):
    """Kuyruk dosyası. Döner: denetlenmiş model ve okunan baytlar. raw verilirse dosya açılmaz."""
    path = Path(path)
    raw = reader.oku(path, allow, raw)
    check(path.suffix.lower()==".json", "BİÇİM · JSON kuyruk planı gerekli.")
    model = reader.json_oku(raw)
    validate(model)
    return model, raw


def compare(path, allow, synthetic, raw=None):
    model, raw = read(path, allow, raw)
    choices = [queue(model, name) for name in ("fifo","short")]
    a,b = choices
    def key(c):
        return (-c["completed"], c["wait_sum"], c["max_wait"])
    preferred, other = sorted(choices,key=key)
    worse = [x["id"] for x,y in zip(preferred["trace"],other["trace"],strict=True) if x["wait"]>y["wait"]]
    recommendation = "Eşit" if key(a)==key(b) else preferred["rule"]
    return dict(schema="queue-result-1", source="sentetik" if synthetic else "kullanıcı",
                hash=hashlib.sha256(raw).hexdigest(), horizon=model["horizon"], unit="dk",
                options=choices, recommendation=recommendation, alternative=other["rule"],
                longer_wait=worse, rule="Önce tamamlanan iş, sonra toplam ve en uzun bekleme.",
                switch="En uzun bekleme öncelikliyse veya vardiya değişirse yeniden karşılaştır.",
                limit="Bekleyenler için ufka kadarki bekleme alt sınırdır. İki kural kıyaslandı. Optimum iddiası yok.")


def information(stats, cost):
    """İki eşit ağırlıklı durum için tam bilginin değeri. Stres satırlarını sayma."""
    check(type(cost) in (int,float) and 0 <= cost <= 10**9, "Bilgi bedeli geçersiz.")
    rows = stats["worlds"][:2]
    best = min(stats["mean_cost"].values())
    informed = sum(min(w["cost"].values()) for w in rows)/2
    return dict(before=best, informed=informed, value=best-informed, price=cost,
                net=best-informed-cost, worth=best-informed > cost,
                assumption="Yalnız H1 ve H2, eşit ağırlık. Bilgi rezervasyon öncesinde tam ve hatasız gelir.")
