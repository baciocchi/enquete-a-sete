#!/usr/bin/env python3
"""Étape 4 : construction du coffre Obsidian.

Usage : build_vault.py fusion.json index.json anomalies.json dossier_coffre
Si le coffre existe déjà, le contenu des sections « ## Mes annotations » est conservé.
"""
import json, re, sys, unicodedata
from collections import defaultdict
from pathlib import Path

fusion = json.load(open(sys.argv[1], encoding="utf-8"))
index = json.load(open(sys.argv[2], encoding="utf-8"))
anoms = json.load(open(sys.argv[3], encoding="utf-8"))
V = Path(sys.argv[4])
recs = fusion["fiches"]
by_cote = {r["cote"]: r for r in recs}

ANNOT_H = "## Mes annotations"
SRC = {
    "anc": ("Répertoire antérieur à 1790", "Avant 1790"),
    "mod": ("Répertoire séries modernes 1789-1982", "Séries modernes"),
    "J": ("Série J archives privées", "Série J"),
    "Fi": ("Série Fi documents figurés", "Série Fi"),
    "CP": ("Inventaire cartes postales 1 Fi", "Série Fi"),
    "CED": ("Inventaire du fonds CED", "Fonds CED"),
}
SRC_DESC = {
    "anc": "Répertoire des archives de la commune de Sète antérieures à 1790, d'après l'inventaire sommaire d'Eugène Thomas, archiviste de l'Hérault. Séries AA à II. Contient une table analytique, reprise dans [[Table analytique (E. Thomas)]].",
    "mod": "Répertoire des archives de la commune de Sète, séries modernes 1789-1982. Séries A à K.",
    "J": "Série J : entrées extraordinaires, archives privées (1J à 34J).",
    "Fi": "Série Fi : documents figurés (photographies, plaques de verre, plans, affiches…). La sous-série 1 Fi y est décrite globalement ; le détail est dans l'inventaire des cartes postales.",
    "CP": "Inventaire des cartes postales, cote 1 Fi (Armoire bureau Direction), 5 albums.",
    "CED": "Inventaire du fonds CED (classeur Excel). Feuille « Inventaire C.E.D » : inventaire thématique par rubriques, cotes topographiques Casier.Étagère.Dossier (ex. C9.E3.D13), un même dossier-cote regroupant souvent plusieurs affaires. Feuille « Séries modernes » : sections (Série R, Série S, Série W, ZI des Eaux Blanches, lotissements, versements des Services techniques, documents divers…) cotées par numéros de boîte, de chemise ou de registre. Une fiche par cote ; l'ordre thématique d'origine est conservé dans [[Table thématique du fonds CED]].",
}
SRC_PDF = {"anc": "Répertoire archives communales antérieures à 1790_vSDL_20221028.pdf",
           "mod": "Répertoire archives communales - séries modernes_vdiff.pdf", "J": "1J-34J.pdf",
           "Fi": "Série_Fi.pdf", "CP": "Inventaire Cartes Postales.pdf",
           "CED": "Inventaire_fonds_CED_Archives_Sete_complet.xlsx"}


def safe(name):
    name = re.sub(r'[\\/:*?"<>|#^\[\]]', " ", name)
    return re.sub(r"\s+", " ", name).strip()[:120]


def write(path, text, keep_annotations=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    if keep_annotations and path.exists():
        old = path.read_text(encoding="utf-8")
        if ANNOT_H in old:
            ann = old.split(ANNOT_H, 1)[1]
            text = text.split(ANNOT_H, 1)[0] + ANNOT_H + ann
    path.write_text(text, encoding="utf-8")


def yv(v):
    if v is None or v == "":
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def ylist(items):
    if not items:
        return " []"
    return "\n" + "\n".join(f"  - {yv(i)}" for i in items)


# ------------------------------------------------------------------ noms des notes d'index (uniques)
TYPES = {"personnes": ("Personnes", "personne"), "lieux": ("Lieux", "lieu"), "matieres": ("Matières", "matière"),
         "institutions": ("Institutions et collectifs", "institution")}
used = {safe(r["cote"]).lower() for r in recs}
ent_name = {}
links = defaultdict(lambda: defaultdict(list))  # cote -> type -> [note]
for t, (folder, label) in TYPES.items():
    for e in index[t]:
        n = safe(e["nom"])
        if n.lower() in used:
            n = f"{n} ({label})"
        used.add(n.lower())
        ent_name[(t, e["nom"])] = n
        for c in e["cotes"]:
            links[c][t].append(n)

anom_by = defaultdict(list)
for a in anoms:
    if a["type"] not in ("lacune de cotes",):
        anom_by[a["cote"]].append(a)

# ------------------------------------------------------------------ séries et sous-séries
SERIE_TITRES = {}
for r in recs:
    if r.get("serie_titre") and r["source"] in ("anc", "mod"):
        SERIE_TITRES.setdefault((r["source"], r["serie"]), r["serie_titre"])
MOD_SERIES = {"A": "Lois et actes du pouvoir central", "B": "Actes de l'administration départementale", "C": "Bibliothèque administrative",
              "D": "Administration générale de la commune", "E": "État civil", "F": "Population, économie sociale, statistique",
              "G": "Contributions, administrations financières", "H": "Affaires militaires", "I": "Police, hygiène publique, justice",
              "K": "Élections et personnel"}
for k, v in MOD_SERIES.items():
    SERIE_TITRES.setdefault(("mod", k), v)
SERIE_TITRES[("J", "J")] = "Entrées extraordinaires, archives privées"
SERIE_TITRES[("Fi", "Fi")] = "Documents figurés"
SERIE_TITRES[("CED", "CED")] = "Inventaire topographique et thématique"


def serie_note(r):
    src = "Fi" if r["source"] == "CP" else r["source"]
    s = r["serie"]
    if src == "CED":
        return "Fonds CED"
    return safe(f"Série {s}" + (" (avant 1790)" if src == "anc" else "") + f" - {SERIE_TITRES.get((src, s), '')}".rstrip(" -"))


def ss_note(r):
    if not r.get("sous_serie"):
        return None
    t = r.get("sous_serie_titre")
    if r["source"] == "CED":
        return safe(f"CED - {r['sous_serie']}")
    return safe(f"{r['sous_serie']} - {t}" if t else r["sous_serie"])


def fiche_folder(r):
    src = r["source"]
    top = SRC[src][1]
    sub = r["serie"] if src == "anc" else (r.get("sous_serie") or r["serie"])
    return V / "03 Fiches" / top / safe(sub)


def display_title(r):
    t = r.get("intitule")
    if t and r.get("intitule_parent") and not re.sub(r"\b(janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre|er|an|et|à)\b|[\d\s.,;()\-–]", "", t):
        t = f"{r['intitule_parent'].rstrip('.')} : {t.rstrip('.')}"
    if not t and r.get("intitule_parent"):
        t = f"{r['intitule_parent'].rstrip('.')}" + (f" ({r['dates']})" if r.get("dates") else "")
    return t or ""


# ------------------------------------------------------------------ fiches
children = defaultdict(list)
for r in recs:
    if r.get("parent"):
        children[r["parent"]].append(r["cote"])

for r in recs:
    c = r["cote"]
    L = links.get(c, {})
    titre = display_title(r)
    fm = [
        ("cote", yv(c)), ("intitule", yv(titre)), ("serie", yv(r["serie"])), ("sous_serie", yv(r.get("sous_serie"))),
        ("niveau", yv(r["niveau"])), ("parent", yv(f"[[{r['parent']}]]" if r.get("parent") else None)),
        ("dates", yv(r.get("dates"))), ("date_debut", yv(r.get("date_debut"))), ("date_fin", yv(r.get("date_fin"))),
        ("provenance", yv(r.get("provenance"))), ("localisation", yv(r.get("localisation"))),
        ("communicabilite_restreinte", yv(r.get("communicabilite_restreinte"))),
        ("source", yv(f"[[{SRC[r['source']][0]}]]")), ("source_pdf", yv(r["fichier"])), ("source_page", yv(r["page"])),
    ]
    lines = ["---"] + [f"{k}: {v}" for k, v in fm]
    for t in TYPES:
        lines.append(f"{t}:" + ylist([f"[[{n}]]" for n in sorted(L.get(t, []))]))
    ctl = [a["type"] for a in anom_by.get(c, [])]
    lines.append("controle:" + ylist(sorted(set(ctl))))
    if r["source"] == "CED":
        lines.append("rubriques_ced:" + ylist(r.get("rubriques") or []))
        lines.append(f"nb_dossiers: {r.get('nb_dossiers') or 1}")
    lines += ["tags:", "  - archives/sete", f"  - serie/{r['serie']}", "---", ""]
    lines.append(f"# {c}" + (f" — {titre}" if titre else ""))
    lines.append("")
    ctx = [f"[[{serie_note(r)}]]"]
    if ss_note(r):
        ctx.append(f"[[{ss_note(r)}]]")
    if r.get("parent"):
        ctx.append(f"fait partie de [[{r['parent']}]]")
    lines += ["> " + " › ".join(ctx), ""]
    lines += ["## Description", "", r["description"] or "_(pas de description propre dans l'inventaire : voir le groupe parent)_", ""]
    meta = [("Dates", r.get("dates")), ("Provenance", r.get("provenance")), ("Localisation", r.get("localisation"))]
    for k, v in meta:
        if v:
            lines.append(f"- **{k}** : {v}")
    if r.get("communicabilite_restreinte"):
        lines.append("- **Communicabilité restreinte**")
    lines.append(f"- **Source** : [[{SRC[r['source']][0]}]], {r['fichier']}, p. {r['page']}")
    if children.get(c):
        lines += ["", "## Articles", ""] + [f"- [[{k}]] {display_title(by_cote[k])}".rstrip() for k in children[c]]
    lines += ["", "## Index", ""]
    any_idx = False
    for t, (folder, label) in TYPES.items():
        if L.get(t):
            any_idx = True
            lines.append(f"- **{folder}** : " + ", ".join(f"[[{n}]]" for n in sorted(L[t])))
    if not any_idx:
        lines.append("_Aucune entrée d'index repérée automatiquement._")
    if anom_by.get(c):
        lines += ["", "## Contrôle", ""] + [f"- {a['type']} : {a['detail']}" + (f" ({a['decision']})" if a.get("decision") else "") for a in anom_by[c]]
    lines += ["", ANNOT_H, "", ""]
    write(fiche_folder(r) / f"{safe(c)}.md", "\n".join(lines), keep_annotations=True)

# ------------------------------------------------------------------ sources
for k, (name, _) in SRC.items():
    n = sum(1 for r in recs if r["source"] == k)
    write(V / "01 Sources" / f"{name}.md", "\n".join([
        "---", "tags:", "  - archives/source", "---", f"# {name}", "", SRC_DESC[k], "",
        f"- Fichier : `{SRC_PDF[k]}` (dossier Dropbox `0_archives-municipales`)", f"- Fiches issues de cet inventaire : {n}", ""]))

# ------------------------------------------------------------------ cadre de classement
tree = defaultdict(lambda: defaultdict(list))
for r in recs:
    tree[serie_note(r)][ss_note(r) or ""].append(r)
order_series = list(dict.fromkeys(serie_note(r) for r in recs))
for sn in order_series:
    ss = tree[sn]
    L = ["---", "tags:", "  - archives/serie", "---", f"# {sn}", ""]
    if "" in ss:
        L += ["## Articles", ""]
        for r in ss[""]:
            ind = "  " if r.get("parent") else ""
            L.append(f"{ind}- [[{r['cote']}]] {display_title(r)}" + (f" ({r['dates']})" if r.get("dates") else ""))
        L.append("")
    subs = [k for k in ss if k]
    if subs:
        L += ["## Sous-séries", ""] + [f"- [[{k}]] ({len(ss[k])} fiches)" for k in subs] + [""]
        for k in subs:
            S = ["---", "tags:", "  - archives/sous-serie", "---", f"# {k}", "", f"> [[{sn}]]", ""]
            if k.startswith("1Fi") and "1Fi" in fusion.get("sous_series", {}):
                S += ["Description globale (Série Fi) : " + fusion["sous_series"]["1Fi"], ""]
            for r in ss[k]:
                ind = "  " if r.get("parent") else ""
                S.append(f"{ind}- [[{r['cote']}]] {display_title(r)}" + (f" ({r['dates']})" if r.get("dates") else ""))
            write(V / "02 Cadre de classement" / f"{k}.md", "\n".join(S) + "\n")
    write(V / "02 Cadre de classement" / f"{sn}.md", "\n".join(L))

# ------------------------------------------------------------------ index par type
def sort_cotes(cs):
    pos = {r["cote"]: i for i, r in enumerate(recs)}
    return sorted(cs, key=lambda c: pos.get(c, 10**9))


def first_letter(s):
    s = unicodedata.normalize("NFD", s)[0].upper()
    return s if s.isalpha() else "#"


for t, (folder, label) in TYPES.items():
    ents = index[t]
    M = ["---", "tags:", "  - archives/index", "---", f"# Index : {folder.lower()}", "",
         f"{len(ents)} entrées, repérées automatiquement dans les descriptions des inventaires" +
         (" et dans la table analytique d'Eugène Thomas" if t != "matieres" else " (vocabulaire contrôlé)") + ".", ""]
    cur = None
    for e in sorted(ents, key=lambda e: unicodedata.normalize("NFD", e["nom"]).lower()):
        n = ent_name[(t, e["nom"])]
        fl = first_letter(n)
        if fl != cur:
            M += ["", f"## {fl}", ""]
            cur = fl
        M.append(f"- [[{n}]] ({len(e['cotes'])})")
        E = ["---", f"type: {label}", f"nb_cotes: {len(e['cotes'])}", "tags:", f"  - index/{label}", "---", f"# {e['nom']}", "",
             f"> [[Index des {folder.lower()}]]", "", "## Cotes", ""]
        for c in sort_cotes(e["cotes"]):
            r = by_cote.get(c)
            if r:
                E.append(f"- [[{c}]] {display_title(r)}" + (f" ({r['dates']})" if r.get("dates") else ""))
        E += ["", ANNOT_H, "", ""]
        write(V / "04 Index" / folder / f"{n}.md", "\n".join(E), keep_annotations=True)
    write(V / "04 Index" / f"Index des {folder.lower()}.md", "\n".join(M) + "\n")

# ------------------------------------------------------------------ chronologie
def siecle_nom(s):
    s = int(s)
    rom = {12: "XIIe", 13: "XIIIe", 14: "XIVe", 15: "XVe", 16: "XVIe", 17: "XVIIe", 18: "XVIIIe", 19: "XIXe", 20: "XXe", 21: "XXIe"}
    return f"{rom.get(s, str(s) + 'e')} siècle"


C = ["---", "tags:", "  - archives/index", "---", "# Index chronologique", "",
     "Les fiches sont classées selon leur date de début (décennie). Une fiche couvrant une longue période apparaît à sa première année.", ""]
for s, decs in index["chronologie"].items():
    sn = siecle_nom(s)
    tot = sum(len(v) for v in decs.values())
    C.append(f"- [[{sn}]] ({tot} fiches) : " + ", ".join(f"[[{sn}#{d}|{d}]]" for d in decs))
    S = ["---", "tags:", "  - archives/chronologie", "---", f"# {sn}", "", "> [[Index chronologique]]", ""]
    for d, items in decs.items():
        S += [f"## {d}", ""]
        for it in sorted(items, key=lambda x: (x["dates"], x["cote"])):
            S.append(f"- {it['dates']} : [[{it['cote']}]] {it['intitule']}")
        S.append("")
    write(V / "04 Index" / "Chronologie" / f"{sn}.md", "\n".join(S))
write(V / "04 Index" / "Index chronologique.md", "\n".join(C) + "\n")

# ------------------------------------------------------------------ table analytique
T = ["---", "tags:", "  - archives/index", "---", "# Table analytique (E. Thomas)", "",
     "Index d'origine du [[Répertoire antérieur à 1790]], repris tel quel. Les renvois aux cotes sont convertis en liens.", ""]
cur = None
for e in index["table_analytique"]:
    fl = first_letter(e["terme"])
    if fl != cur and e["principal"]:
        T += ["", f"## {fl}", ""]
        cur = fl
    ind = "" if e["principal"] else "  "
    lk = (" → " + ", ".join(f"[[{c}]]" for c in e["cotes"])) if e["cotes"] else ""
    term = e["terme"].split(" — ")[-1]
    T.append(f"{ind}- **{term}** : {e['texte']}{lk}")
write(V / "04 Index" / "Table analytique (E. Thomas).md", "\n".join(T) + "\n")

# ------------------------------------------------------------------ table thématique du fonds CED
thp = Path(sys.argv[2]).parent / "ced_thematique.json"
if thp.exists():
    th = json.load(open(thp, encoding="utf-8"))
    T = ["---", "tags:", "  - archives/index", "---", "# Table thématique du fonds CED", "",
         "Ordre d'origine de l'[[Inventaire du fonds CED]] (feuille « Inventaire C.E.D »), par rubrique. Chaque dossier renvoie à sa cote ; les renvois « Voir… » de l'inventaire sont conservés.", ""]
    cur = None
    for rub in th:
        fl = first_letter(rub["rubrique"] or "#")
        if fl != cur:
            T += ["", f"## {fl}", ""]
            cur = fl
        T += [f"### {rub['rubrique'].capitalize()}", ""]
        for e in rub["entrees"]:
            if e["cote"]:
                T.append(f"- {e['texte']} → [[{safe(e['cote'])}]]")
            else:
                T.append(f"- {e['texte']}" + (f" ({e['renvoi']})" if e.get("renvoi") else "") + " _(sans cote)_")
        T.append("")
    write(V / "04 Index" / "Table thématique du fonds CED.md", "\n".join(T) + "\n")

# ------------------------------------------------------------------ annotations (dynamique)
A = ["---", "tags:", "  - archives/index", "---", "# Index de mes annotations", "",
     "Cette page recense automatiquement toutes les notes où quelque chose est écrit sous « Mes annotations ».",
     "Elle demande le module communautaire **Dataview** avec l'option « Enable JavaScript queries » activée.", "",
     "```dataviewjs",
     "const H = '## Mes annotations';",
     "const pages = dv.pages('\"03 Fiches\" or \"04 Index\"').where(p => p.file.name !== dv.current().file.name);",
     "const rows = [];",
     "for (const p of pages) {",
     "  const txt = await dv.io.load(p.file.path);",
     "  const i = txt.indexOf(H);",
     "  if (i < 0) continue;",
     "  const ann = txt.slice(i + H.length).trim();",
     "  if (!ann) continue;",
     "  rows.push([p.file.link, p.intitule || p.type || '', ann.split('\\n').filter(l => l.trim())[0].slice(0, 200), p.file.mtime]);",
     "}",
     "rows.sort((a, b) => b[3] - a[3]);",
     "dv.paragraph(`${rows.length} note(s) annotée(s)`);",
     "dv.table(['Note', 'Intitulé', 'Début de l\\'annotation', 'Modifiée'], rows);",
     "```", ""]
write(V / "04 Index" / "Index de mes annotations.md", "\n".join(A))

# ------------------------------------------------------------------ contrôle
lac = [a for a in anoms if a["type"] == "lacune de cotes"]
K = ["---", "tags:", "  - archives/controle", "---", "# Contrôle de la fusion", "",
     "Points relevés lors de la fusion des inventaires. Chaque fiche concernée a une section « Contrôle » et la propriété `controle`.", "",
     "## Lacunes de numérotation", ""] + [f"- **{a['cote']}** : {a['detail']}" for a in lac] + ["", "## Autres points", ""]
for a in anoms:
    if a["type"] not in ("lacune de cotes", "sans date"):
        K.append(f"- [[{a['cote']}]] : {a['type']}, {a['detail']}" + (f" ({a['decision']})" if a.get("decision") else ""))
K += ["", f"Fiches sans date : {sum(1 for a in anoms if a['type'] == 'sans date')} (propriété `controle` contenant « sans date »).", ""]
write(V / "05 Contrôle" / "Contrôle de la fusion.md", "\n".join(K))

# ------------------------------------------------------------------ base Obsidian
write(V / "Fiches.base", """filters:
  and:
    - file.inFolder("03 Fiches")
properties:
  note.intitule:
    displayName: Intitulé
  note.dates:
    displayName: Dates
  note.sous_serie:
    displayName: Sous-série
  note.provenance:
    displayName: Provenance
views:
  - type: table
    name: Toutes les fiches
    order:
      - file.name
      - intitule
      - dates
      - serie
      - sous_serie
      - provenance
      - localisation
  - type: table
    name: Communicabilité restreinte
    filters:
      and:
        - 'communicabilite_restreinte == true'
    order:
      - file.name
      - intitule
      - dates
  - type: table
    name: Fiches à contrôler
    filters:
      and:
        - 'controle.length > 0'
    order:
      - file.name
      - intitule
      - controle
""")

# ------------------------------------------------------------------ accueil
counts = defaultdict(int)
for r in recs:
    counts[SRC[r["source"]][0]] += 1
H = ["---", "tags:", "  - archives/accueil", "---", "# Archives municipales de Sète : inventaires réunis", "",
     f"Ce coffre réunit {len(recs)} fiches issues de six inventaires des Archives municipales de Sète, une note par cote.", "",
     "## Sources", ""] + [f"- [[{n}]] ({counts[n]} fiches)" for n, _ in SRC.values()] + [
     "", "## Cadre de classement", ""] + [f"- [[{sn}]]" for sn in order_series] + [
     "", "## Index", "",
     f"- [[Index des personnes]] ({len(index['personnes'])})",
     f"- [[Index des lieux]] ({len(index['lieux'])})",
     f"- [[Index des matières]] ({len(index['matieres'])})",
     f"- [[Index des institutions et collectifs]] ({len(index['institutions'])})",
     "- [[Index chronologique]]",
     "- [[Table analytique (E. Thomas)]] (index d'origine du répertoire antérieur à 1790)",
     "- [[Table thématique du fonds CED]] (ordre d'origine de l'inventaire CED, par rubriques)",
     "- [[Index de mes annotations]]",
     "- Vue tableau filtrable : `Fiches.base` (module Bases)",
     "", "## Contrôle", "", "- [[Contrôle de la fusion]]", "",
     "## Mode d'emploi", "",
     "- Chaque fiche se termine par une section **Mes annotations** : écrivez-y librement. L'[[Index de mes annotations]] les recense automatiquement (module Dataview).",
     "- Les entrées d'index ont été repérées automatiquement : elles peuvent contenir des erreurs ou des oublis. Corrigez les liens dans les fiches, ou signalez-les pour que le script soit amélioré.",
     "- Une régénération du coffre conserve le contenu des sections « Mes annotations ».",
     "- Les propriétés de chaque fiche (dates, provenance, personnes, lieux…) sont utilisables dans les recherches et dans `Fiches.base`.", ""]
write(V / "00 Accueil.md", "\n".join(H))
print("coffre écrit :", sum(1 for _ in V.rglob("*.md")), "notes")
