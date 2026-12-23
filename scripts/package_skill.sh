#!/bin/sh
# Build uploadable copies of the skill. Needs Python 3 only.
#
#   sh scripts/package_skill.sh [OUTDIR]        default: this repo's top folder
#
#   golf-pro.zip         golf-pro/SKILL.md inside. Claude, and most agents
#   golf-pro-flat.zip    SKILL.md at the top level. Gemini app
#   golf-pro-one-file.md everything a chat-only assistant needs in one file
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
exec python3 - "$root" "${1:-$root}" <<'PY'
import os
import sys
import zipfile

root, out = sys.argv[1], os.path.abspath(sys.argv[2])
os.makedirs(out, exist_ok=True)
KEEP = (".md", ".py", ".sh", ".csv")                     # nothing else belongs in the skill
files = ["SKILL.md"]
for top in ("references", "scripts", "assets"):
    for d, dirs, names in os.walk(os.path.join(root, top)):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__" and not x.startswith("."))
        files += [os.path.relpath(os.path.join(d, n), root).replace(os.sep, "/")
                  for n in sorted(names) if n.endswith(KEEP) and not n.startswith(".")]

for name, prefix in (("golf-pro.zip", "golf-pro/"), ("golf-pro-flat.zip", "")):
    with zipfile.ZipFile(os.path.join(out, name), "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(os.path.join(root, f), prefix + f)
    print("%s  (%d files)" % (os.path.join(out, name), len(files)))

docs = [f for f in files if f.endswith(".md")]
docs.sort(key=lambda f: (f != "SKILL.md", f != "references/no-shell.md", f))
one = os.path.join(out, "golf-pro-one-file.md")
with open(one, "w", encoding="utf-8") as w:
    w.write("# Golf Pro, all in one file\n\nFor assistants that cannot run scripts. Follow SKILL.md below, working the "
            "chat-only way in references/no-shell.md. Each file starts at a FILE line. The scripts are not included.\n")
    for f in docs:
        with open(os.path.join(root, f), encoding="utf-8") as r:
            text = r.read()
        if f == "SKILL.md":
            text = text.split("---\n", 2)[2]
        w.write("\n\n===== FILE: %s =====\n\n%s\n" % (f, text.strip()))
print("%s  (%d KB)" % (one, os.path.getsize(one) // 1024))
PY
