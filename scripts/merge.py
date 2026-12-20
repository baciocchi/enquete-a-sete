#!/usr/bin/env python3
"""Étape 2 : fusion des fiches et contrôles.

Usage : merge.py fiches.json dossier_sortie
Sorties : fusion.json / fusion.csv (base unique, ordonnée selon le cadre de classement)
          anomalies.json + rapport-controle.md (liste des points à trancher)
"""
import csv, json, re, sys
from collections import defaultdict, Counter
from pathlib import Path

recs = json.load(open(sys.argv[1], encoding="utf-8"))
OUT = Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
anoms = []

def anom(kind, cote, msg, source=None, page=None, decision=None):
    anoms.append({"type": kind, "cote": cote, "source": source, "page": page, "detail": msg, "decision": decision})

# ---------- 1. doublons ----------
merged, seen = [], {}
for r in recs:
    k = r["cote"]
    if k in seen:
        prev = seen[k]
        if prev["source"] == r["source"]:
            # même cote répétée dans le même inventaire : on fusionne les descriptions
            prev["description"] = (prev["description"].rstrip(". ") + ". " + r["description"]).strip(". ") + "."
            prev["dates"] = prev["dates"] or r["dates"]
            anom("doublon interne", k, "cote répétée deux fois de suite dans le même inventaire ; descriptions réunies",
                 r["source"], r["page"], "fusionnées")
            continue
        # même cote dans deux inventaires : garder la description la plus détaillée
        anom("doublon entre inventaires", k,
             f"présente dans {prev['source']} (p. {prev['page']}) et {r['source']} (p. {r['page']})", r["source"], r["page"])
        merged.append(r)  # tranché plus bas (cas particuliers)
        continue
    seen[k] = r
    merged.append(r)

# Cas 1 Fi : « Série Fi » ne décrit 1Fi que globalement (fiche 1Fi 1 = les 5 albums) ; l'inventaire
# des cartes postales est la description détaillée. La fiche globale devient la description de la sous-série,
# et les mentions de dons (1FI 347, 348, 933) sont reportées sur les cartes concernées.
fi_global = next((r for r in merged if r["source"] == "Fi" and r["cote"] == "1Fi 1"), None)
sous_serie_notes = {}
if fi_global:
    merged.remove(fi_global)
    sous_serie_notes["1Fi"] = fi_global["description"]
    cp = {r["cote"]: r for r in merged if r["source"] == "CP"}
    for num, txt in re.findall(r"1FI (\d+) : (.+?)(?=\s1FI \d+ :|$)", fi_global["description"]):
        c = f"1Fi {num}"
        don = re.search(r"Don de (?:M\. )?(.+?)\.?$", txt)
        if c in cp:
            cp[c]["provenance"] = don.group(1) if don else cp[c]["provenance"]
            cp[c]["description"] += f" — Mention dans la Série Fi : {txt.strip()}"
            anom("complément", c, f"provenance reprise de la Série Fi : {txt.strip()}", "Fi", fi_global["page"], "reportée")
        else:
            new = dict(fi_global, cote=c, niveau="article", parent=None, description=txt.strip(),
                       intitule=re.sub(r"^Carte Postale : ", "", txt.split(" Don de ")[0]).strip(),
                       provenance=don.group(1) if don else None, dates=None, date_debut=None, date_fin=None,
                       sous_serie_titre="Cartes postales")
            merged.append(new)
            anom("ajout", c, f"carte absente de l'inventaire des cartes postales, connue par la Série Fi : {txt.strip()}",
                 "Fi", fi_global["page"], "fiche créée")
    for a in anoms:
        if a["cote"] == "1Fi 1" and a["type"] == "doublon entre inventaires":
            a["decision"] = "fiche globale de la Série Fi convertie en description de la sous-série 1Fi ; fiche détaillée (cartes postales) conservée"

# ---------- 2. ordre du cadre de classement ----------
ORDRE_ANC = ["AA", "BB", "CC", "DD", "EE", "FF", "GG", "HH", "II"]
ORDRE_MOD = list("ABCDEFGHIK")

def num(c):
    m = re.search(r" (\d+)", c)
    return int(m.group(1)) if m else 0

def sort_key(r):
    c = r["cote"]
    if r["source"] == "anc":
        return (0, ORDRE_ANC.index(r["serie"]), 0, num(c), c)
    if r["source"] == "mod":
        ss = r["sous_serie"] or ""
        return (1, ORDRE_MOD.index(r["serie"]), int(re.match(r"\d+", ss).group()), num(c), c)
    if r["source"] == "CED":
        m = re.match(r"^C(\d+)(bis)?(?:\.E(\d+))?(?:\.D(\d+))?", c)
        if m:
            return (4, int(m.group(1)), 1 if m.group(2) else 0, int(m.group(3) or 0) * 1000 + int(m.group(4) or 0), c)
        return (5, 0, 0, 0, c)
    ss = int(re.match(r"(\d+)", c).group(1))
    if r["serie"] == "Fi":
        return (2, 0, ss, num(c), c)
    return (3, 0, ss, num(c), c)

# ordre stable : on garde l'ordre d'apparition dans l'inventaire au sein d'un même numéro (groupes avant articles)
for i, r in enumerate(merged):
    r["_ordre"] = i
merged.sort(key=lambda r: (sort_key(r)[:4], r["_ordre"]))

# ---------- 3. lacunes de numérotation ----------
def covered(c):
    """numéros couverts par une cote : '2D 1-32, 39-49, 51' -> {1..32, 39..49, 51}"""
    body = c.split(" ", 1)[1] if " " in c else ""
    nums = set()
    for part in re.split(r",\s*", body):
        m = re.match(r"(\d+)\D*?(?:-(\d+))?", part.strip())
        if m:
            a = int(m.group(1)); b = int(m.group(2) or a)
            nums.update(range(a, b + 1))
    return nums

groups = defaultdict(set)
for r in merged:
    if r["source"] == "CED":
        continue
    pre = r["cote"].split(" ")[0]
    groups[(r["source"] if r["source"] != "CP" else "Fi", pre)] |= covered(r["cote"])

def ranges(ns):
    out, ns = [], sorted(ns)
    for n in ns:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return [f"{a}" if a == b else f"{a}-{b}" for a, b in out]

for (src, pre), ns in sorted(groups.items()):
    if not ns:
        continue
    missing = set(range(1, max(ns) + 1)) - ns
    if missing:
        anom("lacune de cotes", pre, f"numéros absents entre 1 et {max(ns)} : {', '.join(ranges(missing))}", src)

# ---------- 4. dates ----------
by_cote = {r["cote"]: r for r in merged}
for r in merged:
    d0, d1 = r.get("date_debut"), r.get("date_fin")
    for y in (d0, d1):
        if y and (y < 1200 or y > 2026):
            anom("date suspecte", r["cote"], f"année {y} hors limites (dates : {r['dates']})", r["source"], r["page"])
    if d0 and d1 and d0 > d1:
        anom("date incohérente", r["cote"], f"début {d0} après fin {d1} (dates : {r['dates']})", r["source"], r["page"])
    p = by_cote.get(r["parent"]) if r.get("parent") else None
    if p and p.get("date_debut") and p.get("date_fin") and d0 and d1:
        if d0 < p["date_debut"] or d1 > p["date_fin"]:
            anom("date hors du groupe", r["cote"],
                 f"dates {d0}-{d1} hors de celles du groupe {p['cote']} ({p['date_debut']}-{p['date_fin']})", r["source"], r["page"])
    if not r.get("dates") and not d0:
        anom("sans date", r["cote"], "aucune date dans l'inventaire", r["source"], r["page"])

# ---------- 4 bis. corrections de cotes (fonds CED) ----------
for r in merged:
    for c in r.get("corrections") or []:
        kind = "dossier manquant" if "manquant" in c.lower() else ("doublon interne" if c.startswith("doublon") else "cote corrigée ou incomplète")
        anom(kind, r["cote"], c, r["source"], r["page"])
    if r["source"] == "CED" and re.match(r"^C0\.", r["cote"]):
        anom("cote suspecte", r["cote"], "casier 0 : probable erreur de saisie dans l'inventaire", r["source"], r["page"])

# ---------- 5. descriptions vides ----------
for r in merged:
    if not r["description"] and not r.get("parent"):
        anom("sans description", r["cote"], "ni description ni groupe parent", r["source"], r["page"])

# ---------- 6. cotes non normalisées dans l'inventaire source ----------
src_txt = Path(sys.argv[1]).parent
for r in merged:
    if r["source"] == "mod" and re.match(r"^\d+ [A-Z]", r.get("cote_brute", "") or ""):
        pass

for r in merged:
    r.pop("_ordre", None)
(OUT / "fusion.json").write_text(json.dumps({"sous_series": sous_serie_notes, "fiches": merged}, ensure_ascii=False, indent=1), encoding="utf-8")
FIELDS = ["cote", "source", "fichier", "page", "serie", "serie_titre", "sous_serie", "sous_serie_titre", "niveau", "parent",
          "intitule_parent", "intitule", "description", "dates", "date_debut", "date_fin", "provenance", "localisation",
          "communicabilite_restreinte", "annotations", "rubriques"]
with open(OUT / "fusion.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore"); w.writeheader(); w.writerows(merged)
(OUT / "anomalies.json").write_text(json.dumps(anoms, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- rapport ----------
cnt = Counter(a["type"] for a in anoms)
SRC = {"anc": "avant 1790", "mod": "séries modernes", "J": "série J", "Fi": "série Fi", "CP": "cartes postales", "CED": "fonds CED"}
L = ["# Rapport de contrôle : fusion des inventaires", "",
     f"Base fusionnée : **{len(merged)} fiches**. " + ", ".join(f"{SRC[k]} {v}" for k, v in Counter(r['source'] for r in merged).items()) + ".", "",
     "| Type de point | Nombre |", "|---|---|"] + [f"| {k} | {v} |" for k, v in cnt.most_common()] + [""]
order = ["doublon entre inventaires", "doublon interne", "cote corrigée ou incomplète", "cote suspecte", "dossier manquant", "ajout", "complément", "lacune de cotes", "date suspecte",
         "date incohérente", "date hors du groupe", "sans description", "sans date"]
for t in order:
    items = [a for a in anoms if a["type"] == t]
    if not items:
        continue
    L += [f"## {t[0].upper() + t[1:]} ({len(items)})", ""]
    if t == "sans date":
        par = Counter((SRC.get(a["source"], a["source"]), a["cote"].split(" ")[0]) for a in items)
        L += ["Regroupé par sous-série (le détail est dans anomalies.json) :", ""]
        L += [f"- {s} {p} : {n}" for (s, p), n in sorted(par.items())] + [""]
        continue
    for a in items:
        where = f" ({SRC.get(a['source'], a['source'])}" + (f", p. {a['page']})" if a.get("page") else ")") if a.get("source") else ""
        dec = f" → **{a['decision']}**" if a.get("decision") else ""
        L.append(f"- **{a['cote']}**{where} : {a['detail']}{dec}")
    L.append("")
(OUT / "rapport-controle.md").write_text("\n".join(L), encoding="utf-8")
print(len(merged), cnt)
