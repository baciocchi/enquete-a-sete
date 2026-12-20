#!/usr/bin/env python3
"""Génère des notes Obsidian (une par cote) à partir de fiches.json. Usage : notes.py fiches.json dossier [cote ...]"""
import json, sys, re
from pathlib import Path
recs = json.load(open(sys.argv[1], encoding="utf-8"))
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
want = set(sys.argv[3:])
SRC = {"anc": "Répertoire antérieur à 1790", "mod": "Répertoire séries modernes 1789-1982", "J": "Série J archives privées",
       "Fi": "Série Fi documents figurés", "CP": "Inventaire cartes postales 1 Fi"}

def y(v):
    if v is None or v == "": return ""
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, int): return str(v)
    return '"' + str(v).replace('\\\\', '\\\\\\\\').replace('"', '\\\\"') + '"'

for r in recs:
    key = f"{r['source']}:{r['cote']}"
    if want and r["cote"] not in want and key not in want:
        continue
    fm = {
        "cote": r["cote"], "serie": r["serie"], "sous_serie": r["sous_serie"], "niveau": r["niveau"],
        "parent": f"[[{r['parent']}]]" if r["parent"] else None,
        "intitule": r["intitule"], "intitule_parent": r.get("intitule_parent"), "dates": r["dates"], "date_debut": r["date_debut"], "date_fin": r["date_fin"],
        "provenance": r["provenance"], "localisation": r["localisation"],
        "communicabilite_restreinte": r["communicabilite_restreinte"],
        "source": f"[[{SRC[r['source']]}]]", "source_pdf": r["fichier"], "source_page": r["page"],
    }
    lines = ["---"] + [f"{k}: {y(v)}" for k, v in fm.items()] + ["tags:", "  - archives/sete", f"  - serie/{r['serie']}", "---", ""]
    MOIS = r"janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre|er|an|et|à"
    if r["intitule"] and r.get("intitule_parent") and not re.sub(r"\b(" + MOIS + r")\b|[\d\s.,;()\-–]", "", r["intitule"]):
        r["intitule"] = f"{r['intitule_parent'].rstrip('.')} : {r['intitule'].rstrip('.')}"
    titre = r["intitule"] or (r.get("intitule_parent") and f"{r['intitule_parent']} ({r['dates']})" if r.get("intitule_parent") else None)
    lines.append(f"# {r['cote']}" + (f" — {titre}" if titre else ""))
    lines.append("")
    ctx = []
    if r.get("serie_titre"): ctx.append(f"Série {r['serie']} : {r['serie_titre']}")
    if r.get("sous_serie_titre"): ctx.append(f"{r['sous_serie']} : {r['sous_serie_titre']}")
    if r["parent"]: ctx.append(f"Fait partie de [[{r['parent']}]]")
    if ctx: lines += ["> " + " · ".join(ctx), ""]
    lines += ["## Description", "", r["description"] or "_(pas de description dans l'inventaire)_", ""]
    meta = [("Dates", r["dates"]), ("Provenance", r["provenance"]), ("Localisation", r["localisation"])]
    for k, v in meta:
        if v: lines.append(f"- **{k}** : {v}")
    if r["communicabilite_restreinte"]: lines.append("- **Communicabilité restreinte**")
    lines += [f"- **Source** : [[{SRC[r['source']]}]], {r['fichier']}, p. {r['page']}", "",
              "## Index", "", "_Personnes, lieux, matières, institutions : ajoutés à l'étape 3._", "",
              "## Mes annotations", "", ""]
    name = r["cote"].replace("/", "-") + (f" ({r['source']})" if r["source"] == "Fi" and r["cote"].startswith("1Fi") else "")
    (out / f"{name}.md").write_text("\n".join(lines), encoding="utf-8")
