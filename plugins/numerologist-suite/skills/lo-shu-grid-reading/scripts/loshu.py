#!/usr/bin/env python3
"""Lo Shu grid calculator.

Computes everything deterministic about a Lo Shu / Vedic numerology grid so the
reading never depends on mental arithmetic: grid digit counts, Mulank (driver),
Bhagyank (conductor), classic "working numbers", line (arrow/plane) status and
the Feng Shui Kua number.

Usage:
  python loshu.py --dob 15-05-1990 [--gender m|f|none]
                  [--method vedic|working|both] [--layout vedic|loshu]

DOB format: DD-MM-YYYY (or DD/MM/YYYY, or ISO YYYY-MM-DD). Output is JSON.
"""
import argparse
import json
import sys
from collections import Counter
from datetime import date

# Grid layouts, top row first. "vedic" is the 3-6-9 / 2-5-8 / 1-4-7 layout used
# in Indian and Pythagorean numerology; "loshu" is the classical magic square
# (every row, column and diagonal sums to 15).
LAYOUTS = {
    "vedic": [[3, 6, 9], [2, 5, 8], [1, 4, 7]],
    "loshu": [[4, 9, 2], [3, 5, 7], [8, 1, 6]],
}

# (numbers, kind, name when all three digits are present, name when none are)
LINES = {
    "vedic": [
        ("3-6-9", "row", "Arrow of Intellect", "Arrow of Poor Memory"),
        ("2-5-8", "row", "Arrow of Emotional Balance", "Arrow of Over-sensitivity"),
        ("1-4-7", "row", "Arrow of Practicality", "Arrow of Impracticality"),
        ("1-2-3", "column", "Arrow of Planning", "Arrow of Confusion"),
        ("4-5-6", "column", "Arrow of Willpower", "Arrow of Frustration"),
        ("7-8-9", "column", "Arrow of Activity", "Arrow of Passivity"),
        ("1-5-9", "diagonal", "Arrow of Determination", "Arrow of Resignation"),
        ("3-5-7", "diagonal", "Arrow of Spirituality", "Arrow of Skepticism"),
    ],
    "loshu": [
        ("4-9-2", "row", "Mental plane", "Mental plane empty"),
        ("3-5-7", "row", "Emotional plane", "Emotional plane empty"),
        ("8-1-6", "row", "Practical plane", "Practical plane empty"),
        ("4-3-8", "column", "Thought plane", "Thought plane empty"),
        ("9-5-1", "column", "Will plane", "Will plane empty"),
        ("2-7-6", "column", "Action plane", "Action plane empty"),
        ("4-5-6", "diagonal", "Diagonal 4-5-6", "Diagonal 4-5-6 empty"),
        ("2-5-8", "diagonal", "Diagonal 2-5-8", "Diagonal 2-5-8 empty"),
    ],
}

PLANETS = {1: "Sun", 2: "Moon", 3: "Jupiter", 4: "Rahu", 5: "Mercury",
           6: "Venus", 7: "Ketu", 8: "Saturn", 9: "Mars"}


def reduce_digit(n):
    """Reduce to a single digit 1-9 (no master numbers, as in Indian practice)."""
    n = abs(n)
    while n > 9:
        n = sum(int(c) for c in str(n))
    return n


def parse_dob(text):
    t = text.strip().replace("/", "-").replace(".", "-")
    parts = t.split("-")
    if len(parts) != 3:
        raise ValueError("DOB must look like DD-MM-YYYY")
    if len(parts[0]) == 4:  # ISO
        y, m, d = (int(p) for p in parts)
    else:
        d, m, y = (int(p) for p in parts)
    return date(y, m, d)  # validates the calendar date


def nonzero_digits(n):
    return [int(c) for c in str(abs(n)) if c != "0"]


def working_numbers(dob):
    """Classic Lo Shu 'working numbers' from the four DOB steps."""
    all_digits = f"{dob.day:02d}{dob.month:02d}{dob.year}"
    first = sum(int(c) for c in all_digits)
    second = reduce_digit(first)
    first_day_digit = next((int(c) for c in f"{dob.day:02d}" if c != "0"), 0)
    raw_third = first - 2 * first_day_digit
    third = abs(raw_third)
    fourth = reduce_digit(third)
    return {
        "first": first, "second": second, "third": third, "fourth": fourth,
        "third_was_negative": raw_third < 0,
    }


def line_report(counts, layout):
    out = []
    for triple, kind, full_name, empty_name in LINES[layout]:
        nums = [int(x) for x in triple.split("-")]
        present = [n for n in nums if counts.get(n, 0) > 0]
        missing = [n for n in nums if counts.get(n, 0) == 0]
        status = "complete" if not missing else ("empty" if not present else "partial")
        out.append({
            "numbers": triple, "kind": kind, "status": status,
            "present": present, "missing": missing,
            "name": full_name if status == "complete"
            else empty_name if status == "empty" else None,
        })
    return out


def grid_text(counts, layout):
    cells = []
    for row in LAYOUTS[layout]:
        cells.append([(str(n) * counts[n]) if counts.get(n, 0) else "-" for n in row])
    w = max(len(c) for r in cells for c in r)
    return "\n".join("  ".join(c.center(w) for c in r) for r in cells)


def build_grid(digits, layout):
    counts = Counter(digits)
    for n in range(1, 10):
        counts.setdefault(n, 0)
    plain = {n: counts[n] for n in range(1, 10)}
    return {
        "counts": plain,
        "present": [n for n in range(1, 10) if plain[n] > 0],
        "missing": [n for n in range(1, 10) if plain[n] == 0],
        "repeated": {n: plain[n] for n in range(1, 10) if plain[n] >= 2},
        "grid_text": grid_text(plain, layout),
        "lines": line_report(plain, layout),
        "total_digits": sum(plain.values()),
    }


def kua(dob, gender):
    if gender not in ("m", "f"):
        return None
    year = dob.year
    note = None
    # The Feng Shui year starts around 4 Feb (Lichun), not 1 Jan.
    if dob.month == 1 or (dob.month == 2 and dob.day < 4):
        year -= 1
        note = "Born before ~4 Feb, so the previous solar year was used."
    elif dob.month == 2 and dob.day in (4, 5):
        note = ("Born on the Lichun boundary (4-5 Feb). The exact start time "
                "varies by year; verify before relying on this Kua.")
    s = reduce_digit(sum(int(c) for c in str(year)))
    if gender == "m":
        k = reduce_digit(9 - s) if year >= 2000 else reduce_digit(11 - s)
        k = k if k != 0 else 9
        if k == 5:
            k = 2
    else:
        k = reduce_digit(6 + s) if year >= 2000 else reduce_digit(4 + s)
        if k == 5:
            k = 8
    group = "East" if k in (1, 3, 4, 9) else "West"
    return {"kua": k, "group": group, "year_used": year, "note": note}


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dob", required=True)
    ap.add_argument("--gender", default="none", choices=["m", "f", "none"])
    ap.add_argument("--method", default="vedic", choices=["vedic", "working", "both"])
    ap.add_argument("--layout", default="vedic", choices=["vedic", "loshu"])
    a = ap.parse_args()

    try:
        dob = parse_dob(a.dob)
    except ValueError as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)

    dob_digits = nonzero_digits(int(f"{dob.day:02d}{dob.month:02d}{dob.year}"))
    # nonzero_digits of the joined string loses leading zeros only, which are zeros anyway
    mulank = reduce_digit(dob.day)
    total = sum(int(c) for c in f"{dob.day:02d}{dob.month:02d}{dob.year}")
    bhagyank = reduce_digit(total)

    result = {
        "dob": dob.isoformat(),
        "layout": a.layout,
        "layout_grid": LAYOUTS[a.layout],
        "mulank": {"value": mulank, "compound": dob.day, "planet": PLANETS[mulank]},
        "bhagyank": {"value": bhagyank, "compound": total, "planet": PLANETS[bhagyank]},
        "dob_digits_nonzero": dob_digits,
        "kua": kua(dob, a.gender),
        "grids": {},
    }

    if a.method in ("vedic", "both"):
        digits = dob_digits + [mulank, bhagyank]
        g = build_grid(digits, a.layout)
        g["digits_used"] = "DOB digits + Mulank + Bhagyank"
        result["grids"]["vedic"] = g

    if a.method in ("working", "both"):
        w = working_numbers(dob)
        extra = []
        for key in ("first", "second", "third", "fourth"):
            extra += nonzero_digits(w[key])
        g = build_grid(dob_digits + extra, a.layout)
        g["digits_used"] = "DOB digits + four working numbers"
        g["working_numbers"] = w
        result["grids"]["working"] = g

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
