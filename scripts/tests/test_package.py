#!/usr/bin/env python3
"""Check the skill's metadata, links and packages. Python only."""
import os
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
fails = 0


def check(name, ok, note=""):
    global fails
    fails += not ok
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, ("  [%s]" % note) if note else ""))


def text(f):
    with open(os.path.join(ROOT, f), encoding="utf-8") as h:
        return h.read()


meta = dict(l.split(": ", 1) for l in text("SKILL.md").split("---\n")[1].strip().splitlines())
check("metadata is name and description only", sorted(meta) == ["description", "name"])
check("name fits the Agent Skills format", meta["name"] == "golf-pro" and re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", meta["name"]))
check("description is under 1024 characters", 0 < len(meta["description"]) <= 1024, "%d" % len(meta["description"]))
check("description is plain YAML", ": " not in meta["description"] and " #" not in meta["description"])

docs = ["SKILL.md"] + ["references/" + f for f in sorted(os.listdir(os.path.join(ROOT, "references")))]
missing = []
for d in docs:
    for ref in set(re.findall(r"`(?:python3 )?((?:references/|scripts/|assets/)?[\w/-]+\.(?:md|py|csv))`", text(d))):
        if os.path.basename(ref) in ("profile.md", "session-log.md", "scores.csv"):
            continue                                          # the golfer's own files
        if not any(os.path.exists(os.path.join(ROOT, b, ref)) for b in ("", "references", "scripts")):
            missing.append(d + " -> " + ref)
check("every file the docs point to exists", not missing, ", ".join(missing))

out = tempfile.mkdtemp(prefix="golf-pro-package-")
p = subprocess.run(["sh", os.path.join(ROOT, "scripts", "package_skill.sh"), out], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
check("package_skill.sh runs", p.returncode == 0, "" if p.returncode == 0 else p.stdout.decode()[-300:])
for name, prefix in (("golf-pro.zip", "golf-pro/"), ("golf-pro-flat.zip", "")):
    with zipfile.ZipFile(os.path.join(out, name)) as z:
        names = z.namelist()
        check(name + ": right layout", prefix + "SKILL.md" in names and all(n.startswith(prefix) for n in names)
              and prefix + "references/attribution.md" in names, "%d files" % len(names))
        check(name + ": no caches, media or hidden files", not [n for n in names if re.search(r"__pycache__|/\.|^\.|\.(pyc|zip|mov|mp4|heic|jpg)$", n, re.I)])
        z.extractall(os.path.join(out, name + ".d"))
r = subprocess.run([sys.executable, os.path.join(out, "golf-pro.zip.d", "golf-pro", "scripts", "ghin_stats.py"),
                    os.path.join(out, "golf-pro.zip.d", "golf-pro", "assets", "sample_ghin_scores.csv")], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
check("unpacked copy works", r.returncode == 0 and b"rounds" in r.stdout.lower())
with open(os.path.join(out, "golf-pro-one-file.md"), encoding="utf-8") as h:
    one = h.read()
check("one-file version has every reference", all("FILE: " + d in one for d in docs))
print("\n%s" % ("all checks passed" if not fails else "%d FAILED" % fails))
sys.exit(1 if fails else 0)
