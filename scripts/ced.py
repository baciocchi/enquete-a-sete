#!/usr/bin/env python3
"""Lecture de l'inventaire du fonds CED (classeur Excel) et conversion en fiches, une par cote.

Usage : ced.py inventaire.xlsx fiches.json   (ajoute/remplace les fiches source « CED » dans fiches.json)

Feuille 1 « Inventaire C.E.D » : inventaire thématique (rubrique, objet) ; cote topographique
  Casier.Étagère.Dossier (ex. C9.E3.D13), partagée par plusieurs dossiers.
Feuille 2 « Séries modernes » : sections (Série R, ZI des Eaux Blanches…) ; cotes C..E..D, 2W.., ou numéros de boîte.
Règles : une fiche par cote réunissant les dossiers qui la portent ; doublons -> description la plus détaillée ;
les renvois (« Voir… ») et les dossiers sans cote vont dans la table thématique.
"""
import json, re, sys
from collections import OrderedDict, defaultdict
from pathlib import Path
import openpyxl

XLSX, FICHES = sys.argv[1], Path(sys.argv[2])
wb = openpyxl.load_workbook(XLSX, read_only=True)
FNAME = "Inventaire_fonds_CED_Archives_Sete_complet.xlsx"

SECTIONS = {
    "Documents divers": "Documents divers",
    "DOSSIERS ZI des EAUX BLANCHES": "ZI des Eaux Blanches",
    "SERIE R": "Série R",
    "SERIE S": "Série S",
    "Série W": "Série W",
    "DOCUMENTS VERSES PAR LES SERVICES TECHNIQUES": "Versement des Services techniques",
    "Lotissements et urbanisme": "Lotissements et urbanisme",
    "DOSSIERS LOTISSEMENTS (versement du Service de l'Urbanisme, 16 juin 2008)": "Lotissements (versement de l'Urbanisme, 2008)",
    "(Suite – série non visible)": "Série non identifiée",
    "Cartons non trouvés lors du classement de la série H": "Cartons non trouvés (série H)",
    "Dossiers non trouvés lors du classement de la série H": "Dossiers non trouvés (série H)",
    "Questions": "Questions",
}

CED_RX = re.compile(r"^[CD]\s*(\d+)\s*(bis)?\s*\.?\s*E\s*(\d+)\s*\.?\s*[DE]?\s*(\d+)\s*(bis)?\.?$", re.I)


def norm_ced(raw):
    """-> (cote normalisée, liste de corrections) ou (None, [])"""
    s = (raw or "").strip()
    if not s:
        return None, []
    m = CED_RX.match(s)
    if m:
        c = f"C{m.group(1)}{m.group(2) or ''}.E{m.group(3)}.D{m.group(4)}" + (" bis" if m.group(5) else "")
        fixes = []
        if not re.match(r"^C\s*\d+\s*(bis)?\s*\.\s*E\s*\d+\s*\.\s*D\s*\d+(\s*bis)?$", s, re.I):
            fixes.append(f"cote normalisée (source : « {s} »)")
        return c, fixes
    m = re.match(r"^C\s*(\d+)\s*(bis)?\s*\.?\s*(?:E\s*(\d+)\s*\.?\s*(?:D\s*(\d*))?)?\s*…", s)
    if m:
        c = f"C{m.group(1)}{m.group(2) or ''}" + (f".E{m.group(3)}" if m.group(3) else "") + (f".D{m.group(4)}" if m.group(4) is not None else "") + "…"
        return c, [f"cote incomplète dans la source (« {s} »)"]
    m = re.match(r"^(\d+)\s*W\s*(\d+)$", s)
    if m:
        return f"{m.group(1)}W {m.group(2)}", []
    return None, []


def years(t):
    ys = [int(y) for y in re.findall(r"(?<!\d)(1[6-9]\d\d|20[0-2]\d)(?!\d)", t or "")]
    return (min(ys), max(ys)) if ys else (None, None)


def clean(t):
    return re.sub(r"\s+", " ", str(t or "").replace("\n", " ")).strip()


fiches = OrderedDict()   # cote -> dict
thematique = defaultdict(list)  # rubrique -> [ {texte, cote|None, renvoi} ]
corrections = defaultdict(list)


def toks(t):
    t = re.sub(r"\bst[ée]\b", "société", t)
    return set(w for w in re.findall(r"[a-zéèêàçôûî0-9]{3,}", t) if w not in {"des", "les", "par", "pour", "avec", "aux", "une", "correspondance", "diverse", "divers", "sis"})


def similar(a, b):
    ta, tb = toks(a), toks(b)
    if not ta or not tb:
        return False
    return len(ta & tb) / min(len(ta), len(tb)) >= 0.75 and len(ta & tb) >= 3


def add_item(cote, item, meta):
    f = fiches.setdefault(cote, {"items": [], "rubriques": [], "sections": [], "pages": [], "remarques": [], "kind": meta["kind"],
                                 "loc": meta.get("loc")})
    # doublon : un texte contenu dans un autre -> garder le plus détaillé
    t = item["texte"]
    for i, old in enumerate(f["items"]):
        a, b = old["texte"].lower(), t.lower()
        if a == b or a in b or b in a or similar(a, b):
            rubs = list(dict.fromkeys([r for r in (old.get("rubrique"), item.get("rubrique")) if r]))
            if len(t) > len(old["texte"]):
                f["items"][i] = dict(item)
            f["items"][i]["rubrique"] = " / ".join(rubs) if rubs else None
            corrections[cote].append("doublon dans l'inventaire : description la plus détaillée conservée")
            break
    else:
        f["items"].append(item)
    for k in ("rubrique", "section"):
        v = meta.get(k)
        if v and v not in f[k + "s"]:
            f[k + "s"].append(v)
    if meta.get("page") is not None and meta["page"] not in f["pages"]:
        f["pages"].append(meta["page"])


# ---------------- feuille 1
ws = wb.worksheets[0]
for row in list(ws.iter_rows(values_only=True))[1:]:
    page, rub, objet, cote_raw, casier, etag, dossier, rem = (list(row) + [None] * 8)[:8]
    rub = clean(rub); objet = clean(objet); cote_raw = clean(cote_raw); rem = clean(rem)
    if not rub and not objet:
        continue
    if re.match(r"^Vo[iy][rse]\b", cote_raw, re.I) or re.match(r"^(Voir|Vois)\b", objet, re.I) or cote_raw.startswith(("<<", "'-")):
        renvoi = cote_raw if re.match(r"^Vo", cote_raw, re.I) else ""
        thematique[rub].append({"texte": objet, "cote": None, "renvoi": re.sub(r"^Vo[iy][rse]\b", "Voir", renvoi), "page": page})
        continue
    cote, fixes = norm_ced(cote_raw)
    if not cote and casier and etag and dossier:
        cote, fixes = f"C{casier}.E{etag}.D{dossier}", [f"cote reconstituée d'après casier/étagère/dossier (source : « {cote_raw} »)"]
    if not cote:
        thematique[rub].append({"texte": objet, "cote": None, "renvoi": cote_raw, "page": page})
        continue
    parts = [x.strip() for x in (rem or "").split(";") if x.strip()]
    keep = [x for x in parts if not x.startswith(("Saisi d'après photo", "Cote "))]
    fixes += [x for x in parts if x.startswith("Cote ")]
    item = {"rubrique": rub, "texte": objet + (f" [{'; '.join(keep)}]" if keep else ""), "dates": None}
    add_item(cote, item, {"kind": "CED", "rubrique": rub, "page": page})
    corrections[cote] += fixes
    if re.search(r"[Mm]anquant", rem or ""):
        corrections[cote].append("dossier signalé manquant")
    thematique[rub].append({"texte": objet, "cote": cote, "renvoi": "", "page": page})

# ---------------- feuille 2
ws = wb.worksheets[1]
for row in list(ws.iter_rows(values_only=True))[1:]:
    srcpp, page, section, intit, dates, cote_raw, phys, notes = (list(row) + [None] * 8)[:8]
    section = SECTIONS.get(clean(section), clean(section))
    intit, dates, cote_raw, phys, notes = map(clean, (intit, dates, cote_raw, phys, notes))
    if not intit:
        continue
    cote, fixes = norm_ced(cote_raw)
    kind = "CED" if cote and cote.startswith("C") else "S2"
    loc = None
    if not cote:
        m = re.match(r"^(Boite|Boîte|Chemise|Registre|N°)\s*n?°?\s*(\d+\w*)", cote_raw, re.I)
        if m:
            typ = {"boite": "boîte", "boîte": "boîte", "chemise": "chemise", "registre": "registre", "n°": "n°"}[m.group(1).lower()]
            cote = f"{section}, {typ} {m.group(2)}" if typ != "n°" else f"{section}, n° {m.group(2)}"
        elif notes and re.search(r"Meuble à [Pp]lan", notes):
            mm = re.search(r"Meuble à [Pp]lans? n° ?(\d+)\s*[–-]\s*Tiroir n° ?(\d+)", notes)
            cote = f"Meuble à plans {mm.group(1)}, tiroir {mm.group(2)}" if mm else notes
            loc = notes
        elif cote_raw:
            cote = f"{section}, {cote_raw}"
            fixes = [f"cote atypique (« {cote_raw} »)"]
        else:
            cote = f"{section} (sans cote)"
            fixes = ["dossier sans cote dans l'inventaire"]
    txt = intit + (f" ({dates})" if dates else "") + (f" — {phys}" if phys else "") + (f" [{notes}]" if notes and not loc else "")
    add_item(cote, {"rubrique": None, "texte": txt, "dates": dates}, {"kind": kind, "section": section, "page": page, "loc": loc})
    corrections[cote] += fixes

# ---------------- fiches au format commun
def casier_key(c):
    m = re.match(r"^C(\d+)(bis)?(?:\.E(\d+))?(?:\.D(\d+))?", c)
    return (int(m.group(1)), 1 if m.group(2) else 0, int(m.group(3) or 0), int(m.group(4) or 0)) if m else (9999, 0, 0, 0)


def safe_cote(c):
    return re.sub(r"\s*\?\s*$", "…", c).replace("?", "…").replace("/", "-")


fiches = OrderedDict((safe_cote(k), v) for k, v in fiches.items())
corrections = defaultdict(list, {safe_cote(k): v for k, v in corrections.items()})
for rub in thematique.values():
    for e in rub:
        if e["cote"]:
            e["cote"] = safe_cote(e["cote"])
out = []
for cote, f in fiches.items():
    items = f["items"]
    if f["kind"] == "CED" and cote.startswith("C"):
        m = re.match(r"^C(\d+(?:bis)?)", cote)
        ss, sst = f"Casier {m.group(1)}", None
    elif re.match(r"^\d+W ", cote):
        ss, sst = "Série W", None
    else:
        ss, sst = (f["sections"][0] if f["sections"] else "Divers"), None
    rubs = f["rubriques"]
    if len(items) == 1:
        it = items[0]
        intitule = (f"{it['rubrique'].capitalize()} : " if it["rubrique"] and it["rubrique"] != ss else "") + it["texte"]
        desc = intitule
    else:
        head = " ; ".join(r.capitalize() for r in rubs[:3]) + (" …" if len(rubs) > 3 else "") if rubs else items[0]["texte"][:90].rsplit(" ", 1)[0] + "…"
        intitule = head + f" ({len(items)} dossiers)"
        desc = "\n".join(f"- **{' / '.join(x.capitalize() for x in it['rubrique'].split(' / '))}** : {it['texte']}" if it["rubrique"] else f"- {it['texte']}" for it in items)
    if len(intitule) > 160:
        intitule = intitule[:160].rsplit(" ", 1)[0] + "…"
    alltxt = " ".join(it["texte"] + " " + (it.get("dates") or "") for it in items)
    d0, d1 = years(" ".join((it.get("dates") or "") for it in items) or alltxt)
    if d0 is None:
        d0, d1 = years(alltxt)
    out.append({
        "source": "CED", "source_titre": "Inventaire du fonds CED", "fichier": FNAME,
        "page": ", ".join(str(p) for p in f["pages"]) if f["pages"] else None,
        "serie": "CED", "serie_titre": "Fonds CED", "sous_serie": ss, "sous_serie_titre": sst,
        "cote": cote, "niveau": "article" if len(items) == 1 else "groupe", "parent": None, "intitule_parent": None,
        "intitule": intitule, "description": desc, "dates": (f"{d0}" if d0 == d1 else f"{d0}-{d1}") if d0 else None,
        "date_debut": d0, "date_fin": d1, "provenance": None, "localisation": f.get("loc") or (cote if f["kind"] == "CED" else None),
        "communicabilite_restreinte": False, "annotations": "", "rubriques": rubs,
        "corrections": list({c.lower(): c for c in corrections.get(cote, [])}.values()), "nb_dossiers": len(items),
    })

out.sort(key=lambda r: (0 if r["sous_serie"].startswith("Casier") else 1, casier_key(r["cote"]) if r["cote"].startswith("C") else (0,), r["cote"]))
for i, r in enumerate(out, 1):
    r["id"] = f"CED-{i:05d}"

recs = [r for r in json.load(open(FICHES, encoding="utf-8")) if r["source"] != "CED"] + out
FICHES.write_text(json.dumps(recs, ensure_ascii=False, indent=1), encoding="utf-8")
th = [{"rubrique": k, "entrees": v} for k, v in thematique.items()]
(FICHES.parent / "ced_thematique.json").write_text(json.dumps(th, ensure_ascii=False, indent=1), encoding="utf-8")
print("fiches CED :", len(out), "| dossiers :", sum(r["nb_dossiers"] for r in out), "| rubriques :", len(th),
      "| renvois/sans cote :", sum(1 for k in thematique.values() for e in k if not e["cote"]),
      "| corrections :", sum(1 for r in out if r["corrections"]))
