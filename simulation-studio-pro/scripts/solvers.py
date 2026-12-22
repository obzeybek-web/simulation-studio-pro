"""İsteğe bağlı çözücü denetimi. Sadece sonlu, iki vardiyalı örneğin 194 hedefi."""
from math import isfinite
import optimize as ref

def _cpsat(rows, money, service, seconds):
    from ortools.sat.python import cp_model as cp
    model = cp.CpModel()
    choose = [model.new_bool_var(f"x{i}") for i in range(len(rows))]
    model.add_exactly_one(choose)
    expr = lambda field: sum(r[field] * x for r, x in zip(rows, choose))
    model.add(expr("gider_tl") <= money)
    model.add(expr("acik_dk") >= 380)
    model.add(expr("hizmet") >= service)
    model.minimize(expr("gider_tl"))
    solver = cp.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    status = solver.solve(model)
    if status == cp.INFEASIBLE:
        return "uygunsuz", None
    if status == cp.OPTIMAL:
        return "optimum", [solver.value(x) for x in choose]
    if status in (cp.UNKNOWN, cp.FEASIBLE):
        return "kesildi", None
    raise ValueError("Çözücü model durumunu doğrulamadı.")

def _highs(rows, money, service, seconds):
    import highspy as hp
    h = hp.Highs()
    for key, value in (("output_flag", False), ("time_limit", seconds), ("threads", 1),
                       ("mip_rel_gap", 0.0), ("mip_abs_gap", 0.0)):
        if h.setOptionValue(key, value) != hp.HighsStatus.kOk:
            raise ValueError("HiGHS seçeneği reddedildi.")
    x = h.addBinaries(len(rows))
    expr = lambda field: sum(row[field]*x[i] for i, row in enumerate(rows))
    h.addConstr(sum(x) == 1)
    h.addConstr(expr("gider_tl") <= money)
    h.addConstr(expr("acik_dk") >= 380)
    h.addConstr(expr("hizmet") >= service)
    h.minimize(expr("gider_tl"))
    status = h.getModelStatus()
    if status == hp.HighsModelStatus.kOptimal:
        return "optimum", list(h.getSolution().col_value)
    if status == hp.HighsModelStatus.kInfeasible:
        return "uygunsuz", None
    if status in (hp.HighsModelStatus.kTimeLimit, hp.HighsModelStatus.kIterationLimit,
                  hp.HighsModelStatus.kInterrupt):
        return "kesildi", None
    raise ValueError("HiGHS sonucu doğrulanamadı.")

def solve(v, engine):
    ref.dogrula(v)
    if engine not in ("cp-sat", "highs"):
        raise ValueError("Çözücü seçimi geçersiz.")
    partial = dict(cozucu=engine, hedef="194", sure_ms=v["sure_ms"], durum="kesildi",
                   alt_tl=0, gider_tl=None, karar=None, kanit=False)
    if v["sure_ms"] == 0:
        return partial
    table = [ref.olc(x,v["talep"]) for x in ref.UZAY]
    threshold = (sum(v["talep"])*v["servis_yuzde"]+99)//100
    kind, weights = (_cpsat if engine=="cp-sat" else _highs)(
        table, v["butce_tl"], threshold, v["sure_ms"]/1000)
    if kind == "kesildi":
        return partial
    # Compare the solver's feasible cost with a complete enumeration. Equal-cost
    # choices can differ. Use the reference lexicographic tie rule for display.
    feasible = [r for r in table if r["gider_tl"]<=v["butce_tl"] and ref.hedef(r,v)]
    if kind == "uygunsuz":
        if feasible:
            raise ValueError("Uygunsuzluk ve tam sayım çelişti.")
        return dict(partial, durum=kind, alt_tl=None, kanit=True)
    if len(weights)!=len(table) or not all(isfinite(w) and min(abs(w),abs(w-1))<1e-6 for w in weights):
        raise ValueError("Geçersiz seçim ağırlıkları.")
    hits = [row for row,w in zip(table,weights) if w>0.5]
    if len(hits)!=1:
        raise ValueError("Tek seçenek gerekli.")
    ref.denetle(hits[0],v)
    best = min(feasible, key=lambda row:(row["gider_tl"],row["karar"]))
    if hits[0]["gider_tl"] != best["gider_tl"]:
        raise ValueError("Tam sayım ve çözücü farklı.")
    ref.denetle(best,v)
    return dict(partial, durum=kind, alt_tl=best["gider_tl"], gider_tl=best["gider_tl"],
                karar=best["karar"], cozucu_karari=hits[0]["karar"], kanit=True,
                secenek=len(table), acik_dk=best["acik_dk"], hizmet=best["hizmet"],
                talep=best["talep"], kaynak="sentetik")

def calistir(args):
    from comparison import read_args
    if not args:
        raise ValueError("Çözücü adı gerekli.")
    return solve(read_args(args[1:]) if len(args)>1 else ref.oku(), args[0])
