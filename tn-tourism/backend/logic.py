"""Recommendation, crowd, eco, routing and itinerary logic."""
import heapq, math
from data import DEST
import crowd_model

MF = [.6, .65, .85, 1, 1, .8, .55, .55, .6, .8, .6, .9]   # month crowd factor Jan..Dec
RATE = {"car": 6, "bus": .9, "train": .6, "bike": 2}        # Rs per km per person
EF = {"car": .17, "bus": .05, "train": .03, "bike": .08}    # kg CO2 per km per person
KM = .4                                                       # map units -> km


def crowd(d, m, wk, rain, holiday=False, historical_visitor_count=None, travel_date=None):
    destination_id = d.get("id")
    model_result = crowd_model.predict(
        destination_id,
        travel_date=travel_date,
        month=m,
        weekend=wk,
        rain=rain,
        holiday=holiday,
        historical_visitor_count=historical_visitor_count,
    )
    if model_result is not None:
        return model_result["crowd"]
    return min(100, round(100 * d["base"] * MF[m] * (1.15 if wk else 1) * (.85 if rain else 1)))


def level(c):
    return "Low" if c < 35 else "Medium" if c < 65 else "High"


def co2(d, mode, pp):
    return EF[mode] * d["km"] * 2 / (min(pp, 4) if mode == "car" else 1)


def analyze(t, destinations=None):
    out = []
    for d in destinations if destinations is not None else DEST.values():
        c = crowd(
            d,
            t.month,
            getattr(t, "weekend", False),
            getattr(t, "rain", False),
            getattr(t, "holiday", False),
            getattr(t, "historical_visitor_count", None),
            getattr(t, "travel_date", None),
        )
        travel = RATE[t.mode] * d["km"] * 2
        c2 = {m: round(co2(d, m, t.travellers), 1) for m in EF}
        eco = max(0, min(100, round(100 - c2[t.mode] * .4 - d["eco"] * 25 * c / 100)))
        trip = d["cost"] * t.days + travel
        match = (len([i for i in t.interests if i in d["tags"]]) / len(t.interests)) if t.interests else .5
        score = round(45 * match + 30 * min(1, t.budget / trip) + 25 * (1 - c / 100))
        n = d["cost"] * t.days
        out.append({
            "id": d["id"], "name": d["name"], "tags": d["tags"], "rating": d["rating"], "acc": d["acc"],
            "km": d["km"], "cost_pd": d["cost"], "sensitivity": d["eco"], "crowd": c, "level": level(c),
            "eco_score": eco, "co2": c2, "trip_cost": round(trip), "match": round(match * 100), "score": score,
            "breakdown": [["Travel (round trip)", round(travel)], ["Stay", round(n * .4)], ["Food", round(n * .25)],
                          ["Local transport", round(n * .15)], ["Activities", round(n * .2)]],
        })
    return out


def group_recommendations(t, destinations=None):
    from types import SimpleNamespace

    profiles = [
        {"interests": member.interests if hasattr(member, "interests") else member["interests"]}
        for member in (t.members or [{"interests": t.interests}])
    ]
    all_interests = sorted({interest for member in profiles for interest in member["interests"]})
    base = SimpleNamespace(
        month=t.travel_date.month - 1,
        weekend=False,
        rain=False,
        mode=t.mode,
        travellers=t.travellers,
        budget=t.budget,
        days=t.days,
        interests=all_interests,
    )
    results = analyze(base, destinations)
    type_tags = {
        "solo": {"nature", "adventure", "photo"},
        "couple": {"nature", "photo", "culture"},
        "family": {"family"},
        "friends": {"adventure", "photo", "family"},
    }[t.travel_type]
    destination_by_id = {
        destination["id"]: destination
        for destination in (destinations if destinations is not None else DEST.values())
    }

    def place_tags(place, destination_tags):
        explicit_tags = set(place.get("tags", []))
        if explicit_tags:
            return explicit_tags
        name = place.get("name", "").lower()
        inferred = set()
        if any(word in name for word in ("garden", "lake", "falls", "park", "peak", "rock", "view", "hill")):
            inferred.add("nature")
        if any(word in name for word in ("peak", "rock", "view", "falls")):
            inferred.update(("adventure", "photo"))
        if any(word in name for word in ("museum", "tea", "temple", "fort")):
            inferred.add("culture")
        return inferred or destination_tags

    for result in results:
        tags = set(result["tags"])
        member_matches = [
            round(100 * len(tags.intersection(member["interests"])) / len(member["interests"]))
            if member["interests"] else 50
            for member in profiles
        ]
        interest_match = sum(member_matches) / len(member_matches)
        budget_fit = min(1, t.budget / max(result["trip_cost"], 1))
        type_fit = len(tags.intersection(type_tags)) / len(type_tags)
        result["member_interest_match"] = member_matches
        destination = destination_by_id[result["id"]]
        places = destination.get("attractions") or destination.get("spots", [])
        recommended_places = []
        for place in places:
            tags_for_place = place_tags(place, tags)
            place_matches = [
                round(100 * len(tags_for_place.intersection(member["interests"])) / len(member["interests"]))
                if member["interests"] else 50
                for member in profiles
            ]
            match = sum(place_matches) / len(place_matches)
            place_fit = len(tags_for_place.intersection(type_tags)) / len(type_tags)
            recommended_places.append({
                "name": place["name"],
                "x": place.get("x"),
                "y": place.get("y"),
                "member_interest_match": place_matches,
                "group_score": round(0.85 * match + 15 * place_fit),
            })
        result["recommended_places"] = sorted(
            recommended_places, key=lambda place: place["group_score"], reverse=True
        )[:5]
        result["group_score"] = round(
            0.35 * interest_match
            + 30 * budget_fit
            + 20 * (1 - result["crowd"] / 100)
            + 15 * type_fit
        )
    return sorted(results, key=lambda item: item["group_score"], reverse=True)


def crowd_months(t):
    d = DEST[t.dest]
    return [
        crowd(
            d,
            i,
            t.weekend,
            t.rain,
            getattr(t, "holiday", False),
            getattr(t, "historical_visitor_count", None),
            getattr(t, "travel_date", None),
        )
        for i in range(12)
    ]


def _graph(spots):
    n = len(spots)
    w = [[] for _ in range(n)]
    for i, p in enumerate(spots):
        near = sorted(((j, math.hypot(p["x"] - q["x"], p["y"] - q["y"])) for j, q in enumerate(spots) if j != i),
                      key=lambda a: a[1])[:3]
        for j, dist in near:
            w[i].append((j, dist)); w[j].append((i, dist))
    return w


def _dijkstra(w, s):
    dist = [1e9] * len(w); prev = [-1] * len(w); dist[s] = 0
    pq = [(0, s)]
    while pq:
        du, u = heapq.heappop(pq)
        if du > dist[u]:
            continue
        for v, c in w[u]:
            if du + c < dist[v]:
                dist[v] = du + c; prev[v] = u; heapq.heappush(pq, (dist[v], v))
    return dist, prev


def route(dest, selected):
    spots = DEST[dest]["spots"]; w = _graph(spots)
    cur, rem, legs, seq, total = 0, list(selected), [], [], 0.0
    while rem:
        dist, prev = _dijkstra(w, cur)
        rem.sort(key=lambda a: dist[a]); t = rem.pop(0)
        path, v = [], t
        while v >= 0:
            path.insert(0, v); v = prev[v]
        legs.append({"to": t, "name": spots[t]["name"], "path": path, "km": round(dist[t] * KM, 1)})
        total += dist[t] * KM; seq.append(t); cur = t
    edges = sorted({tuple(sorted((i, j))) for i, a in enumerate(w) for j, _ in a})
    return {"spots": spots, "edges": edges, "seq": seq, "legs": legs, "total_km": round(total, 1),
            "minutes": round(total / 25 * 60), "selected": list(selected)}


def itinerary(t):
    d = DEST[t.dest]; spots = d["spots"]
    r = route(t.dest, list(range(1, len(spots))))
    n = min(t.days, len(r["seq"])); size = math.ceil(len(r["seq"]) / n)
    c = crowd(
        d,
        t.month,
        t.weekend,
        t.rain,
        getattr(t, "holiday", False),
        getattr(t, "historical_visitor_count", None),
        getattr(t, "travel_date", None),
    )
    days = []
    for k in range(n):
        tm, prev, stops = 9 * 60, 0, []
        for i in r["seq"][k * size:(k + 1) * size]:
            tm += math.hypot(spots[i]["x"] - spots[prev]["x"], spots[i]["y"] - spots[prev]["y"]) * KM / 25 * 60
            prev = i; h, m = int(tm // 60), round(tm % 60)
            stops.append({"name": spots[i]["name"], "time": f"{h % 12 or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"})
            tm += 90
        note = "Crowd is high: start by 8 AM and visit viewpoints before noon." if c >= 65 else "Comfortable crowd levels: keep an easy pace."
        if t.rain:
            note += " Rain plan: swap outdoor viewpoints for museum or tea-factory stops."
        days.append({"day": k + 1, "stops": stops, "note": note})
    return {"crowd": c, "level": level(c), "days": days}
