#!/usr/bin/env python3
# Chara Dasha activation analysis — runs after Phase 4 question classification.
# Input on stdin: {"baseline": <baseline.py output>, "primary_karaka": "AmK", "primary_arudha": "A10"}
# Output on stdout: activation matrix for current MD + current AD + next upcoming periods.

import json
import sys
from datetime import date

SIGNS = ["Aries","Taurus","Gemini","Cancer","Leo","Virgo",
         "Libra","Scorpio","Sagittarius","Capricorn","Aquarius","Pisces"]

JAIMINI_ASPECTS_FROM = {
    "Aries":       ["Leo","Scorpio","Aquarius"],
    "Taurus":      ["Aries","Libra","Capricorn"],
    "Gemini":      ["Virgo","Sagittarius","Pisces"],
    "Cancer":      ["Taurus","Scorpio","Aquarius"],
    "Leo":         ["Aries","Cancer","Capricorn"],
    "Virgo":       ["Gemini","Sagittarius","Pisces"],
    "Libra":       ["Taurus","Leo","Aquarius"],
    "Scorpio":     ["Aries","Cancer","Libra"],
    "Sagittarius": ["Gemini","Virgo","Pisces"],
    "Capricorn":   ["Taurus","Leo","Scorpio"],
    "Aquarius":    ["Cancer","Libra","Capricorn"],
    "Pisces":      ["Gemini","Virgo","Sagittarius"],
}


def die(msg):
    print(json.dumps({"error": msg}), file=sys.stderr)
    sys.exit(2)


def sign_idx(s): return SIGNS.index(s)


def jaimini_aspects_from(sign): return list(JAIMINI_ASPECTS_FROM[sign])


def jaimini_aspects_to(sign):
    return [s for s, lst in JAIMINI_ASPECTS_FROM.items() if sign in lst]


def planets_in_sign(d1_chart, sign):
    return [p for p, info in d1_chart["planets"].items() if info["sign"] == sign]


def compute_argala_on(reference_sign, d1_chart):
    """Mirror of baseline.py's Argala computation — kept inline so this script stands alone."""
    rs_idx = sign_idx(reference_sign)
    pairs = [
        (2, "2nd", 12, "12th"),
        (4, "4th", 10, "10th"),
        (11, "11th", 3, "3rd"),
        (5, "5th_secondary", 9, "9th"),
    ]
    out = []
    for ar_h, ar_lbl, vir_h, vir_lbl in pairs:
        ar_sign = SIGNS[(rs_idx + ar_h - 1) % 12]
        vir_sign = SIGNS[(rs_idx + vir_h - 1) % 12]
        ar_planets = planets_in_sign(d1_chart, ar_sign)
        vir_planets = planets_in_sign(d1_chart, vir_sign)
        if not ar_planets and not vir_planets: net = "neutral_both_empty"
        elif not ar_planets: net = "no_argala_position_empty"
        elif len(vir_planets) > len(ar_planets): net = "obstructed_by_virodha"
        elif len(vir_planets) == len(ar_planets): net = "cancelled_equal"
        else: net = "effective"
        out.append({
            "argala_label": ar_lbl, "argala_sign": ar_sign, "argala_planets": ar_planets,
            "virodha_label": vir_lbl, "virodha_sign": vir_sign, "virodha_planets": vir_planets,
            "net": net,
        })
    return out


def activation_for_rasi(rasi, d1_chart, primary_karaka_planet, primary_karaka_sign, primary_arudha_sign):
    """Boolean activation flags + Argala for a single Dasha Rasi."""
    planets = planets_in_sign(d1_chart, rasi)
    aspects_outgoing = jaimini_aspects_from(rasi)

    contains_karaka_planet = (primary_karaka_planet in planets) if primary_karaka_planet else False
    contains_karaka_sign   = (rasi == primary_karaka_sign) if primary_karaka_sign else False
    aspects_karaka_sign    = (primary_karaka_sign in aspects_outgoing) if primary_karaka_sign else False

    contains_arudha_sign   = (rasi == primary_arudha_sign) if primary_arudha_sign else False
    aspects_arudha_sign    = (primary_arudha_sign in aspects_outgoing) if primary_arudha_sign else False

    flags = {
        "contains_primary_karaka_planet": contains_karaka_planet,
        "is_primary_karaka_sign": contains_karaka_sign,
        "aspects_primary_karaka_sign": aspects_karaka_sign,
        "is_primary_arudha_sign": contains_arudha_sign,
        "aspects_primary_arudha_sign": aspects_arudha_sign,
    }
    score = sum(1 for v in flags.values() if v)
    return {
        "rasi": rasi,
        "planets_in_rasi": planets,
        "aspects_to": aspects_outgoing,
        "aspected_by": jaimini_aspects_to(rasi),
        "argala": compute_argala_on(rasi, d1_chart),
        **flags,
        "activation_score": score,
    }


def main():
    try:
        raw = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        die(f"invalid JSON input: {e}")

    baseline = raw.get("baseline")
    if not baseline: die("missing 'baseline' (output of baseline.py)")
    primary_karaka_abbr = raw.get("primary_karaka")
    primary_arudha_abbr = raw.get("primary_arudha")
    if not primary_karaka_abbr and not primary_arudha_abbr:
        die("at least one of 'primary_karaka' or 'primary_arudha' is required")
    today = raw.get("today")
    upcoming_window = int(raw.get("upcoming_periods", 4))  # how many future MDs to score

    d1_chart = baseline.get("d1_chart")
    if not d1_chart: die("baseline missing 'd1_chart' — rerun baseline.py to get the latest schema")

    # Resolve primary Karaka → planet + D1 sign
    karaka_obj = None
    if primary_karaka_abbr:
        for k in baseline["chara_karakas"]:
            if k["abbr"] == primary_karaka_abbr:
                karaka_obj = k; break
        if not karaka_obj:
            die(f"unknown primary_karaka abbr: {primary_karaka_abbr}")
    primary_karaka_planet = karaka_obj["planet"] if karaka_obj else None
    primary_karaka_sign = karaka_obj["sign"] if karaka_obj else None

    # Resolve primary Arudha → D1 sign
    primary_arudha_sign = None
    if primary_arudha_abbr:
        ar = baseline["arudha_padas"].get(primary_arudha_abbr)
        if not ar: die(f"unknown primary_arudha abbr: {primary_arudha_abbr}")
        primary_arudha_sign = ar.get("sign")

    cd = baseline["chara_dasha"]
    sequence = cd["sequence"]
    md_current = cd.get("current_mahadasha")
    ad_current = cd.get("current_antardasha")

    # Score current MD + next N upcoming MDs
    upcoming_md = []
    if md_current:
        # find index of current MD in sequence
        try:
            cur_idx = next(i for i, e in enumerate(sequence) if e["rasi"] == md_current["rasi"]
                           and e.get("start") == md_current.get("start"))
        except StopIteration:
            cur_idx = 0
        for i in range(cur_idx, min(cur_idx + upcoming_window + 1, len(sequence))):
            entry = sequence[i]
            label = "current_mahadasha" if i == cur_idx else f"upcoming_md_+{i - cur_idx}"
            act = activation_for_rasi(entry["rasi"], d1_chart,
                                       primary_karaka_planet, primary_karaka_sign, primary_arudha_sign)
            act.update({"label": label, "start": entry.get("start"), "end": entry.get("end"),
                         "years": entry.get("years")})
            upcoming_md.append(act)
    else:
        # No dates → still score the upcoming dasha sequence from start
        for i, entry in enumerate(sequence[:upcoming_window + 1]):
            label = "mahadasha_seq" if i > 0 else "first_mahadasha"
            act = activation_for_rasi(entry["rasi"], d1_chart,
                                       primary_karaka_planet, primary_karaka_sign, primary_arudha_sign)
            act.update({"label": label, "start": entry.get("start"), "end": entry.get("end"),
                         "years": entry.get("years")})
            upcoming_md.append(act)

    # Score current AD + remaining ADs within current MD
    upcoming_ad = []
    if ad_current and md_current:
        ads = (cd.get("antardashas") or {}).get(md_current["rasi"]) or []
        try:
            ad_idx = next(i for i, a in enumerate(ads) if a["rasi"] == ad_current["rasi"]
                          and a.get("start") == ad_current.get("start"))
        except StopIteration:
            ad_idx = 0
        for i in range(ad_idx, len(ads)):
            entry = ads[i]
            label = "current_antardasha" if i == ad_idx else f"upcoming_ad_+{i - ad_idx}"
            act = activation_for_rasi(entry["rasi"], d1_chart,
                                       primary_karaka_planet, primary_karaka_sign, primary_arudha_sign)
            act.update({"label": label, "start": entry.get("start"), "end": entry.get("end"),
                         "years": entry.get("years")})
            upcoming_ad.append(act)

    def pick_most_favourable(seq, current_label_prefix):
        """Highest activation_score; tiebreak: earliest start date."""
        cands = [x for x in seq if not x["label"].startswith(current_label_prefix)]
        if not cands: return None
        best = max(cands, key=lambda x: (x["activation_score"], -SIGNS.index(x["rasi"])))
        if best["activation_score"] == 0:
            return {"rasi": None,
                    "note": "No upcoming period in the scored window strongly activates the primary Karaka or Arudha.",
                    "scored_window": len(cands)}
        return best

    most_favourable_md = pick_most_favourable(upcoming_md, "current_mahadasha")
    most_favourable_ad = pick_most_favourable(upcoming_ad, "current_antardasha")

    out = {
        "question_inputs": {
            "primary_karaka": {
                "abbr": primary_karaka_abbr,
                "planet": primary_karaka_planet,
                "d1_sign": primary_karaka_sign,
            } if primary_karaka_abbr else None,
            "primary_arudha": {
                "abbr": primary_arudha_abbr,
                "d1_sign": primary_arudha_sign,
            } if primary_arudha_abbr else None,
            "today": today,
            "upcoming_window_periods": upcoming_window,
        },
        "mahadasha_activation": upcoming_md,
        "antardasha_activation": upcoming_ad,
        "most_favourable_upcoming_md": most_favourable_md,
        "most_favourable_upcoming_ad": most_favourable_ad,
        "interpretation_notes": [
            "activation_score counts how many of the 5 flags are true for that Rasi.",
            "Higher score = the Dasha period directly contains or aspects the question's primary Karaka or Arudha.",
            "Argala on Dasha Rasi: planets in 2/4/5/11 from Rasi support; 12/3/9/10 obstruct.",
            "The LLM should weigh these signals against composite synthesis priority order.",
        ],
    }
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
