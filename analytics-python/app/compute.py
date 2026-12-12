"""Analytics engine — Python port of the app's compute() logic, over data loaded from PostgreSQL."""
from datetime import date, timedelta


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def pdate(s):
    try:
        return date.fromisoformat(s) if s else None
    except (TypeError, ValueError):
        return None


def networkdays(a, b, holidays):
    c, d = 0, a
    while d <= b:
        if d.weekday() < 5 and d.isoformat() not in holidays:
            c += 1
        d += timedelta(days=1)
    return c


def qof(d):
    return f"Q{(d.month - 1) // 3 + 1} {d.year}"


def sc_id(y, q, c):
    return int(y) * 100 + (int(q) - 1) * 6 + int(c)


def sc_parts(sid):
    try:
        sid = int(sid)
    except (TypeError, ValueError):
        return None
    if not sid:
        return None
    y, rem = divmod(sid, 100)
    if y < 1990 or rem < 1 or rem > 24:
        return None
    q = (rem + 5) // 6
    c = ((rem - 1) % 6) + 1
    return {"y": y, "q": q, "c": c, "ip": c == 6}


def sprint_label(sid):
    p = sc_parts(sid)
    if p:
        return f"Q{p['q']}.C{p['c']}-{p['y']}"
    return f"С#{sid}" if sid or sid == 0 else "—"


def build_sprint_cal(start_iso, n):
    start = pdate(start_iso) or date(2026, 8, 3)
    n = max(1, min(96, int(num(n) or 24)))
    y, q, c = start.year, (start.month - 1) // 3 + 1, 1
    a, out = start, []
    for _ in range(n):
        out.append({
            "id": sc_id(y, q, c), "y": y, "q": q, "c": c,
            "a": a.isoformat(), "b": (a + timedelta(days=11)).isoformat(),
            "ip": c == 6,
        })
        c += 1
        if c > 6:
            c, q = 1, q + 1
            if q > 4:
                q, y = 1, y + 1
        a = a + timedelta(days=14)
    return out


def _old_style(v):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return False
    return 1 <= n <= 48


def _look_sprint_vals(st):
    vals = []

    def push(v):
        if v != "" and v is not None:
            try:
                vals.append(int(v))
            except (TypeError, ValueError):
                pass

    for t in st.get("tasks", []):
        push(t.get("sprint"))
    for m in st.get("milestones", []):
        push(m.get("sprint"))
    for b in st.get("bugs", []):
        push(b.get("sprint"))
    for r in st.get("releases", []):
        push(r.get("sfrom"))
        push(r.get("sto"))
    for g in st.get("sprintGoals", []):
        push(g.get("sprint"))
    for x in st.get("deps", []):
        push(x.get("sprint"))
    for x in st.get("reviews", []):
        push(x.get("sprint"))
    return vals


def _touch_sprint_fields(st, remap):
    def rv(v):
        if v == "" or v is None:
            return v
        try:
            n = int(v)
        except (TypeError, ValueError):
            return v
        return remap.get(n, n) if _old_style(n) else n

    def touch(arr, keys):
        for row in arr or []:
            for k in keys:
                if row.get(k) not in ("", None):
                    row[k] = rv(row[k])

    touch(st.get("tasks"), ["sprint"])
    touch(st.get("milestones"), ["sprint"])
    touch(st.get("bugs"), ["sprint"])
    touch(st.get("sprintGoals"), ["sprint"])
    touch(st.get("deps"), ["sprint"])
    touch(st.get("reviews"), ["sprint"])
    touch(st.get("demo"), ["sprint"])
    touch(st.get("daily"), ["sprint"])
    touch(st.get("retro"), ["sprint"])
    touch(st.get("mood"), ["sprint"])
    touch(st.get("kudos"), ["sprint"])
    touch(st.get("experiments"), ["sprint"])
    touch(st.get("impediments"), ["sprint"])
    touch(st.get("lessons"), ["sprint"])
    touch(st.get("teamHealth"), ["sprint"])
    touch(st.get("scopeLog"), ["sprint"])
    touch(st.get("techDebt"), ["created", "paid", "sprint"])
    touch(st.get("releases"), ["sfrom", "sto"])
    return st


def ensure_sprint_cal(st):
    P = st.setdefault("params", {})
    count = max(int(num(P.get("sprints")) or 11), 1)
    look = _look_sprint_vals(st)
    old_max = max((v for v in look if _old_style(v)), default=0)
    cal = st.get("sprintCal")
    has_cal = isinstance(cal, list) and cal and all(x and sc_parts(x.get("id")) for x in cal)
    if not has_cal:
        st["sprintCal"] = build_sprint_cal(P.get("start") or "2026-08-03", max(count, old_max, 6))
        P["sprints"] = len(st["sprintCal"])
    elif int(num(P.get("sprints")) or 0) != len(st["sprintCal"]):
        P["sprints"] = len(st["sprintCal"])
    remap = {i + 1: slot["id"] for i, slot in enumerate(st["sprintCal"])}
    if any(_old_style(v) and v in remap for v in look):
        _touch_sprint_fields(st, remap)
    return st


def sc_index(sid, cal):
    try:
        sid = int(sid)
    except (TypeError, ValueError):
        return -1
    for i, slot in enumerate(cal or []):
        if int(slot.get("id") or 0) == sid:
            return i
    return -1


def sc_ord(sid, cal):
    i = sc_index(sid, cal)
    return i if i >= 0 else int(num(sid))


def sprints_of(st):
    ensure_sprint_cal(st)
    P = st.get("params", {})
    start = pdate(P.get("start")) or date(2026, 8, 3)
    today = pdate(P.get("today")) or date.today()
    focus = num(P.get("focus")) or 0.8
    hol = {h["date"] for h in st.get("calendar", []) if isinstance(h, dict) and h.get("date")}
    hol |= {h for h in st.get("calendar", []) if isinstance(h, str)}
    team = st.get("team", [])
    tasks = st.get("tasks", [])
    cal = st.get("sprintCal") or build_sprint_cal(P.get("start"), P.get("sprints") or 11)
    sp = []
    for slot in cal:
        s = int(slot["id"])
        a = pdate(slot["a"])
        b = pdate(slot["b"])
        wd = networkdays(a, b, hol)
        cap = sum((wd - num(m.get("absent"))) * num(m.get("avail")) * focus for m in team)
        plan = sum(num(t.get("est")) for t in tasks if int(t.get("sprint") or 0) == s)
        status = "Закрыт" if today > b else ("Активный" if today >= a else "Планируется")
        vel = (sum(num(t.get("est")) for t in tasks
                   if int(t.get("sprint") or 0) == s and t.get("status") == "Готово")
               if status == "Закрыт" else None)
        pct = (vel / plan) if (plan and vel is not None) else None
        sp.append({"s": s, "label": sprint_label(s), "y": slot["y"], "q": slot["q"], "c": slot["c"],
                   "ip": bool(slot.get("ip")), "a": a, "b": b, "wd": wd,
                   "cap": round(cap * 10) / 10, "plan": plan, "vel": vel, "status": status, "pct": pct})
    return sp, start, today, len(sp), cal


def compute(st):
    sp, start, today, N, cal = sprints_of(st)
    tasks = st.get("tasks", [])
    started = sum(1 for x in sp if today >= x["a"])
    cur_ix = max(0, min(N - 1, started - 1)) if sp else 0
    cur = sp[cur_ix]["s"] if sp else 1
    closed = [x for x in sp if x["status"] == "Закрыт"]
    vels = [x["vel"] for x in closed if x["vel"] not in (None, 0)]
    avg_vel = sum(vels) / len(vels) if vels else 0
    dod = st.get("dod", [])
    dod_pct = (sum(1 for d in dod if d.get("done")) / len(dod)) if dod else 0

    def rel_date(r):
        for x in sp:
            if int(x["s"]) == int(r["sto"]):
                return x["b"]
        return None

    def rel_ord(sid):
        return sc_ord(sid, cal)

    ttmv = []
    for t in tasks:
        r = next((r for r in st.get("releases", [])
                  if rel_ord(r["sfrom"]) <= rel_ord(t.get("sprint") or 0) <= rel_ord(r["sto"])), None)
        if r and t.get("started"):
            rd = rel_date(r)
            sd = pdate(t["started"])
            if rd and sd:
                ttmv.append((rd - sd).days)
    ttm_avg = sum(ttmv) / len(ttmv) if ttmv else 0

    bugs = st.get("bugs", [])
    bugs_found = len(bugs)
    bugs_closed = sum(1 for b in bugs if b.get("status") == "Закрыт")
    bugs_open = bugs_found - bugs_closed
    dre = bugs_closed / bugs_found if bugs_found else 0
    qual_norm = 1 - min(1, bugs_open / 5)
    avg_pct = (sum((x["pct"] or 0) for x in closed) / len(closed)) if closed else 0
    health = (min(1, avg_pct) + dod_pct + qual_norm) / 3
    remain = sum(x["plan"] for x in sp if x["status"] != "Закрыт")

    rate = num(st.get("budget", {}).get("rate")) or 8000
    cum = 0
    for x in sp:
        x["cost"] = round(x["cap"] * rate)
        cum += x["cost"]
        x["cum"] = cum

    qmap, qord = {}, []
    for x in sp:
        q = f"Q{x['q']}-{x['y']}"
        label = f"Q{x['q']} {x['y']}"
        if q not in qmap:
            qmap[q] = {"q": label, "n": 0, "cap": 0.0, "plan": 0.0, "vel": 0.0, "hasVel": False}
            qord.append(q)
        o = qmap[q]
        o["n"] += 1
        o["cap"] += x["cap"]
        o["plan"] += x["plan"]
        if x["vel"] is not None:
            o["vel"] += x["vel"]
            o["hasVel"] = True
    quarters = []
    for k in qord:
        o = qmap[k]
        o["load"] = o["plan"] / o["cap"] if o["cap"] else 0
        o["pct"] = (o["vel"] / o["plan"]) if (o["hasVel"] and o["plan"]) else None
        o["cap"] = round(o["cap"] * 10) / 10
        quarters.append(o)

    mean = sum(vels) / len(vels) if vels else 0
    sd = (sum((v - mean) ** 2 for v in vels) / (len(vels) - 1)) ** 0.5 if len(vels) > 1 else 0
    cv = sd / mean if mean else 0
    done_tasks = sum(1 for t in tasks if t.get("status") == "Готово")
    throughput = done_tasks / len(closed) if closed else 0
    forecast = remain / avg_vel if avg_vel else None

    def ser(x):
        return {**{k: v for k, v in x.items() if k not in ("a", "b")},
                "start": x["a"].isoformat(), "end": x["b"].isoformat()}

    return {
        "sprints": [ser(x) for x in sp],
        "current": cur,
        "avgVelocity": round(avg_vel, 2),
        "closedSprints": len(closed),
        "dodPct": round(dod_pct, 3),
        "ttmAvg": round(ttm_avg, 2),
        "ttmTarget": st.get("ttmTarget", 15),
        "bugsFound": bugs_found, "bugsClosed": bugs_closed, "bugsOpen": bugs_open,
        "dre": round(dre, 3),
        "health": round(health, 3),
        "remaining": round(remain, 1),
        "quarters": quarters,
        "predictability": round(1 - min(1, cv), 3),
        "cv": round(cv, 3),
        "throughput": round(throughput, 2),
        "forecastSprints": round(forecast, 2) if forecast is not None else None,
    }


def rice_conf(v):
    s = str(v)
    return num(s.replace("%", "")) / 100 if "%" in s else num(v)


def rice_score(r):
    eff = num(r.get("effort"))
    return (num(r.get("reach")) * num(r.get("impact")) * rice_conf(r.get("conf")) / eff) if eff else 0


def rice_ranked(st):
    items = [{"id": r.get("id"), "name": r.get("name"), "reach": num(r.get("reach")),
              "impact": num(r.get("impact")), "confidence": rice_conf(r.get("conf")),
              "effort": num(r.get("effort")), "score": round(rice_score(r), 1)}
             for r in st.get("rice", [])]
    items.sort(key=lambda x: x["score"], reverse=True)
    mx = items[0]["score"] if items else 1
    for i, it in enumerate(items):
        it["rank"] = i + 1
        it["priority"] = ("Высокий" if it["score"] >= 0.6 * mx
                          else "Средний" if it["score"] >= 0.3 * mx else "Низкий")
    return items


def burndown(st):
    sp, *_ = sprints_of(st)
    scope = sum(num(t.get("est")) for t in st.get("tasks", []))
    cats = ["0"] + [x.get("label") or sprint_label(x["s"]) for x in sp]
    cum, remaining, done_cum, stop = 0, [scope], [0], False
    for x in sp:
        if x["vel"] is None or stop:
            stop = True
            remaining.append(None)
            done_cum.append(None)
        else:
            cum += x["vel"]
            remaining.append(max(0, scope - cum))
            done_cum.append(cum)
    n = len(cats)
    ideal = [scope * (1 - i / (n - 1)) for i in range(n)] if n > 1 else [scope]
    return {"labels": cats, "scope": scope, "remaining": remaining, "done": done_cum, "ideal": ideal}


def deps_summary(st):
    deps = st.get("deps", [])
    by_status, by_stream = {}, {}
    for d in deps:
        by_status[d.get("status")] = by_status.get(d.get("status"), 0) + 1
        by_stream[d.get("stream")] = by_stream.get(d.get("stream"), 0) + 1
    blocked = sum(1 for d in deps if d.get("status") in ("Заблокировано", "Просрочено"))
    inbound = sum(1 for d in deps if d.get("dir") == "Мы зависим")
    return {
        "total": len(deps), "blocked": blocked, "inbound": inbound, "outbound": len(deps) - inbound,
        "byStatus": by_status, "byStream": by_stream,
        "critical": [d for d in deps if d.get("status") in ("Заблокировано", "Просрочено")],
    }
