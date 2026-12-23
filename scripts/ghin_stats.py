#!/usr/bin/env python3
"""
ghin_stats.py - golf trends from a GHIN score history.

  ghin_stats.py scores.csv                     CSV, JSON or pasted text; format is detected
  ghin_stats.py - < pasted.txt                 paste straight in
  ghin_stats.py --fetch --save scores.json     pull from GHIN (read-only, unofficial, see below)
  ghin_stats.py scores.csv --index 14.2        give the official index for peer comparison
  ghin_stats.py scores.csv --target 10         compare with the handicap you want to be
  ghin_stats.py scores.csv --json              machine-readable output
  ghin_stats.py --template > scores.csv        blank CSV to fill in

CSV columns (any order, only date and score are required; many aliases accepted):
  date, course, tees, holes, score, rating, slope, differential, type,
  par, putts, fir, fir_possible, gir, penalties
Hole by hole goes in the same file, one value per hole: h1..h18 (score),
par1..par18, putts1..putts18, fir1..fir18, gir1..gir18, pen1..pen18.

--fetch reads GHIN_NUMBER (or email) and GHIN_PASSWORD from the environment, or a
GHIN_TOKEN copied from a signed-in ghin.com session together with GHIN_NUMBER.
The password route also needs GHIN_WEB_API_KEY, the public ghin.com web-app key
published in the n8io/ghin source. It needs internet access.
It uses the private API behind ghin.com. That API is undocumented and unsupported,
can change or break at any time, and may not be allowed by GHIN's terms. It only
reads; it never posts a score. Credentials are never printed or saved.

Python 3.8+ standard library only.

Credits: sign-in flow and score field names adapted from n8io/ghin (MIT, (c) 2023
Nate Clark). Year and par-type breakdowns follow ideas in ghin-golf-tracker as
distributed in skill-library-mcp (MIT, (c) 2025 skill-library-mcp contributors).
"""
import argparse
import csv
import io
import json
import math
import os
import re
import statistics as st
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import date, datetime

MIN_ROUNDS = 3                                                # fewer than this is not a trend

# What golfers at each handicap typically record. Shot Scope data as tabulated at
# https://www.datatee.golf/golf-stats/by-handicap/ (read December 2026).
# handicap: (fairways, greens in regulation, up and down, three-putts per hole, putts per 18)
PEERS = {0: (.50, .59, .54, .03, 29.9), 5: (.51, .41, .47, .06, 30.3), 10: (.50, .35, .40, .08, 31.2),
         15: (.47, .23, .35, .10, 32.1), 20: (.45, .16, .32, .13, 33.4), 25: (.50, .09, .24, .13, 34.3)}
# Rules of thumb used only for the leak estimates.
FAIRWAY_COST = 0.3            # strokes lost per missed fairway
EXTRA_PUTTS_ON_GIR = 0.3      # greens hit in regulation leave longer first putts

ALIASES = {
    "date": "date played_at date_played played round_date day",
    "course": "course course_name facility facility_name course_display_value club",
    "tees": "tees tee tee_name tee_set tee_set_name",
    "holes": "holes number_of_holes hole_count holes_played number_of_played_holes",
    "score": "score adjusted_gross_score ags gross gross_score adj_score adjusted total total_score adj_gross",
    "rating": "rating course_rating cr",
    "slope": "slope slope_rating sr",
    "cr_slope": "cr_slope rating_slope course_rating_slope c_r_slope",
    "diff": "diff differential score_differential handicap_differential",
    "type": "type score_type score_type_display_short",
    "par": "par course_par total_par",
    "putts": "putts total_putts putts_total",
    "fir": "fir fairways fairways_hit fairway_hits fw_hit",
    "fir_possible": "fir_possible fairways_possible fairway_attempts fairway_holes",
    "gir": "gir greens greens_hit greens_in_regulation",
    "penalties": "penalties penalty_strokes pen",
    "id": "id score_id",
}
LOOKUP = {a: k for k, v in ALIASES.items() for a in v.split()}


def die(msg):
    sys.exit("ghin_stats.py: " + msg)


def num(v):
    """'88A' -> 88, '71.9' -> 71.9, '-' -> None. '+1.2' is a plus differential."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    m = re.match(r"^\s*([+-]?)(\d+(?:\.\d+)?)", str(v).replace(",", "."))
    if not m:
        return None
    x = float(m.group(2))
    return -x if m.group(1) == "-" else x


def plus(v):
    """Differentials and indexes: golf writes better than scratch as +1.2."""
    x = num(v)
    return -x if x is not None and str(v).strip().startswith("+") else x


def flag(v):
    s = str(v).strip().lower()
    if s in ("1", "1.0", "true", "y", "yes", "hit", "x"):
        return True
    if s in ("0", "0.0", "false", "n", "no", "miss", "missed", "left", "right", "short", "long", "l", "r"):
        return False
    return None


def day(v):
    s = str(v or "").strip()
    for fmt, n in (("%Y-%m-%d", 10), ("%m/%d/%Y", 10), ("%m/%d/%y", 8), ("%m-%d-%Y", 10), ("%b %d, %Y", 12),
                   ("%b %d %Y", 11), ("%B %d, %Y", 18), ("%d %b %Y", 11), ("%Y/%m/%d", 10)):
        for cand in (s, s[:n]):
            try:
                return datetime.strptime(cand.strip(), fmt).date()
            except ValueError:
                pass
    return None


# --------------------------------------------------------------------------- reading

def make_round(f, holes, warn):
    d, score = day(f.get("date")), num(f.get("score"))
    if score is None and holes and all(h["score"] is not None for h in holes) and len(holes) in (9, 18):
        score = sum(h["score"] for h in holes)
    if d is None or score is None:
        warn.append("skipped a row without a usable date and score: %s" % {k: v for k, v in f.items() if v not in (None, "")})
        return None
    if f.get("cr_slope") and "/" in str(f["cr_slope"]):
        a, b = str(f["cr_slope"]).split("/")[:2]
        f.setdefault("rating", a)
        f.setdefault("slope", b)
    rating, slope, diff = num(f.get("rating")), num(f.get("slope")), plus(f.get("diff"))
    n = num(f.get("holes"))
    if n is None:
        n = len(holes) if holes else (9 if (rating and rating < 45) or (not rating and score < 58) else 18)
    n = 18 if n > 9 else 9
    if not 25 <= score <= 200:
        warn.append("%s: score %g looks wrong, skipped" % (d, score))
        return None
    computed = False
    if diff is None and rating and slope and n == 18:
        diff, computed = round(113.0 / slope * (score - rating), 1), True
    r = {"date": d, "course": re.sub(r"\s+", " ", str(f.get("course") or "").strip()) or "Unknown course",
         "tees": str(f.get("tees") or "").strip(), "holes": n, "score": int(score), "rating": rating, "slope": slope,
         "diff": diff, "diff_computed": computed, "type": str(f.get("type") or "").strip(),
         "id": f.get("id"), "par": num(f.get("par"))}
    for h in holes:                                           # work out GIR when it was not recorded
        if h["gir"] is None and h["putts"] is not None and h["par"] and h["score"] is not None and h["putts"] > 0:
            h["gir"] = h["score"] - h["putts"] <= h["par"] - 2
    # GHIN leaves putts at 0 or blank when they were not entered.
    if holes and sum(h["putts"] or 0 for h in holes) == 0:
        for h in holes:
            h["putts"] = None
    r["hole_list"] = holes
    if holes and r["par"] is None and all(h["par"] for h in holes):
        r["par"] = sum(h["par"] for h in holes)

    def full(key):
        return bool(holes) and all(h[key] is not None for h in holes)

    r["putts"] = num(f.get("putts")) or (sum(h["putts"] for h in holes) if full("putts") else None)
    r["gir"] = num(f.get("gir"))
    if r["gir"] is None and full("gir"):
        r["gir"] = sum(h["gir"] for h in holes)
    fw = [h["fir"] for h in holes if h["fir"] is not None and (h["par"] or 4) > 3]
    r["fir"], r["fir_possible"] = num(f.get("fir")), num(f.get("fir_possible"))
    if r["fir"] is None and len(fw) >= n / 2:
        r["fir"], r["fir_possible"] = sum(fw), len(fw)
    if r["fir"] is not None and not r["fir_possible"]:
        r["fir_possible"] = 14 if n == 18 else 7
    r["penalties"] = num(f.get("penalties"))
    if r["penalties"] is None and any(h["pen"] is not None for h in holes):
        r["penalties"] = sum(h["pen"] or 0 for h in holes)
    if r["gir"] is not None and r["gir"] > n or r["fir"] is not None and r["fir"] > r["fir_possible"]:
        warn.append("%s: fairways or greens exceed the holes played; were they entered as percentages? Ignored." % d)
        r["gir"] = r["fir"] = None
    return r


def clean_key(k):
    return re.sub(r"[^a-z0-9]+", "_", str(k or "").strip().lower()).strip("_")


def from_row(row, warn):
    f, per = {}, defaultdict(dict)
    for k, v in row.items():
        c = clean_key(k)
        if v is None or str(v).strip() == "":
            continue
        m = re.match(r"^(h|hole|hole_|score|par|putts|fir|gir|pen)_?(\d{1,2})$", c)
        if m and 1 <= int(m.group(2)) <= 18:
            key = {"h": "score", "hole": "score", "hole_": "score"}.get(m.group(1), m.group(1))
            per[int(m.group(2))][key] = v
        elif c in LOOKUP:
            f.setdefault(LOOKUP[c], v)
    holes = [{"n": n, "score": num(h.get("score")), "par": num(h.get("par")), "putts": num(h.get("putts")),
              "fir": flag(h.get("fir")), "gir": flag(h.get("gir")), "pen": num(h.get("pen"))}
             for n, h in sorted(per.items()) if "score" in h]
    return make_round(f, holes, warn)


def from_ghin(s, warn):
    """One score object as GHIN returns it (also accepts simple {date, score, ...} objects)."""
    f = {}
    for k, v in s.items():
        c = clean_key(k)
        if c in LOOKUP and v not in (None, "") and not isinstance(v, (list, dict)):
            f.setdefault(LOOKUP[c], v)
    if s.get("adjusted_gross_score") is not None:
        f["score"] = s["adjusted_gross_score"]
    if isinstance(s.get("differential"), (int, float)):
        f["diff"] = s["differential"]
    holes = []
    for h in s.get("hole_details") or s.get("holes_detail") or []:
        first = lambda *ks: next((h[k] for k in ks if h.get(k) is not None), None)
        holes.append({"n": num(first("hole_number", "hole", "number")), "par": num(h.get("par")),
                      "score": num(first("raw_score", "adjusted_gross_score", "score")), "putts": num(h.get("putts")),
                      "fir": flag(first("fairway_hit", "fir")), "gir": flag(first("gir_flag", "gir")),
                      "pen": num(first("penalties", "penalty_strokes"))})
    stats = s.get("statistics") or {}
    r = make_round(f, holes, warn)
    if r and num(stats.get("putts_total")):                   # per-round summary, when there is no hole detail
        n = r["holes"]
        r["putts"] = r["putts"] or num(stats["putts_total"])
        if r["gir"] is None and num(stats.get("gir_percent")):
            g = num(stats["gir_percent"])
            r["gir"] = (g / 100 if g > 1 else g) * n
        if r["fir"] is None and num(stats.get("fairway_hits_percent")):
            g = num(stats["fairway_hits_percent"])
            r["fir_possible"] = 14 if n == 18 else 7
            r["fir"] = (g / 100 if g > 1 else g) * r["fir_possible"]
    return r


def json_scores(o):
    if isinstance(o, list):
        return [x for x in o if isinstance(x, dict)]
    out = []
    if isinstance(o, dict):
        for k in ("recent_scores", "revision_scores", "9_hole_score", "scores", "results", "Scores", "rounds"):
            if k in o:
                out += json_scores(o[k])
    return out


def json_history(o):
    revs = []
    if isinstance(o, dict):
        for k in ("handicap_history", "handicap_revisions", "revisions", "history"):
            if o.get(k):
                v = o[k]
                revs = json_history(v) or v if isinstance(v, dict) else v
                break
    out = []
    for r in revs if isinstance(revs, list) else []:
        if isinstance(r, tuple):
            out.append(r)
        elif isinstance(r, dict):
            d = next((day(r[k]) for k in ("revision_date", "rev_date", "date", "RevDate") if r.get(k)), None)
            v = next((plus(r[k]) for k in ("display", "handicap_index", "index", "value", "hi_display") if r.get(k) is not None), None)
            if d and v is not None and v < 100:               # GHIN uses 999 for "no handicap"
                out.append((d, v))
    return sorted(set(out))


def parse_pasted(text, warn):
    """Lines copied from the GHIN site or app: date, score, rating/slope, differential, course in any order."""
    dre = r"(\d{4}-\d\d-\d\d|\d{1,2}/\d{1,2}/\d{2,4}|[A-Z][a-z]{2,8} \d{1,2},? \d{4})"
    rounds = []
    for line in text.splitlines():
        m = re.search(dre, line)
        if not m:
            continue
        rest = line[:m.start()] + " | " + line[m.end():]
        f = {"date": m.group(1)}
        rs = re.search(r"(\d{2}(?:\.\d)?)\s*/\s*(\d{2,3})", rest)
        if rs:
            f["rating"], f["slope"] = rs.groups()
            rest = rest[:rs.start()] + " | " + rest[rs.end():]
        sc = re.search(r"(?<![\d.+-])(\d{2,3})\s?([A-Z]{1,2})?(?![\w.])", rest)
        if not sc:
            continue
        f["score"], f["type"] = sc.group(1), sc.group(2) or ""
        rest = rest[:sc.start()] + " | " + rest[sc.end():]
        df = re.search(r"(?<![\w.])([+-]?\d{1,2}\.\d)(?!\d)", rest)
        if df:
            f["diff"] = df.group(1)
            rest = rest[:df.start()] + " | " + rest[df.end():]
        words = [w.strip(" \t,-*") for w in re.split(r"[|\t]|\s{2,}", rest)]
        f["course"] = max((w for w in words if re.search("[A-Za-z]{3}", w)), key=len, default="")
        r = make_round(f, [], warn)
        if r:
            rounds.append(r)
    return rounds


def load(text, warn):
    text = text.lstrip("\ufeff").strip()
    if not text:
        die("the input is empty")
    rounds, hist = [], []
    if text[0] in "[{":
        try:
            data = json.loads(text)
        except ValueError as e:
            die("this looks like JSON but does not parse: %s" % e)
        rounds = [from_ghin(s, warn) for s in json_scores(data)]
        hist = json_history(data)
    else:
        head = text.splitlines()[0]
        delim = max("\t;,", key=head.count)
        keys = {LOOKUP.get(clean_key(c)) for c in head.split(delim)}
        if "date" in keys and len(keys - {None}) >= 2:
            rounds = [from_row(r, warn) for r in csv.DictReader(io.StringIO(text), delimiter=delim)]
        else:
            rounds = parse_pasted(text, warn)
    seen, out = set(), []
    for r in rounds:
        if not r or (r["id"] is not None and r["id"] in seen):
            continue
        seen.add(r["id"])
        out.append(r)
    if not out:
        die("no scores found. Need at least a date and a score per round; see --template.\n" + "\n".join(warn[:5]))
    out.sort(key=lambda r: r["date"])
    late = [r for r in out if r["date"] > date.today()]
    if late:
        warn.append("%d round(s) are dated in the future; check the dates." % len(late))
    return out, hist


# --------------------------------------------------------------------------- GHIN fetch (unofficial)

API = "https://api2.ghin.com/api/v1"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36"
# Public identifiers of the ghin.com web app, as published in n8io/ghin. Not a user secret.
SESSION_URL = "https://firebaseinstallations.googleapis.com/v1/projects/ghin-mobile-app/installations"
SESSION_KEY = os.environ.get("GHIN_WEB_API_KEY", "")  # public ghin.com web-app key; copy it from n8io/ghin (src) into this env var
SESSION_BODY = {"appId": "1:884417644529:web:47fb315bc6c70242f72650", "authVersion": "FIS_v2",
                "fid": "fg6JfS0U01YmrelthLX9Iz", "sdkVersion": "w:0.5.7"}


def http(url, body=None, headers=None, what="request"):
    h = {"Content-Type": "application/json", "User-Agent": UA, "source": "GHINcom"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=h)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == 2:                  # never retry a refused sign-in
                raise RuntimeError("%s failed: HTTP %d" % (what, e.code))
        except (urllib.error.URLError, OSError, ValueError) as e:
            if attempt == 2:
                raise RuntimeError("%s failed: %s" % (what, e))
        time.sleep(2 * (attempt + 1))


def fetch():
    who, pw, token = (os.environ.get(k, "").strip() for k in ("GHIN_NUMBER", "GHIN_PASSWORD", "GHIN_TOKEN"))
    fallback = "\nUse the manual route instead: copy the score history from ghin.com or the app and pass it as a file."
    if not who or not (pw or token):
        die("--fetch needs GHIN_NUMBER and GHIN_PASSWORD (or GHIN_TOKEN) in the environment." + fallback)
    if not token and not SESSION_KEY:
        die("--fetch with a password also needs GHIN_WEB_API_KEY, the public ghin.com web-app key. See references/ghin-guide.md." + fallback)
    gid = who if who.isdigit() else None
    try:
        if token:
            token = re.sub(r"^Bearer:?\s*", "", token)
        else:
            sess = http(SESSION_URL, SESSION_BODY, {"x-goog-api-key": SESSION_KEY}, "GHIN session")
            got = http(API + "/golfer_login.json", {"token": sess["authToken"]["token"],
                       "user": {"email_or_ghin": who, "password": pw}}, what="GHIN sign-in").get("golfer_user") or {}
            token = got.get("golfer_user_token")
            gid = gid or (str(got["golfer_id"]) if got.get("golfer_id") else None)
        if not token or not gid:
            die("GHIN sign-in did not return a token and golfer number." + fallback)
        auth = {"Authorization": "Bearer " + token}
        q = "?" + urllib.parse.urlencode({"source": "GHINcom"})
        scores = http("%s/golfers/%s/scores.json%s" % (API, gid, q), headers=auth, what="GHIN scores")
        try:
            hist = http("%s/golfers/%s/handicap_history.json%s&rev_count=0" % (API, gid, q), headers=auth, what="GHIN index history")
        except RuntimeError as e:
            print("note: %s; the index will be estimated from the scores" % e, file=sys.stderr)
            hist = {}
    except (RuntimeError, KeyError, TypeError) as e:
        die("%s. GHIN's private API may have changed, or the sign-in is wrong.%s" % (e, fallback))
    keep = {k: v for k, v in scores.items() if k != "deleted_scores"} if isinstance(scores, dict) else {"scores": scores}
    keep["handicap_history"] = hist
    return keep


# --------------------------------------------------------------------------- maths

def whs_index(diffs):
    """Rules of Handicapping 5.2a from up to 20 differentials. No caps or exceptional-score cuts."""
    d = sorted(diffs[-20:])
    n = len(d)
    if n < 3:
        return None
    use, adj = {3: (1, -2.0), 4: (1, -1.0), 5: (1, 0), 6: (2, -1.0), 7: (2, 0), 8: (2, 0)}.get(n) or \
        ((3, 0) if n <= 11 else (4, 0) if n <= 14 else (5, 0) if n <= 16 else (6, 0) if n <= 18 else (7, 0) if n == 19 else (8, 0))
    return min(54.0, round(sum(d[:use]) / use + adj + 1e-9, 1))


def avg(x, nd=1):
    x = [v for v in x if v is not None]
    return round(sum(x) / len(x), nd) if x else None


def peer(h):
    h = min(25.0, max(0.0, h))
    lo = min(20, int(h // 5) * 5)
    w = (h - lo) / 5
    return [a + (b - a) * w for a, b in zip(PEERS[lo], PEERS[lo + 5])]


def show_index(v):
    return None if v is None else ("+%.1f" % -v if v < 0 else "%.1f" % v)


def analyse(rounds, hist, official, target, last_n):
    full = [r for r in rounds if r["holes"] == 18]
    nine = [r for r in rounds if r["holes"] == 9]
    dr = [r for r in rounds if r["diff"] is not None]
    out = {"rounds": len(rounds), "rounds_18": len(full), "rounds_9": len(nine),
           "from": str(rounds[0]["date"]), "to": str(rounds[-1]["date"]),
           "differentials_computed_here": sum(r["diff_computed"] for r in rounds)}

    # index
    diffs = [r["diff"] for r in dr]
    est = whs_index(diffs)
    if hist:
        path, source = hist, "official GHIN revisions"
    else:
        path, source = [(r["date"], whs_index(diffs[:i + 1])) for i, r in enumerate(dr)], "estimated from differentials"
        path = [p for p in path if p[1] is not None]
    months = {}
    for d, v in path:
        months[d.strftime("%Y-%m")] = v
    current = official if official is not None else (hist[-1][1] if hist else est)
    out["index"] = {"current": current, "source": "given" if official is not None else source, "estimated_now": est,
                    "by_month": dict(list(months.items())[-12:]),
                    "change_shown": round(list(months.values())[-1] - list(months.values())[-12:][0], 1) if len(months) > 1 else None}

    # scoring
    out["scoring_18"] = {str(n): {"avg_score": avg([r["score"] for r in full[-n:]]), "avg_diff": avg([r["diff"] for r in full[-n:]])}
                         for n in (5, 10, 20) if len(full) >= n}
    if full:
        b = min(full, key=lambda r: r["score"])
        out["all_18"] = {"avg_score": avg([r["score"] for r in full]), "best": b["score"], "best_where": "%s, %s" % (b["course"], b["date"])}
    if nine:
        out["scoring_9"] = {"rounds": len(nine), "avg_score": avg([r["score"] for r in nine]), "best": min(r["score"] for r in nine)}
    if len(diffs) >= 5:
        rec = diffs[-20:]
        good = sorted(rec)[:max(1, round(len(rec) * .4))]
        d = {"last": rec, "avg": avg(rec), "best": min(rec), "worst": max(rec), "spread_sd": round(st.pstdev(rec), 1),
             "good_day_avg": avg(good), "typical_minus_good": round(st.mean(rec) - st.mean(good), 1)}
        if len(diffs) >= 10:
            k = min(10, len(diffs) // 2)
            a, z = diffs[-2 * k:-k], diffs[-k:]
            gap = st.mean(z) - st.mean(a)
            noise = math.sqrt((st.variance(a) + st.variance(z)) / k)
            d["recent_vs_prior"] = {"rounds_each": k, "change": round(gap, 1),
                                    "read": "no clear change" if abs(gap) < max(1.0, noise) else ("improving" if gap < 0 else "getting worse")}
        out["differentials"] = d

    by = defaultdict(list)
    for r in rounds:
        by[(r["course"], r["holes"])].append(r)
    out["courses"] = sorted(({"course": c, "holes": h, "rounds": len(v), "avg_score": avg([r["score"] for r in v]),
                              "best": min(r["score"] for r in v), "avg_diff": avg([r["diff"] for r in v])}
                             for (c, h), v in by.items()), key=lambda x: -x["rounds"])
    yrs = defaultdict(list)
    for r in full:
        yrs[r["date"].year].append(r)
    out["years"] = {str(y): {"rounds": len(v), "avg_score": avg([r["score"] for r in v]), "avg_diff": avg([r["diff"] for r in v])} for y, v in sorted(yrs.items())}
    out["hole_stats"] = hole_stats(rounds[-last_n:], current, target)
    return out


def hole_stats(rounds, index, target):
    def share(rs):
        return sum(r["holes"] for r in rs)

    s, cover = {}, {}
    for key in ("putts", "gir", "fir", "penalties"):
        rs = [r for r in rounds if r[key] is not None]
        cover[key] = len(rs)
        if not rs:
            continue
        if key == "fir":
            s["fir_pct"] = sum(r["fir"] for r in rs) / sum(r["fir_possible"] for r in rs)
        elif key == "gir":
            s["gir_pct"] = sum(r["gir"] for r in rs) / share(rs)
        else:
            s[key + "_per_18"] = sum(r[key] for r in rs) / share(rs) * 18
    hr = [r for r in rounds if r["hole_list"] and all(h["par"] and h["score"] is not None for h in r["hole_list"])]
    cover["hole_by_hole"] = len(hr)
    hs = [h for r in hr for h in r["hole_list"]]
    if hs:
        n = len(hs)
        over = [h["score"] - h["par"] for h in hs]
        s["par_type_over_par"] = {str(int(p)): round(st.mean([h["score"] - p for h in hs if h["par"] == p]), 2) for p in sorted({h["par"] for h in hs})}
        s["pars_or_better_per_18"] = sum(o <= 0 for o in over) / n * 18
        s["bogeys_per_18"] = sum(o == 1 for o in over) / n * 18
        s["doubles_or_worse_per_18"] = sum(o >= 2 for o in over) / n * 18
        s["strokes_past_bogey_per_18"] = sum(max(0, o - 1) for o in over) / n * 18
        for name, ok in (("first_3_over_par", lambda h: h["n"] and h["n"] <= 3), ("last_3_over_par", lambda h: h["n"] and h["n"] >= 16)):
            sel = [h["score"] - h["par"] for h in hs if ok(h)]
            if len(sel) >= 9:
                s[name + "_per_hole"] = st.mean(sel)
        s["all_holes_over_par_per_hole"] = st.mean(over)
        p = [h for h in hs if h["putts"] is not None]
        if p:
            s["three_putts_pct"] = sum(h["putts"] >= 3 for h in p) / len(p)
        miss = [h for h in hs if h["gir"] is False]
        if len(miss) >= 9:
            s["scramble_pct"] = sum(h["score"] <= h["par"] for h in miss) / len(miss)
    flat = {k: (round(v, 3) if isinstance(v, float) else v) for k, v in s.items()}
    res = {"rounds_looked_at": len(rounds), "rounds_with": cover, "stats": flat}
    if not any(cover.values()):
        res["note"] = "No hole-by-hole or summary stats in this history. Post hole by hole with putts, fairways and greens to unlock this."
        return res

    base = target if target is not None else index
    if base is None:
        res["note"] = "No index available, so no peer comparison."
        return res
    pf, pg, pu, p3, pp = peer(base)
    res["peer"] = {"handicap": base, "used_handicap": min(25, max(0, base)), "fir_pct": round(pf, 2), "gir_pct": round(pg, 2),
                   "up_and_down_pct": round(pu, 2), "three_putts_pct": round(p3, 2), "putts_per_18": round(pp, 1)}
    leaks, thin = [], []

    def add(area, rounds_n, strokes, why):
        if rounds_n < MIN_ROUNDS:
            thin.append("%s (%d round%s)" % (area, rounds_n, "" if rounds_n == 1 else "s"))
        else:
            leaks.append({"area": area, "est_strokes_per_18": round(strokes, 1), "rounds": rounds_n, "why": why})

    if "gir_pct" in s:
        add("approach (greens missed)", cover["gir"], (pg - s["gir_pct"]) * 18 * (1 - pu),
            "%.0f%% greens vs about %.0f%% for a %.0f" % (100 * s["gir_pct"], 100 * pg, base))
    if "scramble_pct" in s:
        missed = (1 - s.get("gir_pct", pg)) * 18
        add("short game (saves after a missed green)", cover["hole_by_hole"], (pu - s["scramble_pct"]) * missed,
            "par saved on %.0f%% of missed greens vs about %.0f%%" % (100 * s["scramble_pct"], 100 * pu))
    if "putts_per_18" in s:
        exp = pp + ((s["gir_pct"] - pg) * 18 * EXTRA_PUTTS_ON_GIR if "gir_pct" in s else 0)
        add("putting", cover["putts"], s["putts_per_18"] - exp,
            "%.1f putts vs about %.1f expected for this many greens" % (s["putts_per_18"], exp))
    if "fir_pct" in s:
        add("driving accuracy", cover["fir"], (pf - s["fir_pct"]) * 14 * FAIRWAY_COST,
            "%.0f%% fairways vs about %.0f%%" % (100 * s["fir_pct"], 100 * pf))
    if "penalties_per_18" in s:
        add("penalty strokes (no peer figure, raw count)", cover["penalties"], s["penalties_per_18"],
            "%.1f penalty strokes per 18" % s["penalties_per_18"])
    leaks.sort(key=lambda x: -x["est_strokes_per_18"])
    res["leaks_estimate"] = leaks
    res["too_thin_to_judge"] = thin
    res["leaks_note"] = ("ESTIMATES, not strokes gained. Real strokes gained needs shot distances, which GHIN does not have. "
                         "Categories overlap (a three-putt also hurts saves), so do not add them up.")
    return res


# --------------------------------------------------------------------------- report

def report(o, warn):
    L = []
    p = L.append
    p("GHIN SCORE TRENDS  %s to %s" % (o["from"], o["to"]))
    p("%d rounds: %d of 18 holes, %d of 9 holes" % (o["rounds"], o["rounds_18"], o["rounds_9"]))
    i = o["index"]
    p("\nHANDICAP INDEX")
    p("  now %s (%s)%s" % (show_index(i["current"]) or "not enough scores", i["source"],
                           "; estimate from these scores %s" % show_index(i["estimated_now"]) if i["source"] != "estimated from differentials" and i["estimated_now"] is not None else ""))
    if i["by_month"]:
        p("  " + "  ".join("%s %s" % (m, show_index(v)) for m, v in i["by_month"].items()))
    if i["change_shown"] is not None:
        p("  change over the months shown: %+.1f (minus is better)" % i["change_shown"])
    p("\nSCORING, 18 HOLES")
    for n, v in o["scoring_18"].items():
        p("  last %-3s avg score %s, avg differential %s" % (n, v["avg_score"], v["avg_diff"] if v["avg_diff"] is not None else "n/a"))
    if o.get("all_18"):
        p("  all      avg score %s, best %d (%s)" % (o["all_18"]["avg_score"], o["all_18"]["best"], o["all_18"]["best_where"]))
    if o.get("scoring_9"):
        p("  9 holes  %(rounds)d rounds, avg %(avg_score)s, best %(best)d" % o["scoring_9"])
    d = o.get("differentials")
    if d:
        p("\nDIFFERENTIALS, LAST %d" % len(d["last"]))
        p("  avg %s, best %s, worst %s, spread (SD) %s" % (d["avg"], show_index(d["best"]), d["worst"], d["spread_sd"]))
        p("  typical day is %.1f worse than a good day" % d["typical_minus_good"])
        rv = d.get("recent_vs_prior")
        if rv:
            p("  last %d vs the %d before: %+.1f, %s" % (rv["rounds_each"], rv["rounds_each"], rv["change"], rv["read"]))
    p("\nBY COURSE")
    for c in o["courses"][:10]:
        p("  %-34s %2d rounds of %-2d  avg %-5s best %-3d avg diff %s" % (c["course"][:34], c["rounds"], c["holes"], c["avg_score"], c["best"], c["avg_diff"] if c["avg_diff"] is not None else "n/a"))
    if len(o["years"]) > 1:
        p("\nBY YEAR (18 holes)")
        for y, v in o["years"].items():
            p("  %s  %d rounds, avg %s, avg diff %s" % (y, v["rounds"], v["avg_score"], v["avg_diff"]))
    h = o["hole_stats"]
    p("\nHOLE STATS, LAST %d ROUNDS" % h["rounds_looked_at"])
    s, cov = h["stats"], h["rounds_with"]
    if s:
        pct = lambda k: "%.0f%%" % (100 * s[k])
        rows = [("putts per 18", "putts_per_18", "%.1f", "putts"), ("greens in regulation", "gir_pct", pct, "gir"),
                ("fairways", "fir_pct", pct, "fir"), ("penalty strokes per 18", "penalties_per_18", "%.1f", "penalties"),
                ("three-putts, share of holes", "three_putts_pct", pct, "putts"), ("par saved after missed green", "scramble_pct", pct, "hole_by_hole"),
                ("pars or better per 18", "pars_or_better_per_18", "%.1f", "hole_by_hole"), ("doubles or worse per 18", "doubles_or_worse_per_18", "%.1f", "hole_by_hole"),
                ("strokes past bogey per 18", "strokes_past_bogey_per_18", "%.1f", "hole_by_hole"),
                ("over par per hole, holes 1-3", "first_3_over_par_per_hole", "%.2f", "hole_by_hole"),
                ("over par per hole, holes 16-18", "last_3_over_par_per_hole", "%.2f", "hole_by_hole"),
                ("over par per hole, all", "all_holes_over_par_per_hole", "%.2f", "hole_by_hole")]
        for label, k, f, c in rows:
            if k in s:
                p("  %-32s %-6s (%d rounds)" % (label, f(k) if callable(f) else f % s[k], cov[c]))
        if "par_type_over_par" in s:
            p("  %-32s %s" % ("over par by par type", ", ".join("par %s: %+.2f" % kv for kv in s["par_type_over_par"].items())))
    if h.get("leaks_estimate"):
        p("\nWHERE STROKES MAY BE GOING, vs a typical %s handicap (ESTIMATE)" % show_index(h["peer"]["handicap"]))
        for x in h["leaks_estimate"]:
            p("  %+4.1f per 18  %s: %s" % (x["est_strokes_per_18"], x["area"], x["why"]))
        p("  Plus means strokes lost, minus means better than peers.")
        p("  " + h["leaks_note"])
    if h.get("too_thin_to_judge"):
        p("  Too few rounds to judge: " + ", ".join(h["too_thin_to_judge"]))
    if h.get("note"):
        p("  " + h["note"])
    p("\nNOTES")
    if o["differentials_computed_here"]:
        p("  - %d differential(s) worked out here from rating and slope, without any playing-conditions adjustment." % o["differentials_computed_here"])
    if i["source"] == "estimated from differentials":
        p("  - The index is an estimate. It leaves out caps and exceptional-score cuts. GHIN's number is the official one.")
    p("  - GHIN scores are adjusted (net double bogey at most per hole), so blow-up holes can look smaller than they were.")
    for w in warn[:8]:
        p("  - " + w)
    if len(warn) > 8:
        p("  - and %d more warnings" % (len(warn) - 8))
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", help="CSV, JSON or pasted text; - for stdin")
    ap.add_argument("--fetch", action="store_true", help="pull from GHIN (unofficial, read-only)")
    ap.add_argument("--save", metavar="FILE", help="with --fetch: keep the data for next time")
    ap.add_argument("--index", metavar="X", help="official handicap index, e.g. 14.2 or +1.3")
    ap.add_argument("--target", metavar="X", help="compare hole stats with this handicap instead of the current one")
    ap.add_argument("--last", type=int, default=20, help="rounds to use for hole stats (default 20)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--template", action="store_true", help="print a blank CSV")
    a = ap.parse_args()
    if a.template:
        print("date,course,tees,holes,score,rating,slope,differential,par,putts,fir,fir_possible,gir,penalties")
        return
    if bool(a.file) == a.fetch:
        die("give a file, or --fetch (not both). See --help.")
    idx, tgt = plus(a.index), plus(a.target)
    if (a.index and idx is None) or (a.target and tgt is None):
        die("--index and --target take a number such as 14.2 or +1.3")
    warn = []
    if a.fetch:
        data = fetch()
        if a.save:
            fd = os.open(a.save, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
        text = json.dumps(data)
    elif a.file == "-":
        text = sys.stdin.read()
    else:
        try:
            with open(a.file, encoding="utf-8-sig", errors="replace") as f:
                text = f.read()
        except OSError as e:
            die(str(e))
    rounds, hist = load(text, warn)
    o = analyse(rounds, hist, idx, tgt, max(1, a.last))
    if a.json:
        o["warnings"] = warn
        print(json.dumps(o, indent=2, default=str))
    else:
        print(report(o, warn))


if __name__ == "__main__":
    main()
