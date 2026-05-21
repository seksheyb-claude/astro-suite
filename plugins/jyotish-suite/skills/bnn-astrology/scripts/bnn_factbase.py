#!/usr/bin/env python3
"""
BNN Factbase Computer.

Reads a structured chart (D1 + D9 + optional DOB) and emits a deterministic
factbase JSON covering every mechanical fact the BNN Wave 2 interpretive
agents need — so the LLM agents do interpretation only, never computation.

Per chart (d1, d9), the factbase contains:
  - sign_layout         : planets occupying each sign
  - degree_flags        : per planet — Cb / Gd / MB / PK / Sd / PW / CC tags
  - degree_flag_detail  : the specific values behind each flag
  - dignity             : exalted / debilitated / own / friendly / neutral / enemy
  - mutual_aspects      : planet pairs aspecting each other within 3 deg
  - karaka_dossiers     : per requested Karaka, all 8 BNN positions pre-resolved
                          (karaka_sign, 2nd, 12th, 5th, 9th, 3rd, 11th, 7th) —
                          each with sign, field, sign lord, occupants
                          (relationship + dignity + flags + retrograde +
                          significations) and aspectors (aspect type +
                          relationship + orb + flags) and the empty-flag.
Top level:
  - vargottama          : planets in the same sign in D1 and D9
  - dasha               : Vimshottari sequence + current MD/AD + MD/AD-lord
                          relationship to each requested Karaka

The Karaka dossier is the deterministic skeleton of methodology.md Section 2
Steps A-F. Agents read it and write narrative; they never count signs, look
up fields/relationships, or compute orbs.

The canonical source of truth for all rules is the BNN reference files
shipped with the skill. This script's tables MUST match them. When the
references update, update this script and the unit fixtures together.

Input  : JSON via --chart <path> or stdin
Output : JSON to stdout
Flags  : --karakas <CSV>  build dossiers only for these (MD/AD lords auto-added)
         --verbose        also include the raw aspect_pre_map
         --pretty         pretty-print
Exit   : 0 on success, non-zero with stderr message on any parse / rule error
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any


SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]
SIGN_INDEX = {s: i for i, s in enumerate(SIGNS)}

PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]


# ---------------------------------------------------------------------------
# Aspect rules (Parashari Graha Drishti) — per references/aspects.md L7-22
# Every planet casts 7th. Special aspects:
ASPECT_OFFSETS: dict[str, list[int]] = {
    "Sun":     [7],
    "Moon":    [7],
    "Mars":    [4, 7, 8],
    "Mercury": [7],
    "Jupiter": [5, 7, 9],
    "Venus":   [7],
    "Saturn":  [3, 7, 10],
    "Rahu":    [5, 7, 9],
    "Ketu":    [5, 7, 9],
}


# ---------------------------------------------------------------------------
# Combustion orbs from Sun — degree-flags.md L7-20
# Mercury behind Sun gets the orb; superior conjunction (Mercury "ahead") exempt.
# Without a true ecliptic longitude diff we treat combustion as |delta| within orb.
COMBUSTION_ORB: dict[str, float] = {
    "Moon":    12.0,
    "Mars":    17.0,
    "Mercury": 14.0,
    "Jupiter": 11.0,
    "Venus":   10.0,
    "Saturn":  15.0,
}


# ---------------------------------------------------------------------------
# Mrityu Bhaga death degrees — degree-flags.md L42-50
# rows = planet, columns = sign 0..11 (Aries..Pisces).
# Rahu/Ketu rows omitted (not in canonical table).
MRITYU_BHAGA: dict[str, list[int]] = {
    "Sun":     [20,  9, 12,  6,  3, 24, 21, 18, 15, 12,  9, 27],
    "Moon":    [26, 12, 13, 25, 24, 11, 26, 14, 13, 25, 25, 12],
    "Mars":    [ 2, 28, 14, 11, 10, 27,  4, 11, 13, 19, 28, 14],
    "Mercury": [15, 14, 13, 12, 11, 10,  9,  8,  7,  6,  5,  4],
    "Jupiter": [11, 29, 14, 20, 18, 15, 14, 21, 29, 10, 13, 28],
    "Venus":   [ 9, 23, 24, 23, 24, 23,  9, 15, 22, 24, 23, 15],
    "Saturn":  [21, 20, 16, 18, 17, 16, 21, 22, 19, 20, 23, 24],
}
MB_ORB = 1.0  # +/- 1 degree


# ---------------------------------------------------------------------------
# Pushkara Bhaga single auspicious degrees — degree-flags.md L62-74
PUSHKARA_BHAGA: dict[str, list[int]] = {
    "Aries":       [21],
    "Taurus":      [14],
    "Gemini":      [7, 21],
    "Cancer":      [12],
    "Leo":         [17, 22],
    "Virgo":       [11],
    "Libra":       [20],
    "Scorpio":     [5, 19],
    "Sagittarius": [11, 23],
    "Capricorn":   [10, 22],
    "Aquarius":    [14, 20],
    "Pisces":      [9, 27],
}
PK_ORB = 1.0


# ---------------------------------------------------------------------------
# Gandanta junctions — degree-flags.md L28-32
# Each entry: (sign_with_late_zone, sign_with_early_zone)
GANDANTA_PAIRS = [("Cancer", "Leo"), ("Scorpio", "Sagittarius"), ("Pisces", "Aries")]


# ---------------------------------------------------------------------------
# Planetary War — degree-flags.md L91-103
# Only Mars, Mercury, Jupiter, Venus, Saturn are eligible.
PW_ELIGIBLE = {"Mars", "Mercury", "Jupiter", "Venus", "Saturn"}


# ---------------------------------------------------------------------------
# Dignity — exaltation / debilitation / own / moolatrikona
EXALTATION: dict[str, tuple[str, float]] = {
    "Sun":     ("Aries", 10.0),
    "Moon":    ("Taurus", 3.0),
    "Mars":    ("Capricorn", 28.0),
    "Mercury": ("Virgo", 15.0),
    "Jupiter": ("Cancer", 5.0),
    "Venus":   ("Pisces", 27.0),
    "Saturn":  ("Libra", 20.0),
    "Rahu":    ("Taurus", 20.0),  # Parashara-leaning; commonly cited
    "Ketu":    ("Scorpio", 20.0),
}
DEBILITATION: dict[str, str] = {
    "Sun":     "Libra",
    "Moon":    "Scorpio",
    "Mars":    "Cancer",
    "Mercury": "Pisces",
    "Jupiter": "Capricorn",
    "Venus":   "Virgo",
    "Saturn":  "Aries",
    "Rahu":    "Scorpio",
    "Ketu":    "Taurus",
}
OWN_SIGNS: dict[str, list[str]] = {
    "Sun":     ["Leo"],
    "Moon":    ["Cancer"],
    "Mars":    ["Aries", "Scorpio"],
    "Mercury": ["Gemini", "Virgo"],
    "Jupiter": ["Sagittarius", "Pisces"],
    "Venus":   ["Taurus", "Libra"],
    "Saturn":  ["Capricorn", "Aquarius"],
}

# Natural relationships — karaka-tables.md L66-76
NATURAL_RELATIONS: dict[str, dict[str, str]] = {
    "Sun":     {"Moon": "F", "Mars": "F", "Jupiter": "F", "Mercury": "N",
                "Venus": "E", "Saturn": "E", "Rahu": "E", "Ketu": "E"},
    "Moon":    {"Sun": "F", "Mercury": "F", "Mars": "N", "Jupiter": "N",
                "Venus": "N", "Saturn": "N", "Rahu": "E", "Ketu": "E"},
    "Mars":    {"Sun": "F", "Moon": "F", "Jupiter": "F", "Venus": "N",
                "Saturn": "N", "Ketu": "N", "Mercury": "E", "Rahu": "E"},
    "Mercury": {"Sun": "F", "Venus": "F", "Rahu": "F", "Mars": "N",
                "Jupiter": "N", "Saturn": "N", "Moon": "E", "Ketu": "E"},
    "Jupiter": {"Sun": "F", "Moon": "F", "Mars": "F", "Saturn": "N",
                "Mercury": "E", "Venus": "E", "Rahu": "E", "Ketu": "E"},
    "Venus":   {"Mercury": "F", "Saturn": "F", "Rahu": "F", "Mars": "N",
                "Jupiter": "N", "Sun": "E", "Moon": "E", "Ketu": "E"},
    "Saturn":  {"Mercury": "F", "Venus": "F", "Rahu": "F", "Jupiter": "N",
                "Sun": "E", "Moon": "E", "Mars": "E", "Ketu": "E"},
    "Rahu":    {"Mercury": "F", "Venus": "F", "Saturn": "F", "Mars": "N",
                "Jupiter": "N", "Sun": "E", "Moon": "E", "Ketu": "E"},
    "Ketu":    {"Mars": "F", "Venus": "F", "Mercury": "N", "Saturn": "N",
                "Sun": "E", "Moon": "E", "Jupiter": "E", "Rahu": "E"},
}


# ---------------------------------------------------------------------------
# Vimshottari Dasha — methodology.md L156-168
# 27 Nakshatras, each 13°20' (800 arcmin) starting from Aries 0°.
NAKSHATRA_LORDS = [
    "Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury",
] * 3  # repeats 3x to cover 27 nakshatras
DASHA_YEARS: dict[str, int] = {
    "Sun": 6, "Moon": 10, "Mars": 7, "Rahu": 18, "Jupiter": 16,
    "Saturn": 19, "Mercury": 17, "Ketu": 7, "Venus": 20,
}
DASHA_ORDER = ["Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury", "Ketu", "Venus"]
NAKSHATRA_SPAN_DEG = 360.0 / 27.0  # 13.333...
YEAR_DAYS = 365.25


# ---------------------------------------------------------------------------
# Sign field domains — karaka-tables.md 1B (L46-58)
SIGN_FIELDS: dict[str, str] = {
    "Aries":       "Self, initiative, head, beginnings, courage, independence",
    "Taurus":      "Wealth, food, face, stability, accumulated resources, beauty",
    "Gemini":      "Communication, siblings, short journeys, intellect, trade",
    "Cancer":      "Home, mother, emotions, water, comfort, nurturing",
    "Leo":         "Authority, father, government, spine, confidence, leadership",
    "Virgo":       "Service, health, enemies, debts, analysis, daily work",
    "Libra":       "Partnerships, trade, legal matters, relationships, balance",
    "Scorpio":     "Transformation, secrets, inheritance, occult, hidden matters",
    "Sagittarius": "Dharma, higher learning, fortune, philosophy, long travel",
    "Capricorn":   "Career, discipline, structure, bones, public duty, ambition",
    "Aquarius":    "Gains, networks, elder siblings, innovation, social causes",
    "Pisces":      "Liberation, foreign, spirituality, expenses, dissolution",
}


# ---------------------------------------------------------------------------
# Natural Karaka primary significations — karaka-tables.md 1A (L11-19)
NATURAL_KARAKA_SIGNIFICATIONS: dict[str, str] = {
    "Sun":     "Soul, self, father, authority, government, career (authority-based), vitality",
    "Moon":    "Mother, mind, emotions, public, masses, liquids, travel",
    "Mars":    "Siblings (younger), property, land, energy, courage, disputes, surgery",
    "Mercury": "Intellect, communication, business, friends, maternal uncle, skin",
    "Jupiter": "Wisdom, children, wealth, husband (female charts), teacher, dharma",
    "Venus":   "Wife/partner (male charts), vehicles, comforts, arts, beauty, relationships",
    "Saturn":  "Longevity, discipline, service, career (labour/service), masses, delays",
    "Rahu":    "Foreign, unconventional, obsession, paternal grandfather, technology",
    "Ketu":    "Liberation, past life, spirituality, maternal grandfather, detachment",
}


# ---------------------------------------------------------------------------
# BNN positions counted by sign FROM the Karaka's sign — methodology.md Section 2.
# (label, sign-offset). karaka_sign = same sign. 2nd = +1, 12th = +11, etc.
BNN_POSITIONS: list[tuple[str, int]] = [
    ("karaka_sign", 0),
    ("2nd", 1),
    ("12th", 11),
    ("5th", 4),
    ("9th", 8),
    ("3rd", 2),
    ("11th", 10),
    ("7th", 6),
]


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class PlanetPos:
    sign: str
    longitude_in_sign: float | None  # 0..30, degrees. None when caller did not supply degrees.
    retrograde: bool = False

    @property
    def sign_idx(self) -> int:
        return SIGN_INDEX[self.sign]

    @property
    def abs_longitude(self) -> float | None:
        """0..360 ecliptic longitude derived from sign and in-sign degree, or None."""
        if self.longitude_in_sign is None:
            return None
        return self.sign_idx * 30.0 + self.longitude_in_sign

    @property
    def has_degree(self) -> bool:
        return self.longitude_in_sign is not None


@dataclass
class Chart:
    lagna_sign: str | None
    lagna_degree: float | None
    planets: dict[str, PlanetPos] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Chart parsing
# ---------------------------------------------------------------------------

def parse_chart(d: dict[str, Any]) -> Chart:
    lagna = d.get("lagna") or {}
    chart = Chart(
        lagna_sign=lagna.get("sign"),
        lagna_degree=lagna.get("degree"),
    )
    for name, raw in (d.get("planets") or {}).items():
        if name not in PLANETS:
            raise ValueError(f"unknown planet name: {name}")
        sign = raw["sign"]
        if sign not in SIGN_INDEX:
            raise ValueError(f"unknown sign for {name}: {sign}")
        raw_long = raw.get("longitude_in_sign")
        lon = None if raw_long is None else float(raw_long)
        chart.planets[name] = PlanetPos(
            sign=sign,
            longitude_in_sign=lon,
            retrograde=bool(raw.get("retrograde", False)),
        )
    return chart


# ---------------------------------------------------------------------------
# Aspect pre-map
# ---------------------------------------------------------------------------

def _ordinal(n: int) -> str:
    """1 -> '1st', 2 -> '2nd', 3 -> '3rd', 4 -> '4th', ..."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def signs_aspected(planet: str, from_sign: str) -> list[tuple[int, str]]:
    """Return [(aspect_type_int, target_sign_name)] for `planet` placed in `from_sign`."""
    base = SIGN_INDEX[from_sign]
    out = []
    for offset in ASPECT_OFFSETS[planet]:
        target_idx = (base + offset - 1) % 12  # offset 1 = same sign; 7 = opposite
        out.append((offset, SIGNS[target_idx]))
    return out


def _occupants(target_sign: str, planets: dict[str, PlanetPos],
               from_planet: str, from_long_in_sign: float | None) -> list[dict[str, Any]]:
    """List planets in target_sign. Orb = |from.long_in_sign - occupant.long_in_sign|
    (aspects.md:122 — BNN orbs are in-sign degree differences, not absolute longitude).
    If either degree is missing, orb is None and weight will be sign-level moderate."""
    occs = []
    for name, pos in planets.items():
        if name == from_planet:
            continue
        if pos.sign != target_sign:
            continue
        if from_long_in_sign is None or pos.longitude_in_sign is None:
            orb: float | None = None
        else:
            orb = round(abs(from_long_in_sign - pos.longitude_in_sign), 2)
        occs.append({"planet": name, "orb_deg": orb})
    return occs


def build_aspect_pre_map(chart: Chart) -> list[dict[str, Any]]:
    out = []
    for name, pos in chart.planets.items():
        if name not in ASPECT_OFFSETS:
            continue
        long_in_sign = (None if pos.longitude_in_sign is None
                        else round(pos.longitude_in_sign, 2))
        entry: dict[str, Any] = {
            "planet": name,
            "sign": pos.sign,
            "longitude_in_sign": long_in_sign,
            "aspects": [],
        }
        for offset, tgt in signs_aspected(name, pos.sign):
            entry["aspects"].append({
                "target_sign": tgt,
                "aspect_type": _ordinal(offset),
                "occupants": _occupants(tgt, chart.planets, name, pos.longitude_in_sign),
            })
        out.append(entry)
    return out


def detect_mutual_aspects(chart: Chart) -> list[dict[str, Any]]:
    """aspects.md L60-68: both planets aspect each other AND in-sign degree
    difference within 3 deg. Skipped when either planet lacks a known degree."""
    out = []
    names = list(chart.planets.keys())
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            a_pos, b_pos = chart.planets[a], chart.planets[b]
            a_aspects_b = b_pos.sign in {s for _, s in signs_aspected(a, a_pos.sign)} \
                if a in ASPECT_OFFSETS else False
            b_aspects_a = a_pos.sign in {s for _, s in signs_aspected(b, b_pos.sign)} \
                if b in ASPECT_OFFSETS else False
            if not (a_aspects_b and b_aspects_a):
                continue
            if a_pos.longitude_in_sign is None or b_pos.longitude_in_sign is None:
                continue
            delta = abs(a_pos.longitude_in_sign - b_pos.longitude_in_sign)
            if delta <= 3.0:
                out.append({
                    "planet_a": a,
                    "planet_b": b,
                    "orb_deg": round(delta, 2),
                })
    return out


# ---------------------------------------------------------------------------
# Degree flag scans
# ---------------------------------------------------------------------------

def _angular_diff(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def flag_combust(chart: Chart) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    sun = chart.planets.get("Sun")
    if not sun or sun.longitude_in_sign is None:
        return out
    for name, pos in chart.planets.items():
        if name not in COMBUSTION_ORB or pos.longitude_in_sign is None:
            continue
        orb = _angular_diff(pos.abs_longitude, sun.abs_longitude)
        if orb <= COMBUSTION_ORB[name]:
            out[name] = {"orb_deg": round(orb, 2)}
    return out


def flag_gandanta(chart: Chart) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, pos in chart.planets.items():
        if pos.longitude_in_sign is None:
            continue
        for late_sign, early_sign in GANDANTA_PAIRS:
            if pos.sign == late_sign and pos.longitude_in_sign >= 26.0 + 40.0 / 60.0:
                out[name] = {"zone": f"{late_sign}->{early_sign}",
                             "longitude_in_sign": round(pos.longitude_in_sign, 2)}
                break
            if pos.sign == early_sign and pos.longitude_in_sign <= 3.0 + 20.0 / 60.0:
                out[name] = {"zone": f"{late_sign}->{early_sign}",
                             "longitude_in_sign": round(pos.longitude_in_sign, 2)}
                break
    return out


def flag_mrityu_bhaga(chart: Chart) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, pos in chart.planets.items():
        row = MRITYU_BHAGA.get(name)
        if not row or pos.longitude_in_sign is None:
            continue
        deathdeg = row[pos.sign_idx]
        if abs(pos.longitude_in_sign - deathdeg) <= MB_ORB:
            out[name] = {"death_deg": deathdeg,
                         "longitude_in_sign": round(pos.longitude_in_sign, 2)}
    return out


def flag_pushkara(chart: Chart) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, pos in chart.planets.items():
        if pos.longitude_in_sign is None:
            continue
        for pk_deg in PUSHKARA_BHAGA.get(pos.sign, []):
            if abs(pos.longitude_in_sign - pk_deg) <= PK_ORB:
                out[name] = {"pk_deg": pk_deg,
                             "longitude_in_sign": round(pos.longitude_in_sign, 2)}
                break
    return out


def flag_sandhi(chart: Chart) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for name, pos in chart.planets.items():
        d = pos.longitude_in_sign
        if d is None:
            continue
        if d < 1.0:
            out[name] = {"zone": "early", "longitude_in_sign": round(d, 2)}
        elif d >= 29.0:
            out[name] = {"zone": "late", "longitude_in_sign": round(d, 2)}
    return out


def flag_planetary_war(chart: Chart) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Return (pw_map, cc_map). pw within 1 deg, cc 2..5 deg."""
    pw: dict[str, dict[str, Any]] = {}
    cc: dict[str, dict[str, Any]] = {}
    by_sign: dict[str, list[str]] = {}
    for name, pos in chart.planets.items():
        if name in PW_ELIGIBLE and pos.longitude_in_sign is not None:
            by_sign.setdefault(pos.sign, []).append(name)
    for sign, names in by_sign.items():
        if len(names) < 2:
            continue
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                ap, bp = chart.planets[a], chart.planets[b]
                delta = abs(ap.longitude_in_sign - bp.longitude_in_sign)
                if delta < 1.0:
                    winner = a if ap.longitude_in_sign < bp.longitude_in_sign else b
                    loser  = b if winner == a else a
                    pw[loser] = {"opponent": winner, "orb_deg": round(delta, 2),
                                 "verdict": "defeated"}
                    pw.setdefault(winner, {"opponent": loser, "orb_deg": round(delta, 2),
                                            "verdict": "winner"})
                elif 2.0 <= delta <= 5.0:
                    cc[a] = {"opponent": b, "orb_deg": round(delta, 2)}
                    cc[b] = {"opponent": a, "orb_deg": round(delta, 2)}
    return pw, cc


def compute_degree_flags(chart: Chart) -> dict[str, list[str]]:
    """Run all six checks and emit one short tag list per planet."""
    cb = flag_combust(chart)
    gd = flag_gandanta(chart)
    mb = flag_mrityu_bhaga(chart)
    pk = flag_pushkara(chart)
    sd = flag_sandhi(chart)
    pw, cc = flag_planetary_war(chart)

    out: dict[str, list[str]] = {p: [] for p in chart.planets}
    for p in chart.planets:
        if p in cb: out[p].append("Cb")
        if p in gd: out[p].append("Gd")
        if p in mb: out[p].append("MB")
        if p in pk: out[p].append("PK")
        if p in sd: out[p].append("Sd")
        if p in pw:
            out[p].append("PW" if pw[p]["verdict"] == "defeated" else "PW-winner")
        if p in cc: out[p].append("CC")
    return out


def degree_flag_detail(chart: Chart) -> dict[str, Any]:
    """Full per-flag detail so agents can cite specific values."""
    pw, cc = flag_planetary_war(chart)
    return {
        "combust":        flag_combust(chart),
        "gandanta":       flag_gandanta(chart),
        "mrityu_bhaga":   flag_mrityu_bhaga(chart),
        "pushkara":       flag_pushkara(chart),
        "sandhi":         flag_sandhi(chart),
        "planetary_war":  pw,
        "close_contention": cc,
    }


# ---------------------------------------------------------------------------
# Dignity
# ---------------------------------------------------------------------------

def compute_dignity(chart: Chart) -> dict[str, str]:
    out: dict[str, str] = {}
    for name, pos in chart.planets.items():
        ex_sign = EXALTATION.get(name, (None, None))[0]
        if ex_sign and pos.sign == ex_sign:
            out[name] = "exalted"
            continue
        if DEBILITATION.get(name) == pos.sign:
            out[name] = "debilitated"
            continue
        if pos.sign in OWN_SIGNS.get(name, []):
            out[name] = "own"
            continue
        # Owners of the sign of pos:
        sign_lord = _sign_lord(pos.sign)
        if sign_lord is None:
            out[name] = "neutral"
            continue
        rel = NATURAL_RELATIONS.get(name, {}).get(sign_lord, "N")
        out[name] = {"F": "friendly", "N": "neutral", "E": "enemy"}[rel]
    return out


def _sign_lord(sign: str) -> str | None:
    for lord, signs in OWN_SIGNS.items():
        if sign in signs:
            return lord
    return None


# ---------------------------------------------------------------------------
# Vargottama
# ---------------------------------------------------------------------------

def detect_vargottama(d1: Chart, d9: Chart) -> list[str]:
    out = []
    for name, p1 in d1.planets.items():
        p9 = d9.planets.get(name)
        if p9 and p9.sign == p1.sign:
            out.append(name)
    return out


# ---------------------------------------------------------------------------
# Vimshottari Dasha
# ---------------------------------------------------------------------------

def _moon_nakshatra_info(moon_abs_long: float) -> tuple[int, str, float]:
    """Return (nakshatra_index, lord, fraction_consumed_0_to_1)."""
    idx = int(moon_abs_long // NAKSHATRA_SPAN_DEG)
    if idx >= 27:
        idx = 26
    lord = NAKSHATRA_LORDS[idx]
    start_deg = idx * NAKSHATRA_SPAN_DEG
    consumed = (moon_abs_long - start_deg) / NAKSHATRA_SPAN_DEG
    return idx, lord, consumed


def compute_vimshottari(birth_iso: str, moon_abs_long: float, horizon_years: int = 50
                         ) -> dict[str, Any]:
    """Compute the Vimshottari MD sequence starting from birth."""
    try:
        birth = datetime.fromisoformat(birth_iso)
    except ValueError as exc:
        raise ValueError(f"unparseable birth datetime: {birth_iso}") from exc
    if birth.tzinfo is None:
        birth = birth.replace(tzinfo=timezone.utc)

    _, start_lord, consumed = _moon_nakshatra_info(moon_abs_long)
    md_years = DASHA_YEARS[start_lord]
    md_start = birth - timedelta(days=consumed * md_years * YEAR_DAYS)

    sequence: list[dict[str, Any]] = []
    start_idx = DASHA_ORDER.index(start_lord)
    cursor = md_start
    horizon = birth + timedelta(days=horizon_years * YEAR_DAYS)
    i = 0
    while cursor < horizon and i < 30:
        lord = DASHA_ORDER[(start_idx + i) % len(DASHA_ORDER)]
        years = DASHA_YEARS[lord]
        end = cursor + timedelta(days=years * YEAR_DAYS)
        sequence.append({
            "lord": lord,
            "start": cursor.date().isoformat(),
            "end":   end.date().isoformat(),
            "years": years,
        })
        cursor = end
        i += 1

    now = datetime.now(timezone.utc)
    current_md: dict[str, Any] | None = None
    for md in sequence:
        if md["start"] <= now.date().isoformat() < md["end"]:
            current_md = md
            break

    current_ad: dict[str, Any] | None = None
    if current_md:
        current_ad = _antardasha_for(current_md, now)

    return {
        "starting_md_lord": start_lord,
        "starting_md_balance_years": round(md_years * (1.0 - consumed), 3),
        "sequence": sequence,
        "current_md": current_md,
        "current_ad": current_ad,
        "as_of": now.date().isoformat(),
    }


def _antardasha_for(md: dict[str, Any], now: datetime) -> dict[str, Any] | None:
    """Compute the antardasha (AD) currently running inside the given MD."""
    md_lord = md["lord"]
    md_start = datetime.fromisoformat(md["start"]).replace(tzinfo=timezone.utc)
    md_years = md["years"]
    md_total_days = md_years * YEAR_DAYS
    start_idx = DASHA_ORDER.index(md_lord)
    cursor = md_start
    for i in range(9):
        ad_lord = DASHA_ORDER[(start_idx + i) % len(DASHA_ORDER)]
        ad_years = md_years * DASHA_YEARS[ad_lord] / 120.0
        ad_days = ad_years * YEAR_DAYS
        ad_end = cursor + timedelta(days=ad_days)
        if cursor <= now < ad_end:
            return {
                "lord": ad_lord,
                "start": cursor.date().isoformat(),
                "end":   ad_end.date().isoformat(),
                "years": round(ad_years, 3),
            }
        cursor = ad_end
        _ = md_total_days  # silence linter
    return None


# ---------------------------------------------------------------------------
# Karaka-relative position dossier — moves the deterministic skeleton of
# methodology.md Section 2 Steps A-F off the LLM and into the script.
# ---------------------------------------------------------------------------

def karaka_relationship(karaka: str, other: str) -> str:
    """Natural relationship of `other` toward `karaka` (karaka-tables.md 1C)."""
    if karaka == other:
        return "self"
    code = NATURAL_RELATIONS.get(karaka, {}).get(other)
    return {"F": "friend", "N": "neutral", "E": "enemy"}.get(code or "", "neutral")


def build_sign_layout(chart: Chart) -> dict[str, list[str]]:
    """Map each sign to the planets occupying it. Also serves the Phase 2 display."""
    layout: dict[str, list[str]] = {s: [] for s in SIGNS}
    for name, pos in chart.planets.items():
        layout[pos.sign].append(name)
    return layout


def _aspectors_of_sign(target_sign: str, chart: Chart) -> list[tuple[str, str]]:
    """Return [(planet, aspect_type)] for every planet casting Graha Drishti on target_sign."""
    out = []
    for name, pos in chart.planets.items():
        if name not in ASPECT_OFFSETS:
            continue
        for offset, sign in signs_aspected(name, pos.sign):
            if sign == target_sign:
                out.append((name, _ordinal(offset)))
    return out


def build_karaka_dossier(chart: Chart, karaka: str, sign_layout: dict[str, list[str]],
                         flags: dict[str, list[str]], dignity: dict[str, str]
                         ) -> dict[str, Any]:
    """Pre-resolve all 8 BNN positions for one Karaka. Pure deterministic skeleton —
    the LLM agent then does interpretation only."""
    kpos = chart.planets[karaka]
    ksign_idx = kpos.sign_idx
    positions: list[dict[str, Any]] = []

    for label, offset in BNN_POSITIONS:
        tgt_sign = SIGNS[(ksign_idx + offset) % 12]
        occ_names = sign_layout.get(tgt_sign, [])

        occupants: list[dict[str, Any]] = []
        for name in occ_names:
            if name == karaka and label == "karaka_sign":
                continue  # the Karaka is not its own conjunct (Step B excludes it)
            p = chart.planets[name]
            occupants.append({
                "planet": name,
                "relationship": karaka_relationship(karaka, name),
                "dignity": dignity.get(name),
                "flags": flags.get(name, []),
                "retrograde": p.retrograde,
                "longitude_in_sign": p.longitude_in_sign,
                "significations": NATURAL_KARAKA_SIGNIFICATIONS.get(name, ""),
            })

        aspectors: list[dict[str, Any]] = []
        for pname, atype in _aspectors_of_sign(tgt_sign, chart):
            ppos = chart.planets[pname]
            orbs: list[dict[str, Any]] = []
            for occ in occ_names:
                opos = chart.planets[occ]
                if ppos.longitude_in_sign is None or opos.longitude_in_sign is None:
                    orbs.append({"to": occ, "orb_deg": None})
                else:
                    orbs.append({"to": occ,
                                 "orb_deg": round(abs(ppos.longitude_in_sign
                                                      - opos.longitude_in_sign), 2)})
            aspectors.append({
                "planet": pname,
                "aspect_type": atype,
                "relationship": karaka_relationship(karaka, pname),
                "flags": flags.get(pname, []),
                "orbs_to_occupants": orbs,
            })

        sign_lord = _sign_lord(tgt_sign)
        positions.append({
            "position": label,
            "sign": tgt_sign,
            "field": SIGN_FIELDS[tgt_sign],
            "sign_lord": sign_lord,
            "sign_lord_flags": flags.get(sign_lord, []) if sign_lord else [],
            "occupants": occupants,
            "aspectors": aspectors,
            "truly_empty": not occupants and not aspectors,
        })

    return {
        "karaka": karaka,
        "significations": NATURAL_KARAKA_SIGNIFICATIONS.get(karaka, ""),
        "sign": kpos.sign,
        "sign_field": SIGN_FIELDS[kpos.sign],
        "longitude_in_sign": kpos.longitude_in_sign,
        "dignity": dignity.get(karaka),
        "flags": flags.get(karaka, []),
        "retrograde": kpos.retrograde,
        "positions": positions,
    }


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def build_chart_facts(chart: Chart, karakas: list[str],
                      verbose: bool = False) -> dict[str, Any]:
    flags = compute_degree_flags(chart)
    dignity = compute_dignity(chart)
    sign_layout = build_sign_layout(chart)

    dossiers: dict[str, Any] = {}
    for k in karakas:
        if k in chart.planets:
            dossiers[k] = build_karaka_dossier(chart, k, sign_layout, flags, dignity)

    facts: dict[str, Any] = {
        "sign_layout":        sign_layout,
        "degree_flags":       flags,
        "degree_flag_detail": degree_flag_detail(chart),
        "dignity":            dignity,
        "mutual_aspects":     detect_mutual_aspects(chart),
        "karaka_dossiers":    dossiers,
    }
    if verbose:
        facts["aspect_pre_map"] = build_aspect_pre_map(chart)
    return facts


def compute_factbase(payload: dict[str, Any], karakas: list[str] | None = None,
                     verbose: bool = False) -> dict[str, Any]:
    d1_raw = payload.get("d1")
    if not d1_raw:
        raise ValueError("payload missing 'd1' chart")
    d1 = parse_chart(d1_raw)

    d9: Chart | None = None
    if payload.get("d9"):
        d9 = parse_chart(payload["d9"])

    # Interpretively-requested Karakas (default: all 9).
    requested = list(karakas) if karakas else list(PLANETS)
    for k in requested:
        if k not in PLANETS:
            raise ValueError(f"unknown Karaka requested: {k}")

    # Compute Dasha first so MD/AD lords can be folded into the dossier set.
    dob = payload.get("dob") or {}
    dasha: dict[str, Any] | None
    if dob.get("datetime"):
        moon = d1.planets.get("Moon")
        if not moon:
            raise ValueError("DOB given but Moon position missing in D1")
        if moon.longitude_in_sign is None:
            raise ValueError("DOB given but Moon has no degree — cannot derive Nakshatra")
        dasha = compute_vimshottari(
            birth_iso=dob["datetime"],
            moon_abs_long=moon.abs_longitude,
            horizon_years=int(dob.get("horizon_years", 50)),
        )
    else:
        # If the caller already knew the current MD/AD, pass it through.
        dasha = payload.get("dasha")

    # Auto-add current MD/AD lords so the Dasha analyst gets their dossiers too.
    dossier_set = list(requested)
    if dasha:
        for key in ("current_md", "current_ad"):
            node = dasha.get(key)
            if node and node.get("lord") and node["lord"] not in dossier_set:
                dossier_set.append(node["lord"])

    out: dict[str, Any] = {"d1": build_chart_facts(d1, dossier_set, verbose)}
    if d9 is not None:
        out["d9"] = build_chart_facts(d9, dossier_set, verbose)
        out["vargottama"] = detect_vargottama(d1, d9)
    else:
        out["d9"] = None
        out["vargottama"] = []

    # Pre-resolve MD/AD lord relationship to each requested Karaka.
    if dasha and dasha.get("current_md"):
        md_lord = dasha["current_md"].get("lord")
        ad_lord = (dasha.get("current_ad") or {}).get("lord")
        dasha["relationships"] = {
            k: {
                "md": karaka_relationship(k, md_lord) if md_lord else None,
                "ad": karaka_relationship(k, ad_lord) if ad_lord else None,
            }
            for k in requested
        }
    out["dasha"] = dasha
    out["requested_karakas"] = requested
    return out


def _load_payload(args: argparse.Namespace) -> dict[str, Any]:
    if args.chart:
        with open(args.chart, "r", encoding="utf-8") as f:
            return json.load(f)
    raw = sys.stdin.read()
    if not raw.strip():
        raise ValueError("no input on stdin; pass --chart <path> or pipe JSON")
    return json.loads(raw)


def main() -> int:
    p = argparse.ArgumentParser(description="BNN factbase computer.")
    p.add_argument("--chart", help="Path to chart JSON. If omitted, reads stdin.")
    p.add_argument("--karakas",
                   help="Comma-separated Karaka planet names to build dossiers for "
                        "(e.g. 'Sun,Venus,Saturn'). Current MD/AD lords are added "
                        "automatically. Default: all 9 planets.")
    p.add_argument("--verbose", action="store_true",
                   help="Include the raw aspect_pre_map for debugging.")
    p.add_argument("--pretty", action="store_true", help="Pretty-print output.")
    args = p.parse_args()

    karakas = None
    if args.karakas:
        karakas = [k.strip() for k in args.karakas.split(",") if k.strip()]

    payload = _load_payload(args)
    factbase = compute_factbase(payload, karakas=karakas, verbose=args.verbose)

    if args.pretty:
        json.dump(factbase, sys.stdout, indent=2)
    else:
        json.dump(factbase, sys.stdout)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001 - surface every error to stderr.
        sys.stderr.write(f"bnn_factbase: ERROR: {e}\n")
        sys.exit(1)
