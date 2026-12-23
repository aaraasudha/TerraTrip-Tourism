"""Sample destination data (replace with MongoDB collection later)."""
_RAW = {
    "ooty": dict(name="Ooty", km=560, cost=3200, base=.95, eco=.7, rating=4.4, acc=4,
                 tags=["nature", "family", "photo", "culture"],
                 sp="Bus stand,50,62;Botanical Garden,62,48;Ooty Lake,40,74;Rose Garden,72,60;Doddabetta Peak,84,22;Pykara Falls,20,30;Tea Museum,56,34"),
    "kodai": dict(name="Kodaikanal", km=530, cost=3000, base=.8, eco=.8, rating=4.5, acc=3,
                  tags=["nature", "adventure", "photo"],
                  sp="Bus stand,50,60;Kodai Lake,45,48;Coaker’s Walk,60,40;Pillar Rocks,78,28;Bryant Park,58,54;Green Valley View,25,22;Berijam Lake,18,70"),
    "yercaud": dict(name="Yercaud", km=340, cost=2200, base=.5, eco=.5, rating=4.2, acc=4,
                    tags=["nature", "family", "culture"],
                    sp="Bus stand,50,60;Yercaud Lake,46,50;Lady’s Seat,70,34;Pagoda Point,80,52;Killiyur Falls,22,40;Rose Garden,58,72;Servarayan Temple,30,18"),
    "coonoor": dict(name="Coonoor", km=575, cost=2800, base=.5, eco=.55, rating=4.3, acc=3,
                    tags=["nature", "photo", "culture"],
                    sp="Bus stand,50,60;Sim’s Park,40,50;Dolphin’s Nose,80,40;Lamb’s Rock,70,22;Tea Factory,24,66;Droog Fort,18,28"),
    "yelagiri": dict(name="Yelagiri", km=230, cost=1800, base=.45, eco=.45, rating=4.0, acc=4,
                     tags=["adventure", "family"],
                     sp="Bus stand,50,60;Punganoor Lake,42,48;Swamimalai Hills,74,30;Jalagamparai Falls,24,28;Nature Park,66,70"),
    "kolli": dict(name="Kolli Hills", km=360, cost=1500, base=.2, eco=.9, rating=4.1, acc=2,
                  tags=["nature", "adventure", "culture"],
                  sp="Bus stand,50,60;Agaya Gangai Falls,24,26;Arapaleeswarar Temple,60,46;Seekuparai View,80,22;Botanical Garden,34,72"),
}
DEST = {}
for k, v in _RAW.items():
    spots = []
    for s in v.pop("sp").split(";"):
        n, x, y = s.split(",")
        spots.append({"name": n, "x": float(x), "y": float(y)})
    DEST[k] = {"id": k, **v, "spots": spots}
