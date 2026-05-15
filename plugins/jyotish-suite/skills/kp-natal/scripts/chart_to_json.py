#!/usr/bin/env python3
"""
KP Natal Chart Markdown -> Normalized JSON
==========================================
Parses the user's natal KP chart markdown into the schema consumed by
`lookup_significators.py` and the subagents.

Expected markdown sections (case-insensitive, flexible whitespace):
- "CUSPAL POSITIONS" table with columns: Cusp | Degree | Sign | Star | Sub | SS
- "PLANETARY POSITIONS" table with columns:
    Planet | Degree | Sign | Star | Sub | SS | Retro
- "BIRTH DETAILS" / "Native:" / "Born:" / "Place:" optional header block

Degree fields may be "ddd-mm-ss", "dd-mm-ss", "ddd:mm:ss", or decimal "123.45".

Output JSON schema:
{
  "native": {"name": "...", "born": "...", "place": "...", "ayanamsa": "..."},
  "cusps":   [{"cusp": 1, "lon": 12.50, "sign": "Aries", "sign_lord": "Mars",
               "star_lord": "Ketu", "sub_lord": "Venus", "sub_sub_lord": "Mercury"}, ...],
  "planets": [{"name": "Sun", "lon": 105.30, "sign": "Cancer", "sign_lord": "Moon",
               "star_lord": "Saturn", "sub_lord": "Mercury", "sub_sub_lord": "Ketu",
               "retro": false}, ...],
  "significators_table": { "1": ["Sun", "Mars"], ... }   # optional, if chart provides
}

Usage:
    python chart_to_json.py --in chart.md
    python chart_to_json.py < chart.md
"""

import argparse
import json
import re
import sys


SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
         "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
SIGN_LORDS = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury", "Cancer": "Moon",
    "Leo": "Sun", "Virgo": "Mercury", "Libra": "Venus", "Scorpio": "Mars",
    "Sagittarius": "Jupiter", "Capricorn": "Saturn", "Aquarius": "Saturn",
    "Pisces": "Jupiter",
}

CUSP_HEADER_RE = re.compile(r"\bcuspal\s+positions\b", re.IGNORECASE)
PLANET_HEADER_RE = re.compile(r"\bplanet(ary)?\s+positions\b", re.IGNORECASE)
SIG_HEADER_RE = re.compile(r"\bsignificators\b", re.IGNORECASE)


def parse_degree(text):
    """Accept 'ddd-mm-ss', 'dd-mm-ss', 'ddd:mm:ss', or '123.45'. Return decimal lon."""
    text = text.strip().replace("'", "").replace('"', "").replace("°", " ")
    text = text.replace(":", "-")
    if re.match(r"^-?\d+(\.\d+)?$", text):
        return float(text) % 360.0
    parts = re.split(r"[\s\-]+", text)
    parts = [p for p in parts if p]
    if len(parts) >= 3:
        d, m, s = float(parts[0]), float(parts[1]), float(parts[2])
        return (d + m / 60 + s / 3600) % 360.0
    if len(parts) == 2:
        d, m = float(parts[0]), float(parts[1])
        return (d + m / 60) % 360.0
    raise ValueError(f"cannot parse degree: {text!r}")


def lon_to_sign(lon):
    idx = int((lon % 360) // 30)
    return SIGNS[idx]


def split_table_rows(block):
    """Take a markdown table block; return list of cell-lists, skipping header and separator."""
    rows = []
    for line in block.splitlines():
        line = line.strip()
        if not line or not line.startswith("|"):
            continue
        if re.match(r"^\|[-:|\s]+\|$", line):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        rows.append(cells)
    return rows


def find_section(md, header_re, max_chars=4000):
    m = header_re.search(md)
    if not m:
        return None
    start = m.end()
    rest = md[start:start + max_chars]
    table_start = rest.find("|")
    if table_start < 0:
        return None
    table = rest[table_start:]
    end_match = re.search(r"\n\n\S", table)
    if end_match:
        table = table[:end_match.start()]
    return table


def parse_cusps(md):
    block = find_section(md, CUSP_HEADER_RE)
    if not block:
        return []
    rows = split_table_rows(block)
    if not rows:
        return []
    header = [h.lower() for h in rows[0]]
    data_rows = rows[1:]
    if not any("cusp" in h or "house" in h for h in header):
        data_rows = rows
        header = ["cusp", "degree", "sign", "star", "sub", "ss"]

    def col(name_aliases):
        for alias in name_aliases:
            for i, h in enumerate(header):
                if alias in h:
                    return i
        return None

    i_cusp = col(["cusp", "house"])
    i_deg = col(["degree", "long"])
    i_sign = col(["sign"])
    i_star = col(["star", "nak"])
    i_sub = col(["sub-sub", "ss"]) if False else col(["sub "]) or col(["sub"])
    i_ss = None
    for i, h in enumerate(header):
        if "ss" in h or "sub-sub" in h or "sub sub" in h:
            i_ss = i

    if i_sub is not None and i_ss == i_sub:
        i_ss = None
        for i, h in enumerate(header):
            if i == i_sub:
                continue
            if "ss" in h or "sub-sub" in h or "sub sub" in h:
                i_ss = i
                break

    cusps = []
    for r in data_rows:
        if not r or not r[0]:
            continue
        try:
            cusp_num = int(re.sub(r"[^\d]", "", r[i_cusp])) if i_cusp is not None else len(cusps) + 1
            lon = parse_degree(r[i_deg]) if i_deg is not None else None
            sign = r[i_sign].title() if i_sign is not None else lon_to_sign(lon)
            star = r[i_star] if i_star is not None else None
            sub = r[i_sub] if i_sub is not None else None
            ss = r[i_ss] if i_ss is not None else None
            cusps.append({
                "cusp": cusp_num,
                "lon": lon,
                "sign": sign,
                "sign_lord": SIGN_LORDS.get(sign),
                "star_lord": star,
                "sub_lord": sub,
                "sub_sub_lord": ss,
            })
        except Exception as e:
            print(f"warn: skipping cusp row {r}: {e}", file=sys.stderr)
    return cusps


def parse_planets(md):
    block = find_section(md, PLANET_HEADER_RE)
    if not block:
        return []
    rows = split_table_rows(block)
    if not rows:
        return []
    header = [h.lower() for h in rows[0]]
    data_rows = rows[1:]

    def col(*aliases):
        for alias in aliases:
            for i, h in enumerate(header):
                if alias in h:
                    return i
        return None

    i_name = col("planet")
    i_deg = col("degree", "long")
    i_sign = col("sign")
    i_star = col("star", "nak")
    i_sub = col("sub")
    i_ss = None
    for i, h in enumerate(header):
        if "ss" in h or "sub-sub" in h or "sub sub" in h:
            i_ss = i
    if i_sub is not None and i_ss == i_sub:
        i_ss = None
        for i, h in enumerate(header):
            if i == i_sub:
                continue
            if "ss" in h or "sub-sub" in h or "sub sub" in h:
                i_ss = i
                break
    i_retro = col("retro")

    planets = []
    for r in data_rows:
        if not r or not r[0]:
            continue
        try:
            name = r[i_name].strip().title() if i_name is not None else None
            if not name:
                continue
            lon = parse_degree(r[i_deg]) if i_deg is not None else None
            sign = r[i_sign].title() if i_sign is not None and r[i_sign] else lon_to_sign(lon)
            star = r[i_star] if i_star is not None else None
            sub = r[i_sub] if i_sub is not None else None
            ss = r[i_ss] if i_ss is not None else None
            retro = False
            if i_retro is not None:
                token = r[i_retro].strip().lower()
                retro = token in ("yes", "y", "r", "true", "retro", "retrograde")
            planets.append({
                "name": name,
                "lon": lon,
                "sign": sign,
                "sign_lord": SIGN_LORDS.get(sign),
                "star_lord": star,
                "sub_lord": sub,
                "sub_sub_lord": ss,
                "retro": retro,
            })
        except Exception as e:
            print(f"warn: skipping planet row {r}: {e}", file=sys.stderr)
    return planets


def parse_native_block(md):
    out = {}
    for key, label in [("name", "Native"), ("born", "Born"), ("place", "Place"),
                       ("ayanamsa", "Ayanamsa")]:
        m = re.search(rf"{label}\s*[:\-]\s*(.+)", md, re.IGNORECASE)
        if m:
            out[key] = m.group(1).strip().split("\n")[0]
    return out


def parse_significators_table(md):
    block = find_section(md, SIG_HEADER_RE)
    if not block:
        return {}
    rows = split_table_rows(block)
    if not rows or len(rows) < 2:
        return {}
    out = {}
    for r in rows[1:]:
        if len(r) < 2:
            continue
        try:
            h = int(re.sub(r"[^\d]", "", r[0]))
            planets = [p.strip() for p in re.split(r"[,\s]+", r[1]) if p.strip()]
            out[str(h)] = planets
        except Exception:
            continue
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--in", dest="input", help="Path to chart .md. Reads stdin if omitted.")
    args = parser.parse_args()

    if args.input:
        with open(args.input) as f:
            md = f.read()
    else:
        md = sys.stdin.read()

    chart = {
        "native": parse_native_block(md),
        "cusps": parse_cusps(md),
        "planets": parse_planets(md),
        "significators_table": parse_significators_table(md),
    }

    if len(chart["cusps"]) != 12:
        print(f"warn: expected 12 cusps, got {len(chart['cusps'])}", file=sys.stderr)
    if len(chart["planets"]) < 9:
        print(f"warn: expected >=9 planets, got {len(chart['planets'])}", file=sys.stderr)

    print(json.dumps(chart, indent=2))


if __name__ == "__main__":
    main()
