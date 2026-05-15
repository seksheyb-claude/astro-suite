#!/usr/bin/env python3
# Jaimini baseline computation. Reads chart JSON on stdin, emits baseline JSON on stdout.
# Replaces Phase 3 LLM compute with deterministic logic per the skill's reference files.

import json
import re
import sys
from datetime import date, timedelta

SIGNS = ["Aries","Taurus","Gemini","Cancer","Leo","Virgo",
         "Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces"]
SIGN_ALIASES = {"ari":"Aries","ar":"Aries","tau":"Taurus","ta":"Taurus","gem":"Gemini","ge":"Gemini",
                "can":"Cancer","cn":"Cancer","cnc":"Cancer","leo":"Leo","le":"Leo",
                "vir":"Virgo","vi":"Virgo","lib":"Libra","li":"Libra",
                "sco":"Scorpio","sc":"Scorpio","scp":"Scorpio","sag":"Sagittarius","sg":"Sagittarius",
                "cap":"Capricorn","cp":"Capricorn","aqu":"Aquarius","aq":"Aquarius",
                "pis":"Pisces","pi":"Pisces"}

SIGN_LORDS = {"Aries":"Mars","Taurus":"Venus","Gemini":"Mercury","Cancer":"Moon","Leo":"Sun",
              "Virgo":"Mercury","Libra":"Venus","Scorpio":"Mars","Sagittarius":"Jupiter",
              "Capricorn":"Saturn","Aquarius":"Saturn","Pisces":"Jupiter"}
SIGN_SECONDARY_LORD = {"Scorpio":"Ketu","Aquarius":"Rahu"}

SIGN_TYPE = {"Aries":"movable","Cancer":"movable","Libra":"movable","Capricorn":"movable",
             "Taurus":"fixed","Leo":"fixed","Scorpio":"fixed","Aquarius":"fixed",
             "Gemini":"dual","Virgo":"dual","Sagittarius":"dual","Pisces":"dual"}
SIGN_ELEMENT = {"Aries":"fire","Leo":"fire","Sagittarius":"fire",
                "Taurus":"earth","Virgo":"earth","Capricorn":"earth",
                "Gemini":"air","Libra":"air","Aquarius":"air",
                "Cancer":"water","Scorpio":"water","Pisces":"water"}
NAVAMSA_START = {"fire":"Aries","earth":"Capricorn","air":"Libra","water":"Cancer"}

ARUDHA_HOUSES = {"AL":1,"UL":12,"A2":2,"A3":3,"A6":6,"A7":7,"A10":10,"A11":11}

KARAKA_NAMES = ["Atmakaraka","Amatyakaraka","Bhratrukaraka","Matrukaraka",
                "Putrakaraka","Gnatikaraka","Darakaraka"]
KARAKA_ABBR  = ["AK","AmK","BK","MK","PK","GK","DK"]
KARAKA_PLANETS = ["Sun","Moon","Mars","Mercury","Jupiter","Venus","Saturn"]
WAR_ELIGIBLE = {"Mars","Mercury","Jupiter","Venus","Saturn"}
NATURAL_BENEFIC = {"Jupiter","Venus","Mercury"}
NATURAL_MALEFIC = {"Sun","Mars","Saturn","Rahu","Ketu"}

MRITYU_BHAGA = {
    "Sun":     {"Aries":20,"Taurus":9,"Gemini":12,"Cancer":6,"Leo":3,"Virgo":24,"Libra":21,"Scorpio":18,"Sagittarius":15,"Capricorn":12,"Aquarius":9,"Pisces":27},
    "Moon":    {"Aries":26,"Taurus":12,"Gemini":13,"Cancer":25,"Leo":24,"Virgo":11,"Libra":26,"Scorpio":14,"Sagittarius":13,"Capricorn":25,"Aquarius":25,"Pisces":12},
    "Mars":    {"Aries":2,"Taurus":28,"Gemini":14,"Cancer":11,"Leo":10,"Virgo":27,"Libra":4,"Scorpio":11,"Sagittarius":13,"Capricorn":19,"Aquarius":28,"Pisces":14},
    "Mercury": {"Aries":15,"Taurus":14,"Gemini":13,"Cancer":12,"Leo":11,"Virgo":10,"Libra":9,"Scorpio":8,"Sagittarius":7,"Capricorn":6,"Aquarius":5,"Pisces":4},
    "Jupiter": {"Aries":11,"Taurus":29,"Gemini":14,"Cancer":20,"Leo":18,"Virgo":15,"Libra":14,"Scorpio":21,"Sagittarius":29,"Capricorn":10,"Aquarius":13,"Pisces":28},
    "Venus":   {"Aries":9,"Taurus":23,"Gemini":24,"Cancer":23,"Leo":24,"Virgo":23,"Libra":9,"Scorpio":15,"Sagittarius":22,"Capricorn":24,"Aquarius":23,"Pisces":15},
    "Saturn":  {"Aries":21,"Taurus":20,"Gemini":16,"Cancer":18,"Leo":17,"Virgo":16,"Libra":21,"Scorpio":22,"Sagittarius":19,"Capricorn":20,"Aquarius":23,"Pisces":24},
}

PUSHKARA_NAVAMSA = {
    "Aries":[(6+40/60,10)],
    "Taurus":[(10,13+20/60),(23+20/60,26+40/60)],
    "Gemini":[(3+20/60,6+40/60),(16+40/60,20)],
    "Cancer":[(10,13+20/60),(20,23+20/60)],
    "Leo":[(6+40/60,10),(26+40/60,30)],
    "Virgo":[(0,3+20/60),(20,23+20/60)],
    "Libra":[(3+20/60,6+40/60),(23+20/60,26+40/60)],
    "Scorpio":[(10,13+20/60),(16+40/60,20)],
    "Sagittarius":[(6+40/60,10),(26+40/60,30)],
    "Capricorn":[(0,3+20/60),(20,23+20/60)],
    "Aquarius":[(3+20/60,6+40/60),(23+20/60,26+40/60)],
    "Pisces":[(6+40/60,10),(16+40/60,20)],
}
PUSHKARA_BHAGA = {
    "Aries":[21],"Taurus":[14],"Gemini":[7,21],"Cancer":[12],"Leo":[17,22],"Virgo":[11],
    "Libra":[20],"Scorpio":[5,19],"Sagittarius":[11,23],"Capricorn":[10,22],"Aquarius":[14,20],"Pisces":[9,27]
}

# Navamsa table: degree_range -> {sign: navamsa_sign}; row index 0..8 corresponds to padas 1..9
NAVAMSA_TABLE = [
    ["Aries","Capricorn","Libra","Cancer","Aries","Capricorn","Libra","Cancer","Aries","Capricorn","Libra","Cancer"],
    ["Taurus","Aquarius","Scorpio","Leo","Taurus","Aquarius","Scorpio","Leo","Taurus","Aquarius","Scorpio","Leo"],
    ["Gemini","Pisces","Sagittarius","Virgo","Gemini","Pisces","Sagittarius","Virgo","Gemini","Pisces","Sagittarius","Virgo"],
    ["Cancer","Aries","Capricorn","Libra","Cancer","Aries","Capricorn","Libra","Cancer","Aries","Capricorn","Libra"],
    ["Leo","Taurus","Aquarius","Scorpio","Leo","Taurus","Aquarius","Scorpio","Leo","Taurus","Aquarius","Scorpio"],
    ["Virgo","Gemini","Pisces","Sagittarius","Virgo","Gemini","Pisces","Sagittarius","Virgo","Gemini","Pisces","Sagittarius"],
    ["Libra","Cancer","Aries","Capricorn","Libra","Cancer","Aries","Capricorn","Libra","Cancer","Aries","Capricorn"],
    ["Scorpio","Leo","Taurus","Aquarius","Scorpio","Leo","Taurus","Aquarius","Scorpio","Leo","Taurus","Aquarius"],
    ["Sagittarius","Virgo","Gemini","Pisces","Sagittarius","Virgo","Gemini","Pisces","Sagittarius","Virgo","Gemini","Pisces"],
]


def die(msg):
    print(json.dumps({"error": msg}), file=sys.stderr)
    sys.exit(2)


def parse_sign(s):
    if not s: return None
    t = s.strip()
    if t in SIGNS: return t
    return SIGN_ALIASES.get(t.lower())


def parse_degree(d):
    """Accept float, int, or string like '12°30'', '12 30', '12-30'. Return decimal degrees in [0,30)."""
    if isinstance(d, (int, float)):
        return float(d) % 30
    if not isinstance(d, str):
        return 0.0
    m = re.match(r"\s*(\d+(?:\.\d+)?)\s*[°d:\- ]\s*(\d+(?:\.\d+)?)?\s*(?:['m:\- ]\s*(\d+(?:\.\d+)?)?)?", d)
    if m:
        deg = float(m.group(1))
        mn  = float(m.group(2) or 0)
        sec = float(m.group(3) or 0)
        return (deg + mn/60 + sec/3600) % 30
    try:
        return float(d) % 30
    except ValueError:
        return 0.0


def fmt_deg(decimal_deg):
    d = int(decimal_deg)
    m_float = (decimal_deg - d) * 60
    m = int(m_float)
    s = int(round((m_float - m) * 60))
    if s >= 60: s -= 60; m += 1
    if m >= 60: m -= 60; d += 1
    return f"{d:02d}°{m:02d}'{s:02d}\""


def sign_idx(s):
    return SIGNS.index(s)


def sign_at_offset(start, offset):
    return SIGNS[(sign_idx(start) + offset) % 12]


def count_forward(start, end):
    # inclusive count: same sign = 1, next = 2 ... wraps to 12.
    diff = (sign_idx(end) - sign_idx(start)) % 12
    return diff + 1


def navamsa_for(sign, degree):
    pada = min(8, int(degree // (10/3)))  # 3°20' = 10/3 degrees; clamp at 8 for safety
    return NAVAMSA_TABLE[pada][sign_idx(sign)]


def normalize_chart(c):
    out = {}
    if not c: return None
    lg = c.get("lagna") or {}
    out["lagna"] = {"sign": parse_sign(lg.get("sign","")), "degree": parse_degree(lg.get("degree",0))}
    if not out["lagna"]["sign"]:
        die(f"missing or unrecognized lagna sign: {lg.get('sign')!r}")
    out["planets"] = {}
    for p, info in (c.get("planets") or {}).items():
        s = parse_sign(info.get("sign",""))
        if not s: die(f"unrecognized sign for {p}: {info.get('sign')!r}")
        out["planets"][p] = {
            "sign": s,
            "degree": parse_degree(info.get("degree", 0)),
            "house": info.get("house"),
            "retrograde": bool(info.get("retrograde", False)),
        }
    return out


def compute_navamsa(d1):
    d9 = {"lagna": {"sign": navamsa_for(d1["lagna"]["sign"], d1["lagna"]["degree"])}, "planets": {}}
    for p, info in d1["planets"].items():
        d9["planets"][p] = {"sign": navamsa_for(info["sign"], info["degree"])}
    return d9


def compute_chara_karakas(d1):
    rows = []
    for p in KARAKA_PLANETS:
        info = d1["planets"].get(p)
        if not info:
            die(f"missing planet {p} in D1")
        eff = info["degree"]  # Sapta Karaka — Rahu excluded; no reversal needed
        rows.append({"planet": p, "sign": info["sign"], "degree": info["degree"], "effective_degree": eff})
    rows.sort(key=lambda r: r["effective_degree"], reverse=True)
    karakas = []
    for i, r in enumerate(rows):
        karakas.append({
            "rank": i+1,
            "karaka": KARAKA_NAMES[i],
            "abbr": KARAKA_ABBR[i],
            "planet": r["planet"],
            "sign": r["sign"],
            "degree": r["degree"],
            "degree_str": fmt_deg(r["degree"]),
        })
    close_pairs = []
    for i in range(len(rows)-1):
        gap = rows[i]["effective_degree"] - rows[i+1]["effective_degree"]
        if gap < 1.0:
            close_pairs.append({
                "karakas": [f"{KARAKA_ABBR[i]} ({rows[i]['planet']})",
                            f"{KARAKA_ABBR[i+1]} ({rows[i+1]['planet']})"],
                "gap_deg": round(gap, 4),
                "note": "Within 1° — both planets partially carry both Karaka qualities"
            })
    return karakas, close_pairs


def detect_planetary_war(d1):
    wars = []
    by_sign = {}
    for p, info in d1["planets"].items():
        if p in WAR_ELIGIBLE:
            by_sign.setdefault(info["sign"], []).append((p, info["degree"]))
    for sign, occ in by_sign.items():
        if len(occ) < 2: continue
        for i in range(len(occ)):
            for j in range(i+1, len(occ)):
                p1, d1p = occ[i]
                p2, d2p = occ[j]
                gap = abs(d1p - d2p)
                if gap < 1.0:
                    winner, defeated = (p1, p2) if d1p < d2p else (p2, p1)
                    wars.append({"warring": sorted([p1, p2]), "sign": sign,
                                 "winner": winner, "defeated": defeated,
                                 "gap_deg": round(gap, 4)})
                elif gap < 5.0:
                    wars.append({"warring": sorted([p1, p2]), "sign": sign,
                                 "close_contention": True,
                                 "gap_deg": round(gap, 4),
                                 "note": "Within 2-5° — close contention, mutual tension"})
    return wars


def compute_arudhas(d1):
    lagna_idx = sign_idx(d1["lagna"]["sign"])
    arudhas = {}
    for ar, house in ARUDHA_HOUSES.items():
        house_sign = SIGNS[(lagna_idx + house - 1) % 12]
        lord = SIGN_LORDS[house_sign]
        lord_info = d1["planets"].get(lord)
        if not lord_info:
            arudhas[ar] = {"sign": None, "note": f"lord {lord} missing"}
            continue
        lord_sign = lord_info["sign"]
        n = count_forward(house_sign, lord_sign)  # inclusive count
        # Per Jaimini Arudha formula: count from house to lord = N; then count N from lord.
        # Using inclusive convention: if lord_sign == house_sign, n=1, then 1 from lord = same sign.
        # Standard rule: stride = (lord_idx - house_idx) mod 12. Arudha = (lord_idx + stride) mod 12.
        stride = (sign_idx(lord_sign) - sign_idx(house_sign)) % 12
        arudha_sign = SIGNS[(sign_idx(lord_sign) + stride) % 12]
        # Exception: same as house OR 7th from house → use 10th from house
        seventh = SIGNS[(sign_idx(house_sign) + 6) % 12]
        applied_exception = False
        if arudha_sign == house_sign or arudha_sign == seventh:
            arudha_sign = SIGNS[(sign_idx(house_sign) + 9) % 12]
            applied_exception = True
        arudhas[ar] = {
            "sign": arudha_sign,
            "house": house,
            "house_sign": house_sign,
            "house_lord": lord,
            "lord_sign": lord_sign,
            "stride": stride,
            "exception_applied": applied_exception,
        }
    return arudhas


def compute_swamsha(ak_karaka, d1, d9_provided):
    ak_planet = ak_karaka["planet"]
    computed = navamsa_for(ak_karaka["sign"], ak_karaka["degree"])
    provided = None
    discrepancy = False
    if d9_provided and ak_planet in (d9_provided.get("planets") or {}):
        provided = d9_provided["planets"][ak_planet]["sign"]
        discrepancy = (provided != computed)
    swamsha_sign = provided or computed
    return {
        "ak_planet": ak_planet,
        "computed_from_d1": computed,
        "provided_in_d9": provided,
        "discrepancy": discrepancy,
        "sign": swamsha_sign,
    }


def planets_in_sign(chart, sign):
    return [p for p, info in chart["planets"].items() if info["sign"] == sign]


def quality_tag(planets):
    if not planets: return "empty"
    benefic = sum(1 for p in planets if p in NATURAL_BENEFIC)
    malefic = sum(1 for p in planets if p in NATURAL_MALEFIC)
    if benefic and not malefic: return "benefic"
    if malefic and not benefic: return "malefic"
    return "mixed"


def compute_argala_on(reference_sign, d1):
    rs_idx = sign_idx(reference_sign)
    # primary 2, 4, 11; secondary 5; virodha 12, 10, 3, 9
    pairs = [
        (2, "2nd", 12, "12th"),
        (4, "4th", 10, "10th"),
        (11, "11th", 3, "3rd"),
        (5, "5th_secondary", 9, "9th"),
    ]
    rows = []
    for ar_h, ar_lbl, vir_h, vir_lbl in pairs:
        ar_sign = SIGNS[(rs_idx + ar_h - 1) % 12]
        vir_sign = SIGNS[(rs_idx + vir_h - 1) % 12]
        ar_planets = planets_in_sign(d1, ar_sign)
        vir_planets = planets_in_sign(d1, vir_sign)
        if len(ar_planets) == 0 and len(vir_planets) == 0:
            net = "neutral_both_empty"
        elif len(ar_planets) == 0:
            net = "no_argala_position_empty"
        elif len(vir_planets) > len(ar_planets):
            net = "obstructed_by_virodha"
        elif len(vir_planets) == len(ar_planets):
            net = "cancelled_equal"
        else:
            net = "effective"
        rows.append({
            "argala_label": ar_lbl,
            "argala_sign": ar_sign,
            "argala_planets": ar_planets,
            "argala_quality": quality_tag(ar_planets),
            "virodha_label": vir_lbl,
            "virodha_sign": vir_sign,
            "virodha_planets": vir_planets,
            "net": net,
        })
    return {"reference_sign": reference_sign, "positions": rows}


def chara_dasha_years(d1):
    years = {}
    for s in SIGNS:
        lord = SIGN_LORDS[s]
        lord_info = d1["planets"].get(lord)
        if not lord_info:
            years[s] = None
            continue
        lord_sign = lord_info["sign"]
        # KN Rao convention: years = exclusive forward count; 0 (same sign) → 12.
        stride = (sign_idx(lord_sign) - sign_idx(s)) % 12
        y = 12 if stride == 0 else stride
        years[s] = {"lord": lord, "lord_sign": lord_sign, "years": y,
                    "secondary_lord": SIGN_SECONDARY_LORD.get(s)}
    return years


def chara_dasha_starting_rasi(lagna_sign):
    t = SIGN_TYPE[lagna_sign]
    if t == "movable":
        return lagna_sign, "zodiacal"
    if t == "fixed":
        return lagna_sign, "anti-zodiacal"
    # dual
    start = SIGNS[(sign_idx(lagna_sign) + 8) % 12]  # 9th from lagna (forward 8)
    return start, "zodiacal"


def add_years(d, years):
    days = int(round(years * 365.2425))
    return d + timedelta(days=days)


def chara_dasha_sequence(d1, years_map, periods=12, birth_date=None):
    start_rasi, direction = chara_dasha_starting_rasi(d1["lagna"]["sign"])
    step = 1 if direction == "zodiacal" else -1
    elapsed_in_first = (d1["lagna"]["degree"] / 30.0) * years_map[start_rasi]["years"]
    balance_first = years_map[start_rasi]["years"] - elapsed_in_first

    cursor = sign_idx(start_rasi)
    seq = []
    bd = None
    if birth_date:
        try:
            bd = date.fromisoformat(birth_date)
        except ValueError:
            bd = None

    # First (partial) entry
    first_sign = SIGNS[cursor]
    first_years = balance_first
    seq.append({
        "rasi": first_sign,
        "years": round(first_years, 4),
        "full_years": years_map[first_sign]["years"],
        "balance_at_birth": True,
        "lord": years_map[first_sign]["lord"],
        "start": bd.isoformat() if bd else None,
        "end": add_years(bd, first_years).isoformat() if bd else None,
    })
    cur_date = add_years(bd, first_years) if bd else None
    # Subsequent full entries
    for _ in range(1, periods):
        cursor = (cursor + step) % 12
        s = SIGNS[cursor]
        y = years_map[s]["years"]
        seq.append({
            "rasi": s,
            "years": y,
            "full_years": y,
            "balance_at_birth": False,
            "lord": years_map[s]["lord"],
            "start": cur_date.isoformat() if cur_date else None,
            "end": add_years(cur_date, y).isoformat() if cur_date else None,
        })
        cur_date = add_years(cur_date, y) if cur_date else None
    return {"starting_rasi": start_rasi, "direction": direction,
            "elapsed_in_first": round(elapsed_in_first, 4),
            "balance_at_birth_first_sign_years": round(balance_first, 4),
            "sequence": seq}


def chara_antardasha(mahadasha_entry, years_map, direction, today=None):
    rasi = mahadasha_entry["rasi"]
    md_years = mahadasha_entry["years"]
    md_start = mahadasha_entry.get("start")
    if md_start is None: return None
    step = 1 if direction == "zodiacal" else -1
    cursor = sign_idx(rasi)
    md_start_date = date.fromisoformat(md_start)
    ad_start = md_start_date
    sub_seq = []
    for i in range(12):
        s = SIGNS[(cursor + i*step) % 12]
        ad_years = (years_map[s]["years"] / 12.0) * md_years
        ad_end = add_years(ad_start, ad_years)
        sub_seq.append({"rasi": s, "years": round(ad_years, 4),
                        "start": ad_start.isoformat(), "end": ad_end.isoformat()})
        ad_start = ad_end
    return sub_seq


def current_md_ad(sequence, ad_lookup, today):
    today = today or date.today()
    md_current = None
    for entry in sequence:
        if not entry.get("start") or not entry.get("end"): continue
        s = date.fromisoformat(entry["start"]); e = date.fromisoformat(entry["end"])
        if s <= today < e:
            md_current = entry; break
    ad_current = None
    if md_current:
        ad_seq = ad_lookup.get(md_current["rasi"]) or []
        for ad in ad_seq:
            s = date.fromisoformat(ad["start"]); e = date.fromisoformat(ad["end"])
            if s <= today < e:
                ad_current = ad; break
    return md_current, ad_current


def degree_flags_for(planet, sign, degree, d9_sign):
    flags = []
    # Sandhi
    if degree < 1.0: flags.append({"flag":"Sandhi","tag":"Sd","detail":"0°-1° within sign — immature, just arriving"})
    if degree >= 29.0: flags.append({"flag":"Sandhi","tag":"Sd","detail":"29°-30° within sign — finishing tenure, unstable"})
    # Gandanta
    if (sign == "Cancer" and degree >= 26 + 40/60) or (sign == "Leo" and degree < 3 + 20/60):
        flags.append({"flag":"Gandanta","tag":"Gd","detail":"Cancer→Leo junction — karmic knot"})
    if (sign == "Scorpio" and degree >= 26 + 40/60) or (sign == "Sagittarius" and degree < 3 + 20/60):
        flags.append({"flag":"Gandanta","tag":"Gd","detail":"Scorpio→Sagittarius junction — karmic knot"})
    if (sign == "Pisces" and degree >= 26 + 40/60) or (sign == "Aries" and degree < 3 + 20/60):
        flags.append({"flag":"Gandanta","tag":"Gd","detail":"Pisces→Aries junction — karmic knot"})
    # Mrityu Bhaga
    mb = MRITYU_BHAGA.get(planet, {}).get(sign)
    if mb is not None and abs(degree - mb) <= 1.0:
        flags.append({"flag":"Mrityu Bhaga","tag":"MB","detail":f"within 1° of MB {mb}° — suppressed delivery"})
    # Pushkara Navamsa
    for lo, hi in PUSHKARA_NAVAMSA.get(sign, []):
        if lo <= degree < hi:
            flags.append({"flag":"Pushkara Navamsa","tag":"PN","detail":f"in Pushkara range {lo:.2f}-{hi:.2f}° — empowered"})
            break
    # Pushkara Bhaga
    for pb in PUSHKARA_BHAGA.get(sign, []):
        if abs(degree - pb) <= 1.0:
            flags.append({"flag":"Pushkara Bhaga","tag":"PB","detail":f"within 1° of PB {pb}° — exceptionally empowered"})
            break
    # Vargottama
    if d9_sign == sign:
        flags.append({"flag":"Vargottama","tag":"Vo","detail":"same sign in D1 and D9 — soul endorses"})
    # Dignity (basic)
    EXALT = {"Sun":"Aries","Moon":"Taurus","Mars":"Capricorn","Mercury":"Virgo","Jupiter":"Cancer","Venus":"Pisces","Saturn":"Libra"}
    DEBIL = {"Sun":"Libra","Moon":"Scorpio","Mars":"Cancer","Mercury":"Pisces","Jupiter":"Capricorn","Venus":"Virgo","Saturn":"Aries"}
    OWN = {"Sun":["Leo"],"Moon":["Cancer"],"Mars":["Aries","Scorpio"],"Mercury":["Gemini","Virgo"],
           "Jupiter":["Sagittarius","Pisces"],"Venus":["Taurus","Libra"],"Saturn":["Capricorn","Aquarius"]}
    if EXALT.get(planet) == sign: flags.append({"flag":"Exalted","tag":"Ex"})
    if DEBIL.get(planet) == sign: flags.append({"flag":"Debilitated","tag":"Db"})
    if sign in OWN.get(planet, []): flags.append({"flag":"Own Sign","tag":"Own"})
    return flags


def detect_combust(d1):
    sun = d1["planets"].get("Sun")
    if not sun: return []
    combust = []
    orbs = {"Moon":12,"Mars":17,"Mercury":14,"Jupiter":11,"Venus":10,"Saturn":15}
    for p, orb in orbs.items():
        info = d1["planets"].get(p)
        if not info: continue
        if info["sign"] == sun["sign"] and abs(info["degree"] - sun["degree"]) <= orb:
            combust.append({"planet": p, "orb": round(abs(info["degree"] - sun["degree"]), 4),
                            "limit": orb, "note": "same-sign combust"})
    return combust


def main():
    try:
        raw = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        die(f"invalid JSON input: {e}")

    if not raw.get("d1"):
        die("missing 'd1' chart in input")
    d1 = normalize_chart(raw.get("d1"))
    d9_provided = normalize_chart(raw.get("d9")) if raw.get("d9") else None
    required = set(KARAKA_PLANETS)  # Sun..Saturn
    missing = required - set(d1["planets"].keys())
    if missing:
        die(f"D1 missing required planets for Chara Karaka ranking: {sorted(missing)}")
    d9 = d9_provided or compute_navamsa(d1)
    birth_date = raw.get("birth_date")

    karakas, close_pairs = compute_chara_karakas(d1)
    ak = karakas[0]
    swamsha = compute_swamsha(ak, d1, d9_provided)
    karakamsha_lagna = swamsha["sign"]
    arudhas = compute_arudhas(d1)
    wars = detect_planetary_war(d1)
    combust = detect_combust(d1)

    # Degree flags for each Karaka (and all planets, for completeness)
    planet_flags = {}
    for p, info in d1["planets"].items():
        d9_sign = d9["planets"].get(p, {}).get("sign")
        f = degree_flags_for(p, info["sign"], info["degree"], d9_sign)
        if f:
            planet_flags[p] = f
    # Attach key flags to karakas
    for k in karakas:
        k["flags"] = planet_flags.get(k["planet"], [])
        k["d9_sign"] = d9["planets"].get(k["planet"], {}).get("sign")

    al_sign = arudhas.get("AL", {}).get("sign")
    argala_al = compute_argala_on(al_sign, d1) if al_sign else None
    argala_sw = compute_argala_on(swamsha["sign"], d1) if swamsha["sign"] else None

    years_map = chara_dasha_years(d1)
    cd = chara_dasha_sequence(d1, years_map, periods=12, birth_date=birth_date)
    # Antardashas only computed if dates known
    ad_lookup = {}
    if birth_date:
        for entry in cd["sequence"]:
            ad_lookup[entry["rasi"]] = chara_antardasha(entry, years_map, cd["direction"])
        md_cur, ad_cur = current_md_ad(cd["sequence"], ad_lookup, today=date.fromisoformat(raw["today"]) if raw.get("today") else None)
    else:
        md_cur, ad_cur = None, None

    out = {
        "input_echo": {
            "lagna": {"sign": d1["lagna"]["sign"], "degree": d1["lagna"]["degree"], "degree_str": fmt_deg(d1["lagna"]["degree"]), "lagna_type": SIGN_TYPE[d1["lagna"]["sign"]]},
            "d9_source": "provided" if d9_provided else "computed",
            "birth_date": birth_date,
        },
        "chara_karakas": karakas,
        "close_degree_karakas": close_pairs,
        "planetary_war": wars,
        "combust": combust,
        "swamsha": swamsha,
        "karakamsha_lagna": karakamsha_lagna,
        "arudha_padas": arudhas,
        "argala": {
            "AL": argala_al,
            "Swamsha": argala_sw,
        },
        "chara_dasha": {
            "lagna_type": SIGN_TYPE[d1["lagna"]["sign"]],
            "starting_rasi": cd["starting_rasi"],
            "direction": cd["direction"],
            "sign_years": {s: years_map[s]["years"] for s in SIGNS},
            "elapsed_in_first": cd["elapsed_in_first"],
            "balance_at_birth_first_sign_years": cd["balance_at_birth_first_sign_years"],
            "sequence": cd["sequence"],
            "antardashas": ad_lookup if ad_lookup else None,
            "current_mahadasha": md_cur,
            "current_antardasha": ad_cur,
        },
        "planet_flags": planet_flags,
        "d9_chart": d9,
    }
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
