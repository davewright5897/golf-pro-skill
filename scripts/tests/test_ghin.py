#!/usr/bin/env python3
"""Checks for ghin_stats.py on made-up data. No network, no account."""
import csv
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
S = os.path.join(os.path.dirname(HERE), "ghin_stats.py")
SAMPLE = os.path.join(os.path.dirname(os.path.dirname(HERE)), "assets", "sample_ghin_scores.csv")
sys.path.insert(0, os.path.dirname(S))
import ghin_stats as g  # noqa: E402

fails = 0


def check(name, ok, note=""):
    global fails
    fails += not ok
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, ("  [%s]" % note) if note else ""))


def run(args, text=None, env=None):
    p = subprocess.run([sys.executable, S] + args, input=text, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, env=env)
    return p.returncode, p.stdout, p.stderr


# The two worked examples for Rule 5.2a, plus table edges
check("index, 3 scores", g.whs_index([15.3, 15.2, 16.6]) == 13.2)
check("index, 6 scores", g.whs_index([16.3, 17.5, 20, 21, 22, 23]) == 15.9)
check("index, 20 scores uses best 8 of the newest 20", g.whs_index([0.0] + list(range(1, 21))) == 4.5)
check("index, under 3 scores", g.whs_index([10, 11]) is None)
check("plus differential", g.plus("+1.2") == -1.2 and g.show_index(-1.2) == "+1.2")

rc, out, err = run([SAMPLE, "--json"])
o = json.loads(out)
rows = list(csv.DictReader(open(SAMPLE)))
full = [r for r in rows if r["holes"] == "18"]
want = round(sum(int(r["score"]) for r in full[-10:]) / 10, 1)
check("sample CSV loads", rc == 0 and o["rounds"] == len(rows), "%d rounds" % o["rounds"])
check("last-10 average", o["scoring_18"]["10"]["avg_score"] == want, "%s vs %s by hand" % (o["scoring_18"]["10"]["avg_score"], want))
hs = [r for r in rows[-20:] if r["h1"]]
putts = sum(int(r["putts%d" % i]) for r in hs for i in range(1, 19) if r["putts%d" % i]) / sum(int(r["holes"]) for r in hs) * 18
check("putts per 18", abs(o["hole_stats"]["stats"]["putts_per_18"] - putts) < 0.01, "%.2f" % putts)
check("leaks are labelled estimates", o["hole_stats"]["leaks_note"].startswith("ESTIMATES") and len(o["hole_stats"]["leaks_estimate"]) == 5)

paste = """Score History
96 A   12/05/2026   71.9/131   20.8   Pine Hollow GC
88H 11/28/26 70.4/124 16.0 Lakeview Municipal
45 N\t11/20/2026\t35.2/118\t17.9\tLakeview Municipal
Nov 14, 2026  91  70.4 / 124  18.8  Lakeview Municipal"""
rc, out, _ = run(["-", "--json"], paste)
o = json.loads(out)
check("pasted text", rc == 0 and o["rounds"] == 4 and o["rounds_9"] == 1 and o["differentials"]["last"] == [18.8, 17.9, 16.0, 20.8]
      if "differentials" in o else o["rounds"] == 4 and o["rounds_9"] == 1, "%d rounds, courses %s" % (o["rounds"], [c["course"] for c in o["courses"]]))

rnd = random.Random(3)


def score(i, detail):
    pars = [4, 4, 3, 5, 4, 4, 3, 4, 5] * 2
    hd = [{"hole_number": k + 1, "par": p, "raw_score": p + rnd.choice([0, 1, 1, 2]), "putts": 2 if detail else 0,
           "fairway_hit": (None if p == 3 else rnd.random() < .5), "gir_flag": None} for k, p in enumerate(pars)]
    return {"id": i, "played_at": "2026-%02d-10" % (i + 1), "course_name": "Test CC", "number_of_holes": 18,
            "adjusted_gross_score": sum(h["raw_score"] for h in hd), "course_rating": 71.0, "slope_rating": 125,
            "differential": 15.0 + i, "used": True, "hole_details": hd}


raw = {"recent_scores": {"scores": [score(i, True) for i in range(6)]}, "revision_scores": {"scores": [score(5, True), score(6, False)]},
       "deleted_scores": {"scores": [score(8, True)]},
       "handicap_history": {"handicap_revisions": [{"revision_date": "2026-06-01", "display": "14.1"}, {"revision_date": "2026-07-01", "display": "13.6"}, {"revision_date": "2025-01-01", "display": "999"}]}}
rc, out, err = run(["-", "--json"], json.dumps(raw))
o = json.loads(out) if rc == 0 else {}
check("GHIN JSON: buckets merged, duplicates and deleted scores dropped", rc == 0 and o["rounds"] == 7, err[:200])
check("GHIN JSON: official index history used", rc == 0 and o["index"]["current"] == 13.6)
check("GHIN JSON: zero putts treated as not recorded", rc == 0 and o["hole_stats"]["rounds_with"]["putts"] == 6)

rc, out, _ = run(["-"], "date,score\n2026-01-02,95\n2026-02-02,92\n")
check("two bare scores still work", rc == 0 and "not enough scores" in out)
rc, _, err = run(["-"], "hello")
check("junk input gives a clear error", rc != 0 and "no scores found" in err)
env = {k: v for k, v in os.environ.items() if not k.startswith("GHIN_")}
rc, _, err = run(["--fetch"], env=env)
check("--fetch without a sign-in points to the manual route", rc != 0 and "manual route" in err)

rc, _, err = run(["--fetch"], env=dict(env, GHIN_NUMBER="123", GHIN_PASSWORD="made-up"))
check("--fetch without the web-app key says so before signing in", rc != 0 and "GHIN_WEB_API_KEY" in err and "made-up" not in err)

# --fetch against a stand-in for GHIN, so the request shapes are covered without an account
calls = []


def fake(url, body=None, headers=None, what=""):
    calls.append((url, body, headers))
    if "firebaseinstallations" in url:
        return {"authToken": {"token": "sess"}}
    if "golfer_login" in url:
        return {"golfer_user": {"golfer_user_token": "tok", "golfer_id": 123}}
    return raw["handicap_history"] if "handicap_history" in url else {k: raw[k] for k in ("recent_scores", "revision_scores", "deleted_scores")}


g.http = fake
g.SESSION_KEY = "stand-in"
os.environ.update(GHIN_NUMBER="123", GHIN_PASSWORD="made-up")
os.environ.pop("GHIN_TOKEN", None)
data = g.fetch()
rounds, hist = g.load(json.dumps(data), [])
check("--fetch flow with a stand-in server", len(calls) == 4 and calls[1][1]["token"] == "sess" and calls[2][2]["Authorization"] == "Bearer tok"
      and len(rounds) == 7 and hist[-1][1] == 13.6 and "made-up" not in json.dumps(data))
print("\n%s" % ("all checks passed" if not fails else "%d FAILED" % fails))
sys.exit(1 if fails else 0)
