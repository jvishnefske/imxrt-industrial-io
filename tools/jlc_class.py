#!/usr/bin/env python3
"""Check the `jlc_class` column of bom/unique_parts.csv against JLCPCB's live parts library.

    python3 tools/jlc_class.py            # report, exit 1 on any mismatch or unknown part
    python3 tools/jlc_class.py --write    # rewrite the column from the live data

JLCPCB's Economic PCBA charges a feeder-loading fee per unique *extended* part; *basic* parts and
*preferred* extended parts load free (docs/economy-bom.md). Which class a part is in is JLC's
decision and changes over time -- the old comments in this BOM said "(JLC basic)" on parts that
were not and the reverse -- so the class is a column with a tool behind it, not a remark.

The source is the endpoint the jlcpcb.com/parts search page itself calls. It needs no login.
Each hit carries `componentLibraryType` ("base" = basic, "expand" = extended) and
`preferredComponentFlag`. The `jlcpcb.com/partdetail/C...` page is NOT usable for this with a
grep: every such page contains the string "Extended Part" in its navigation text.

This needs the network, so it is a tool and not part of `just check`; tests/test_economy.py
tests the classification and comparison logic against canned replies.
"""

import argparse
import csv
import io
import json
import sys
import time
import urllib.request
from pathlib import Path

from safe_paths import checked_path

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "bom/unique_parts.csv"
URL = "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList"
CLASSES = ("basic", "preferred", "extended")


def classify(entry):
    """JLC search hit -> 'basic' | 'preferred' | 'extended'."""
    if entry["componentLibraryType"] == "base":
        return "basic"
    return "preferred" if entry.get("preferredComponentFlag") else "extended"


def fetch(lcsc, tries=5, opener=urllib.request.urlopen):
    """The search hit whose part number is exactly `lcsc`, or None if JLC does not list it."""
    body = json.dumps({"keyword": lcsc, "currentPage": 1, "pageSize": 25}).encode()
    req = urllib.request.Request(
        URL, data=body, headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
    )
    for attempt in range(tries):
        try:
            with opener(req, timeout=40) as r:
                hits = json.load(r)["data"]["componentPageInfo"]["list"] or []
            break
        except OSError:
            if attempt == tries - 1:
                raise
            time.sleep(3)
    return next((h for h in hits if h["componentCode"] == lcsc), None)


def check(rows, fetch_fn=None):
    """[(lcsc, value, recorded class, live class or None, stock or None)] for every BOM row."""
    fetch_fn = fetch_fn or fetch
    out = []
    for r in rows:
        hit = fetch_fn(r["lcsc"])
        out.append(
            (
                r["lcsc"],
                r["value"],
                r.get("jlc_class", ""),
                classify(hit) if hit else None,
                hit["stockCount"] if hit else None,
            )
        )
    return out


def mismatches(result):
    return [x for x in result if x[2] != x[3]]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--csv", default=str(CSV))
    ap.add_argument("--write", action="store_true", help="rewrite jlc_class from the live data")
    a = ap.parse_args(argv)
    table = Path(checked_path(a.csv))
    text = table.read_text()
    reader = csv.DictReader(io.StringIO(text))
    rows = list(reader)
    result = check(rows)
    for lcsc, value, have, live, stock in result:
        flag = "" if have == live else "   <-- CSV says %r" % have
        print(
            f"{lcsc:11} {live or 'NOT LISTED':10} stock {stock if stock is not None else '-':>9}"
            f"  {value}{flag}"
        )
    bad = mismatches(result)
    if a.write:
        for r, (_l, _v, _have, live, _s) in zip(rows, result):
            if live is None:
                print(f"{r['lcsc']}: not in the JLC library, class left as it was", file=sys.stderr)
            else:
                r["jlc_class"] = live
        out = io.StringIO()
        w = csv.DictWriter(out, fieldnames=reader.fieldnames, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
        table.write_text(out.getvalue())
        return 0
    print(f"{len(result)} lines, {len(bad)} mismatch(es)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
