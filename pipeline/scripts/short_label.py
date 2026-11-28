"""Short map label for a geologic unit name (the full name stays in 'name').

Uses the usual geologic abbreviations (Fm, Mbr, Gp, Ss, Sh, Ls...), drops
'undivided'/'undifferentiated', and cuts names still over MAX characters at
a clause break (', ' or ' (') or a word, adding an ellipsis. A tap still shows
the full name.
"""
import re

MAX = 36
REP = [(r",?\s+(undivided|undifferentiated)\b", ""),
       (r"\bFormations?\b", "Fm"), (r"\b[Mm]embers?\b", "Mbr"), (r"\bGroup\b", "Gp"),
       (r"\bSandstone\b", "Ss"), (r"\bShale\b", "Sh"), (r"\bLimestone\b", "Ls"),
       (r"\bConglomerate\b", "Cgl"), (r"(?<=\w )Alluvium\b", "Alluv."),
       (r"(?<=\w )alluvium\b", "alluv."), (r"(?<=\w )[Dd]epos(?:its|tis)\b", "dep.")]


def short_label(name):
    s = name
    for a, b in REP:
        s = re.sub(a, b, s, flags=0)
    s = re.sub(r"\s+", " ", s).strip(" ,")
    if len(s) <= MAX:
        return s
    for sep in (", ", " ("):
        i = s.find(sep, 8)
        if 0 < i <= MAX:
            return s[:i] + "…"
    cut = s[:MAX - 1].rsplit(" ", 1)[0]
    return cut.rstrip(" ,;-") + "…"


if __name__ == "__main__":
    import sys, json
    for f in json.load(open(sys.argv[1]))["features"]:
        n = f["properties"]["name"]
        if len(n) > MAX:
            print(f"{n}\n   -> {short_label(n)}")
