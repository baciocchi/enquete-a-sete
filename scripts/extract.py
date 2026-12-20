#!/usr/bin/env python3
"""Étape 1 : extraction des inventaires des Archives municipales de Sète en fiches normalisées.

Entrée : fichiers texte produits par `pdftotext -layout` (un saut de page = \f).
Sortie : fiches.json + fiches.csv (une ligne par article ou groupe d'articles).
"""
import csv, json, re, sys, unicodedata
from pathlib import Path

TXT = Path(sys.argv[1])
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)

SOURCES = {
    "anc": ("Répertoire archives communales antérieures à 1790_vSDL_20221028", "Répertoire des archives communales antérieures à 1790"),
    "mod": ("Répertoire archives communales - séries modernes_vdiff", "Répertoire des archives communales, séries modernes 1789-1982"),
    "J":   ("1J-34J", "Série J, entrées extraordinaires, archives privées"),
    "Fi":  ("Série_Fi", "Série Fi, documents figurés"),
    "CP":  ("Inventaire Cartes Postales", "Inventaire des cartes postales (1 Fi)"),
}

DATE_TOKEN = r"(?:\[?(?:vers |avant |après |ca\.? )?\d{4}(?:\s?[-–/]\s?\d{2,4})*\]?(?:\s?[-–,]\s?\[?\d{4}\]?)*|SD|S\.D\.|s\.\s?d\.?)"
DATE_TAIL = re.compile(r"^(?P<body>.*?\S)?\s{2,}(?P<date>" + DATE_TOKEN + r")\s*$")
DATE_ONLY = re.compile(r"^\s{20,}(?P<date>" + DATE_TOKEN + r")\s*$")
PAGE_NUM = re.compile(r"^\s{30,}\d{1,3}\s*$")
SUFFIX = r"(?:\s?(?:bis|ter|tertio|quater|quarto))?"

COTE = {
    "anc": re.compile(r"^\s{0,3}(?P<cote>(?P<serie>AA|BB|CC|DD|EE|FF|GG|HH|II)\s?\d+" + SUFFIX + r"(?:\s?(?:[-–]|à)\s?\d+" + SUFFIX + r")?-?)(?=\s|$)\s*(?P<rest>.*)$"),
    "mod": re.compile(r"^\s*(?P<cote>(?P<ss>\d{1,2}\s?(?P<serie>[A-Z]))\s?\d+(?:\s?[-–]\s?\d+)?" + SUFFIX + r"(?:[-–]\d+)?-?)(?=[\s,.]|$)[,.]?\s*(?P<rest>.*)$"),
    "J":   re.compile(r"^\s{0,3}(?P<cote>(?P<ss>\d+J)\s?\d+(?:\s?[-–]\s?\d+)?" + SUFFIX + r")\b\s*(?P<rest>.*)$"),
    "Fi":  re.compile(r"^\s{0,3}(?P<cote>(?P<ss>\d+\s?Fi)\s?\d+(?:\s?[-–]\s?\d+)?" + SUFFIX + r")\b\s*(?P<rest>.*)$", re.I),
}
SERIE_HEAD = re.compile(r"^\s*Série\s+(?P<s>[A-Z]{1,2}|Fi|J)\s*[-–]\s*(?P<t>.+?)\s*$")
SS_HEAD_MOD = re.compile(r"^\s*(?:Sous-série\s+)?(?P<ss>\d{1,2}\s?[A-Z])\s*[-–]\s*(?P<t>\D.+?)\s*$")
SS_HEAD_JFI = re.compile(r"^\s{5,}(?P<ss>\d+\s?(?:J|Fi))\s*$", re.I)


def norm_cote(c):
    c = re.sub(r"\s+", " ", c.strip()).rstrip(",").replace("–", "-").replace(" à ", "-")
    c = re.sub(r"\s?-\s?", "-", c)
    c = re.sub(r"^(\d+) ?([A-Z]) ?(\d)", r"\1\2 \3", c)          # 1 K243 -> 1K 243
    c = re.sub(r"^(\d+) ?(Fi|FI|fi) ?(\d)", lambda m: f"{m.group(1)}Fi {m.group(3)}", c)
    c = re.sub(r"^(\d+)J ?(\d)", r"\1J \2", c)
    c = re.sub(r"^([A-I]{2}) ?(\d)", r"\1 \2", c)
    return c


def split_dates(d):
    years = [int(y) for y in re.findall(r"\d{4}", d or "")]
    return (min(years), max(years)) if years else (None, None)


def clean(s):
    s = re.sub(r"[ \t]+", " ", s).strip()
    s = re.sub(r"(\w)- (\w)", r"\1-\2", s)
    return s


def pages(path):
    for i, page in enumerate(path.read_text(encoding="utf-8").split("\f"), start=1):
        yield i, page.splitlines()


def parse_generic(key):
    fname, label = SOURCES[key]
    rx = COTE[key]
    recs, cur = [], None
    serie = serie_t = ss = ss_t = None
    in_toc = True if key in ("anc", "mod") else False
    for pno, lines in pages(TXT / f"{fname}.txt"):
        for raw in lines:
            line = raw.rstrip()
            if not line.strip() or PAGE_NUM.match(line):
                continue
            if "Table Analytique" == line.strip() and pno > 5:
                return recs  # l'index existant est traité à l'étape 3
            if re.search(r"\.{8,}", line):
                continue  # table des matières
            m = SERIE_HEAD.match(line)
            if m and not rx.match(line):
                serie, serie_t = m.group("s"), clean(m.group("t"))
                if key in ("J", "Fi"):
                    serie_t = None
                cur = None
                continue
            if key == "mod":
                m2 = SS_HEAD_MOD.match(line)
                if m2 and len(line) - len(line.lstrip()) < 6:
                    ss, ss_t = norm_cote(m2.group("ss")).replace(" ", ""), clean(m2.group("t"))
                    cur = None
                    continue
            if key in ("J", "Fi"):
                m2 = SS_HEAD_JFI.match(line)
                if m2:
                    ss, ss_t = m2.group("ss").replace(" ", ""), None
                    cur = "TITLE"
                    continue
                if cur == "TITLE" and not rx.match(line):
                    t = clean(line)
                    if t and not t.startswith(("Série", "Entrées", "Documents Figurés")):
                        ss_t = (ss_t + " " + t) if ss_t else t
                        continue
            if isinstance(cur, dict) and cur.get("_cont") and key in ("anc", "mod"):
                ind = 12 if cur["cote"].endswith("-") else 4
                mc = re.match(r"^\s{0,%d}((?:bis|ter|tertio|quarto|quater)(?:\s?-\s?\d+)?|\d+\s?bis|-\s?\d+\w*|\d+(?:\s?[-,]\s?\d+)*,?)(?:\s+(.*))?$" % ind, line)
                if mc and (cur["cote"].endswith(("-", ",")) and mc.group(1)[0] in "-0123456789" or mc.group(1)[0].isalpha()):
                    tok = mc.group(1)
                    sep = "" if cur["cote"].endswith("-") or tok.startswith("-") else " "
                    cur["cote"] = norm_cote(cur["cote"] + sep + tok)
                    if mc.group(2):
                        cur["lignes"].append(mc.group(2).strip())
                    cur["_cont"] = False
                    continue
                cur["_cont"] = False
            m = rx.match(line)
            if key in ("J", "Fi"):
                dpos = re.search(r"\s(" + DATE_TOKEN + r")$", line)
                if dpos and dpos.start(1) >= 62:
                    pend_date = dpos.group(1)
                    line = line[:dpos.start(1)].rstrip()
                    m = rx.match(line)
                else:
                    pend_date = None
                if m is None and isinstance(cur, dict) and pend_date:
                    if not cur["dates"]:
                        cur["dates"] = pend_date
                    cur["lignes"].append(line.strip())
                    continue
            else:
                pend_date = None
            if m:
                rest = m.group("rest")
                date = None
                if re.fullmatch(r"\s*" + DATE_TOKEN + r"\s*", rest or ""):
                    rest = rest.strip()
                dm = DATE_TAIL.match("  " + rest) if rest else None
                if dm and dm.group("date"):
                    date, rest = dm.group("date"), (dm.group("body") or "")
                cur = {
                    "source": key, "source_titre": label, "fichier": fname + ".pdf", "page": pno,
                    "serie": serie if key == "anc" else (m.groupdict().get("serie") or serie),
                    "serie_titre": serie_t,
                    "sous_serie": None if key == "anc" else (ss if key != "mod" else norm_cote(m.group("ss")).replace(" ", "")),
                    "sous_serie_titre": ss_t,
                    "cote": norm_cote(m.group("cote")),
                    "lignes": [rest.strip()] if rest.strip() else [],
                    "dates": date or pend_date,
                }
                cur["_cont"] = True
                if re.match(r"^\s*" + re.escape(m.group("cote")) + r",", line):
                    cur["cote"] += ","
                if key == "mod" and cur["sous_serie"] != ss:
                    cur["sous_serie_titre"] = None
                recs.append(cur)
                continue
            if isinstance(cur, dict):
                dm = DATE_ONLY.match(line)
                if dm:
                    cur["dates"] = (cur["dates"] + ", " if cur["dates"] else "") + dm.group("date")
                    continue
                dm = DATE_TAIL.match(line)
                if dm and dm.group("body") and len(line) - len(dm.group("date")) > 55:
                    if not cur["dates"]:
                        cur["dates"] = dm.group("date")
                    cur["lignes"].append(dm.group("body").strip())
                else:
                    if key in ("J", "Fi") and line.strip().startswith(("Série", "Entrées extraordinaires", "Documents Figurés")):
                        continue
                    cur["lignes"].append(line.strip())
    return recs


def parse_cp():
    """Inventaire des cartes postales : tableau Word. On lit les cellules avec leurs coordonnées
    (pdftotext -bbox-layout) et on rattache chaque cellule à la cote dont le centre vertical est le plus proche."""
    sys.path.insert(0, str(Path(__file__).parent))
    from bbox import load
    fname, label = SOURCES["CP"]
    recs = []
    for pno, pg in enumerate(load(TXT / "cp_bbox.html"), start=1):
        anchors, cells = [], []
        for b in pg:
            yc = (b["yMin"] + b["yMax"]) / 2
            for l in b["lines"]:
                t = " ".join(l["words"])
                if l["xMin"] < 120:
                    m = re.match(r"^1\s?Fi\s?(\d+\s?(?:bis)?)$", t)
                    if m:
                        anchors.append(((l["yMin"] + l["yMax"]) / 2, norm_cote("1Fi " + m.group(1))))
                    continue
                col = "titre" if l["xMin"] < 300 else "date" if l["xMin"] < 455 else "loc"
                if l["yMin"] < 190 and t in ("Titre", "Date/Période/Analyse", "Localisation"):
                    continue
                if l["xMin"] > 150 and l["xMin"] < 300 and l["yMin"] < 150:
                    continue  # en-tête de page
                cells.append((yc, l["yMin"], col, t))
        if not anchors:
            continue
        rows = {c: {"titre": [], "date": [], "loc": []} for _, c in anchors}
        for yc, y0, col, t in sorted(cells, key=lambda x: x[1]):
            _, c = min(anchors, key=lambda a: abs(a[0] - yc))
            rows[c][col].append(t)
        for _, c in anchors:
            r = rows[c]
            recs.append({
                "source": "CP", "source_titre": label, "fichier": fname + ".pdf", "page": pno,
                "serie": "Fi", "serie_titre": "Documents figurés", "sous_serie": "1Fi", "sous_serie_titre": "Cartes postales",
                "cote": c, "lignes": [" ".join(r["titre"])], "dates": clean(" ".join(r["date"])) or None,
                "localisation": " ".join(r["loc"]) or None,
            })
    return recs


def finish(r):
    r["lignes0"] = r["lignes"][0] if r["lignes"] else ""
    text = clean(" ".join(r.pop("lignes")))
    r["description"] = text
    if r["source"] in ("J", "Fi"):
        r["serie"] = r["source"]
    first = clean(r["lignes0"]) if r.get("lignes0") else ""
    it = re.sub(r"^[-–•]\s*", "", first if (r["source"] == "anc" and first and not first.startswith("-")) else text)
    it = clean(re.split(r"(?<=[a-zé\)\.])\s(?=- )|\. | : (?=Don )| Dons? de ", it, maxsplit=1)[0]) if it else ""
    if len(it) > 120:
        it = it[:120].rsplit(" ", 1)[0] + "…"
    r["intitule"] = it or None
    if r.get("dates") in ("SD", "S.D.") or (r.get("dates") or "").startswith("s. d"):
        r["dates"] = "s.d."
    if not r.get("dates") and re.search(r"\bsans date\b|\bs\. ?d\.", text):
        r["dates"] = "s.d."
    r["date_debut"], r["date_fin"] = split_dates(r.get("dates"))
    if re.search(r"\bavant \d{4}", r.get("dates") or "") and r["date_debut"] == r["date_fin"]:
        r["date_debut"] = None
    if r["date_debut"] is None and r["date_fin"] is None and r["source"] in ("mod", "anc"):
        lo, hi = (1200, 1800) if r["source"] == "anc" else (1600, 2026)
        ys = [int(y) for y in re.findall(r"(?<![Nn]°)(?<![Nn]° )(?<!\d)(\d{4})(?!\d)", text) if lo <= int(y) <= hi]
        if ys:  # dates citées dans l'analyse (ex. registres datés)
            r["date_debut"], r["date_fin"] = min(ys), max(ys)
    r.pop("lignes0", None); r.pop("_cont", None)
    r["communicabilite_restreinte"] = bool(re.search(r"COMMUNICABILIT[ÉE] RESTREINTE", text))
    dons = re.findall(r"[Dd]ons? de (?:(?:M\.|Mme|Mlle|Melle|Mmes|MM\.|Monsieur|Madame)\s?)?(?:et M\. )?([A-ZÉÈ][^.,;:]{2,120}?)(?=[.,;:]|$)", text)
    if not dons and r.get("sous_serie_titre") and re.match(r"^(Don|Fonds)\b", r["sous_serie_titre"]):
        dons = [re.sub(r"^(Dons?|Fonds)\s+(de\s+)?(M\.|Mme|M\.\s)?\s*", "", r["sous_serie_titre"])]
    r["provenance"] = "; ".join(dict.fromkeys(d.strip() for d in dons)) or None
    r.setdefault("localisation", None)
    r["niveau"] = "groupe" if re.search(r"\d\s?-\s?\d", r["cote"].split(" ", 1)[-1]) else "article"
    r["annotations"] = ""
    return r


all_recs = []
for k in ("anc", "mod", "J", "Fi"):
    all_recs += parse_generic(k)
all_recs += parse_cp()
all_recs = [finish(r) for r in all_recs]
for i, r in enumerate(all_recs, 1):
    r["id"] = f"{r['source']}-{i:05d}"


def cote_range(c):
    m = re.match(r"^(\S+) (\d+)(?:[^-\d]*)(?:-(\d+))?", c)
    if not m:
        return None
    a = int(m.group(2)); b = int(m.group(3)) if m.group(3) else a
    return m.group(1), a, b


# rattachement hiérarchique : un article est rattaché au groupe le plus proche qui le couvre
open_groups = []
for r in all_recs:
    r["parent"] = None
    cr = cote_range(r["cote"])
    if not cr:
        continue
    pre, a, b = cr
    for g, (gp, ga, gb) in reversed(open_groups):
        if g["source"] == r["source"] and gp == pre and ga <= a and b <= gb and (ga, gb) != (a, b):
            r["parent"] = g["cote"]
            break
    if b > a:
        open_groups.append((r, cr))

by_cote = {(r["source"], r["cote"]): r for r in all_recs}
for r in all_recs:
    r["intitule_parent"] = None
    if r["parent"]:
        p = by_cote.get((r["source"], r["parent"]))
        if p:
            r["intitule_parent"] = p["intitule"] or p.get("intitule_parent")

FIELDS = ["id", "source", "fichier", "page", "serie", "serie_titre", "sous_serie", "sous_serie_titre", "cote", "niveau",
          "parent", "intitule_parent", "intitule", "description", "dates", "date_debut", "date_fin", "provenance", "localisation",
          "communicabilite_restreinte", "annotations"]
(OUT / "fiches.json").write_text(json.dumps(all_recs, ensure_ascii=False, indent=1), encoding="utf-8")
with open(OUT / "fiches.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
    w.writeheader()
    w.writerows(all_recs)
from collections import Counter
print(Counter(r["source"] for r in all_recs))
