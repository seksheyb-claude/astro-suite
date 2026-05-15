#!/usr/bin/env python3
"""
KP Horary Significator Lookup
==============================
Deterministic L1-L4 significator derivation + degree-based flags for every
house in a horary chart. Removes table-lookup work from the cusp-analyst,
rp-cross-checker, and dba-timing subagents.

Input: the JSON produced by `compute_horary_chart.py`. Accepts either a
file path via --chart, or stdin. The expected shape:
{
  "cusps": [
    {"cusp": 1, "longitude": 12.5, "sign": "Aries", "sign_lord": "Mars",
     "star_lord": "Ketu", "sub_lord": "Venus", "sub_sub_lord": "Mercury"},
    ...
  ],
  "planets": {
    "Sun": {"longitude": 105.3, "sign": "Cancer", "sign_lord": "Moon",
            "star_lord": "Saturn", "sub_lord": "Mercury",
            "sub_sub_lord": "Ketu", "retrograde": false},
    ...
  }
}

Output (stdout JSON):
{
  "houses": {
    "1": {"L1": [...], "L2": [...], "L3": [...], "L4": "...",
           "L4_unique": "..." | null,
           "occupants": [...], "house_lord": "...",
           "cusp_sub_lord": "...", "cusp_star_lord": "...", "cusp_sub_sub_lord": "...",
           "flags": {"cusp_flags": [...], "sandhi": [...],
                      "gandanta": [...], "retrograde_in_house": [...]}}
    ...
  },
  "planet_index": { "Sun": {"house_occupied": 4, "houses_owned": [...],
                              "sign": "...", "sign_lord": "...",
                              "star_lord": "...", "sub_lord": "...",
                              "sub_sub_lord": "...", "flags": [...],
                              "combust_from_sun_deg": <float|null>}, ... }
}

Usage:
    python lookup_significators.py --chart /tmp/kp_horary_chart.json
    python lookup_significators.py < chart.json
    python lookup_significators.py --chart chart.json --house 7
"""

import argparse
import json
import sys
from collections import defaultdict


SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
         "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]

WATER_SIGNS = {"Cancer", "Scorpio", "Pisces"}
FIRE_SIGNS = {"Aries", "Leo", "Sagittarius"}

CORE_PLANETS = {"Sun", "Moon", "Mars", "Mercury", "Jupiter",
                "Venus", "Saturn", "Rahu", "Ketu"}

COMBUST_THRESHOLD_DEG = 8.5


def norm_lon(deg):
    return float(deg) % 360.0


def cusp_range(cusps, idx):
    """Return (start_lon, end_lon) of cusp idx (1-based). End is the next cusp."""
    start = cusps[idx - 1]["longitude"]
    end = cusps[idx % 12]["longitude"]
    return start, end


def in_arc(lon, start, end):
    """True if lon falls in arc [start, end) handling 360 wrap."""
    lon = norm_lon(lon)
    start = norm_lon(start)
    end = norm_lon(end)
    if start < end:
        return start <= lon < end
    return lon >= start or lon < end


def normalize_chart(chart):
    """Accept compute_horary_chart.py output shape; return (cusps, planets) where
    planets is a list of {name, lon, sign, sign_lord, star_lord, sub_lord,
    sub_sub_lord, retro}. Outer planets (Uranus/Neptune/Pluto) are dropped —
    KP is a 9-graha system."""
    cusps = chart["cusps"]
    raw = chart["planets"]
    planets = []
    if isinstance(raw, dict):
        for name, p in raw.items():
            if name not in CORE_PLANETS:
                continue
            planets.append({
                "name": name,
                "lon": p["longitude"],
                "sign": p.get("sign"),
                "sign_lord": p.get("sign_lord"),
                "star_lord": p.get("star_lord"),
                "sub_lord": p.get("sub_lord"),
                "sub_sub_lord": p.get("sub_sub_lord"),
                "retro": bool(p.get("retrograde", False)),
            })
    else:
        for p in raw:
            name = p.get("planet") or p.get("name")
            if name not in CORE_PLANETS:
                continue
            planets.append({
                "name": name,
                "lon": p.get("longitude", p.get("lon")),
                "sign": p.get("sign"),
                "sign_lord": p.get("sign_lord"),
                "star_lord": p.get("star_lord"),
                "sub_lord": p.get("sub_lord"),
                "sub_sub_lord": p.get("sub_sub_lord"),
                "retro": bool(p.get("retrograde", p.get("retro", False))),
            })
    return cusps, planets


def occupants_of_house(cusps, planets, house_num):
    start, end = cusp_range(cusps, house_num)
    return [p for p in planets if in_arc(p["lon"], start, end)]


def house_of_planet(cusps, planet):
    for h in range(1, 13):
        start, end = cusp_range(cusps, h)
        if in_arc(planet["lon"], start, end):
            return h
    return None


def is_sandhi(lon):
    pos_in_sign = norm_lon(lon) % 30
    return pos_in_sign < 0.5 or pos_in_sign > 29.5


def is_gandanta(lon):
    pos_in_sign = norm_lon(lon) % 30
    sign_idx = int(norm_lon(lon) // 30)
    sign = SIGNS[sign_idx]
    if sign in WATER_SIGNS and pos_in_sign >= 29.0:
        return True
    if sign in FIRE_SIGNS and pos_in_sign < 1.0:
        return True
    return False


def is_mrityu_bhaga(lon, planet_name):
    MB = {
        "Sun":     {"Aries": 20, "Taurus": 9, "Gemini": 12, "Cancer": 6,
                    "Leo": 8, "Virgo": 24, "Libra": 16, "Scorpio": 17,
                    "Sagittarius": 22, "Capricorn": 2, "Aquarius": 3, "Pisces": 23},
        "Moon":    {"Aries": 26, "Taurus": 12, "Gemini": 13, "Cancer": 25,
                    "Leo": 24, "Virgo": 11, "Libra": 26, "Scorpio": 14,
                    "Sagittarius": 13, "Capricorn": 25, "Aquarius": 5, "Pisces": 12},
        "Mars":    {"Aries": 19, "Taurus": 28, "Gemini": 25, "Cancer": 23,
                    "Leo": 29, "Virgo": 28, "Libra": 14, "Scorpio": 21,
                    "Sagittarius": 2, "Capricorn": 15, "Aquarius": 11, "Pisces": 6},
        "Mercury": {"Aries": 15, "Taurus": 14, "Gemini": 13, "Cancer": 12,
                    "Leo": 8, "Virgo": 18, "Libra": 20, "Scorpio": 10,
                    "Sagittarius": 21, "Capricorn": 22, "Aquarius": 4, "Pisces": 23},
        "Jupiter": {"Aries": 19, "Taurus": 29, "Gemini": 12, "Cancer": 27,
                    "Leo": 6, "Virgo": 4, "Libra": 13, "Scorpio": 10,
                    "Sagittarius": 17, "Capricorn": 11, "Aquarius": 15, "Pisces": 28},
        "Venus":   {"Aries": 28, "Taurus": 15, "Gemini": 11, "Cancer": 17,
                    "Leo": 10, "Virgo": 13, "Libra": 4, "Scorpio": 6,
                    "Sagittarius": 27, "Capricorn": 12, "Aquarius": 29, "Pisces": 19},
        "Saturn":  {"Aries": 10, "Taurus": 4, "Gemini": 7, "Cancer": 9,
                    "Leo": 12, "Virgo": 16, "Libra": 3, "Scorpio": 18,
                    "Sagittarius": 28, "Capricorn": 14, "Aquarius": 13, "Pisces": 15},
    }
    if planet_name not in MB:
        return False
    sign_idx = int(norm_lon(lon) // 30)
    sign = SIGNS[sign_idx]
    target = MB[planet_name].get(sign)
    if target is None:
        return False
    pos_in_sign = norm_lon(lon) % 30
    return abs(pos_in_sign - target) <= 0.5


def angular_distance(a, b):
    """Shortest angular distance between two longitudes (0..180)."""
    d = abs(norm_lon(a) - norm_lon(b))
    return min(d, 360 - d)


def derive_significators(chart):
    cusps, planets = normalize_chart(chart)
    planet_by_name = {p["name"]: p for p in planets}

    sun = planet_by_name.get("Sun")

    star_index = defaultdict(list)
    for p in planets:
        sl = p.get("star_lord")
        if sl:
            star_index[sl].append(p["name"])

    houses_owned_by_planet = defaultdict(list)
    for c in cusps:
        lord = c.get("sign_lord")
        if lord:
            houses_owned_by_planet[lord].append(c["cusp"])

    planet_index = {}
    for p in planets:
        h = house_of_planet(cusps, p)
        flags = []
        if is_sandhi(p["lon"]):
            flags.append("sandhi")
        if is_gandanta(p["lon"]):
            flags.append("gandanta")
        if is_mrityu_bhaga(p["lon"], p["name"]):
            flags.append("mrityu_bhaga")
        if p.get("retro"):
            flags.append("retrograde")

        combust_dist = None
        if sun is not None and p["name"] not in {"Sun", "Rahu", "Ketu"}:
            combust_dist = angular_distance(p["lon"], sun["lon"])
            if combust_dist <= COMBUST_THRESHOLD_DEG:
                flags.append("combust")

        planet_index[p["name"]] = {
            "house_occupied": h,
            "houses_owned": sorted(houses_owned_by_planet.get(p["name"], [])),
            "longitude": norm_lon(p["lon"]),
            "sign": p.get("sign"),
            "sign_lord": p.get("sign_lord"),
            "star_lord": p.get("star_lord"),
            "sub_lord": p.get("sub_lord"),
            "sub_sub_lord": p.get("sub_sub_lord"),
            "flags": flags,
            "combust_from_sun_deg": round(combust_dist, 4) if combust_dist is not None else None,
        }

    houses_out = {}
    for h in range(1, 13):
        cusp = cusps[h - 1]
        house_lord = cusp["sign_lord"]
        occupants = occupants_of_house(cusps, planets, h)
        occupant_names = [p["name"] for p in occupants]

        l1 = []
        for occ in occupants:
            occ_name = occ.get("name")
            if occ_name:
                l1.extend(star_index.get(occ_name, []))
        l1 = sorted(set(l1))

        l2_raw = sorted(occupant_names)
        l3_raw = sorted(set(star_index.get(house_lord, [])))
        l4 = house_lord
        l2 = [p for p in l2_raw if p not in l1]
        l3 = [p for p in l3_raw if p not in l1 and p not in l2]
        l4_kept = l4 if (l4 not in l1 and l4 not in l2 and l4 not in l3) else None

        for node in ("Rahu", "Ketu"):
            if node in occupant_names:
                node_planet = planet_by_name.get(node)
                if not node_planet:
                    continue
                depositor = node_planet.get("sign_lord")
                if depositor:
                    inherited = star_index.get(depositor, [])
                    for x in inherited:
                        if x not in l1:
                            l1.append(x)

        retro_in_house = [p["name"] for p in occupants if p.get("retro")]
        sandhi_planets = [p["name"] for p in occupants if is_sandhi(p["lon"])]
        gandanta_planets = [p["name"] for p in occupants if is_gandanta(p["lon"])]

        cusp_flags = []
        if is_sandhi(cusp["longitude"]):
            cusp_flags.append("sandhi")
        if is_gandanta(cusp["longitude"]):
            cusp_flags.append("gandanta")

        houses_out[str(h)] = {
            "cusp_lon": norm_lon(cusp["longitude"]),
            "cusp_sign": cusp.get("sign"),
            "cusp_star_lord": cusp.get("star_lord"),
            "cusp_sub_lord": cusp.get("sub_lord"),
            "cusp_sub_sub_lord": cusp.get("sub_sub_lord"),
            "house_lord": l4,
            "occupants": occupant_names,
            "L1": l1,
            "L2": l2,
            "L3": l3,
            "L4": l4,
            "L4_unique": l4_kept,
            "flags": {
                "cusp_flags": cusp_flags,
                "sandhi": sandhi_planets,
                "gandanta": gandanta_planets,
                "retrograde_in_house": retro_in_house,
            },
        }

    return {"houses": houses_out, "planet_index": planet_index}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chart", help="Path to horary chart JSON. Reads stdin if omitted.")
    parser.add_argument("--house", type=int, help="Return data for a single house only.")
    args = parser.parse_args()

    if args.chart:
        with open(args.chart) as f:
            chart = json.load(f)
    else:
        chart = json.load(sys.stdin)

    out = derive_significators(chart)

    if args.house:
        key = str(args.house)
        if key not in out["houses"]:
            print(json.dumps({"error": f"house {args.house} not in chart"}), file=sys.stderr)
            sys.exit(1)
        print(json.dumps({"house": args.house, "data": out["houses"][key],
                          "planet_index": out["planet_index"]}, indent=2))
    else:
        print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
